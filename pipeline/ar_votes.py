"""Arkansas cannabis roll calls from the General Assembly's own website (www.arkleg.state.ar.us), with no key. Writes
data/state-votes/AR.json through pipeline.votes_common.build_record, so vote_pages.py builds the page. Owner direction,
December 12, 2026. Run in GitHub Actions: python -m pipeline.ar_votes

robots.txt allows all of www.arkleg.state.ar.us to general crawlers.
- Sessions: the Biennium/Session list on the View Bills page (2017/2017R, 2017/2018F, 2021/2021S1 ...).
- Bills: Bills/ViewBills?type=HB|SB|HJR|SJR&ddBienniumSession=<id>&start=<n>, twenty bills a page with each bill's
  title. A long list (a regular session) is read through the same page's keyword search instead
  (&keywords=marijuana, cannabis, hemp ...), which searches the bill text; every hit is still kept only when its
  title names cannabis, marijuana, hemp or THC (votes_common.CANNABIS).
- Roll calls: each cannabis bill's page (Bills/Detail?id=<bill>&ddBienniumSession=<id>) links every recorded floor
  vote (Bills/Votes?id=...&rcs=...&chamber=House|Senate...), which lists members by surname under Yeas, Nays,
  Non Voting, Present and Excused.
- Members: each surname links Legislators/Detail?member=<name>&ddBienniumSession=<id>, whose heading gives the full
  name and party ("Representative Matthew J. Shepherd (R)") and whose details give the district.

The website shows floor roll calls only; committee votes are not published member by member."""
import argparse
import html as htmllib
import re
import sys
import time
from datetime import date, datetime
from urllib.parse import quote, unquote_plus, urljoin

from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, slug, strip_tags, write

STATE = 'AR'
BASE = 'https://www.arkleg.state.ar.us'
SESSION_PAGE = BASE + '/Bills/ViewBills?type=HB&ddBienniumSession=2021%2F2021R&start=0'
LIST = BASE + '/Bills/ViewBills?type={t}&ddBienniumSession={q}&start={n}'
SEARCH = BASE + '/Bills/ViewBills?type={t}&keywords={kw}&ddBienniumSession={q}'
DETAIL = BASE + '/Bills/Detail?id={bill}&ddBienniumSession={q}'
TYPES = ('HB', 'SB', 'HJR', 'SJR')
KEYWORDS = ('marijuana', 'cannabis', 'hemp', 'tetrahydrocannabinol', 'THC', 'cannabidiol')
FULL_LIST_PAGES = 6  # a list longer than this is read through the keyword search
VOTE_TEXT = {'Yeas': 'Yea', 'Nays': 'Nay', 'Non Voting': 'Not voting', 'Present': 'Present', 'Excused': 'Excused'}
KNOWN_SESSIONS = ['2025/2026S1', '2025/2026F', '2025/2025R', '2023/2024S2', '2023/2024F', '2023/2023S1', '2023/2023R',
                  '2021/2022S3', '2021/2022F', '2021/2021S2', '2021/2021S1', '2021/2021R', '2019/2020S1', '2019/2020F',
                  '2019/2019R', '2017/2018S2', '2017/2018F', '2017/2017S1', '2017/2017R']
ORDINAL = {'1': 'First', '2': 'Second', '3': 'Third', '4': 'Fourth', '5': 'Fifth'}


class Deadline:
    def __init__(self, minutes):
        self.end = time.time() + minutes * 60

    def passed(self):
        return time.time() > self.end


def clean(text):
    return re.sub(r'\s+', ' ', htmllib.unescape(text or '').replace('\xa0', ' ')).strip()


def session_info(code):
    """'2021/2022F' -> ('2022 Fiscal Session', 2022)."""
    m = re.fullmatch(r'(\d{4})/(\d{4})([RFS])(\d?)', code)
    if not m:
        return code, None
    year = int(m[2])
    kind = {'R': 'Regular Session', 'F': 'Fiscal Session'}.get(m[3]) or f"{ORDINAL.get(m[4], m[4])} Extraordinary Session"
    return f'{year} {kind}', year


def parse_sessions(html):
    codes = []
    for code in re.findall(r'<option[^>]*value="(\d{4}/\d{4}[RFS]\d?)"', html):
        if code not in codes:
            codes.append(code)
    return codes


def parse_bill_rows(html):
    """[(bill number, title)] from a ViewBills page."""
    out = []
    for chunk in re.split(r'role="row"', html)[1:]:
        m = re.search(r'aria-label="Bill Number ([A-Z]+\d+)"', chunk)
        t = re.search(r'(?s)aria-colindex="2" role="gridcell">(.*?)</div>', chunk)
        if m:
            out.append((m[1], clean(strip_tags(t[1])) if t else ''))
    return out


def max_start(html, bill_type):
    starts = [int(n) for n in re.findall(r'start=(\d+)&(?:amp;)?type=' + bill_type + r'\b', html)]
    return max(starts or [0])


def parse_detail(html, page_url):
    """Title and the vote links of a bill page: [{'url', 'chamber', 'when', 'action'}]."""
    h1 = re.search(r'(?s)<h1[^>]*>(.*?)</h1>', html)
    title = clean(strip_tags(h1[1])) if h1 else ''
    title = re.sub(r'^[A-Z]+\d+\s*-\s*', '', title)
    votes = []
    for chunk in re.split(r'role="row"', html)[1:]:
        link = re.search(r'href="(/Bills/Votes\?[^"]+)"', chunk)
        if not link:
            continue
        cells = {int(i): clean(strip_tags(v)) for i, v in re.findall(r'(?s)aria-colindex="(\d)" role="gridcell">(.*?)</div>', chunk)}
        url = urljoin(page_url, htmllib.unescape(link[1]))
        chamber = re.search(r'chamber=(House|Senate)', url)
        votes.append({'url': url, 'chamber': {'House': 'H', 'Senate': 'S'}.get(chamber[1] if chamber else cells.get(1, ''), ''),
                      'when': cells.get(2, ''), 'action': cells.get(3, '')})
    return title, votes


def us_date(text):
    m = re.search(r'(\d{1,2})/(\d{1,2})/(\d{4})', text or '')
    if m:
        return f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}'
    m = re.search(r'([A-Z][a-z]+ \d{1,2}, \d{4})', text or '')
    return datetime.strptime(m[1], '%B %d, %Y').date().isoformat() if m else None


def parse_vote_page(html, page_url):
    """{'date', 'tally', 'members': [(member param, name as printed, vote, member page url)]} or None."""
    if 'not yet official' in html or 'No data found for the vote' in html:
        return None
    h1 = re.search(r'(?s)<h1[^>]*>(.*?)</h1>', html)
    heads = list(re.finditer(r'<b[^>]*>\s*(Yeas|Nays|Non Voting|Present|Excused)\s*:\s*(\d+)\s*</b>', html))
    if not heads:
        return None
    members, tally = [], {}
    for i, h in enumerate(heads):
        tally[h[1].lower()] = int(h[2])
        part = html[h.end(): heads[i + 1].start() if i + 1 < len(heads) else len(html)]
        if i + 1 == len(heads):
            part = part.split('</script>', 1)[0].split('id="subNavColumn"', 1)[0]
        part = htmllib.unescape(part)  # member=Beatty&#x2B;Jr.&amp;ddBienniumSession=... -> member=Beatty+Jr.&ddBienniumSession=...
        for m in re.finditer(r'href="(/Legislators/Detail\?member=([^&"]*)&ddBienniumSession=[^"]*)"[^>]*>(.*?)</a>', part, re.S):
            param = unquote_plus(m[2])
            members.append((param, clean(strip_tags(m[3])) or param, VOTE_TEXT[h[1]], urljoin(page_url, m[1])))
    return {'date': us_date(clean(strip_tags(h1[1])) if h1 else ''), 'tally': tally, 'members': members,
            'heading': clean(strip_tags(h1[1])) if h1 else ''}


def parse_member(html):
    """Full name, party, district and seniority from a Legislators/Detail page."""
    h1 = re.search(r'(?s)<h1[^>]*>(.*?)</h1>', html)
    head = clean(strip_tags(h1[1])) if h1 else ''
    m = re.match(r'(Representative|Senator)\s+(.+?)\s*\(([A-Z])\)\s*$', head)
    flat = ' '.join(strip_tags(html).splitlines())
    district = re.search(r'\bDistrict:\s*(\d+)', flat)
    seniority = re.search(r'\bSeniority:\s*(\d+)', flat)
    if not m:
        m2 = re.match(r'(Representative|Senator)\s+(.+?)$', head)
        return {'name': m2[2] if m2 else None, 'party': None, 'title': m2[1] if m2 else None,
                'district_number': district[1] if district else None, 'seniority': seniority[1] if seniority else None}
    return {'name': m[2], 'party': m[3], 'title': m[1], 'district_number': district[1] if district else None,
            'seniority': seniority[1] if seniority else None}


def collect_bills(f, code, deadline):
    """{bill: title} of the session's cannabis bills."""
    q = quote(code, safe='')
    found = {}
    for t in TYPES:
        if deadline.passed():
            break
        try:
            first = f.text(LIST.format(t=t, q=q, n=0))
        except Exception as e:  # noqa: BLE001
            print(f'AR {code} {t}: list failed: {e}')
            continue
        rows = parse_bill_rows(first)
        if not rows:
            continue
        pages = [first]
        if max_start(first, t) // 20 + 1 <= FULL_LIST_PAGES:
            seen, n = {b for b, _ in rows}, 20
            while n <= 2000 and not deadline.passed():
                try:
                    page = f.text(LIST.format(t=t, q=q, n=n))
                except Exception:  # noqa: BLE001
                    break
                new = [b for b, _ in parse_bill_rows(page) if b not in seen]
                if not new:
                    break
                seen.update(new)
                pages.append(page)
                n += 20
        else:
            for kw in KEYWORDS:
                url = SEARCH.format(t=t, kw=quote(kw), q=q)
                seen, n = set(), 20
                try:
                    page = f.text(url)
                except Exception:  # noqa: BLE001
                    continue
                while True:
                    new = [b for b, _ in parse_bill_rows(page) if b not in seen]
                    if not new:
                        break
                    seen.update(new)
                    pages.append(page)
                    if len(new) < 20 or n > 1000 or deadline.passed():
                        break
                    try:
                        page = f.text(f'{url}&start={n}')
                    except Exception:  # noqa: BLE001
                        break
                    n += 20
        for page in pages:
            for bill, title in parse_bill_rows(page):
                if CANNABIS.search(title):
                    found.setdefault(bill, title)
    return found


def run(budget_minutes=40, delay=0.5, today=None):
    f = Fetcher(delay=delay)
    deadline = Deadline(budget_minutes)
    this_year = (today or date.today()).year
    try:
        codes = parse_sessions(f.text(SESSION_PAGE)) or KNOWN_SESSIONS
    except Exception as e:  # noqa: BLE001
        print(f'AR: session list failed ({e}); using the known list')
        codes = KNOWN_SESSIONS
    codes = [c for c in codes if (session_info(c)[1] or 0) >= FROM_YEAR and (session_info(c)[1] or 9999) <= this_year]
    rolls, members_seen = [], {}
    for code in codes:  # the site lists newest first
        if deadline.passed():
            f.log.append({'url': LIST.format(t='HB', q=quote(code, safe=''), n=0), 'tried_on': date.today().isoformat(),
                          'result': 'skipped: run time budget used up'})
            continue
        sname, year = session_info(code)
        q = quote(code, safe='')
        bills = collect_bills(f, code, deadline)
        print(f'AR {code}: {len(bills)} cannabis bills')
        for bill, list_title in sorted(bills.items()):
            if deadline.passed():
                break
            link = DETAIL.format(bill=bill, q=q)
            try:
                title, votes = parse_detail(f.text(link), link)
            except Exception as e:  # noqa: BLE001
                print(f'AR {code} {bill}: bill page failed: {e}')
                continue
            for v in votes:
                try:
                    page = parse_vote_page(f.text(v['url']), v['url'])
                except Exception as e:  # noqa: BLE001
                    print(f'AR {code} {bill}: vote page failed: {e}')
                    continue
                if not page or not page['members']:
                    continue
                ga = code[:4]
                keys = []
                for param, printed, vote, murl in page['members']:
                    mk = (ga, v['chamber'], param)
                    members_seen.setdefault(mk, {'url': murl, 'printed': printed})
                    keys.append((mk, vote))
                rcs = re.search(r'rcs=(\d+)', v['url'])
                rolls.append({
                    'session_name': sname, 'year_start': year, 'year_end': year, 'bill': bill, 'title': title or list_title,
                    'bill_link': link, 'date': us_date(v['when']) or page['date'], 'chamber': v['chamber'], 'committee': None,
                    'motion': v['action'] or page['heading'], 'source': v['url'], 'votes': keys, 'tally': page['tally'],
                    'seq': rcs[1] if rcs else ''})
    people, keymap = resolve_members(f, members_seen, deadline)
    for rc in rolls:
        rc['votes'] = [(keymap[mk], vote) for mk, vote in rc['votes']]
    return record(rolls, people, f.log)


def resolve_members(f, members_seen, deadline):
    """One member page per member and General Assembly (party and district), while the time budget lasts."""
    people, keymap = {}, {}
    for mk in sorted(members_seen, key=lambda k: k[0], reverse=True):
        ga, chamber, param = mk
        info = {}
        if not deadline.passed():
            try:
                info = parse_member(f.text(members_seen[mk]['url']))
            except Exception as e:  # noqa: BLE001
                print(f'AR: member page {param} ({ga}) failed: {e}')
        else:
            f.log.append({'url': members_seen[mk]['url'], 'tried_on': date.today().isoformat(), 'result': 'skipped: run time budget used up'})
        name = info.get('name')
        key = f'{chamber}-{slug(name)}' if name else f'{chamber}-{slug(param)}'
        keymap[mk] = key
        if key not in people:
            house = {'H': 'House', 'S': 'Senate'}.get(chamber, '')
            people[key] = {'name': name or param, 'last_name': param,
                           'member_param': param, 'party': info.get('party'),
                           'district': f"{house} District {info['district_number']}" if info.get('district_number') else None,
                           'seniority': info.get('seniority'), 'role': {'H': 'Rep', 'S': 'Sen'}.get(chamber, ''),
                           'member_page': members_seen[mk]['url']}
    return people, keymap


def record(rolls, people, log=None):
    source = {'name': 'Arkansas State Legislature (arkleg.state.ar.us)', 'url': BASE + '/Bills',
              'note': 'Each cannabis bill’s page on the Legislature’s website links its recorded floor votes; each roll call links to '
                      'its vote page. Votes list members by surname; full name, party and district come from each member’s page '
                      'for that General Assembly. Committee votes are not published member by member.'}
    rules = {'vote_codes': 'Vote pages: Yeas = Yea, Nays = Nay, Non Voting = Not voting, Present = Present, Excused = Excused.',
             'passage': 'floor votes whose recorded action is a third reading and passage, concurrence or veto override, '
                        'worked out from the action text with votes_common.is_passage'}
    rec = build_record(STATE, rolls, people, source, rules, retrievals=log)
    for key, p in people.items():  # build_record keeps name, party, district and role; keep the rest the source gave
        out = rec['people'].get(f'{STATE}-{key}')
        if out is not None:
            for k, v in p.items():
                if v is not None:
                    out.setdefault(k, v)
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--budget-minutes', type=float, default=40)
    ap.add_argument('--delay', type=float, default=0.5)
    a = ap.parse_args(argv)
    return write(STATE, run(a.budget_minutes, a.delay))


if __name__ == '__main__':
    sys.exit(main())

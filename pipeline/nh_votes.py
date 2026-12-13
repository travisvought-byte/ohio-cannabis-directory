"""New Hampshire cannabis roll calls from the General Court's own bill-status pages on gc.nh.gov, with no key. Writes
data/state-votes/NH.json through pipeline.votes_common.build_record, so vote_pages.py builds the page. Owner direction,
December 12, 2026. Run in GitHub Actions: python -m pipeline.nh_votes

Pages read (robots.txt asks for 11 seconds between requests, which the Fetcher keeps):
- A title search over every session year, one per word (cannabi, marijuana, marihuana, hemp); each result gives the
  bill, session year, LSR number, official title, status and, when the bill had roll calls, a link to them:
  https://gc.nh.gov/bill_status/legacy/bs2016/results.aspx?txttitle=<word>
- A bill's roll calls in each chamber:
  https://gc.nh.gov/bill_status/legacy/bs2016/Roll_calls/Billstatus_billrollcalls.aspx?lsr=<lsr>&sy=<year>&txtsessionyear=<year>&txtbillnumber=<bill>
- One roll call, with each member's name, party, county, district and vote:
  https://gc.nh.gov/bill_status/legacy/bs2016/Roll_calls/billstatus_rcdetails.aspx?vs=<vote#>&sy=<year>&lb=<H|S>&lsr=<lsr>&...
The bill's page is its status page, bill_status.aspx?lsr=<lsr>&sy=<year>&txtsessionyear=<year>&txtbillnumber=<bill>.

A bill counts when its official title names cannabis, marijuana, hemp or THC (the pattern shared by every puller).
House committee votes are reported in the docket as totals only, so only floor roll calls are listed. Roll calls
already in data/state-votes/NH.json are reused by their address, so a run that stops at its time budget carries on
where it left off next time; the bill lists of the current and previous year are always read again."""
import argparse
import json
import re
import sys
import time
from datetime import date
from html import unescape
from urllib.parse import parse_qs, quote, urljoin, urlsplit

from pipeline import votes_common as vc

LEGACY = 'https://gc.nh.gov/bill_status/legacy/bs2016/'
SEARCH = LEGACY + 'results.aspx?txttitle={term}'
ROLLCALLS = LEGACY + 'Roll_calls/Billstatus_billrollcalls.aspx?lsr={lsr}&sy={sy}&txtsessionyear={sy}&txtbillnumber={bill}'
BILL_PAGE = LEGACY + 'bill_status.aspx?lsr={lsr}&sy={sy}&txtsessionyear={sy}&txtbillnumber={bill}'
TERMS = ('cannabi', 'marijuana', 'marihuana', 'hemp')
DELAY = 11  # robots.txt crawl-delay
FIRST_YEAR = 2017
VOTE_TEXT = {'yea': 'Yea', 'nay': 'Nay', 'excused': 'Excused', 'not voting': 'Not voting', 'absent': 'Absent', 'present': 'Present',
             'presiding': 'Not voting'}  # the Speaker presiding does not vote
PARTY = {'republican': 'R', 'democrat': 'D', 'democratic': 'D', 'libertarian': 'L', 'independent': 'I'}
PASSAGE = re.compile(r'ought to pass|^\s*otp\b|\bconcur|conference (committee )?report|notwithstanding|override|overturn|'
                     r'third reading|final passage|\bpass\b', re.I)
NOT_PASSAGE = re.compile(r'non-?concur|not concur|reconsider|\btable\b|refer|recommit|postpone|interim study|floor amendment|'
                         r'^\s*amendment|amendment adopted|special order|suspend|sustain|inexpedient', re.I)


def text_of(html):
    return re.sub(r'\s+', ' ', unescape(re.sub(r'<[^>]+>', ' ', html or '')).replace('\xa0', ' ')).strip()


def condensed(designation):
    """'HB1468-FN-A' -> ('HB1468', 'HB 1468')."""
    m = re.match(r'\s*([A-Z]+)\s*0*(\d+)', (designation or '').upper())
    return (f'{m[1]}{m[2]}', f'{m[1]} {m[2]}') if m else (None, None)


def parse_results(html):
    """Bills on a title-search results page: dicts with lsr, year, designation, title, statuses and whether roll calls exist."""
    out = []
    links = list(re.finditer(r'bill_docket\.aspx\?lsr=(\d+)&(?:amp;)?sy=(\d{4})', html, re.I))
    for i, m in enumerate(links):
        end = links[i + 1].start() if i + 1 < len(links) else len(html)
        seg = html[m.start():end]
        text = vc.strip_tags('<a href="' + seg)
        flat = ' '.join(text.split())
        num = re.search(r'(?:Docket|Status|History) for\s+([A-Z]{2,5}\s?\d+(?:-[A-Z]+)*)', flat)
        if not num:  # the heading just before the first link
            before = ' '.join(vc.strip_tags(html[max(0, m.start() - 600):m.start()]).split())
            num = re.search(r'([A-Z]{2,5}\d+(?:-[A-Z]+)*)(?!.*[A-Z]{2,5}\d)', before)
        title = re.search(r'Title:\s*(.*?)\s*(?:G-Status:|House Status:|Senate Status:|Next/Last|$)', flat)

        def status(label, flat=flat):
            s = re.search(re.escape(label) + r'\s*(.*?)\s*(?:House Status:|Senate Status:|Next/Last Comm:|Next/Last Hearing:|$)', flat)
            return (s[1].strip() or None) if s else None
        out.append({'lsr': m[1], 'year': int(m[2]), 'designation': num[1].replace(' ', '') if num else None,
                    'title': re.sub(r'^\(New Title\)\s*', '', title[1]).strip() if title else '',
                    'raw_title': title[1].strip() if title else '',
                    'g_status': status('G-Status:'), 'house_status': status('House Status:'), 'senate_status': status('Senate Status:'),
                    'has_roll_calls': bool(re.search(r'Billstatus_billrollcalls\.aspx\?lsr=' + m[1] + r'&(?:amp;)?sy=' + m[2] + r'\b',
                                                     html, re.I))})
    return out


def parse_rollcall_list(html, base_url):
    """Roll-call detail links on a bill's roll-call page: list of (absolute url, vote#, year, chamber, lsr)."""
    out, seen = [], set()
    for href in re.findall(r'href="([^"]*billstatus_rcdetails\.aspx\?[^"]*)"', html, re.I):
        href = unescape(href)
        q = {k.lower(): v[0] for k, v in parse_qs(urlsplit(href).query).items()}
        key = (q.get('vs'), q.get('sy'), q.get('lb'))
        if not q.get('vs') or key in seen:
            continue
        seen.add(key)
        out.append((urljoin(base_url, href), int(q['vs']), int(q.get('sy') or 0), (q.get('lb') or '').upper(), q.get('lsr')))
    return out


def dd(html, label):
    m = re.search(r'<dt>\s*' + re.escape(label) + r'\s*</dt>\s*<dd>(.*?)</dd>', html, re.S | re.I)
    if not m:
        return None
    return text_of(re.sub(r'<span class="visually-hidden">.*?</span>', '', m[1], flags=re.S))


def parse_details(html):
    """One roll call: date, vote number, motion, printed totals and each member's row."""
    rows = []
    body = re.search(r'<tbody>(.*?)</tbody>', html, re.S | re.I)
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', body[1] if body else '', re.S | re.I):
        th = re.search(r'<th[^>]*>(.*?)</th>', tr, re.S | re.I)
        tds = [text_of(t) for t in re.findall(r'<td[^>]*>(.*?)</td>', tr, re.S | re.I)]
        if not th or len(tds) < 4:
            continue
        member = re.search(r'member\.aspx\?member=(\d+)', th[1], re.I)
        rows.append({'name': text_of(th[1]), 'party': tds[0] or None, 'county': tds[1] or None, 'district': tds[2] or None,
                     'vote': tds[3], 'member_id': member[1] if member else None,
                     'page': unescape(re.search(r'href="([^"]+)"', th[1])[1]) if re.search(r'href="([^"]+)"', th[1]) else None})
    tally = {}
    for label in ('Yeas', 'Nays', 'Present', 'Not Voting', 'Absent', 'Excused'):
        v = dd(html, label)
        if v and re.match(r'\d+', v):
            tally[label.lower().replace(' ', '_')] = int(re.match(r'\d+', v)[0])
    caption = re.search(r'<caption>(.*?)</caption>', html, re.S | re.I)
    return {'date': dd(html, 'Vote Date'), 'vote_no': dd(html, 'Vote #'), 'motion': dd(html, 'Question / Motion'),
            'tally': tally, 'caption': text_of(caption[1]) if caption else None, 'rows': rows}


def mdy(text):
    m = re.search(r'(\d{1,2})/(\d{1,2})/(\d{4})', text or '')
    return f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}' if m else None


def passage_of(motion):
    m = motion or ''
    return bool(PASSAGE.search(m)) and not NOT_PASSAGE.search(m)


def display_name(name):
    """'Perkins Kwoka, Rebecca' -> 'Rebecca Perkins Kwoka'."""
    if ',' not in (name or ''):
        return name
    last, first = name.split(',', 1)
    return f'{first.strip()} {last.strip()}'.strip()


def district_of(ch, county, number):
    if not number:
        return None
    n = number.lstrip('0') or number
    if ch == 'S':
        return f'Senate District {n}'
    return f'{county} District {n}' if county else f'House District {n}'


def roll_from(bill, ch, url, det):
    """A build_record roll call and the people it names."""
    names = [vc.slug(r['name']) for r in det['rows']]
    dup = {n for n in names if names.count(n) > 1}
    votes, people, unknown = [], {}, []
    for r in det['rows']:
        vote = VOTE_TEXT.get(r['vote'].strip().lower())
        if not vote:
            unknown.append(r['vote'])
            continue
        s = vc.slug(r['name'])
        key = f'{ch}-{s}' + (f"-{vc.slug(r['county'] or '')}-{r['district'] or ''}" if s in dup else '')
        votes.append((key, vote))
        people[key] = {'name': display_name(r['name']), 'last_name': r['name'].split(',')[0].strip(),
                       'party': PARTY.get((r['party'] or '').lower(), r['party']), 'party_name': r['party'],
                       'district': district_of(ch, r['county'], r['district']), 'role': vc.CHAMBER_ROLE[ch],
                       'legislator_name': r['name'], 'county': r['county'], 'district_number': r['district'],
                       'member_id': r['member_id'], 'profile_link': r['page']}
    if unknown:
        print(f'NH: vote texts not in the mapping, left out on {url}: {sorted(set(unknown))}')
    year = bill['year']
    rc = {'session_name': f'{year} Session', 'year_start': year, 'year_end': year, 'bill': bill['bill'], 'title': bill['title'],
          'bill_link': bill['link'], 'status': bill.get('g_status'), 'date': mdy(det['date']), 'chamber': ch, 'committee': None,
          'motion': det['motion'] or '', 'source': url, 'votes': votes, 'passage': passage_of(det['motion']),
          'tally': det['tally'] or None, 'seq': det['vote_no'] or ''}
    return rc, people


def previous(path):
    """Roll calls and people of an earlier run, rebuilt into build_record's input."""
    try:
        rec = json.loads(path.read_text(encoding='utf-8'))
    except Exception:  # noqa: BLE001  (first run)
        return {}, {}
    pre = f"{rec.get('state', 'NH')}-"
    bills = {b['bill_id']: b for b in rec.get('bills', [])}
    years = {s['session_name']: (s.get('year_start'), s.get('year_end')) for s in rec.get('sessions', [])}
    rolls = {}
    for r in rec.get('roll_calls', []):
        b = bills.get(r['bill_id'], {})
        ys, ye = years.get(r['session_name'], (None, None))
        rolls[r['source_file']] = {
            'session_name': r['session_name'], 'year_start': ys, 'year_end': ye, 'bill': r['bill_number'], 'title': b.get('title'),
            'bill_link': b.get('state_link'), 'status': b.get('status'), 'date': r['date'], 'chamber': r['chamber'],
            'committee': None, 'motion': r.get('desc', '').split(': ', 1)[-1], 'source': r['source_file'],
            'passage': r.get('is_passage', False), 'passed': r.get('passed'), 'result': r.get('vote_result'),
            'tally': r.get('printed_tally'), 'seq': r['roll_call_id'].rsplit('|', 1)[-1],
            'votes': [(v['people_id'][len(pre):], v['vote_text']) for v in r.get('votes', [])]}
    people = {pid[len(pre):]: {k: v for k, v in p.items() if k not in ('people_id', 'source_session')}
              for pid, p in rec.get('people', {}).items()}
    return rolls, people


def run(minutes, first_year=FIRST_YEAR, old=None):
    old_rolls, old_people = old if old is not None else previous(vc.OUT / 'NH.json')
    by_bill = {}
    for url, rc in old_rolls.items():
        by_bill.setdefault(rc.get('bill_link'), []).append(url)
    f = vc.Fetcher(delay=DELAY)
    deadline = time.time() + minutes * 60
    this_year = date.today().year
    bills = {}
    for term in TERMS:
        url = SEARCH.format(term=quote(term))
        try:
            found = parse_results(f.text(url))
        except Exception as e:  # noqa: BLE001
            print(f'NH: title search "{term}" not read ({e})')
            continue
        for b in found:
            if b['year'] < first_year or not b['designation'] or not vc.CANNABIS.search(b['title']):
                continue
            key, label = condensed(b['designation'])
            b.update(key=key, bill=label, search=url,
                     link=BILL_PAGE.format(lsr=b['lsr'], sy=b['year'], bill=key))
            bills.setdefault((b['year'], b['lsr']), b)
    print(f'NH: {len(bills)} cannabis bills from {first_year} on, {sum(b["has_roll_calls"] for b in bills.values())} with roll calls')
    rolls, people, designations = {}, {}, {}
    for (year, lsr), b in sorted(bills.items(), reverse=True):
        designations[(f'{year} Session', b['bill'])] = b['designation']
        if not b['has_roll_calls']:
            continue
        known = by_bill.get(b['link'], [])
        if known and year < this_year - 1:  # an old bill whose roll calls an earlier run read
            for u in known:
                rolls[u] = old_rolls[u]
            continue
        if time.time() > deadline:
            for u in known:
                rolls[u] = old_rolls[u]
            print(f"NH: time budget reached at {b['bill']} ({year}); the rest is read on the next run")
            continue
        list_url = ROLLCALLS.format(lsr=lsr, sy=year, bill=b['key'])
        try:
            details = parse_rollcall_list(f.text(list_url), list_url)
        except Exception as e:  # noqa: BLE001
            print(f"NH {year} {b['bill']}: roll-call list not read ({e})")
            for u in known:
                rolls[u] = old_rolls[u]
            continue
        for url, vs, sy, ch, _ in details:
            if url in old_rolls:
                rolls[url] = old_rolls[url]
                continue
            if ch not in ('H', 'S'):
                continue
            try:
                det = parse_details(f.text(url))
            except Exception as e:  # noqa: BLE001
                print(f"NH {year} {b['bill']} {ch} vote {vs}: not read ({e})")
                continue
            if not det['rows']:
                print(f"NH {year} {b['bill']} {ch} vote {vs}: no member rows on {url}")
                continue
            rc, ppl = roll_from(b, ch, url, det)
            rolls[url] = rc
            for k, p in ppl.items():
                people.setdefault(k, p)
    for rc in rolls.values():
        for key, _ in rc['votes']:
            if key not in people and key in old_people:
                people[key] = old_people[key]
    return list(rolls.values()), people, designations, f.log


EXTRA_PEOPLE = ('party_name', 'legislator_name', 'county', 'district_number', 'member_id', 'profile_link')


def record(rolls, people, designations, log):
    rec = vc.build_record('NH', rolls, people, SOURCE, RULES, retrievals=log)
    for pid, p in rec['people'].items():
        extra = people.get(pid[len('NH-'):]) or {}
        for k in EXTRA_PEOPLE:
            if extra.get(k):
                p[k] = extra[k]
    for b in rec['bills']:
        if designations.get((b['session_name'], b['bill_number'])):
            b['designation'] = designations[(b['session_name'], b['bill_number'])]
    return rec


SOURCE = {'name': 'New Hampshire General Court: bill status and roll calls on gc.nh.gov',
          'url': 'https://gc.nh.gov/nhgcrollcalls/',
          'note': 'The General Court’s own bill-status pages; every roll call links to its roll-call page, which gives each '
                  'member’s party, county and district. Committee votes are reported as totals only and are not listed. The '
                  'site notes that official voting records come from each chamber’s Clerk.'}
RULES = {'vote_codes': 'Roll-call pages print Yea, Nay, Excused and Not Voting (and Present or Absent where shown; "Presiding" for the Speaker in the chair is shown as Not voting; a blank entry is left out); they are '
                       'kept as printed (Not Voting = Not voting). The printed summary counts Excused members as Absent.',
         'passage': 'floor votes on Ought to Pass (with or without amendment), concurrence, conference committee reports and '
                    'veto overrides; motions to table, refer, postpone, send to interim study, reconsider, floor amendments and '
                    'Inexpedient to Legislate are listed as other votes',
         'sessions': 'one session per year, as the General Court numbers its bills'}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--minutes', type=float, default=45, help='stop fetching after this many minutes and write what was read')
    ap.add_argument('--from-year', type=int, default=FIRST_YEAR)
    a = ap.parse_args(argv)
    rolls, people, designations, log = run(a.minutes, a.from_year)
    return vc.write('NH', record(rolls, people, designations, log))


if __name__ == '__main__':
    sys.exit(main())

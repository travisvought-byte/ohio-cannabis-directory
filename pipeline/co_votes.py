"""Colorado cannabis roll calls from the General Assembly's own site (leg.colorado.gov), with no key. Writes
data/state-votes/CO.json through pipeline.votes_common. Owner direction, December 12, 2026. Run in GitHub Actions.

Pages used (robots.txt allows them; it disallows journals, calendars and file downloads, which are not used):
- Bill search (/bills/bill-search?page=N): every bill, resolution and memorial, 25 a page, newest session first, each
  with its session, short title, long title and bill page.
- Each cannabis bill's page (/bills/sb24-076): its Votes tab links every floor vote (/bill_votes/<id>) and its
  Committees tab links every committee vote (/committee_meeting_hearing_items/<item>/votes/<id>) under the meeting's
  date and committee name.
- Floor vote pages list each member by surname (an initial follows when two share one) with Yes, No, Absent, Excused
  or the Senate's Rule 17(c)/17(d) codes; committee vote pages list members by full name.
- The legislator list (/legislators), whose session selector gives each session's members with district and party.
  Printed names are matched to it within the same chamber and session; a name that matches no one, or more than one
  member, keeps its printed form with no party or district.
Floor votes before about 2020 may not be on the new site yet (the site says legacy sessions are being migrated);
whatever the bill pages link is read. A bill counts as a cannabis bill when its short or long title matches
votes_common.CANNABIS."""
import argparse
import re
import sys
import time
from datetime import date
from html import unescape
from urllib.parse import urlencode, urljoin

from pipeline import votes_common as vc

BASE = 'https://leg.colorado.gov'
SEARCH = BASE + '/bills/bill-search?page={}'
VOTE = {'yes': 'Yea', 'aye': 'Yea', 'no': 'Nay', 'absent': 'Absent', 'excused': 'Excused', '17c': 'Abstain',
        '17d': 'Present', 'oneseven-c': 'Abstain', 'oneseven-d': 'Present'}
PARTY = {'democrat': 'D', 'democratic': 'D', 'republican': 'R', 'independent': 'I', 'libertarian': 'L'}
BILL_HREF = re.compile(r'''href=["'](?:https?://(?:www\.)?leg\.colorado\.gov)?/bills/([A-Za-z]{2,4}\d{2}[A-Za-z]?-\d+)["'][^>]*>\s*(.*?)\s*</a>''', re.S)
SESSION_LABEL = re.compile(r'((?:19|20)\d{2})\s+(Regular|Extraordinary)\s+Session')
OFFICERS = {'president', 'speaker'}


def clean(html):
    return re.sub(r'\s+', ' ', unescape(vc.strip_tags(html or ''))).strip()


def session_from_number(bill):
    """'HB24-1001' -> ('2024 Regular Session', 2024); 'HB24B-1001' -> extraordinary."""
    m = re.match(r'[A-Za-z]+(\d{2})([A-Za-z]?)-', bill)
    if not m:
        return None, None
    year = 2000 + int(m[1])
    return f"{year} {'Extraordinary' if m[2] else 'Regular'} Session", year


def parse_search_page(html):
    """Rows of one bill-search page: bill, short title, long title, session, page."""
    links = list(BILL_HREF.finditer(html))
    rows = []
    for i, m in enumerate(links):
        before = html[links[i - 1].end() if i else 0:m.start()]
        after = html[m.end():links[i + 1].start() if i + 1 < len(links) else len(html)]
        title = clean(m[2])
        if not title or re.fullmatch(r'[A-Za-z]{2,4}\d{2}[A-Za-z]?-\d+', title):
            continue
        labels = SESSION_LABEL.findall(clean(before))
        session, year = (f'{labels[-1][0]} {labels[-1][1]} Session', int(labels[-1][0])) if labels else session_from_number(m[1])
        long_title = re.search(r'LONG TITLE:\s*(.*?)(?:\s*LAST ACTION:|\s*SUBJECTS:|\s*SPONSORS:|$)', clean(after))
        rows.append({'bill': m[1].upper(), 'title': title, 'long_title': long_title[1] if long_title else None,
                     'session': session, 'year': year, 'url': urljoin(BASE + '/', f'/bills/{m[1]}')})
    total = re.search(r'Showing\s+[\d,]+\s*-\s*[\d,]+\s+of\s+([\d,]+)', clean(html))
    return rows, int(total[1].replace(',', '')) if total else None


def parse_bill_page(html, page_url):
    """Floor vote links and committee votes (date, committee, activity) from a bill page."""
    floor = []
    for m in re.finditer(r'''href=["']((?:https?://leg\.colorado\.gov)?/bill_votes/(\d+))["']''', html):
        url = urljoin(page_url, m[1])
        if url not in floor:
            floor.append(url)
    committee = []
    heads = [(m.start(), m[1], clean(m[2])) for m in
             re.finditer(r'aria-label="(\d{2}/\d{2}/\d{4})\s*\|\s*([^"(]+?)\s*(?:\(\d+\))?"', html)]
    for tr in re.finditer(r'(?is)<tr[^>]*>(.*?)</tr>', html):
        link = re.search(r'''href=["']((?:https?://leg\.colorado\.gov)?/committee_meeting_hearing_items/(\d+)/votes/(\d+))["']''', tr[1])
        if not link:
            continue
        head = [h for h in heads if h[0] < tr.start()]
        cells = re.findall(r'(?is)<td[^>]*>(.*?)</td>', tr[1])
        when, name = (head[-1][1], head[-1][2]) if head else (None, None)
        committee.append({'url': urljoin(page_url, link[1]), 'date': mdy(when), 'committee': unescape(name or '') or None,
                          'activity': clean(cells[0]) if cells else '', 'result': clean(cells[1]) if len(cells) > 1 else ''})
    return floor, committee


def mdy(text):
    m = re.search(r'(\d{2})/(\d{2})/(\d{4})', text or '')
    return f'{m[3]}-{m[1]}-{m[2]}' if m else None


def member_rows(html):
    """(printed name, vote text) for each member row of a floor or committee vote page."""
    out = []
    for tr in re.findall(r'(?is)<tr[^>]*>(.*?)</tr>', html):
        cells = re.findall(r'(?is)<td[^>]*>(.*?)</td>', tr)
        if len(cells) < 2:
            continue
        tag = re.search(r'class="vote-tag ([^"]+)"[^>]*>\s*([^<]*?)\s*<', tr)
        raw = (tag[2] or tag[1]) if tag else clean(cells[-1])
        vote = VOTE.get(raw.strip().lower())
        name = clean(cells[0])
        if vote and name and name.lower() not in VOTE:
            out.append((name, vote))
    return out


def parse_floor_page(html):
    out = {'bill': None, 'title': None, 'chamber': None, 'calendar': None, 'motion': None, 'date': None, 'tally': {},
           'votes': member_rows(html)}
    m = re.search(r'tag-heading-white[^>]*>\s*([A-Za-z]{2,4}\d{2}[A-Za-z]?-\d+)\s*<', html)
    out['bill'] = m[1] if m else None
    m = re.search(r'</div>\s*<h2>\s*(.*?)\s*</h2>\s*<h3>(.*?)</h3>', html, re.S)
    if m:
        out['title'] = clean(m[1])
        ch = clean(m[2]).lower()
        out['chamber'] = 'S' if 'senate' in ch else 'H' if 'house' in ch else None
    for label, key in (('Calendar', 'calendar'), ('Motion', 'motion'), ('Voted on', 'date')):
        m = re.search(rf'data-label="{label}"[^>]*>\s*<span>\s*(.*?)\s*</span>', html, re.S)
        if m:
            out[key] = clean(m[1])
    out['date'] = mdy(out['date']) or out['date']
    for n, label in re.findall(r'class="count-tag [^"]*">\s*(\d+)\s*</div>\s*<span[^>]*>\s*([^<]+?)\s*</span>', html):
        out['tally'][label.lower()] = int(n)
    return out


def floor_passage(calendar, motion):
    cal, mot = (calendar or '').lower(), (motion or '').lower()
    if re.search(r'amend', mot):
        return False
    return bool(re.search(r'third reading', cal) or re.search(r'repass|concur|conference committee|overrid|re-?adopt', f'{cal} {mot}'))


# ---- members ----
def parse_roster(html):
    """Members on the legislator list: slug, name ('Last, First'), chamber, district, party."""
    out = []
    for tr in re.findall(r'(?is)<tr[^>]*>(.*?)</tr>', html):
        link = re.search(r'''href=["'](?:https?://leg\.colorado\.gov)?/legislators/([a-z0-9-]+)["'][^>]*>\s*(.*?)\s*</a>''', tr, re.S)
        if not link:
            continue
        cells = [clean(c) for c in re.findall(r'(?is)<td[^>]*>(.*?)</td>', tr)]
        text = ' '.join(cells)
        chamber = 'S' if re.search(r'\bSenator\b', text) else 'H' if re.search(r'\bRepresentative\b', text) else None
        district = next((c for c in cells if re.fullmatch(r'\d{1,3}', c)), None)
        party = next((c for c in cells if c.lower() in PARTY or c.lower() in ('unaffiliated', 'green')), None)
        name = clean(link[2])
        last, _, first = name.partition(',')
        out.append({'slug': link[1], 'name': f'{first.strip()} {last.strip()}'.strip(), 'last_name': last.strip(),
                    'first_name': first.strip(), 'chamber': chamber, 'district': district, 'party_name': party})
    return out


def session_options(html):
    """{session label: url} from the legislator list's session selector, when it is a plain GET form."""
    out = {}
    for form in re.finditer(r'(?is)<form([^>]*)>(.*?)</form>', html):
        attrs, body = form[1], form[2]
        if re.search(r'method=["\']?post', attrs, re.I):
            continue
        action = re.search(r'action=["\']([^"\']*)', attrs)
        for sel in re.finditer(r'(?is)<select[^>]*name=["\']([^"\']+)["\'][^>]*>(.*?)</select>', body):
            for value, label in re.findall(r'(?is)<option[^>]*value=["\']([^"\']*)["\'][^>]*>\s*(.*?)\s*</option>', sel[2]):
                label = clean(label)
                if SESSION_LABEL.search(label) and value:
                    out[label] = urljoin(BASE + '/legislators', (action[1] if action else '/legislators') or '/legislators') + \
                        '?' + urlencode({sel[1]: unescape(value)})
    return out


def match(printed, chamber, roster):
    """The one roster member a printed name stands for, or None. 'Pelton B.' = surname Pelton, first initial B;
    'James Coleman' = full name."""
    name = printed.strip()
    same = [m for m in roster if m['chamber'] == chamber] or roster
    full = [m for m in same if m['name'].lower() == name.lower()]
    if len(full) == 1:
        return full[0]
    m = re.match(r'^(.*?)(?:,)?\s+([A-Z])\.$', name)
    last, initial = (m[1], m[2]) if m else (name, None)
    hits = [p for p in same if p['last_name'].lower() == last.lower()
            and (not initial or p['first_name'][:1].upper() == initial)]
    return hits[0] if len(hits) == 1 else None


class Run:
    def __init__(self, delay, budget_minutes):
        self.f = vc.Fetcher(delay=delay)
        self.deadline = time.time() + budget_minutes * 60
        self.notes, self.rosters, self.roster_urls = [], {}, None
        self.people, self.rolls = {}, []

    def late(self, what):
        if time.time() > self.deadline:
            self.notes.append({'skipped': what, 'reason': 'time budget used up'})
            return True
        return False

    def bills(self, to_year):
        found, page, total = {}, 1, None
        while page < 600 and not self.late(SEARCH.format(page)):
            try:
                rows, t = parse_search_page(self.f.text(SEARCH.format(page)))
            except Exception as e:  # noqa: BLE001
                print(f'CO search page {page} failed: {e}')
                page += 1
                if page > 5 and not found:
                    break
                continue
            total = total or t
            if not rows:
                break
            for r in rows:
                if r['year'] and vc.FROM_YEAR <= r['year'] <= to_year and \
                        vc.CANNABIS.search(f"{r['title']} {r['long_title'] or ''}"):
                    found.setdefault(r['bill'], r)
            if all((r['year'] or 9999) < vc.FROM_YEAR for r in rows) or (total and page * 25 >= total):
                break
            page += 1
        print(f'CO: {page} search pages read, {len(found)} cannabis bills by title')
        return sorted(found.values(), key=lambda r: (r['year'], r['bill']), reverse=True)

    def roster(self, session):
        if session in self.rosters:
            return self.rosters[session]
        if self.roster_urls is None:
            self.roster_urls = {}
            try:
                html = self.f.text(BASE + '/legislators')
                self.roster_urls = session_options(html)
                current = re.search(r'(?is)<option[^>]*selected[^>]*>\s*(.*?)\s*</option>', html)
                if current and SESSION_LABEL.search(clean(current[1])):
                    self.rosters[clean(current[1])] = parse_roster(html)
            except Exception as e:  # noqa: BLE001
                print(f'CO legislator list failed: {e}')
            if session in self.rosters:
                return self.rosters[session]
        url = self.roster_urls.get(session)
        rows = []
        if url and not self.late(url):
            try:
                rows = parse_roster(self.f.text(url))
            except Exception as e:  # noqa: BLE001
                print(f'CO legislator list for {session} failed: {e}')
        self.rosters[session] = rows
        return rows

    def key_for(self, printed, chamber, session, year, surname_only=True):
        if printed.lower() in OFFICERS:
            key = f'{chamber}-{vc.slug(printed)}-{year}'
            self.people.setdefault(key, {'name': printed, 'last_name': None, 'party': None, 'district': None,
                                         'role': 'Senate President' if chamber == 'S' else 'Speaker of the House'})
            return key
        hit = match(printed, chamber, self.roster(session))
        if hit:
            key = hit['slug']
            pn = (hit.get('party_name') or '')
            self.people.setdefault(key, {'name': hit['name'], 'last_name': hit['last_name'],
                                         'party': PARTY.get(pn.lower(), pn or None),
                                         'district': f"{hit['chamber'] or chamber}D-{hit['district']}" if hit.get('district') else None,
                                         'role': 'Sen' if (hit['chamber'] or chamber) == 'S' else 'Rep'})
            return key
        key = f'{chamber}-{vc.slug(printed)}'
        last = re.sub(r',?\s+[A-Z]\.$', '', printed).strip() if surname_only else None
        self.people.setdefault(key, {'name': printed, 'last_name': last, 'party': None, 'district': None,
                                     'role': {'S': 'Sen', 'H': 'Rep'}.get(chamber, 'Legislator')})
        return key

    def add(self, b, chamber, date_, committee, motion, url, printed_votes, passage, tally, seq):
        votes = [(self.key_for(n, chamber, b['session'], b['year'], committee is None), v) for n, v in printed_votes]
        self.rolls.append({'session_name': b['session'], 'year_start': b['year'], 'year_end': b['year'], 'bill': b['bill'],
                           'title': b['title'], 'bill_link': b['url'], 'date': date_, 'chamber': chamber,
                           'committee': committee, 'motion': motion, 'source': url, 'votes': votes, 'passage': passage,
                           'tally': tally or None, 'seq': seq})

    def run(self, to_year, committees=True):
        bills = self.bills(to_year)
        pending = []
        for b in bills:  # floor votes first, newest sessions first
            if self.late(b['url']):
                break
            try:
                floor, comm = parse_bill_page(self.f.text(b['url']), b['url'])
            except Exception as e:  # noqa: BLE001
                print(f"CO {b['bill']}: bill page failed: {e}")
                continue
            pending.append((b, comm))
            for url in floor:
                if self.late(url):
                    break
                try:
                    v = parse_floor_page(self.f.text(url))
                except Exception as e:  # noqa: BLE001
                    print(f"CO {b['bill']}: floor vote failed: {e}")
                    continue
                if not v['votes'] or not v['chamber']:
                    continue
                motion = ' - '.join(p for p in (v['calendar'], v['motion']) if p)
                self.add(b, v['chamber'], v['date'], None, motion, url, v['votes'],
                         floor_passage(v['calendar'], v['motion']), v['tally'], url.rsplit('/', 1)[-1])
        if not committees:
            return
        for b, comm in pending:
            for c in comm:
                if re.search(r'without objection', c['result'] or '', re.I):
                    continue  # no roll call was taken
                if self.late(c['url']):
                    return
                try:
                    votes = member_rows(self.f.text(c['url']))
                except Exception as e:  # noqa: BLE001
                    print(f"CO {b['bill']}: committee vote failed: {e}")
                    continue
                if not votes:
                    continue
                name = c['committee'] or ''
                chamber = 'S' if name.lower().startswith('senate') else 'H' if name.lower().startswith('house') else 'J'
                self.add(b, chamber, c['date'], name or 'Committee', c['activity'], c['url'], votes, False, None,
                         c['url'].rsplit('/', 1)[-1])


SOURCE = {'name': 'Colorado General Assembly (leg.colorado.gov)', 'url': BASE + '/',
          'note': 'Floor and committee roll calls from the General Assembly’s own vote pages, linked from each bill’s page. '
                  'Floor votes list surnames only; party and district come from the session’s legislator list when a '
                  'name matches exactly one member of that chamber, and are blank otherwise (including the presiding officer, '
                  'shown as President or Speaker). Floor votes from sessions before about 2020 may not be on the new site yet.'}
RULES = {'vote_codes': 'Yes = Yea, No = Nay, Absent = Absent, Excused = Excused, Senate Rule 17(c) (personal interest, '
                       'not voting) = Abstain, Senate Rule 17(d) (present but refusing to vote) = Present.',
         'passage': 'Floor votes on third reading, repassage, concurrence in the other chamber’s amendments, conference '
                    'committee reports and veto overrides; amendment votes and committee votes are not passage votes.',
         'party': 'Democrat = D, Republican = R; other labels as printed.'}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--budget-minutes', type=float, default=40)
    ap.add_argument('--delay', type=float, default=1.0)
    ap.add_argument('--to-year', type=int, default=date.today().year)
    ap.add_argument('--no-committees', action='store_true')
    a = ap.parse_args(argv)
    run = Run(a.delay, a.budget_minutes)
    run.run(a.to_year, not a.no_committees)
    rec = vc.build_record('CO', run.rolls, run.people, SOURCE, RULES, run.f.log + run.notes)
    return vc.write('CO', rec)


if __name__ == '__main__':
    sys.exit(main())

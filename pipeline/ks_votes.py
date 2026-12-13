"""Kansas cannabis roll calls from the Kansas Legislature's own site (kslegislature.gov), with no key. Writes
data/state-votes/KS.json through pipeline.votes_common. Owner direction, December 12, 2026. Run in GitHub Actions.

Two eras, because the Legislature moved to a new site for the 2023-2024 biennium:
- 2017-2022 (old HTML archive, /li_2018/, /li_2020/, /li_2022/ and the special sessions /li_2020s/, /li_2021s/): each
  biennium's bill list page loads a data file (m/js/data/bills_li_2018.js) with every bill's number, short title and
  page. Each cannabis bill's page (/li_2022/b2021_22/measures/sb158/) has a history table whose roll-call rows link to
  a vote page (/li_2022/b2021_22/measures/vote_view/je_.../) listing every member under Yea, Nay, Present but not
  Voting, Absent and Not Voting, and Not Voting, each linked to the member's page by member id (rep_alcala_john_1).
  Party and district come from the member's page ("District 57 - Democrat").
- 2023 on (new site): the Legislature's public API (/api/v1/, no key; anonymous use is limited to 30 requests a
  minute, so requests are spaced 2.1 seconds apart). measures/ gives every bill with its short and long title,
  votes/?bill_no= the roll calls on a bill, and legislators/ the members with party, district and county. Member votes
  come from the vote detail (votes/<apn>/) when it answers, otherwise from each member's
  legislators/<kpid>/voting-record/.

Member ids (kpid) are the same in both eras, so a member keeps one key. Committee votes are not published as roll
calls. A bill counts as a cannabis bill when its title matches votes_common.CANNABIS."""
import argparse
import json
import re
import sys
import time
from datetime import date, datetime
from html import unescape
from urllib.parse import urlencode, urljoin

from pipeline import votes_common as vc

BASE = 'https://www.kslegislature.gov'
API = BASE + '/api/v1/'
HTML_BIENNIA = (('li_2018', 'b2017_18', 2017, 2018), ('li_2020', 'b2019_20', 2019, 2020), ('li_2022', 'b2021_22', 2021, 2022))
SPECIALS = (('li_2020s', 2020), ('li_2021s', 2021))
API_FROM = 2023
HTML_VOTE = {'yea': 'Yea', 'nay': 'Nay', 'present but not voting': 'Present', 'absent and not voting': 'Absent',
             'not voting': 'Not voting'}
API_VOTE = {'yea': 'Yea', 'yes': 'Yea', 'aye': 'Yea', 'nay': 'Nay', 'no': 'Nay', 'present': 'Present',
            'present_but_not_voting': 'Present', 'present_not_voting': 'Present', 'absent': 'Absent',
            'absent_and_not_voting': 'Absent', 'absent_not_voting': 'Absent', 'not_voting': 'Not voting',
            'excused': 'Excused'}
PARTY = {'democrat': 'D', 'democratic': 'D', 'republican': 'R', 'independent': 'I', 'libertarian': 'L'}
PASSAGE = re.compile(r'final action|conference committee report|concur|overrid|veto', re.I)
NOT_PASSAGE = re.compile(r'committee of the whole|amendment by|motion to (table|reconsider|refer|re-?refer|strike)', re.I)
CHAMBER = {'house': 'H', 'senate': 'S'}


def passage(motion):
    return bool(PASSAGE.search(motion or '')) and not NOT_PASSAGE.search(motion or '')


def bill_label(raw):
    """'sb158', 'SB158' or 'SB 158' -> 'SB 158'."""
    m = re.match(r'\s*([A-Za-z]+)\s*0*(\d+)\s*$', raw or '')
    return f'{m[1].upper()} {m[2]}' if m else (raw or '').strip().upper()


def _js_str(s):
    try:
        return json.loads('"' + s + '"')
    except ValueError:
        return s


def parse_measure_list(text, base=BASE):
    """Bills from a bill-list data file (measures_data = [{measures_url, billno, display_text}, ...]) or from plain
    links on a list page. Returns {bill_label: {'bill', 'title', 'url'}}."""
    out = {}
    for obj in re.findall(r'\{[^{}]*\}', text):
        url = re.search(r'''["']?measures_url["']?\s*:\s*(["'])((?:\\.|(?!\1).)*)\1''', obj)
        disp = re.search(r'''["']?display_text["']?\s*:\s*(["'])((?:\\.|(?!\1).)*)\1''', obj)
        if not (url and disp):
            continue
        add_measure(out, _js_str(url[2]), unescape(_js_str(disp[2])), base)
    for href, label in re.findall(r'<a[^>]+href="([^"]*/measures/[a-z]+\d+/)"[^>]*>\s*([^<]+?)\s*</a>', text, re.I):
        add_measure(out, href, unescape(label), base)
    return out


def add_measure(out, href, display, base):
    m = re.match(r'\s*([A-Za-z]+\s?\d+)\s*-\s*(.+)$', display, re.S)
    if not m:
        return
    bill = bill_label(m[1])
    out.setdefault(bill, {'bill': bill, 'title': re.sub(r'\s+', ' ', m[2]).strip(), 'url': urljoin(base + '/', href)})


def data_scripts(html):
    """The bill-list data files a list page loads (not the members lists)."""
    return [s for s in re.findall(r'src="([^"]*/js/data/[^"]+\.js)"', html) if 'member' not in s]


def parse_bill_page(html, page_url):
    """Short title and the history rows that link a roll call."""
    title = None
    m = re.search(r'Short Title</h3>\s*<p[^>]*>(.*?)</p>', html, re.S)
    if m:
        title = re.sub(r'\s+', ' ', vc.strip_tags(m[1])).strip()
    rows = []
    for tr in re.findall(r'(?s)<tr>((?:(?!<tr>).)*?vote_view.*?)</tr>', html):
        cells = re.findall(r'(?s)<td[^>]*>(.*?)</td>', tr)
        href = re.search(r'href="([^"]*vote_view/[^"]+)"', tr)
        if len(cells) < 3 or not href:
            continue
        rows.append({'date': vc.strip_tags(cells[0]), 'chamber': vc.strip_tags(cells[1]),
                     'action': re.sub(r'\s+', ' ', vc.strip_tags(cells[2])), 'url': urljoin(page_url, href[1])})
    return title, rows


def parse_vote_page(html):
    """A vote_view page: chamber, motion, date, member votes by member id, printed totals."""
    head = re.search(r'<h3>\s*(House|Senate)\s+-\s+(.*?)\s+-\s+(\d{2})/(\d{2})/(\d{4})\s*</h3>', html, re.S)
    out = {'chamber': None, 'motion': None, 'date': None, 'votes': [], 'names': {}, 'tally': {}}
    if head:
        out['chamber'] = CHAMBER[head[1].lower()]
        out['motion'] = re.sub(r'\s+', ' ', unescape(head[2])).strip()
        out['date'] = f'{head[5]}-{head[3]}-{head[4]}'
    parts = re.split(r'<h3>\s*([A-Za-z ]+?)\s+-\s+\((\d+)\):\s*</h3>', html)
    for i in range(1, len(parts) - 2, 3):
        label, count, body = parts[i].strip().lower(), int(parts[i + 1]), parts[i + 2]
        vote = HTML_VOTE.get(label)
        if not vote:
            continue
        out['tally'][label] = count
        body = re.split(r'<h3|</div', body)[0]
        for kpid, name in re.findall(r'href="[^"]*/members/([a-z0-9_]+)/"[^>]*>\s*([^<]*?)\s*</a>', body):
            out['votes'].append((kpid, vote))
            out['names'][kpid] = name.rstrip(', ').strip()
    return out


def parse_member_page(html):
    text = vc.strip_tags(html)
    # the header is the name line straight above "District 57 - Democrat"
    head = re.search(r'^(Representative|Senator)\s+([^\n]+)\n\s*District\s+(\d+)\s*-\s*([A-Za-z]+)', text, re.M)
    if head:
        return {'name': head[2].strip(), 'title': head[1], 'district': head[3], 'party_name': head[4]}
    name = None
    dist = re.search(r'District\s+(\d+)\s*-\s*([A-Za-z]+)', text)
    return {'name': name[2].strip() if name else None, 'title': name[1] if name else None,
            'district': dist[1] if dist else None, 'party_name': dist[2] if dist else None}


def district_code(kpid, number):
    if not number:
        return None
    return f"{'S' if kpid.startswith('sen_') else 'H'}D-{int(number) if str(number).isdigit() else number}"


def person_from(kpid, info, printed=None):
    """people[kpid] from a member page or an API legislator row."""
    party_name = info.get('party_name') or info.get('party')
    last = info.get('last_name')
    if not last and printed:
        last = re.sub(r'^[A-Z]\.\s*', '', printed).strip()
    return {'name': info.get('full_name') or info.get('name') or printed or kpid, 'last_name': last,
            'party': PARTY.get((party_name or '').lower(), party_name or None),
            'district': district_code(kpid, info.get('district')), 'role': 'Sen' if kpid.startswith('sen_') else 'Rep',
            'county': info.get('county')}


def api_date(row):
    m = re.search(r'day\d+_(\d{4})(\d{2})(\d{2})', row.get('apn') or '')
    if m:
        return f'{m[1]}-{m[2]}-{m[3]}'
    when = (row.get('journal_element') or {}).get('occurred') or row.get('occurred') or ''
    try:
        from zoneinfo import ZoneInfo
        dt = datetime.fromisoformat(when.replace('Z', '+00:00'))
        return dt.astimezone(ZoneInfo('America/Chicago')).date().isoformat()
    except Exception:  # noqa: BLE001
        return when[:10]


def detail_votes(obj):
    """Member votes from a vote detail answer, whatever its exact shape: lists under vote-category keys (of kpids,
    names or member objects), or a list of member objects that each carry a stance."""
    out = []

    def member_key(m):
        if isinstance(m, str):
            return m
        if isinstance(m, dict):
            return m.get('kpid') or m.get('member') or m.get('legislator') or m.get('full_name') or m.get('name')
        return None

    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                cat = API_VOTE.get(str(k).lower())
                if cat and isinstance(v, list):
                    out.extend((member_key(m), cat) for m in v if member_key(m))
                else:
                    walk(v)
        elif isinstance(node, list):
            for m in node:
                if isinstance(m, dict) and (m.get('stance') or m.get('vote')) and member_key(m):
                    cat = API_VOTE.get(str(m.get('stance') or m.get('vote')).lower().replace(' ', '_'))
                    if cat:
                        out.append((member_key(m), cat))
                else:
                    walk(m)
    walk(obj)
    return out


def to_kpid(key, chamber, legislators):
    """A vote detail may name members instead of giving their kpid: map a full name, or a surname held by one member
    of that chamber, to the kpid; anything else is kept as given."""
    if re.fullmatch(r'(rep|sen)_[a-z0-9_]+', key):
        return key
    pool = [(k, r) for k, r in legislators.items() if CHAMBER.get((r.get('chamber') or '').lower()) == chamber]
    for field in ('full_name', 'last_name'):
        hits = [k for k, r in pool if (r.get(field) or '').lower() == key.strip().lower()]
        if len(hits) == 1:
            return hits[0]
    return key


class Run:
    def __init__(self, budget_minutes=40):
        self.html = vc.Fetcher(delay=1.0)
        self.api = vc.Fetcher(delay=2.1)
        self.deadline = time.time() + budget_minutes * 60
        self.rolls, self.people, self.printed, self.notes = [], {}, {}, []
        self.member_seen = {}  # kpid -> (year, li, biennium) of the newest roll call it appears on

    def late(self, what):
        if time.time() > self.deadline:
            self.notes.append({'skipped': what, 'reason': 'time budget used up'})
            return True
        return False

    def api_json(self, path, params=None):
        url = path if path.startswith('http') else API + path
        if params:
            url += ('&' if '?' in url else '?') + urlencode(params)
        return json.loads(self.api.text(url, headers={'Accept': 'application/json'})), url

    def api_list(self, path, params):
        data, url = self.api_json(path, params)
        rows = data.get('results', []) if isinstance(data, dict) else list(data)
        nxt = data.get('next') if isinstance(data, dict) else None
        while nxt and nxt.startswith(BASE) and not self.late(nxt):
            data, _ = self.api_json(nxt)
            rows += data.get('results', [])
            nxt = data.get('next')
        return rows, url

    # ---- 2017-2022: old HTML archive ----
    def html_session(self, li, bcode, sname, y0, y1):
        root = f'{BASE}/{li}/{bcode}/measures/'
        bills = {}
        for page in ('bills/', 'resos/'):
            if self.late(root + page):
                return
            try:
                html = self.html.text(root + page)
            except Exception as e:  # noqa: BLE001
                print(f'KS {sname}: list {page} failed: {e}')
                continue
            bills.update(parse_measure_list(html))
            for src in data_scripts(html):
                try:
                    bills.update(parse_measure_list(self.html.text(urljoin(root + page, src))))
                except Exception as e:  # noqa: BLE001
                    print(f'KS {sname}: data file {src} failed: {e}')
        hits = [b for b in bills.values() if vc.CANNABIS.search(b['title'])]
        print(f'KS {sname}: {len(bills)} measures listed, {len(hits)} cannabis by title')
        for b in hits:
            if self.late(b['url']):
                break
            try:
                title, rows = parse_bill_page(self.html.text(b['url']), b['url'])
            except Exception as e:  # noqa: BLE001
                print(f"KS {sname} {b['bill']}: bill page failed: {e}")
                continue
            for seq, row in enumerate(rows):
                if self.late(row['url']):
                    break
                try:
                    v = parse_vote_page(self.html.text(row['url']))
                except Exception as e:  # noqa: BLE001
                    print(f"KS {sname} {b['bill']}: vote page failed: {e}")
                    continue
                if not v['votes']:
                    continue
                motion = v['motion'] or row['action']
                self.rolls.append({'session_name': sname, 'year_start': y0, 'year_end': y1, 'bill': b['bill'],
                                   'title': title or b['title'], 'bill_link': b['url'], 'date': v['date'],
                                   'chamber': v['chamber'] or CHAMBER.get(row['chamber'].lower()), 'committee': None,
                                   'motion': motion, 'source': row['url'], 'votes': v['votes'], 'seq': seq,
                                   'passage': passage(motion), 'tally': v['tally']})
                for kpid in dict(v['votes']):
                    self.printed.setdefault(kpid, v['names'].get(kpid))
                    year = int((v['date'] or '0')[:4] or 0)
                    if year > self.member_seen.get(kpid, (0,))[0]:
                        self.member_seen[kpid] = (year, li, bcode)

    def special_path(self, li):
        html = self.html.text(f'{BASE}/{li}/')
        m = re.search(rf'/{li}/(b[0-9a-z_]+)/measures/', html)
        return m[1] if m else None

    # ---- 2023 on: the API ----
    def api_biennium(self, bcode, y0, y1):
        sname = f'{y0}-{y1} Regular Sessions'
        if self.late(f'API {bcode}'):
            return
        try:
            measures, _ = self.api_list('measures/', {'biennium': bcode, 'limit': 1000})
        except Exception as e:  # noqa: BLE001
            print(f'KS {bcode}: measures failed: {e}')
            return
        bills = {}
        for m in measures:
            if m.get('biennium') not in (None, bcode):
                continue
            title = m.get('short_title') or m.get('long_title') or ''
            if vc.CANNABIS.search(f"{m.get('short_title') or ''} {m.get('long_title') or ''}"):
                bills.setdefault(m['bill_no'], title)
        print(f'KS {bcode}: {len(measures)} measure rows, {len(bills)} cannabis by title')
        rcs = []
        for bill_no, title in bills.items():
            if self.late(bill_no):
                break
            try:
                rows, url = self.api_list('votes/', {'bill_no': bill_no, 'biennium': bcode, 'limit': 1000})
            except Exception as e:  # noqa: BLE001
                print(f'KS {bcode} {bill_no}: votes failed: {e}')
                continue
            for r in rows:
                if r.get('bill_no') != bill_no or not (r.get('apn') or '').startswith(bcode):
                    continue
                je = r.get('journal_element') or {}
                motion = je.get('action_label') or r.get('motion') or ''
                rcs.append({'session_name': sname, 'year_start': y0, 'year_end': y1, 'bill': bill_label(bill_no),
                            'title': title, 'bill_link': f'{BASE}/li/{bcode}/measures/{bill_no.lower()}/',
                            'date': api_date(r), 'chamber': CHAMBER.get((r.get('chamber') or '').lower()), 'committee': None,
                            'motion': re.sub(r'\s+', ' ', motion).strip(' ;'), 'source': url, 'apn': r['apn'],
                            'bill_no': bill_no, 'seq': r.get('rcs_num') or '', 'passage': passage(motion),
                            'tally': r.get('tally'), 'votes': []})
        if not rcs:
            return
        legislators = {}
        try:
            for row in self.api_list('legislators/', {'biennium': bcode, 'limit': 1000})[0]:
                if row.get('kpid') and row.get('biennium') in (None, bcode):
                    legislators.setdefault(row['kpid'], row)
        except Exception as e:  # noqa: BLE001
            print(f'KS {bcode}: legislators failed: {e}')
        for kpid, row in legislators.items():
            self.people.setdefault(kpid, person_from(kpid, row))
        self.member_votes(bcode, rcs, legislators)
        for rc in rcs:
            if rc['votes']:
                self.rolls.append(rc)

    def member_votes(self, bcode, rcs, legislators):
        detail_ok = True
        for rc in rcs:
            if self.late(rc['apn']):
                return
            try:
                data, url = self.api_json(f"votes/{rc['apn']}/")
                votes = [(to_kpid(k, rc['chamber'], legislators), v) for k, v in detail_votes(data) if k]
            except Exception as e:  # noqa: BLE001
                print(f'KS {bcode}: vote detail not available ({e}); using members\' voting records')
                detail_ok = False
                break
            if not votes:
                detail_ok = False
                break
            rc['votes'], rc['source'] = votes, url
        if detail_ok:
            return
        by_apn = {rc['apn']: rc for rc in rcs}
        chambers = {rc['chamber'] for rc in rcs}
        bill_nos = sorted({rc['bill_no'] for rc in rcs})
        members = [k for k, row in legislators.items() if CHAMBER.get((row.get('chamber') or '').lower()) in chambers]
        for kpid in members:
            if self.late(f'voting record {kpid}'):
                return
            try:
                if len(bill_nos) == 1:
                    data, _ = self.api_json(f'legislators/{kpid}/voting-record/', {'biennium': bcode, 'bill_no': bill_nos[0]})
                    rows = data.get('results', []) if isinstance(data, dict) else data
                else:
                    rows, offset = [], 0
                    while True:
                        data, _ = self.api_json(f'legislators/{kpid}/voting-record/',
                                                {'biennium': bcode, 'limit': 1000, 'offset': offset})
                        page = data.get('results', []) if isinstance(data, dict) else data
                        rows += page
                        if len(page) < 1000 or self.late(kpid):
                            break
                        offset += 1000
            except Exception as e:  # noqa: BLE001
                print(f'KS {bcode}: voting record of {kpid} failed: {e}')
                continue
            for r in rows:
                rc = by_apn.get(r.get('apn'))
                vote = API_VOTE.get(str(r.get('stance') or r.get('vote') or '').lower().replace(' ', '_'))
                if rc is not None and vote:
                    rc['votes'].append((kpid, vote))

    def fill_people(self):
        for kpid, (year, li, bcode) in sorted(self.member_seen.items()):
            if kpid in self.people:
                continue
            if self.late(f'member page {kpid}'):
                self.people[kpid] = person_from(kpid, {}, self.printed.get(kpid))
                continue
            url = f'{BASE}/{li}/{bcode}/members/{kpid}/'
            try:
                info = parse_member_page(self.html.text(url))
            except Exception as e:  # noqa: BLE001
                print(f'KS member page {kpid} failed: {e}')
                info = {}
            self.people[kpid] = person_from(kpid, info, self.printed.get(kpid))
        for rc in self.rolls:
            for kpid, _ in rc['votes']:
                self.people.setdefault(kpid, person_from(kpid, {}, self.printed.get(kpid)))


SOURCE = {'name': 'Kansas Legislature (kslegislature.gov)', 'url': BASE + '/',
          'note': 'Roll calls for 2017-2022 come from the vote pages of the Legislature’s archived session sites, which list '
                  'each member by member id; party and district come from each member’s page. From 2023 they come from '
                  'the Legislature’s public API (bills, roll calls, members with party, district and county). Committee '
                  'votes are not published as roll calls.'}
RULES = {'vote_codes': 'Vote pages: Yea = Yea, Nay = Nay, Present but not Voting = Present, Absent and Not Voting = Absent, '
                       'Not Voting = Not voting. API: yea, nay, present, absent, not_voting mapped the same way.',
         'passage': 'Floor votes on final action (including emergency final action), conference committee reports, '
                    'concurrence and veto overrides; Committee of the Whole amendment votes are not passage votes.',
         'party': 'Democrat = D, Republican = R, as printed on the member page or in the API.'}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--budget-minutes', type=float, default=40)
    ap.add_argument('--to-year', type=int, default=date.today().year)
    a = ap.parse_args(argv)
    run = Run(a.budget_minutes)
    for li, bcode, y0, y1 in HTML_BIENNIA:
        if y1 >= vc.FROM_YEAR:
            run.html_session(li, bcode, f'{y0}-{y1} Regular Sessions', y0, y1)
    for li, year in SPECIALS:
        if run.late(f'{BASE}/{li}/'):
            break
        try:
            bcode = run.special_path(li)
        except Exception as e:  # noqa: BLE001
            print(f'KS {li}: home page failed: {e}')
            continue
        if bcode:
            run.html_session(li, bcode, f'{year} Special Session', year, year)
        else:
            print(f'KS {li}: no measures link found')
    for y0 in range(API_FROM, a.to_year + 1, 2):
        run.api_biennium(f'b{y0}_{str(y0 + 1)[2:]}', y0, y0 + 1)
    run.fill_people()
    retrievals = run.html.log + run.api.log + run.notes
    rec = vc.build_record('KS', run.rolls, run.people, SOURCE, RULES, retrievals)
    return vc.write('KS', rec)


if __name__ == '__main__':
    sys.exit(main())

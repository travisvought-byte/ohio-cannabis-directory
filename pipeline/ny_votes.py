"""New York cannabis roll calls from the Assembly's own bill pages (nyassembly.gov), with no key. Writes
data/state-votes/NY.json through pipeline.votes_common. Owner direction, December 12, 2026. Run in GitHub Actions.

Source: the New York State Assembly's public bill search, https://nyassembly.gov/leg/ (robots.txt only shuts out GPTBot).
nysenate.gov refuses requests from GitHub Actions, so the Senate's own pages are not used.
- Bill list: the Assembly's advanced search form, posted for one two-year term at a time
  (POST https://nyassembly.gov/leg/?sh=advanced, evt_fld=Search, by=a, term=<odd year>, leg_type=A, comm_status=A).
  It answers with every bill of the term, Assembly and Senate, as links ?bn=<A|S 5 digits>&term=<year>, each followed by
  the Assembly's one-line description of the bill. A bill is a cannabis bill when that description matches
  votes_common.CANNABIS.
- Bill page: ?default_fld=&leg_video=&bn=<bill>&term=<year>&Summary=Y&Actions=Y&Committee%26nbspVotes=Y&Floor%26nbspVotes=Y
  It prints the Assembly's committee votes and the Assembly's floor votes on that bill, member by member. It prints no
  Senate votes, so this record holds the Assembly's votes only. When the Assembly passed the Senate's version, the vote
  sits on the Senate bill's page (the Assembly bill's actions say "substituted by s…"); that page is read too.

The votes list members by surname as the Assembly prints them (with initials when two share a surname, e.g. "Giglio JA",
and sometimes cut short, e.g. "Bichotte Hermel"); the Speaker is printed as "Mr. Speaker". The pages give no party,
district or full name, so those are left blank. The Assembly's member directory lists only the members now serving, so
it cannot be matched to past terms and is not used."""
import argparse
import re
import sys
from datetime import date
from urllib.parse import urlencode

from pipeline import votes_common as vc

BASE = 'https://nyassembly.gov/leg/'
SEARCH = BASE + '?sh=advanced'
FLOOR_VOTE = {'YES': 'Yea', 'NO': 'Nay', 'ER': 'Excused', 'AB': 'Absent', 'NV': 'Not voting', 'EL': 'Not voting'}
COMMITTEE_VOTE = {'AYE': 'Yea', 'NAY': 'Nay', 'EXCUSED': 'Excused', 'ABSENT': 'Absent', 'AYE W/R': 'Yea', 'AYE W/ R': 'Yea'}
VOTE_CODES = ('Floor votes: Yes = Yea, No = Nay, ER = Excused, AB = Absent, NV = Not voting; EL is not defined on the '
              'Assembly site and is shown as Not voting. Committee votes: Aye and Aye w/R (aye with reservations) = Yea, '
              'Nay = Nay, Excused = Excused, Absent = Absent.')
PASSAGE_RULE = ('The Assembly’s bill pages list only the Assembly’s floor roll calls on the bill itself and print no motion '
                'beyond “Assembly Vote”; on these pages that is the vote on passing the bill (third reading), so every '
                'Assembly floor roll call counts as a passage vote. Committee votes never count as passage.')


def term_of(year):
    """Terms are keyed by their odd starting year: 2021 for 2021-2022."""
    return year if year % 2 else year - 1


def session_name(term):
    return f'{term}-{term + 1} Regular Session'


def bill_page(bn, term):
    return (f'{BASE}?default_fld=&leg_video=&bn={bn}&term={term}&Summary=Y&Actions=Y'
            f'&Committee%26nbspVotes=Y&Floor%26nbspVotes=Y')


def bill_link(bn, term):
    return f'{BASE}?default_fld=&leg_video=&bn={bn}&term={term}&Summary=Y&Actions=Y'


def bill_label(bn):
    """'A01248' -> 'A1248'."""
    m = re.fullmatch(r'([A-Z])0*(\d+)', bn)
    return f'{m[1]}{m[2]}' if m else bn


def pad(prefix, number):
    return f'{prefix.upper()}{int(number):05d}'


def search_form(term):
    return urlencode({'evt_fld': 'Search', 'by': 'a', 'term': str(term), 'leg_type': 'A', 'comm_status': 'A'}).encode()


LIST_LINK = re.compile(r'''<a\s[^>]*href\s*=\s*["']\?bn=([A-Z]\d{3,6})[^"']*["'][^>]*>\s*([A-Z]?\d+)\s*</a>(.*?)(?=<a\s|</td>|</tr>|</li>|<br|</p>|$)''',
                       re.I | re.S)


def parse_list(html):
    """The term's bill list -> {bill: description}. The description is the text that follows each bill's link."""
    out = {}
    for m in LIST_LINK.finditer(html):
        bn = m[1].upper()
        desc = vc.strip_tags(m[3]).replace('\n', ' ').strip(' -–:')
        if bn not in out or (desc and not out[bn]):
            out[bn] = desc
    return out


def _section(html, name, until=None):
    i = html.find(f'{name}:</h3>')
    if i < 0:
        i = html.find(f"{name.replace('&nbsp', ' ')}:</h3>")
    if i < 0:
        return ''
    j = html.find(until, i) if until else -1
    return html[i:j if j > 0 else len(html)]


def mdy(text):
    m = re.search(r'(\d{1,2})/(\d{1,2})/(\d{4})', text or '')
    return f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}' if m else None


CAPTION = re.compile(r'(?is)<caption[^>]*>(.*?)</caption>(.*?)</table>')
COMMITTEE_HEAD = re.compile(r'Committee:\s*(.+?)\s+Chair:\s*(.*?)\s*DATE:\s*(\d{1,2}/\d{1,2}/\d{4})\s*AYE/NAY:\s*(\d+)\s*/\s*(\d+)\s*'
                            r'(?:Action:\s*(.*))?$', re.S)


def parse_committee_votes(html):
    """Committee votes on a bill page -> list of {committee, chair, date, action, tally, votes: [(label, code)]}."""
    sec = _section(html, 'Committee&nbspVotes', 'Floor&nbspVotes:</h3>')
    out = []
    for cap, body in CAPTION.findall(sec):
        head = ' '.join(vc.strip_tags(cap).split())
        m = COMMITTEE_HEAD.search(head)
        if not m:
            continue
        cells = [' '.join(vc.strip_tags(c).split()) for c in re.findall(r'(?is)<td[^>]*>(.*?)</td>', body)]
        votes = [(cells[k], cells[k + 1]) for k in range(0, len(cells) - 1, 2) if cells[k]]
        out.append({'committee': m[1].strip(), 'chair': m[2].strip() or None, 'date': mdy(m[3]), 'action': (m[6] or '').strip(),
                    'tally': {'yea': int(m[4]), 'nay': int(m[5])}, 'votes': votes})
    return out


VOTE_NAME = re.compile(r'''(?is)<div\s+class=['"]vote['"]\s*>(.*?)</div>\s*<div\s+class=['"]name['"]\s*>(.*?)</div>''')


def parse_floor_votes(html):
    """Assembly floor votes on a bill page -> list of {date, motion, tally, votes: [(label, code)]}."""
    sec = _section(html, 'Floor&nbspVotes')
    out = []
    parts = re.split(r'(?i)<table', sec)[1:]
    for part in parts:
        cap = re.search(r'(?is)<caption[^>]*>(.*?)</caption>', part)
        if not cap:
            continue
        head = ' '.join(vc.strip_tags(cap[1]).split())
        day = mdy(head)
        if not day:
            continue
        motion = re.search(r'\d{4}\s+(.*?)\s*YEA/NAY', head)
        tally = re.search(r'YEA/NAY:\s*(\d+)\s*/\s*(\d+)', head)
        votes = [(' '.join(vc.strip_tags(n).split()), ' '.join(vc.strip_tags(v).split())) for v, n in VOTE_NAME.findall(part)]
        out.append({'date': day, 'motion': (motion[1] if motion else 'Assembly Vote') or 'Assembly Vote',
                    'tally': {'yea': int(tally[1]), 'nay': int(tally[2])} if tally else None, 'votes': [x for x in votes if x[0]]})
    return out


def substitutes(html):
    """Senate bills the Assembly substituted for this bill (actions 'substituted by s854a')."""
    return sorted({pad('S', n) for n in re.findall(r'(?i)substituted by s0*(\d+)', vc.strip_tags(html))})


def person(label, people, chamber='A'):
    key = f'{chamber}-{vc.slug(label)}'
    if key not in people:
        people[key] = {'name': label, 'last_name': label, 'party': None, 'district': None, 'role': vc.CHAMBER_ROLE[chamber],
                       'printed_label': label}
    return key


def map_code(code, table, unknown):
    c = ' '.join((code or '').upper().split())
    if c in table:
        return table[c]
    unknown.add(code)
    return 'Not voting'


def bill_rolls(html, bn, term, title, people, unknown):
    """Every roll call on one bill page, as votes_common roll calls."""
    base = {'session_name': session_name(term), 'year_start': term, 'year_end': term + 1, 'bill': bill_label(bn), 'title': title,
            'bill_link': bill_link(bn, term), 'source': bill_page(bn, term), 'chamber': 'A'}
    out = []
    for n, c in enumerate(parse_committee_votes(html)):
        if not c['date'] or not c['votes']:
            continue
        motion = c['action'] or 'Committee vote'
        out.append({**base, 'date': c['date'], 'committee': c['committee'].title(), 'motion': motion, 'seq': f'c{n}',
                    'tally': c['tally'], 'votes': [(person(lbl, people), map_code(v, COMMITTEE_VOTE, unknown)) for lbl, v in c['votes']]})
    for n, f in enumerate(parse_floor_votes(html)):
        if not f['votes']:
            continue
        out.append({**base, 'date': f['date'], 'committee': None, 'motion': f['motion'], 'seq': f'f{n}', 'passage': True,
                    'tally': f['tally'], 'votes': [(person(lbl, people), map_code(v, FLOOR_VOTE, unknown)) for lbl, v in f['votes']]})
    return out


def signature(rc):
    return (rc['date'], rc.get('committee'), rc.get('motion'), tuple(sorted(rc['votes'])))


def run(first_term, last_term, max_bills=None):
    f = vc.Fetcher(delay=1.0, timeout=300)
    rolls, people, unknown, seen = [], {}, set(), set()
    for term in range(last_term, first_term - 1, -2):
        try:
            listing = parse_list(f.text(SEARCH, data=search_form(term), method='POST',
                                        headers={'Content-Type': 'application/x-www-form-urlencoded', 'Referer': SEARCH}))
        except Exception as e:  # noqa: BLE001
            print(f'NY {term}: bill list failed: {e}')
            continue
        bills = {bn: d for bn, d in listing.items() if vc.CANNABIS.search(d or '')}
        print(f'NY {term}: {len(listing)} bills listed ({sum(1 for d in listing.values() if not d)} without a description), '
              f'{len(bills)} cannabis bills')
        queue, done = sorted(bills), set()
        while queue:
            bn = queue.pop(0)
            if bn in done or (max_bills and len(done) >= max_bills):
                continue
            done.add(bn)
            try:
                html = f.text(bill_page(bn, term))
            except Exception as e:  # noqa: BLE001
                print(f'NY {term} {bn}: failed: {e}')
                continue
            for s in substitutes(html):
                if s not in done and s not in queue:
                    bills.setdefault(s, listing.get(s) or bills[bn])
                    queue.append(s)
            for rc in bill_rolls(html, bn, term, bills[bn], people, unknown):
                sig = signature(rc)
                if sig not in seen:
                    seen.add(sig)
                    rolls.append(rc)
    note = VOTE_CODES + (f' Codes not listed here were found and are shown as Not voting: {", ".join(sorted(map(str, unknown)))}.'
                         if unknown else '')
    rec = vc.build_record(
        'NY', rolls, people,
        {'name': 'New York State Assembly: bill search and bill pages', 'url': BASE,
         'note': 'The Assembly’s own bill pages, which print the Assembly’s committee and floor votes member by member; every '
                 'roll call links to the page it was read from. Senate votes are not included: the Assembly’s pages do not '
                 'print them and nysenate.gov refuses automated requests from the build. The pages list members by surname '
                 'only, with no party or district, so those are left blank.'},
        {'vote_codes': note, 'passage': PASSAGE_RULE,
         'bill_list': 'The Assembly’s advanced search, posted once per term; cannabis bills are matched on the one-line '
                      'description it prints beside each bill.'},
        retrievals=f.log)
    return vc.write('NY', rec)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--from-term', type=int, default=term_of(vc.FROM_YEAR))
    ap.add_argument('--to-term', type=int, default=term_of(date.today().year))
    ap.add_argument('--max-bills', type=int, default=None, help='per term, for a quick trial run')
    a = ap.parse_args(argv)
    return run(a.from_term, a.to_term, a.max_bills)


if __name__ == '__main__':
    sys.exit(main())

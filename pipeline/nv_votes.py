"""Nevada cannabis roll calls from the Legislature's own NELIS pages, with no key. Writes data/state-votes/NV.json
through pipeline.votes_common.build_record, so vote_pages.py builds the page. Owner direction, December 12, 2026.
Run in GitHub Actions: python -m pipeline.nv_votes

Source: NELIS, the Nevada Electronic Legislative Information System (www.leg.state.nv.us/App/NELIS/REL/<session>/).
robots.txt allows these pages (it disallows only */Reports/*, exhibits, fiscal-note folders and a few others).
- Bill list: HomeBill/BillsTab?selectedTab=List&Filters.PageSize=2147483647, every measure of the session with its
  summary (and its title when the list is asked to display titles).
- Votes tab of a bill: Bill/FillSelectedBillTab?selectedTab=Votes&billKey=<key>, one link per vote type
  (for example "Final Passage") to Bill/GetBillVotes?billKey=<key>&voteTypeId=<n>.
- GetBillVotes: one panel per chamber and reprint ("Assembly (1st Reprint)") with Passed Yes/No, the date, the
  printed counts and a link to Bill/GetBillVoteMembers?voteKey=<k>&voteResultPanel=All, which lists every member as
  "Surname, First (Yea )".
- Members: Legislator/A/Assembly/<session> and Legislator/A/Senate/<session>, one row per member with party,
  district and county.

NELIS records floor votes only; committee actions show in the bill history without member votes. A bill counts as a
cannabis bill when its summary or title in the list names cannabis, marijuana, hemp or THC (votes_common.CANNABIS)."""
import argparse
import html as htmllib
import re
import sys
import time
from datetime import date, datetime
from urllib.parse import urljoin

from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, slug, strip_tags, write

STATE = 'NV'
BASE = 'https://www.leg.state.nv.us'
LIST_PLAIN = BASE + '/App/NELIS/REL/{s}/HomeBill/BillsTab?selectedTab=List&Filters.PageSize=2147483647'
LIST = LIST_PLAIN + '&Filters.DisplayTitles=true'
VOTES_TAB = BASE + '/App/NELIS/REL/{s}/Bill/FillSelectedBillTab?selectedTab=Votes&billKey={k}'
VOTES_FALLBACK = BASE + '/App/NELIS/REL/{s}/Bill/GetBillVotes?billKey={k}&voteTypeId=3'
OVERVIEW = BASE + '/App/NELIS/REL/{s}/Bill/{k}/Overview'
ROSTER = BASE + '/App/Legislator/A/{house}/{s}'
VOTE_TEXT = {'yea': 'Yea', 'nay': 'Nay', 'excused': 'Excused', 'not voting': 'Not voting', 'absent': 'Absent'}
PARTY = {'Democratic': 'D', 'Democrat': 'D', 'Republican': 'R', 'Independent': 'I', 'Nonpartisan': 'NP', 'Libertarian': 'L'}
# (slug, session name, year start, year end, slug whose member list a special session falls back to)
SESSIONS = [
    ('36th2025Special', '36th Special Session (2025)', 2025, 2025, '83rd2025'),
    ('83rd2025', '2025 Regular Session (83rd)', 2025, 2025, None),
    ('35th2023Special', '35th Special Session (2023)', 2023, 2023, '82nd2023'),
    ('34th2023Special', '34th Special Session (2023)', 2023, 2023, '82nd2023'),
    ('82nd2023', '2023 Regular Session (82nd)', 2023, 2023, None),
    ('33rd2021Special', '33rd Special Session (2021)', 2021, 2021, '81st2021'),
    ('81st2021', '2021 Regular Session (81st)', 2021, 2021, None),
    ('32nd2020Special', '32nd Special Session (2020)', 2020, 2020, '80th2019'),
    ('31st2020Special', '31st Special Session (2020)', 2020, 2020, '80th2019'),
    ('80th2019', '2019 Regular Session (80th)', 2019, 2019, None),
    ('79th2017', '2017 Regular Session (79th)', 2017, 2017, None),
]


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def sessions(today=None):
    """Known sessions, plus the regular sessions after 2025 (84th in 2027, 85th in 2029 ...), newest first."""
    year = (today or date.today()).year
    extra = [(f'{ordinal(84 + (y - 2027) // 2)}{y}', f'{y} Regular Session ({ordinal(84 + (y - 2027) // 2)})', y, y, None)
             for y in range(2027, year + 1, 2)]
    return sorted(extra, key=lambda s: -s[2]) + [s for s in SESSIONS if s[3] >= FROM_YEAR]


class Deadline:
    def __init__(self, minutes):
        self.end = time.time() + minutes * 60

    def passed(self):
        return time.time() > self.end


def clean(text):
    return re.sub(r'\s+', ' ', htmllib.unescape(text or '').replace('\xa0', ' ')).strip()


def parse_bill_list(html):
    """[{'bill', 'key', 'text', 'title'}] from the BillsTab list."""
    out = []
    starts = list(re.finditer(r'<a id="([A-Z]+\d+\**)" href="(/App/NELIS/REL/[^/"]+/Bill/(\d+)/Overview)"\s*>', html))
    for i, m in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(html)
        block = html[m.end():end]
        block = block.split('<hr', 1)[0]
        lines = [ln for ln in strip_tags(block).splitlines() if ln.strip() and ln.strip() != m[1]]
        text = clean(' '.join(lines))
        bdr = [clean(ln) for ln in lines if 'BDR' in ln]  # the summary line ends "(BDR 56-693)"; a displayed title has none
        title = bdr[0] if bdr else (clean(lines[0]) if lines else '')
        out.append({'bill': m[1], 'key': m[3], 'href': m[2], 'text': text, 'title': title})
    return out


def parse_votes_tab(html, page_url):
    """[(vote type text, absolute GetBillVotes URL)] from a bill's Votes tab."""
    out = []
    for m in re.finditer(r'<a[^>]+href="([^"]*GetBillVotes\?[^"]+)"[^>]*>(.*?)</a>', html, re.S | re.I):
        url = urljoin(page_url, htmllib.unescape(m[1]))
        if url not in [u for _, u in out]:
            out.append((clean(strip_tags(m[2])) or 'Vote', url))
    return out


def parse_date(text):
    t = clean(text)
    for fmt in ('%A, %B %d, %Y', '%B %d, %Y', '%m/%d/%Y'):
        try:
            return datetime.strptime(t, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def parse_vote_panels(html, page_url):
    """One dict per chamber panel of a GetBillVotes fragment."""
    out = []
    parts = re.split(r'(?i)(?=<h2\b)', html)
    for part in parts:
        h = re.match(r'(?is)<h2\b[^>]*>(.*?)</h2>', part)
        if not h:
            continue
        heading = clean(strip_tags(h[1]))
        flat = ' '.join(strip_tags(part[h.end():]).splitlines())
        members = re.search(r'href="([^"]*GetBillVoteMembers\?voteKey=(\d+)(?:&amp;|&)voteResultPanel=All[^"]*)"', part, re.I)
        if not members:
            continue
        passed = re.search(r'\bPassed\s+(Yes|No)\b(\s*\([^)]*\))?', flat)
        when = re.search(r'\bDate\s+((?:[A-Za-z]+,\s+)?[A-Za-z]+\s+\d{1,2},\s+\d{4})', flat)
        tally = {k.lower(): int(n) for k, n in re.findall(r'\b(Yea|Nay|Excused|Not Voting|Absent)\s*:\s*(\d+)', flat)}
        chamber = 'A' if heading.startswith('Assembly') else 'S' if heading.startswith('Senate') else ''
        out.append({'heading': heading, 'chamber': chamber, 'vote_key': members[2],
                    'members_url': urljoin(page_url, htmllib.unescape(members[1])),
                    'passed': (passed[1] == 'Yes') if passed else None,
                    'result': clean(passed[0]) if passed else None,
                    'date': parse_date(when[1]) if when else None, 'tally': tally})
    return out


def parse_vote_members(html):
    """[(name as printed, vote text)] from GetBillVoteMembers."""
    text = '\n'.join(strip_tags(html).splitlines())
    out = []
    for m in re.finditer(r'([^\n()]+?)\s*\(\s*(Yea|Nay|Excused|Not Voting|Absent)\s*\)', text, re.I):
        name = clean(m[1])
        if name:
            out.append((name, VOTE_TEXT[m[2].lower()]))
    return out


def parse_roster(html, chamber):
    """{normalised name: member dict} from a Legislator/A/<house>/<session> page."""
    out = {}
    for row in re.split(r'(?i)<tr class="thisRow listRow', html)[1:]:
        row = row.split('</tr>', 1)[0]
        cells = [clean(v) for v in re.findall(r'data-order="([^"]*)"', row)]
        if not cells or ',' not in cells[0]:
            continue
        name = cells[0]
        num = re.search(r'/Session/Legislator/[A-Za-z\-\' ]*?(\d+)\.pdf', row, re.I) or re.search(r'\.(\d+)\.jpg', row, re.I)
        title = re.search(r'(?is)<br\s*/?>\s*([^<]*)</a>', row)
        district = re.sub(r'^No\.\s*', '', cells[2]) if len(cells) > 2 and cells[2] else None
        house = 'Assembly' if chamber == 'A' else 'Senate'
        out[norm(name)] = {
            'name': display_name(name), 'legislator_name': name, 'last_name': name.split(',')[0].strip(),
            'party': PARTY.get(cells[1], cells[1] or None) if len(cells) > 1 else None,
            'party_name': cells[1] if len(cells) > 1 and cells[1] else None,
            'district': f'{house} District {district}' if district else None,
            'county': cells[3] if len(cells) > 3 and cells[3] else None,
            'leadership': clean(title[1]) if title and clean(title[1]) else None,
            'member_number': num[1] if num else None,
            'role': 'Assembly member' if chamber == 'A' else 'Sen'}
    return out


def norm(name):
    return re.sub(r'[^a-z]', '', (name or '').lower().replace('’', "'"))


def display_name(name):
    if ',' not in (name or ''):
        return name
    last, first = name.split(',', 1)
    return f'{first.strip()} {last.strip()}'.strip()


def match_member(name, roster):
    """The roster entry for a vote name: exact, else the only member with that surname."""
    if not roster:
        return None
    hit = roster.get(norm(name))
    if hit:
        return hit
    last = norm(name.split(',')[0])
    same = [m for m in roster.values() if norm(m['last_name']) == last]
    if len(same) > 1:  # "Anderson, Natha" in a vote, "Anderson, Natha C." in the member list
        same = [m for m in same if norm(m['legislator_name']).startswith(norm(name))]
    return same[0] if len(same) == 1 else None


def person_key(chamber, name, member):
    if member and member.get('member_number'):
        return f"m{member['member_number']}"
    return f'{chamber}-{slug(name)}'


def run(budget_minutes=40, delay=1.0, today=None):
    f = Fetcher(delay=delay)
    deadline = Deadline(budget_minutes)
    rolls, people, rosters = [], {}, {}

    def roster(s, fallback, chamber):
        house = 'Assembly' if chamber == 'A' else 'Senate'
        for slug_ in [s] + ([fallback] if fallback else []):
            key = (slug_, chamber)
            if key not in rosters:
                try:
                    rosters[key] = parse_roster(f.text(ROSTER.format(house=house, s=slug_)), chamber)
                except Exception as e:  # noqa: BLE001
                    print(f'NV: member list {house} {slug_} failed: {e}')
                    rosters[key] = {}
            if rosters[key]:
                return rosters[key]
        return {}

    for s, sname, ys, ye, fallback in sessions(today):
        if deadline.passed():
            f.log.append({'url': LIST.format(s=s), 'tried_on': date.today().isoformat(), 'result': 'skipped: run time budget used up'})
            continue
        bills = []
        for url in (LIST.format(s=s), LIST_PLAIN.format(s=s)):  # with titles displayed, else the plain list
            try:
                bills = parse_bill_list(f.text(url))
            except Exception as e:  # noqa: BLE001
                print(f'NV {s}: bill list failed: {e}')
                if '404' in str(e) or 'robots' in str(e):
                    break
            if bills:
                break
        picked = [b for b in bills if CANNABIS.search(b['text'])]
        print(f'NV {s}: {len(bills)} measures, {len(picked)} cannabis')
        for b in picked:
            if deadline.passed():
                break
            try:
                tab_url = VOTES_TAB.format(s=s, k=b['key'])
                links = parse_votes_tab(f.text(tab_url), tab_url) or [('Final Passage', VOTES_FALLBACK.format(s=s, k=b['key']))]
                for vtype, vurl in links:
                    for p in parse_vote_panels(f.text(vurl), vurl):
                        try:
                            members = parse_vote_members(f.text(p['members_url']))
                        except Exception as e:  # noqa: BLE001
                            print(f'NV {s} {b["bill"]}: members of vote {p["vote_key"]} failed: {e}')
                            continue
                        if not members or not p['date']:
                            continue
                        rost = roster(s, fallback, p['chamber']) if p['chamber'] else {}
                        votes = []
                        for name, vote in members:
                            m = match_member(name, rost)
                            key = person_key(p['chamber'], name, m)
                            people.setdefault(key, dict(m) if m else {
                                'name': display_name(name), 'legislator_name': name, 'last_name': name.split(',')[0].strip(),
                                'party': None, 'district': None,
                                'role': {'A': 'Assembly member', 'S': 'Sen'}.get(p['chamber'], '')})
                            votes.append((key, vote))
                        rolls.append({
                            'session_name': sname, 'year_start': ys, 'year_end': ye, 'bill': b['bill'], 'title': b['title'],
                            'bill_link': OVERVIEW.format(s=s, k=b['key']), 'date': p['date'], 'chamber': p['chamber'],
                            'committee': None, 'motion': f"{vtype} ({p['heading']})", 'source': p['members_url'],
                            'votes': votes, 'passed': p['passed'], 'result': p['result'], 'tally': p['tally'] or None,
                            'seq': p['vote_key']})
            except Exception as e:  # noqa: BLE001
                print(f'NV {s} {b["bill"]}: votes failed: {e}')
    return record(rolls, people, f.log)


def record(rolls, people, log=None):
    source = {'name': 'Nevada Legislature: NELIS (Nevada Electronic Legislative Information System)',
              'url': BASE + '/App/NELIS/REL/83rd2025',
              'note': 'Each bill’s Votes tab on NELIS gives the floor roll calls with every member’s vote; each roll call links to '
                      'its member list. Party, district and county come from the session’s Assembly and Senate member lists. '
                      'NELIS does not publish member-level committee votes, so only floor votes are here.'}
    rules = {'vote_codes': 'NELIS member lists: Yea, Nay, Excused, Not Voting (not voting), Absent, copied as printed.',
             'passage': 'floor votes whose vote type is Final Passage (or another passage, concurrence or override vote), '
                        'worked out from the vote type with votes_common.is_passage'}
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
    ap.add_argument('--delay', type=float, default=1.0)
    a = ap.parse_args(argv)
    return write(STATE, run(a.budget_minutes, a.delay))


if __name__ == '__main__':
    sys.exit(main())

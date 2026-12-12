"""Ohio cannabis roll calls from the General Assembly's own sources, with no key. Writes data/state-votes/OH.json in
the same shape as pipeline/legiscan_votes.py, so vote_pages.py builds the page. Owner direction, December 12, 2026.
Run in GitHub Actions (.github/workflows/state-votes.yml).

- Bills: the Legislative Information Systems API (search-prod.lis.state.oh.us/api/v2/general_assembly_N/legislation/),
  every bill of each General Assembly with its short title, subjects and sponsors.
- Members: the same API's legislators list, with party, district and chamber.
- Roll calls: each cannabis bill's Votes page on ohiohouse.gov (both chambers' floor and committee votes, with
  every member's vote). robots.txt allows it. legislature.ohio.gov is not used: its certificate does not verify.

A bill counts as a cannabis bill when its short title or a subject names cannabis, marijuana, hemp or THC (the same
pattern as the LegiScan puller). A roll call whose result is Passed or Failed is a floor vote and counts as a passage
vote; Favorable Passage, Re-referred and similar results are committee votes."""
import argparse
import json
import re
import sys
import time
import urllib.request
from collections import defaultdict
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

from pipeline.legiscan_votes import CANNABIS, FROM_YEAR, topic_of

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'state-votes'
API = 'https://search-prod.lis.state.oh.us/api/v2/general_assembly_{ga}/'
VOTES_PAGE = 'https://ohiohouse.gov/legislation/{ga}/{num}/votes'
BILL_PAGE = 'https://ohiohouse.gov/legislation/{ga}/{num}'
UA = 'the-reefer.com public-record directory'
PARTY = {'party_democrat_1': 'D', 'party_republican_1': 'R', 'party_independent_1': 'I'}
VOTE_TEXT = {'yeas': 'Yea', 'nays': 'Nay', 'yea': 'Yea', 'nay': 'Nay'}
FLOOR = {'passed', 'failed', 'adopted', 'not adopted', 'concurred', 'not concurred', 'overridden'}


def ga_years(ga):
    """The 136th General Assembly sat in 2025 and 2026; each one is two years."""
    start = 2025 - 2 * (136 - ga)
    return start, start + 1


def get(url, as_json=False, timeout=120):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/json' if as_json else 'text/html'})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
            return json.loads(raw) if as_json else raw.decode('utf-8', 'replace')
        except Exception:  # noqa: BLE001
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    return None


def items(data):
    """The API answers a list as [count, item, item, ...] or as a plain list."""
    if isinstance(data, dict):
        data = data.get('items') or data.get('results') or []
    return [x for x in data if isinstance(x, dict)]


def subjects_text(b):
    return ' '.join(f"{s.get('primary') or ''} {s.get('secondary') or ''}" for s in items(b.get('subjects') or []))


def pick_bills(bills):
    picked = {}
    for b in bills:
        num = (b.get('number') or '').lower()
        if not num or num in picked:
            continue
        if CANNABIS.search(b.get('short_title') or ''):
            picked[num] = (b, 'title')
        elif CANNABIS.search(subjects_text(b)):
            picked[num] = (b, 'subject')
    return picked


class VotesParser(HTMLParser):
    """Rows of the Votes table: date, chamber, result, counts, and the names under each heading of the breakdown."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.row, self.cell, self.heading, self.in_h4, self.in_name, self.href = [], None, None, None, False, False, None
        self.depth = 0  # div depth inside the current vote-breakdown; 0 means outside

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get('class') or ''
        if tag == 'th' and 'date-cell' in cls:
            self.row = {'date': '', 'chamber': '', 'result': '', 'counts': '', 'groups': defaultdict(list)}
            self.rows.append(self.row)
            self.cell, self.heading = 'date', None
        elif self.row is not None and tag == 'td':
            for c in ('chamber', 'result', 'vote'):
                if f'{c}-cell' in cls:
                    self.cell = 'counts' if c == 'vote' else c
        elif self.row is not None and tag == 'div' and ('vote-breakdown' in cls.split() or self.depth):
            self.depth += 1
        elif self.row is not None and tag == 'h4':
            self.in_h4, self.heading = True, ''
        elif self.depth and self.heading and tag in ('a', 'span') and not a.get('aria-hidden') and 'vote-count' not in cls:
            self.in_name, self.href = True, a.get('href')

    def handle_endtag(self, tag):
        if tag == 'div' and self.depth:
            self.depth -= 1
            if not self.depth:
                self.heading = None
        if tag == 'h4':
            self.in_h4 = False
        elif tag in ('a', 'span'):
            self.in_name = False
        elif tag in ('th', 'td') and self.cell in ('date', 'chamber', 'result'):
            self.cell = None

    def handle_data(self, data):
        if self.row is None:
            return
        text = ' '.join(data.split())
        if not text:
            return
        if self.in_h4:
            self.heading = (self.heading + ' ' + text).strip()
        elif self.in_name and self.heading and self.depth:
            self.row['groups'][self.heading].append((text, self.href))
            self.in_name = False
        elif self.cell in ('date', 'chamber', 'result'):
            self.row[self.cell] = (self.row[self.cell] + ' ' + text).strip()
        elif self.cell == 'counts' and not self.heading:
            self.row['counts'] += ' ' + text


def parse_votes(html):
    p = VotesParser()
    p.feed(html)
    out = []
    for r in p.rows:
        m = re.search(r'(\d{1,2})/(\d{1,2})/(\d{4})', r['date'])
        counts = dict((k.lower(), int(v)) for k, v in re.findall(r'(Yeas|Nays)\s*:\s*(\d+)', r['counts']))
        out.append({'date': f'{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}' if m else r['date'],
                    'chamber': r['chamber'], 'result': r['result'], 'yeas': counts.get('yeas', 0), 'nays': counts.get('nays', 0),
                    'groups': {k: v for k, v in r['groups'].items()}})
    return out


SUFFIX = re.compile(r',?\s+(jr|sr|ii|iii|iv)\.?$', re.I)


def name_key(name):
    n = SUFFIX.sub('', ' '.join((name or '').replace(',', ' ,').split()).replace(' ,', ',')).strip(' ,')
    parts = [p for p in re.split(r'\s+', n) if p and not re.fullmatch(r'[A-Z]\.?', p)]
    if not parts:
        return None, None
    return parts[0].lower().strip('.'), parts[-1].lower()


def member_index(legislators):
    """Keys: (chamber, first, last) from the first and last names and from the display name, and (chamber, '', last)
    holding every member with that last name, used only when one member has it."""
    idx = defaultdict(list)
    for m in legislators:
        ch = (m.get('chamber') or '').strip().title()
        keys = set()
        first = (m.get('firstname') or '').strip().lower().split(' ')[0].strip('.')
        last = ((m.get('lastname') or '').strip().lower().split() or [''])[-1]
        if first and last:
            keys.add((ch, first, last))
        f2, l2 = name_key(m.get('displayname'))
        if f2 and l2:
            keys.add((ch, f2, l2))
        for k in keys:
            idx[k].append(m)
        for l in {last, l2} - {None, ''}:
            if m not in idx[(ch, '', l)]:
                idx[(ch, '', l)].append(m)
    return dict(idx)


def find_member(idx, chamber, name):
    first, last = name_key(name)
    if not last:
        return None
    for key in ((chamber, first, last), (chamber, '', last)):
        found = idx.get(key) or []
        if len(found) == 1:
            return found[0]
    return None


def slug(href, name):
    if href and '/members/' in href:
        return href.rstrip('/').rsplit('/', 1)[-1]
    return re.sub(r'[^a-z0-9]+', '-', (name or '').lower()).strip('-')


def person(pid, name, href, m, chamber, session):
    m = m or {}
    return {
        'people_id': pid, 'name': name, 'first_name': m.get('firstname'), 'last_name': m.get('lastname') or (name_key(name)[1] or '').title(),
        'role': {'House': 'Rep', 'Senate': 'Sen'}.get(chamber, ''), 'party': PARTY.get(m.get('party'), m.get('party')),
        'district': f"{chamber} District {m['district']}" if m.get('district') else None,
        'legislator_name': name, 'profile_url': href, 'member_id': m.get('member_id'), 'source_session': session}


def state_record(assemblies):
    out_bills, out_rolls, out_people, out_sessions = [], [], {}, []
    for ga, picked, votes, idx in assemblies:
        y0, y1 = ga_years(ga)
        name = f'{ga}th General Assembly ({y0}-{y1})'
        out_sessions.append({'session_name': name, 'year_start': y0, 'year_end': y1, 'cannabis_bills': len(picked),
                             'dataset_date': date.today().isoformat()})
        for num, (b, field) in sorted(picked.items()):
            link = VOTES_PAGE.format(ga=ga, num=num)
            ids = []
            for i, rc in enumerate(votes.get(num, [])):
                ch = rc['chamber']
                rid = f'OH|{ga}|{num}|{rc["date"]}|{ch}|{len(votes[num]) - i}'
                vs = []
                for heading, names in rc['groups'].items():
                    for nm, href in names:
                        m = find_member(idx, ch, nm)
                        pid = f"OH-{ch[:1]}-{slug(href, nm)}"
                        if pid not in out_people:
                            out_people[pid] = person(pid, nm, href, m, ch, name)
                        vs.append({'people_id': pid, 'vote_text': VOTE_TEXT.get(heading.lower(), heading)})
                floor = rc['result'].lower() in FLOOR
                out_rolls.append({
                    'roll_call_id': rid, 'bill_id': f'OH|{ga}|{num}', 'bill_number': b.get('name') or num.upper(),
                    'session_name': name, 'date': rc['date'], 'chamber': {'House': 'H', 'Senate': 'S'}.get(ch, ch),
                    'desc': f"{'Floor vote' if floor else 'Committee vote'}: {rc['result']}", 'location': f'{ch} {"floor" if floor else "committee"}',
                    'yea': rc['yeas'], 'nay': rc['nays'], 'nv': 0, 'absent': 0,
                    'passed': {'passed': 1, 'failed': 0}.get(rc['result'].lower()), 'vote_result': rc['result'],
                    'is_passage': floor, 'state_link': link, 'votes': vs})
                ids.append(rid)
            sponsors = [{'name': s.get('full_name'), 'party': s.get('party'), 'district': s.get('district'), 'chamber': s.get('chamber')}
                        for s in items(b.get('sponsors') or [])]
            out_bills.append({
                'bill_id': f'OH|{ga}|{num}', 'bill_number': b.get('name') or num.upper(), 'title': b.get('short_title') or '',
                'topic': topic_of(f"{b.get('short_title') or ''} {subjects_text(b)}"), 'matched_on': field, 'session_name': name,
                'status': b.get('version'), 'status_date': None, 'last_version_action': b.get('version'),
                'long_title': b.get('long_title'), 'subjects': [s for s in items(b.get('subjects') or [])],
                'governor_signed_date': None if b.get('governor_signed_date') in (None, 'None') else b.get('governor_signed_date'),
                'effective_date': None if b.get('effective_date') in (None, 'None') else b.get('effective_date'),
                'chapter': None, 'state_link': BILL_PAGE.format(ga=ga, num=num), 'votes': [{'roll_call_id': r} for r in ids],
                'sponsors': sponsors})
    out_bills.sort(key=lambda b: (b['session_name'], b['bill_number']), reverse=True)
    out_rolls.sort(key=lambda r: (r['date'], r['roll_call_id']), reverse=True)
    return {
        'schema_version': 1, 'state': 'OH', 'checked_on': date.today().isoformat(),
        'source': {'name': 'Ohio General Assembly: Legislative Information Systems API and ohiohouse.gov vote pages',
                   'url': 'https://ohiohouse.gov/legislation/search',
                   'note': 'The General Assembly’s own bill and member lists and its published vote breakdowns; every roll call links to its Votes page.'},
        'rules': {'from_year': FROM_YEAR, 'cannabis_match': CANNABIS.pattern,
                  'passage': 'floor votes (result Passed or Failed); committee votes are listed as other motions'},
        'sessions': sorted(out_sessions, key=lambda s: s['year_start'], reverse=True),
        'bills': out_bills, 'roll_calls': out_rolls, 'people': dict(sorted(out_people.items())),
    }


def run(gas):
    log, today, assemblies = [], date.today().isoformat(), []
    for ga in sorted(gas, reverse=True):  # newest first, so a member keeps their latest district
        base = API.format(ga=ga)
        try:
            bills = items(get(base + 'legislation/', as_json=True, timeout=300))
            log.append({'url': base + 'legislation/', 'read_on': today, 'bills': len(bills)})
        except Exception as e:  # noqa: BLE001
            log.append({'url': base + 'legislation/', 'tried_on': today, 'result': f'failed: {e}'})
            continue
        try:
            legislators = items(get(base + 'legislators/', as_json=True))
            log.append({'url': base + 'legislators/', 'read_on': today, 'members': len(legislators)})
        except Exception as e:  # noqa: BLE001
            legislators = []
            log.append({'url': base + 'legislators/', 'tried_on': today, 'result': f'failed: {e}'})
        picked = pick_bills(bills)
        votes = {}
        for num in sorted(picked):
            url = VOTES_PAGE.format(ga=ga, num=num)
            try:
                votes[num] = parse_votes(get(url))
            except Exception as e:  # noqa: BLE001
                log.append({'url': url, 'tried_on': today, 'result': f'failed: {e}'})
            time.sleep(1)
        log.append({'general_assembly': ga, 'cannabis_bills': len(picked), 'roll_calls': sum(len(v) for v in votes.values())})
        assemblies.append((ga, picked, votes, member_index(legislators)))
    print(json.dumps(log, indent=1))
    if not assemblies:
        return 1
    rec = state_record(assemblies)
    missing = [p['name'] for p in rec['people'].values() if not p.get('party')]
    print(f"people {len(rec['people'])}, without party {len(missing)}: {missing[:40]}")
    idx = assemblies[0][3]
    for nm in missing[:8]:
        f, l = name_key(nm)
        print('  ', nm, (f, l), [(k, [(m.get('firstname'), m.get('lastname'), m.get('displayname'), m.get('chamber')) for m in v])
                                 for k, v in idx.items() if k[2] == l][:4])
    rec['retrievals'] = log
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'OH.json').write_text(json.dumps(rec, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    first = 136 - (2025 - FROM_YEAR) // 2
    ap.add_argument('--assemblies', nargs='*', type=int, default=list(range(first, 137)))
    return run(ap.parse_args(argv).assemblies)


if __name__ == '__main__':
    sys.exit(main())

"""Montana cannabis roll calls from the Legislature's own sources, with no key. Writes data/state-votes/MT.json through
pipeline.votes_common. Owner direction, December 12, 2026.
Run in GitHub Actions (.github/workflows/state-votes.yml): python -m pipeline.mt_votes

Two sources, both the Legislature's own:
1. The Bill Explorer's public API, api.legmt.gov (robots.txt asks for a 10-second crawl delay, which the Fetcher keeps),
   for the sessions it lists (2025 on):
   - GET /legislators/v1/sessions: the sessions, with type (regular or special) and start date.
   - GET /legislators/v1/legislators: members, with party, district and chamber.
   - POST /bills/v1/bills/search {"sessionIds": [id]} (paged): every bill and draft with its short title.
   - GET /bills/v1/votes/findByBillId?billId=<id>: the floor roll calls on a bill, each member's vote.
   - GET /committees/v1/executiveActions/findByBillId?billId=<id>: committee executive-action votes, each member's vote.
2. The LAWS system reports kept on archive.legmt.gov for 2017, 2019 and 2021:
   - /bills/<year>/REPORTS/AllBillsStatus.csv: every bill with its short title, used to pick the cannabis bills.
   - /bills/<year>/REPORTS/housevotes.csv and senatevotes.csv: every floor roll call with each member's vote, party
     and district. These reports hold no committee votes and no member id.
The 2023 session is in neither: its reports were moved to the Bill Explorer, whose API lists sessions from 2025 on.

A bill counts as a cannabis bill when its short title names cannabis, marijuana, hemp or THC (votes_common.CANNABIS).
A floor vote counts as a passage vote when it is a third-reading vote (passage, concurrence, conference report) or a
veto override; second-reading votes, amendments and the Governor's proposed amendments are not."""
import csv
import io
import json
import re
import sys
from datetime import date

from pipeline import votes_common as vc

API = 'https://api.legmt.gov/'
ARCHIVE = 'https://archive.legmt.gov/bills/{year}/REPORTS/{file}'
BILL_TEXT = 'https://archive.legmt.gov/bills/{year}/billhtml/{type}{num:04d}.htm'
ARCHIVE_YEARS = (2017, 2019, 2021)
ARCHIVE_VOTES = {'Y': 'Yea', 'N': 'Nay', 'E': 'Excused', 'A': 'Absent'}
API_VOTES = {'YES': 'Yea', 'YES_BY_PROXY': 'Yea', 'NO': 'Nay', 'NO_BY_PROXY': 'Nay', 'ABSENT': 'Absent', 'EXCUSED': 'Excused',
             'NOT_VOTING': 'Not voting', 'ABSTAIN': 'Abstain', 'PRESENT': 'Present'}
CHAMBER = {'HOUSE': 'H', 'SENATE': 'S'}
PAGE_SIZE = 500
UNMAPPED = set()


def is_passage(text):
    t = text or ''
    if re.search(r'veto overrid|override', t, re.I):
        return True
    return bool(re.search(r'3rd reading', t, re.I)) and not re.search(
        r"motion to amend|governor's proposed|reconsider|rules suspended|amendments? (not )?adopted", t, re.I)


def passed_from(text):
    t = (text or '').lower()
    if re.search(r'\bnot\b|failed|rejected', t):
        return False
    if re.search(r'passed|concurred|adopted|carried|overrid', t):
        return True
    return None


def bill_key(text):
    m = re.match(r'^\s*([A-Z]+)\s*0*(\d+)\s*$', (text or '').upper())
    return f'{m[1]} {int(m[2])}' if m else (text or '').strip().upper()


def mdy(text):
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', text or '')
    return f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}' if m else (text or '')


def map_vote(table, code):
    t = table.get((code or '').strip().upper())
    if t is None:
        UNMAPPED.add(code)
        return 'Not voting'
    return t


def district_text(code):
    """'H83' -> 'House District 83'; anything else is kept as printed."""
    m = re.match(r'^([HS])\s*0*(\d+)$', (code or '').strip())
    if m:
        return f"{'House' if m[1] == 'H' else 'Senate'} District {m[2]}"
    return code or None


# ---------- archive (2017-2021) ----------

def read_csv(raw):
    text = raw.decode('utf-8-sig') if raw[:3] == b'\xef\xbb\xbf' else raw.decode('latin-1')
    rows = csv.reader(io.StringIO(text))
    head = [c.strip().upper() for c in next(rows, [])]
    return [{h: (v or '').strip() for h, v in zip(head, r)} for r in rows if r]


def archive_bills(rows):
    """bill key -> {'title', 'status'} for cannabis bills in AllBillsStatus.csv."""
    out = {}
    for r in rows:
        title = r.get('SHORTTITLE') or ''
        if not vc.CANNABIS.search(title):
            continue
        key = bill_key(f"{r.get('BILLTYPE')} {r.get('BILLNUMBER')}")
        out.setdefault(key, {'title': title, 'status': r.get('ACTIONDESCRIPTION') or None, 'sponsor': r.get('SPONSOR')})
    return out


def archive_rolls(rows, chamber, year, picked, people, source):
    groups = {}
    for r in rows:
        bill = bill_key(r.get('BILL'))
        if bill not in picked:
            continue
        key = (bill, r.get('VOTE_SEQ') or '', r.get('VOTE_DATE') or '', r.get('DESCRIPTION') or '')
        groups.setdefault(key, []).append(r)
    out = []
    for (bill, seq, day, desc), members in groups.items():
        votes = []
        for m in members:
            last, first, dist = m.get('LEG_L_NM') or '', m.get('LEG_F_NM') or '', m.get('DIST') or ''
            pkey = f"{chamber}-{vc.slug(last + ' ' + first)}" + (f'-{vc.slug(dist)}' if dist else '')
            people.setdefault(pkey, {'name': f'{first} {last}'.strip() or None, 'last_name': last or None, 'first_name': first or None,
                                     'party': m.get('PARTY') or None, 'district': district_text(dist), 'district_code': dist or None,
                                     'role': {'H': 'Rep', 'S': 'Sen'}[chamber]})
            votes.append((pkey, map_vote(ARCHIVE_VOTES, m.get('VOTE'))))
        btype, num = bill.split(' ') if ' ' in bill else (bill, '0')
        info = picked[bill]
        motion = re.sub(r'\s+', ' ', desc).strip()
        out.append({
            'session_name': f'{year} Regular Session', 'year_start': year, 'year_end': year, 'bill': bill,
            'title': info['title'], 'status': info.get('status'),
            'bill_link': BILL_TEXT.format(year=year, type=btype, num=int(num)) if num.isdigit() else None,
            'date': mdy(day), 'chamber': chamber, 'committee': None, 'motion': motion, 'source': source, 'votes': votes,
            'passage': is_passage(motion), 'passed': passed_from(motion), 'seq': seq})
    return out


# ---------- API (2025 on) ----------

def pick_sessions(sessions, today=None):
    today = (today or date.today()).isoformat()
    out = []
    for s in sessions or []:
        start = (s.get('startDate') or '')[:10]
        if not start or start > today or int(start[:4]) < vc.FROM_YEAR:
            continue
        out.append(s)
    return sorted(out, key=lambda s: s.get('startDate') or '', reverse=True)


def session_name(s):
    year = int(s['startDate'][:4])
    kind = (s.get('type') or '').upper()
    return f'{year} Regular Session' if kind == 'REGULAR' else f'{year} {kind.title()} Session'.replace('  ', ' ')


def legislator_people(legislators):
    out = {}
    for m in legislators or []:
        ch = CHAMBER.get((m.get('chamber') or '').upper())
        d = m.get('district') or {}
        party = m.get('politicalParty') or {}
        out[m['id']] = {
            'name': ' '.join(x for x in (m.get('firstName'), m.get('middleName'), m.get('lastName'), m.get('nameSuffix')) if x) or None,
            'last_name': m.get('lastName'), 'first_name': m.get('firstName'), 'party': party.get('code') or party.get('name'),
            'party_name': party.get('name'),
            'district': (f"{'House' if ch == 'H' else 'Senate'} District {d['number']}" if d.get('number') and ch else d.get('name')),
            'role': {'H': 'Rep', 'S': 'Sen'}.get(ch), 'legislator_id': m['id'],
            'legislature': (m.get('legislature') or {}).get('ordinals')}
    return out


def api_bill_number(b):
    t = (b.get('billType') or {}).get('code')
    return f"{t} {b['billNumber']}" if t and b.get('billNumber') else None


def api_cannabis_bills(items, session_id):
    out = []
    for b in items or []:
        title = (b.get('draft') or {}).get('shortTitle') or ''
        if b.get('sessionId') not in (None, session_id) or not api_bill_number(b) or not vc.CANNABIS.search(title):
            continue
        out.append(b)
    return out


def person_key(lid, legislators, people):
    key = f'L{lid}'
    if key not in people:
        people[key] = dict(legislators.get(lid) or {'name': None, 'last_name': None, 'party': None, 'district': None,
                                                     'role': None, 'legislator_id': lid})
    return key


def api_floor_rolls(votes, bill, sname, year, legislators, people, source):
    out = []
    for v in votes or []:
        lv = v.get('legislatorVotes') or []
        if not lv:
            continue
        status = v.get('billStatus') or {}
        code = status.get('billStatusCode') or {}
        stage = code.get('name') or ''
        motion = ': '.join(x for x in (stage, v.get('motion') or (v.get('voteMotion') or '')) if x)
        if v.get('amendmentNumber'):
            motion += f" (amendment {v['amendmentNumber']})"
        ch = CHAMBER.get(((v.get('systemId') or {}).get('chamber') or code.get('chamber') or '').upper(), '')
        result = status.get('result')
        out.append({
            'session_name': sname, 'year_start': year, 'year_end': year, 'bill': api_bill_number(bill),
            'title': (bill.get('draft') or {}).get('shortTitle') or '', 'bill_link': None, 'date': (v.get('dateTime') or '')[:10],
            'chamber': ch, 'committee': None, 'motion': motion, 'source': source,
            'votes': [(person_key(x.get('legislatorId'), legislators, people), map_vote(API_VOTES, x.get('voteType'))) for x in lv],
            'passage': is_passage(motion) and not v.get('amendmentNumber'), 'passed': passed_from((result or '').replace('_', ' ')),
            'result': result, 'seq': v.get('id')})
    return out


def api_committee_rolls(actions, bill, sname, year, legislators, people, source):
    out = []
    for a in actions or []:
        lv = a.get('legislatorVotes') or []
        if not lv:
            continue
        sc = (a.get('standingCommitteeMeeting') or {}).get('standingCommittee') or {}
        name = ((sc.get('committeeDetails') or {}).get('committeeCode') or {}).get('name') or 'Committee'
        motion = (a.get('motion') or '').replace('_', ' ')
        if a.get('amendmentId'):
            motion += f" (amendment {a['amendmentId']})"
        when = a.get('voteTime') or (a.get('standingCommitteeMeeting') or {}).get('meetingTime') or ''
        out.append({
            'session_name': sname, 'year_start': year, 'year_end': year, 'bill': api_bill_number(bill),
            'title': (bill.get('draft') or {}).get('shortTitle') or '', 'bill_link': None, 'date': when[:10],
            'chamber': CHAMBER.get((sc.get('chamber') or '').upper(), ''), 'committee': name, 'motion': motion, 'source': source,
            'votes': [(person_key(((x.get('membership') or {}).get('legislatorId')), legislators, people),
                       map_vote(API_VOTES, x.get('committeeVote'))) for x in lv],
            'passage': False, 'seq': a.get('id')})
    return out


def search_bills(f, session_id):
    """Every bill and draft of a session from the paged search; stops when a page repeats or runs out."""
    items, seen, page = [], set(), 0
    while True:
        url = f'{API}bills/v1/bills/search?offset={page}&limit={PAGE_SIZE}'  # the API pages with offset (page number) and limit (page size)
        body = json.dumps({'sessionIds': [session_id]}).encode()
        headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}
        try:
            data = json.loads(f.get(url, data=body, headers=headers, method='POST'))
        except Exception:  # noqa: BLE001  (paging parameters refused: read the one default page instead)
            if page:
                raise
            data = json.loads(f.get(f'{API}bills/v1/bills/search', data=body, headers=headers, method='POST'))
            content = list((data.get('content') if isinstance(data, dict) else data) or [])
            print(f'MT session {session_id}: paging refused; read {len(content)} of {data.get("totalElements") if isinstance(data, dict) else "?"}')
            return content
        content = data.get('content') if isinstance(data, dict) else data
        new = [b for b in content or [] if b.get('id') not in seen]
        if not content:
            break
        seen.update(b.get('id') for b in new)
        items += new
        page += 1
        if not isinstance(data, dict) or data.get('last') or page >= (data.get('totalPages') or 0) or page > 200:
            break
    total = data.get('totalElements') if isinstance(data, dict) else None
    if total and len(items) < total:
        print(f'MT session {session_id}: read {len(items)} of {total} bills and drafts (paging stopped early)')
    return items


def run_api(f, rolls, people, today=None):
    try:
        sessions = pick_sessions(json.loads(f.get(API + 'legislators/v1/sessions')), today)
    except Exception as e:  # noqa: BLE001
        print(f'MT API: session list failed: {e}')
        return set()
    try:
        legislators = legislator_people(json.loads(f.get(API + 'legislators/v1/legislators')))
    except Exception as e:  # noqa: BLE001
        print(f'MT API: legislator list failed: {e}')
        legislators = {}
    years = set()
    for s in sessions:
        sname, year = session_name(s), int(s['startDate'][:4])
        years.add(year)
        try:
            bills = api_cannabis_bills(search_bills(f, s['id']), s['id'])
        except Exception as e:  # noqa: BLE001
            print(f'MT {sname}: bill search failed: {e}')
            continue
        print(f'MT {sname}: {len(bills)} cannabis bills')
        for b in bills:
            for path, parse in (('bills/v1/votes/findByBillId', api_floor_rolls),
                                ('committees/v1/executiveActions/findByBillId', api_committee_rolls)):
                url = f"{API}{path}?billId={b['id']}"
                try:
                    data = json.loads(f.get(url))
                except Exception as e:  # noqa: BLE001
                    print(f'MT {api_bill_number(b)}: {url} failed: {e}')
                    continue
                rolls += parse(data if isinstance(data, list) else data.get('content') or [], b, sname, year, legislators, people, url)
    return years


def run_archive(f, rolls, people, skip_years=()):
    for year in ARCHIVE_YEARS:
        if year < vc.FROM_YEAR or year in skip_years:
            continue
        url = ARCHIVE.format(year=year, file='AllBillsStatus.csv')
        try:
            picked = archive_bills(read_csv(f.get(url)))
        except Exception as e:  # noqa: BLE001
            print(f'MT {year}: bill status report failed: {e}')
            continue
        print(f'MT {year}: {len(picked)} cannabis bills')
        if not picked:
            continue
        for ch, name in (('H', 'housevotes.csv'), ('S', 'senatevotes.csv')):
            vurl = ARCHIVE.format(year=year, file=name)
            try:
                rolls += archive_rolls(read_csv(f.get(vurl)), ch, year, picked, people, vurl)
            except Exception as e:  # noqa: BLE001
                print(f'MT {year}: {vurl} failed: {e}')


def run():
    f = vc.Fetcher(delay=10.0, timeout=300)
    rolls, people = [], {}
    api_years = run_api(f, rolls, people)
    run_archive(f, rolls, people, api_years)
    return vc.write('MT', record(rolls, people, f.log))


def record(rolls, people, log=None):
    rec = vc.build_record(
        'MT', rolls, people,
        {'name': 'Montana Legislature: Bill Explorer API (api.legmt.gov) and LAWS reports (archive.legmt.gov)',
         'url': 'https://www.legmt.gov/bills/',
         'note': 'From 2025 on, the Bill Explorer API gives floor and committee roll calls with each member’s vote, and '
                 'members’ party and district. For 2017 to 2021, the LAWS vote reports give floor roll calls with each '
                 'member’s name, party and district but no committee votes and no member id, so the same person appears '
                 'separately in the two sources. The 2023 session is in neither source. Bills from the API have no page '
                 'link; 2017 to 2021 bills link to their text on archive.legmt.gov.'},
        {'vote_codes': 'LAWS reports: Y yea, N nay, E excused, A absent. Bill Explorer API: YES and YES_BY_PROXY yea, NO and '
                       'NO_BY_PROXY nay, ABSENT, EXCUSED, NOT_VOTING, ABSTAIN, PRESENT as named.'
                       + (f' Unrecognised codes recorded as Not voting: {sorted(map(str, UNMAPPED))}.' if UNMAPPED else ''),
         'passage': 'Third-reading floor votes (passage, concurrence, conference committee reports) and veto overrides. '
                    'Second-reading votes, amendments, the Governor’s proposed amendments and committee votes are not.'},
        log)
    for key, p in people.items():
        out = rec['people'].get(f'MT-{key}')
        if out:
            for k, v in p.items():
                if v is not None and k not in out:
                    out[k] = v
    return rec


if __name__ == '__main__':
    sys.exit(run())

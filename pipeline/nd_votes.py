"""North Dakota cannabis roll calls from the Legislative Assembly's own data files on ndlegis.gov, which need no key.
Writes data/state-votes/ND.json through pipeline.votes_common. Owner direction, December 12, 2026.
Run in GitHub Actions (.github/workflows/state-votes.yml): python -m pipeline.nd_votes

Files, one set per Legislative Assembly (a two-year biennium, regular and special sessions together):
- https://ndlegis.gov/api/assembly/<NN-YYYY>/data/roll_call.json: every floor roll call with each member's vote.
- https://ndlegis.gov/api/assembly/<NN-YYYY>/data/bills.json: every bill with its title, status and overview page.
- https://ndlegis.gov/api/assembly/<NN-YYYY>/data/members.json: the members, with party, district and chamber.

The Assembly publishes these files from the 68th Assembly (2023) on; earlier assemblies are tried and logged. There is
no list of assemblies in the same place, so the puller tries every assembly whose biennium starts in or after 2017 up to
the current year. The files hold floor votes only; committee recommendations are not roll calls by member. A roll call
counts as a passage vote when the Assembly labels it "Final Passage"."""
import json
import re
import sys
from datetime import date

from pipeline import votes_common as vc

BASE = 'https://ndlegis.gov/api/assembly/{}/data/{}.json'
FIRST_ASSEMBLY, FIRST_YEAR = 65, 2017  # the 65th Legislative Assembly met in 2017
VOTE_CODES = {'yea': 'Yea', 'nay': 'Nay', 'absent': 'Absent', 'absent and not voting': 'Absent', 'excused': 'Excused',
              'not voting': 'Not voting', 'present': 'Present', 'abstain': 'Abstain'}
PARTY = {'Republican': 'R', 'Democratic': 'D', 'Democrat': 'D', 'Democratic-NPL': 'D', 'Independent': 'I', 'Libertarian': 'L'}
CHAMBER = {'House': 'H', 'Senate': 'S'}
PASSAGE = re.compile(r'^\s*final passage\s*$', re.I)
UNMAPPED = set()


def assemblies(today=None):
    """['65-2017', '66-2019', ...] up to the biennium that includes this year, newest first."""
    year = (today or date.today()).year
    out, n, y = [], FIRST_ASSEMBLY, FIRST_YEAR
    while y <= year:
        out.append(f'{n}-{y}')
        n, y = n + 1, y + 2
    return out[::-1]


def vote_text(code):
    t = VOTE_CODES.get((code or '').strip().lower())
    if t is None:
        UNMAPPED.add(code)
        return 'Not voting'
    return t


def display_name(name):
    if ',' in (name or ''):
        last, first = name.split(',', 1)
        return f'{first.strip()} {last.strip()}'.strip()
    return name


def member_people(members):
    out = {}
    for m in members or []:
        ch = CHAMBER.get(m.get('chamber'))
        dist = m.get('district')
        out[f"m{m['id']}"] = {
            'name': display_name(m.get('name')), 'last_name': (m.get('name') or '').split(',')[0].strip() or None,
            'party': PARTY.get(m.get('party'), m.get('party')), 'party_name': m.get('party'),
            'district': f"{m.get('chamber')} District {dist}" if dist and ch else dist,
            'role': {'H': 'Rep', 'S': 'Sen'}.get(ch, m.get('salutation')), 'member_id': m.get('id'), 'url': m.get('url'),
            'salutation': m.get('salutation')}
    return out


def cannabis_bills(bills):
    """(session_id, bill name) -> bill, for bills whose title names cannabis."""
    items = bills.values() if isinstance(bills, dict) else bills
    return {(b.get('session_id'), b.get('name')): b for b in items if vc.CANNABIS.search(b.get('title') or '')}


def rolls_for(roll_calls, picked, people, source):
    out = []
    for r in roll_calls or []:
        bill = picked.get((r.get('session_id'), r.get('bill')))
        if not bill:
            continue
        sid = r.get('session_id') or ''
        year = int(sid[:4]) if sid[:4].isdigit() else None
        votes = []
        for mv in r.get('member_votes') or []:
            key = f"m{mv['member_id']}" if mv.get('member_id') is not None else f"{CHAMBER.get(r.get('chamber'), 'X')}-{vc.slug(mv.get('name'))}"
            people.setdefault(key, {'name': display_name(mv.get('name')), 'last_name': (mv.get('name') or '').split(',')[0].strip() or None,
                                    'party': None, 'district': None, 'role': {'House': 'Rep', 'Senate': 'Sen'}.get(r.get('chamber')),
                                    'member_id': mv.get('member_id')})
            votes.append((key, vote_text(mv.get('vote'))))
        if not votes:
            continue
        desc = r.get('description') or ''
        motion = desc + (f" (division {r['division']})" if r.get('division') else '')
        out.append({
            'session_name': bill.get('session_name') or f'{year} Session', 'year_start': year, 'year_end': year,
            'bill': r['bill'], 'title': bill.get('title') or '', 'bill_link': bill.get('url'), 'status': bill.get('current_status'),
            'date': (r.get('date') or '')[:10], 'chamber': CHAMBER.get(r.get('chamber'), ''), 'committee': None,
            'motion': motion, 'source': source, 'votes': votes, 'passage': bool(PASSAGE.match(desc)), 'passed': r.get('passed'),
            'tally': {k: r.get(f'total_{k}') for k in ('yeas', 'nays', 'absent') if r.get(f'total_{k}') is not None},
            'seq': r.get('id')})
    return out


def run():
    f = vc.Fetcher(delay=2.0, timeout=300)
    rolls, people = [], {}
    for asm in assemblies():
        rc_url = BASE.format(asm, 'roll_call')
        try:
            roll_calls = json.loads(f.get(rc_url)).get('roll_call') or []
        except Exception as e:  # noqa: BLE001
            print(f'ND {asm}: no roll-call file ({e})')
            continue
        try:
            picked = cannabis_bills(json.loads(f.get(BASE.format(asm, 'bills'))).get('bills') or {})
        except Exception as e:  # noqa: BLE001
            print(f'ND {asm}: bill file failed ({e})')
            continue
        try:
            for k, p in member_people(json.loads(f.get(BASE.format(asm, 'members'))).get('members')).items():
                if k not in people or not people[k].get('party'):  # newest first: a member keeps their latest party and district
                    people[k] = p
        except Exception as e:  # noqa: BLE001
            print(f'ND {asm}: member file failed ({e})')
        got = rolls_for(roll_calls, picked, people, rc_url)
        print(f'ND {asm}: {len(roll_calls)} roll calls, {len(picked)} cannabis bills, {len(got)} cannabis roll calls')
        rolls += got
    return vc.write('ND', record(rolls, people, f.log))


def record(rolls, people, log=None):
    rec = vc.build_record(
        'ND', rolls, people,
        {'name': 'North Dakota Legislative Assembly: data files on ndlegis.gov',
         'url': 'https://ndlegis.gov/',
         'note': 'The Assembly’s own roll-call, bill and member files for each biennium. They give every floor roll call '
                 'with each member’s vote, and members’ party and district; they hold no committee roll calls, and they '
                 'start with the 68th Assembly (2023), so earlier sessions are not covered.'},
        {'vote_codes': 'member_votes[].vote as printed: Yea, Nay, Absent.'
                       + (f' Unrecognised codes recorded as Not voting: {sorted(map(str, UNMAPPED))}.' if UNMAPPED else ''),
         'passage': 'Roll calls the Assembly labels "Final Passage"; votes on amendments, committee reports, '
                    'reconsideration and motions are not passage votes.'},
        log)
    for key, p in people.items():
        out = rec['people'].get(f'ND-{key}')
        if out:
            for k, v in p.items():
                if v is not None and k not in out:
                    out[k] = v
    return rec


if __name__ == '__main__':
    sys.exit(run())

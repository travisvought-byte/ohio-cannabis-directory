"""New Jersey cannabis roll calls from the Legislature's own vote files, with no key. Writes data/state-votes/NJ.json
in the same shape as pipeline/legiscan_votes.py, so vote_pages.py builds the page. Owner direction, December 12, 2026.
Run in GitHub Actions (.github/workflows/state-votes.yml).

Source: the Office of Legislative Services' download folder https://pub.njleg.gov/votes/ (robots.txt allows all).
- Floor votes: one zip per chamber and year (A2025.zip, S2025.zip). Columns Bill, Full_Name, Session_Date,
  CurrentStatus, Abstract, Action, Legislator_Vote. The January votes at the end of a two-year Legislature sit in a
  separate file inside the odd year's zip (_Readme.txt).
- Committee votes: one zip per chamber and two-year session (CA2024-2025.zip, CS2024-2025.zip). Columns Bill_Type,
  Bill_Number, Abstract, Agenda_Date, Committee_House, Agenda_Type, Agenda_Sequence, BillAction, Name, Party,
  LegislatorVote (_CommRdme.txt).

The floor files give no party or district. Party comes from the committee files, where the same names appear with a
party; district is not in either file and is left blank. A bill counts as a cannabis bill when its abstract names
cannabis, marijuana, hemp or THC (the same pattern as the LegiScan puller). Every floor action is a floor vote; third
reading final passage, concurrence and Governor's-recommendation votes count as passage votes."""
import argparse
import csv
import io
import json
import re
import sys
import time
import urllib.request
import zipfile
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from pipeline.legiscan_votes import CANNABIS, FROM_YEAR, topic_of

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'state-votes'
BASE = 'https://pub.njleg.gov/votes/'
UA = 'the-reefer.com public-record directory'
FLOOR_VOTE = {'Y': 'Yea', 'N': 'Nay', 'A': 'Abstain', '': 'Not voting'}
COMMITTEE_VOTE = {'yes': 'Yea', 'no': 'Nay', 'abstain': 'Abstain', '': 'Not voting'}
PASSAGE = re.compile(r'FINAL PASSAGE|^CONCUR|GOV REC|ADOPT GR|EMERGENCY', re.I)
CHAMBER = {'A': 'Assembly', 'S': 'Senate'}


def session_of(year):
    """A Legislature starts in an even year: votes in the 2025 zip belong to the 2024-2025 session."""
    return year if year % 2 == 0 else year - 1


def get(url, timeout=300):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception:  # noqa: BLE001
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    return None


def read_zip(raw):
    """Rows of every text file in a zip, as dicts keyed by lower-case column name."""
    out = []
    z = zipfile.ZipFile(io.BytesIO(raw))
    for info in z.infolist():
        text = z.read(info).decode('latin-1')
        rows = csv.reader(io.StringIO(text))
        head = [c.strip().lower() for c in next(rows, [])]
        out += [{h: (v or '').strip() for h, v in zip(head, r)} for r in rows if len(r) >= len(head)]
    return out


def bill_key(text):
    m = re.match(r'^\s*([A-Z]+)\s*0*(\d+)\s*$', (text or '').upper())
    return f'{m[1]}{m[2]}' if m else (text or '').strip().upper()


def mdy(text):
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', text or '')
    return f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}' if m else (text or '')


def display_name(full):
    """'Azzariti Jr., John V.' -> 'John V. Azzariti Jr.'"""
    if ',' not in (full or ''):
        return full
    last, first = full.split(',', 1)
    return f'{first.strip()} {last.strip()}'.strip()


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', (text or '').lower()).strip('-')


def bill_link(session, bill):
    """The introduced text on pub.njleg.gov, for Assembly and Senate bills (A and S): /Bills/2020/A0500/21_I1.HTM."""
    m = re.fullmatch(r'([AS])(\d+)', bill)
    if not m:
        return None
    n = int(m[2])
    return f'https://pub.njleg.gov/Bills/{session}/{m[1]}{-(-n // 500) * 500:04d}/{n}_I1.HTM'


def floor_rolls(rows, chamber, year, source):
    """Group floor rows into roll calls by bill, date and action. When one member appears twice for the same bill,
    date and action, the second appearance belongs to a second roll call on that motion."""
    groups = defaultdict(lambda: defaultdict(list))
    for r in rows:
        bill = bill_key(r.get('bill'))
        key = (bill, mdy(r.get('session_date')), r.get('action') or '')
        seen = groups[key]
        n = 0
        while any(x['full_name'] == r.get('full_name') for x in seen[n]):
            n += 1
        seen[n].append({'full_name': r.get('full_name'), 'vote': r.get('legislator_vote') or '', 'abstract': r.get('abstract'),
                        'status': r.get('currentstatus')})
    out = []
    for (bill, day, action), seqs in groups.items():
        for n, members in sorted(seqs.items()):
            out.append({'bill': bill, 'date': day, 'action': action, 'seq': n + 1, 'chamber': chamber, 'year': year,
                        'session': session_of(year), 'abstract': members[0]['abstract'], 'status': members[0]['status'],
                        'source': source, 'kind': 'floor',
                        'votes': [(m['full_name'], FLOOR_VOTE.get(m['vote'].upper(), m['vote'])) for m in members]})
    return out


def committee_rolls(rows, session, source):
    groups = defaultdict(list)
    for r in rows:
        bill = bill_key(f"{r.get('bill_type')}{r.get('bill_number')}")
        key = (bill, r.get('agenda_date') or '', r.get('committee_house') or '', r.get('agenda_sequence') or '', r.get('billaction') or '')
        groups[key].append(r)
    out = []
    for (bill, when, committee, seq, action), members in groups.items():
        out.append({'bill': bill, 'date': mdy(when), 'action': action, 'seq': seq or '0', 'committee': committee,
                    'chamber': committee[:1] if committee[:1] in CHAMBER else '', 'session': session, 'year': None,
                    'abstract': members[0].get('abstract'), 'status': None, 'source': source, 'kind': 'committee',
                    'votes': [(m.get('name'), COMMITTEE_VOTE.get((m.get('legislatorvote') or '').lower(), m.get('legislatorvote')))
                              for m in members],
                    'parties': {m.get('name'): m.get('party') for m in members if m.get('party')}})
    return out


def state_record(rolls, parties):
    """rolls: floor and committee roll calls on cannabis bills, newest session first. parties: name -> party."""
    out_bills, out_rolls, out_people = {}, [], {}
    sessions = defaultdict(set)
    for rc in rolls:
        session = rc['session']
        sname = f'{session}-{session + 1} Legislature'
        bid = f'NJ|{session}|{rc["bill"]}'
        sessions[session].add(rc['bill'])
        ch = rc['chamber']
        where = f"{CHAMBER.get(ch, ch)} {'floor' if rc['kind'] == 'floor' else 'committee ' + rc.get('committee', '')}".strip()
        rid = f"NJ|{session}|{rc['bill']}|{rc['date']}|{ch}|{rc.get('committee') or 'floor'}|{rc['action']}|{rc['seq']}"
        vs, tally = [], Counter()
        for name, vote in rc['votes']:
            pid = f'NJ-{ch or "X"}-{slug(name)}'
            if pid not in out_people:
                out_people[pid] = {'people_id': pid, 'name': display_name(name), 'legislator_name': name,
                                   'last_name': (name or '').split(',')[0].strip(), 'role': {'A': 'Assembly member', 'S': 'Sen'}.get(ch, ''),
                                   'party': parties.get(name), 'district': None, 'source_session': sname}
            vs.append({'people_id': pid, 'vote_text': vote})
            tally[vote] += 1
        passage = rc['kind'] == 'floor' and bool(PASSAGE.search(rc['action']))
        out_rolls.append({
            'roll_call_id': rid, 'bill_id': bid, 'bill_number': rc['bill'], 'session_name': sname, 'date': rc['date'],
            'chamber': ch, 'desc': f"{'Floor vote' if rc['kind'] == 'floor' else 'Committee vote (' + rc.get('committee', '') + ')'}: {rc['action']}",
            'location': where, 'yea': tally['Yea'], 'nay': tally['Nay'], 'nv': tally['Not voting'] + tally['Abstain'], 'absent': 0,
            'abstain': tally['Abstain'], 'passed': None, 'vote_result': None, 'is_passage': passage,
            'state_link': rc['source'], 'source_file': rc['source'], 'votes': vs})
        b = out_bills.get(bid)
        if not b:
            b = out_bills[bid] = {
                'bill_id': bid, 'bill_number': rc['bill'], 'title': rc['abstract'] or '', 'topic': topic_of(rc['abstract'] or ''),
                'matched_on': 'abstract', 'session_name': sname, 'status': rc.get('status'), 'status_date': None,
                'state_link': bill_link(session, rc['bill']), 'votes': [], 'abstract': rc['abstract'],
                'current_status_code': rc.get('status')}
        if rc.get('status') and not b.get('status'):
            b['status'] = b['current_status_code'] = rc['status']
        b['votes'].append({'roll_call_id': rid})
    out_sessions = [{'session_name': f'{s}-{s + 1} Legislature', 'year_start': s, 'year_end': s + 1, 'cannabis_bills': len(bills),
                     'dataset_date': date.today().isoformat()} for s, bills in sessions.items()]
    bills = sorted(out_bills.values(), key=lambda b: (b['session_name'], b['bill_number']), reverse=True)
    out_rolls.sort(key=lambda r: (r['date'], r['roll_call_id']), reverse=True)
    return {
        'schema_version': 1, 'state': 'NJ', 'checked_on': date.today().isoformat(),
        'source': {'name': 'New Jersey Legislature: Office of Legislative Services vote files', 'url': BASE,
                   'note': 'The Legislature’s own floor and committee vote files; every roll call links to the file it came from. '
                           'Floor votes list no party, so party comes from the committee files; districts are not in these files.'},
        'rules': {'from_year': FROM_YEAR, 'cannabis_match': CANNABIS.pattern,
                  'passage': 'floor votes on third reading final passage, concurrence, emergency resolutions and Governor’s recommendations',
                  'vote_codes': 'Floor files: Y yes, N no, A abstain, blank not voting. Committee files: Yes, No, Abstain, blank not voting.'},
        'sessions': sorted(out_sessions, key=lambda s: s['year_start'], reverse=True),
        'bills': bills, 'roll_calls': out_rolls, 'people': dict(sorted(out_people.items())),
    }


def run(first_session, last_year):
    log, today, rolls, parties = [], date.today().isoformat(), [], {}
    for s in range(last_year - last_year % 2, first_session - 1, -2):  # newest first
        name = f'C{{}}{s}-{s + 1}.zip'
        for ch in 'AS':
            url = BASE + name.format(ch)
            try:
                rows = read_zip(get(url))
                log.append({'url': url, 'read_on': today, 'rows': len(rows)})
            except Exception as e:  # noqa: BLE001
                log.append({'url': url, 'tried_on': today, 'result': f'failed: {e}'})
                continue
            for r in rows:
                if r.get('name') and r.get('party'):
                    parties.setdefault(r['name'], r['party'])
            rolls += committee_rolls([r for r in rows if CANNABIS.search(r.get('abstract') or '')], s, url)
        for year in (s + 1, s):
            if year > last_year:
                continue
            for ch in 'AS':
                url = f'{BASE}{ch}{year}.zip'
                try:
                    rows = read_zip(get(url))
                    log.append({'url': url, 'read_on': today, 'rows': len(rows)})
                except Exception as e:  # noqa: BLE001
                    log.append({'url': url, 'tried_on': today, 'result': f'failed: {e}'})
                    continue
                rolls += floor_rolls([r for r in rows if CANNABIS.search(r.get('abstract') or '')], ch, year, url)
    print(json.dumps(log, indent=1))
    if not rolls:
        return 1
    rec = state_record(rolls, parties)
    missing = sorted({p['legislator_name'] for p in rec['people'].values() if not p.get('party')})
    print(f"bills {len(rec['bills'])}, roll calls {len(rec['roll_calls'])} "
          f"({sum(r['is_passage'] for r in rec['roll_calls'])} passage), people {len(rec['people'])}, without party {len(missing)}: {missing[:40]}")
    rec['retrievals'] = log
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'NJ.json').write_text(json.dumps(rec, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--from-session', type=int, default=session_of(FROM_YEAR))
    ap.add_argument('--to-year', type=int, default=date.today().year)
    a = ap.parse_args(argv)
    return run(a.from_session, a.to_year)


if __name__ == '__main__':
    sys.exit(main())

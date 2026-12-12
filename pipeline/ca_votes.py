"""California cannabis roll calls from the Legislature's own pubinfo database (downloads.leginfo.legislature.ca.gov),
with no key. Writes data/state-votes/CA.json in the same shape as pipeline/legiscan_votes.py, so vote_pages.py
builds the page. Owner direction, December 12, 2026. Run in GitHub Actions (.github/workflows/state-votes.yml).

Each two-year archive is a zip of tab-separated tables (layout in pubinfo_load.zip, capublic.sql). Only the tables
needed are read, by HTTP range requests, so the 1 GB archives are never downloaded whole:
BILL_TBL, BILL_VERSION_TBL (subjects), BILL_SUMMARY_VOTE_TBL, BILL_DETAIL_VOTE_TBL, BILL_MOTION_TBL,
LOCATION_CODE_TBL and LEGISLATOR_TBL.

A bill counts as a cannabis bill when the subject of its latest version names cannabis, marijuana, hemp or THC (the
same pattern as the LegiScan puller). Floor votes on third reading, concurrence or a conference report are marked as
passage votes; committee votes and other motions are listed as other motions."""
import argparse
import csv
import io
import json
import re
import sys
import zipfile
from collections import defaultdict
from datetime import date
from pathlib import Path

from pipeline.bill_positions import RangeFile
from pipeline.legiscan_votes import CANNABIS, FROM_YEAR, is_passage, topic_of

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'state-votes'
BASE = 'https://downloads.leginfo.legislature.ca.gov/'
BILL_PAGE = 'https://leginfo.legislature.ca.gov/faces/billNavClient.xhtml?bill_id={}'
VOTES_PAGE = 'https://leginfo.legislature.ca.gov/faces/billVotesClient.xhtml?bill_id={}'
COLUMNS = {
    'BILL_TBL': 'bill_id session_year session_num measure_type measure_num measure_state chapter_year chapter_type '
                'chapter_session_num chapter_num latest_bill_version_id active_flg trans_uid trans_update current_location '
                'current_secondary_loc current_house current_status days_31st_in_print',
    'BILL_VERSION_TBL': 'bill_version_id bill_id version_num bill_version_action_date bill_version_action request_num subject '
                        'vote_required appropriation fiscal_committee local_program substantive_changes urgency taxlevy '
                        'bill_xml active_flg trans_uid trans_update',
    'BILL_SUMMARY_VOTE_TBL': 'bill_id location_code vote_date_time vote_date_seq motion_id ayes noes abstain vote_result '
                             'trans_uid trans_update file_item_num file_location display_lines session_date',
    'BILL_DETAIL_VOTE_TBL': 'bill_id location_code legislator_name vote_date_time vote_date_seq vote_code motion_id trans_uid '
                            'trans_update member_order session_date speaker',
    'BILL_MOTION_TBL': 'motion_id motion_text trans_uid trans_update',
    'LOCATION_CODE_TBL': 'session_year location_code location_type consent_calendar_code description long_description '
                         'active_flg trans_uid trans_update inactive_file_flg',
    'LEGISLATOR_TBL': 'district session_year legislator_name house_type author_name first_name last_name middle_initial '
                      'name_suffix name_title web_name_title party active_flg trans_uid trans_update active_legislator',
}
VOTE_TEXT = {'AYE': 'Yea', 'NOE': 'Nay', 'ABS': 'NV'}
PARTY = {'DEM': 'D', 'REP': 'R', 'IND': 'I'}
csv.field_size_limit(1 << 24)


def rows(zf, table, keep=None):
    """Rows of one table as dicts. keep(row) filters while streaming, for the large vote table."""
    names = COLUMNS[table].split()
    info = next((i for i in zf.infolist() if i.filename.upper().endswith(table + '.DAT')), None)
    if info is None:
        return []
    out = []
    with zf.open(info) as raw:
        for rec in csv.reader(io.TextIOWrapper(raw, encoding='utf-8', errors='replace', newline=''), delimiter='\t', quotechar='`'):
            row = {k: (None if v == 'NULL' else v) for k, v in zip(names, rec)}
            if keep is None or keep(row):
                out.append(row)
    return out


def chamber_of(location_code):
    code = location_code or ''
    if code.startswith(('AFLOOR', 'CX', 'AF')):
        return 'A'
    if code.startswith(('SFLOOR', 'CS', 'SF')):
        return 'S'
    return ''


def bill_number(bill):
    return f"{bill['measure_type']} {int(bill['measure_num'])}" if (bill.get('measure_num') or '').isdigit() else bill['bill_id']


def session(zf, start):
    bills = {b['bill_id']: b for b in rows(zf, 'BILL_TBL')}
    versions = defaultdict(list)
    for v in rows(zf, 'BILL_VERSION_TBL'):
        versions[v['bill_id']].append(v)
    picked = {}
    for bid, b in bills.items():
        subjects = [v.get('subject') or '' for v in versions.get(bid, [])]
        if not subjects:
            continue
        latest = max(versions[bid], key=lambda v: (v.get('bill_version_action_date') or '', v.get('version_num') or ''))
        if CANNABIS.search(latest.get('subject') or ''):  # the bill as it stands; a bill amended into another subject is left out
            picked[bid] = (b, latest, subjects)
    places = {r['location_code']: r for r in rows(zf, 'LOCATION_CODE_TBL')}
    motions = {r['motion_id']: r['motion_text'] for r in rows(zf, 'BILL_MOTION_TBL')}
    members = {}
    table = rows(zf, 'LEGISLATOR_TBL')
    for m in table:  # votes name members as the vote tally does; index every name form the table gives
        house = (m.get('house_type') or m.get('district') or ' ')[0].upper()
        for n in (m.get('legislator_name'), m.get('author_name'), m.get('last_name'),
                  ' '.join(x for x in (m.get('first_name'), m.get('last_name')) if x)):
            if n:
                members.setdefault((house, ' '.join(n.split()).lower()), m)
    print(f'{start}: {len(table)} member rows; sample keys', [(k, v.get('house_type'), v.get('district'), v.get('party')) for k, v in list(members.items())[:3]])
    summaries = rows(zf, 'BILL_SUMMARY_VOTE_TBL', keep=lambda r: r['bill_id'] in picked)
    detail = defaultdict(list)
    for r in rows(zf, 'BILL_DETAIL_VOTE_TBL', keep=lambda r: r['bill_id'] in picked):
        detail[(r['bill_id'], r['location_code'], r['vote_date_time'], r['vote_date_seq'], r['motion_id'])].append(r)
    return bills, picked, places, motions, members, summaries, detail


def person_id(house, member, name):
    if member:
        return f"CA-{house}-{(member.get('first_name') or '').strip()}-{(member.get('last_name') or name).strip()}".replace(' ', '_')
    return f'CA-{house}-{name}'.replace(' ', '_')


def state_record(sessions):
    out_bills, out_rolls, out_people, out_sessions = [], [], {}, []
    for start, url, (bills, picked, places, motions, members, summaries, detail) in sessions:
        name = f'{start}-{start + 1} Regular Session'
        out_sessions.append({'session_name': name, 'year_start': start, 'year_end': start + 1, 'archive': url,
                             'bills_total': len(bills), 'cannabis_bills': len(picked), 'dataset_date': date.today().isoformat()})
        rolls_by_bill = defaultdict(list)
        for s in summaries:
            bid = s['bill_id']
            b, _latest, _subjects = picked[bid]
            house = chamber_of(s['location_code'])
            place = places.get(s['location_code']) or {}
            motion = motions.get(s['motion_id']) or ''
            floor = 'FLOOR' in (s['location_code'] or '')
            votes = []
            for d in detail.get((bid, s['location_code'], s['vote_date_time'], s['vote_date_seq'], s['motion_id']), []):
                m = members.get((house, ' '.join((d['legislator_name'] or '').split()).lower())) if house else None
                pid = person_id(house, m, d['legislator_name'])
                if pid not in out_people:
                    out_people[pid] = {
                        'people_id': pid, 'name': ' '.join(p for p in ((m or {}).get('first_name'), (m or {}).get('last_name')) if p) or d['legislator_name'],
                        'first_name': (m or {}).get('first_name'), 'last_name': (m or {}).get('last_name') or d['legislator_name'],
                        'role': {'A': 'Assemblymember', 'S': 'Sen'}.get(house, ''), 'party': PARTY.get((m or {}).get('party'), (m or {}).get('party')),
                        'district': f"{'Assembly' if house == 'A' else 'Senate'} District {int(m['district'][2:])}"
                                    if m and re.match(r'^[AS]D\d+$', m.get('district') or '') else (m or {}).get('district'),
                        'legislator_name': d['legislator_name'], 'source_session': name}
                votes.append({'people_id': pid, 'vote_text': VOTE_TEXT.get(d['vote_code'], d['vote_code'])})
            rc = {
                'roll_call_id': f"{bid}|{s['location_code']}|{s['vote_date_time']}|{s['vote_date_seq']}|{s['motion_id']}",
                'bill_id': bid, 'bill_number': bill_number(b), 'session_name': name,
                'date': (s['vote_date_time'] or '')[:10], 'chamber': house,
                'desc': ' '.join(motion.split()), 'location': place.get('long_description') or place.get('description') or s['location_code'],
                'yea': int(s['ayes'] or 0), 'nay': int(s['noes'] or 0), 'nv': int(s['abstain'] or 0), 'absent': 0,
                'passed': {'PASS': 1, 'FAIL': 0}.get((s['vote_result'] or '').upper()),
                'vote_result': s['vote_result'], 'is_passage': floor and is_passage(motion), 'state_link': VOTES_PAGE.format(bid),
                'votes': votes}
            out_rolls.append(rc)
            rolls_by_bill[bid].append(rc['roll_call_id'])
        for bid, (b, latest, subjects) in picked.items():
            title = latest.get('subject') or next((s for s in subjects if s), '')
            out_bills.append({
                'bill_id': bid, 'bill_number': bill_number(b), 'title': title, 'topic': topic_of(title),
                'matched_on': 'subject', 'session_name': name, 'status': b.get('current_status'),
                'status_date': (latest.get('bill_version_action_date') or '')[:10], 'last_version_action': latest.get('bill_version_action'),
                'chapter': f"Chapter {b['chapter_num']}, Statutes of {b['chapter_year']}" if b.get('chapter_num') else None,
                'state_link': BILL_PAGE.format(bid), 'votes': [{'roll_call_id': r} for r in rolls_by_bill.get(bid, [])], 'sponsors': []})
    out_bills.sort(key=lambda b: (b['session_name'], b['bill_number']), reverse=True)
    out_rolls.sort(key=lambda r: (r['date'], r['roll_call_id']), reverse=True)
    return {
        'schema_version': 1, 'state': 'CA', 'checked_on': date.today().isoformat(),
        'source': {'name': 'California Legislature, pubinfo database', 'url': BASE,
                   'note': 'The Legislature’s own bill, vote and member tables; every bill and roll call links to leginfo.legislature.ca.gov.'},
        'rules': {'from_year': FROM_YEAR, 'cannabis_match': CANNABIS.pattern,
                  'passage': 'floor votes whose motion is a third reading, concurrence, conference report or final passage'},
        'sessions': sorted(out_sessions, key=lambda s: s['year_start'], reverse=True),
        'bills': out_bills, 'roll_calls': out_rolls, 'people': dict(sorted(out_people.items())),
    }


def run(years):
    sessions, log = [], []
    for start in years:
        url = BASE + f'pubinfo_{start}.zip'
        try:
            zf = zipfile.ZipFile(RangeFile(url))
            got = session(zf, start)
            sessions.append((start, url, got))
            log.append({'url': url, 'read_on': date.today().isoformat(), 'cannabis_bills': len(got[1]), 'roll_calls': len(got[5])})
        except Exception as e:  # a session that can't be read is recorded, the rest still publish
            log.append({'url': url, 'tried_on': date.today().isoformat(), 'result': f'failed: {e}'})
    print(json.dumps(log, indent=1))
    if not sessions:
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    rec = state_record(sessions)
    rec['retrievals'] = log
    (OUT / 'CA.json').write_text(json.dumps(rec, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    this = date.today().year
    ap.add_argument('--years', nargs='*', type=int, default=[y for y in range(FROM_YEAR, this + 2) if y % 2 == 1 and y <= this + 1])
    return run(ap.parse_args(argv).years)


if __name__ == '__main__':
    sys.exit(main())

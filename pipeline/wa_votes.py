"""RETIRED Dec 21, 2026: wslwebservices.leg.wa.gov robots.txt reads "User-agent: * / Disallow: /", so this reader is no
longer run (Washington now comes from LegiScan, pipeline/legiscan_votes.py). Kept for its tests and history.

Washington cannabis roll calls from the Legislature's own Legislative Web Services (wslwebservices.leg.wa.gov),
which are free and need no key. Writes data/state-votes/WA.json in the same shape as pipeline/legiscan_votes.py, so
vote_pages.py builds the page. Owner direction, December 12, 2026. Run in GitHub Actions (.github/workflows/state-votes.yml).

Calls, all SOAP 1.1 on the official service:
- LegislationService GetLegislationIntroducedSince: every bill version introduced since the start year, with its short
  description and legal title, used to pick the cannabis bills.
- LegislationService GetRollCalls: the floor roll calls on each cannabis bill, with each member's vote.
- SponsorService GetSponsors: each biennium's members, with party, district and chamber.

A bill counts as a cannabis bill when its short description, legal title or long description names cannabis,
marijuana, hemp or THC (the same pattern as the LegiScan puller). Roll calls whose motion is final passage, a third
reading, concurrence or a conference report are marked as passage votes."""
import argparse
import json
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import date
from pathlib import Path

from pipeline.legiscan_votes import CANNABIS, FROM_YEAR, is_passage, topic_of

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'state-votes'
BASE = 'https://wslwebservices.leg.wa.gov/'
NS = 'http://WSLWebServices.leg.wa.gov/'
UA = 'the-reefer.com public-record directory'
BILL_PAGE = 'https://app.leg.wa.gov/billsummary?BillNumber={num}&Year={year}'
PARTY = {'D': 'D', 'R': 'R', 'I': 'I', 'Democrat': 'D', 'Democratic': 'D', 'Republican': 'R', 'Independent': 'I'}
VOTE_TEXT = {'yea': 'Yea', 'nay': 'Nay', 'absent': 'Absent', 'excused': 'Excused'}


def local(tag):
    return tag.rsplit('}', 1)[-1]


def to_obj(el):
    """An element as a dict of its children (a repeated child becomes a list), or its text when it has none."""
    kids = list(el)
    if not kids:
        return (el.text or '').strip()
    out = {}
    for k in kids:
        name, val = local(k.tag), to_obj(k)
        if name in out:
            if not isinstance(out[name], list):
                out[name] = [out[name]]
            out[name].append(val)
        else:
            out[name] = val
    return out


def as_list(v):
    if v in (None, ''):
        return []
    return v if isinstance(v, list) else [v]


def soap(service, op, timeout=300, **params):
    body = ''.join(f'<{k}>{v}</{k}>' for k, v in params.items())
    env = ('<?xml version="1.0" encoding="utf-8"?><soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
           f'<soap:Body><{op} xmlns="{NS}">{body}</{op}></soap:Body></soap:Envelope>').encode()
    req = urllib.request.Request(f'{BASE}{service}.asmx', data=env, headers={
        'Content-Type': 'text/xml; charset=utf-8', 'SOAPAction': f'"{NS}{op}"', 'User-Agent': UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return result_of(r.read(), op)
        except Exception:  # noqa: BLE001
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    return None


def result_of(raw, op):
    root = ET.fromstring(raw)
    for el in root.iter():
        if local(el.tag) == f'{op}Result':
            return to_obj(el)
    return None


def items(result):
    """The list inside an ArrayOf... result, whatever the item element is called."""
    if not result or isinstance(result, str):
        return []
    vals = list(result.values())
    return as_list(vals[0]) if len(vals) == 1 else [result]


def year_of(biennium):
    return int(biennium[:4])


def pick_bills(versions, start):
    """Group bill versions by biennium and number, keep the cannabis ones."""
    by_bill = defaultdict(list)
    for v in versions:
        if not isinstance(v, dict) or not v.get('Biennium') or year_of(v['Biennium']) < start:
            continue
        by_bill[(v['Biennium'], str(v.get('BillNumber')))].append(v)
    picked = {}
    for key, vs in by_bill.items():
        for field in ('ShortDescription', 'LegalTitle', 'LongDescription'):
            if any(CANNABIS.search((x.get(field) or '')[:400]) for x in vs):
                picked[key] = (vs, field)
                break
    return picked


def base_version(vs):
    def rank(v):
        return (int(v.get('SubstituteVersion') or 0), int(v.get('EngrossedVersion') or 0))
    return sorted(vs, key=rank)[0], sorted(vs, key=rank)[-1]


def member_index(sponsors):
    return {str(m.get('Id')): m for m in sponsors if isinstance(m, dict) and m.get('Id')}


def person(mid, name, m, biennium):
    m = m or {}
    agency = m.get('Agency') or ''
    district = m.get('District')
    return {
        'people_id': f'WA-{mid}', 'name': ' '.join(p for p in (m.get('FirstName'), m.get('LastName')) if p) or m.get('LongName') or name,
        'first_name': m.get('FirstName'), 'last_name': m.get('LastName') or name,
        'role': {'House': 'Rep', 'Senate': 'Sen'}.get(agency, ''), 'party': PARTY.get(m.get('Party'), m.get('Party')),
        'district': f'{agency} District {district}' if agency and district else district,
        'legislator_name': name, 'long_name': m.get('LongName'), 'acronym': m.get('Acronym'),
        'member_id': mid, 'source_session': f'{biennium} Regular Session'}


def state_record(bienniums):
    out_bills, out_rolls, out_people, out_sessions = [], [], {}, []
    for biennium, picked, rolls, members in bienniums:
        name = f'{biennium} Regular Session'
        out_sessions.append({'session_name': name, 'year_start': year_of(biennium), 'year_end': year_of(biennium) + 1,
                             'cannabis_bills': len(picked), 'dataset_date': date.today().isoformat()})
        for (bien, num), (vs, field) in sorted(picked.items()):
            first, latest = base_version(vs)
            link = BILL_PAGE.format(num=num, year=year_of(bien))
            status = latest.get('CurrentStatus') if isinstance(latest.get('CurrentStatus'), dict) else {}
            title = latest.get('ShortDescription') or first.get('ShortDescription') or latest.get('LegalTitle') or ''
            bill_no = first.get('BillId') or f'{num}'
            ids = []
            for rc in rolls.get(num, []):
                rid = f"WA|{bien}|{num}|{rc.get('Agency')}|{rc.get('SequenceNumber')}|{(rc.get('VoteDate') or '')[:10]}"
                votes = []
                for v in as_list((rc.get('Votes') or {}).get('Vote') if isinstance(rc.get('Votes'), dict) else None):
                    mid = str(v.get('MemberId') or v.get('Name'))
                    vt = v.get('VOte') or v.get('Vote') or ''
                    if f'WA-{mid}' not in out_people:
                        out_people[f'WA-{mid}'] = person(mid, v.get('Name'), members.get(mid), bien)
                    votes.append({'people_id': f'WA-{mid}', 'vote_text': VOTE_TEXT.get(vt.lower(), vt)})

                def count(k):
                    c = rc.get(k)
                    return int((c.get('Count') if isinstance(c, dict) else c) or 0)
                yea, nay = count('YeaVotes'), count('NayVotes')
                out_rolls.append({
                    'roll_call_id': rid, 'bill_id': f'WA|{bien}|{num}', 'bill_number': rc.get('BillId') or bill_no,
                    'session_name': name, 'date': (rc.get('VoteDate') or '')[:10],
                    'chamber': {'House': 'H', 'Senate': 'S'}.get(rc.get('Agency'), rc.get('Agency')),
                    'desc': rc.get('Motion') or '', 'location': f"{rc.get('Agency')} floor" if rc.get('Agency') else '',
                    'yea': yea, 'nay': nay, 'nv': count('ExcusedVotes'), 'absent': count('AbsentVotes'),
                    'passed': None, 'vote_result': None, 'is_passage': is_passage(rc.get('Motion') or ''),
                    'state_link': link, 'votes': votes})
                ids.append(rid)
            out_bills.append({
                'bill_id': f'WA|{bien}|{num}', 'bill_number': bill_no, 'title': title, 'topic': topic_of(f"{title} {latest.get('LegalTitle') or ''}"),
                'matched_on': {'ShortDescription': 'title', 'LegalTitle': 'title', 'LongDescription': 'description'}[field],
                'session_name': name, 'status': status.get('Status') or status.get('HistoryLine'),
                'status_date': (status.get('ActionDate') or '')[:10], 'last_version_action': status.get('HistoryLine'),
                'legal_title': latest.get('LegalTitle'), 'long_description': latest.get('LongDescription'),
                'introduced': (first.get('IntroducedDate') or '')[:10], 'original_agency': first.get('OriginalAgency'),
                'prime_sponsor_id': first.get('PrimeSponsorID'), 'requested_by_governor': first.get('RequestedByGovernor'),
                'versions': sorted({v.get('BillId') for v in vs if v.get('BillId')}),
                'chapter': None, 'state_link': link, 'votes': [{'roll_call_id': r} for r in ids],
                'sponsors': [{'name': first.get('Sponsor')}] if first.get('Sponsor') else []})
    out_bills.sort(key=lambda b: (b['session_name'], b['bill_number']), reverse=True)
    out_rolls.sort(key=lambda r: (r['date'], r['roll_call_id']), reverse=True)
    return {
        'schema_version': 1, 'state': 'WA', 'checked_on': date.today().isoformat(),
        'source': {'name': 'Washington State Legislature, Legislative Web Services', 'url': BASE,
                   'note': 'The Legislature’s own bill, roll call and member services; every bill links to app.leg.wa.gov.'},
        'rules': {'from_year': FROM_YEAR, 'cannabis_match': CANNABIS.pattern,
                  'passage': 'floor roll calls whose motion is final passage, a third reading, concurrence or a conference report'},
        'sessions': sorted(out_sessions, key=lambda s: s['year_start'], reverse=True),
        'bills': out_bills, 'roll_calls': out_rolls, 'people': dict(sorted(out_people.items())),
    }


def run(start):
    log, today = [], date.today().isoformat()
    since = f'{start}-01-01T00:00:00'
    try:
        versions = items(soap('LegislationService', 'GetLegislationIntroducedSince', timeout=900, sinceDate=since))
        log.append({'call': f'LegislationService GetLegislationIntroducedSince {since}', 'read_on': today, 'versions': len(versions)})
    except Exception as e:  # noqa: BLE001
        print(json.dumps([{'call': 'GetLegislationIntroducedSince', 'tried_on': today, 'result': f'failed: {e}'}]))
        return 1
    picked = pick_bills(versions, start)
    by_bien = defaultdict(dict)
    for key, val in picked.items():
        by_bien[key[0]][key] = val
    print('versions', len(versions), 'sample', [{k: v for k, v in (versions[0] if versions else {}).items() if not isinstance(v, (dict, list))}][:1])
    bienniums = []
    for bien in sorted(by_bien):
        try:
            members = member_index(items(soap('SponsorService', 'GetSponsors', biennium=bien)))
            log.append({'call': f'SponsorService GetSponsors {bien}', 'read_on': today, 'members': len(members)})
        except Exception as e:  # noqa: BLE001
            members = {}
            log.append({'call': f'SponsorService GetSponsors {bien}', 'tried_on': today, 'result': f'failed: {e}'})
        rolls = {}
        for (_b, num) in sorted(by_bien[bien]):
            try:
                rolls[num] = [r for r in items(soap('LegislationService', 'GetRollCalls', biennium=bien, billNumber=num)) if isinstance(r, dict)]
            except Exception as e:  # noqa: BLE001
                log.append({'call': f'LegislationService GetRollCalls {bien} {num}', 'tried_on': today, 'result': f'failed: {e}'})
            time.sleep(0.3)
        log.append({'biennium': bien, 'cannabis_bills': len(by_bien[bien]), 'roll_calls': sum(len(v) for v in rolls.values())})
        bienniums.append((bien, by_bien[bien], rolls, members))
    print(json.dumps(log, indent=1))
    if not bienniums:
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    rec = state_record(list(reversed(bienniums)))  # newest first, so a member's latest district is kept
    rec['retrievals'] = log
    (OUT / 'WA.json').write_text(json.dumps(rec, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--from-year', type=int, default=FROM_YEAR)
    return run(ap.parse_args(argv).from_year)


if __name__ == '__main__':
    sys.exit(main())

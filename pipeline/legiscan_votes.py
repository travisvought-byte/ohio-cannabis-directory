"""Cannabis bills, sponsors and roll-call votes for every state, from LegiScan's bulk datasets.

Owner direction, December 12, 2026: "Add votes for all states", so every lawmaker on the-reefer.com
shows how they voted on cannabis the way Ohio's lawmakers page does.

Source: LegiScan (https://legiscan.com), whose data is licensed CC BY 4.0. Each state session is one
dataset (a zip of bill, people and roll-call JSON files). Every bill and roll call keeps the link to the
legislature's own page (state_link), which is the primary record; LegiScan is the collector.

Needs the free API key in the LEGISCAN_API_KEY environment variable (an Actions secret). With no key
the run prints a notice and changes nothing. Datasets are cached by their hash, so a weekly run
downloads only sessions that changed.

Writes data/state-votes/<CODE>.json, one file per state, keeping every field the source gives for
the cannabis bills, their roll calls and every lawmaker who voted on or sponsored one.

    python -m pipeline.legiscan_votes                # every state
    python -m pipeline.legiscan_votes --only OH PA   # some states
"""
import argparse
import base64
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data/state-votes'
CACHE = Path(os.environ.get('LEGISCAN_CACHE', '/tmp/legiscan-cache'))
API = 'https://api.legiscan.com/'
OWN_SOURCE = {'AR', 'AZ', 'CA', 'CO', 'DE', 'FL', 'GA', 'IA', 'ID', 'IL', 'IN', 'KS', 'KY', 'LA', 'MD', 'ME', 'MN', 'MO', 'MS', 'MT', 'NC', 'ND', 'NE', 'NH', 'NJ', 'NM', 'NV', 'NY', 'OH', 'OK', 'OR', 'PA', 'RI', 'SC', 'SD', 'TX', 'UT', 'VA', 'VT', 'WI', 'WY'}  # pipeline/<xx>_votes.py read these legislatures' own files and pages
FROM_YEAR = 2017  # sessions ending this year or later: the years most states voted on medical, adult-use and hemp-THC laws
STATES = ('AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND '
          'OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY').split()

# A bill is a cannabis bill when its title, description or LegiScan subjects name the plant, its compounds or
# its programs. Hemp and THC products are in scope (owner brief: legalization, medical, decriminalization,
# record relief, hemp/THC, banking).
CANNABIS = re.compile(r'cannabi|marijuana|marihuana|\bhemp\b|tetrahydrocannabinol|\bTHC\b|\bCBD\b|cannabidiol|'
                      r'delta[- ]?[89]', re.I)
TOPICS = (  # first match wins; the label is shown on the page and used as a filter
    ('record', 'Record clearing', re.compile(r'expunge|seal(ing)? of record|record seal|vacat|clean slate|criminal record', re.I)),
    ('adult-use', 'Adult use', re.compile(r'adult[- ]use|recreational|personal use|legaliz|regulat(e|ion) (and tax|of) (cannabis|marijuana)|'
                                          r'retail (cannabis|marijuana)|cannabis (control|regulation)', re.I)),
    ('medical', 'Medical', re.compile(r'medical (cannabis|marijuana|marihuana)|medicinal|compassionate|patient|caregiver|'
                                      r'therapeutic|low[- ]thc|cannabidiol oil|epilep|qualifying (condition|patient)', re.I)),
    ('hemp', 'Hemp and THC products', re.compile(r'\bhemp\b|cbd\b|cannabidiol|delta[- ]?[89]|intoxicating|cannabinoid product|'
                                                 r'consumable', re.I)),
    ('decrim', 'Possession and penalties', re.compile(r'decriminal|possession|penalt|paraphernalia|civil (infraction|violation)|'
                                                      r'offense|crime|criminal|impaired|driving|DUI|OVI', re.I)),
    ('banking', 'Banking, tax and business', re.compile(r'\btax|bank|financial institution|license fee|excise|revenue|'
                                                       r'social equity|business', re.I)),
)
# Roll calls on a bill's passage, as opposed to amendments, procedure or committee motions. Shown on each
# lawmaker's own list; every roll call is in the roll-call table either way.
PASSAGE = re.compile(r'third reading|3rd reading|final passage|passage|\bpass(ed)?\b|concur|conference|override|'
                     r'adopt.*report|enroll|final reading|repass', re.I)
NOT_PASSAGE = re.compile(r'amendment|amend\b|motion to (table|lay|refer|recommit|reconsider)|table\b|reconsider', re.I)


def topic_of(text):
    for key, _label, rx in TOPICS:
        if rx.search(text):
            return key
    return 'other'


# Budget and procedure bills that LegiScan files under a cannabis subject only because one line funds a program
# (Alaska's operating budgets, Dec 21, 2026). The page says a budget is left out, so these never count by subject.
OMNIBUS = re.compile(r'\bapprop|operating budget|capital budget|general appropriation|\bbudget\b|'
                     r'suspend (the )?uniform rules', re.I)


def matched_on(bill):
    """Where the bill names cannabis: its title, LegiScan's subjects, or the opening of its description. An omnibus bill
    that mentions cannabis deep in a long description (a budget, a criminal code rewrite) is left out."""
    if CANNABIS.search(bill.get('title') or ''):
        return 'title'
    if OMNIBUS.search(bill.get('title') or ''):
        return None
    if any(CANNABIS.search(s.get('subject_name') or '') for s in bill.get('subjects') or []):
        return 'subject'
    if CANNABIS.search((bill.get('description') or '')[:300]):
        return 'description'
    return None


def is_cannabis(bill):
    return matched_on(bill) is not None


def is_passage(desc):
    return bool(desc and PASSAGE.search(desc) and not NOT_PASSAGE.search(desc))


def call(op, **params):
    key = os.environ.get('LEGISCAN_API_KEY', '').strip()
    query = urllib.parse.urlencode({'key': key, 'op': op, **params})
    for attempt in range(4):
        try:
            req = urllib.request.Request(API + '?' + query, headers={'User-Agent': 'the-reefer.com cannabis votes (CC BY 4.0 reuse)'})
            with urllib.request.urlopen(req, timeout=180) as r:
                data = json.loads(r.read().decode('utf-8'))
            if data.get('status') != 'OK':
                raise RuntimeError(f'LegiScan {op}: {json.dumps(data.get("alert") or data)[:800]}')
            return data
        except RuntimeError:
            raise
        except Exception as e:  # network trouble: wait and try again
            if attempt == 3:
                raise
            print(f'  retry {op} after {e}', file=sys.stderr)
            time.sleep(5 * (attempt + 1))


def dataset_zip(entry):
    """The session's zip, from the cache when its hash has not changed."""
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f'{entry["session_id"]}-{entry["dataset_hash"]}.zip'
    if not path.exists():
        data = call('getDataset', id=entry['session_id'], access_key=entry['access_key'])
        path.write_bytes(base64.b64decode(data['dataset']['zip']))
    return zipfile.ZipFile(io.BytesIO(path.read_bytes()))


def read_session(zf):
    bills, people, votes = {}, {}, {}
    for name in zf.namelist():
        if not name.endswith('.json'):
            continue
        part = name.replace('\\', '/').split('/')
        kind = part[-2] if len(part) >= 2 else ''
        doc = json.loads(zf.read(name).decode('utf-8'))
        if kind == 'bill' and 'bill' in doc:
            bills[doc['bill']['bill_id']] = doc['bill']
        elif kind == 'people' and 'person' in doc:
            people[doc['person']['people_id']] = doc['person']
        elif kind == 'vote' and 'roll_call' in doc:
            votes[doc['roll_call']['roll_call_id']] = doc['roll_call']
    return bills, people, votes


def state_record(code, sessions):
    """sessions: [(dataset list entry, (bills, people, votes))] for one state."""
    out_bills, out_rolls, out_people, out_sessions = [], [], {}, []
    for entry, (bills, people, votes) in sessions:
        sess = {k: entry.get(k) for k in ('session_id', 'session_name', 'session_title', 'year_start', 'year_end', 'special',
                                           'dataset_hash', 'dataset_date')}
        picked = [b for b in bills.values() if is_cannabis(b)]
        sess['bills_total'] = len(bills)
        sess['cannabis_bills'] = len(picked)
        out_sessions.append(sess)
        for b in picked:
            text = ' '.join([b.get('title') or '', b.get('description') or ''])
            b = dict(b)
            b['topic'] = topic_of(text)
            b['matched_on'] = matched_on(b)
            b['session_name'] = entry.get('session_name')
            out_bills.append(b)
            for sp in b.get('sponsors') or []:
                pid = sp.get('people_id')
                if pid in people:
                    out_people[pid] = people[pid]
            for summary in b.get('votes') or []:
                rc = votes.get(summary.get('roll_call_id'))
                if rc is None:
                    continue
                rc = {**summary, **rc}  # the bill's summary carries url and state_link; the vote file carries each member's vote
                rc['bill_number'] = b.get('bill_number')
                rc['session_name'] = entry.get('session_name')
                rc['is_passage'] = is_passage(rc.get('desc'))
                rc['votes'] = [{'people_id': v.get('people_id'), 'vote_id': v.get('vote_id'), 'vote_text': v.get('vote_text')}
                               for v in rc.get('votes') or []]
                for v in rc['votes']:
                    if v['people_id'] in people:
                        out_people[v['people_id']] = people[v['people_id']]
                out_rolls.append(rc)
    out_bills.sort(key=lambda b: (b.get('session_id') or 0, b.get('bill_number') or ''), reverse=True)
    out_rolls.sort(key=lambda r: (r.get('date') or '', r.get('roll_call_id') or 0), reverse=True)
    return {
        'schema_version': 1,
        'state': code,
        'checked_on': date.today().isoformat(),
        'source': {'name': 'LegiScan', 'url': 'https://legiscan.com/', 'license': 'CC BY 4.0',
                   'license_url': 'https://creativecommons.org/licenses/by/4.0/',
                   'note': 'Collected from each legislature’s own records; every bill and roll call links to the legislature’s page.'},
        'rules': {'from_year': FROM_YEAR, 'cannabis_match': CANNABIS.pattern,
                  'passage_match': PASSAGE.pattern, 'passage_exclude': NOT_PASSAGE.pattern},
        'sessions': sorted(out_sessions, key=lambda s: (s.get('year_end') or 0, s.get('session_id') or 0), reverse=True),
        'bills': out_bills,
        'roll_calls': out_rolls,
        'people': {str(k): v for k, v in sorted(out_people.items())},
    }


def run(codes):
    if not os.environ.get('LEGISCAN_API_KEY', '').strip():
        print('::notice::LEGISCAN_API_KEY is not set, so no votes were pulled. Add the free key as an Actions secret.')
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    log = []
    for code in codes:
        if code in OWN_SOURCE:  # read from the legislature's own files by its own puller
            continue
        try:
            listing = call('getDatasetList', state=code)['datasetlist']
            chosen = [e for e in listing if int(e.get('year_end') or 0) >= FROM_YEAR]
            sessions = [(e, read_session(dataset_zip(e))) for e in sorted(chosen, key=lambda e: e['session_id'])]
            rec = state_record(code, sessions)
            (OUT / f'{code}.json').write_text(json.dumps(rec, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
            log.append({'state': code, 'ok': True, 'sessions': len(sessions), 'bills': len(rec['bills']),
                        'roll_calls': len(rec['roll_calls']), 'people': len(rec['people'])})
            print(f'{code}: {len(sessions)} sessions, {len(rec["bills"])} cannabis bills, {len(rec["roll_calls"])} roll calls')
        except Exception as e:  # one state's trouble never stops the others; it is logged and its old file kept
            log.append({'state': code, 'ok': False, 'error': str(e)[:800]})
            print(f'{code}: FAILED {e}', file=sys.stderr)
            if 'suspended' in str(e).lower():  # LegiScan has paused dataset access: ask no more until it lifts
                rest = [c for c in codes[codes.index(code) + 1:] if c not in OWN_SOURCE]
                log.extend({'state': c, 'ok': False, 'error': 'not tried: LegiScan dataset access suspended this run'} for c in rest)
                print(f'Not tried this run (LegiScan dataset access suspended): {" ".join(rest)}', file=sys.stderr)
                break
    today = date.today().isoformat()
    for entry in log:
        entry['run_on'] = today
    try:  # a run for some states keeps the others' last entries
        earlier = json.loads((OUT / '_run-log.json').read_text(encoding='utf-8')).get('states', [])
    except (OSError, ValueError):
        earlier = []
    ran = {e['state'] for e in log}
    log = sorted([e for e in earlier if isinstance(e, dict) and e.get('state') not in ran] + log, key=lambda e: e['state'])
    (OUT / '_run-log.json').write_text(json.dumps({'run_on': today, 'states': log}, indent=1) + '\n')
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', nargs='*', default=[])
    args = ap.parse_args(argv)
    codes = [c.upper() for c in args.only] or list(STATES)
    return run(codes)


if __name__ == '__main__':
    sys.exit(main())

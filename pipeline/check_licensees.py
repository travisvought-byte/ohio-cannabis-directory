"""Check the licensee ledgers and their sources before anything is committed.

  python -m pipeline.check_licensees              every ledger
  python -m pipeline.check_licensees --only CO    one state
  python -m pipeline.check_licensees --since main also fail if any record ID that exists on
                                                  that git ref is gone (records are never deleted)

Exits non-zero with a list of problems. Run by tests/test_licensees.py and the mining workflow.
"""
import argparse
import json
import re
import subprocess
import sys

from pipeline.common import (CATEGORIES, EVIDENCE_LEVELS, LEDGERS, LICENSEE_FIELDS, PERSONAL_COLUMN, ROOT, SNAPSHOTS,
                             load_json, registry)
from pipeline.ledger import RECORD_ORDER

DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
ID = re.compile(r'^us-[a-z]{2}-[a-z0-9][a-z0-9-]*$')
FORBIDDEN = re.compile(r'owner|contact|e-?mail|cell|mobile|first.?name|last.?name|principal|officer|ssn|birth', re.I)
EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
US_BOUNDS = (18.5, 72.0, -180.0, -66.0)


def check_source(s, problems):
    sid = s['id']
    if not re.match(r'^us-[a-z]{2}-[a-z0-9-]+$', sid):
        problems.append(f'{sid}: id must look like us-<state>-<what>')
    for k in ('publisher', 'title', 'landing_url', 'evidence_level', 'fetch', 'map', 'status', 'kept_rule', 'label'):
        if not s.get(k):
            problems.append(f'{sid}: missing {k}')
    if not str(s.get('landing_url', '')).startswith('https://'):
        problems.append(f'{sid}: landing_url must be https')
    if s.get('evidence_level') not in EVIDENCE_LEVELS:
        problems.append(f'{sid}: evidence_level {s.get("evidence_level")!r} unknown')
    if s.get('evidence_level') == 'business-own-page':
        problems.append(f'{sid}: licensee lists must come from the regulator or an official portal')
    for field, rule in s.get('map', {}).items():
        if field not in LICENSEE_FIELDS:
            problems.append(f'{sid}: map field {field!r} is not a licensee field (people go under "private")')
        if field not in ('phone', 'website') and re.search(r'contact|owner name|manager|agent name|first name|last name',
                                                           json.dumps(rule), re.I):
            problems.append(f'{sid}: map field {field!r} reads a people column; put it under "private"')
    for field in s.get('private', {}):
        if field not in ('owners', 'contact', 'email', 'cell'):
            problems.append(f'{sid}: private field {field!r} unknown')
    if s.get('status') == 'active' and s['fetch'].get('method') == 'manual':
        problems.append(f'{sid}: an active source cannot be manual')


def check_ledger(code, problems, since=None):
    path = LEDGERS / f'{code}.json'
    led = load_json(path)
    if led['state'] != code:
        problems.append(f'{path.name}: state {led["state"]!r} does not match file name')
    srcs = {s['id']: s for s in led.get('sources', [])}
    if not srcs:
        problems.append(f'{code}: ledger has no sources')
    for sid, s in srcs.items():
        if not DATE.match(s.get('retrieved_on', '')):
            problems.append(f'{code}: source {sid} has no retrieval date')
        if not str(s.get('landing_url', '')).startswith('https://'):
            problems.append(f'{code}: source {sid} has no https landing_url')
        if not (SNAPSHOTS / f'{sid}.json').exists():
            problems.append(f'{code}: source {sid} has no committed snapshot in data/sources/pipeline/')
    ids = set()
    for r in led['records']:
        rid = r.get('id', '?')
        if rid in ids:
            problems.append(f'{code}: duplicate id {rid}')
        ids.add(rid)
        if not ID.match(rid) or not rid.startswith(f'us-{code.lower()}-'):
            problems.append(f'{code}: bad id {rid}')
        if set(r) - set(RECORD_ORDER):
            problems.append(f'{code}: {rid} has unknown fields {sorted(set(r) - set(RECORD_ORDER))}')
        if not r.get('name'):
            problems.append(f'{code}: {rid} has no name')
        if r.get('category') not in CATEGORIES:
            problems.append(f'{code}: {rid} category {r.get("category")!r} unknown')
        for c in r.get('also', []):
            if c not in CATEGORIES:
                problems.append(f'{code}: {rid} also-category {c!r} unknown')
        if r.get('active') not in (True, False, None):
            problems.append(f'{code}: {rid} active must be true, false or null')
        if r.get('source_id') not in srcs:
            problems.append(f'{code}: {rid} cites source {r.get("source_id")!r} not in the ledger')
        for d in ('first_seen', 'last_seen'):
            if not DATE.match(r.get(d) or ''):
                problems.append(f'{code}: {rid} {d} missing')
        if r.get('first_seen', '') > r.get('last_seen', ''):
            problems.append(f'{code}: {rid} first_seen after last_seen')
        if r.get('on_list') is False and r.get('active') is not False:
            problems.append(f'{code}: {rid} is off the list but not marked inactive')
        if (r.get('lat') is None) != (r.get('lon') is None) or (r.get('lat') is not None and r.get('geo') not in ('regulator', 'census')):
            problems.append(f'{code}: {rid} coordinates need both lat and lon and a geo of regulator or census')
        if r.get('lat') is not None and not (US_BOUNDS[0] <= r['lat'] <= US_BOUNDS[1] and US_BOUNDS[2] <= r['lon'] <= US_BOUNDS[3]):
            problems.append(f'{code}: {rid} coordinates outside the United States')
        for k in (r.get('extra') or {}):
            if FORBIDDEN.search(k):
                problems.append(f'{code}: {rid} extra column {k!r} looks like a person field; list it under "private"')
        text = json.dumps({k: v for k, v in r.items() if k != 'website'})
        if EMAIL.search(text):
            problems.append(f'{code}: {rid} carries an email address; emails go only to the private CRM')
    if since:
        try:
            old = subprocess.run(['git', 'show', f'{since}:data/licensees/{code}.json'], cwd=ROOT, capture_output=True,
                                 text=True, check=True).stdout
        except subprocess.CalledProcessError:
            old = None
        if old:
            gone = {r['id'] for r in json.loads(old)['records']} - ids
            if gone:
                problems.append(f'{code}: {len(gone)} record(s) deleted since {since} (never delete): {sorted(gone)[:5]}')
    return led


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--only', nargs='*')
    ap.add_argument('--since')
    args = ap.parse_args(argv)
    wanted = {o.upper() for o in (args.only or [])}
    problems = []
    ids = set()
    for s in registry()['sources']:
        if s['topic'] != 'licensees':
            continue
        if s['id'] in ids:
            problems.append(f'{s["id"]}: duplicate source id')
        ids.add(s['id'])
        if not wanted or s['jurisdiction'] in wanted:
            check_source(s, problems)
    total = 0
    for path in sorted(LEDGERS.glob('*.json')):
        if wanted and path.stem not in wanted:
            continue
        led = check_ledger(path.stem, problems, args.since)
        total += len(led['records'])
    for p in problems[:200]:
        print('PROBLEM', p)
    if problems:
        print(f'{len(problems)} problem(s).')
        return 1
    print(f'PASS: {total:,} licensee records, sources dated and official, no people fields, no deletions checked'
          + (f' against {args.since}' if args.since else '') + '.')
    return 0


if __name__ == '__main__':
    sys.exit(main())

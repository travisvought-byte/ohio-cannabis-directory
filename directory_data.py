"""Shared directory data and release metadata for reproducible public builds."""
import csv
import hashlib
import json
import os
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT_OF_SCOPE = 'Out of scope — flagged for removal or separate list'
RELEASE = json.loads((ROOT / 'release.json').read_text())
RELEASE_DATE = date.fromisoformat(RELEASE['released_on'])


def event_today():
    """The day public pages count events from: the real build day (DIRECTORY_EVENT_TODAY=YYYY-MM-DD pins it).
    Past events are left out of what pages publish (owner direction, December 19, 2026: "take down everything
    that's passed"); their canonical records stay in data/directory.json."""
    pinned = os.environ.get('DIRECTORY_EVENT_TODAY')
    return date.fromisoformat(pinned) if pinned else max(RELEASE_DATE, date.today())

def load_directory():
    return json.loads((ROOT / 'data/directory.json').read_text())

def load_records(include_withdrawn=True):
    return [r['legacy_record'] for r in load_directory()['organizations'] if 'legacy_record' in r and (include_withdrawn or r.get('scope') != 'withdrawn')]

def load_relationship_records():
    return [dict(r['legacy_record'], **{'Relationship Group': r['group']}) for r in load_directory()['relationships']]

def load_seed_records():
    return [r['legacy_seed_record'] for r in load_directory()['services'] if r.get('origin') == 'seed-profile']

def load_resource_routes():
    return [(r['pathway_id'], r['title'], [(i['name'], i['url'], i['description']) for i in r['items']]) for r in load_directory()['resource_routes']]

def load_event_routes():
    return load_directory()['event_routes']


def load_event_spotlights():
    return load_directory().get('event_spotlights', [])

def script_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')

def relationship_id(row):
    key = '|'.join(row[k] for k in ('Organization A', 'Organization B / Counterparty', 'Relationship Type'))
    return 'rel-' + hashlib.sha256(key.encode()).hexdigest()[:12]

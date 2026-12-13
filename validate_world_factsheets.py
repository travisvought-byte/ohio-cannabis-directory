"""Validate the world key-fact sheets (data/world-factsheets.json).

Every fact and every law entry (where one is given) must cite at least one source; every source must be an
official one (statute, government or regulator), served over https, with the date it was
read. News, advocacy and research pages are not accepted as the source of a legal fact
here. Every country must already have a guide in data/world-permissions.json, and every
listed source must be cited. Run: python validate_world_factsheets.py
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PATH = ROOT / 'data/world-factsheets.json'
WORLD = ROOT / 'data/world-permissions.json'
OFFICIAL_KINDS = {'statute', 'government', 'regulator'}
# Hosts that are never an official source, even when a page there quotes the law.
NOT_OFFICIAL = re.compile(r'(wikipedia\.org|mondaq\.com|cms\.law|chambers\.com|lexology\.com|mjbizdaily\.com|'
                          r'justia\.com|lawphil\.net|norml\.org|leafly\.com|buzer\.de|lxgesetze\.de)', re.I)


def _date(value, where, allow_blank=False):
    if allow_blank and value == '':
        return None
    assert isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value), f'{where}: expected YYYY-MM-DD, got {value!r}'
    return date.fromisoformat(value)


def _text(value, where):
    assert isinstance(value, str) and value.strip(), f'{where}: text is required'
    assert value == value.strip() and '  ' not in value, f'{where}: stray whitespace'


def validate(data, world=None):
    world = world if world is not None else json.loads(WORLD.read_text(encoding='utf-8'))
    as_of = _date(data['as_of'], 'as_of')
    assert set(data['allowed_kinds']) == OFFICIAL_KINDS, 'allowed_kinds must be the official kinds'
    fields = [f['id'] for f in data['fields']]
    assert len(fields) == len(set(fields)), 'duplicate field id'
    for f in data['fields']:
        _text(f['label'], f'field {f["id"]}')
    sources = {}
    for s in data['sources']:
        sid = s['id']
        assert sid not in sources, f'duplicate source id {sid}'
        assert sid.startswith('fs-'), f'{sid}: fact-sheet source ids start with fs-'
        assert s['kind'] in OFFICIAL_KINDS, f'{sid}: kind {s["kind"]!r} is not an official source'
        assert s['url'].startswith('https://'), f'{sid}: source URL must be https'
        assert not NOT_OFFICIAL.search(s['url']), f'{sid}: {s["url"]} is not an official host'
        for key in ('publisher', 'title'):
            _text(s[key], f'{sid}.{key}')
        assert _date(s['retrieved_on'], f'{sid}.retrieved_on') <= as_of, f'{sid}: read after as_of'
        sources[sid] = s
    used = set()
    statuses = world['statuses']
    for code, c in data['countries'].items():
        assert code in world['countries'], f'{code}: no country guide in world-permissions.json'
        law = c['law']  # None when no official source read so far names the law
        if law is not None:
            _text(law['name'], f'{code}.law.name')
            _text(law['citation'], f'{code}.law.citation')
            assert not law['citation'].endswith('.'), f'{code}.law.citation: the page adds the full stop'
            _date(law['date'], f'{code}.law.date', allow_blank=True)
            assert law['source_ids'], f'{code}.law: at least one source'
            used |= set(law['source_ids'])
        assert c['facts'], f'{code}: no facts'
        assert list(c['facts']) == [f for f in fields if f in c['facts']], f'{code}: facts out of field order'
        for key, fact in c['facts'].items():
            where = f'{code}.{key}'
            assert key in fields, f'{where}: unknown field'
            _text(fact['text'], where)
            assert fact['source_ids'], f'{where}: at least one source'
            assert len(fact['source_ids']) == len(set(fact['source_ids'])), f'{where}: duplicate source'
            used |= set(fact['source_ids'])
            if 'status' in fact:
                assert key in ('recreational', 'medical'), f'{where}: only recreational and medical carry a status'
                assert fact['status'] in statuses and fact['status'] != 'not-reviewed', f'{where}: bad status {fact["status"]!r}'
        assert _date(c['reviewed_on'], f'{code}.reviewed_on') <= as_of
    missing = used - set(sources)
    assert not missing, f'cited but not listed: {sorted(missing)}'
    unused = set(sources) - used
    assert not unused, f'listed but never cited: {sorted(unused)}'
    return data


if __name__ == '__main__':
    d = validate(json.loads((Path(sys.argv[1]) if len(sys.argv) > 1 else PATH).read_text(encoding='utf-8')))
    n = sum(len(c['facts']) for c in d['countries'].values())
    print(f'PASS: {len(d["countries"])} country fact sheets, {n} facts, {len(d["sources"])} official sources.')

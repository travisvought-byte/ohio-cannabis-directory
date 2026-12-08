"""Keep one permanent licensee record per license, state by state, in data/licensees/<XX>.json.

Each fresh pull of a regulator's licensee list (normalized into .pipeline-cache/normalized/)
is folded into the state's ledger:

  * Same license: matched first by license number, then (for rows without one) by street
    address + ZIP with a matching name, licensee or DBA, within the same category.
  * New license: added with a stable ID (us-<state>-<license number>, or us-<state>-x<hash>
    of name + address when the list gives no number). IDs never change and are never reused;
    the private CRM is keyed to them.
  * Changed details: the newest pull wins; first_seen is kept, last_seen moves forward.
  * Missing from the newest pull: the record stays, marked inactive with the date it was last
    listed ("never delete"). A closed, revoked, expired or surrendered status marks it
    inactive too. A license that comes back is active again.
  * A pull that suddenly lists fewer than half the licenses it listed before is held back
    (the regulator's file probably changed shape) and nothing is marked inactive.

Run: python -m pipeline.ledger [--only XX ...]   (after pipeline.normalize)
"""
import argparse
import hashlib
import json
from collections import Counter, defaultdict

from pipeline.common import (CATEGORIES, LEDGERS, NORMALIZED, licensee_id, load_json, norm_key, registry, today)

RECORD_ORDER = ('id', 'name', 'licensee', 'dba', 'category', 'also', 'license_type', 'license_number', 'status', 'active',
                'status_note', 'status_date', 'issued', 'expires', 'address', 'street', 'street2', 'city', 'county',
                'state', 'zip', 'lat', 'lon', 'geo', 'phone', 'website', 'ein', 'business_structure', 'opened',
                'source_id', 'lists', 'first_seen', 'last_seen', 'on_list', 'extra')
DETAIL_FIELDS = ('name', 'licensee', 'dba', 'category', 'also', 'license_type', 'license_number', 'status', 'status_date',
                 'issued', 'expires', 'address', 'street', 'street2', 'city', 'county', 'state', 'zip', 'phone',
                 'website', 'ein', 'business_structure', 'opened', 'extra')
HOLD_BACK_RATIO = 0.5


class SuspiciousDrop(Exception):
    pass


def ledger_path(code):
    return LEDGERS / f'{code.upper()}.json'


def load_ledger(code):
    return load_json(ledger_path(code), {'state': code.upper(), 'updated_on': None, 'sources': [], 'records': []})


def save_ledger(ledger):
    """One record per line: small files, readable diffs, and safe to merge state by state."""
    recs = sorted(ledger['records'], key=lambda r: r['id'])
    counts = Counter(r['category'] for r in recs)
    ledger['counts'] = {
        'records': len(recs),
        'active': sum(1 for r in recs if r.get('active') is True),
        'inactive': sum(1 for r in recs if r.get('active') is False),
        'status_unknown': sum(1 for r in recs if r.get('active') is None),
        'with_map_pin': sum(1 for r in recs if r.get('lat') is not None),
        'by_category': {c: counts[c] for c in CATEGORIES if counts.get(c)},
    }
    head = {k: ledger[k] for k in ('state', 'updated_on', 'purpose', 'counts', 'sources') if k in ledger}
    head.setdefault('purpose', 'Every cannabis license this state\'s regulator has listed, one record per license, '
                    'built by pipeline/ledger.py from the dated lists in "sources". Records are never deleted: a '
                    'license that leaves the list is marked inactive with the date it was last listed. Generated; '
                    'do not hand-edit.')
    lines = [json.dumps({k: r[k] for k in RECORD_ORDER if k in r}, ensure_ascii=False, separators=(',', ':')) for r in recs]
    text = json.dumps(head, ensure_ascii=False, indent=1)[:-2] + ',\n "records": [\n' + ',\n'.join(lines) + '\n ]\n}\n'
    path = ledger_path(ledger['state'])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def addr_key(r):
    street = r.get('street') or (r.get('address') or '').split(',')[0]
    return norm_key(street) + (r.get('zip') or '') if street else ''


def names(r):
    return {norm_key(r.get(k)) for k in ('name', 'licensee', 'dba') if r.get(k)} - {''}


def name_match(a, b):
    for x in names(a):
        for y in names(b):
            if x in y or y in x:
                return True
    return False


def compose(row, source_id, retrieved_on):
    rec = {k: row[k] for k in DETAIL_FIELDS if row.get(k) not in (None, '', {})}
    rec['active'] = row.get('active')
    if row.get('lat') is not None and row.get('lon') is not None:
        rec['lat'], rec['lon'], rec['geo'] = row['lat'], row['lon'], 'regulator'
    rec['source_id'] = source_id
    rec['lists'] = {source_id: retrieved_on}
    return rec


def fold(ledger, snap, rows):
    """Fold one source's fresh rows into the ledger. Returns counts."""
    sid, on = snap['source_id'], snap['retrieved_on']
    code = ledger['state']
    recs = ledger['records']
    by_id = {r['id']: r for r in recs}
    by_addr = defaultdict(list)
    for r in recs:
        if addr_key(r):
            by_addr[addr_key(r)].append(r)
    before = sum(1 for r in recs if r.get('lists', {}).get(sid) and r.get('on_list'))
    if before >= 20 and len(rows) < before * HOLD_BACK_RATIO:
        raise SuspiciousDrop(f'{sid}: {len(rows)} rows now vs {before} listed before; held back for a person to check')
    counts = Counter()
    seen = set()
    by_lic = defaultdict(list)
    for r in recs:
        if r.get('license_number'):
            by_lic[norm_key(r['license_number'])].append(r)
    for row in rows:
        new = compose(row, sid, on)
        rid = licensee_id(code, row.get('license_number'), row.get('name'), row.get('street') or row.get('address'), row.get('zip'))
        match = None
        if row.get('license_number'):
            # One license can cover several locations (New York, for one). Same license + same
            # address is the same record; same license at a new address is its own record.
            cands = by_lic.get(norm_key(row['license_number']), [])
            match = next((m for m in cands if addr_key(m) == addr_key(new)), None)
            if match is None and len(cands) == 1 and (not addr_key(cands[0]) or not addr_key(new)):
                match = cands[0]
            if match is None and cands:
                rid = f'{rid}-{hashlib.sha1(addr_key(new).encode()).hexdigest()[:6]}'
        if match is None and addr_key(new):
            match = next((m for m in by_addr.get(addr_key(new), []) if m['category'] == new['category'] and name_match(m, new)
                          and (not m.get('license_number') or not new.get('license_number'))), None)
        if match is not None and match['id'] in seen:  # the same license twice in one pull
            counts['duplicates_merged'] += 1
            for k, v in new.items():
                if k not in match and k not in ('lists',):
                    match[k] = v
            cats = [c for c in [new['category'], *new.get('also', [])] if c != match['category']]
            if cats:
                match['also'] = sorted(set(match.get('also', [])) | set(cats))
            continue
        if match is None:
            new['id'] = rid
            new['first_seen'] = on
            new['last_seen'] = on
            new['on_list'] = True
            recs.append(new)
            by_id[rid] = new
            if new.get('license_number'):
                by_lic[norm_key(new['license_number'])].append(new)
            if addr_key(new):
                by_addr[addr_key(new)].append(new)
            seen.add(rid)
            counts['added'] += 1
            continue
        seen.add(match['id'])
        was_active = match.get('active')
        changed = any(match.get(k) != new.get(k) for k in DETAIL_FIELDS if new.get(k) is not None)
        for k in DETAIL_FIELDS:
            if new.get(k) is not None:
                match[k] = new[k]
        if new.get('geo') == 'regulator':
            match['lat'], match['lon'], match['geo'] = new['lat'], new['lon'], 'regulator'
        elif match.get('geo') == 'census' and changed and any(match.get(k) != new.get(k) for k in ('street', 'zip')):
            match.pop('lat', None), match.pop('lon', None), match.pop('geo', None)
        match['active'] = new['active']
        match.pop('status_note', None)
        match.setdefault('lists', {})[sid] = on
        match['last_seen'] = max(match.get('last_seen') or on, on)
        match['on_list'] = True
        if was_active is False and new['active'] is not False:
            counts['reactivated'] += 1
        elif was_active is not False and new['active'] is False:
            counts['inactivated'] += 1
        counts['updated' if changed else 'unchanged'] += 1
    # Licenses this source listed before but not now: keep them, mark inactive.
    for r in recs:
        if r['id'] in seen or sid not in r.get('lists', {}):
            continue
        latest = {s['id']: s['retrieved_on'] for s in ledger['sources']}
        latest[sid] = on
        still = any(latest.get(s) == d for s, d in r['lists'].items() if s != sid)
        if r.get('on_list') and not still:
            r['on_list'] = False
            if r.get('active') is not False:
                counts['inactivated'] += 1
            r['active'] = False
            r['status_note'] = f'Not on the regulator\'s list retrieved {on}; last listed {r["lists"][sid]}.'
    return dict(counts)


def source_meta(snap):
    keep = ('source_id', 'topic', 'publisher', 'title', 'label', 'landing_url', 'download_url', 'retrieved_on', 'sha256',
            'evidence_level', 'evidence_meaning', 'export_rows', 'kept_rows', 'kept_rule', 'limitations')
    meta = {k: snap[k] for k in keep if k in snap}
    meta['id'] = meta.pop('source_id')
    return meta


def update(code, only_sources=None, log=print):
    """Fold every fresh normalized snapshot for this state. Returns {source_id: counts}."""
    ledger = load_ledger(code)
    results = {}
    for path in sorted(NORMALIZED.glob(f'us-{code.lower()}-*.json')):
        snap = json.loads(path.read_text(encoding='utf-8'))
        if snap['jurisdiction'] != code.upper() or (only_sources and snap['source_id'] not in only_sources):
            continue
        try:
            counts = fold(ledger, snap, snap['rows'])
        except SuspiciousDrop as err:
            log(f'HELD     {err}')
            results[snap['source_id']] = {'held_back': str(err)}
            continue
        ledger['sources'] = [s for s in ledger['sources'] if s['id'] != snap['source_id']] + [source_meta(snap)]
        ledger['sources'].sort(key=lambda s: s['id'])
        ledger['updated_on'] = max(ledger.get('updated_on') or '', snap['retrieved_on'])
        results[snap['source_id']] = counts
        log(f'ledger   {snap["source_id"]}: {counts}')
    if results:
        save_ledger(ledger)
    return results


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--only', nargs='*')
    args = ap.parse_args(argv)
    wanted = {o.upper() for o in (args.only or [])}
    states = sorted({s['jurisdiction'] for s in registry()['sources'] if s['topic'] == 'licensees' and s['scope'] == 'state'})
    for code in states:
        if wanted and code not in wanted and not any(w.lower().startswith(f'us-{code.lower()}-') for w in wanted):
            continue
        update(code)


if __name__ == '__main__':
    main()

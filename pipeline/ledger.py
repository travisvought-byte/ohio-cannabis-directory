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
import re
from collections import Counter, defaultdict

from pipeline.common import (CATEGORIES, LEDGERS, ROOT, NORMALIZED, licensee_id, load_json, norm_key, registry, today)

RECORD_ORDER = ('id', 'name', 'licensee', 'dba', 'category', 'also', 'license_type', 'license_number', 'status', 'active',
                'status_note', 'status_date', 'issued', 'expires', 'address', 'street', 'street2', 'city', 'county',
                'state', 'zip', 'lat', 'lon', 'geo', 'phone', 'website', 'ein', 'business_structure', 'opened',
                'source_id', 'lists', 'first_seen', 'last_seen', 'on_list', 'corrected', 'extra')
DETAIL_FIELDS = ('name', 'licensee', 'dba', 'category', 'also', 'license_type', 'license_number', 'status', 'status_date',
                 'issued', 'expires', 'address', 'street', 'street2', 'city', 'county', 'state', 'zip', 'phone',
                 'website', 'ein', 'business_structure', 'opened', 'extra')
HOLD_BACK_RATIO = 0.5
CORRECTIONS = ROOT / 'data/licensee-corrections.json'


class SuspiciousDrop(Exception):
    pass


def ledger_path(code):
    return LEDGERS / f'{code.upper()}.json'


def load_ledger(code):
    return load_json(ledger_path(code), {'state': code.upper(), 'updated_on': None, 'sources': [], 'records': []})


def apply_corrections(ledger):
    """Apply data/licensee-corrections.json to this state's records (matched by license number,
    then by ID). Runs on every save, so a regulator's fresh pull can never undo a correction a
    licensee asked for. A null value hides the field. Returns how many records it touched."""
    touched = 0
    for c in load_json(CORRECTIONS, {'corrections': []})['corrections']:
        if c['state'].upper() != ledger['state']:
            continue
        hits = [r for r in ledger['records']
                if (c.get('license_number') and norm_key(number_of(r)) == norm_key(c['license_number']))
                or (c.get('id') and r['id'] == c['id'])]
        for r in hits:
            for k, v in c['fields'].items():
                if v is None:
                    r.pop(k, None)
                else:
                    r[k] = v
            r['corrected'] = {'fields': sorted(c['fields']), 'checked_on': c['checked_on'],
                              'note': 'Corrected at the licensee\'s request; see data/licensee-corrections.json.'}
            touched += 1
    return touched


def save_ledger(ledger):
    """One record per line: small files, readable diffs, and safe to merge state by state."""
    apply_corrections(ledger)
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


def number_of(r):
    """The key a record is filed under: its license number, or its EIN for unlicensed organizations."""
    if r.get('license_number'):
        return r['license_number']
    if r.get('ein'):
        return 'ein-' + re.sub(r'[^0-9]', '', r['ein'])
    return None


def _newest_first(date):
    """'2027-03-01' sorts before '2025-03-01' and both before a missing date."""
    return tuple(-ord(c) for c in date or '') + (0,)


def current_first(r):
    """When a list repeats one license (an old term and the current one), the current term leads:
    latest expiry, then latest issue or status date, then active before unknown before inactive."""
    return (_newest_first(r.get('expires')), _newest_first(r.get('issued') or r.get('status_date')),
            {True: 0, None: 1, False: 2}[r.get('active')], json.dumps(r, sort_keys=True, ensure_ascii=False))


def merge_rows(rows):
    """Several rows of one pull that describe the same record -> one row (order-independent)."""
    rows = sorted(rows, key=current_first)
    base = dict(rows[0])
    cats = {base['category'], *base.get('also', [])}
    for r in rows[1:]:
        for k, v in r.items():
            if base.get(k) in (None, '', {}) and v not in (None, '', {}):
                base[k] = v
        cats |= {r['category'], *r.get('also', [])}
    also = sorted(cats - {base['category']})
    if also:
        base['also'] = also
    return base


def units(rows):
    """Group one pull into records, deterministically.

    Rows with the same license number (or EIN) and street address are one record. One license
    at several addresses is one record per address; rows of that license with no address join
    its first address. Rows with no number group by address + name."""
    groups, loose = defaultdict(list), defaultdict(list)
    for r in rows:
        n = number_of(r)
        if n:
            groups[norm_key(n)].append(r)
        else:
            loose[(addr_key(r), norm_key(r.get('name')), r.get('category'))].append(r)
    out = []
    for key in sorted(groups):
        g = groups[key]
        addressed = sorted({addr_key(r) for r in g if addr_key(r)})
        if not addressed:
            buckets = [('', g)]
        else:
            buckets = [(a, [r for r in g if addr_key(r) == a]) for a in addressed]
            buckets[0] = (addressed[0], buckets[0][1] + [r for r in g if not addr_key(r)])
        for i, (a, b) in enumerate(buckets):
            out.append({'number': number_of(b[0]), 'addr': a, 'first': i == 0, 'single': len(buckets) == 1,
                        'row': merge_rows(b), 'dupes': len(b) - 1})
    for key in sorted(loose, key=lambda k: tuple(str(x) for x in k)):
        b = loose[key]
        out.append({'number': None, 'addr': key[0], 'first': True, 'single': True, 'row': merge_rows(b), 'dupes': len(b) - 1})
    return out


def fold(ledger, snap, rows):
    """Fold one source's fresh rows into the ledger. Returns counts. Running the same pull twice
    changes nothing."""
    sid, on = snap['source_id'], snap['retrieved_on']
    code = ledger['state']
    recs = ledger['records']
    before = sum(1 for r in recs if r.get('lists', {}).get(sid) and r.get('on_list'))
    if before >= 20 and len(rows) < before * HOLD_BACK_RATIO:
        raise SuspiciousDrop(f'{sid}: {len(rows)} rows now vs {before} listed before; held back for a person to check')
    by_id = {r['id']: r for r in recs}
    by_lic, by_addr = defaultdict(list), defaultdict(list)
    for r in recs:
        if number_of(r):
            by_lic[norm_key(number_of(r))].append(r)
        if addr_key(r):
            by_addr[addr_key(r)].append(r)
    counts = Counter()
    seen = set()
    pull = [(u, compose(u['row'], sid, on)) for u in units(rows)]
    # Names this pull lists at each address without a license number. A loose name match may not
    # take a record whose own name is still listed there (Montana lists only the town, and one town
    # can hold "Bloom" and "Bloom Billings Heights").
    listed = {(u['addr'], norm_key(n.get('name')), n['category']) for u, n in pull if not u['number'] and u['addr']}
    for u, new in pull:
        row, a = u['row'], u['addr']
        counts['duplicates_merged'] += u['dupes']
        match = None
        if u['number']:
            cands = [m for m in by_lic.get(norm_key(u['number']), []) if m['id'] not in seen]
            match = next((m for m in cands if addr_key(m) == a), None)
            if match is None and u['single'] and len(cands) == 1:
                match = cands[0]  # the license moved, or its address was published or withdrawn
            base = licensee_id(code, u['number'])
        else:
            if a:
                cands = [m for m in by_addr.get(a, []) if m['id'] not in seen and not number_of(m)
                         and m['category'] == new['category']]
                match = next((m for m in cands if norm_key(m.get('name')) == norm_key(new.get('name'))), None)
                if match is None:
                    match = next((m for m in cands if name_match(m, new)
                                  and (a, norm_key(m.get('name')), m['category']) not in listed), None)
            base = licensee_id(code, None, row.get('name'), row.get('street') or row.get('address'), row.get('zip'))
        if match is None:
            rid = base
            if not u['first'] or rid in by_id:
                rid = f'{base}-{hashlib.sha1(a.encode()).hexdigest()[:6]}'
                n = 2
                while rid in by_id:
                    rid, n = f'{base}-{hashlib.sha1(a.encode()).hexdigest()[:6]}-{n}', n + 1
            new.update(id=rid, first_seen=on, last_seen=on, on_list=True)
            recs.append(new)
            by_id[rid] = new
            if u['number']:
                by_lic[norm_key(u['number'])].append(new)
            if a:
                by_addr[a].append(new)
            seen.add(rid)
            counts['added'] += 1
            continue
        seen.add(match['id'])
        was_active = match.get('active')
        # A record another list also carries keeps the fields this list leaves out (Illinois: the
        # open data has status and dates, the PDF has street and phone). A record only this list
        # carries follows it exactly, so a field the source withdrew is withdrawn here too.
        shared = bool(set(match.get('lists', {})) - {sid})
        keys = [k for k in DETAIL_FIELDS if new.get(k) is not None] if shared else DETAIL_FIELDS
        changed = any(match.get(k) != ({**match[k], **new[k]} if shared and k == 'extra' and isinstance(match.get(k), dict) else new.get(k))
                      for k in keys)
        moved = any(match.get(k) != new.get(k) for k in ('street', 'zip', 'address') if k in keys)
        for k in keys:
            if shared and k == 'extra' and isinstance(match.get(k), dict):
                match[k] = {**match[k], **new[k]}  # each list's own columns (Nevada: CE ID and Delivery Option)
            elif new.get(k) is not None:
                match[k] = new[k]
            else:
                match.pop(k, None)
        if new.get('geo') == 'regulator':
            match['lat'], match['lon'], match['geo'] = new['lat'], new['lon'], 'regulator'
        elif moved or (match.get('geo') == 'regulator' and not shared):
            # A list that gives no coordinates and no new address leaves another list's regulator pin in place
            # (Washington: the applicants list has no address, the renewal data has LCB's own points).
            match.pop('lat', None), match.pop('lon', None), match.pop('geo', None)
        if not (shared and new['active'] is None):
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
    latest = {s['id']: s['retrieved_on'] for s in ledger['sources']}
    latest[sid] = on
    for r in recs:
        if r['id'] in seen or sid not in r.get('lists', {}):
            continue
        still = any(latest.get(s) == d for s, d in r['lists'].items() if s != sid)
        if r.get('on_list') and not still:
            r['on_list'] = False
            if r.get('active') is not False:
                counts['inactivated'] += 1
            r['active'] = False
            r['status_note'] = f'Not on the regulator\'s list retrieved {on}; last listed {r["lists"][sid]}.'
    return {k: v for k, v in counts.items() if v}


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
    if results and (ledger['records'] or ledger_path(code).exists()):
        save_ledger(ledger)
    return results


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--only', nargs='*')
    ap.add_argument('--corrections', action='store_true', help='only re-apply data/licensee-corrections.json')
    args = ap.parse_args(argv)
    wanted = {o.upper() for o in (args.only or [])}
    if args.corrections:
        for st in sorted({c['state'].upper() for c in load_json(CORRECTIONS, {'corrections': []})['corrections']}):
            if ledger_path(st).exists() and (not wanted or st in wanted):
                led = load_ledger(st)
                save_ledger(led)
                print(f'corrected {st}')
        return
    states = sorted({s['jurisdiction'] for s in registry()['sources'] if s['topic'] == 'licensees' and s['scope'] == 'state'})
    for code in states:
        if wanted and code not in wanted and not any(w.lower().startswith(f'us-{code.lower()}-') for w in wanted):
            continue
        update(code)


if __name__ == '__main__':
    main()

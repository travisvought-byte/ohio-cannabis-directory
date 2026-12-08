"""Put licensee records on the map at their street address, never a city or ZIP center.

Coordinates come from one of two places, recorded on each record as "geo":
  "regulator"  the regulator published them with the list (kept unless they look like a
               city or ZIP center: three or more different street addresses on one point)
  "census"     the U.S. Census Bureau Geocoder matched the street address
               (https://geocoding.geo.census.gov/geocoder/, benchmark Public_AR_Current)

A record without a real street address (no house number, a P.O. box, county only) gets no
pin. Nothing falls back to a city or ZIP center. Census results are cached in
data/sources/geocode-cache.json so each address is looked up once.

Run: python -m pipeline.geocode [--only XX ...] [--offline]
"""
import argparse
import csv
import io
import re
import time
import urllib.request
import uuid
from collections import defaultdict

from pipeline.common import GEOCACHE, LEDGERS, ROOT, load_json, norm_key, today

BATCH_URL = 'https://geocoding.geo.census.gov/geocoder/locations/addressbatch'
BENCHMARK = 'Public_AR_Current'
BATCH_SIZE = 2500  # the service takes up to 10,000; smaller batches finish well inside its time limit
# Rough bounds for the 50 states and DC; a point outside is a bad match.
US_BOUNDS = (18.5, 72.0, -180.0, -66.0)


def street_line(rec):
    street = rec.get('street')
    if not street and rec.get('address'):
        street = rec['address'].split(',')[0]
    return (street or '').strip()


def geocodable(rec):
    street = street_line(rec)
    if not street or re.search(r'\bp\.?\s*o\.?\s*box\b|\bbox\s+\d|general delivery', street, re.I):
        return False
    if not re.match(r'^\d+[a-z]?(-\d+)?\s+\S', street, re.I):  # a house number, then a street
        return False
    return bool(rec.get('zip') or rec.get('city'))


def cache_key(rec):
    return '|'.join([norm_key(street_line(rec)), norm_key(rec.get('city')), (rec.get('state') or '').upper(), rec.get('zip') or ''])


def load_cache():
    return load_json(GEOCACHE, {'source': 'U.S. Census Bureau Geocoder, ' + BATCH_URL, 'benchmark': BENCHMARK, 'entries': {}})


def save_cache(cache):
    # One entry per line keeps the file small and its diffs readable.
    entries = cache['entries']
    lines = [f'  {json_str(k)}: {json_str(v)}' for k, v in sorted(entries.items())]
    head = {k: v for k, v in cache.items() if k != 'entries'}
    text = '{\n' + ''.join(f' {json_str(k)}: {json_str(v)},\n' for k, v in head.items())
    text += ' "entries": {\n' + ',\n'.join(lines) + '\n }\n}\n'
    GEOCACHE.parent.mkdir(parents=True, exist_ok=True)
    GEOCACHE.write_text(text, encoding='utf-8')


def json_str(v):
    import json
    return json.dumps(v, ensure_ascii=False, separators=(',', ':'))


def census_batch(rows):
    """rows: list of (key, street, city, state, zip). Returns {key: (lat, lon, quality, matched)}."""
    buf = io.StringIO()
    w = csv.writer(buf)
    ids, asked = {}, {}
    for i, (key, street, city, state, zipcode) in enumerate(rows):
        ids[str(i)] = key
        asked[str(i)] = (state or '').upper()
        w.writerow([i, street, city or '', state, zipcode or ''])
    boundary = uuid.uuid4().hex
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="benchmark"\r\n\r\n{BENCHMARK}\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="addressFile"; filename="a.csv"\r\n'
            f'Content-Type: text/csv\r\n\r\n{buf.getvalue()}\r\n--{boundary}--\r\n').encode()
    req = urllib.request.Request(BATCH_URL, data=body, method='POST', headers={
        'Content-Type': f'multipart/form-data; boundary={boundary}',
        'User-Agent': 'TheReeferDirectoryPipeline/1.0 (+https://the-reefer.com/about.html)'})
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=600) as resp:
                text = resp.read().decode('utf-8', 'ignore')
            break
        except Exception as err:  # noqa: BLE001
            last = err
            time.sleep(10 * (attempt + 1))
    else:
        raise RuntimeError(f'Census geocoder: {last}')
    out = {}
    for row in csv.reader(io.StringIO(text)):
        if len(row) < 6 or row[2] != 'Match':
            continue
        try:
            lon, lat = (float(x) for x in row[5].split(','))
        except ValueError:
            continue
        if not (US_BOUNDS[0] <= lat <= US_BOUNDS[1] and US_BOUNDS[2] <= lon <= US_BOUNDS[3]):
            continue
        parts = [p.strip().upper() for p in row[4].split(',')]
        if len(parts) >= 3 and asked.get(row[0]) and parts[-2] != asked[row[0]]:
            continue  # matched in another state (a ZIP or street from somewhere else), so not this address
        out[ids.get(row[0])] = (round(lat, 6), round(lon, 6), row[3].lower(), row[4])
    return out


def centroid_points(records):
    """Regulator points shared by three or more different street addresses are not street-level."""
    seen = defaultdict(set)
    for r in records:
        if r.get('geo') == 'regulator' and r.get('lat') is not None:
            seen[(r['lat'], r['lon'])].add(cache_key(r))
    return {pt for pt, keys in seen.items() if len(keys) >= 3}


def apply(records, cache, online=True, log=print):
    """Fill lat/lon/geo on ledger records in place. Returns counts."""
    counts = defaultdict(int)
    bad_points = centroid_points(records)
    for r in records:
        if r.get('geo') == 'regulator' and (r.get('lat'), r.get('lon')) in bad_points:
            r.pop('lat', None), r.pop('lon', None), r.pop('geo', None)
            counts['regulator_centroid_dropped'] += 1
    todo = {}
    for r in records:
        if r.get('lat') is not None and r.get('geo'):
            continue
        if not geocodable(r):
            counts['no_street_address'] += 1
            continue
        key = cache_key(r)
        if key not in cache['entries']:
            todo[key] = (key, street_line(r), r.get('city'), r.get('state'), r.get('zip'))
    if online and todo:
        items = list(todo.values())
        for i in range(0, len(items), BATCH_SIZE):
            chunk = items[i:i + BATCH_SIZE]
            try:
                found = census_batch(chunk)
            except RuntimeError as err:
                log(f'geocode: {err}; {len(chunk)} addresses left for the next run')
                counts['lookup_failed'] += len(chunk)
                continue
            for key, *_ in chunk:
                hit = found.get(key)
                # A miss is cached too ("none"), so it is not asked again until the address changes.
                cache['entries'][key] = [hit[0], hit[1], hit[2], today()] if hit else ['none', today()]
            log(f'geocode: {len(found)} of {len(chunk)} matched')
    for r in records:
        if r.get('lat') is not None and r.get('geo'):
            continue
        entry = cache['entries'].get(cache_key(r)) if geocodable(r) else None
        if entry and entry[0] != 'none':
            r['lat'], r['lon'], r['geo'] = entry[0], entry[1], 'census'
            counts['census'] += 1
        elif entry:
            counts['no_match'] += 1
    counts['regulator'] = sum(1 for r in records if r.get('geo') == 'regulator')
    counts['census'] = sum(1 for r in records if r.get('geo') == 'census')
    return dict(counts)


def backfill(cache):
    """Add every Census pin already on a ledger to the cache (ledgers mined on separate branches
    carry their pins; the shared cache file is rebuilt from them when the branches are merged)."""
    import json
    added = 0
    for path in sorted(LEDGERS.glob('*.json')):
        for r in json.loads(path.read_text(encoding='utf-8'))['records']:
            if r.get('geo') == 'census' and geocodable(r) and cache_key(r) not in cache['entries']:
                cache['entries'][cache_key(r)] = [r['lat'], r['lon'], 'ledger', r.get('last_seen') or today()]
                added += 1
    return added


def main(argv=None):
    from pipeline.ledger import load_ledger, save_ledger
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--only', nargs='*')
    ap.add_argument('--offline', action='store_true')
    args = ap.parse_args(argv)
    wanted = {o.upper() for o in (args.only or [])}
    cache = load_cache()
    backfill(cache)
    for path in sorted(LEDGERS.glob('*.json')):
        code = path.stem.upper()
        if wanted and code not in wanted:
            continue
        ledger = load_ledger(code)
        counts = apply(ledger['records'], cache, online=not args.offline)
        save_ledger(ledger)
        save_cache(cache)
        print(f'{code}: {counts}')


if __name__ == '__main__':
    main()

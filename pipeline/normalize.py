"""Turn each downloaded source into a normalized, business-only snapshot.

Reads .pipeline-cache/raw/<source id>.<ext>, keeps only the rows the registry's "keep"
rules select (for example retail licenses that are active), maps the publisher's columns
onto the fields in pipeline/common.py, and writes data/sources/pipeline/<source id>.json.

Only business details are copied: names, the licensee entity, the street address, the
business phone and website, license number, type and status, and coordinates when the
regulator publishes them. Owner names, contact people and every other column are dropped.

Licensee lists (topic "licensees") are different: every license type is kept, active or not,
and so is every other column the regulator publishes about the business ("extra"). Columns
about individual people are named per source under "private" and are written only to
.pipeline-cache/private/<source id>.json for the private CRM. The fresh rows go to
.pipeline-cache/normalized/ and pipeline.ledger folds them into data/licensees/<XX>.json; the
committed snapshot keeps the dated source details and counts, not the rows.

Run: python -m pipeline.normalize [--only ID_OR_STATE ...]
"""
import argparse
import io
import json
import re
from collections import Counter

from pipeline.common import (EVIDENCE_LEVELS, FETCH_LOG, FIELDS, LICENSEE_FIELDS, NORMALIZED, PERSONAL_COLUMN, PRIVATE,
                             PRIVATE_FIELDS, RAW, SNAPSHOTS, category_of, clean, is_active, licensee_id, load_json, phone,
                             norm_key, registry, save_json, title_if_shouting, today, website, zip5, categories_of)


def _key(col):
    return re.sub(r'[^a-z0-9]', '', str(col).lower())


def header_index(rows, needle):
    needle = _key(needle)
    for i, row in enumerate(rows[:60]):
        if any(_key(c) == needle for c in row if c is not None):
            return i
    raise ValueError(f'no header row containing {needle!r}')


def table_rows(matrix, header_contains):
    """A list of lists (from Excel or PDF) -> list of dicts, starting at the header row."""
    start = header_index(matrix, header_contains) if header_contains else 0
    header = [clean(h) or f'col{i}' for i, h in enumerate(matrix[start])]
    out = []
    for row in matrix[start + 1:]:
        if row is None or all(clean(c) is None for c in row):
            continue
        if [clean(c) for c in row[:len(header)]] == header:  # header repeated on a later page
            continue
        out.append({header[i]: row[i] for i in range(min(len(header), len(row)))})
    return out


def read_raw(source):
    spec, parse = source['fetch'], source.get('parse', {})
    ext = (spec['then'] if spec['method'] == 'page-link' else 'json' if spec['method'] in ('socrata', 'arcgis')
           else spec.get('ext', 'json') if spec['method'] == 'adapter' else spec['method'])
    path = RAW / f'{source["id"]}.{ext}'
    if not path.exists():
        raise FileNotFoundError(path)
    if ext == 'json':
        data = json.loads(path.read_text(encoding='utf-8'))
        for part in parse.get('records_path', []):
            data = data[part]
        return data
    import pandas as pd
    if ext == 'csv':
        df = pd.read_csv(path, dtype=str, skiprows=parse.get('skiprows', 0), encoding=parse.get('encoding', 'utf-8-sig'))
        return df.to_dict('records')
    if ext == 'xlsx':
        sheet = parse.get('sheet', 0)
        matrix = pd.read_excel(path, sheet_name=sheet, header=None, dtype=object).values.tolist()
        return table_rows(matrix, parse.get('header_contains'))
    if ext == 'html':
        tables = pd.read_html(io.StringIO(path.read_text(encoding='utf-8', errors='ignore')), match=parse.get('match', '.+'),
                              header=parse.get('header'))
        if parse.get('all_tables'):
            # Tables whose first header cell names them (e.g. "Southern Nevada Retail Stores"):
            # keep the ones matching table_title and give their first column one common name.
            frames = [f.rename(columns={f.columns[0]: parse.get('first_column', f.columns[0])}) for f in tables
                      if re.search(parse.get('table_title', '.'), str(f.columns[0]))]
        else:
            frames = [tables[i] for i in parse['tables']] if 'tables' in parse else [tables[parse.get('table', 0)]]
        return [r for f in frames for r in f.astype(object).to_dict('records')]
    if ext == 'pdf':
        import pdfplumber
        matrix = []
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                for table in page.extract_tables():
                    matrix.extend(table)
        return table_rows(matrix, parse.get('header_contains'))
    raise ValueError(f'cannot read {ext}')


def column(row, name):
    """Case- and punctuation-insensitive column lookup."""
    if name in row:
        return row[name]
    want = _key(name)
    for k, v in row.items():
        if _key(k) == want:
            return v
    return None


def value(row, rule):
    if rule is None:
        return None
    if isinstance(rule, str):
        return clean(column(row, rule))
    if isinstance(rule, list):
        parts = [clean(column(row, c)) for c in rule]
        return clean(' '.join(p for p in parts if p))
    if 'col_index' in rule and 'regex' not in rule:  # tables whose header names vary
        vals = list(row.values())
        return clean(vals[rule['col_index']]) if rule['col_index'] < len(vals) else None
    if 'path' in rule:  # nested JSON, e.g. {"path": ["location", "coordinates", 1]}
        v = row
        for part in rule['path']:
            try:
                v = v[part] if not isinstance(v, dict) else column(v, part)
            except (IndexError, KeyError, TypeError):
                return None
        return clean(v)
    if 'const' in rule:
        return rule['const']
    if 'template' in rule:
        text = re.sub(r'\{([^}]+)\}', lambda m: clean(column(row, m.group(1))) or '', rule['template'])
        return clean(re.sub(r'(\s*,)+', ',', text).strip(' ,'))
    if 'regex' in rule:
        src = list(row.values())[rule['col_index']] if 'col_index' in rule else column(row, rule['column'])
        text = clean(src) or ''
        m = re.search(rule['regex'], text)
        return clean(m.group(rule.get('group', 1))) if m else None
    raise ValueError(f'bad map rule {rule}')


def keep(row, rules):
    for rule in rules:
        text = clean(column(row, rule['column'])) or ''
        hit = re.search(rule['match'], text, re.I) is not None
        if hit == bool(rule.get('not')):
            return False
    return True


def state_code(name):
    """'Illinois' -> 'IL' (any jurisdiction in data/state-permissions.json); None when it is not a state name."""
    global _STATE_CODES
    if _STATE_CODES is None:
        from pipeline.common import ROOT
        names = load_json(ROOT / 'data/state-permissions.json')['jurisdictions']
        _STATE_CODES = {n.lower(): c for c, n in names.items()}
        _STATE_CODES.update({'washington dc': 'DC', 'washington, dc': 'DC', 'd.c.': 'DC'})
    return _STATE_CODES.get(re.sub(r'\s+', ' ', name.strip().lower()))


_STATE_CODES = None


def normalize_row(row, mapping, state, fields=FIELDS):
    out = {}
    for field in fields:
        v = value(row, mapping.get(field))
        if v is None:
            continue
        if field in ('name', 'licensee', 'dba', 'street', 'street2', 'city', 'county', 'address'):
            v = title_if_shouting(v)
        elif field == 'phone':
            v = phone(v)
        elif field == 'website':
            v = website(v)
        elif field == 'zip':
            v = zip5(v)
        elif field in ('lat', 'lon'):
            try:
                v = round(float(v), 6)
            except ValueError:
                v = None
        if v not in (None, ''):
            out[field] = v
    out.setdefault('state', state)
    if out.get('county'):
        out['county'] = re.sub(r'\s+county$', '', out['county'], flags=re.I)
    if out.get('state') and len(out['state']) > 2:
        out['state'] = state_code(out['state']) or state
    elif out.get('state'):
        out['state'] = out['state'].upper()
    if out.get('licensee') and (not out.get('name') or street_like(out['name'], out)):
        out['name'] = out.pop('licensee')  # some lists put the street in the trade-name column
    if out.get('address'):  # "Portland Or 97214" after title-casing -> "Portland, OR 97214"
        out['address'] = re.sub(r',?\s+%s\s+(\d{5})' % re.escape(state.title()), r', %s \1' % state, out['address'])
    return out


STREET_WORD = re.compile(r'\b(st|street|ave|avenue|rd|road|blvd|boulevard|dr|drive|ln|lane|way|hwy|highway|pike|'
                         r'pkwy|parkway|ct|court|pl|place|cir|circle|ter|terrace|trl|trail|route|rte|suite|ste)\b\.?',
                         re.I)


def street_like(name, row):
    """A trade-name column that holds a street ("1525 Nelson Rd"), not a name that starts with a
    number ("295 Dispensary", "1819 Labs, LLC")."""
    if not re.match(r'^\d+[a-z]?(-\d+)?\s', name, re.I):
        return False
    key = norm_key(name)
    return bool(STREET_WORD.search(name)) or key in {norm_key(row.get('street')), norm_key((row.get('address') or '').split(',')[0])}


INTERNAL_COLUMN = re.compile(r'^(_?lat|_?lon|objectid|object_id|fid|shape.*|globalid|geometry|x|y|:@?.*|_.*)$', re.I)


def mapped_columns(rule):
    """Every source column a map rule reads (so it is not copied again into "extra")."""
    if rule is None:
        return set()
    if isinstance(rule, str):
        return {rule}
    if isinstance(rule, list):
        return set(rule)
    if 'template' in rule:
        return set(re.findall(r'\{([^}]+)\}', rule['template']))
    if 'column' in rule:
        return {rule['column']}
    if 'path' in rule:
        return {rule['path'][0]}
    return set()


def normalize_licensee(row, source):
    """One licensee row -> (public row, private row or None)."""
    code = source['jurisdiction']
    out = normalize_row(row, source['map'], code, LICENSEE_FIELDS)
    if not out.get('name') and out.get('licensee'):
        out['name'] = out['licensee']
    if out.get('dba') and out.get('name') == out.get('licensee') and out['dba'] != out['name']:
        out['name'] = out['dba']
    for k in ('issued', 'expires', 'status_date', 'opened'):
        if out.get(k):
            out[k] = iso_date(out[k])
    rules = source.get('category_rules')
    text = ' | '.join([out.get('license_type') or ''] + [clean(column(row, c)) or '' for c in source.get('category_from', [])])
    cats = [source['category']] if source.get('category') else categories_of(text, [tuple(r) for r in rules] if rules else None)
    out['category'] = cats[0]
    if len(cats) > 1:
        out['also'] = cats[1:]
    out['active'] = is_active(out.get('status'), source.get('list_is_active_only', False),
                              source.get('active_status'), source.get('inactive_status'))
    private_cols = {c for cols in source.get('private', {}).values() for c in (cols if isinstance(cols, list) else [cols])}
    used = set().union(*(mapped_columns(r) for r in source['map'].values())) | private_cols | set(source.get('drop_columns', []))
    used_keys = {_key(c) for c in used}
    extra = {}
    for col, raw in row.items():
        if source.get('business_fields_only'):
            break  # the owner chose to publish only the mapped business fields from this list
        if _key(col) in used_keys or INTERNAL_COLUMN.match(str(col)):
            continue
        if PERSONAL_COLUMN.search(str(col)) and col not in source.get('public_columns', []):
            continue  # unlisted people columns are dropped, never published
        v = clean(raw)
        if v is not None and v not in source.get('extra_omit_values', []):
            extra[str(col)] = v
    if extra:
        out['extra'] = extra
    private = {}
    for field, cols in source.get('private', {}).items():
        vals = [clean(column(row, c)) for c in (cols if isinstance(cols, list) else [cols])]
        vals = [v for v in vals if v]
        if vals:
            private[field] = vals if field == 'owners' else '; '.join(vals)
    if private:
        private['id'] = licensee_id(code, out.get('license_number'), out.get('name'), out.get('street') or out.get('address'), out.get('zip'))
    return out, (private or None)


def iso_date(text):
    """Dates as published -> YYYY-MM-DD when they parse; otherwise kept as published."""
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', text):
        return text
    if re.fullmatch(r'\d{12,13}', text):  # ArcGIS epoch milliseconds
        from datetime import datetime, timezone
        return datetime.fromtimestamp(int(text) / 1000, tz=timezone.utc).date().isoformat()
    m = re.match(r'(\d{4}-\d{2}-\d{2})[T ]', text)
    if m:
        return m.group(1)
    m = re.fullmatch(r'(\d{1,2})([/-])(\d{1,2})\2(\d{4}|\d{2})(?:\s.*)?', text)
    if m:
        year = m.group(4) if len(m.group(4)) == 4 else f'20{m.group(4)}'  # "4/20/24": licenses date from this century
        return f'{year}-{int(m.group(1)):02d}-{int(m.group(3)):02d}'
    return text


def licensee_snapshot(source, log_entry):
    rows = read_raw(source)
    kept = [r for r in rows if keep(r, source.get('keep', []))]
    counts = {col: dict(Counter((clean(column(r, col)) or '(blank)') for r in rows).most_common(60))
              for col in source.get('count_columns', [])}
    normalized, private, dropped = [], [], 0
    for r in kept:
        n, p = normalize_licensee(r, source)
        if not n.get('name') or not (n.get('license_number') or n.get('street') or n.get('address')):
            dropped += 1
            continue
        normalized.append(n)
        if p:
            private.append(p)
    if not normalized and not source.get('may_be_empty'):
        raise RuntimeError(f'{source["id"]}: no rows kept from {len(rows)} (columns: {sorted(rows[0]) if rows else "none"})')
    meta = {
        'source_id': source['id'], 'jurisdiction': source['jurisdiction'], 'topic': source['topic'],
        'publisher': source['publisher'], 'title': source['title'], 'label': source.get('label'),
        'landing_url': source['landing_url'],
        'download_url': log_entry.get('resolved_url') or source['fetch'].get('url'),
        'retrieved_on': log_entry.get('fetched_at', today())[:10], 'sha256': log_entry.get('sha256'),
        'evidence_level': source['evidence_level'], 'evidence_meaning': EVIDENCE_LEVELS[source['evidence_level']],
        'export_rows': len(rows), 'export_counts': counts,
        'kept_rule': source.get('kept_rule', 'Every license on the list, active or not.'),
        'kept_rows': len(normalized), 'dropped_incomplete_rows': dropped,
        'by_category': dict(Counter(n['category'] for n in normalized)),
        'by_status': dict(Counter(n.get('status') or '(blank)' for n in normalized).most_common(30)),
        'limitations': source.get('limitations', "A dated copy of the regulator's list, not a live license "
                                  'verification. Confirm a license with the regulator before relying on it.'),
        'rows_in': f'data/licensees/{source["jurisdiction"]}.json',
    }
    return meta, normalized, private


def snapshot(source, log_entry):
    rows = read_raw(source)
    rules = source.get('keep', [])
    kept = [r for r in rows if keep(r, rules)]
    counts = {}
    for col in source.get('count_columns', []):
        counts[col] = dict(Counter((clean(column(r, col)) or '(blank)') for r in rows).most_common(40))
    normalized, dropped = [], 0
    for r in kept:
        n = normalize_row(r, source['map'], source['jurisdiction'])
        if not n.get('name') or not (n.get('street') or n.get('address')):
            dropped += 1
            continue
        normalized.append(n)
    normalized.sort(key=lambda r: ((r.get('city') or '').lower(), r['name'].lower(), r.get('street') or r.get('address') or ''))
    if not normalized:
        raise RuntimeError(f'{source["id"]}: no rows kept from {len(rows)} (columns: {sorted(rows[0]) if rows else "none"})')
    return {
        'source_id': source['id'],
        'jurisdiction': source['jurisdiction'],
        'topic': source['topic'],
        'publisher': source['publisher'],
        'title': source['title'],
        'landing_url': source['landing_url'],
        'download_url': log_entry.get('resolved_url') or source['fetch'].get('url'),
        'retrieved_on': log_entry.get('fetched_at', today())[:10],
        'sha256': log_entry.get('sha256'),
        'evidence_level': source['evidence_level'],
        'evidence_meaning': EVIDENCE_LEVELS[source['evidence_level']],
        'export_rows': len(rows),
        'export_counts': counts,
        'kept_rule': source.get('kept_rule', 'All rows.'),
        'kept_rows': len(normalized),
        'dropped_incomplete_rows': dropped,
        'limitations': source.get('limitations', 'A dated copy of the regulator\'s list, not a live license verification. Hours and inventory are not copied; confirm with the store.'),
        'rows': normalized,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--only', nargs='*')
    args = ap.parse_args(argv)
    log = load_json(FETCH_LOG, {})
    wanted = {o.upper() for o in (args.only or [])}
    for source in registry()['sources']:
        if wanted and source['id'].upper() not in wanted and source['jurisdiction'].upper() not in wanted:
            continue
        entry = log.get(source['id'])
        if not entry or not entry.get('ok'):
            continue
        try:
            if source['topic'] == 'licensees':
                meta, rows, private = licensee_snapshot(source, entry)
                save_json(NORMALIZED / f'{source["id"]}.json', {**meta, 'rows': rows})
                save_json(PRIVATE / f'{source["id"]}.json', {'source_id': source['id'], 'retrieved_on': meta['retrieved_on'],
                                                              'fields': list(PRIVATE_FIELDS), 'rows': private})
                save_json(SNAPSHOTS / f'{source["id"]}.json', meta)
                print(f'ok       {source["id"]}: kept {meta["kept_rows"]} of {meta["export_rows"]} rows; {meta["by_category"]}')
                continue
            snap = snapshot(source, entry)
        except Exception as err:  # noqa: BLE001
            entry.update(ok=False, error=f'normalize: {type(err).__name__}: {err}')
            print(f'FAILED   {source["id"]}: {err}')
            continue
        save_json(SNAPSHOTS / f'{source["id"]}.json', snap)
        print(f'ok       {source["id"]}: kept {snap["kept_rows"]} of {snap["export_rows"]} rows')
    from pipeline.common import save_json as _s
    _s(FETCH_LOG, log)


if __name__ == '__main__':
    main()

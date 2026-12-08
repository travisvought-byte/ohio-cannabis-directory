"""Utah medical cannabis lists on medicalcannabis.utah.gov (the Center for Medical Cannabis, whose
pages are titled as part of the Utah Department of Agriculture and Food). fetch.kind picks the
reader; each reads only the public page at fetch.url with the get() it is given and returns the
rows as JSON (one object per row, the page's own column names). Nothing is submitted.

  pharmacies  "Find a pharmacy": two tables on one page, "Medical cannabis pharmacy locations" and
              "Home delivery services". The delivery table repeats pharmacies from the first
              table (same pharmacy name) and adds whether they deliver and to which counties, so
              each pharmacy is one row: the location table's columns as published, plus "Listed
              under" (the heading of every table the pharmacy appears in), "Delivery" (the delivery
              table's Delivery column, as published), "Delivery counties" (its County1..County23
              cells, placeholders "BLANK" left out), and "Delivery website" / "Delivery phone"
              when the delivery table gives a different link or number. (Column names avoid the
              word "home", which the pipeline treats as a people column.) A pharmacy only in the
              delivery table is its own row. The address the delivery table repeats is not copied
              a second time.
  providers   "Find a provider" (the "RMP Published List" table of recommending medical
              providers who chose to be listed). Every column as published, plus "Provider" (first
              name, then last name), the practitioner's name as the state publishes it for patients.

The Email cells of both pages are hidden by Cloudflare's email obfuscation ("[email protected]");
they are passed through as published and the source files drop them. A page that changes shape
fails loudly rather than returning a partial list.
"""
import json
import re

import lxml.html


def _text(el):
    t = ' '.join(el.text_content().split())
    return t or None


def _tables(body):
    """Every table on the page: (heading just before it, header cells, list of row dicts)."""
    doc = lxml.html.fromstring(body)
    out = []
    for table in doc.iter('table'):
        rows = table.xpath('.//tr')
        if not rows:
            continue
        header = [_text(c) or f'col{i}' for i, c in enumerate(rows[0].xpath('./th|./td'))]
        found = []
        for tr in rows[1:]:
            cells = [_text(c) for c in tr.xpath('./td')]
            if not any(cells):
                continue
            if len(cells) != len(header):
                raise RuntimeError(f'a row has {len(cells)} cells under {len(header)} headers: {cells[:3]}')
            found.append(dict(zip(header, cells)))
        head = table.xpath('preceding::*[self::h1 or self::h2 or self::h3 or self::h4][1]')
        out.append((_text(head[0]) if head else None, header, found))
    return out


def _key(name):
    return re.sub(r'[^a-z0-9]', '', (name or '').lower())


def _digits(text):
    return re.sub(r'\D', '', text or '')


def pharmacies(body):
    tables = _tables(body)
    loc = [t for t in tables if re.search(r'pharmacy locations', t[0] or '', re.I)]
    dlv = [t for t in tables if re.search(r'home delivery', t[0] or '', re.I)]
    if len(loc) != 1 or len(dlv) != 1:
        raise RuntimeError(f'expected one pharmacy-locations table and one home-delivery table; headings: {[t[0] for t in tables]}')
    (loc_head, loc_cols, loc_rows), (dlv_head, dlv_cols, dlv_rows) = loc[0], dlv[0]
    for need in ('Pharmacy Name', 'Address', 'County'):
        if need not in loc_cols:
            raise RuntimeError(f'pharmacy table has no {need!r} column: {loc_cols}')
    for need in ('Pharmacy Name', 'Delivery'):
        if need not in dlv_cols:
            raise RuntimeError(f'home delivery table has no {need!r} column: {dlv_cols}')
    rows, by_name = [], {}
    for r in loc_rows:
        row = dict(r)
        row['Listed under'] = loc_head
        rows.append(row)
        by_name[_key(r['Pharmacy Name'])] = row
    county_cols = [c for c in dlv_cols if re.fullmatch(r'County\d+', c)]
    for r in dlv_rows:
        counties = [r[c] for c in county_cols if r[c] and r[c].upper() != 'BLANK']
        row = by_name.get(_key(r['Pharmacy Name']))
        if row is None:
            row = {c: v for c, v in r.items() if c not in county_cols}
            row['Listed under'] = dlv_head
            rows.append(row)
        else:
            row['Listed under'] = f'{row["Listed under"]}; {dlv_head}'
            if r.get('Website') and r['Website'].rstrip('/') != (row.get('Website') or '').rstrip('/'):
                row['Delivery website'] = r['Website']
            if r.get('Phone number') and _digits(r['Phone number']) != _digits(row.get('Phone number')):
                row['Delivery phone'] = r['Phone number']
            row['Delivery'] = r.get('Delivery')
        row['Delivery counties'] = '; '.join(counties) or None
    if len(loc_rows) < 10:
        raise RuntimeError(f'only {len(loc_rows)} pharmacies read; the page probably changed shape')
    return rows


def providers(body):
    tables = [t for t in _tables(body) if 'First name' in t[1] and 'Last name' in t[1]]
    if len(tables) != 1:
        raise RuntimeError('expected one provider table with First name and Last name columns')
    rows = []
    for r in tables[0][2]:
        row = dict(r)
        row['Provider'] = ' '.join(p for p in (r.get('First name'), r.get('Last name')) if p) or None
        rows.append(row)
    if len(rows) < 100:
        raise RuntimeError(f'only {len(rows)} providers read; the page probably changed shape')
    return rows


def fetch(spec, get):
    kind = spec['kind']
    body, _ = get(spec['url'])
    if kind == 'pharmacies':
        rows = pharmacies(body)
    elif kind == 'providers':
        rows = providers(body)
    else:
        raise ValueError(f'unknown Utah list kind {kind!r}')
    return json.dumps(rows, ensure_ascii=False, indent=1).encode('utf-8'), 'json'

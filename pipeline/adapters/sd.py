"""South Dakota Department of Health, Medical Cannabis Program: the Medical Cannabis Establishments
List (fetch.url). The page has four tables, each under its own heading: Dispensary, Manufacturing,
Cultivation and Testing Establishments. Each table has three columns, Legal Name (headed "Name" in
the cultivation table), Doing Business As and Location (the town). The html reader cannot tell the
tables apart, so this reader pairs each table with the heading above it and returns rows with:
  Establishment Type    "Dispensary establishment", "Manufacturing establishment", ...
  Legal Name, Doing Business As, Location   as printed
  Rows listed under this name in this town  only where the department prints the same row more
                        than once (separate stores it does not tell apart, such as one company's
                        several dispensaries in Rapid City); such rows become one row here.
  Legal name also printed as, Trade name also printed as
                        other spellings of the names on those repeated rows.
The page is public and read with the get() passed in; nothing is submitted. A missing heading, a
table with other columns, or an empty table fails loudly rather than returning a partial list.
Returns JSON rows (fetch.ext "json").
"""
import html
import json
import re

from pipeline.common import norm_key

KINDS = ('Dispensary', 'Manufacturing', 'Cultivation', 'Testing')
SECTION = re.compile(r'<h[2-4]\b[^>]*>\s*(%s) Establishments\s*</h[2-4]>(.*?)</table>' % '|'.join(KINDS), re.S | re.I)
ROW = re.compile(r'<tr\b[^>]*>(.*?)</tr>', re.S | re.I)
CELL = re.compile(r'<t([hd])\b[^>]*>(.*?)</t\1>', re.S | re.I)
COLUMNS = ['Legal Name', 'Doing Business As', 'Location']
COUNT = 'Rows listed under this name in this town'
ALSO = 'Legal name also printed as'
ALSO_DBA = 'Trade name also printed as'


def _text(fragment):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', fragment or '')).replace('​', '').split())


def fetch(spec, get):
    body, _ = get(spec['url'])
    page = body.decode('utf-8', 'replace')
    sections = {m.group(1).title(): m.group(2) for m in SECTION.finditer(page)}
    missing = [k for k in KINDS if k not in sections]
    if missing:
        raise RuntimeError(f'no table under {", ".join(missing)} Establishments (the page may have changed)')
    rows, seen = [], {}
    for kind in KINDS:
        table = sections[kind]
        lines = [[_text(c) for _, c in CELL.findall(r)] for r in ROW.findall(table)]
        lines = [line for line in lines if any(line)]
        if not lines:
            raise RuntimeError(f'{kind} Establishments table is empty (the page may have changed)')
        header = ['Legal Name' if h == 'Name' else h for h in lines[0]]
        if header != COLUMNS:
            raise RuntimeError(f'{kind} Establishments columns are {lines[0]!r}, expected {COLUMNS!r} (the page may have changed)')
        if len(lines) < 2:
            raise RuntimeError(f'{kind} Establishments table has no rows (the page may have changed)')
        for cells in lines[1:]:
            if len(cells) != 3 or not cells[1] or not cells[2]:
                raise RuntimeError(f'{kind} Establishments row without a trade name and town: {cells!r} (the page may have changed)')
            row = {'Establishment Type': f'{kind} establishment', **dict(zip(COLUMNS, cells))}
            # One record per trade name per town, compared as the ledger compares names, so
            # "Genesis Farms, LLC" and "Genesis Farms LLC", or "Puffy's LLC" and "Puffy's", are one.
            key = (kind, norm_key(cells[1]), norm_key(cells[2]))
            if key in seen:
                first = seen[key]
                first[COUNT] = first.get(COUNT, 1) + 1
                for col, label, value in ((ALSO, 'Legal Name', cells[0]), (ALSO_DBA, 'Doing Business As', cells[1])):
                    if value != first[label] and value not in first.get(col, []):
                        first.setdefault(col, []).append(value)
                continue
            seen[key] = row
            rows.append(row)
    for row in rows:
        if COUNT in row:
            row[COUNT] = str(row[COUNT])
        for col in (ALSO, ALSO_DBA):
            if col in row:
                row[col] = '; '.join(row[col])
    return json.dumps(rows).encode(), 'json'

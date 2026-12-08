"""Montana Department of Revenue, Cannabis and Alcohol Regulation Division: license lists.

The department publishes each license type (dispensary, cultivator, manufacturer, testing
laboratory, transporter) as one HTML table of licensed locations, replaced monthly, and a
separate table of each licensee's controlling beneficial owners. This reads one license table
and the owners table and returns one JSON row per location with the cells as published.

Three things need code rather than pandas.read_html:
  * The owners table names people, so it is joined to the location rows by the licensee's name
    (letters and digits only, case ignored) into the column "Controlling Beneficial Owner(s)",
    which the source file sends to the private CRM only.
  * The lists have no street address or license number, so the ledger files rows with the same
    town and the same location name (compared loosely, as pipeline.common.norm_key does) as one
    record and would keep only one row's phone. The department does list some businesses more
    than once in one town (separate locations it does not tell apart), so such rows are folded
    here first, keeping what each row says: the first row's cells, the other location names in
    "Also listed in this town as", the other phones in "Other phones listed for this name in
    this town", other distinct values of any other cell after the first ("; "), and the number
    of rows in "Locations listed under this name in this town".
  * "_licensee" (internal, never published) carries "location name ‖ licensee" so the source's
    map can publish the licensee only when it is a company and the location name does not begin
    with a number. pipeline.normalize replaces a name that begins with a number with the
    licensee (for lists that put a street in the name column); here such names ("295
    Dispensary", "710 Montana") are the department's location names, and replacing them would
    fold separate licenses into one record.

Both pages are public; nothing is submitted. A page that changes shape fails loudly.
"""
import html
import json
import re

from pipeline.common import norm_key

OWNERS_COLUMN = 'Controlling Beneficial Owner(s)'
COUNT_COLUMN = 'Locations listed under this name in this town'
NAMES_COLUMN = 'Also listed in this town as'
PHONES_COLUMN = 'Other phones listed for this name in this town'


def _key(text):
    return re.sub(r'[^a-z0-9]', '', (text or '').lower())


def _cell(fragment):
    text = html.unescape(re.sub(r'<[^>]+>', ' ', fragment))
    return re.sub(r'\s+', ' ', text).strip()


def table(body, url, must_have):
    """The one data table on a DOR list page -> list of dicts keyed by its header cells."""
    page = body.decode('utf-8', 'replace')
    tables = re.findall(r'<table\b.*?</table>', page, re.S | re.I)
    if len(tables) != 1:
        raise RuntimeError(f'expected one table on {url}, found {len(tables)}')
    rows = [[_cell(c) for c in re.findall(r'<t[hd]\b[^>]*>(.*?)</t[hd]>', tr, re.S | re.I)]
            for tr in re.findall(r'<tr\b.*?</tr>', tables[0], re.S | re.I)]
    if not rows:
        raise RuntimeError(f'empty table on {url}')
    header, data = rows[0], [r for r in rows[1:] if any(r)]
    missing = [h for h in must_have if _key(h) not in {_key(c) for c in header}]
    if missing:
        raise RuntimeError(f'{url}: header {header} lacks {missing}; the page changed shape')
    bad = [r for r in data if len(r) != len(header)]
    if bad:
        raise RuntimeError(f'{url}: {len(bad)} rows do not have {len(header)} cells')
    if not data:
        raise RuntimeError(f'no rows on {url}')
    return [dict(zip(header, r)) for r in data]


def _col(header, name):
    return next(h for h in header if _key(h) == _key(name))


def _distinct(values, skip=()):
    out = []
    for v in values:
        if v and v not in out and v not in skip:
            out.append(v)
    return out


def fold(rows, city_col, location_col, phone_col):
    """Rows with the same town and location name -> one row (the first row's cells lead)."""
    groups = {}
    for r in rows:
        groups.setdefault((norm_key(r[city_col]), norm_key(r[location_col])), []).append(r)
    out = []
    for group in groups.values():
        row = dict(group[0])
        if len(group) > 1:
            for col in row:
                if col not in (location_col, phone_col, city_col):
                    row[col] = '; '.join(_distinct(r[col] for r in group))
            names = _distinct((r[location_col] for r in group[1:]), skip=(row[location_col],))
            phones = _distinct((r[phone_col] for r in group[1:]), skip=(row[phone_col],))
            if names:
                row[NAMES_COLUMN] = '; '.join(names)
            if phones:
                row[PHONES_COLUMN] = '; '.join(phones)
            row[COUNT_COLUMN] = str(len(group))
        out.append(row)
    return out


def fetch(spec, get):
    body, _ = get(spec['url'])
    rows = table(body, spec['url'], ["Licensee's Name", 'City', 'Location Name', 'Phone'])
    header = list(rows[0])
    licensee_col, city_col = _col(header, "Licensee's Name"), _col(header, 'City')
    location_col, phone_col = _col(header, 'Location Name'), _col(header, 'Phone')
    owners = {}
    if spec.get('owners_url'):
        obody, _ = get(spec['owners_url'])
        orows = table(obody, spec['owners_url'], ["Licensee's Name", OWNERS_COLUMN])
        oheader = list(orows[0])
        olic, oown = _col(oheader, "Licensee's Name"), _col(oheader, OWNERS_COLUMN)
        owners = {_key(r[olic]): r[oown] for r in orows if r[oown]}
    out = []
    for row in fold(rows, city_col, location_col, phone_col):
        found = _distinct(owners.get(_key(lic)) for lic in row[licensee_col].split('; '))
        if found:
            row[OWNERS_COLUMN] = '; '.join(found)
        row['_licensee'] = f'{row[location_col]} ‖ {row[licensee_col]}'
        out.append(row)
    return json.dumps(out, ensure_ascii=False).encode('utf-8'), 'json'

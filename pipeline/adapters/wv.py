"""West Virginia Office of Medical Cannabis (OMC): three lists from omc.wv.gov, one per source.

fetch.list picks which one:

  "report"          The growers, processors and dispensaries in the newest OMC Biennial Report
                    (Tables 13 to 15, "the current operational growers, processors, and dispensaries
                    that OMC regulates"), with license number, business name, trade name, city,
                    county and date operational. fetch.url is OMC's Data and Reports page; the link
                    whose text names the latest year's "Biennial Report" is followed, so a new report
                    is picked up without editing the source. OMC publishes no other list of grower or
                    processor permits.
  "dispensary-map"  OMC's Find a Dispensary map (fetch.url): every dispensary the map shows, read from
                    the map data embedded in the page (trade name, permit holder, street address,
                    phone, OMC's status and OMC's coordinates), plus the county from each dispensary's
                    own OMC page. The map has no license numbers; a map entry gets the license number
                    of the one report dispensary (fetch.report_url) in the same city whose business or
                    trade name matches it best (a tie between two licenses of one holder goes to the
                    only one the report gives a Date Operational, as the map shows only operating
                    stores). An entry with no match, a tie left unbroken, or a license another entry
                    also matches keeps no number, rather than a guessed one.
  "physicians"      OMC's list of registered physicians (a PDF, fetch.url), published for patients:
                    the physician's name and OMC registration number (PHY...), address, specialty and
                    the contact cell split into phone, website and email (email goes to "private"),
                    under the county heading OMC lists them in. The telehealth companies at the end of
                    the PDF are not registered physicians and are not read.

Every page and file is public and read with the get() passed in; nothing is submitted. A page or
table that changes shape fails loudly rather than returning a partial list. Returns JSON rows with
the columns named as OMC prints them.
"""
import html
import io
import json
import re
import urllib.parse

LICENSE = re.compile(r'^[A-Z]\d{6}$')
PERMIT_TYPES = {'growers': 'Grower', 'processors': 'Processor', 'dispensaries': 'Dispensary'}
REPORT_COLUMNS = ('License Number', 'Business Name', 'Trade Name', 'City', 'County', 'Date Operational')
REPORT_LABELS = ('License', 'Business Name', 'Trade Name', 'City', 'County', 'Date', 'Operational')
PHONE = re.compile(r'(?:1-)?\(?\d{3}\)?[\s.-]*\d{3}[\s.-]*\d{4}')
URL_START = re.compile(r'^(https?://|www\.)|^[a-z0-9-]+(\.[a-z0-9-]+)*\.(com|org|net|edu|gov|us|health|co)(/|$)', re.I)
SECTION = re.compile(r'^([A-Z][A-Za-z.\' ]+ County|OUT OF STATE Registered Physicians|Telehealth Companies)$')
UNIT_WORD = re.compile(r'^(suite|ste|unit|apt|dept|floor|fl|bldg|room|#)\b', re.I)
# "street, city, ST 12345": a comma (or a period typed for one) before the state, a comma before a
# city that has letters only. Lines that do not have this shape keep their street and city together.
REGULAR_ADDRESS = re.compile(r'^(?P<street>.+),\s*(?P<city>[A-Za-z][A-Za-z .\'-]*?)\s*[,.]\s*(?P<state>[A-Z]{2})\s+'
                             r'(?P<zip>\d{5}(?:-\d{4})?)$')
STATE_ZIP = re.compile(r'\b(?P<state>[A-Z]{2})\.?,?\s+(?P<zip>\d{5}(?:-\d{4})?)$')


def _text(fragment):
    fragment = re.sub(r'<[^>]+>', ' ', fragment or '')
    fragment = html.unescape(fragment).replace('​', '')
    return ' '.join(fragment.split())


def _cell(value):
    return ' '.join((value or '').split())


def _pdf(get, url):
    body, _ = get(url, timeout=180)
    if not body.startswith(b'%PDF'):
        raise RuntimeError(f'expected a PDF at {url}')
    return body


def _blocks(page):
    """[(top, 'line', text) or (top, 'table', table)] in reading order; lines inside a table are left out."""
    tables = page.find_tables()
    boxes = [t.bbox for t in tables]
    items = [(t.bbox[1], 'table', t) for t in tables]
    for line in page.extract_text_lines():
        inside = any(b[1] - 1 <= line['top'] and line['bottom'] <= b[3] + 1 for b in boxes)
        if not inside:
            items.append((line['top'], 'line', ' '.join(line['text'].split())))
    return sorted(items, key=lambda x: (x[0], x[1] == 'table'))


# --- the Biennial Report ----------------------------------------------------------------------

def report_link(get, page_url):
    """(pdf url, link text) of the newest Biennial Report linked on OMC's Data and Reports page."""
    body, _ = get(page_url)
    best = None
    for href, inner in re.findall(r'<a\s[^>]*?href="([^"]+)"[^>]*>(.*?)</a>', body.decode('utf-8', 'ignore'), re.S | re.I):
        text = _text(inner)
        m = re.search(r'\b(\d{4})\s+Biennial\s+Report\b', text, re.I)
        if m and (best is None or int(m.group(1)) > best[0]):
            best = (int(m.group(1)), urllib.parse.urljoin(page_url, html.unescape(href)), f'{m.group(1)} Biennial Report')
    if not best:
        raise RuntimeError(f'no Biennial Report link on {page_url}')
    return best[1], best[2]


def report_rows(get, page_url):
    import pdfplumber
    pdf_url, report = report_link(get, page_url)
    rows, title = [], None
    with pdfplumber.open(io.BytesIO(_pdf(get, pdf_url))) as pdf:
        for page in pdf.pages:
            for _, kind, item in _blocks(page):
                if kind == 'line':
                    m = re.match(r'^(Table\s+\d+):\s*(.+)$', item)
                    if m:
                        title = (f'{m.group(1)}: {m.group(2).strip()}', PERMIT_TYPES.get(m.group(2).strip().lower()))
                    continue
                data, labels = [], []
                for raw in item.extract():
                    cells = [_cell(c) for c in raw if c is not None]
                    if cells and LICENSE.match(cells[0]):
                        data.append(cells)
                    else:
                        labels.extend(c for c in cells if c)
                if not data:
                    continue
                if not title or not title[1]:
                    raise RuntimeError(f'license rows under {title[0] if title else "no table title"!r} in {report}')
                heading = ' '.join(labels)
                if not all(label in heading for label in REPORT_LABELS):
                    raise RuntimeError(f'{report} {title[0]}: header {heading!r} is not {REPORT_LABELS}')
                for cells in data:
                    if len(cells) != len(REPORT_COLUMNS):
                        raise RuntimeError(f'{report} {title[0]}: row {cells!r} does not have {len(REPORT_COLUMNS)} cells')
                    row = dict(zip(REPORT_COLUMNS, cells))
                    row['Permit Type'] = title[1]
                    row['Listed in'] = f'OMC {report}, {title[0]}'
                    rows.append(row)
    found = {r['Permit Type'] for r in rows}
    if found != set(PERMIT_TYPES.values()):
        raise RuntimeError(f'{report}: expected growers, processors and dispensaries; found {sorted(found)}')
    return rows


# --- the Find a Dispensary map ----------------------------------------------------------------

STOP_WORDS = {'llc', 'inc', 'wv', 'west', 'virginia', 'the', 'dispensary', 'dispensaries', 'cannabis', 'co', 'company',
              'dba', 'of', 'and', 'corp', 'ltd', 'firelands'}


def _words(name):
    return {w for w in re.findall(r'#\d+|[a-z0-9]+', (name or '').lower().replace('&', ' and ')) if w not in STOP_WORDS}


def _same(a, b):
    a, b = _words(a), _words(b)
    return len(a & b) / len(a | b) if a and b else 0.0


def _city(name):
    name = (name or '').lower().strip()
    name = re.sub(r'^so\.?\s', 'south ', name)
    name = re.sub(r'^st\.?\s', 'saint ', name)
    return re.sub(r'[^a-z]', '', name)


def _score(entry, lic):
    """How well a map entry's permit holder and trade name match a report license's (0 = no shared word)."""
    straight = _same(entry['Dispensary Name'], lic['Business Name']) + _same(entry['Trade Name'], lic['Trade Name'])
    crossed = _same(entry['Dispensary Name'], lic['Trade Name']) + _same(entry['Trade Name'], lic['Business Name'])
    return max(straight, crossed)


def match_licenses(entries, licenses):
    """{map entry index: license number} for entries with exactly one best match in their city."""
    best = {}
    for i, e in enumerate(entries):
        scored = [(_score(e, lic), lic) for lic in licenses if _city(lic['City']) == _city(e['City'])]
        scored = [s for s in scored if s[0] > 0]
        if not scored:
            continue
        top = max(s for s, _ in scored)
        tied = [lic for s, lic in scored if s == top]
        if len(tied) > 1:
            # The map shows only dispensaries operating with product; when one holder has two licenses in
            # a city and the report gives a Date Operational for only one of them, that one is the store.
            tied = [lic for lic in tied if lic.get('Date Operational')]
        if len(tied) == 1:
            best[i] = tied[0]['License Number']
    claimed = {}
    for i, num in best.items():
        claimed.setdefault(num, []).append(i)
    return {i: num for i, num in best.items() if len(claimed[num]) == 1}


def _span(cls, fragment):
    m = re.search(r'<span class="%s">(.*?)</span>' % cls, fragment, re.S)
    return _text(m.group(1)) if m else None


def map_rows(get, url, report_url):
    body, _ = get(url)
    page = body.decode('utf-8', 'ignore')
    m = re.search(r'<script type="application/json" data-drupal-selector="drupal-settings-json">(.*?)</script>', page, re.S)
    if not m:
        raise RuntimeError(f'no map settings on {url}; the page changed shape')
    maps = json.loads(m.group(1)).get('leaflet', {})
    features = [f for key, v in maps.items() if 'dispensary' in key for f in v.get('features', [])]
    if not features:
        raise RuntimeError(f'no dispensaries in the map data on {url}')
    rows = []
    for f in features:
        popup = (f.get('popup') or {}).get('value') or ''
        trade = re.search(r'views-field-field-trade-name"><div class="field-content">(.*?)</div>', popup, re.S)
        holder = re.search(r'Dispensary Name:\s*<a href="([^"]+)"[^>]*>(.*?)</a>', popup, re.S)
        tel = re.search(r'Phone Number:\s*<a href="tel:[^"]*">(.*?)</a>', popup, re.S)
        status = re.search(r'views-field-views-conditional-field"><span class="field-content">(.*?)</span>', popup, re.S)
        if not holder or not _span('address-line1', popup):
            raise RuntimeError(f'a map entry on {url} has no permit holder or street; the popup changed shape')
        rows.append({
            'Dispensary Name': _text(holder.group(2)),
            'Trade Name': _text(trade.group(1)) if trade else None,
            'Address Line 1': _span('address-line1', popup),
            'Address Line 2': _span('address-line2', popup),
            'City': _span('locality', popup),
            'State': _span('administrative-area', popup),
            'ZIP': _span('postal-code', popup),
            'Phone': _text(tel.group(1)) if tel else None,
            'Status': _text(status.group(1)) if status else None,
            'OMC Page': urllib.parse.urljoin(url, holder.group(1)),
            'Latitude': f.get('lat'),
            'Longitude': f.get('lon'),
        })
    for row in rows:  # the county is on each dispensary's own OMC page, not in the map popup
        node, _ = get(row['OMC Page'])
        county = re.search(r'field--name-field-county.*?<div\s+class="field__item">(.*?)</div>', node.decode('utf-8', 'ignore'), re.S)
        row['County'] = _text(county.group(1)) if county else None
    licenses = [r for r in report_rows(get, report_url) if r['Permit Type'] == 'Dispensary']
    for i, num in match_licenses(rows, licenses).items():
        rows[i]['License Number (Biennial Report)'] = num
    return rows


# --- the registered physicians list ------------------------------------------------------------

def _contact(cell):
    """The contact cell -> (emails, phones, websites, other text), rejoining emails and links that wrap."""
    lines = [ln.strip() for ln in (cell or '').split('\n') if ln.strip()]
    emails, phones, sites, other = [], [], [], []
    i = 0

    def starts_item(ln):
        return '@' in ln or PHONE.search(ln) or URL_START.match(ln)

    while i < len(lines):
        ln = lines[i]
        if '@' in ln:
            # An email cut at the cell edge ("...@hotmail." / "c om", "...@westvirginiacannabisconnecti" /
            # "on.com") continues on the next line until its domain has a dot and does not end in one.
            while (i + 1 < len(lines) and (ln.endswith('.') or '.' not in ln.split('@', 1)[1])
                   and '@' not in lines[i + 1] and not PHONE.search(lines[i + 1])
                   and not re.match(r'^(https?://|www\.)', lines[i + 1], re.I)):
                i += 1
                ln += lines[i]
            ln = ln.replace(' ', '')
            if ln not in emails:
                emails.append(ln)
        elif PHONE.search(ln):
            m = PHONE.search(ln)
            phones.append(m.group(0))
            rest = (ln[:m.start()] + ln[m.end():]).strip()
            if rest:
                other.append(rest)
        elif URL_START.match(ln):
            while i + 1 < len(lines) and not starts_item(lines[i + 1]):
                i += 1
                ln += lines[i]
            sites.append(ln.replace(' ', ''))
        else:
            other.append(ln)
        i += 1
    return emails, phones, sites, other


def physician_row(cells, section):
    who, specialty, contact = (cells + [None, None, None])[:3]
    lines = [ln.strip() for ln in (who or '').split('\n') if ln.strip()]
    if not lines:
        return None
    m = re.match(r'^(?P<name>.+?)(?:\s+-\s+(?P<num>PHY\d+))?$', lines[0])
    row = {'Physician': m.group('name'), 'Registration Number': m.group('num')}
    address = ' '.join(lines[1:])
    if address:
        row['Address'] = address
        regular = REGULAR_ADDRESS.match(address)
        if regular and not UNIT_WORD.match(regular.group('city')):
            row.update({'Street': regular.group('street').strip(), 'City': regular.group('city').strip()})
        tail = STATE_ZIP.search(address)
        if tail:
            row.update({'State': tail.group('state'), 'ZIP': tail.group('zip')})
    if section.endswith(' County'):
        row['County'] = section
    else:
        row['Listed under'] = section
    row['Specialty'] = _cell(specialty)
    emails, phones, sites, other = _contact(contact)
    row['Phone'] = phones[0] if phones else None
    if len(phones) > 1:
        row['Other phone'] = '; '.join(phones[1:])
    row['Website'] = sites[0] if sites else None
    if len(sites) > 1:
        row['Other website'] = '; '.join(sites[1:])
    if other:
        row['Also printed'] = '; '.join(other)
    row['Email'] = '; '.join(emails) or None
    return {k: v for k, v in row.items() if v}


def physician_rows(get, url):
    import pdfplumber
    rows, section = [], None
    with pdfplumber.open(io.BytesIO(_pdf(get, url))) as pdf:
        for page in pdf.pages:
            for _, kind, item in _blocks(page):
                if kind == 'line':
                    m = SECTION.match(item)
                    if m:
                        section = m.group(1)
                    continue
                if section is None or section == 'Telehealth Companies':
                    continue
                for raw in item.extract():
                    cells = [c or '' for c in raw]
                    if len(cells) != 3:
                        raise RuntimeError(f'a physician table row has {len(cells)} cells, not 3: {cells!r}')
                    if _cell(cells[0]) == 'Physician':
                        continue
                    row = physician_row(cells, section)
                    if row:
                        rows.append(row)
    if not rows:
        raise RuntimeError(f'no physicians read from {url}')
    return rows


def fetch(spec, get):
    kind = spec['list']
    if kind == 'report':
        rows = report_rows(get, spec['url'])
    elif kind == 'dispensary-map':
        rows = map_rows(get, spec['url'], spec['report_url'])
    elif kind == 'physicians':
        rows = physician_rows(get, spec['url'])
    else:
        raise ValueError(f'unknown West Virginia list {kind!r}')
    return json.dumps(rows, ensure_ascii=False).encode('utf-8'), 'json'

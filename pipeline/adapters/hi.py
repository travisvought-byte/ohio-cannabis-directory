"""Hawaii Department of Health, Office of Medical Cannabis Control and Regulation (OMCCR) lists.
fetch.kind picks the reader; each reader uses the get() it is given, reads only public files on
health.hawaii.gov, and returns the rows as JSON (one object per row, OMCCR's column names). The
PDFs sit in dated upload folders or carry a date in their file names, so fetch.url is the OMCCR
page that links the list and the first link matching fetch.link_pattern is followed.

  providers      "Medical Provider Contact List" (PDF, Find a Medical Provider page of the Medical
                 Cannabis Registry Program): certifying physicians and APRNs who asked to be
                 listed for patients. The table has no grid, so words are placed in the column
                 whose header they start under. Cells are printed bottom-aligned: the line with
                 the credentials (MD, DO, APRN) is the last line of each row, and every line
                 above it, down from the previous row's credentials line, belongs to that row.
                 The office address cell is kept as printed ("Office Address") and split into
                 "Street", "City", "State" and "ZIP" only where it reads as a street line
                 followed by "City, HI 96xxx". A line naming a mailing address (P.O. box) goes to
                 "Mailing Address" with the lines after it, never into the street fields. Text
                 found outside the table's rows fails the fetch rather than guess.
  hemp-registry  "Manufactured Hemp Product (MHP) Retailer and Distributor Registry" (PDF, Hemp
                 Program page): the businesses holding an MHP Certificate of Registration, in
                 three tables (retailers, distributors, temporary events). The tables' headers
                 print over two rows ("RETAILER Business" / "Name"); the role word is dropped so
                 the three tables share column names, and "Registration Type" names the table.
                 The row numbers OMCCR prints before each business name are removed. A website
                 cell reading "NOT REGISTERED TO SELL ONLINE" goes to "Online Sales" instead.
"""
import io
import json
import re
import urllib.parse

PROVIDER_COLUMNS = (('Medical Provider Name', 'NAME'), ('Business Name', 'BUSINESS'), ('Credentials', 'CREDENTIALS'),
                    ('Island(s) Servicing', 'SERVICING'), ('Office Address', 'OFFICE'), ('Office Phone', 'PHONE'),
                    ('Website Address', 'WEBSITE'))
OKINA = "[ʻ‘’'`]?"
STATE_LINE = re.compile(r'^(?P<city>[^,]+),\s*(?:HI|Hawai' + OKINA + r'i)\.?(?:\s+(?P<zip>\d{5})(?:-\d{4})?)?$', re.I)
ISLAND_LINE = re.compile(r'^(?P<city>[^,]+),\s*(?:O' + OKINA + r'ahu|Maui|Kaua' + OKINA + r'i|Moloka' + OKINA + r'i|L[āa]na'
                         + OKINA + r'i)$', re.I)
HOUSE_NUMBER = re.compile(r'^\d+[a-z]?(-\d+[a-z]?)?\s+\S', re.I)
MAILING = re.compile(r'mailing address|\bp\.?\s*o\.?\s*box\b', re.I)
HEMP_TYPES = (('TEMPORARY EVENT', 'Manufactured hemp product retailer, temporary event'),
              ('DISTRIBUTOR', 'Manufactured hemp product distributor'),
              ('RETAILER', 'Manufactured hemp product retailer'))


def fetch(spec, get):
    kind = spec['kind']
    if kind == 'providers':
        rows = providers(_pdf(get, spec))
    elif kind == 'hemp-registry':
        rows = hemp_registry(_pdf(get, spec))
    else:
        raise ValueError(f'unknown Hawaii list kind {kind!r}')
    if not rows:
        raise RuntimeError(f'no rows read from the {kind} list (the file may have changed shape)')
    return json.dumps(rows, ensure_ascii=False, indent=0).encode('utf-8'), 'json'


def _pdf(get, spec):
    page, _ = get(spec['url'])
    pattern = re.compile(spec['link_pattern'], re.I)
    for href in re.findall(r'href=["\']([^"\']+)["\']', page.decode('utf-8', 'ignore'), re.I):
        if pattern.search(href):
            url = urllib.parse.urljoin(spec['url'], href.replace('&amp;', '&'))
            break
    else:
        raise RuntimeError(f'no link matching {spec["link_pattern"]!r} on {spec["url"]}')
    body, _ = get(url, timeout=120)
    if not body.startswith(b'%PDF'):
        raise RuntimeError(f'expected a PDF at {url} but got something else (the page may have changed)')
    import pdfplumber
    return pdfplumber.open(io.BytesIO(body))


def _text(value):
    return re.sub(r'\s+', ' ', str(value or '').replace(' ', ' ')).strip()


def _join(lines, glue=' ', run_on=False):
    """Printed lines of one cell -> one value. With run_on, a line ending in a hyphen ran on
    ("Takemoto-" / "Gentile"), so it is joined without a space."""
    out = ''
    for line in (_text(x) for x in lines):
        if not line:
            continue
        out = line if not out else out + ('' if glue == '' or (run_on and out.endswith('-')) else glue) + line
    return out


# --- Medical Provider Contact List --------------------------------------------------------------

def _lines(words, tolerance=3.0):
    out = []
    for w in sorted(words, key=lambda w: (w['top'], w['x0'])):
        if out and abs(w['top'] - out[-1]['top']) <= tolerance:
            out[-1]['words'].append(w)
        else:
            out.append({'top': w['top'], 'words': [w]})
    return out


def _address(lines):
    """The office address cell's printed lines -> the published columns plus a street/city split."""
    lines = [_text(x) for x in lines if _text(x)]
    office, mailing = lines, []
    for i, line in enumerate(lines):
        if MAILING.search(line):
            office, mailing = lines[:i], lines[i:]
            mailing[0] = re.sub(r'^mailing address:\s*', '', mailing[0], flags=re.I)
            break
    out = {'Office Address': _address_text(office)}
    if mailing:
        out['Mailing Address'] = _address_text(mailing)
        return out
    rest = office
    if rest:
        m = STATE_LINE.match(rest[-1]) or ISLAND_LINE.match(rest[-1])
        if m:
            out['City'] = m.group('city').strip()
            if STATE_LINE.match(rest[-1]):
                out['State'] = 'HI'
                if m.group('zip'):
                    out['ZIP'] = m.group('zip')
            rest = rest[:-1]
    streets = [x for x in rest if HOUSE_NUMBER.match(x)]
    if streets:
        out['Street'] = streets[-1].rstrip(',').strip()
    return out


def _address_text(lines):
    """Printed address lines -> one line: ", " between lines unless the line already ends in a
    comma."""
    out = ''
    for line in lines:
        if not out:
            out = line
        elif out.endswith((',', ';', ':')):
            out += ' ' + line
        else:
            out += ', ' + line
    return out


def providers(pdf):
    rows = []
    with pdf:
        for number, page in enumerate(pdf.pages, start=1):
            words = page.extract_words(x_tolerance=1.5)
            cred = [w for w in words if w['text'] == 'CREDENTIALS']
            if not cred:
                if words:
                    raise RuntimeError(f'provider list page {number}: no table header')
                continue
            head = {}
            for w in sorted((w for w in words if abs(w['top'] - cred[0]['top']) < 2), key=lambda w: -w['x0']):
                head[w['text']] = w  # the leftmost word wins ("BUSINESS NAME" also says NAME)
            missing = [k for _, k in PROVIDER_COLUMNS if k not in head]
            if missing:
                raise RuntimeError(f'provider list page {number}: header words missing {missing}')
            starts = [head[k]['x0'] for _, k in PROVIDER_COLUMNS]
            if starts != sorted(starts):
                raise RuntimeError(f'provider list page {number}: header columns out of order')
            head_bottom = max(w['bottom'] for w in head.values())
            footer = [w['top'] for w in words if w['text'] == 'Prospective' and w['top'] > head_bottom]
            footer_top = min(footer) if footer else page.height
            body = [w for w in words if head_bottom + 1 < w['top'] < footer_top - 1]

            def column(w):
                if w['x0'] < starts[0] - 3:
                    raise RuntimeError(f'provider list page {number}: text {w["text"]!r} left of the table')
                return max(i for i, s in enumerate(starts) if w['x0'] >= s - 3)

            lines = _lines(body)
            anchors = [ln for ln in lines if any(column(w) == 2 for w in ln['words'])]
            groups = {id(a): [] for a in anchors}
            for ln in lines:
                anchor = next((a for a in anchors if ln['top'] <= a['top'] + 3), None)
                if anchor is None:
                    text = ' '.join(w['text'] for w in ln['words'])
                    raise RuntimeError(f'provider list page {number}: text below the last row: {text!r}')
                groups[id(anchor)].append(ln)
            for anchor in anchors:
                cells = {i: [] for i in range(len(PROVIDER_COLUMNS))}
                for ln in groups[id(anchor)]:
                    by_column = {}
                    for w in sorted(ln['words'], key=lambda w: w['x0']):
                        by_column.setdefault(column(w), []).append(w['text'])
                    for i, ws in by_column.items():
                        cells[i].append(' '.join(ws))
                if not cells[0]:
                    raise RuntimeError(f'provider list page {number}: a row has no provider name')
                row = {}
                for i, (label, _) in enumerate(PROVIDER_COLUMNS):
                    if label == 'Office Address':
                        row.update(_address(cells[i]))
                    else:
                        row[label] = _join(cells[i], '' if label == 'Website Address' else ' ', run_on=True)
                rows.append(row)
    return rows


# --- Manufactured hemp product registry ---------------------------------------------------------

def _hemp_type(header):
    text = ' '.join(header).upper()
    for word, label in HEMP_TYPES:
        if word in text:
            return label
    raise RuntimeError(f'hemp registry: unknown table header {header}')


def _hemp_label(text):
    text = re.sub(r'^(RETAILER|DISTRIBUTOR)\s+', '', text)
    text = re.sub(r'^TEMPORARY EVENT\s+Name$', 'Temporary Event Name', text)
    return re.sub(r'^TEMPORARY EVENT\s+', '', text)


def hemp_registry(pdf):
    rows = []
    with pdf:
        for number, page in enumerate(pdf.pages, start=1):
            for table in page.extract_tables():
                if len(table) < 2 or len(table[0]) < 9:
                    continue  # the notices on the first pages are one-cell boxes
                header = [_text(' '.join(x for x in (a, b) if x)) for a, b in zip(table[0], table[1])]
                kind = _hemp_type(header)
                # A merged cell sits in the grid column before its label: each unlabeled grid
                # column belongs to the next labeled one (or the last one, at the end).
                groups, pending = [], []
                for i, label in enumerate(_hemp_label(h) for h in header):
                    pending.append(i)
                    if label:
                        groups.append((label, pending))
                        pending = []
                if pending:
                    groups[-1][1].extend(pending)
                for raw in table[2:]:
                    row = {'Registration Type': kind}
                    for label, idx in groups:
                        glue = '' if label == 'Website' else ' '
                        vals = [_join(str(raw[i]).split('\n'), glue) for i in idx if i < len(raw) and raw[i]]
                        vals = [v for v in vals if v]
                        if len(vals) > 1:
                            raise RuntimeError(f'hemp registry page {number}: two values under {label!r}: {vals}')
                        row[label] = vals[0] if vals else ''
                    if not any(v for k, v in row.items() if k != 'Registration Type'):
                        continue
                    if 'Business Name' not in row or 'Reg. Num.' not in row:
                        raise RuntimeError(f'hemp registry page {number}: columns changed: {sorted(row)}')
                    row['Business Name'] = re.sub(r'^\d+\.\s*', '', row['Business Name'])
                    site = _text(' '.join(str(raw[i]) for label, idx in groups if label == 'Website'
                                          for i in idx if i < len(raw) and raw[i]))
                    if re.match(r'not registered', site, re.I):
                        row['Website'], row['Online Sales'] = '', site
                    rows.append(row)
    return rows

"""Pennsylvania Department of Health (Bureau of Medical Marijuana) lists that a plain table read
gets wrong. fetch.kind picks the reader; every reader uses the get() it is given, reads only the
public files at fetch.url / fetch.urls, and returns the rows as JSON (one object per row, the
publisher's column names). The fetch log's sha256 is of these rows; the files stay at their URLs.

  dispensaries       "Medical Marijuana Dispensaries in Pennsylvania with Product" (PDF). The PDF's
                     table grid cuts long names and websites in two and lets a long name run into
                     the address cell, so each cell is read from the PDF's own text order and
                     placed in the column where it starts.
  laboratories       "Approved Laboratories" on the Laboratories page: an HTML list, not a table.
                     The line naming the lab's contact person is split into the person and the
                     phone printed with them (both go to the private CRM only) and the approval
                     note in brackets.
  practitioners      "Medical Marijuana Approved Practitioners" (PDF, by county). The county is
                     carried down the list; a cell naming several practitioners at one office, or
                     one practitioner at several offices, becomes one row per practitioner per
                     office. Bookmark labels the PDF leaves in the county column ("44B44B") are
                     removed.
  grower-processors  the Grower/Processor rows of DOH's permittee facility-location reports
                     (Phase I 2017, Phase II 2018, Phase II clinical registrants 2019, Act 63 of
                     2023). Each report has its own layout; rows come out with one set of columns,
                     plus the report's title and the date printed on it. Dispensary rows of these
                     reports are not read (the current dispensary list covers dispensaries).
"""
import io
import json
import re
from html.parser import HTMLParser


def fetch(spec, get):
    kind = spec['kind']
    if kind == 'dispensaries':
        rows = dispensaries(_pdf(get, spec['url']))
    elif kind == 'laboratories':
        body, _ = get(spec['url'])
        rows = laboratories(body.decode('utf-8', 'replace'))
    elif kind == 'practitioners':
        rows = practitioners(_pdf(get, spec['url']))
    elif kind == 'grower-processors':
        rows = []
        for url in spec['urls']:
            rows.extend(grower_processors(_pdf(get, url), url))
    else:
        raise ValueError(f'unknown Pennsylvania list kind {kind!r}')
    if not rows:
        raise RuntimeError(f'no rows read from the {kind} list (the file may have changed shape)')
    return json.dumps(rows, ensure_ascii=False, indent=0).encode('utf-8'), 'json'


def _pdf(get, url):
    body, _ = get(url, timeout=120)
    if not body.startswith(b'%PDF'):
        raise RuntimeError(f'expected a PDF at {url} but got something else (the page may have changed)')
    import pdfplumber
    return pdfplumber.open(io.BytesIO(body))


def _text(value):
    if value is None:
        return ''
    value = str(value).replace('‐', '-').replace('‑', '-').replace(' ', ' ')
    return re.sub(r'\s+', ' ', value).strip()


# --- Dispensaries with product ------------------------------------------------------------------

def _segments(chars):
    """Characters in the PDF's drawing order -> runs of characters. A run ends where the next
    character jumps back (a new cell drawn over the end of a long one) or leaves a gap wider than
    a space."""
    runs, cur, prev = [], [], None
    for c in chars:
        if prev is not None and (abs(c['top'] - prev['top']) > 2 or c['x0'] < prev['x1'] - 0.8
                                 or c['x0'] > prev['x1'] + 4):
            runs.append(cur)
            cur = []
        cur.append(c)
        prev = c
    if cur:
        runs.append(cur)
    return runs


def _cells(chars, cols):
    """One table row's characters -> {column label: text}. A run starting in a column belongs to
    it. When a column has no run of its own but the run before reaches into it with no break
    (a name printed right up against the address), the run is split at the column's edge."""
    runs = _segments(chars)
    starts = {i: [] for i in range(len(cols))}
    for run in runs:
        i = next((i for i, c in enumerate(cols) if c[1] - 1 <= run[0]['x0'] < c[2] - 0.5), None)
        if i is None:
            raise RuntimeError(f"text {''.join(c['text'] for c in run)!r} outside the table columns")
        starts[i].append(run)
    for i in range(1, len(cols)):
        if starts[i]:
            continue
        for j in range(i - 1, -1, -1):
            for k, run in enumerate(starts[j]):
                cut = next((n for n, c in enumerate(run) if n and c['x0'] >= cols[i][1] - 0.5), None)
                if cut is not None and not any(starts[m] for m in range(j + 1, i)):
                    starts[j][k], tail = run[:cut], run[cut:]
                    starts[i].append(tail)
                    break
            if starts[i] or starts[j]:
                break
    return {cols[i][0]: _text(' '.join(''.join(c['text'] for c in r) for r in starts[i])) for i in starts}


def dispensaries(pdf):
    rows, header = [], None
    with pdf:
        for page in pdf.pages:
            for table in page.find_tables():
                text = table.extract()
                head_cells = table.rows[0].cells
                if _text(text[0][3] if len(text[0]) > 3 else '').lower() != 'dispensary name':
                    raise RuntimeError('dispensary table header has moved; check the PDF')
                # Columns from the header row; unlabeled grid columns belong to the column before.
                cols = []
                for cell, label in zip(head_cells, text[0]):
                    label = _text(label)
                    if cell is None:
                        continue
                    if label or not cols:
                        cols.append([label, cell[0], cell[2]])
                    else:
                        cols[-1][2] = cell[2]
                labels = [c[0] for c in cols]
                if header is None:
                    header = labels
                elif labels != header:
                    raise RuntimeError(f'dispensary table columns differ between pages: {labels} vs {header}')
                for row in table.rows[1:]:
                    top, bottom = row.bbox[1], row.bbox[3]
                    chars = [c for c in page.chars if top - 0.5 <= (c['top'] + c['bottom']) / 2 < bottom + 0.5]
                    out = _cells(chars, cols)
                    if not any(out.values()):
                        continue
                    if out.get('Dispensary name', '').lower() == 'dispensary name':
                        continue  # header repeated on a later page
                    rows.append({k: out.get(k, '') for k in header})
    return rows


# --- Approved laboratories ----------------------------------------------------------------------

class _ListReader(HTMLParser):
    """Top-level <li> items of the first <ul> after the heading: link(s) and nested lines."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth, self.items, self.href, self.buf, self.in_a = 0, [], None, '', False

    def handle_starttag(self, tag, attrs):
        if tag == 'ul':
            self.depth += 1
        elif tag == 'li':
            if self.depth == 1:
                self.items.append({'links': [], 'lines': []})
            self.buf = ''
        elif tag == 'a' and self.depth == 1 and self.items:
            self.in_a, self.href, self.buf = True, dict(attrs).get('href'), ''
        elif tag == 'br':
            self.buf += ' '

    def handle_endtag(self, tag):
        if tag == 'ul':
            self.depth -= 1
        elif tag == 'a' and self.in_a:
            self.in_a = False
            if _text(self.buf):
                self.items[-1]['links'].append((_text(self.buf), self.href))
            self.buf = ''
        elif tag == 'li' and self.depth == 2 and self.items:
            if _text(self.buf):
                self.items[-1]['lines'].append(_text(self.buf))
            self.buf = ''

    def handle_data(self, data):
        self.buf += data


def laboratories(page):
    m = re.search(r'<h2[^>]*>\s*Approved Laboratories\s*</h2>\s*(<ul>.*?)<h2', page, re.S | re.I)
    if not m:
        raise RuntimeError('no "Approved Laboratories" list on the page')
    reader = _ListReader()
    reader.feed(m.group(1))
    rows = []
    for item in reader.items:
        if not item['links'] or not item['lines']:
            raise RuntimeError(f'laboratory entry without a name or address: {item}')
        name, href = item['links'][-1]
        address = item['lines'][0]
        row = {'Laboratory': name, 'Website': href or '', 'Address': address}
        parts = [p.strip() for p in re.split(r'[;,]', address) if p.strip()]
        sz = re.fullmatch(r'([A-Z]{2})\s+(\d{5}(?:-\d{4})?)', parts[-1]) if parts else None
        if sz and len(parts) >= 3:
            row.update({'Street': parts[0], 'Street 2': ', '.join(parts[1:-2]), 'City': parts[-2],
                        'State': sz.group(1), 'Zip': sz.group(2)})
        for line in item['lines'][1:]:
            note = re.search(r'\(([^()]*)\)\s*$', line)
            if note:
                row['Approval'] = note.group(1).strip()
                line = line[:note.start()].strip()
            person, _, phone = line.partition(',')
            row['Contact'] = person.strip()
            row['Contact phone'] = phone.strip()
        rows.append(row)
    return rows


# --- Approved practitioners ---------------------------------------------------------------------

STATES = ('AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC '
          'ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY').split()
CITY_LINE = re.compile(r'^(?P<city>[^,]+?)(?:,\s*|\s+(?=[A-Za-z]{2}\.?,?\s*\d{5}))(?P<state>[A-Za-z]{2})\.?,?\s*'
                       r'(?P<zip>\d{5,6}(?:-\d{4})?)?\s*$')
CREDENTIAL_ONLY = re.compile(r'^(M\.?\s?D\.?|D\.?\s?O\.?)(\b.*)?$', re.I)
STREET = re.compile(r'^(\d|p\.?\s*o\.?\s*box\b)', re.I)


def _office(lines, city=None):
    """Lines of one office -> street (the first line with a house number or P.O. box, else the
    first line), the other lines as street 2, and the city line's parts."""
    at = next((i for i, l in enumerate(lines) if STREET.match(l)), 0)
    out = {'Street': _text(lines[at]) if lines else '',
           'Street 2': ' '.join(_text(l) for i, l in enumerate(lines) if i != at)}
    if city:
        out.update({'City': _text(city.group('city')), 'State': city.group('state').upper(), 'Zip': city.group('zip') or ''})
    return out


def _offices(cell):
    """'street / suite / City, ST 12345' blocks, one or more per cell."""
    blocks, cur = [], []
    for line in [l.strip() for l in (cell or '').split('\n') if l.strip()]:
        m = CITY_LINE.match(line)
        if m and m.group('state').upper() in STATES:
            blocks.append(_office(cur, m))
            cur = []
        else:
            cur.append(line)
    if cur:
        if blocks:  # a line after the last city line: keep it with that office
            blocks[-1]['Street 2'] = ' '.join(x for x in [blocks[-1]['Street 2']] + [_text(l) for l in cur] if x)
        else:
            blocks.append(_office(cur))
    return blocks


def _names(cell):
    names = []
    for line in [l.strip() for l in (cell or '').split('\n') if l.strip()]:
        if names and (names[-1].endswith(',') or CREDENTIAL_ONLY.match(line)):
            names[-1] = _text(names[-1] + ' ' + line)  # a name wrapped onto a second line
        else:
            names.append(_text(line))
    return names


def practitioners(pdf):
    rows, county = [], None
    with pdf:
        for page in pdf.pages:
            for table in page.extract_tables():
                for cells in table:
                    if len(cells) < 4:
                        raise RuntimeError(f'practitioner row with {len(cells)} columns: {cells}')
                    c_county, c_name, c_loc, c_spec = cells[:4]
                    if _text(c_name) == 'Practitioner':
                        continue
                    label = _text(re.sub(r'\d+B\d+B', ' ', c_county or ''))
                    if label:
                        county = label
                    if not _text(c_name):
                        raise RuntimeError(f'practitioner row without a name: {cells}')
                    for name in _names(c_name):
                        for office in _offices(c_loc):
                            row = {'Practitioner': name, **office, 'Specialty': _text(c_spec)}
                            if county and re.search(r'out.of.state', county, re.I):
                                row['Listed under'] = county
                            else:
                                row['County'] = county or ''
                            rows.append(row)
    return rows


# --- Grower/processor permittees ----------------------------------------------------------------

GP_ID = re.compile(r'^(GP-?\d|GP18-|CR\d\d-GP|IN\d\d-\d+-GP)', re.I)


def _report(pdf):
    text = '\n'.join(p.extract_text() or '' for p in pdf.pages)
    title = next((_text(l) for l in text.split('\n') if re.search(r'Permittee Facility Locations', l)), '')
    m = re.search(r'PA DOH\s+(\d{1,2}/\d{1,2}/\d{4}|[A-Z][a-z]+ \d{1,2}, ?\d[\d ]{3,4})', text)
    date = re.sub(r'(\d)\s+(\d)', r'\1\2', m.group(1)).strip() if m else ''
    return title, date


def grower_processors(pdf, url):
    rows = []
    with pdf:
        title, date = _report(pdf)
        base = {'Report': title, 'Report date': date, 'Report file': url}
        tables = [t for p in pdf.pages for t in p.extract_tables()]
        if title.startswith('Phase 1 Grower'):
            for t in tables:
                for cells in t:
                    c = [_text(x) for x in cells]
                    if not c or not GP_ID.match(c[0]):
                        continue
                    if len(c) != 11:
                        raise RuntimeError(f'Phase 1 grower/processor row with {len(c)} columns: {c}')
                    rows.append({**base, 'ID Number': c[0], 'Score': c[1], 'Business Name': c[2], 'Business State': c[3],
                                 'Type': 'Grower/Processor', 'Facility Name': c[4], 'Street': c[5], 'City': c[6],
                                 'State': c[7], 'Zip': c[8], 'County': c[9], 'Municipality': c[10]})
        elif title.startswith('Phase II Grower'):
            region = ''
            for t in tables:
                for cells in t:
                    c = [_text(x) for x in cells if _text(x)]
                    if not c:
                        region = ''
                        continue
                    if len(c) % 2 == 0 and c[0::2] == c[1::2]:
                        c = c[0::2]  # a row the PDF draws twice
                    if not GP_ID.match(c[0]):
                        if len(c) > 1 and GP_ID.match(c[1]):
                            region, c = c[0], c[1:]
                        else:
                            continue
                    if len(c) != 10:
                        raise RuntimeError(f'Phase II grower/processor row with {len(c)} columns: {c}')
                    rows.append({**base, 'Region': region, 'ID Number': c[0], 'Score': c[1], 'Business Name': c[2],
                                 'Business State': c[3], 'Type': 'Grower/Processor', 'Facility Name': c[4],
                                 'Street': c[5], 'City': c[6], 'State': c[7], 'Zip': c[8], 'County': c[9]})
        elif 'Clinical Registrant' in title:
            for t in tables:
                for cells in t:
                    c = [_text(x) for x in cells if _text(x)]
                    if len(c) == 12 and re.match(r'^CR\d\d-GP', c[4]):
                        rows.append({**base, 'Clinical Registrant Number': c[0], 'Business Name': c[1],
                                     'Business State': c[2], 'Academic Clinical Research Center': c[3],
                                     'ID Number': c[4], 'Type': c[5], 'Region': c[6], 'Facility Name': c[7],
                                     'Street': c[8], 'County': c[9], 'City': c[10], 'State': 'PA', 'Zip': c[11]})
                    elif any(re.match(r'^CR\d\d-GP', x) for x in c):
                        raise RuntimeError(f'clinical registrant grower/processor row not read: {c}')
        elif title.startswith('Act 63'):
            for t in tables:
                for cells in t:
                    c = [_text(x) for x in cells if _text(x)]
                    if len(c) == 10 and re.match(r'^IN\d\d$', c[0]) and re.search(r'grow', c[5], re.I):
                        rows.append({**base, 'Tracking Number': c[0], 'Business Name': c[1], 'ID Number': c[2],
                                     'Region': c[3], 'Facility Name': c[4], 'Type': c[5], 'Street': c[6],
                                     'City': c[7], 'State': 'PA', 'Zip': c[8], 'County': c[9]})
                    elif len(c) >= 6 and re.match(r'^IN\d\d$', c[0]) and len(c) != 10:
                        raise RuntimeError(f'Act 63 row with {len(c)} columns: {c}')
        else:
            raise RuntimeError(f'unknown permittee report {title!r} at {url}')
    for r in rows:
        r['Business Name'] = r['Business Name'].rstrip('*').strip()  # footnote marks
    return rows

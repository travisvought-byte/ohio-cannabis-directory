"""Illinois cannabis dispensing licenses from the Illinois Department of Financial and Professional
Regulation (IDFPR): two IDFPR publications joined into one row per license.

1. IDFPR's Professional Licensing dataset on the State's open-data portal (data.illinois.gov,
   Socrata pzzh-kp68), limited to the cannabis business registrations (license_type ADULT USE
   or MEDICAL CANNABIS BD with business = Y): adult-use and medical dispensing organizations and
   responsible vendor training providers, every status. Agent, agent-in-charge and principal
   officer registrations belong to individual people and are not fetched. A license with
   several discipline actions comes as several rows; they are joined into one.
2. IDFPR's Combined License List (PDF): the active adult-use dispensing organization licenses
   with the license holder, dispensary name, street address, phone and credential numbers,
   and the original-lottery and Social Equity Criteria Lottery (SECL) conditional licenses,
   which the open data does not carry. The PDF marks some facts only by formatting, read here
   from the page itself: a blue row serves medical patients, a bold row was awarded in a
   social equity lottery, and a struck-through conditional license was rescinded.

A PDF row and an open-data row are the same license when their credential numbers match
(284.000002-AUDO = 284000002-AUDO; 280.000011-DISP = DISP000011). The open data is IDFPR's
record of each license (status, dates, discipline); the PDF adds where the dispensary is.
The fetch log's sha256 is of the joined copy; both files stay at their URLs.
"""
import io
import json
import re
from datetime import datetime

BLUE = (0.0, 0.439, 0.753)  # the PDF's highlight for dispensaries that serve medical patients
LIST_AUDO = 'Active Adult Use Dispensing Organization Licenses'
LIST_ORIGINAL = 'Original Lottery Conditional License List'
LIST_SECL = 'SECL Conditional License List'
OPEN_DATA = 'IDFPR Professional Licensing open data'
PDF_LIST = 'IDFPR Combined License List'
PHONE = re.compile(r'\(?\d{3}\)?[\s.-]*\d{3}[\s.-]*\d{4}')
STATE = r'(?:Illinois|IL|Il)\b\.?'
SUFFIX = r'\b(?:st|street|ave|avenue|rd|road|dr|drive|blvd|boulevard|ln|lane|ct|court|hwy|highway|pkwy|way|pl|place)\.?$'


# --- the open data ----------------------------------------------------------------------------

def open_data(spec, get):
    rows, offset, limit = [], 0, int(spec.get('page_size', 5000))
    while True:
        body, _ = get(spec['url'], {'$where': spec['where'], '$order': 'license_number', '$limit': limit, '$offset': offset})
        page = json.loads(body)
        rows.extend(page)
        if len(page) < limit:
            return rows
        offset += limit


def by_license(rows):
    """Rows of one license (one per discipline action) -> one row, actions joined with ' | '."""
    out = {}
    for r in rows:
        num = (r.get('license_number') or '').strip()
        if num:
            out.setdefault(num, []).append(r)
    joined = {}
    for num, group in out.items():
        base = dict(group[0])
        for k in ('case_number', 'action', 'discipline_start_date', 'discipline_end_date', 'discipline_reason'):
            vals = []
            for r in group:
                v = (r.get(k) or '').strip()
                if v and v not in vals:
                    vals.append(v)
            base[k] = ' | '.join(vals)
        joined[num] = base
    return joined


# --- the PDF ------------------------------------------------------------------------------------

def _cluster(items, key, tol):
    groups = []
    for it in sorted(items, key=key):
        if groups and key(it) - key(groups[-1][-1]) <= tol:
            groups[-1].append(it)
        else:
            groups.append([it])
    return groups


def _lines(words, tol=2.5):
    return [' '.join(w['text'] for w in sorted(g, key=lambda w: w['x0'])) for g in _cluster(words, lambda w: w['top'], tol)]


def _is_blue(color):
    return isinstance(color, (list, tuple)) and len(color) == 3 and all(abs(a - b) < 0.02 for a, b in zip(color, BLUE))


def _geometry(page, words):
    """Row borders (thin full-width rules), column rules, and strike-through lines."""
    borders, strikes = [], []
    for r in page.rects:
        if r['height'] < 1.6 and r['width'] > 2:
            y = (r['top'] + r['bottom']) / 2
            through = any(w['top'] + 2 < y < w['bottom'] - 2 and r['x0'] < w['x1'] and r['x1'] > w['x0'] for w in words)
            (strikes if through else borders).append(r)
    rows = [sum((r['top'] + r['bottom']) / 2 for r in g) / len(g)
            for g in _cluster(borders, lambda r: (r['top'] + r['bottom']) / 2, 1.5) if sum(r['width'] for r in g) > 200]
    columns = [r for r in page.rects if r['width'] < 1.6 and r['height'] > 2]
    return rows, columns, strikes


def _column_rules(columns, top, bottom):
    xs = [r for r in columns if r['top'] < bottom - 1 and r['bottom'] > top + 1]
    return [sum((r['x0'] + r['x1']) / 2 for r in g) / len(g) for g in _cluster(xs, lambda r: (r['x0'] + r['x1']) / 2, 3)]


def _cells(words, xs):
    out = [[] for _ in range(max(len(xs) - 1, 0))]
    for w in words:
        cx = (w['x0'] + w['x1']) / 2
        for i in range(len(xs) - 1):
            if xs[i] <= cx < xs[i + 1]:
                out[i].append(w)
                break
    return out


HEADERS = [  # header words -> column name, first match wins
    ('15-36', '15-36 License Issued'), ('holder', 'License Holder'), ('dispensary name', 'Dispensary Name'),
    ('address', 'Address & Phone Number'), ('credential', 'Credential Number(s)'), ('entity', 'Entity Name'),
    ('expiration', 'Conditional License Expiration Date'), ('variance', 'Variance Granted?'),
    ('found a location', 'Found a Location'), ('issuance', 'Issuance Date'), ('number', 'Conditional License Number'),
]


def _header_names(texts):
    names = []
    for t in texts:
        low = t.lower()
        names.append(next((n for k, n in HEADERS if k in low), None))
    return names


def read_pdf(body):
    import pdfplumber
    meta, audo, conditional = {}, [], []
    section = region = header = None
    with pdfplumber.open(io.BytesIO(body)) as pdf:
        for pno, page in enumerate(pdf.pages, 1):
            words = page.extract_words(extra_attrs=['fontname'])
            for ln in _lines(words):
                if ln in (LIST_AUDO, LIST_ORIGINAL, LIST_SECL):
                    section, header, region = ln, None, None
                m = re.match(r'Updated:\s+([A-Z][a-z]+ \d{1,2}, \d{4})$', ln)
                if m and 'updated' not in meta:
                    meta['updated'] = m.group(1)
                m = re.search(r'Total Number of Active Adult Use Dispensing Organization Licenses:\s*(\d+)', ln)
                if m:
                    meta['audo_total'] = int(m.group(1))
            if section is None:
                continue
            rows, columns, strikes = _geometry(page, words)
            titles = [(min(w['top'] for w in g), ' '.join(w['text'] for w in sorted(g, key=lambda w: w['x0'])))
                      for g in _cluster(words, lambda w: w['top'], 2.5)]
            titles = [(t, s) for t, s in titles if s.startswith('BLS REGION #') and '..' not in s]
            for top, bottom in zip(rows, rows[1:]):
                band = [w for w in words if top < (w['top'] + w['bottom']) / 2 < bottom]
                if not band:
                    continue
                xs = _column_rules(columns, top, bottom)
                cells = _cells(band, xs)
                lines = [_lines(c) for c in cells]
                texts = [' '.join(c) for c in lines]
                for t_top, title in titles:
                    if t_top < top:
                        region = title
                if not any(texts):
                    continue  # ruled text outside the table (titles, notes)
                if re.search(r'License Holder|ENTITY NAME', ' '.join(texts), re.I):
                    header = _header_names(texts)
                    continue
                if header is None:
                    continue  # above the first table header of a list
                if len(header) != len(texts):
                    raise RuntimeError(f'IDFPR combined list page {pno}: a table row without a matching header {texts}')
                row = dict(zip(header, lines))
                if section == LIST_AUDO:
                    if not re.search(r'-AUDO', ' '.join(row.get('Credential Number(s)', []))):
                        raise RuntimeError(f'IDFPR combined list page {pno}: row without an AUDO credential {texts}')
                    left = xs[2] if len(xs) > 2 else page.width
                    chars = [c for c in page.chars if top < (c['top'] + c['bottom']) / 2 < bottom and c['x1'] <= left and c['text'].strip()]
                    row['_bold'] = sum('Bold' in c['fontname'] for c in chars) > len(chars) / 2
                    row['_blue'] = any(_is_blue(r.get('non_stroking_color')) and r['height'] > 3 and
                                       min(r['bottom'], bottom) - max(r['top'], top) > 0.5 * (bottom - top) for r in page.rects)
                    audo.append(row)
                else:
                    if not ' '.join(row.get('Conditional License Number', [])).startswith('284.'):
                        continue  # a numbered blank row: that conditional license has not been issued
                    row['_list'] = section
                    row['_region'] = region
                    row['_struck'] = any(top < (r['top'] + r['bottom']) / 2 < bottom for r in strikes)
                    conditional.append(row)
    if meta.get('audo_total') != len(audo):
        raise RuntimeError(f'IDFPR combined list: read {len(audo)} active licenses but the list says {meta.get("audo_total")}')
    if not any(r['_list'] == LIST_ORIGINAL for r in conditional) or not any(r['_list'] == LIST_SECL for r in conditional):
        raise RuntimeError('IDFPR combined list: a conditional license list is missing (the PDF may have changed)')
    return meta, audo, conditional


def parse_address(lines):
    """['1325 Armour Boulevard', 'Mundelein, Illinois 60060', '(847) 616-8966'] -> parts."""
    phone = None
    rest = []
    for ln in lines:
        m = PHONE.fullmatch(ln.strip())
        if m and phone is None:
            phone = ln.strip()
        else:
            rest.append(ln)
    at = next((i for i in range(1, len(rest)) if re.search(r',\s*(?:%s|\d{5})|\b%s\s*\d{4,5}' % (STATE, STATE), rest[i])), None)
    if at is None:
        return {'phone': phone, 'raw': True}
    street = ' '.join(rest[:at]).strip(' ,')
    tail = ' '.join(rest[at:])
    m = re.match(r'^(?P<city>[^,]+?),?\s*(?:%s)?[\s,.]*(?:(?P<zip>\d{5})(?:\s*-\s*(?P<plus4>\d{4}))?|(?P<bad>\d{1,4}))?[\s-]*$'
                 % STATE, tail)
    if not m:
        return {'street': street or None, 'phone': phone, 'raw': True}
    city = m.group('city').strip()  # a ZIP misprinted short (e.g. "6055") is left out, not padded
    glued = re.match(r'^(Street|Avenue|Road|Drive|Boulevard|Lane|Court|St\.|Ave\.|Rd\.|Dr\.|Blvd\.)([A-Z].*)$', city)
    if glued and not re.search(SUFFIX, street, re.I):  # "201 E. Main" / "StreetCarbondale, Il. 62901": a missing space
        street, city = f'{street} {glued.group(1)}', glued.group(2)
    z = m.group('zip')
    if z and m.group('plus4'):
        z = f'{z}-{m.group("plus4")}'
    return {'street': street or None, 'city': city or None, 'state': 'IL', 'zip': z, 'phone': phone,
            'raw': not (street and city and z)}


# --- joining ------------------------------------------------------------------------------------

def _key(number):
    n = (number or '').strip().upper()
    m = re.fullmatch(r'284\.?(\d+)-AUDO', n)
    if m:
        return ('AUDO', int(m.group(1)))
    m = re.fullmatch(r'(?:280\.(\d+)-DISP|DISP(\d+))', n)
    if m:
        return ('DISP', int(m.group(1) or m.group(2)))
    return None


def _same(a, b):
    return re.sub(r'[^a-z0-9]', '', (a or '').lower()) == re.sub(r'[^a-z0-9]', '', (b or '').lower())


def _text(lines):
    return ' '.join(lines or []).strip() or None


def _put(row, key, value):
    if value not in (None, ''):
        row[key] = value


def open_data_row(r):
    row = {}
    _put(row, 'License Number', r.get('license_number'))
    _put(row, 'License Type', r.get('description'))
    _put(row, 'License Group', r.get('license_type'))
    _put(row, 'License Status', r.get('license_status'))
    _put(row, 'Name', r.get('business_name'))
    _put(row, 'DBA', r.get('businessdba'))
    _put(row, 'City', r.get('city'))
    _put(row, 'State', r.get('state'))
    _put(row, 'ZIP', r.get('zip'))
    _put(row, 'County', r.get('county'))
    _put(row, 'Issued', r.get('original_issue_date'))
    _put(row, 'Effective Date', r.get('effective_date'))
    _put(row, 'Expires', r.get('expiration_date'))
    _put(row, 'Last Modified Date', r.get('lastmodifieddate'))
    _put(row, 'Ever Disciplined', r.get('ever_disciplined'))
    for k, name in (('case_number', 'Discipline Case Number'), ('action', 'Discipline Action'),
                    ('discipline_start_date', 'Discipline Start Date'), ('discipline_end_date', 'Discipline End Date'),
                    ('discipline_reason', 'Discipline Reason')):
        _put(row, name, (r.get(k) or '').strip())
    # Individual people's name parts: blank on business registrations; private if ever filled.
    for k, name in (('title', 'Name Title'), ('prefix', 'Name Prefix'), ('first_name', 'First Name'),
                    ('middle', 'Middle Name'), ('last_name', 'Last Name'), ('suffix', 'Name Suffix')):
        _put(row, name, (r.get(k) or '').strip())
    row['Listed On'] = OPEN_DATA
    return row


def add_pdf(row, p, medical=False):
    """Lay a PDF active-license row over an open-data row (or an empty row)."""
    addr = parse_address(p.get('Address & Phone Number', []))
    if row.get('List') == LIST_AUDO:
        return row  # already laid over by another row of the list; the first one stands
    name = _text(p.get('Dispensary Name'))
    if row.get('Name') and name and not _same(row['Name'], name):
        row['Business Name'] = row['Name']
    _put(row, 'Name', name)
    _put(row, 'License Holder', _text(p.get('License Holder')))
    if addr.get('street'):
        record = {k: row.pop(k, None) for k in ('City', 'State', 'ZIP', 'County')}
        row['Street'] = addr['street']
        _put(row, 'City', addr.get('city'))
        _put(row, 'State', addr.get('state'))
        _put(row, 'ZIP', addr.get('zip'))
        if record['County'] and record['ZIP'] and addr.get('zip') and record['ZIP'][:5] == addr['zip'][:5]:
            row['County'] = record['County']
        for k, v in record.items():  # IDFPR's address of record, kept where it differs
            same = v[:5] == (row.get('ZIP') or '')[:5] if (v and k == 'ZIP') else _same(v, row.get(k))
            if v and not same:
                row[f'License Record {k}'] = v
    _put(row, 'Phone', addr.get('phone'))
    if addr.get('raw'):
        row['Address As Listed'] = _text(p.get('Address & Phone Number'))
    issued = _text(p.get('Issuance Date'))
    if medical:  # the list's date is the adult-use license's, not the medical registration's
        _put(row, 'Adult Use License Issuance Date (combined list)', issued)
    elif not row.get('Issued'):
        _put(row, 'Issued', issued)
    elif issued and issued != row['Issued']:
        row['Issuance Date (combined list)'] = issued
    row['Credential Number(s)'] = ' '.join(p.get('Credential Number(s)', []))
    row['Serves Medical Patients'] = 'Yes' if p['_blue'] else 'No'
    row['Social Equity Lottery Award'] = 'Yes' if p['_bold'] else 'No'
    row['List'] = LIST_AUDO
    row['Listed On'] = f'{row["Listed On"]}; {PDF_LIST}' if row.get('Listed On') else PDF_LIST
    return row


def conditional_row(p, updated):
    row = {}
    entity = re.sub(r'^\d+\.\s*', '', _text(p.get('Entity Name')) or '')  # SECL tables number their rows
    _put(row, 'License Number', _text(p.get('Conditional License Number')))
    row['License Type'] = 'Conditional Adult Use Dispensing Organization License'
    _put(row, 'Name', entity)
    _put(row, 'License Holder', entity)
    _put(row, 'Issued', _text(p.get('Issuance Date')))
    expires = _text(p.get('Conditional License Expiration Date'))
    _put(row, 'Expires', expires)
    issued_1536 = _text(p.get('15-36 License Issued'))
    if p['_struck']:
        status = 'Rescinded'
    elif (issued_1536 or '').lower() == 'yes':
        status = 'Conditional; 15-36 license issued'
    else:
        status = 'Conditional'
        try:
            if updated and expires and datetime.strptime(expires, '%m/%d/%Y') < datetime.strptime(updated, '%B %d, %Y'):
                status = 'Conditional (expiration date on the list has passed)'
        except ValueError:
            pass
    row['License Status'] = status
    _put(row, 'Found a Location', _text(p.get('Found a Location')))
    _put(row, 'Variance Granted?', _text(p.get('Variance Granted?')))
    _put(row, '15-36 License Issued', issued_1536)
    if p['_struck']:
        row['Rescinded (struck through on the list)'] = 'Yes'
    row['List'] = p['_list']
    _put(row, 'BLS Region', p.get('_region'))
    row['Listed On'] = PDF_LIST
    return row


def fetch(spec, get):
    records = by_license(open_data(spec, get))
    body, _ = get(spec['pdf_url'], timeout=180)
    if not body.startswith(b'%PDF'):
        raise RuntimeError('expected the IDFPR combined license list PDF but got something else')
    meta, audo, conditional = read_pdf(body)
    rows = {num: open_data_row(r) for num, r in records.items()}
    keyed = {}
    for num in rows:
        k = _key(num)
        if k:
            keyed[k] = num
    for p in audo:
        creds = re.findall(r'\d{3}\.\d+-[A-Z]+', ' '.join(p.get('Credential Number(s)', [])))
        for cred in creds:
            k = _key(cred)
            if k and k[0] == 'DISP' and k in keyed:  # the medical registration at the same dispensary
                add_pdf(rows[keyed[k]], p, medical=True)
        audo_creds = [c for c in creds if c.endswith('-AUDO')]
        k = _key(audo_creds[0]) if audo_creds else None
        if k in keyed:
            add_pdf(rows[keyed[k]], p)
        else:
            row = {'License Number': audo_creds[0] if audo_creds else ' '.join(p.get('Credential Number(s)', [])),
                   'License Type': 'Adult Use Dispensing Organization License',
                   'License Status': 'Active (on IDFPR\'s combined license list)'}
            rows[row['License Number']] = add_pdf(row, p)
    for p in conditional:
        row = conditional_row(p, meta.get('updated'))
        num = row['License Number']
        if num in rows:
            raise RuntimeError(f'IDFPR combined list: conditional license {num} is listed twice')
        rows[num] = row
    for row in rows.values():
        if PDF_LIST in row.get('Listed On', ''):
            row['Combined List Updated'] = meta.get('updated')
    out = [rows[k] for k in sorted(rows)]
    return json.dumps(out, ensure_ascii=False, indent=0).encode('utf-8'), 'json'

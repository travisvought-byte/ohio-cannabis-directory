"""Oklahoma Medical Marijuana Authority (OMMA): the Registered Physicians list (PDF).

OMMA's Physicians page links a PDF of physicians registered with OMMA under SB 1066 (2025) who
authorized OMMA to share their information publicly. The PDF is a printed spreadsheet with ruled
cells, so pdfplumber reads its table directly. The header row (First Name, Last Name, Type,
Practice, Address, Phone Number) is printed on the first page only; later pages carry the same six
columns. A row that does not have six cells, or lacks a name or an address, fails the fetch rather
than shift a physician's details into the wrong column.

fetch.url is the Physicians page and the first link matching fetch.link_pattern is followed, so a
renamed file is still found. Returns JSON rows (fetch.ext "json"), each with the columns as printed
plus "Physician" (first name, then last name): the record's name. The list is published by the
state for patients, so the practitioner's name is public by purpose.
"""
import io
import json
import re
import urllib.parse

HEADER = ['First Name', 'Last Name', 'Type', 'Practice', 'Address', 'Phone Number']


def _clean(cell):
    return ' '.join((cell or '').split())


def parse(pdf_bytes):
    import pdfplumber
    rows = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            for table in page.extract_tables():
                for cells in table:
                    if [_clean(c) for c in cells] == HEADER:
                        continue
                    if all(not _clean(c) for c in cells):
                        continue
                    if len(cells) != len(HEADER):
                        raise RuntimeError(f'registered physician list: a row has {len(cells)} cells, not {len(HEADER)}: {cells!r}')
                    row = {h: (c.strip() if c else '') for h, c in zip(HEADER, cells)}
                    if not (_clean(row['First Name']) or _clean(row['Last Name'])) or not _clean(row['Address']):
                        raise RuntimeError(f'registered physician list: a row has no name or no address: {cells!r}')
                    row['Physician'] = ' '.join(p for p in (_clean(row['First Name']), _clean(row['Last Name'])) if p)
                    rows.append(row)
    if not rows:
        raise RuntimeError('registered physician list: no rows read (the PDF layout may have changed)')
    return rows


def fetch(spec, get):
    page, _ = get(spec['url'])
    pattern = re.compile(spec['link_pattern'], re.I)
    for href in re.findall(r'href=["\']([^"\']+)["\']', page.decode('utf-8', 'ignore'), re.I):
        if pattern.search(href):
            pdf_url = urllib.parse.urljoin(spec['url'], href.replace('&amp;', '&'))
            break
    else:
        raise RuntimeError(f'no link matching {spec["link_pattern"]!r} on {spec["url"]}')
    body, _ = get(pdf_url, timeout=180)
    if not body.startswith(b'%PDF'):
        raise RuntimeError(f'expected a PDF at {pdf_url}')
    return json.dumps(parse(body)).encode('utf-8'), 'json'

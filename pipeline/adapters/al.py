"""Alabama Medical Cannabis Commission (AMCC) lists. fetch.kind picks the reader; each reader uses
the get() it is given, reads only public files on amcc.alabama.gov, and returns the rows as JSON
(one object per row, AMCC's column names). The PDFs' file names carry a date or an upload month,
so fetch.url is the AMCC page that links them and the first link matching fetch.link_pattern is
followed.

  licenses    "License Status Summary" (PDF, linked from the Cannabis Businesses page): every
              license AMCC has issued, one row per license. The summary gives no premises
              addresses. The Patients page's "Dispensary Opening Announcements" (fetch.sites_url)
              give each open dispensing site's street address, opening date and hours under the
              dispensary's trade name; a dispensary license whose DBA or licensee name is that
              trade name gets one row per announced site. A site whose name matches no single
              dispensary license, or an announcement that does not read as name, street,
              "City, AL ZIP", fails the fetch rather than guess.
  physicians  "AMCC Registered Certifying Physicians" (PDF, linked from the Patients page). The
              header prints as one cell, so the column names are checked against the printed text.
              A physician listed at two offices (address, city and county cells with two lines
              each) becomes one row per office.
"""
import html
import io
import json
import re
from datetime import datetime
import urllib.parse

LICENSE_HEADER = ('License Number', 'Licensee Name', 'DBA Name', 'License Type', 'License First Issued',
                  'License Expiration', 'License Status', 'Website', 'Email')
PHYSICIAN_HEADER = ('Physician Name', 'Specialty (Type of Practice)', 'Primary Office Address', 'City', 'County', 'Phone',
                    'Registration Expiration Date')
PHYSICIAN_SPLIT = ('Primary Office Address', 'City', 'County')


def fetch(spec, get):
    kind = spec['kind']
    if kind == 'licenses':
        rows = licenses(_pdf(get, spec), get(spec['sites_url'])[0].decode('utf-8', 'replace'))
    elif kind == 'physicians':
        rows = physicians(_pdf(get, spec))
    else:
        raise ValueError(f'unknown Alabama list kind {kind!r}')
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


def _cell(value):
    return re.sub(r'\s+', ' ', value or '').strip()


def _tables(pdf):
    with pdf:
        return [row for page in pdf.pages for table in page.extract_tables() for row in table]


def _key(text):
    return re.sub(r'[^a-z0-9]', '', html.unescape(text).replace('’', "'").lower())


def licenses(pdf, sites_html):
    rows, header = [], None
    for raw in _tables(pdf):
        cells = [_cell(c) for c in raw]
        if tuple(cells) == LICENSE_HEADER:
            header = LICENSE_HEADER
            continue
        if header is None or not any(cells):
            continue
        if len(cells) != len(header):
            raise RuntimeError(f'License Status Summary row has {len(cells)} cells, expected {len(header)}: {cells}')
        rows.append({h: c for h, c in zip(header, cells) if c})
    if header is None:
        raise RuntimeError('License Status Summary header not found (the PDF may have changed shape)')
    out = []
    sites = dispensing_sites(sites_html)
    for site in sites:
        matches = [r for r in rows if re.search(r'dispens', r.get('License Type', ''), re.I)
                   and _key(site['name']) in {_key(r.get('DBA Name', '')), _key(r.get('Licensee Name', ''))}]
        if len(matches) != 1:
            raise RuntimeError(f'dispensing site {site["name"]!r} matches {len(matches)} dispensary licenses on the '
                               'License Status Summary; a person should check the announcement')
        site['license'] = matches[0]['License Number']
    for r in rows:
        mine = [s for s in sites if s['license'] == r.get('License Number')]
        if not mine:
            out.append(r)
        for s in mine:
            row = dict(r)
            row.update(s['columns'])
            if s.get('website') and _key(s['website']) != _key(r.get('Website', '')):
                row['Dispensing Site Website'] = s['website']
            out.append(row)
    return out


def dispensing_sites(page):
    """The Patients page's dispensary opening announcements: one <p> per site, lines split by <br>."""
    start = page.find('Dispensary Opening Announcements')
    if start < 0:
        raise RuntimeError('no "Dispensary Opening Announcements" section on the Patients page')
    sites = []
    for block in re.findall(r'<p\b[^>]*>(.*?)</p>', page[start:], re.S | re.I):
        lines = [html.unescape(re.sub(r'<[^>]+>', '', part)).strip()
                 for part in re.split(r'<br\s*/?>', block, flags=re.I)]
        lines = [re.sub(r'\s+', ' ', l) for l in lines if l.strip()]
        if not lines or not re.match(r'OPENING\b', lines[0], re.I):
            if sites and re.search(r'registration', ' '.join(lines), re.I):
                break  # past the announcements
            continue
        labelled = {m.group(1).lower(): m.group(2).strip() for l in lines[1:]
                    for m in [re.match(r'(Hours|Website|Contact):\s*(.*)$', l, re.I)] if m}
        plain = [l for l in lines[1:] if not re.match(r'(Hours|Website|Contact):', l, re.I)]
        m_city = re.fullmatch(r'(.+?),\s*(AL)\s+(\d{5})(?:-\d{4})?', plain[2]) if len(plain) == 3 else None
        when = re.fullmatch(r'OPENING\s+([A-Za-z]+ \d{1,2}, \d{4})', lines[0], re.I)
        if not (m_city and when and re.match(r'\d', plain[1])):
            raise RuntimeError(f'dispensary announcement does not read as name, street, "City, AL ZIP": {lines}')
        opened = datetime.strptime(when.group(1).title(), '%B %d, %Y').date().isoformat()
        columns = {'Dispensing Site Name': plain[0], 'Dispensing Site Street': plain[1],
                   'Dispensing Site City': m_city.group(1), 'Dispensing Site State': m_city.group(2),
                   'Dispensing Site ZIP': m_city.group(3), 'Dispensing Site Opening': opened}
        if labelled.get('hours'):
            columns['Dispensing Site Hours'] = labelled['hours']
        if labelled.get('contact'):
            columns['Dispensing Site Email'] = labelled['contact']
        sites.append({'name': plain[0], 'website': labelled.get('website'), 'columns': columns})
    if not sites:
        raise RuntimeError('no dispensary opening announcements read from the Patients page')
    return sites


def physicians(pdf):
    rows, seen_header = [], False
    for raw in _tables(pdf):
        if not raw or all(c in (None, '') for c in raw):
            continue
        first = _cell(raw[0])
        if first == ' '.join(PHYSICIAN_HEADER) and all(c in (None, '') for c in raw[1:]):
            seen_header = True
            continue
        if not seen_header:
            continue
        if len(raw) != len(PHYSICIAN_HEADER):
            raise RuntimeError(f'certifying physician row has {len(raw)} cells, expected {len(PHYSICIAN_HEADER)}: {raw}')
        cells = dict(zip(PHYSICIAN_HEADER, raw))
        parts = {h: [p.strip() for p in (cells[h] or '').split('\n') if p.strip()] for h in PHYSICIAN_SPLIT}
        offices = len(parts['Primary Office Address'])
        if offices > 1 and any(len(parts[h]) != offices for h in PHYSICIAN_SPLIT):
            raise RuntimeError(f'certifying physician offices do not line up: {raw}')
        base = {h: _cell(cells[h]) for h in PHYSICIAN_HEADER if h not in PHYSICIAN_SPLIT and _cell(cells[h])}
        for i in range(max(offices, 1)):
            row = dict(base)
            for h in PHYSICIAN_SPLIT:
                if offices > 1:
                    row[h] = parts[h][i]
                elif _cell(cells[h]):
                    row[h] = _cell(cells[h])
            rows.append(row)
    if not seen_header:
        raise RuntimeError('certifying physician header not found (the PDF may have changed shape)')
    return rows

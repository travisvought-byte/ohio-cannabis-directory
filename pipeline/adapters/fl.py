"""Florida Office of Medical Marijuana Use: the weekly qualified physician list (PDF).

The list is a printed spreadsheet with no table rules, so pdfplumber cannot find its table. Each
page is read by the column positions of its own header row. The spreadsheet is printed in two
halves: first every row's name, license, date, address and phone, then every row's name and
specialties. The halves are joined row by row only when every row's names agree (a name cut short
in one half counts as agreeing, and the fuller print is kept); otherwise the fetch fails rather
than attach specialties to the wrong physician.

The PDF's file name changes each week (QP_List/<MMDDYY>.pdf), so fetch.url is the landing page and
the first link matching fetch.link_pattern is followed. Returns JSON rows (fetch.ext "json"), each
with the columns as printed plus "Physician" (first name, then last name).
"""
import io
import json
import re
import urllib.parse

MAIN_HEADER = ('Last Name', 'First Name', 'Licence', 'Date', 'Address', 'City', 'State', 'Zip', 'County',
               'Phone Number')
SPECIALTY_HEADER = ('Last Name', 'First Name', 'Specialties')


def _lines(page):
    """Characters grouped into printed lines, top to bottom, each line sorted left to right.

    Characters, not words: a name too long for its cell is cut off in print and runs straight
    into the next column with no space, so only each character's position says which column it
    belongs to.
    """
    rows = {}
    for c in page.chars:
        if c['text'].strip():
            rows.setdefault(round(c['top']), []).append(c)
    merged = []
    for top in sorted(rows):
        if merged and top - merged[-1][0] <= 2:
            merged[-1][1].extend(rows[top])
        else:
            merged.append([top, list(rows[top])])
    return [sorted(cs, key=lambda c: c['x0']) for _, cs in merged]


def _words(chars):
    """[(text, x0)]: a gap wider than a letter gap starts a new word."""
    words = []
    for c in chars:
        if words and c['x0'] - words[-1][2] < 1.5:
            words[-1][0] += c['text']
            words[-1][2] = c['x1']
        else:
            words.append([c['text'], c['x0'], c['x1']])
    return [(w[0], w[1]) for w in words]


def _header_starts(line, header):
    """x position where each header label starts, or None if the line is not this header."""
    words = _words(line)
    if ' '.join(w[0] for w in words) != ' '.join(header):
        return None
    starts, i = [], 0
    for label in header:
        starts.append(words[i][1])
        i += len(label.split())
    return starts


def _cells(line, header, starts):
    cells = [[] for _ in header]
    for c in line:
        cells[max([i for i, x in enumerate(starts) if c['x0'] >= x - 0.5] or [0])].append(c)
    return {h: ' '.join(w[0] for w in _words(cs)) for h, cs in zip(header, cells) if cs}


def _same_name(a, b):
    """Equal, or one cut short in print (a prefix of the other)."""
    a, b = a or '', b or ''
    return a.startswith(b) or b.startswith(a)


def parse(pdf_bytes):
    import pdfplumber
    main, specialties, listed = [], [], None
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            header = starts = None
            for line in _lines(page):
                text = ' '.join(w[0] for w in _words(line))
                m = re.search(r'([\d,]+) Physicians listed', text)
                if m:
                    listed = int(m.group(1).replace(',', ''))
                if header is None:
                    for h in (MAIN_HEADER, SPECIALTY_HEADER):
                        s = _header_starts(line, h)
                        if s:
                            header, starts = h, s
                    continue
                row = _cells(line, header, starts)
                target = main if header is MAIN_HEADER else specialties
                if 'Last Name' not in row and target:  # a cell that wrapped onto a second line
                    for k, v in row.items():
                        target[-1][k] = (target[-1].get(k, '') + ' ' + v).strip()
                    continue
                target.append(row)
    if listed is not None and len(main) != listed:
        raise RuntimeError(f'qualified physician list says {listed} physicians but {len(main)} rows were read')
    if len(specialties) != len(main) or not all(
            _same_name(a.get(k), b.get(k)) for a, b in zip(main, specialties) for k in ('Last Name', 'First Name')):
        raise RuntimeError('the two halves of the qualified physician list do not line up row by row')
    for row, spec in zip(main, specialties):
        for k in ('Last Name', 'First Name'):  # keep the fuller print of a name cut short in one half
            if len(spec.get(k) or '') > len(row.get(k) or ''):
                row[k] = spec[k]
        if spec.get('Specialties'):
            # Several specialties share one cell ("IM - GERIATRIC MEDICINE IM - INTERNAL MEDICINE");
            # a "; " goes before each coded one so they read apart. The words are unchanged.
            row['Specialties'] = re.sub(r'\s+(?=[A-Z]{1,4} - )', '; ', spec['Specialties'])
        # The practitioner's name, as the list prints it, for the record's name (a state list
        # published for patients, so the name is public by purpose).
        row['Physician'] = ' '.join(p for p in (row.get('First Name'), row.get('Last Name')) if p)
    return main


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

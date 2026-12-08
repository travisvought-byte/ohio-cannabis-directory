"""District of Columbia Alcoholic Beverage and Cannabis Administration (ABCA) lists that need code.

  practitioners  "Medical Cannabis Registered Practitioners" (PDF, linked from ABCA's publication page). The
                 file name carries the roster's month, so fetch.url is the publication page and the first link
                 matching fetch.link_pattern is followed; the month in the file name is added to each row as
                 'Roster'. The PDF is a printed spreadsheet without cell borders, so no table can be found by
                 lines: the column edges are read from the header on the first page (every page prints the same
                 column widths) and each character goes to the column its left edge falls in. Cells are
                 bottom-aligned, so each row ends on the line that carries the last name, and lines above it
                 (wrapped practice names and addresses) belong to that row. A header that does not read as
                 expected, or text below a page's last row, fails the fetch rather than guess. Text the PDF
                 prints cut off at a column edge is kept as printed. First and last name are joined into
                 'Practitioner' (the list is published for patients, so names are public by purpose).
"""
import io
import json
import re
import urllib.parse

# Words on the header's bottom line, and the ones that start a column.
HEADER_LINE = ('Last', 'Name', 'First', 'Name', 'Number', 'Provider', 'Type', 'Practice', 'Name', 'Practice', 'Address',
               'Suite', 'Practice', 'City', 'ST', 'Postal', 'Practice', 'Phone')
COLUMN_STARTS = (0, 2, 4, 5, 7, 9, 11, 12, 14, 15, 16)
COLUMNS = ('Last Name', 'First Name', 'DC Medical License Number', 'Provider Type', 'Practice Name', 'Practice Address',
           'Practice Suite', 'Practice City', 'Practice ST', 'Practice Postal', 'Practice Phone')
SLACK = 2.0  # points a character may sit left of its column's header edge


def fetch(spec, get):
    if spec['kind'] != 'practitioners':
        raise ValueError(f'unknown District of Columbia list kind {spec["kind"]!r}')
    url = _link(get, spec)
    body, _ = get(url, timeout=120)
    if not body.startswith(b'%PDF'):
        raise RuntimeError(f'expected a PDF at {url} but got something else (the page may have changed)')
    m = re.search(r'([A-Z][a-z]+)[\s_-]+(\d{4})(?:_\d+)?\.pdf$', urllib.parse.unquote(url))
    roster = f'{m.group(1)} {m.group(2)}' if m else ''
    import pdfplumber
    with pdfplumber.open(io.BytesIO(body)) as pdf:
        rows = practitioners(pdf, roster)
    if not rows:
        raise RuntimeError('no rows read from the practitioner roster (the file may have changed shape)')
    return json.dumps(rows, ensure_ascii=False, indent=0).encode('utf-8'), 'json'


def _link(get, spec):
    page, _ = get(spec['url'])
    pattern = re.compile(spec['link_pattern'], re.I)
    for href in re.findall(r'href=["\']([^"\']+)["\']', page.decode('utf-8', 'ignore'), re.I):
        if pattern.search(href):
            return urllib.parse.urljoin(spec['url'], href.replace('&amp;', '&'))
    raise RuntimeError(f'no link matching {spec["link_pattern"]!r} on {spec["url"]}')


def _lines(chars):
    """Characters -> lines (lists of characters), top to bottom."""
    lines = []
    for c in sorted(chars, key=lambda c: (c['top'], c['x0'])):
        if lines and abs(c['top'] - lines[-1][0]) < 2:
            lines[-1][1].append(c)
        else:
            lines.append([c['top'], [c]])
    return lines


def _words(chars):
    """One line's characters -> [(x0, word)]."""
    out, cur, x0, prev = [], '', None, None
    for c in sorted(chars, key=lambda c: c['x0']):
        gap = prev is not None and c['x0'] - prev['x1'] > 1.0
        if c['text'].isspace() or gap:
            if cur:
                out.append((x0, cur))
            cur, x0 = '', None
            if c['text'].isspace():
                prev = c
                continue
        if not cur:
            x0 = c['x0']
        cur += c['text']
        prev = c
    if cur:
        out.append((x0, cur))
    return out


def _header(page):
    """The column edges, and the top of the header's last line."""
    for top, chars in _lines(page.chars):
        words = _words(chars)
        if tuple(w for _, w in words) == HEADER_LINE:
            return [words[i][0] for i in COLUMN_STARTS], top
    raise RuntimeError('the practitioner roster header does not read as expected (the file may have changed shape)')


def _cells(chars, starts):
    """One line's characters -> {column index: text}."""
    by_col = {}
    for c in chars:
        col = max((i for i, s in enumerate(starts) if s <= c['x0'] + SLACK), default=None)
        if col is None:
            raise RuntimeError(f'text left of the first column: {c["text"]!r} at {c["x0"]:.1f}')
        by_col.setdefault(col, []).append(c)
    return {col: ' '.join(w for _, w in _words(cs)) for col, cs in by_col.items() if _words(cs)}


def practitioners(pdf, roster):
    starts, header_top = _header(pdf.pages[0])
    # The header's upper lines name the same columns ("DC Medical / License / Number"); check them too.
    head = {}
    for top, chars in _lines(pdf.pages[0].chars):
        if top <= header_top + 1:
            for col, text in _cells(chars, starts).items():
                head[col] = f'{head.get(col, "")} {text}'.strip()
    if tuple(head.get(i, '') for i in range(len(COLUMNS))) != COLUMNS:
        raise RuntimeError(f'unexpected practitioner roster columns: {head}')
    rows = []
    for n, page in enumerate(pdf.pages):
        pending = []
        for top, chars in _lines(page.chars):
            if n == 0 and top <= header_top + 1:
                continue
            cells = _cells(chars, starts)
            if not cells:
                continue
            pending.append(cells)
            if 0 not in cells:
                continue  # a wrapped line above the row's last line
            row = {}
            for line in pending:
                for col, text in line.items():
                    row[col] = f'{row.get(col, "")} {text}'.strip()
            pending = []
            last, first = row.get(0, ''), row.get(1, '')
            out = {'Practitioner': f'{first} {last}'.strip()}
            out.update({COLUMNS[i]: row[i] for i in range(2, len(COLUMNS)) if row.get(i)})
            if roster:
                out['Roster'] = roster
            rows.append(out)
        if pending:
            raise RuntimeError(f'text below the last row on page {n + 1}: {pending}')
    return rows

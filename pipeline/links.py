"""List the data-file links on regulator landing pages, to write a registry entry.

For each page it prints every link whose address or text names a data file (CSV, Excel, PDF,
JSON) or matches --pattern, with the link text. With --headers it also downloads each such
CSV or Excel file and prints its row count and the first row that reads as a header (three or
more filled cells). It prints no other row contents, because Actions logs are public and some
lists name people. Uses pipeline.fetch.get, so the same blocking rules apply: a 403, login wall
or bot check is reported and never worked around.

Run: python -m pipeline.links URL [URL ...] [--pattern REGEX] [--headers]
"""
import argparse
import html as htmllib
import io
import re
import urllib.parse

from pipeline.fetch import Blocked, get

DATA = re.compile(r'\.(csv|xlsx?|pdf|json)(\?|$)|/download|export|format=|docs\.google\.com|drive\.google\.com', re.I)
LINK = re.compile(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', re.I | re.S)


def links(url, pattern):
    body, _ = get(url)
    page = body.decode('utf-8', 'ignore')
    seen = []
    for href, text in LINK.findall(page):
        href = urllib.parse.urljoin(url, htmllib.unescape(href))
        text = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', htmllib.unescape(text))).strip()
        if (DATA.search(href) or (pattern and (pattern.search(href) or pattern.search(text)))) and href not in [s[0] for s in seen]:
            seen.append((href, text[:120]))
    return seen


def header(href):
    import pandas as pd
    body, _ = get(href)
    if re.search(r'\.csv(\?|$)', href, re.I):
        frame = pd.read_csv(io.BytesIO(body), header=None, dtype=str, encoding_errors='ignore', on_bad_lines='skip')
        matrix = frame.values.tolist()
    elif body.startswith(b'PK') or body.startswith(b'\xd0\xcf'):
        sheets = pd.read_excel(io.BytesIO(body), sheet_name=None, header=None, dtype=object)
        out = []
        for name, frame in sheets.items():
            out.append(f'sheet {name!r}: ' + describe(frame.values.tolist()))
        return ' | '.join(out)
    else:
        return f'{len(body)} bytes, not read'
    return describe(matrix)


def describe(matrix):
    for i, row in enumerate(matrix[:30]):
        cells = [str(c).strip() for c in row if str(c).strip() not in ('', 'nan', 'None')]
        if len(cells) >= 3:
            return f'{len(matrix)} rows; header at row {i}: {cells}'
    return f'{len(matrix)} rows; no header found'


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('urls', nargs='+')
    ap.add_argument('--pattern')
    ap.add_argument('--headers', action='store_true')
    args = ap.parse_args(argv)
    pattern = re.compile(args.pattern, re.I) if args.pattern else None
    for url in args.urls:
        print(f'== {url}')
        try:
            found = links(url, pattern)
        except (Blocked, RuntimeError) as err:
            print(f'   cannot read: {err}')
            continue
        for href, text in found:
            print(f'   {text!r} -> {href}')
            if args.headers and re.search(r'\.(csv|xlsx?)(\?|$)', href, re.I):
                try:
                    print(f'      {header(href)}')
                except Exception as err:  # noqa: BLE001
                    print(f'      cannot read file: {err}')
        if not found:
            print('   no data-file links')


if __name__ == '__main__':
    main()

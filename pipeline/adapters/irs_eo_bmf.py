"""IRS Exempt Organizations Business Master File extract, one state file at a time.

The state files run to tens of megabytes; only organizations whose registered name carries a
cannabis word are kept (the same test as the source's "keep" rule), so the cached copy is small.
The fetch log's sha256 is of this filtered copy; the full file stays at fetch.url.
"""
import csv
import io
import re

NAME = re.compile(r'cannabis|marijuana|marihuana|\bnorml\b|\bhemp\b|\bthc\b|\bcbd\b', re.I)


def fetch(spec, get):
    body, _ = get(spec['url'], timeout=180)
    text = body.decode('utf-8-sig', 'replace')
    reader = csv.reader(io.StringIO(text))
    header = next(reader)
    at = header.index('NAME')
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(header)
    for row in reader:
        if len(row) > at and NAME.search(row[at]):
            w.writerow(row)
    return out.getvalue().encode('utf-8'), 'csv'

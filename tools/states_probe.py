"""Temporary: print the layout of New Jersey's vote files (pub.njleg.gov/votes/, robots.txt allows all), to write a
no-key New Jersey roll-call puller. Read-only. Removed after."""
import csv
import io
import re
import urllib.request
import zipfile
from collections import Counter

CANNABIS = re.compile(r'cannabi|marijuana|marihuana|\bhemp\b|tetrahydrocannabinol|\bTHC\b|\bCBD\b|cannabidiol|delta[- ]?[89]', re.I)
for name in ('S2020.zip', 'A2025.zip', 'CS2020-2021.zip'):
    u = 'https://pub.njleg.gov/votes/' + name
    raw = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'the-reefer.com public-record directory'}), timeout=300).read()
    z = zipfile.ZipFile(io.BytesIO(raw))
    print('==', name, len(raw), [(i.filename, i.file_size) for i in z.infolist()])
    for info in z.infolist():
        text = z.read(info).decode('latin-1')
        rows = list(csv.reader(io.StringIO(text)))
        print('  HEADER', rows[0])
        for r in rows[1:4]:
            print('  ROW', r)
        hit = [r for r in rows[1:] if CANNABIS.search(' '.join(r))]
        print('  cannabis rows', len(hit), 'bills', sorted({r[0] for r in hit})[:30])
        for r in hit[:6]:
            print('  HIT', r)
        h = [c.strip().lower() for c in rows[0]]
        for col in ('vote', 'action', 'legislatorvote', 'billaction', 'party', 'currentstatus'):
            if col in h:
                print('  ', col, Counter(r[h.index(col)] for r in rows[1:] if len(r) == len(h)).most_common(15))

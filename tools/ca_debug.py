"""Temporary: show the text of a few real California bill analyses and what the parser finds in them."""
import sys, zipfile, re
sys.path.insert(0, 'main')
from pipeline import positions_ca as ca
from pipeline.votes_common import Fetcher
f = Fetcher(delay=2)
url = 'https://downloads.leginfo.legislature.ca.gov/pubinfo_2025.zip'
rf = ca.FetchRange(f, url)
zf = zipfile.ZipFile(rf)
members = {i.filename.replace('\\', '/').rsplit('/', 1)[-1].upper(): i for i in zf.infolist()}
print('members', len(members), [n for n in list(members)[:5]])
lob = [i for n, i in members.items() if n.endswith('.LOB') and 'ANALYSIS' in n.upper()][:3]
if not lob:
    lob = [i for n, i in members.items() if n.endswith('.LOB')][:3]
dat = members.get(ca.TABLE + '.DAT')
print('table', ca.TABLE, dat and dat.filename, dat and dat.file_size)
with zf.open(dat) as raw:
    head = raw.read(3000)
print('DAT HEAD', repr(head[:1500]))
rf.ahead = 1 << 18
cols = None
for line in head.split(b'\n')[:2]:
    print('fields', len(line.split(b'\t')))
for info in lob:
    data = zf.read(info)
    print('==== DOC', info.filename, info.file_size, repr(data[:200]))
    t = ca.doc_text(data)
    i = re.search(r'(?i)support', t)
    print('TEXT around support:', repr(t[max(0, (i.start() if i else 0) - 300):(i.start() if i else 0) + 1800]))
    print('PARSED', repr(ca.parse_analysis(t))[:800])

"""Temporary: print the shape of a few legislatures' own public data (Arizona, New Jersey, New York Assembly), to
write more no-key roll-call pullers. Read-only; prints status, type and the start of each reply. Removed after."""
import json
import re
import urllib.request

UA = {'User-Agent': 'the-reefer.com public-record directory', 'Accept': 'application/json, text/html, */*'}
URLS = [
    'https://apps.azleg.gov/robots.txt',
    'https://www.azleg.gov/robots.txt',
    'https://apps.azleg.gov/api/Session/',
    'https://apps.azleg.gov/api/Bill/?billNumber=HB2010&sessionId=125&legislativeBody=H',
    'https://apps.azleg.gov/api/Member/?sessionId=125&legislativeBody=H',
    'https://apps.azleg.gov/api/DocType/?billStatusId=0',
    'https://pub.njleg.gov/robots.txt',
    'https://www.njleg.gov/robots.txt',
    'https://pub.njleg.gov/votes/',
    'https://pub.njleg.gov/votes/_READ_ME.txt',
    'https://pub.njleg.gov/votes/2024/',
    'https://pub.njleg.gov/bill_tracking/',
    'https://www.njleg.gov/legislative-downloads?downloadType=Votes',
    'https://nyassembly.gov/robots.txt',
    'https://nyassembly.gov/leg/?default_fld=&bn=S00854&term=2021&Votes=Y',
]
for u in URLS:
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60) as r:
            raw = r.read()
            print(f'== {u} {r.status} {r.headers.get("Content-Type")} {len(raw)} bytes')
            try:
                d = json.loads(raw)
                def shape(x, depth=0):
                    if isinstance(x, dict):
                        return {k: shape(v, depth + 1) if depth < 2 else str(v)[:40] for k, v in list(x.items())[:30]}
                    if isinstance(x, list):
                        return [len(x), shape(x[0], depth + 1) if x else None]
                    return str(x)[:80]
                print(json.dumps(shape(d))[:3000])
            except ValueError:
                t = raw.decode('utf-8', 'replace')
                links = sorted(set(re.findall(r'(?:href|src)="([^"]+)"', t)))
                print(t[:600])
                print('LINKS', [l for l in links if any(k in l.lower() for k in ('vote', 'download', '.zip', '.txt', '.csv', 'api', '.js'))][:60])
                i = t.find('Votes')
                if 'nyassembly' in u and i >= 0:
                    print('VOTES@', re.sub(r'\s+', ' ', t[i:i + 4000]))
    except Exception as e:  # noqa: BLE001
        print(f'== {u} failed: {e}')

"""Temporary: print the shape of the Ohio Legislature's own API (search-prod.lis.state.oh.us), to write an Ohio
roll-call puller. Prints status, type, keys and the start of each reply; removed once the puller exists."""
import json
import urllib.request

BASE = 'https://search-prod.lis.state.oh.us'
URLS = [
    'https://ohiohouse.gov/robots.txt',
    'https://ohiosenate.gov/robots.txt',
]
OLDER = [
    '/api/v2/general_assembly_136/legislation/sb56/05_EN/',
    '/api/v2/general_assembly_136/legislation/sb56/meetings/',
    '/api/v2/general_assembly_136/legislation/sb56/votes',
    '/api/v2/general_assembly_136/chamber_votes/',
    '/api/v2/general_assembly_136/legislators/',
    '/api/v2/general_assembly_135/legislation/',
    '/api/v2/general_assembly_133/legislation/',
]
OLD = [
    '/solarapi/v1/general_assembly_136/',
    '/solarapi/v1/general_assembly_136/bills/sb56/',
    '/solarapi/v1/general_assembly_136/votes/',
    '/solarapi/v1/general_assembly_136/bills/sb56/votes/',
    '/solarapi/v1/general_assembly_136/legislators/',
    '/api/v2/general_assembly_136/legislation/sb56/',
    '/api/v2/general_assembly_136/legislation/sb56/votes/',
    '/api/v2/general_assembly_136/votes/',
    '/api/v2/general_assembly_136/legislation/?search=marijuana',
    '/api/v2/general_assembly_136/members/',
]
for u in URLS:
    try:
        req = urllib.request.Request(u if u.startswith('http') else BASE + u, headers={'User-Agent': 'the-reefer.com public-record directory', 'Accept': 'application/json'})
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            print(f'== {u} {r.status} {r.headers.get("Content-Type")} {len(raw)} bytes')
            try:
                d = json.loads(raw)
                def shape(x, depth=0):
                    if isinstance(x, dict):
                        return {k: shape(v, depth + 1) if depth < 2 else type(v).__name__ for k, v in list(x.items())[:25]}
                    if isinstance(x, list):
                        return [len(x), shape(x[0], depth + 1) if x else None]
                    return str(x)[:80]
                print(json.dumps(shape(d))[:3000])
            except ValueError:
                print(raw[:800].decode('utf-8', 'replace'))
    except Exception as e:  # noqa: BLE001
        print(f'== {u} failed: {e}')


# the public votes page, rendered on the server: print the part around the vote tables
req = urllib.request.Request('https://ohiohouse.gov/legislation/136/sb56/votes', headers={'User-Agent': 'the-reefer.com public-record directory'})
try:
    html = urllib.request.urlopen(req, timeout=60).read().decode('utf-8', 'replace')
    i = html.find('Breakdown')
    print('== votes page', len(html), 'first Yeas at', i)
    print(html[max(0, i - 2500):i + 4000])
except Exception as e:  # noqa: BLE001
    print('== votes page failed', e)

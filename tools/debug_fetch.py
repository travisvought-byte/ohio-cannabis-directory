"""Temporary: print what a few public legislature pages return, to fix pullers. Raw pages stay in the job log only."""
import json, subprocess, sys, tempfile
from pipeline.votes_common import Fetcher

f = Fetcher(delay=2)
for line in open('tools/debug_urls.txt'):
    line = line.strip()
    if not line or line.startswith('#'):
        continue
    parts = line.split(' ', 2)
    method, url, body = (parts + ['', ''])[:3] if parts[0] in ('GET', 'POST') else ('GET', line, '')
    if method not in ('GET', 'POST'):
        method, url, body = 'GET', line, ''
    print(f'\n######## {method} {url} {body}')
    try:
        if method == 'POST':
            raw = f.get(url, data=body.encode(), headers={'Content-Type': 'application/json'}, method='POST')
        else:
            raw = f.get(url)
        if raw[:4] == b'%PDF':
            with tempfile.NamedTemporaryFile(suffix='.pdf') as t:
                t.write(raw); t.flush()
                txt = subprocess.run(['pdftotext', '-layout', t.name, '-'], capture_output=True, text=True).stdout
        else:
            txt = raw.decode('utf-8', 'replace')
        print(f'[{len(raw)} bytes]')
        print(txt[:int(__import__("os").environ.get("HEAD", "9000"))])
        if len(txt) > 12000:
            print("....[cut]....")
            print(txt[-3000:])
    except Exception as e:  # noqa: BLE001
        print('FAILED', e)
        body = getattr(e, 'read', None)
        if body:
            print(body()[:3000].decode('utf-8', 'replace'))

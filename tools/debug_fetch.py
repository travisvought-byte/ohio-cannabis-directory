"""Temporary: print what a few public legislature pages return, to plan pullers. Raw pages stay in the job log only."""
import os, re, subprocess, tempfile
from pipeline.votes_common import Fetcher

f = Fetcher(delay=2)
HEAD = int(os.environ.get('HEAD', '1500'))
for line in open('tools/debug_urls.txt'):
    url = line.strip()
    if not url or url.startswith('#'):
        continue
    data = None
    if url.startswith('POST '):
        _, url, body = url.split(' ', 2)
        data = body.encode()
    print(f'\n######## {url}')
    try:
        raw = f.get(url, data=data, headers={'Content-Type': 'application/json; charset=utf-8'} if data else None)
    except Exception as e:  # noqa: BLE001
        print('FAILED', e); continue
    if raw[:4] == b'%PDF':
        with tempfile.NamedTemporaryFile(suffix='.pdf') as t:
            t.write(raw); t.flush()
            txt = subprocess.run(['pdftotext', '-layout', t.name, '-'], capture_output=True, text=True).stdout
    else:
        txt = raw.decode('cp1252', 'replace') if b'HJ-' in url.encode() else raw.decode('utf-8', 'replace')
    print(f'[{len(raw)} bytes]')
    if os.environ.get('RAW') and re.search(os.environ['RAW'], url):
        i = max([txt.find(a) for a in os.environ.get('RAWAT', '').split('|')] + [0]); print('RAW>>', txt[max(i, 0):max(i, 0) + int(os.environ.get('RAWN', '8000'))]); continue
    if 'robots' in url:
        print(txt[:3000]); continue
    body = re.sub(r'(?s)<script.*?</script>|<style.*?</style>', ' ', txt)
    flat = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', body))
    m = re.search(os.environ.get('START', r'(?!x)x'), flat)
    print('TEXT>>', flat[m.start() if m else 0:][:HEAD])
    hrefs = sorted(set(re.findall(r'href="([^"#]+)"', txt)))
    keep = [h for h in hrefs if re.search(os.environ.get('HREF_RE', r'(?i)vote|journal|roll|bill'), h)]
    print('HREFS>>', len(hrefs), keep[:80])

"""Temporary: print what a few public legislature pages return, to plan pullers. Raw pages stay in the job log only."""
import os, re, subprocess, sys, tempfile
from pipeline.votes_common import Fetcher

URLS = sys.argv[1] if len(sys.argv) > 1 else 'tools/debug_urls.txt'
for line in open(URLS):  # lines "#env KEY=VALUE" set options for this file
    if line.startswith('#env '):
        k, _, v = line[5:].rstrip('\n').partition('=')
        os.environ[k.strip()] = v

HEAD = int(os.environ.get('HEAD', '1500'))
if os.environ.get('CAFILE'):  # extra CA/intermediate certificates (PEM) added to normal, full TLS verification
    import ssl, urllib.request
    _ctx = ssl.create_default_context()
    _ctx.load_verify_locations(cafile=os.environ['CAFILE'])
    urllib.request.install_opener(urllib.request.build_opener(urllib.request.HTTPSHandler(context=_ctx)))
f = Fetcher(delay=2)
for line in open(URLS):
    url = line.strip()
    if not url or url.startswith('#'):
        continue
    data = None
    hdr = None
    if url.startswith('POST '):
        _, url, body = url.split(' ', 2)
        data = body.encode()
    elif url.startswith('SOAP '):  # SOAP <url> <SOAPAction> <xml body>: SOAP 1.1 request
        _, url, action, body = url.split(' ', 3)
        data = body.encode()
        hdr = {'Content-Type': 'text/xml; charset=utf-8', 'SOAPAction': action}
    print(f'\n######## {url}')
    if url.endswith('/robots.txt'):  # robots.txt itself is always fetchable; print it raw with repr to see blank lines
        import urllib.request
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'the-reefer.com public-record directory (state cannabis votes)'}), timeout=60) as r:
                print(repr(r.read()[:3000]))
        except Exception as e:  # noqa: BLE001
            print('FAILED', e)
        continue
    try:
        raw = f.get(url, data=data, headers={**(hdr or ({'Content-Type': 'application/json; charset=utf-8'} if data else {})), **({'Cookie': os.environ['COOKIE']} if os.environ.get('COOKIE') else {})} or None)
    except Exception as e:  # noqa: BLE001
        print('FAILED', e); continue
    if raw[:4] == b'%PDF':
        with tempfile.NamedTemporaryFile(suffix='.pdf') as t:
            t.write(raw); t.flush()
            txt = subprocess.run(['pdftotext', '-layout', t.name, '-'], capture_output=True, text=True).stdout
    else:
        txt = raw.decode('cp1252', 'replace') if b'J-' in url.encode() else raw.decode('utf-8', 'replace')
    print(f'[{len(raw)} bytes]')
    if os.environ.get('GREP'):
        for m in list(re.finditer(os.environ['GREP'], txt))[:int(os.environ.get('GREPMAX', '12'))]:
            print('GREP>>', txt[max(0, m.start() - int(os.environ.get('GREPB', '300'))):m.start() + int(os.environ.get('GREPN', '900'))])
        continue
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

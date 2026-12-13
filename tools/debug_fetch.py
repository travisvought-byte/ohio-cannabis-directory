"""Temporary: print what a few public legislature pages return, to fix pullers. Raw pages stay in the job log only."""
import json, os, subprocess, sys, tempfile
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
        if raw[:2] == b'PK':
            import io, zipfile, re as _re
            z = zipfile.ZipFile(io.BytesIO(raw))
            names = z.namelist()
            print('zip entries', len(names), names[:3], names[-25:])

            import collections
            print('patterns', collections.Counter(_re.sub(r'[0-9]+','#',n) for n in names).most_common(30))
            hb = [n for n in names if _re.search(r'-HB[0-9]+[.]xml$', n)]
            big = max(hb, key=lambda n: z.getinfo(n).file_size)
            d = z.read(big)
            print('biggest', big, len(d), collections.Counter(_re.findall(rb'<([A-Za-z]+)[ >]', d)).most_common(60))
            i = d.find(b'RollCall'); print(d[max(0,i-1500):i+2500].decode('utf-8','replace'))
            print('mj', [(n, z.getinfo(n).file_size) for n in hb if _re.search(rb'(?i)marijuana|cannabis', z.read(n))][:40])
            shown = 9
            for n in names:
                data = z.read(n)
                if _re.search(r'-HB[0-9]+[.]xml$', n) and _re.search(rb'(?i)marijuana', data) and len(data) > 30000:
                    print('tags', collections.Counter(_re.findall(rb'<([A-Za-z]+)[ >]', data)).most_common(60))
                    print('==== ', n, len(data)); print(data[:12000].decode('utf-8', 'replace'))
                    shown += 1
                    if shown >= 1:
                        break
            continue
        if raw[:4] == b'%PDF' and os.environ.get('MOJ'):
            from pipeline.mo_votes import pdf_text, journal_flat, journal_votes, journal_date
            text = pdf_text(raw, layout=False)
            print('date', journal_date(text))
            flat = journal_flat(text)
            for n, (lead, votes, tally, problem) in enumerate(journal_votes(pdf_text(raw)), 1):
                print('VOTE', n, problem, tally, len(votes), lead[-120:])
                if problem and n < 3:
                    lt = pdf_text(raw); ms = list(__import__('re').finditer(r'by\s+the\s+following\s+vote\s*:', lt))
                    print('LAYOUT>>'); print(lt[ms[n-1].end():ms[n-1].end()+1400])
                if False:
                    i = flat.find(lead[-60:].replace(' by the following vote', ''))
                    print('FLAT>>', flat[i:i+1600])
                    j = text.find('passed by the following vote')
            for m in __import__('re').finditer(r'following vote', text):
                print('RAW>>', repr(text[m.start():m.start()+900])); break
            continue
        if raw[:4] == b'%PDF':
            with tempfile.NamedTemporaryFile(suffix='.pdf') as t:
                t.write(raw); t.flush()
                txt = subprocess.run(['pdftotext', '-layout', t.name, '-'], capture_output=True, text=True).stdout
                if os.environ.get("BBOX"):
                    txt = subprocess.run(['pdftotext', '-bbox', t.name, '-'], capture_output=True, text=True).stdout
        else:
            txt = raw.decode('utf-8', 'replace')
        print(f'[{len(raw)} bytes]')
        import os, re
        if os.environ.get('HREFS'):
            print('HREFS', sorted(set(re.findall(r'href="([^"#]+)"', txt))))
        find = os.environ.get("FIND")
        if find:
            for i, m in enumerate(re.finditer(find, txt)):
                if i >= 4: break
                print(f"---- match {i} at {m.start()}"); print(txt[max(0, m.start()-300):m.start()+1800])
            opts = re.findall(r'<option[^>]*>[^<]*</option>', txt)
            print("---- options:", len(opts)); print("\n".join(opts[:40]))
        else:
            print(txt[:int(os.environ.get("HEAD", "9000"))])
        if len(txt) > 12000:
            print("....[cut]....")
            print(txt[-3000:])
    except Exception as e:  # noqa: BLE001
        print('FAILED', e)
        body = getattr(e, 'read', None)
        if body:
            print(body()[:3000].decode('utf-8', 'replace'))

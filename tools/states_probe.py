"""Temporary: print the layout of the New York Legislature's public bill and vote pages (nysenate.gov and
nyassembly.gov), to write a no-key New York roll-call puller. Read-only. Removed after."""
import re
import urllib.request

UA = {'User-Agent': 'the-reefer.com public-record directory', 'Accept': 'text/html,application/json,*/*'}
URLS = [
    'https://www.nysenate.gov/robots.txt',
    'https://www.nysenate.gov/legislation/bills/2021/S854',
    'https://www.nysenate.gov/search/legislation?searched=true&type=bill&session_year=2021&full_text=cannabis',
    'https://nyassembly.gov/leg/?default_fld=&leg_video=&bn=S00854&term=2021&Summary=Y&Actions=Y&Committee%C2%A0Votes=Y&Floor%C2%A0Votes=Y',
    'https://nyassembly.gov/leg/?default_fld=&leg_video=&bn=S00854&term=2021&Summary=Y&Actions=Y&Committee%A0Votes=Y&Floor%A0Votes=Y',
    'https://nyassembly.gov/leg/?default_fld=&leg_video=&bn=S00854&term=2021&Votes=Y',
    'https://nyassembly.gov/leg/?sh=list&term=2021&q=cannabis',
]


def text_of(html):
    html = re.sub(r'(?is)<(script|style)[^>]*>.*?</\1>', ' ', html)
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' | ', html))


for u in URLS:
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90) as r:
            t = r.read().decode('utf-8', 'replace')
            print(f'== {u} {r.status} {len(t)} chars')
            if u.endswith('robots.txt'):
                print(t[:1500]); continue
            txt = text_of(t)
            for kw in ('Vote', 'VOTE', 'Aye', 'Nay', 'Yea'):
                i = txt.find(kw)
                if i >= 0:
                    print(f'  [{kw}@{i}]', txt[max(0, i - 300):i + 2500])
                    break
            else:
                print('  TEXT', txt[:2500])
            print('  LINKS', sorted(set(l for l in re.findall(r'href="([^"]+)"', t) if re.search(r'vote|bills/20|bn=|page=', l, re.I)))[:40])
            m = re.search(r'(?is)<table[^>]*>.{0,3000}', t[t.find('Vote'):] if 'Vote' in t else '')
            if m:
                print('  TABLEHTML', m.group(0)[:3000])
    except Exception as e:  # noqa: BLE001
        print(f'== {u} failed: {e}')

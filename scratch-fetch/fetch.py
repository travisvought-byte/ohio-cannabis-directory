"""Temporary: fetch each URL in urls.txt, save status, text and links under out/."""
import hashlib, html, re, subprocess, urllib.request, urllib.parse
from pathlib import Path
from html.parser import HTMLParser

HERE = Path(__file__).resolve().parent
OUT = HERE / 'out'
OUT.mkdir(exist_ok=True)

class P(HTMLParser):
    def __init__(self):
        super().__init__(); self.text = []; self.links = []; self.skip = 0
    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'): self.skip += 1
        if tag == 'a':
            href = dict(attrs).get('href')
            if href: self.links.append(href)
        if tag in ('p', 'br', 'div', 'li', 'tr', 'h1', 'h2', 'h3', 'h4', 'section'): self.text.append('\n')
    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self.skip: self.skip -= 1
    def handle_data(self, d):
        if not self.skip: self.text.append(d)

for url in [u.strip() for u in (HERE / 'urls.txt').read_text().splitlines() if u.strip() and not u.startswith('#')]:
    name = hashlib.sha1(url.encode()).hexdigest()[:10]
    log = [f'URL: {url}']
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) research fetch'})
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read(); ctype = r.headers.get('Content-Type', ''); log.append(f'STATUS: {r.status} {ctype} final={r.geturl()}')
        if 'pdf' in ctype or body[:4] == b'%PDF':
            (OUT / f'{name}.pdf').write_bytes(body)
            txt = subprocess.run(['pdftotext', '-layout', str(OUT / f'{name}.pdf'), '-'], capture_output=True, text=True).stdout
            if len(txt.strip()) < 200:  # scanned PDF: OCR it
                subprocess.run(['pdftoppm', '-r', '300', '-png', str(OUT / f'{name}.pdf'), str(OUT / f'{name}-pg')])
                pages = sorted(OUT.glob(f'{name}-pg*.png'))
                txt = 'OCR TEXT\n' + '\n'.join(subprocess.run(['tesseract', str(pg), '-'], capture_output=True, text=True).stdout for pg in pages)
                for pg in pages: pg.unlink()
            (OUT / f'{name}.pdf').unlink()
        else:
            raw = body.decode('utf-8', 'replace')
            p = P(); p.feed(raw)
            txt = re.sub(r'\n\s*\n+', '\n\n', ''.join(p.text))
            links = sorted(set(urllib.parse.urljoin(url, l) for l in p.links))
            txt += '\n\n=== LINKS ===\n' + '\n'.join(links)
            txt += '\n\n=== VERSION REFS ===\n' + '\n'.join(sorted(set(re.findall(r'[\w./-]*C\d+[A-Za-z]?-[\w.-]+_\d{16}[\w./]*', raw))))
            txt += '\n\n=== SCRIPT SRC ===\n' + '\n'.join(sorted(set(re.findall(r'<script[^>]+src="([^"]+)"', raw))))
        (OUT / f'{name}.txt').write_text('\n'.join(log) + '\n\n' + txt)
    except Exception as e:
        log.append(f'ERROR: {e!r}')
        (OUT / f'{name}.txt').write_text('\n'.join(log) + '\n')

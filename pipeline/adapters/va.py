"""Virginia Cannabis Control Authority (CCA): licensed medical cannabis dispensaries.

CCA publishes its dispensaries as a web page (one block per dispensary under a heading for each
region), not as a file, so pandas cannot read it as a table. This reads that page and CCA's
pharmaceutical processors page, which says which company owns the processor license in each
health service area, and returns one JSON row per dispensary with the text as CCA published it.
Both pages are public; nothing is submitted. A page that changes shape fails loudly rather than
returning a partial list. The coordinates of each block's embedded map are kept only as the
internal columns _map_lat/_map_lon (never published): they are the web editor's map centers, and
at least one is kilometers from its street address, so pins come from the Census geocoder.
"""
import html
import json
import re

PROCESSORS_URL = 'https://cca.virginia.gov/medicalcannabis/processors'


def _text(fragment):
    fragment = re.sub(r'<br\s*/?>', '\n', fragment or '', flags=re.I)
    fragment = re.sub(r'<[^>]+>', ' ', fragment)
    lines = [re.sub(r'[ \t ]+', ' ', ln).strip() for ln in html.unescape(fragment).split('\n')]
    return '\n'.join(ln for ln in lines if ln)


def _main(page):
    m = re.search(r'<main\b.*?</main>', page, re.S | re.I)
    if not m:
        raise RuntimeError('no <main> element; the CCA page changed shape')
    return re.sub(r'<script\b.*?</script>|<style\b.*?</style>', '', m.group(0), flags=re.S | re.I)


def processors(get, url=PROCESSORS_URL):
    """{'hsa1': {...}, ...}: the processor license owner CCA names for each health service area."""
    body, _ = get(url)
    page = _main(body.decode('utf-8', 'replace'))
    out = {}
    for item in re.findall(r'<li class="accordion-item"\s*>(.*?)</li>', page, re.S):
        title = re.search(r'class="accordion-item__title"[^>]*>(.*?)</span>', item, re.S)
        desc = re.search(r'data-sqsp-accordion-block-item-description\s*>(.*?)</div>', item, re.S)
        if not (title and desc):
            continue
        paras = [_text(p).replace('\n', ' ') for p in re.findall(r'<p\b[^>]*>(.*?)</p>', desc.group(1), re.S)]
        first = next((p for p in paras if 'Health Service Area' in p), '')
        hsa = re.search(r'Health Service Area\s*(\d+)', first)
        owner = re.search(r'owned by\s+(.+?)\.?$', first)
        if not hsa:
            continue
        anchor = re.search(r'dispensaries#(hsa\d+)', item)
        key = anchor.group(1) if anchor else f'hsa{hsa.group(1)}'
        out[key] = {
            'Health Service Area': f'Health Service Area {hsa.group(1)}',
            'Processor license owned by': owner.group(1).strip() if owner else None,
        }
    if len(out) < 5:
        raise RuntimeError(f'expected five health service areas on {url}, found {len(out)}')
    return out


def dispensaries(get, url):
    body, _ = get(url)
    page = _main(body.decode('utf-8', 'replace'))
    token = re.compile(r'id="(hsa\d+)"|<h2[^>]*>(.*?)</h2>|<div class="sqs-html-content"[^>]*>(.*?)</div>'
                       r'|data-context="([^"]*)"', re.S)
    rows, hsa, region = [], None, None
    for m in token.finditer(page):
        if m.group(1):
            hsa = m.group(1)
        elif m.group(2) is not None:
            region = _text(m.group(2))
        elif m.group(3) is not None:
            block = m.group(3)
            h2 = re.search(r'<h2[^>]*>(.*?)</h2>', block, re.S)
            if h2:
                region = _text(h2.group(1))
                continue
            paras = re.findall(r'<p\b[^>]*>(.*?)</p>', block, re.S)
            if len(paras) < 2 or 'Phone' not in block or 'sqsrte-large' not in block:
                continue
            lines = _text(paras[1]).split('\n')
            place = re.match(r'^(.+?),\s*([A-Z]{2})\s+(\d{5}(?:-\d{4})?)$', lines[-1]) if lines else None
            if not place:
                raise RuntimeError(f'cannot read the address of {_text(paras[0])!r}: {lines}')
            tel = re.search(r'<a[^>]+href="tel:[^"]*"[^>]*>(.*?)</a>', block, re.S)
            site = None
            for href, label in re.findall(r'<a[^>]+href="(https?://[^"]+)"[^>]*>(.*?)</a>', block, re.S):
                if 'cca.virginia.gov' not in href:
                    site = html.unescape(href)
                    break
            rows.append({
                'Dispensary': _text(paras[0]).replace('\n', ' '),
                'Address line': ', '.join(lines[:-1]),
                'City': place.group(1), 'State': place.group(2), 'ZIP': place.group(3),
                'Phone': re.sub(r'\s+', ' ', _text(tel.group(1))).replace('( ', '(') if tel else None,
                'Website': site,
                'Region': region,
                '_hsa': hsa,
            })
        elif m.group(4) is not None and rows:
            # The map block that follows each dispensary on the page.
            try:
                ctx = json.loads(html.unescape(m.group(4)))
            except ValueError:
                continue
            loc = ctx.get('location') or {}
            lat, lon = loc.get('markerLat', loc.get('mapLat')), loc.get('markerLng', loc.get('mapLng'))
            if lat is not None and '_map_lat' not in rows[-1]:
                rows[-1]['_map_lat'], rows[-1]['_map_lon'] = lat, lon
    if len(rows) < 10:
        raise RuntimeError(f'only {len(rows)} dispensaries read from {url}; the page probably changed shape')
    return rows


def fetch(spec, get):
    areas = processors(get, spec.get('processors_url', PROCESSORS_URL))
    rows = dispensaries(get, spec['url'])
    for r in rows:
        r.update({k: v for k, v in areas.get(r.pop('_hsa') or '', {}).items() if v})
    return json.dumps(rows, ensure_ascii=False, indent=1).encode('utf-8'), 'json'

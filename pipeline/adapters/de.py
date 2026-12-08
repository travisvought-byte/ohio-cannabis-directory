"""Delaware Office of the Marijuana Commissioner (OMC): the Dispensaries page.

OMC publishes its dispensaries as a web page, not a file: inside the page's list box, one block
per operator, each a paragraph with the operator's name linked to its website, then one
map-pin line per store address ("street, town, DE ZIP"). pandas cannot read that as a table, so
this reads the page and returns one JSON row per store address, with the text as OMC printed it:
"Dispensary" (the operator's name), "Website" (the link on that name) and "Address" (the whole
line). The page is public; nothing is submitted. A page that changes shape (no list box, an
operator with no address, too few stores) fails loudly rather than returning a partial list.
"""
import html
import json
import re

LIST_BOX = re.compile(r'<div\s+id="list"[^>]*>(.*?)</main>', re.S | re.I)
PARAGRAPH = re.compile(r'<p\b[^>]*>(.*?)</p>', re.S | re.I)
OPERATOR = re.compile(r'^\s*<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>(.*)$', re.S | re.I)
PIN_LINE = re.compile(r'<br\s*/?>\s*<i\b[^>]*fa-map-pin[^>]*>\s*</i>(.*?)(?=<br\s*/?>|$)', re.S | re.I)


def _text(fragment):
    fragment = re.sub(r'<[^>]+>', ' ', fragment or '')
    return ' '.join(html.unescape(fragment).replace('​', '').split())


def parse(page):
    box = LIST_BOX.search(page)
    if not box:
        raise RuntimeError('no dispensary list box (div id="list") on the OMC Dispensaries page; the page changed shape')
    body = re.sub(r'<script\b.*?</script>|<style\b.*?</style>', '', box.group(1), flags=re.S | re.I)
    rows = []
    for para in PARAGRAPH.findall(body):
        if not _text(para):
            continue
        m = OPERATOR.match(para)
        if not m:
            raise RuntimeError(f'a dispensary block does not start with a linked operator name: {_text(para)!r}')
        website, name, rest = html.unescape(m.group(1)).strip(), _text(m.group(2)), m.group(3)
        addresses = [_text(a) for a in PIN_LINE.findall(rest)]
        addresses = [a for a in addresses if a]
        if not name or not addresses:
            raise RuntimeError(f'dispensary block without a name or an address: {_text(para)!r}')
        for address in addresses:
            rows.append({'Dispensary': name, 'Website': website, 'Address': address})
    if len(rows) < 10:
        raise RuntimeError(f'only {len(rows)} dispensary addresses read; the OMC page probably changed shape')
    return rows


def fetch(spec, get):
    body, _ = get(spec['url'])
    rows = parse(body.decode('utf-8', 'replace'))
    return json.dumps(rows, ensure_ascii=False, indent=1).encode('utf-8'), 'json'

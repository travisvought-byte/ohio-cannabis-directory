"""Kentucky Cabinet for Health and Family Services, Office of Medical Cannabis (OMC) lists.

Both lists are bulleted text on kymedcan.ky.gov pages, not tables, so this reader walks the
page's headings and list items in order and returns one JSON object per item. It reads only the
public page at fetch.url and fails rather than guess when the page no longer reads as expected.

  open-dispensaries  "Find a Dispensary": the line "As of <date>, the following dispensaries are
                     open:" followed by items such as "Ace 4 Target, located at 212 Wayne Dr,
                     Richmond, KY 40475; open since August 14, 2026." Columns: Name, DBA, Street,
                     City, State, ZIP, Open Date, Listed As Of. An item that does not read as
                     name, address and opening date fails the fetch.
  licensees          "Licensees": one numbered list per license type (and per dispensary region),
                     each under its heading. Items read "LMMKY LLC (DBA: BlueBud Extractions)*****
                     (Wayne Co.) (notes...)". Columns: Name, DBA, County, License List (the
                     headings above the item), Page Marker (the asterisks the OMC prints after a
                     name, kept as printed) and Notes (the other parenthesized text, as printed).
"""
import html as htmllib
import json
import re
from html.parser import HTMLParser

HEADING = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}
OPEN_ITEM = re.compile(
    r'^(?P<name>.+?)(?:\s*\(DBA:\s*(?P<dba>[^)]+)\))?,?\s+located at\s+(?P<street>.+?),\s*(?P<city>[^,]+),\s*'
    r'(?P<state>KY|Kentucky)\.?\s*(?P<zip>\d{5})(?:-\d{4})?\s*[;,]\s*open since\s+(?P<opened>[A-Z][a-z]+\.?\s+\d{1,2},\s*\d{4})\.?$')
AS_OF = re.compile(r'As of\s+([A-Z][a-z]+\.?\s+\d{1,2},\s*\d{4}),?\s+the following dispensaries are open', re.I)
LICENSEE_ITEM = re.compile(r'^(?P<name>[^(*]+?)\s*(?:\(DBA:\s*(?P<dba>[^)]+)\))?\s*(?P<marker>\*+)?\s*(?P<rest>(?:\(.*)?)$')
COUNTY = re.compile(r'^\(([A-Z][A-Za-z .\'-]+?) Co(?:unty|\.)?\)$')


class Walker(HTMLParser):
    """Collects (kind, level, text) for headings and list items, in page order."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.stack = [], []

    def handle_starttag(self, tag, attrs):
        if tag in HEADING or tag == 'li':
            self.stack.append([tag, []])
        elif tag == 'br' and self.stack:
            self.stack[-1][1].append(' ')

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1][0] == tag:
            name, parts = self.stack.pop()
            text = _text(''.join(parts))
            if text:
                self.out.append(('heading' if name in HEADING else 'item', int(name[1]) if name in HEADING else 0, text))
            if self.stack:
                self.stack[-1][1].append(' ' + text if name in HEADING else '')

    def handle_data(self, data):
        if self.stack:
            self.stack[-1][1].append(data)


def _text(value):
    return re.sub(r'\s+', ' ', re.sub('[\u200b-\u200d\ufeff]', '', htmllib.unescape(str(value or ''))).replace('\xa0', ' ')).strip()


def _walk(page):
    w = Walker()
    w.feed(page)
    return w.out


def open_dispensaries(page):
    text = _text(re.sub(r'<[^>]+>', ' ', page))
    m = AS_OF.search(text)
    if not m:
        raise RuntimeError('the "As of ..., the following dispensaries are open" line is gone (the page may have changed)')
    as_of = m.group(1)
    rows, unread = [], []
    for kind, _, item in _walk(page):
        if kind != 'item' or 'located at' not in item:
            continue
        hit = OPEN_ITEM.match(item)
        if not hit:
            unread.append(item[:160])
            continue
        g = hit.groupdict()
        rows.append({'Name': g['name'].strip().rstrip(','), 'DBA': (g['dba'] or '').strip(), 'Street': g['street'].strip(),
                     'City': g['city'].strip(), 'State': 'KY', 'ZIP': g['zip'], 'Open Date': g['opened'],
                     'Listed As Of': as_of})
    if unread:
        raise RuntimeError(f'{len(unread)} dispensary items did not read as name, address and opening date, {unread!r}')
    return rows


def licensees(page):
    rows, headings = [], {}
    for kind, level, text in _walk(page):
        if kind == 'heading':
            headings = {k: v for k, v in headings.items() if k < level}
            headings[level] = text
            continue
        listed = [v for _, v in sorted(headings.items()) if re.search(r'licensee|region|dispensar|cultivat|processor|safety', v, re.I)]
        if not listed:
            continue  # navigation and footer items sit outside the licensee lists
        m = LICENSEE_ITEM.match(text)
        if not m or not m.group('name').strip():
            raise RuntimeError(f'licensee item under {listed[-1]!r} did not read as a name: {text[:80]!r}')
        rest = m.group('rest') or ''
        parts = re.findall(r'\([^()]*(?:\([^()]*\)[^()]*)*\)', rest)
        county = next((COUNTY.match(p).group(1) for p in parts if COUNTY.match(p)), '')
        notes = ' '.join(p for p in parts if not COUNTY.match(p))
        rows.append({'Name': m.group('name').strip().rstrip(','), 'DBA': (m.group('dba') or '').strip(), 'County': county,
                     'License List': ' / '.join(listed), 'Page Marker': m.group('marker') or '', 'Notes': notes})
    return rows


def fetch(spec, get):
    body, _ = get(spec['url'])
    page = body.decode('utf-8', 'ignore')
    kind = spec['kind']
    if kind == 'open-dispensaries':
        rows = open_dispensaries(page)
    elif kind == 'licensees':
        rows = licensees(page)
    else:
        raise ValueError(f'unknown Kentucky list kind {kind!r}')
    if len(rows) < spec.get('min_rows', 5):
        raise RuntimeError(f'only {len(rows)} rows read from the {kind} list (the page may have changed shape)')
    return json.dumps(rows, ensure_ascii=False, indent=0).encode('utf-8'), 'json'

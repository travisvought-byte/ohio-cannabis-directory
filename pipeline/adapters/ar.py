"""Arkansas Department of Health (ADH), Medical Marijuana program: the "Approved Medical Marijuana
Labs" list on ADH's Medical Marijuana Resources page (fetch.url). ADH approves the testing labs;
the page lists each one as a paragraph of lines: lab name, street, "City, AR ZIP" and phone (the
phone sometimes on the ZIP line). There is no table and no file, so this reader takes the
paragraphs under that heading, up to the next heading or the end of the block, and returns one
row per lab as JSON (fetch.ext "json"), keeping every line ADH prints.

A name printed as "AcreLabs (formerly known as Steep Hill Arkansas)" keeps the trade name in
"Lab Name" and the former name in "Formerly Known As". A suite printed after the street
("807 S. Old Missouri Road, Suite C") goes to "Street 2". A paragraph that does not read as
name, street, "City, AR ZIP", phone fails the fetch rather than guess.
"""
import html
import json
import re

HEADING = re.compile(r'<h[1-6]\b[^>]*>\s*Approved Medical Marijuana Labs\s*</h[1-6]>', re.I)
CITY_LINE = re.compile(r'^(?P<city>[A-Za-z .\'-]+?),\s*(?P<state>AR)\s+(?P<zip>\d{5}(?:-\d{4})?)'
                       r'(?:\s+(?P<phone>\(?\d{3}\)?[-. ]?\d{3}-\d{4}))?$')
PHONE = re.compile(r'^\(?\d{3}\)?[-. ]?\d{3}-\d{4}$')
FORMERLY = re.compile(r'^(?P<name>.+?)\s*\(\s*formerly known as\s+(?P<former>[^)]+?)\s*\)$', re.I)
SUITE = re.compile(r'^(?P<street>.+?),\s*(?P<street2>(?:suite|ste\.?|unit|bldg\.?|building)\s+.+)$', re.I)


def fetch(spec, get):
    if spec.get('kind') != 'labs':
        raise ValueError(f'unknown Arkansas list kind {spec.get("kind")!r}')
    page = get(spec['url'])[0].decode('utf-8', 'replace')
    rows = labs(page)
    if not rows:
        raise RuntimeError('no labs read from the Approved Medical Marijuana Labs list (the page may have changed)')
    return json.dumps(rows, ensure_ascii=False, indent=0).encode('utf-8'), 'json'


def _lines(block):
    parts = re.split(r'<br\s*/?>', block, flags=re.I)
    lines = [html.unescape(re.sub(r'<[^>]+>', '', p)).replace('\xa0', ' ') for p in parts]
    return [re.sub(r'\s+', ' ', l).strip() for l in lines if l.strip()]


def labs(page):
    match = HEADING.search(page)
    if not match:
        raise RuntimeError('no "Approved Medical Marijuana Labs" heading on the Resources page')
    section = page[match.end():]
    end = re.search(r'<h[1-6]\b|</div>', section, re.I)
    section = section[:end.start()] if end else section
    rows = []
    for block in re.findall(r'<p\b[^>]*>(.*?)</p>', section, re.S | re.I):
        lines = _lines(block)
        if not lines:
            continue
        at = next((i for i, l in enumerate(lines) if CITY_LINE.match(l)), None)
        if at != 2:
            raise RuntimeError(f'lab entry does not read as name, street, "City, AR ZIP": {lines}')
        city = CITY_LINE.match(lines[2])
        phones = [city.group('phone')] if city.group('phone') else []
        rest = lines[3:]
        if not all(PHONE.match(l) for l in rest):
            raise RuntimeError(f'lab entry has lines after "City, AR ZIP" that are not phone numbers: {lines}')
        phones += rest
        if len(phones) > 1:
            raise RuntimeError(f'lab entry has more than one phone number: {lines}')
        row = {}
        named = FORMERLY.match(lines[0])
        row['Lab Name'] = named.group('name') if named else lines[0]
        if named:
            row['Formerly Known As'] = named.group('former')
        suite = SUITE.match(lines[1])
        row['Street'] = suite.group('street') if suite else lines[1]
        if suite:
            row['Street 2'] = suite.group('street2')
        row['City'] = city.group('city')
        row['State'] = city.group('state')
        row['ZIP'] = city.group('zip')
        if phones:
            row['Phone'] = phones[0]
        rows.append(row)
    return rows

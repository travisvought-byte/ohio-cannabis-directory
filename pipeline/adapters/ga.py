"""Georgia Access to Medical Cannabis Commission (GMCC) licenses and registrations.

fetch.url is GMCC's "Verify a License" page (gmcc.ga.gov, a Google Sites page). Its lists are not
HTML tables but tab-separated lines under one heading per kind (Dispensing License, Class 1
Production License, Class 2 Production License, Independent Laboratory), each starting with a
header line (LICENSE No. or Registration No., LICENSEE or LABORATORY, STATUS, ISSUED, EXPIRES,
LOCATION). Every license line must read as those six cells; a licensee ending in "d/b/a" is
followed by indented lines giving the trade name. Anything else inside a list fails the fetch
rather than guess. The section "Licenses and registrations not issued by the Commission" (Board
of Pharmacy pharmacies, Department of Public Health physicians) ends the read.

fetch.sites_url (optional) is GMCC's Dispensaries page. It embeds GMCC's own Google My Maps map
("Georgia Licensed Medical Cannabis Dispensaries", described by GMCC as its official map); the
reader takes the map id from that embed and reads the map's published KML file, whose placemarks
give each dispensary's street, suite, town, ZIP, coordinates and "Dispensing License DISPnnnn".
A placemark joins the license with exactly that number. A number not on the Verify a License page,
a number on two placemarks, or a description that does not end in street, "Town, Georgia ZIP",
license line fails the fetch. The license's town stays the Verify a License page's LOCATION; the
map's town is kept as "Dispensary Map City" only where it differs. Leave sites_url out to read the
Verify a License page alone.
"""
import html
import json
import re
import xml.etree.ElementTree as ET

HEADERS = {
    ('LICENSENO', 'LICENSEE', 'STATUS', 'ISSUED', 'EXPIRES', 'LOCATION'),
    ('REGISTRATIONNO', 'LABORATORY', 'STATUS', 'ISSUED', 'EXPIRES', 'LOCATION'),
}
NUMBER = re.compile(r'^[A-Z][A-Z0-9]*\d{3,}$')  # DISP0001, C1PRO001, C2PRO004, LAB0001
DATE = re.compile(r'^\d{1,2}/\d{1,2}/\d+$')
STATUS = re.compile(r'^[A-Z][A-Z /-]*$')
DBA = re.compile(r'\s*\bd/?b/?a\.?\s*$', re.I)
END = re.compile(r'NOT ISSUED BY THE COMMISSION', re.I)
KML_NS = {'k': 'http://www.opengis.net/kml/2.2'}


def fetch(spec, get):
    page = get(spec['url'])[0].decode('utf-8', 'replace')
    rows = licenses(page)
    if spec.get('sites_url'):
        join(rows, dispensary_map(get, spec['sites_url']))
    return json.dumps(rows, ensure_ascii=False, indent=0).encode('utf-8'), 'json'


def _text(fragment):
    text = html.unescape(re.sub(r'<[^>]+>', '', fragment)).replace('\xa0', ' ')
    return text


def _squash(text):
    return re.sub(r'\s+', ' ', text).strip()


def _key(text):
    return re.sub(r'[^A-Z0-9]', '', text.upper())


def licenses(page):
    rows, kind, in_list, current = [], None, False, None

    def finish(row):
        if row is None:
            return
        if row.pop('_wants_dba') and not row.get('DBA'):
            raise RuntimeError(f'{row["License Number"]}: licensee ends in d/b/a but no trade name follows')
        rows.append(row)

    for tag, body in re.findall(r'<(h[1-6]|p)\b[^>]*>(.*?)</\1>', page, re.S | re.I):
        if tag.lower().startswith('h'):
            heading = _squash(_text(re.sub(r'<br\s*/?>', ' ', body, flags=re.I)))
            if not heading:
                continue
            finish(current)
            current, in_list = None, False
            if END.search(heading):
                break
            kind = heading
            continue
        for line in _text(re.sub(r'<br\s*/?>', '\n', body, flags=re.I)).split('\n'):
            cells = [c.strip() for c in line.split('\t') if c.strip()]
            if not cells:
                continue
            if tuple(_key(c) for c in cells) in HEADERS:
                finish(current)
                current, in_list = None, True
                continue
            if not in_list:
                continue
            if NUMBER.match(cells[0]):
                finish(current)
                if len(cells) != 6 or not STATUS.match(cells[2]) or not DATE.match(cells[3]) or not DATE.match(cells[4]):
                    raise RuntimeError(f'{kind}: license line does not read as number, licensee, status, issued, '
                                       f'expires, location: {cells}')
                licensee = _squash(cells[1])
                wants = bool(DBA.search(licensee))
                current = {'License Number': cells[0], 'License Type': kind.title(), 'Licensee': DBA.sub('', licensee),
                           'Status': cells[2], 'Issued': cells[3], 'Expires': cells[4], 'Location': _squash(cells[5]),
                           '_wants_dba': wants}
                continue
            if current is not None and current['_wants_dba'] and line[:1].isspace():
                current['DBA'] = _squash(' '.join([current.get('DBA', '')] + cells))
                continue
            raise RuntimeError(f'{kind}: unexpected line inside the list: {cells}')
    finish(current)
    if not rows:
        raise RuntimeError('no licenses read from the Verify a License page (it may have changed shape)')
    seen = set()
    for r in rows:
        if r['License Number'] in seen:
            raise RuntimeError(f'{r["License Number"]} is listed twice on the Verify a License page')
        seen.add(r['License Number'])
    return rows


def dispensary_map(get, sites_url):
    page = get(sites_url)[0].decode('utf-8', 'replace')
    m = re.search(r'google\.com/maps/d/(?:u/\d+/)?embed\?mid=([A-Za-z0-9_-]+)', page)
    if not m:
        raise RuntimeError(f'no Google My Maps embed on {sites_url}')
    url = f'https://www.google.com/maps/d/kml?mid={m.group(1)}&forcekml=1'
    body = get(url)[0]
    if b'<kml' not in body[:500]:
        raise RuntimeError(f'expected a KML file at {url} but got something else')
    root = ET.fromstring(body)
    sites = {}
    for pm in root.iter('{%s}Placemark' % KML_NS['k']):
        title = _squash(pm.findtext('k:name', default='', namespaces=KML_NS))
        desc = pm.findtext('k:description', default='', namespaces=KML_NS)
        lines = [_squash(_text(part)) for part in re.split(r'<br\s*/?>', desc, flags=re.I)]
        lines = [l for l in lines if l]
        lic = re.fullmatch(r'Dispensing License\s+([A-Z0-9]+)', lines[-1]) if lines else None
        town = re.fullmatch(r'(.+?),\s*Georgia\s+(\d{5}(?:-\d{4})?)', lines[-2]) if len(lines) >= 3 else None
        if not (lic and town):
            raise RuntimeError(f'map placemark {title!r} does not end in "Town, Georgia ZIP" and a license line: {lines}')
        rest = lines[:-2]
        suite = None
        if rest and re.match(r'(suite|ste\.?|unit|#|bldg|building)\b', rest[-1], re.I):
            suite = rest.pop()
        street = rest.pop() if rest else ''
        if not re.match(r'^\d+[A-Za-z]?\s+\S', street):
            raise RuntimeError(f'map placemark {title!r} has no street line: {lines}')
        coords = (pm.findtext('.//k:Point/k:coordinates', default='', namespaces=KML_NS) or '').strip().split(',')
        if len(coords) < 2:
            raise RuntimeError(f'map placemark {title!r} has no point')
        number = lic.group(1)
        if number in sites:
            raise RuntimeError(f'{number} has two placemarks on the dispensary map')
        site = {'Dispensary Map Name': title, 'Street': street, 'Map City': town.group(1), 'ZIP': town.group(2),
                'Latitude': coords[1].strip(), 'Longitude': coords[0].strip()}
        if suite:
            site['Suite'] = suite
        sites[number] = site
    if not sites:
        raise RuntimeError('no placemarks read from the dispensary map')
    return sites


def join(rows, sites):
    by_number = {r['License Number']: r for r in rows}
    missing = sorted(set(sites) - set(by_number))
    if missing:
        raise RuntimeError(f'dispensary map lists {missing}, not on the Verify a License page; a person should check')
    for number, site in sites.items():
        row = by_number[number]
        town = site.pop('Map City')
        row.update(site)
        if _key(town) != _key(row['Location']):
            row['Dispensary Map City'] = town

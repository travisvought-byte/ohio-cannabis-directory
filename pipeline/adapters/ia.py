"""Iowa medical cannabis licensees (Iowa HHS, Bureau of Cannabis Regulation). Two public pages of
hhs.iowa.gov are read with the get() this module is given; nothing is submitted.

  fetch.url            "For Law Enforcement & Public Safety". Its question "Where are the medical
                       cannabidiol licensees?" lists the licensed manufacturers and the operational
                       dispensaries, one line each: licensee name, a dash, then a one-line address
                       ("MedPharm Iowa - 1953 E. Market St., Des Moines, IA 50317"). This is the only
                       HHS list that names the manufacturers, so every license comes from it.
  fetch.locations_url  "Dispensary Locations". Its map data (the page's Drupal settings) carries one
                       point per dispensary with a link to the dispensary's own page, which gives the
                       dispensary's name as HHS shows it to patients, its address in separate parts
                       and its hours. The detail pages are read one by one (one request each).

Each licensee line is one row: "Licensee", "License type" (from the heading the line sits under:
"Medical cannabidiol manufacturer" or "Medical cannabidiol dispensary", the license names of Iowa
Code 124E.6 and 124E.8), "Address" (the line as published) and its Street, City, State and ZIP when
the line splits regularly. A dispensary on the Dispensary Locations page is joined to the licensee
line at the same street and ZIP, and adds "Location name", "Location type", the address parts of its
own page, HHS's map point ("Latitude", "Longitude"), "Hours" and "Location page". When the two pages
give the same street and ZIP with a different house number (and the licensee's name is part of the
location's name, with only one such pair), they are joined too: the record keeps the Dispensary
Locations address, which goes with HHS's map point, and the licensee list's line stays in "Address on
licensee list". A licensee line or a location with no partner on the other page is its own row.
"Listed on" names the page(s) each row comes from.

Fails rather than return a partial list when either page changes shape.
"""
import json
import re
import urllib.parse

import lxml.html

LE_PAGE = 'Licensee list (For Law Enforcement & Public Safety)'
LOC_PAGE = 'Dispensary Locations'
SETTINGS = re.compile(r'<script\b[^>]*data-drupal-selector="drupal-settings-json"[^>]*>(.*?)</script>', re.S)
LINE = re.compile(r'^(?P<name>.+?)\s+[-–—]\s+(?P<address>.+)$')
ONE_LINE = re.compile(r'^(?P<street>[^,]+?),\s*(?P<city>[^,]+?),\s*(?P<state>IA)\s+(?P<zip>\d{5})(?:-\d{4})?$')
TYPES = ((re.compile(r'manufacturer', re.I), 'Medical cannabidiol manufacturer'),
         (re.compile(r'dispensar', re.I), 'Medical cannabidiol dispensary'))


def _text(el):
    t = ' '.join((el.text_content() if el is not None else '').replace('\xa0', ' ').split())
    return t or None


def _key(text):
    """Street comparison key: lower case, letters and digits, common street words folded."""
    t = (text or '').lower()
    for long, short in (('street', 'st'), ('avenue', 'ave'), ('road', 'rd'), ('drive', 'dr'), ('boulevard', 'blvd'),
                        ('highway', 'hwy'), ('west', 'w'), ('east', 'e'), ('north', 'n'), ('south', 's')):
        t = re.sub(rf'\b{long}\b', short, t)
    return re.sub(r'[^a-z0-9]', '', t)


def _name_key(text):
    return re.sub(r'[^a-z0-9]', '', (text or '').lower())


def licensee_lines(body):
    doc = lxml.html.fromstring(body)
    panels = []
    for title in doc.xpath('//*[contains(@class, "accordion__items-title")]'):
        if re.search(r'where are the medical cannabidiol licensees', _text(title) or '', re.I):
            button = title.getparent()
            panel = doc.xpath(f'//*[@id="{button.get("aria-controls")}"]')
            panels.extend(panel)
    if len(panels) != 1:
        raise RuntimeError(f'expected one "Where are the medical cannabidiol licensees?" answer, found {len(panels)}')
    rows = []
    for group in panels[0].xpath('./ul/li'):
        heading = ' '.join((group.text or '').replace('\xa0', ' ').split())
        kind = next((label for pattern, label in TYPES if pattern.search(heading)), None)
        if kind is None:
            raise RuntimeError(f'licensee group with an unknown heading: {heading!r}')
        items = group.xpath('./ul/li')
        if not items:
            raise RuntimeError(f'no licensees under {heading!r}')
        for li in items:
            line = _text(li)
            m = LINE.match(line or '')
            if not m:
                raise RuntimeError(f'licensee line without "name - address": {line!r}')
            row = {'Licensee': m.group('name'), 'License type': kind, 'Address': m.group('address')}
            a = ONE_LINE.match(m.group('address'))
            if a:
                row.update({'Street': a.group('street'), 'City': a.group('city'), 'State': a.group('state'),
                            'ZIP': a.group('zip')})
            row['Listed on'] = LE_PAGE
            rows.append(row)
    kinds = {r['License type'] for r in rows}
    if kinds != {label for _, label in TYPES}:
        raise RuntimeError(f'expected manufacturers and dispensaries on the licensee list, found {sorted(kinds)}')
    return rows


def location_points(body, page_url):
    text = body.decode('utf-8', 'replace')
    shown = re.search(r'Displaying\s+(\d+)\s*-\s*(\d+)\s+of\s+(\d+)\s+results', text)
    if not shown or shown.group(2) != shown.group(3) or shown.group(1) != '1':
        raise RuntimeError(f'Dispensary Locations does not show every result on one page: {shown and shown.group(0)!r}')
    match = SETTINGS.search(text)
    if not match:
        raise RuntimeError('no Drupal settings on the Dispensary Locations page (the page may have changed)')
    maps = json.loads(match.group(1)).get('geofield_google_map') or {}
    features = [f for m in maps.values() for f in (m.get('data') or {}).get('features', [])]
    points = []
    for f in features:
        href = re.search(r'href="([^"]+)"', (f.get('properties') or {}).get('description') or '')
        lon, lat = (f.get('geometry') or {}).get('coordinates') or (None, None)
        if not href or lat is None:
            raise RuntimeError(f'a map point without a link or coordinates: {f!r}'[:300])
        points.append({'url': urllib.parse.urljoin(page_url, href.group(1)), 'lat': lat, 'lon': lon})
    if len(points) != int(shown.group(3)):
        raise RuntimeError(f'Dispensary Locations shows {shown.group(3)} results but maps {len(points)} points')
    doc = lxml.html.fromstring(body)
    listed = {urllib.parse.urljoin(page_url, h) for h in doc.xpath('//a[contains(@class, "section-heading")]/@href')
              if h.startswith('/locations/')}
    if listed != {p['url'] for p in points}:
        raise RuntimeError('the dispensaries listed on the page and the map points differ')
    return points


def location_detail(body):
    doc = lxml.html.fromstring(body)
    main = doc.xpath('//main')[0]
    title = main.xpath('.//h1[@id="page-title"]')
    tophat = main.xpath('.//*[@id="page-header-top-hat"]')
    block = main.xpath('.//*[contains(@class, "sdc-component--location")]')
    if not title or not block:
        raise RuntimeError('dispensary page without a title or a location block (the page may have changed)')
    block = block[0]

    def part(cls):
        return _text(next(iter(block.xpath(f'.//p[contains(@class, "address")]//span[contains(@class, "{cls}")]')), None))

    out = {'Location name': _text(title[0]), 'Location type': _text(tophat[0]) if tophat else None,
           'Street': part('address-line1'), 'Street 2': part('address-line2'), 'City': part('locality'),
           'State': part('administrative-area'), 'ZIP': part('postal-code')}
    if not out['Street'] or not out['ZIP']:
        raise RuntimeError(f'dispensary page {out["Location name"]!r} without a street address and ZIP')
    days = []
    for item in block.xpath('.//*[contains(@class, "office-hours__item")]'):
        label = _text(next(iter(item.xpath('.//*[contains(@class, "office-hours__item-label")]')), None))
        slots = _text(next(iter(item.xpath('.//*[contains(@class, "office-hours__item-slots")]')), None))
        if label:
            days.append(f'{label.rstrip(":")}: {slots or ""}'.strip())
    zone = _text(next(iter(block.xpath('.//*[contains(@class, "location__hours-timezone")]')), None))
    if days:
        out['Hours'] = '; '.join(days) + (f' ({zone})' if zone else '')
    return {k: v for k, v in out.items() if v}


def one_line(loc):
    street = ', '.join(p for p in (loc.get('Street'), loc.get('Street 2')) if p)
    return f'{street}, {loc.get("City")}, {loc.get("State")} {loc.get("ZIP")}'


def join(rows, locations):
    dispensaries = [r for r in rows if r['License type'].endswith('dispensary')]
    free = list(locations)
    pairs = []
    for r in dispensaries:  # same street and ZIP
        hit = [loc for loc in free if r.get('ZIP') == loc['ZIP'] and _key(r.get('Street')) == _key(loc['Street'])]
        if len(hit) == 1:
            pairs.append((r, hit[0]))
            free.remove(hit[0])
    paired = {id(r) for r, _ in pairs}

    def bare(street):
        return _key(re.sub(r'^\s*\d+[a-z]?\s+', '', street or '', flags=re.I))

    for r in [r for r in dispensaries if id(r) not in paired]:  # same street and ZIP, other house number
        hit = [loc for loc in free if r.get('ZIP') == loc['ZIP'] and bare(r.get('Street')) == bare(loc['Street'])
               and _name_key(r['Licensee']) in _name_key(loc.get('Location name'))]
        same = [o for o in dispensaries if id(o) not in paired
                and o.get('ZIP') == r.get('ZIP') and bare(o.get('Street')) == bare(r.get('Street'))]
        if len(hit) == 1 and len(same) == 1:
            pairs.append((r, hit[0]))
            paired.add(id(r))
            free.remove(hit[0])
    for r, loc in pairs:
        line = r['Address']
        for k in ('Street', 'Street 2', 'City', 'State', 'ZIP'):
            r.pop(k, None)
        r.update({k: v for k, v in loc.items() if k != 'url'})
        r['Address'] = one_line(loc)
        if _key(line) != _key(r['Address']):
            r['Address on licensee list'] = line
        r['Listed on'] = f'{LE_PAGE}; {LOC_PAGE}'
    extra_rows = []
    for loc in free:
        row = {'License type': 'Medical cannabidiol dispensary', **{k: v for k, v in loc.items() if k != 'url'},
               'Address': one_line(loc), 'Listed on': LOC_PAGE}
        extra_rows.append(row)
    return rows + extra_rows


def fetch(spec, get):
    body, _ = get(spec['url'])
    rows = licensee_lines(body)
    loc_body, _ = get(spec['locations_url'])
    locations = []
    for point in location_points(loc_body, spec['locations_url']):
        detail_body, _ = get(point['url'])
        loc = location_detail(detail_body)
        loc.update({'Latitude': point['lat'], 'Longitude': point['lon'], 'Location page': point['url'], 'url': point['url']})
        locations.append(loc)
    out = join(rows, locations)
    return json.dumps(out, ensure_ascii=False, indent=1).encode('utf-8'), 'json'

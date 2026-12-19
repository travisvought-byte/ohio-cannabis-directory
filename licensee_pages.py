"""Licensed cannabis businesses on the-reefer.com: a national hub, one finder page per state and one
page per county (or city, where the regulator gives no county), built from data/licensees/<ST>.json.

  cannabis-licenses.html                            every state, with counts and dates
  <state>-cannabis-licenses.html                    search, filters and a map over the state's licenses
  <state>-<county>-county-cannabis-licenses.html    a plain table of that county's licenses (works without
  <state>-<city>-cannabis-licenses.html             JavaScript), with a map that follows the table's filters

The state finder reads data/licensee-finder/<ST>.json, a compact copy of the ledger's public fields
written by write_finder_data() (python build_national.py runs it). Owner and contact details are never
in the ledgers, so they are never here either.
"""
import functools
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import build_national as nat
from pipeline.common import CATEGORIES

ROOT = Path(__file__).resolve().parent
LEDGERS = ROOT / 'data/licensees'
FINDER = ROOT / 'data/licensee-finder'
HUB = 'cannabis-licenses.html'
CAT_ICON = {'dispensary': 'bag', 'cultivator': 'sprout', 'processor': 'box', 'testing-lab': 'check', 'delivery': 'car',
            'medical-doctor': 'doctor', 'lawyer': 'gavel', 'expungement': 'record', 'advocacy': 'megaphone',
            'trade-association': 'people', 'ancillary': 'briefcase', 'events-media': 'calendar',
            'distribution': 'swap', 'other-license': 'tag'}
SUBDIVISION = {'LA': 'Parish', 'AK': 'Borough'}
MIN_PLACE = 3  # a county or city gets its own page from this many records; smaller places are listed on the state page
FINDER_FIELDS = ('id', 'name', 'licensee', 'category', 'also', 'license_type', 'license_number', 'status', 'active',
                 'street', 'city', 'county', 'zip', 'lat', 'lon', 'phone', 'website', 'page')
MAP_ASSETS = ('<link rel="stylesheet" href="../assets/vendor/leaflet.css"><link rel="stylesheet" href="../assets/vendor/markercluster.css">'
              '<link rel="stylesheet" href="../assets/place-map.css"><script src="../assets/vendor/leaflet.js" defer></script>'
              '<script src="../assets/vendor/leaflet.markercluster.js" defer></script><script src="../assets/place-map.js" defer></script>')
CSS = ('.lic-filters{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px 16px;margin:12px 0;max-width:1000px}'
       '.lic-filters label{display:block;font-weight:700;margin-bottom:4px}.lic-filters input,.lic-filters select{width:100%;min-height:44px;font:inherit;'
       'padding:6px 8px;border:2px solid var(--line);border-radius:8px;background:var(--card);color:inherit}'
       '.lic-table td,.lic-table th{vertical-align:top}.lic-table .sub{display:block;font-size:.9em;color:var(--soft)}'
       '.lic-off{opacity:.85}.lic-off .st{font-weight:700}.lic-places{columns:3 220px;padding-left:1.2em}.lic-places li{margin:2px 0}'
       '#f-wider ul{list-style:none;padding:0;margin:6px 0 12px;display:flex;flex-wrap:wrap;gap:8px}'
       '.lic-more{min-height:44px;font:inherit;padding:8px 16px;border-radius:8px;border:2px solid var(--green2,#1d4a37);background:transparent;color:inherit;cursor:pointer}'
       # Phones (December 19, 2026): a six-column table scrolled sideways, so on a narrow screen each license reads as a card,
       # every value with its column name before it. Wide screens keep the table.
       '@media(max-width:640px){.lic-table,.lic-table tbody,.lic-table tr,.lic-table th,.lic-table td{display:block;width:auto}'
       '.lic-table thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}'
       '.lic-table caption{display:block;text-align:left;font-weight:700}'
       '.lic-table tr{border:1px solid var(--line);border-radius:10px;padding:8px 12px;margin:8px 0;background:var(--card)}'
       '.lic-table tr[hidden]{display:none}.lic-table th[scope=row]{border:0;padding:0 0 4px;font-size:1.05rem;text-align:left}'
       '.lic-table td{border:0;padding:2px 0}.lic-table td:empty{display:none}'
       '.lic-table td::before{font-weight:700;color:var(--soft);font-size:.88em;margin-right:6px}'
       '.lic-table td:nth-of-type(1)::before{content:"Type:"}.lic-table td:nth-of-type(2)::before{content:"Status:"}'
       '.lic-table td:nth-of-type(3)::before{content:"Address:"}.lic-table td:nth-of-type(4)::before{content:"License:"}'
       '.lic-table td:nth-of-type(5)::before{content:"Contact:";display:block}.lic-table td a{display:inline-flex;min-height:36px;align-items:center}'
       '.lic-filters{grid-template-columns:1fr}}')


@functools.lru_cache(maxsize=1)
def load_ledgers():
    out = {}
    for path in sorted(LEDGERS.glob('*.json')):
        led = json.loads(path.read_text(encoding='utf-8'))
        if led.get('records'):
            out[led['state']] = led
    return out


def state_slug(name):
    return nat.slug(name)


_LABELS = {}  # (code, kind, slug) -> the one label shown for that page, set by paged_places


def place_of(code, rec):
    """(kind, label, slug) of the county or city page a record goes on, or None. Spellings that share
    a page ("McLeod" and "Mcleod") get one label."""
    place = _place_as_published(code, rec)
    if place and (code, place[0], place[2]) in _LABELS:
        return (place[0], _LABELS[(code, place[0], place[2])], place[2])
    return place


def at_home(code, rec):
    """A record whose address is in the state. Some lists include out-of-state practitioners (Oklahoma's
    and West Virginia's registered doctors); they are listed on the state page, not mapped or paged there."""
    return not rec.get('state') or rec['state'] == code


def on_map(code, rec):
    return rec.get('lat') is not None and at_home(code, rec)


def _place_as_published(code, rec):
    if not at_home(code, rec):
        return None
    if rec.get('county'):
        word = SUBDIVISION.get(code, 'County')
        county = re.sub(r'\s+(county|parish|borough)$', '', rec['county'], flags=re.I).strip()
        return ('county', f'{county} {word}', f'{nat.slug(county)}-{word.lower()}')
    if rec.get('city'):
        city = city_name(rec['city'])
        return ('city', city, nat.slug(city))
    return None


# Postal abbreviations some lists use in town names ("Columbia Fls", "Gallatin Gtwy"), spelled out so a
# town gets one page. St, Ft and Mt stay as published: both spellings are common in real town names.
CITY_ABBR = {'fls': 'Falls', 'gtwy': 'Gateway', 'spgs': 'Springs', 'hts': 'Heights', 'jct': 'Junction', 'vly': 'Valley',
             'mtn': 'Mountain', 'ctr': 'Center'}


def city_name(city):
    return re.sub(r'\b(%s)\b\.?' % '|'.join(CITY_ABBR), lambda m: CITY_ABBR[m.group(1).lower()], city, flags=re.I)


def place_page(code, name, place):
    return f'{state_slug(name)}-{place[2]}-cannabis-licenses.html'


def state_page_name(name):
    return f'{state_slug(name)}-cannabis-licenses.html'


def state_link(code, name, ledgers=None):
    """The line a state's main page carries when the state has licensee records."""
    led = (ledgers if ledgers is not None else load_ledgers()).get(code)
    if not led:
        return ''
    n = led['counts']['records']
    return (f'<li><a href="{state_page_name(name)}">Every licensed cannabis business in {nat.esc(name)}</a>: '
            f'{n:,} records from the state’s own lists, with a map</li>')


def status_text(rec):
    if rec.get('active') is False:
        note = rec.get('status_note') or ''
        return 'Inactive' + (f': {rec["status"]}' if rec.get('status') else '') + (f'. {note}' if note else '')
    if rec.get('active') is None:
        return rec.get('status') or 'Status not given'
    return rec.get('status') or 'Active'


def order(rec):
    return ({True: 0, None: 1, False: 2}[rec.get('active')], (rec.get('name') or '').lower())


def cat_label(c):
    return CATEGORIES.get(c, c)


def kinds(rec):
    return ' '.join([rec['category'], *rec.get('also', [])])


def paged_places(code, records):
    spellings = defaultdict(Counter)
    for r in records:
        place = _place_as_published(code, r)
        if place:
            spellings[(place[0], place[2])][place[1]] += 1
    for (kind, slug), labels in spellings.items():  # the most used spelling; ties go to the one with more capitals
        _LABELS[(code, kind, slug)] = sorted(labels, key=lambda s: (-labels[s], s))[0]
    counts = Counter(place_of(code, r) for r in records)
    return {p for p, n in counts.items() if p and n >= MIN_PLACE}


def write_finder_data(ledgers=None):
    """data/licensee-finder/<ST>.json: what the state finder shows, as compact rows."""
    ledgers = ledgers if ledgers is not None else load_ledgers()
    FINDER.mkdir(parents=True, exist_ok=True)
    names = json.loads((ROOT / 'data/state-permissions.json').read_text(encoding='utf-8'))['jurisdictions']
    keep = set()
    for code, led in ledgers.items():
        rows = []
        paged = paged_places(code, led['records'])
        for r in sorted(led['records'], key=order):
            place = place_of(code, r)
            r2 = dict(r, page=place_page(code, names[code], place) if place in paged else state_page_name(names[code]),
                      active={True: 1, False: 0}.get(r.get('active')))
            if not at_home(code, r):
                r2['lat'] = r2['lon'] = None  # listed and searchable, but not a pin on this state's map
            rows.append([r2.get(f) for f in FINDER_FIELDS])
        data = {'state': code, 'updated_on': led.get('updated_on'), 'fields': list(FINDER_FIELDS),
                'categories': CATEGORIES, 'rows': rows}
        path = FINDER / f'{code}.json'
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
        keep.add(path.name)
    for old in FINDER.glob('*.json'):
        if old.name not in keep:
            old.unlink()


def tiles(records):
    c = Counter(r['category'] for r in records)
    items = [(CAT_ICON.get(k, 'tag'), f'{c[k]:,}', cat_label(k).lower()) for k in CATEGORIES if c.get(k)]
    return nat.stat_tiles(items, 'Licenses by kind')


def sources_section(led):
    out = ['<h2 id="sources">Sources</h2><p>Every record here is copied from the list named below on the date shown. '
           'A copy is not a live license check: confirm a license with the regulator before relying on it.</p><ol class="sources">']
    for s in led['sources']:
        out.append(f'<li><a href="{nat.esc(s["landing_url"])}" target="_blank" rel="noopener">{nat.esc(s["title"])}</a> · '
                   f'{nat.esc(s["publisher"])} · retrieved {nat.long_date(s["retrieved_on"])}. '
                   f'<span class="muted">{nat.esc(s.get("kept_rule", ""))} {nat.esc(s.get("limitations", ""))}</span></li>')
    out.append('</ol>')
    return ''.join(out)


def related(code, name):
    """Sister guides, routed by who the visitor is (owner standard)."""
    items = []
    if code == 'OH':
        items.append(f'<li><a href="{nat.OHIO_HOME}/directory.html">OhioWeed.org business directory</a>: Ohio, the Heart of America, '
                     'with its full cannabis business directory, dispensary finder and record clearing.</li>')
    items += [
        '<li><a href="https://guide.vethomeguard.org/">Veteran Resource Guide</a>: veterans and families, plus '
        '<a href="cannabis-veterans.html">what cannabis means for VA benefits</a>.</li>',
        '<li><a href="https://afromaps.org/">Afromaps</a>: Black communities, including business, legal and funding help.</li>',
        '<li><a href="https://mobilitytalk.org/">Mobility Talk</a>: disability help, including getting to a dispensary or a doctor.</li>',
        f'<li><a href="{nat.HELP_GROUPS}/{nat.slug(name)}.html">Support groups in {nat.esc(name)}</a>: NA, Marijuana Anonymous, '
        'SMART Recovery and more, for anyone who wants one (Earth Rules).</li>',
    ]
    return '<h2 id="more-help">More free help</h2><ul>' + ''.join(items) + '</ul>'


def addr(r):
    line = ', '.join(p for p in (r.get('street'), r.get('street2')) if p)
    tail = ' '.join(p for p in (r.get('state'), r.get('zip')) if p)
    return ', '.join(p for p in (line, r.get('city'), tail) if p) or (f'{r["county"]} County' if r.get('county') else '')


def link_cell(r):
    out = []
    if r.get('phone'):
        out.append(f'<a href="tel:{nat.esc(re.sub(r"[^0-9+]", "", r["phone"]))}">{nat.esc(r["phone"])}</a>')
    if r.get('website'):
        label = re.sub(r'^https?://(www\.)?', '', r['website']).rstrip('/')
        out.append(f'<a href="{nat.esc(r["website"])}" target="_blank" rel="noopener nofollow">{nat.esc(label[:40])}</a>')
    return '<br>'.join(out)


def table_row(r, code):
    pin = (f' data-lat="{r["lat"]}" data-lon="{r["lon"]}" data-sub="{nat.esc(addr(r))}"' if on_map(code, r) else '')
    legal = f'<span class="sub">{nat.esc(r["licensee"])}</span>' if r.get('licensee') and r['licensee'] != r['name'] else ''
    kind = nat.esc(r.get('license_type') or cat_label(r['category']))
    off = ' class="lic-off"' if r.get('active') is False else ''
    active = {True: '1', False: '0'}.get(r.get('active'), '')
    return (f'<tr id="{nat.esc(r["id"])}"{off} data-cat="{nat.esc(kinds(r))}" data-active="{active}"{pin}>'
            f'<th scope="row">{nat.esc(r["name"])}{legal}</th><td>{kind}</td>'
            f'<td><span class="st">{nat.esc(status_text(r))}</span></td><td>{nat.esc(addr(r))}</td>'
            f'<td>{nat.esc(r.get("license_number") or "")}</td><td>{link_cell(r)}</td></tr>')


PLACE_JS = ('<script>(function(){var q=document.getElementById("lic-q"),c=document.getElementById("lic-cat"),s=document.getElementById("lic-status"),'
            'n=document.getElementById("lic-count"),t=document.getElementById("lic-table");if(!q||!t)return;var rows=t.tBodies[0].rows;'
            'function run(){var w=q.value.trim().toLowerCase(),k=c.value,a=s.value,hit=0;for(var i=0;i<rows.length;i++){var r=rows[i],'
            'ok=(!w||r.textContent.toLowerCase().indexOf(w)>-1)&&(!k||(" "+r.getAttribute("data-cat")+" ").indexOf(" "+k+" ")>-1)'
            '&&(!a||(a==="on"?r.getAttribute("data-active")!=="0":r.getAttribute("data-active")==="0"));r.hidden=!ok;if(ok)hit++}'
            'n.textContent=hit+" of "+rows.length+" shown"}q.addEventListener("input",run);'
            'function again(){run();q.dispatchEvent(new Event("input"))}c.addEventListener("change",again);s.addEventListener("change",again)})();</script>')


def map_section(table_id, what):
    return (f'<section class="placemap pm-dark" data-table="{table_id}" data-input="lic-q" data-unit="mi" data-noun="license,licenses" '
            f'aria-label="Map of {nat.esc(what)}" hidden>'
            '<div class="pm-tools"><button type="button" class="pm-locate" hidden>Show licenses near me</button><span class="pm-status" role="status"></span></div>'
            f'<div class="pm-body"><div class="pm-mapcol"><div class="pm-map" role="region" aria-label="Map of {nat.esc(what)}. Pins close together are grouped; '
            'every license is also in the table below."></div>'
            '<p class="pm-note">Pins sit on the street address the regulator lists. Map pictures come from OpenStreetMap, which sees your IP address '
            'and which area you look at. Your location, if you share it, stays in this page. <a href="privacy.html#map">Privacy</a></p></div>'
            '<div class="pm-side"><h3 class="pm-head">Closest to the middle of the map</h3><p class="pm-count"></p><ul class="pm-list"></ul></div></div></section>')


def place_body(code, name, place, recs, led):
    label = f'{place[1]}, {name}'
    pinned = sum(1 for r in recs if on_map(code, r))
    cats = sorted({c for r in recs for c in kinds(r).split()}, key=list(CATEGORIES).index)
    options = ''.join(f'<option value="{c}">{nat.esc(cat_label(c))}</option>' for c in cats)
    head = ''.join(f'<th scope="col">{h}</th>' for h in ('Business', 'License type', 'Status', 'Address', 'License number', 'Phone and website'))
    body = [f'<p class="crumbs"><a href="{HUB}">Licensed businesses</a> › <a href="{state_page_name(name)}">{nat.esc(name)}</a> › {nat.esc(place[1])}</p>',
            f'<h1>Licensed cannabis businesses in {nat.esc(label)}</h1>',
            f'<p>{len(recs):,} licenses the state lists in {nat.esc(place[1])}, active ones first. Updated {nat.long_date(led["updated_on"])} '
            f'from the regulator’s own list (sources below). Inactive licenses stay listed as history and say so.</p>',
            tiles(recs),
            '<form class="lic-filters" role="search" onsubmit="return false">'
            '<div><label for="lic-q">Search</label><input id="lic-q" type="search" autocomplete="off" placeholder="Name, street, license number"></div>'
            f'<div><label for="lic-cat">Kind of business</label><select id="lic-cat"><option value="">All kinds</option>{options}</select></div>'
            '<div><label for="lic-status">Status</label><select id="lic-status"><option value="">Active and inactive</option>'
            '<option value="on">Active or pending only</option><option value="off">Inactive only</option></select></div></form>'
            f'<p id="lic-count" class="muted" role="status" aria-live="polite">{len(recs):,} shown</p>']
    if pinned:
        body.append(MAP_ASSETS + map_section('lic-table', f'licensed cannabis businesses in {label}'))
    body.append(f'<div class="scroll" role="region" aria-label="Licenses in {nat.esc(label)}" tabindex="0"><table id="lic-table" class="lic-table">'
                f'<caption>Licensed cannabis businesses in {nat.esc(label)}</caption><thead><tr>{head}</tr></thead><tbody>'
                + ''.join(table_row(r, code) for r in sorted(recs, key=order)) + '</tbody></table></div>')
    body.append(f'<p><a href="{state_page_name(name)}">Search every license in {nat.esc(name)}</a> · <a href="{nat.slug(name)}.html">{nat.esc(name)} cannabis laws</a></p>')
    body.append(related(code, name))
    body.append(sources_section(led))
    return ''.join(body) + PLACE_JS


def state_body(code, name, led, places, unplaced):
    recs = led['records']
    c = led['counts']
    where = 'Ohio, the Heart of America' if code == 'OH' else name
    mapped = sum(1 for r in recs if on_map(code, r))
    away = [r for r in recs if not at_home(code, r)]
    who = (' (doctors registered here who practice elsewhere)' if away and all(r['category'] == 'medical-doctor' for r in away)
           else '')
    away_note = (f' {len(away):,} on the list give an address in another state{who}; they are listed under Other places, '
                 'without a pin.' if away else '')
    types = sorted({r.get('license_type') for r in recs if r.get('license_type')})
    cats = [k for k in CATEGORIES if any(k in kinds(r).split() for r in recs)]
    body = [f'<p class="crumbs"><a href="{HUB}">Licensed businesses</a> › {nat.esc(name)}</p>',
            f'<h1>Licensed cannabis businesses in {nat.esc(where)}</h1>',
            f'<p>{c["records"]:,} licenses and registered organizations from {nat.esc(name)}’s own lists: '
            f'{c["active"]:,} active, {c["inactive"]:,} inactive (kept as history), {c["status_unknown"]:,} pending or not stated. '
            f'Updated {nat.long_date(led["updated_on"])}. {mapped:,} are on the map at their street address; the rest have no '
            f'street address on the state’s list (many cultivation sites, for one).{away_note}</p>', tiles(recs)]
    if code == 'OH':
        body.append(f'<p><strong>Ohio’s full business directory is at <a href="{nat.OHIO_HOME}/directory.html">OhioWeed.org</a></strong>, '
                    'with every dispensary, cultivator, processor and service business the Ohio team has checked.</p>')
    body.append(
        f'<section id="lic-finder" aria-labelledby="find-h"><h2 id="find-h">Find a license</h2>'
        f'<link rel="preload" as="fetch" crossorigin href="../data/licensee-finder/{code}.json" id="lic-src">'
        '<noscript><p>The search needs JavaScript. Every license is also listed on the county and city pages below.</p></noscript>'
        '<form class="lic-filters" role="search" onsubmit="return false" hidden>'
        '<div><label for="f-q">Search</label><input id="f-q" type="search" autocomplete="off" placeholder="Name, city, street, license number"></div>'
        '<div><label for="f-cat">Kind of business</label><select id="f-cat"><option value="">All kinds</option>'
        + ''.join(f'<option value="{k}">{nat.esc(cat_label(k))}</option>' for k in cats) + '</select></div>'
        '<div><label for="f-type">License type</label><select id="f-type"><option value="">All license types</option>'
        + ''.join(f'<option>{nat.esc(t)}</option>' for t in types) + '</select></div>'
        '<div><label for="f-status">Status</label><select id="f-status"><option value="on">Active or pending</option>'
        '<option value="">Active and inactive</option><option value="off">Inactive only</option></select></div>'
        '<div><label for="f-place">County or city</label><select id="f-place"><option value="">Anywhere in the state</option>'
        + ''.join(f'<option value="{nat.esc(page)}">{nat.esc(lbl)}</option>' for _, lbl, (page, _n) in places) + '</select></div></form>'
        '<p id="f-count" class="muted" role="status" aria-live="polite" tabindex="-1"></p><div id="f-wider" hidden></div>'
        + map_section('f-none', f'licensed cannabis businesses in {name}').replace(' data-table="f-none" data-input="lic-q"', ' id="f-map"')
        + '<div class="scroll" role="region" aria-label="Matching licenses" tabindex="0"><table id="f-table" class="lic-table" hidden>'
        f'<caption>Matching licenses in {nat.esc(name)}</caption><thead><tr>'
        + ''.join(f'<th scope="col">{h}</th>' for h in ('Business', 'License type', 'Status', 'Address', 'License number', 'Phone and website'))
        + '</tr></thead><tbody></tbody></table></div><p><button type="button" class="lic-more" id="f-more" hidden>Show more</button></p></section>')
    body.append('<h2 id="places">By county or city</h2><ul class="lic-places">'
                + ''.join(f'<li><a href="{page}">{nat.esc(lbl)}</a> ({n:,})</li>' for _, lbl, (page, n) in places) + '</ul>')
    if unplaced:
        head = ''.join(f'<th scope="col">{h}</th>' for h in ('Business', 'License type', 'Status', 'Address', 'License number', 'Phone and website'))
        body.append(f'<h2 id="other-places">Other places</h2><p>{len(unplaced):,} records in places with fewer than {MIN_PLACE} listings, '
                    f'with no county or city on the state’s list, or with an address outside {nat.esc(name)}.</p>'
                    '<div class="scroll" role="region" aria-label="Records in other places" tabindex="0"><table class="lic-table">'
                    f'<caption>Records in other places in {nat.esc(name)}</caption><thead><tr>{head}</tr></thead><tbody>'
                    + ''.join(table_row(r, code) for r in sorted(unplaced, key=lambda r: (addr(r).split(', ')[-2:-1], order(r)))) + '</tbody></table></div>')
    body.append(f'<p><a href="{nat.slug(name)}.html">{nat.esc(name)} cannabis laws, medical cards and where to buy</a></p>')
    body.append('<h2 id="about-list">About this list</h2><ul>'
                '<li>Each record is one license (or one registered nonprofit, from the IRS list) and keeps the state’s own wording for its type and status.</li>'
                '<li>Records are never deleted. A license that leaves the state’s list is marked inactive with the date it was last listed.</li>'
                '<li>Owner and contact names are not published here. Business phone numbers and websites are, when the state lists them.</li>'
                '<li>No business pays to be listed or ranked. Being listed is not an endorsement or a partnership.</li>'
                f'<li>Something wrong? <a href="{nat.esc(nat.correction_url(name))}">Suggest a correction</a>.</li></ul>')
    body.append(related(code, name))
    body.append(sources_section(led))
    return ''.join(body) + MAP_ASSETS + '<script src="../assets/licensee-finder.js" defer></script>'


def hub_body(ledgers, names):
    total = sum(l['counts']['records'] for l in ledgers.values())
    active = sum(l['counts']['active'] for l in ledgers.values())
    allrecs = [r for l in ledgers.values() for r in l['records']]
    rows = []
    for code, name in sorted(names.items(), key=lambda kv: kv[1]):
        led = ledgers.get(code)
        if not led:
            continue
        c = led['counts']
        top = ', '.join(f'{n:,} {cat_label(k).lower()}' for k, n in sorted(c['by_category'].items(), key=lambda kv: -kv[1])[:3])
        rows.append(f'<tr><th scope="row"><a href="{state_page_name(name)}">{nat.esc(name)}</a></th><td>{c["records"]:,}</td>'
                    f'<td>{c["active"]:,}</td><td>{nat.esc(top)}</td><td>{nat.long_date(led["updated_on"])}</td></tr>')
    missing = [name for code, name in sorted(names.items(), key=lambda kv: kv[1]) if code not in ledgers]
    return ('<p class="crumbs"><a href="index.html">Home</a> › Licensed businesses</p>'
            f'<h1>Licensed cannabis businesses, state by state</h1>'
            f'<p>{total:,} records from {len(ledgers)} states’ own license lists and the IRS list of tax-exempt organizations, '
            f'{active:,} of them active. Every record names the list it came from and the day it was copied. Inactive licenses stay as history.</p>'
            + tiles(allrecs) +
            '<div class="scroll" role="region" aria-label="States with license lists" tabindex="0"><table><caption>States with license lists</caption>'
            '<thead><tr><th scope="col">State</th><th scope="col">Records</th><th scope="col">Active</th><th scope="col">Most common</th>'
            f'<th scope="col">Updated</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
            + (f'<h2 id="not-yet">Not listed yet</h2><p>{nat.esc(", ".join(missing))}. Some states publish no list anyone can download, '
               'and some turned our requests away; those are noted on the coverage page and never filled from other websites.</p>' if missing else '')
            + '<p><a href="index.html#map">Cannabis laws in every state</a></p>')


def pages():
    names = json.loads((ROOT / 'data/state-permissions.json').read_text(encoding='utf-8'))['jurisdictions']
    ledgers = load_ledgers()
    out = {}
    if not ledgers:
        return out
    out[HUB] = nat.shell('Licensed cannabis businesses in every state',
                         'Every cannabis license the states publish, with status, address and a map, copied from each regulator’s own list.',
                         hub_body(ledgers, names), HUB, 'licensed businesses', css=CSS,
                         ld=[nat.breadcrumbs([('Home', 'index.html')], HUB, 'Licensed businesses')])
    for code, led in ledgers.items():
        name = names[code]
        groups = defaultdict(list)
        unplaced = []
        paged = paged_places(code, led['records'])
        for r in led['records']:
            p = place_of(code, r)
            if p in paged:
                groups[p].append(r)
            else:
                unplaced.append(r)
        places = []
        for p in sorted(groups, key=lambda p: (p[0] != 'county', p[1].lower())):
            page = place_page(code, name, p)
            places.append((p[2], p[1], (page, len(groups[p]))))
            title = f'Licensed cannabis businesses in {p[1]}, {name}'
            out[page] = nat.shell(title, f'{len(groups[p]):,} cannabis licenses in {p[1]}, {name}, from the state’s own list: status, address, '
                                  'license number and a map.', place_body(code, name, p, groups[p], led), page, name, css=CSS,
                                  ld=[nat.breadcrumbs([('Licensed businesses', HUB), (name, state_page_name(name))], page, p[1])])
        page = state_page_name(name)
        where = 'Ohio, the Heart of America' if code == 'OH' else name
        out[page] = nat.shell(f'Licensed cannabis businesses in {where}',
                              f'Search {led["counts"]["records"]:,} cannabis licenses in {name}: dispensaries, growers, processors, labs and more, '
                              'with status and a map, from the state’s own list.',
                              state_body(code, name, led, places, unplaced), page, name, css=CSS,
                              ld=[nat.breadcrumbs([('Licensed businesses', HUB)], page, name)])
    return out

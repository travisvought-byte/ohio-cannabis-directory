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
import math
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
                 'street', 'city', 'county', 'zip', 'lat', 'lon', 'phone', 'website', 'page', 'store')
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
                      active={True: 1, False: 0}.get(r.get('active')), store=store_names().get(r['id']))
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


def store_link(r):
    """The business name, linked to its own store page when it has one."""
    page = store_names().get(r['id'])
    return f'<a href="{page}">{nat.esc(r["name"])}</a>' if page else nat.esc(r['name'])


def table_row(r, code):
    pin = (f' data-lat="{r["lat"]}" data-lon="{r["lon"]}" data-sub="{nat.esc(addr(r))}"' if on_map(code, r) else '')
    legal = f'<span class="sub">{nat.esc(r["licensee"])}</span>' if r.get('licensee') and r['licensee'] != r['name'] else ''
    kind = nat.esc(r.get('license_type') or cat_label(r['category']))
    off = ' class="lic-off"' if r.get('active') is False else ''
    active = {True: '1', False: '0'}.get(r.get('active'), '')
    return (f'<tr id="{nat.esc(r["id"])}"{off} data-cat="{nat.esc(kinds(r))}" data-active="{active}"{pin}>'
            f'<th scope="row">{store_link(r)}{legal}</th><td>{kind}</td>'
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
    body.append(f'<p><a href="{nat.slug(name)}.html">{nat.esc(name)} cannabis laws, medical cards and where to buy</a> · {market_links(code, name)}</p>')
    body.append('<h2 id="about-list">About this list</h2><ul>'
                '<li>Each record is one license (or one registered nonprofit, from the IRS list) and keeps the state’s own wording for its type and status.</li>'
                '<li>Records are never deleted. A license that leaves the state’s list is marked inactive with the date it was last listed.</li>'
                '<li>Owner and contact names are not published here. Business phone numbers and websites are, when the state lists them.</li>'
                '<li>No business pays to be listed or ranked. Being listed is not an endorsement or a partnership.</li>'
                f'<li>Something wrong? <a href="{nat.esc(nat.correction_url(name))}">Suggest a correction</a>.</li></ul>')
    body.append(related(code, name))
    body.append(sources_section(led))
    return ''.join(body) + MAP_ASSETS + '<script src="../assets/licensee-finder.js" defer></script>'


def market_links(code, name):
    """To the license marketplace: this state's listings, and its transfer rules when they've been read."""
    out = f'<a href="cannabis-licenses-for-sale.html?state={code}">{nat.esc(name)} licenses for sale and wanted</a>'
    if (ROOT / f'data/license-transfer-rules/{code}.json').exists():
        out += f' · <a href="{nat.slug(name)}-cannabis-license-transfer.html">Can a license in {nat.esc(name)} be sold?</a>'
    return out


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
            + '<p><a href="index.html#map">Cannabis laws in every state</a> · <a href="cannabis-licenses-for-sale.html">Licenses for sale and wanted</a> · '
              '<a href="cannabis-license-check.html">Check a license and whether it can be sold</a></p>')



# ---------------------------------------------------------------------------------------------------------------
# One page per dispensary location (December 21, 2026). Dispensaries are the records people search for most, so
# every dispensary the state lists at a street address gets its own page: name, street address, phone, hours when
# the list gives them, license number and type, the list it came from with the date it was copied, a map link on
# the street address, the nearest other dispensaries, and Store structured data. A record whose list gives no
# street address (Alaska, Florida, Montana, Nevada and South Dakota publish none) stays on its county, city or
# state page only. Ohio's dispensaries are not in the Ohio ledger: Ohio's own store pages are built on
# OhioWeed.org from the state's dispensary map.
# ---------------------------------------------------------------------------------------------------------------
STORE_CSS_FILE = ROOT / 'assets/reefer-pages.css'  # the site's shared styles, linked by the store pages instead of inlined
STORE_CSS_HREF = '../assets/reefer-pages.css'
NEARBY = 5
HOURS_KEYS = ('hours_of_operation', 'Store hours', 'Hours', 'Dispensing Site Hours')  # the hours column each list uses
STORE_EXTRA_CSS = ('.store-facts{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:6px 18px;margin:12px 0 18px;max-width:760px}'
                   '.store-facts dt{font-weight:700}.store-facts dd{margin:0}.store-acts{display:flex;flex-wrap:wrap;gap:10px;margin:12px 0 4px;padding:0;list-style:none}'
                   '.store-acts a{display:inline-flex;align-items:center;gap:8px;min-height:44px;padding:8px 14px;border:2px solid var(--green2);'
                   'border-radius:10px;font-weight:700;text-decoration:none}.store-acts svg{width:20px;height:20px}'
                   '.store-off{border-left:5px solid #9a3b1d;padding:8px 14px;background:var(--note);max-width:70ch}'
                   '.store-near li{margin:0 0 6px}@media(max-width:560px){.store-facts{grid-template-columns:1fr}.store-facts dt{margin-top:6px}}')


def is_store(code, rec):
    """A dispensary the state lists at a street address in the state."""
    return ((rec.get('category') == 'dispensary' or 'dispensary' in rec.get('also', []))
            and bool(rec.get('street')) and at_home(code, rec))


def real_point(rec):
    """Coordinates of the street address itself: from the regulator, or the Census geocoder's street match."""
    return rec.get('lat') is not None and rec.get('lon') is not None and rec.get('geo') in ('regulator', 'census')


@functools.lru_cache(maxsize=1)
def store_names():
    """{record id: page name} for every store page. A name and town shared by more than one record gets each
    one's street on the end (or its record id, when the streets match too), so no page depends on the order the
    records came in."""
    names = json.loads((ROOT / 'data/state-permissions.json').read_text(encoding='utf-8'))['jurisdictions']
    out = {}
    for code, led in load_ledgers().items():
        groups = defaultdict(list)
        for r in led['records']:
            if is_store(code, r):
                base = '-'.join(p for p in (nat.slug(r['name'])[:60].strip('-'), nat.slug(city_name(r.get('city') or ''))) if p)
                groups[f'{state_slug(names[code])}-dispensary-{base}'].append(r)
        for base, recs in groups.items():
            tails = [''] if len(recs) == 1 else ['-' + nat.slug(r['street'])[:40].strip('-') for r in recs]
            if len(set(tails)) < len(recs):
                tails = ['-' + nat.slug(r['id'].split('-', 2)[-1]) for r in recs]
            for r, tail in zip(recs, tails):
                out[r['id']] = f'{base}{tail}.html'
        assert len(set(out.values())) == len(out), f'{code}: two store pages share a name'
    return out


def miles(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a['lat'], a['lon'], b['lat'], b['lon']))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))


def nearby(code, rec, stores):
    """The closest other open (not inactive) dispensaries in the state, straight-line, or others in the same town."""
    others = [s for s in stores if s['id'] != rec['id'] and s.get('active') is not False]
    if real_point(rec):
        pts = sorted(((miles(rec, s), s) for s in others if real_point(s)), key=lambda x: (x[0], x[1]['name'].lower()))
        return pts[:NEARBY], 'distance'
    town = city_name(rec.get('city') or '').lower()
    same = sorted((s for s in others if city_name(s.get('city') or '').lower() == town), key=lambda s: s['name'].lower())
    return [(None, s) for s in same[:NEARBY]], 'town'


def hours_of(rec):
    extra = rec.get('extra') or {}
    return next((extra[k].strip() for k in HOURS_KEYS if (extra.get(k) or '').strip()), '')


def map_links(rec):
    from urllib.parse import quote
    q = quote(addr(rec))
    return (f'https://www.google.com/maps/search/?api=1&query={q}',
            f'https://www.openstreetmap.org/search?query={q}')


def store_sources(rec, led):
    by_id = {s['id']: s for s in led['sources'] if s.get('id')}
    lists = rec.get('lists') or {rec['source_id']: led['updated_on']}
    out = []
    for sid, day in sorted(lists.items(), key=lambda kv: (kv[0] != rec.get('source_id'), kv[0])):
        s = by_id.get(sid)
        if s:
            out.append((s, day))
    return out


def store_ld(code, rec, page, website):
    url = nat.page_url(page)
    biz = {'@type': 'Store', '@id': url + '#store', 'name': rec['name'], 'url': url,
           'address': {'@type': 'PostalAddress', 'streetAddress': ', '.join(p for p in (rec.get('street'), rec.get('street2')) if p),
                       'addressLocality': rec.get('city') or '', 'addressRegion': code, 'postalCode': rec.get('zip') or '',
                       'addressCountry': 'US'}}
    biz['address'] = {k: v for k, v in biz['address'].items() if v}
    if rec.get('licensee') and rec['licensee'] != rec['name']:
        biz['legalName'] = rec['licensee']
    if rec.get('phone'):
        biz['telephone'] = rec['phone']
    if real_point(rec):
        biz['geo'] = {'@type': 'GeoCoordinates', 'latitude': rec['lat'], 'longitude': rec['lon']}
    if website:
        biz['sameAs'] = [website]
    if rec.get('license_number'):
        biz['identifier'] = {'@type': 'PropertyValue', 'propertyID': 'State cannabis license number', 'value': rec['license_number']}
    return biz


def store_labels(code, name, stores):
    """{record id: (heading, title, description)}, each one different from every other page's. A store is named with
    its town and state; two stores of one name in one town add the street, and two records at the same street add
    the license number (or the record id)."""
    def parts(r, level):
        town = city_name(r.get('city') or '')
        bits = [r['name']] + ([', '.join(p for p in (r.get('street'), r.get('street2')) if p)] if level >= 1 else []) + ([town] if town else [])
        tag = (f' (license {r["license_number"]})' if r.get('license_number') else f' (record {r["id"]})') if level >= 2 else ''
        return bits, tag
    level = {r['id']: 0 for r in stores}
    for step in (1, 2):
        seen = Counter(', '.join(parts(r, level[r['id']])[0]) + parts(r, level[r['id']])[1] for r in stores)
        for r in stores:
            bits, tag = parts(r, level[r['id']])
            if seen[', '.join(bits) + tag] > 1:
                level[r['id']] = step
    out = {}
    for r in stores:
        bits, tag = parts(r, level[r['id']])
        heading = ', '.join(bits + [code]) + tag
        title = ', '.join(bits + [name]) + tag + ': licensed dispensary'
        desc = (f'{r["name"]}{tag} at {addr(r)}: ' + ('phone, ' if r.get('phone') else '') + ('hours, ' if hours_of(r) else '')
                + f'license {r["license_number"] + ", " if r.get("license_number") else "details, "}status, a map link and nearby dispensaries, '
                f'from {name}’s own license list.')
        out[r['id']] = (heading, title, desc)
    return out


def store_body(code, name, rec, led, stores, pages, place_link, heading):
    where = 'Ohio, the Heart of America' if code == 'OH' else name
    full = addr(rec)
    gmap, osm = map_links(rec)
    hours = hours_of(rec)
    kind = rec.get('license_type') or cat_label(rec['category'])
    srcs = store_sources(rec, led)
    checked = max(day for _, day in srcs) if srcs else led['updated_on']
    crumbs = [f'<a href="{HUB}">Licensed businesses</a>', f'<a href="{state_page_name(name)}">{nat.esc(name)}</a>']
    if place_link:
        crumbs.append(f'<a href="{place_link[0]}">{nat.esc(place_link[1])}</a>')
    body = [f'<p class="crumbs">{" › ".join(crumbs)} › {nat.esc(rec["name"])}</p>', f'<h1>{nat.esc(heading)}</h1>',
            f'<div class="answer"><p><strong>{nat.esc(kind)}</strong> at {nat.esc(full)}.</p>'
            f'<p>Status on the state’s list: {nat.esc(status_text(rec))}. Copied from the regulator’s own list, retrieved {nat.long_date(checked)}.</p></div>']
    if rec.get('active') is False:
        body.append(f'<p class="store-off">The state lists this license as inactive, so this store may be closed. '
                    f'It stays here as history. Nearby dispensaries with active or pending licenses are listed below.</p>')
    acts = [f'<li><a href="{nat.esc(gmap)}" target="_blank" rel="noopener">{nat.icon("pin")}Open the address in Google Maps</a></li>',
            f'<li><a href="{nat.esc(osm)}" target="_blank" rel="noopener">{nat.icon("pin")}Open it in OpenStreetMap</a></li>']
    if rec.get('phone'):
        acts.insert(0, f'<li><a href="tel:{nat.esc(re.sub(r"[^0-9+]", "", rec["phone"]))}">{nat.icon("phone")}Call {nat.esc(rec["phone"])}</a></li>')
    body.append('<ul class="store-acts" aria-label="Call or get directions">' + ''.join(acts) + '</ul>')
    facts = [('Address', nat.esc(full))]
    if rec.get('county'):
        facts.append(('County', nat.esc(re.sub(r'\s+(county|parish|borough)$', '', rec['county'], flags=re.I)) + ' ' + SUBDIVISION.get(code, 'County')))
    if rec.get('phone'):
        facts.append(('Phone', nat.esc(rec['phone'])))
    if rec.get('website'):
        label = re.sub(r'^https?://(www\.)?', '', rec['website']).rstrip('/')
        facts.append(('Website', f'<a href="{nat.esc(rec["website"])}" target="_blank" rel="noopener nofollow">{nat.esc(label[:60])}</a>'))
    if hours:
        facts.append(('Hours on the state’s list', nat.esc(hours).replace('; ', '<br>')))
    facts.append(('License type', nat.esc(kind)))
    if rec.get('license_number'):
        facts.append(('License number', nat.esc(rec['license_number'])))
    facts.append(('Status', nat.esc(status_text(rec))))
    operating = ((rec.get('extra') or {}).get('operational_status') or '').strip()  # New York says whether the store is open yet
    if operating:
        facts.append(('Operating status on the state’s list', nat.esc(operating)))
    for key, label in (('issued', 'Issued'), ('opened', 'Opened'), ('expires', 'Expires')):
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', rec.get(key) or ''):
            facts.append((label, nat.long_date(rec[key])))
    if rec.get('licensee') and rec['licensee'] != rec['name']:
        facts.append(('License holder', nat.esc(rec['licensee'])))
    if rec.get('dba') and rec['dba'] not in (rec['name'], rec.get('licensee')):
        facts.append(('Doing business as', nat.esc(rec['dba'])))
    if rec.get('ein'):
        facts.append(('EIN', nat.esc(rec['ein'])))
    body.append(nat.icon_heading(2, 'details', 'Store details', 'bag')
                + '<dl class="store-facts">' + ''.join(f'<dt>{k}</dt><dd>{v}</dd>' for k, v in facts) + '</dl>'
                '<p class="muted">Hours, menus and prices change. Call the store before you go. Being listed is not an endorsement, '
                'and no business pays to be listed.</p>')
    near, how = nearby(code, rec, stores)
    if near:
        head = ('Nearest other dispensaries' if how == 'distance' else f'Other dispensaries in {nat.esc(city_name(rec.get("city") or ""))}')
        items = []
        for d, s in near:
            dist = f', about {d:.1f} miles' if d is not None else ''
            items.append(f'<li><a href="{pages[s["id"]]}">{nat.esc(s["name"])}</a>: {nat.esc(addr(s))}{dist}</li>')
        body.append(nat.icon_heading(2, 'nearby', head, 'pin') + '<ul class="store-near">' + ''.join(items) + '</ul>'
                    + ('<p class="muted">Straight-line miles between the street addresses. Driving distance is longer.</p>' if how == 'distance' else ''))
    more = [f'<a href="{state_page_name(name)}">Search every license in {nat.esc(name)}</a>']
    if place_link:
        more.insert(0, f'<a href="{place_link[0]}">Every license in {nat.esc(place_link[1])}</a>')
    more.append(f'<a href="{nat.slug(name)}.html">{nat.esc(where)} cannabis laws, medical cards and where to buy</a>')
    body.append('<p>' + ' · '.join(more) + '</p>')
    body.append(store_related(code, name))
    out = ['<h2 id="sources">Sources</h2><p>This page is copied from the list named below on the date shown. '
           'A copy is not a live license check: the regulator’s own list is the record.</p><ol class="sources">']
    for s, day in srcs:
        out.append(f'<li><a href="{nat.esc(s["landing_url"])}" target="_blank" rel="noopener">{nat.esc(s["title"])}</a> · '
                   f'{nat.esc(s["publisher"])} · retrieved {nat.long_date(day)}. <span class="muted">{nat.esc(s.get("limitations", ""))}</span></li>')
    out.append(f'</ol><p class="muted">Something wrong? <a href="{nat.esc(nat.correction_url(name))}">Suggest a correction</a>.</p>')
    body.append(''.join(out))
    return ''.join(body)


def store_related(code, name):
    """Sister guides, routed by who the visitor is (owner standard)."""
    return ('<h2 id="more-help">More free help</h2><ul>'
            '<li><a href="https://guide.vethomeguard.org/">Veteran Resource Guide</a>: veterans and families, plus '
            '<a href="cannabis-veterans.html">what cannabis means for VA benefits</a>.</li>'
            '<li><a href="https://mobilitytalk.org/">Mobility Talk</a>: disability help, including getting to a dispensary or a doctor.</li>'
            '<li><a href="https://afromaps.org/">Afromaps</a>: Black communities, including business, legal and funding help.</li>'
            '<li><a href="https://ninas-map.com/">Nina’s Map</a>: Native and Indigenous people.</li>'
            '<li><a href="https://www.yogamomtalk.com/">Yoga Mom Talk</a>: moms, parents and families.</li>'
            '<li><a href="https://www.findbingo.org/">Find Bingo</a>: bingo games and senior centers near you.</li>'
            f'<li><a href="{nat.HELP_GROUPS}/{nat.slug(name)}.html">Support groups in {nat.esc(name)}</a>: NA, Marijuana Anonymous, '
            'SMART Recovery and more, for anyone who wants one (Earth Rules).</li></ul>')


def link_styles(page):
    """Swap the shell's inline copy of the site's styles for the shared stylesheet, so thousands of store pages do
    not each carry it. The page's own small styles stay inline."""
    inline = '<style>' + nat.CSS
    assert page.count(inline) == 1, 'the page shell no longer starts its styles with the site CSS'
    return page.replace(inline, f'<link rel="stylesheet" href="{STORE_CSS_HREF}"><style>', 1)


def write_store_css():
    STORE_CSS_FILE.write_text(nat.CSS, encoding='utf-8')


_STORE_CACHE = {}  # ORIGIN -> built store pages; each later call shares the same page text, so tests that build
                  # the national site many times hold one copy of these thousands of pages, not one per build


def store_pages(ledgers, names):
    if nat.ORIGIN in _STORE_CACHE:
        return dict(_STORE_CACHE[nat.ORIGIN])
    pages = store_names()
    out = {}
    for code, led in ledgers.items():
        name = names[code]
        stores = [r for r in led['records'] if r['id'] in pages]
        if not stores:
            continue
        paged = paged_places(code, led['records'])
        labels = store_labels(code, name, stores)
        for r in stores:
            page = pages[r['id']]
            p = place_of(code, r)
            place_link = (place_page(code, name, p), p[1]) if p in paged else None
            heading, title, desc = labels[r['id']]
            trail = [('Licensed businesses', HUB), (name, state_page_name(name))] + ([(place_link[1], place_link[0])] if place_link else [])
            ld = [nat.breadcrumbs(trail, page, r['name'])]
            if r.get('active') is not False:
                ld.append(store_ld(code, r, page, r.get('website')))
            out[page] = link_styles(nat.shell(title, desc, store_body(code, name, r, led, stores, pages, place_link, heading), page, name,
                                              css=STORE_EXTRA_CSS, ld=ld))
    _STORE_CACHE[nat.ORIGIN] = out
    return dict(out)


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
    stores = store_pages(ledgers, names)
    clash = sorted(set(stores) & set(out))
    assert not clash, f'store pages would overwrite: {clash[:5]}'
    out.update(stores)
    return out

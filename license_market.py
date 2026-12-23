"""Cannabis licenses for sale, wanted and looking for a partner: the license marketplace on the-reefer.com
(owner direction, December 22, 2026).

  cannabis-licenses-for-sale.html                 the listings, with filters (honest empty state when there are none)
  cannabis-license-listing-<id>.html              one page per live listing
  post-cannabis-license.html                      the form: for sale, wanted, operating partner, court sale
  cannabis-license-check.html                     look a license up on the state's own list, with the sale rules that touch it
  cannabis-license-marketplace-rules.html         how a listing is checked, what a check proves and what it does not, ground rules
  cannabis-license-brokers.html                   broker profiles, how to join, and where brokers need a license
  cannabis-license-transfer-rules.html            every researched state side by side
  <state>-cannabis-license-transfer.html          that state's transfer rules, with the source of each

Data: data/license-market.json (listings, brokers, the paid switch), data/license-transfer-rules/<ST>.json,
data/license-broker-law.json. data/license-check/<ST>.json is generated here from the licensee ledgers.

Rules that keep this a publisher and not a broker (architecture/LICENSE_MARKET.md): sellers' words run as written, their own
contact details are shown, nobody is matched or introduced, no price or deal advice, no real estate in a listing, no fee
tied to a sale. Nothing here takes money while data/license-market.json has paid.on = false.
"""
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MARKET_FILE = ROOT / 'data/license-market.json'
RULES = ROOT / 'data/license-transfer-rules'
BROKER_LAW = ROOT / 'data/license-broker-law.json'
CHECK = ROOT / 'data/license-check'

MARKET, POST, LOOKUP = 'cannabis-licenses-for-sale.html', 'post-cannabis-license.html', 'cannabis-license-check.html'
HOW, BROKERS, TRANSFER = 'cannabis-license-marketplace-rules.html', 'cannabis-license-brokers.html', 'cannabis-license-transfer-rules.html'
FIRST = ('MN', 'OH')  # the two launch states lead every list of states
RULES_UPDATED = '2026-12-22'  # change it whenever the marketplace rules page changes
JS_VERSION = '20261223'
EMAIL = 'travis@vethomeguard.org'  # the owner's contact for his own work, the same one the compliance review uses

KINDS = {'sale': ('For sale', 'tag'), 'wanted': ('Wanted', 'megaphone'), 'partner': ('Operating partner', 'people'), 'court': ('Court or receiver sale', 'gavel')}
TYPES = {'retail': 'Retail or dispensary', 'micro': 'Microbusiness', 'mezzo': 'Mezzobusiness or vertical', 'cultivation': 'Cultivation',
         'manufacturing': 'Processing or manufacturing', 'delivery': 'Delivery', 'transport': 'Transport', 'wholesale': 'Wholesale or distribution',
         'testing': 'Testing lab', 'event': 'Events', 'hemp': 'Hemp or hemp edibles', 'other': 'Other'}
INCLUDES = {'company': 'The company that holds the license', 'license': 'The license, where the state lets it move', 'equipment': 'Equipment', 'brand': 'Brand and website',
            'inventory': 'Inventory, where the state allows it', 'operating': 'An operating business'}
STAGE = {'operating': 'Open and operating', 'built': 'Built, not open yet', 'unbuilt': 'Licensed, not built', 'closed': 'Closed, license still active'}
VERDICT = {'yes': ('Yes, with approval', 'yes'), 'limited': ('Yes, with real limits', 'depends'), 'no': ('No', 'no'), 'unclear': ('Not settled', 'depends')}
SKIP_CATEGORIES = {'medical-doctor', 'lawyer', 'expungement', 'advocacy', 'trade-association', 'ancillary'}
DATE = re.compile(r'^20\d\d-\d\d-\d\d$')
PRIVATE = {'license_number', 'business_name'}  # never stored for a confidential listing: this repository is public


# ---------------------------------------------------------------- data

def load_market(path=None):
    data = json.loads(Path(path or MARKET_FILE).read_text(encoding='utf-8'))
    problems = check_market(data)
    if problems:
        raise SystemExit('data/license-market.json:\n' + '\n'.join(problems))
    return data


def check_market(data):
    """Everything a listing must have before a page is built from it. Returns the problems found."""
    out, seen = [], set()
    days = data['listing_days']
    for x in data['listings']:
        w = x.get('id', '?')
        def bad(msg):
            out.append(f'{w}: {msg}')
        if not re.fullmatch(r'[a-z0-9-]{4,40}', w) or w in seen:
            bad('id must be new, lower case letters, numbers and dashes')
        seen.add(w)
        if x.get('kind') not in KINDS:
            bad('unknown kind')
        if x.get('status') not in ('live', 'ended'):
            bad('status is live or ended')
        if not x.get('states') or any(not re.fullmatch('[A-Z]{2}', s) for s in x.get('states', [])):
            bad('states')
        if any(t not in TYPES for t in x.get('types') or ['?']):
            bad('types')
        for k, top in (('headline', 110), ('body', 2500), ('area', 80), ('price_note', 160)):
            if len(x.get(k) or '') > top:
                bad(f'{k} is over {top} characters')
        if not x.get('headline') or not x.get('body'):
            bad('headline and body are required')
        c = x.get('contact') or {}
        if not c.get('role') or not (c.get('email') or c.get('phone') or c.get('url')):
            bad('contact needs a role and one way to reach the poster directly')
        if c.get('url') and not c['url'].startswith('https://'):
            bad('contact url must be https')
        for k in ('posted_on', 'confirmed_on', 'until'):
            if not DATE.match(x.get(k) or ''):
                bad(f'{k} date')
        if not out or not out[-1].startswith(w):
            if (date.fromisoformat(x['until']) - date.fromisoformat(x['confirmed_on'])).days > days:
                bad(f'runs more than {days} days past the last confirmation')
        if x.get('confidential') and PRIVATE & {k for k in x if x[k]}:
            bad('confidential listing carries the name or license number; this file is public')
        checks = x.get('checks') or {}
        if x.get('kind') in ('sale', 'partner', 'court'):
            s, h = checks.get('state_list') or {}, checks.get('holder') or {}
            if not (s.get('list') and str(s.get('url', '')).startswith('https://') and DATE.match(s.get('checked_on') or '') and s.get('status')):
                bad('no state-list check (list, url, status, checked_on)')
            if not (h.get('how') and DATE.match(h.get('on') or '')):
                bad('the license holder has not confirmed the listing (how, on)')
        if c.get('role') == 'Broker':
            b = checks.get('broker') or {}
            if not (b.get('authority_on') and DATE.match(b['authority_on'])):
                bad('broker listing without the holder’s written authority')
    for b in data['brokers']:
        w = b.get('id', '?')
        if not b.get('accepted_on'):
            out.append(f'broker {w}: listed only after they accept')
        for lic in b.get('licenses', []):
            if not (lic.get('state') and lic.get('number') and str(lic.get('url', '')).startswith('https://') and DATE.match(lic.get('checked_on') or '')):
                out.append(f'broker {w}: license needs state, number, url and checked_on')
    paid = data['paid']
    if not paid['on'] and any(p.get('price') or p.get('pay_url') for p in paid['plans']):
        out.append('paid is off: prices and pay links stay out of this public file until the owner sets them')
    if paid['on'] and any(not (p.get('name') and p.get('price') and str(p.get('pay_url', '')).startswith('https://')) for p in paid['plans']):
        out.append('paid is on: every plan needs a name, price and https pay_url')
    return out


def load_rules():
    out = {}
    for f in sorted(RULES.glob('*.json')):
        d = json.loads(f.read_text(encoding='utf-8'))
        out[d['state']] = d
    return out


def in_order(codes, names):
    return sorted(codes, key=lambda c: (FIRST.index(c) if c in FIRST else len(FIRST), names[c]))


def rules_page_name(nat, name):
    return f'{nat.slug(name)}-cannabis-license-transfer.html'


def state_link(nat, code, name):
    """The line a state's main page carries."""
    if not (RULES / f'{code}.json').exists():
        return ''
    return (f'<li><a href="{rules_page_name(nat, name)}">Buying or selling a cannabis license in {nat.esc(name)}</a>: who has to approve it, what it costs and '
            f'what can’t be sold, plus <a href="{MARKET}?state={code}">licenses for sale and wanted</a></li>')


# ---------------------------------------------------------------- the license check: compact copies of the state lists

CHECK_FIELDS = ('number', 'name', 'licensee', 'type', 'status', 'active', 'city', 'county', 'issued', 'expires', 'flags', 'until', 'source')
FLAGS = {
    'inactive': 'The state lists this license as inactive, so there may be nothing left to sell. Ask the regulator before you go further.',
    'mn-hemp': 'Minnesota law says a lower-potency hemp edible license may not be transferred. A buyer applies for a new one instead.',
    'mn-se': 'Minnesota’s list marks this as a social equity license. For three years from the date it was issued it can go only to another verified social equity buyer.',
    'mn-se-past': 'Minnesota’s list marks this as a social equity license issued more than three years ago. It can go to any qualified buyer, with Division of Social Equity review.',
    'mn-uncapped': 'Minnesota’s transfer statute names only cultivator, manufacturer, retailer and mezzobusiness licenses for general holders. For this type, get the Office of Cannabis Management’s answer in writing first.',
    'ny-caurd': 'This is a conditional (CAURD) license. For four years a justice-involved owner has to keep control, so most sales can’t go through before then.',
    'ny-see': 'New York’s list gives a social and economic equity category for this license. In the first three years it can go only to another qualified equity buyer.',
    'il-se': 'Illinois’s list marks this as a social equity lottery award. Sold within five years to a buyer who does not qualify, the buyer repays waived fees, the state loan balance and any grants.',
    'wa-se': 'This is a Washington social equity license. It can’t move in its first year, and through year five it can go only to another qualified applicant.',
    'oh-map': 'Ohio’s map calls every store on it active. Confirm the certificate of operation with the Division of Cannabis Control before you sign anything.',
}
MN_CAPPED = {'Cultivator', 'Manufacturer', 'Retail', 'Mezzobusiness'}


def add_years(day, n):
    y, m, d = map(int, day.split('-'))
    return f'{y + n}-{m:02d}-{28 if (m, d) == (2, 29) else d:02d}'


def flags_for(code, r, as_of):
    """(flag names, date the first one ends) from what the state's own record says. Nothing is guessed."""
    out, until, extra, kind = [], '', r.get('extra') or {}, r.get('license_type') or ''
    if r.get('active') is False:
        out.append('inactive')
    if code == 'MN':
        if kind.startswith('LPHE'):
            out.append('mn-hemp')
        elif extra.get('Social Equity Classified') == 'Yes' and r.get('issued'):
            end = add_years(r['issued'], 3)
            out.append('mn-se' if end > as_of else 'mn-se-past')
            until = end if end > as_of else ''
        elif kind not in MN_CAPPED:
            out.append('mn-uncapped')
    if code == 'NY':
        if 'Conditional Retail' in kind:
            out.append('ny-caurd')
        elif extra.get('see_category'):
            out.append('ny-see')
    if code == 'IL' and extra.get('Social Equity Lottery Award') == 'Yes':
        out.append('il-se')
    if code == 'WA' and 'Social Equity' in kind:
        out.append('wa-se')
    return out, until


def check_data(ledgers=None):
    """{state: compact lookup} from the ledgers, plus Ohio's dispensaries from the state's own map."""
    import licensee_pages
    ledgers = ledgers if ledgers is not None else licensee_pages.load_ledgers()
    out = {}
    for code, led in ledgers.items():
        by_id = {s['id']: s for s in led['sources'] if s.get('id')}
        order, rows, once = [], [], set()
        for r in led['records']:
            if r['category'] in SKIP_CATEGORIES or 'exempt organization' in (r.get('license_type') or ''):
                continue
            sid = r['source_id']
            if sid not in order:
                order.append(sid)
            flags, until = flags_for(code, r, led['updated_on'])
            row = [r.get('license_number') or '', r['name'], r['licensee'] if r.get('licensee') and r['licensee'] != r['name'] else '',
                         r.get('license_type') or licensee_pages.cat_label(r['category']), r.get('status') or '',
                         {True: 1, False: 0}.get(r.get('active')), r.get('city') or '', r.get('county') or '',
                         r.get('issued') or '', r.get('expires') or '', flags, until, order.index(sid)]
            if tuple(map(str, row)) not in once:  # a list with one line per site repeats the license
                once.add(tuple(map(str, row)))
                rows.append(row)
        if rows:
            seen = {sid: max((r['lists'].get(sid, '') for r in led['records'] if r.get('lists')), default='') for sid in order}
            out[code] = {'state': code, 'fields': list(CHECK_FIELDS), 'rows': sorted(rows, key=lambda r: (r[1].lower(), r[0])),
                         'sources': [{'title': by_id[s]['title'], 'publisher': by_id[s]['publisher'], 'url': by_id[s]['landing_url'],
                                      'on': seen[s] or by_id[s]['retrieved_on']} for s in order]}
    oh = json.loads((ROOT / 'data/sources/ohio-dispensaries.json').read_text(encoding='utf-8'))
    rows = []
    for f in oh['response']['features']:
        a = f['attributes']
        if a.get('user_licen'):
            legal, trade = (a.get('user_busin') or '').strip(), (a.get('user_dispe') or '').strip()
            rows.append([a['user_licen'], trade or legal, legal if trade and trade != legal else '', a.get('user_type') or 'Dispensary',
                         f'{a["user_lic_1"]} on the state’s map' if a.get('user_lic_1') else '', 1 if a.get('user_lic_1') == 'Active' else None,
                         a.get('user_city') or '', a.get('user_count') or '', '', '', ['oh-map'], '', 0])
    out['OH'] = {'state': 'OH', 'fields': list(CHECK_FIELDS), 'rows': sorted(rows, key=lambda r: (r[1].lower(), r[0])),
                 'only': 'dispensaries',
                 'sources': [{'title': 'Ohio dispensary map (Division of Cannabis Control)', 'publisher': 'State of Ohio, ArcGIS', 'url': oh['source_url'], 'on': oh['retrieved_on']}]}
    return out


def write_check_data():
    CHECK.mkdir(parents=True, exist_ok=True)
    data = check_data()
    for code, d in data.items():
        (CHECK / f'{code}.json').write_text(json.dumps(d, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    for old in CHECK.glob('*.json'):
        if old.stem not in data:
            old.unlink()


def list_now(listing, data):
    """What the newest copy of the state's list says about a listing's license: 'ok', 'inactive', 'gone' or None when it can't be told.
    A listing whose license went inactive or left the list is paused by the next build, with no one having to notice."""
    if listing.get('confidential') or not listing.get('license_number') or listing['states'][0] not in data:
        return None
    want = norm(listing['license_number'])
    hits = [r for r in data[listing['states'][0]]['rows'] if norm(r[0]) == want]
    if not hits:
        return 'gone' if (listing.get('checks') or {}).get('state_list', {}).get('in_our_copy') else None
    return 'inactive' if all(r[5] == 0 for r in hits) else 'ok'


def norm(number):
    return re.sub(r'[^a-z0-9]', '', str(number).lower())


# ---------------------------------------------------------------- page parts

CSS = (
    '.lm-hero{background:var(--card);border:1px solid var(--line);border-left:6px solid var(--gold);border-radius:14px;padding:14px 20px;margin:12px 0}.lm-hero p{margin:.35em 0}'
    '.lm-steps{list-style:none;padding:0;margin:14px 0;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,215px),1fr));gap:12px;counter-reset:s}'
    '.lm-steps li{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;counter-increment:s}.lm-steps .mi{margin-bottom:6px}'
    '.lm-steps strong{display:block}.lm-steps strong::before{content:counter(s) ". "}.lm-steps p{margin:.3em 0 0;font-size:.97rem}'
    '.lm-form .field{margin:0 0 16px}.lm-form label,.lm-form legend{display:block;font-weight:700;margin:0 0 4px}.lm-form .hint{display:block;font-weight:400;color:var(--soft);font-size:.93rem}'
    '.lm-form{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 20px;margin:12px 0;max-width:820px}'
    '.lm-form input:not([type=checkbox]):not([type=radio]),.lm-form select,.lm-form textarea{width:100%;box-sizing:border-box;min-height:48px;padding:8px 10px;border:1px solid #6b7780;border-radius:8px;font:inherit;background:#fff;color:#111}'
    '.lm-form textarea{min-height:9em}.lm-form fieldset{border:1px solid var(--line);border-radius:12px;padding:12px 16px;margin:0 0 18px}.lm-form fieldset[hidden],.lm-form [hidden]{display:none}'
    '.lm-form .opt{display:flex;gap:10px;align-items:flex-start;min-height:44px;padding:8px 0;font-weight:500;margin:0}.lm-form .opt input{width:24px;height:24px;flex:none;margin:2px 0 0}'
    '.lm-form .two{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,230px),1fr));gap:0 16px}'
    '.lm-form button,.lm-btn{min-height:48px;padding:0 22px;border-radius:12px;border:2px solid var(--green);background:var(--green);color:#fff;font:inherit;font-weight:800;cursor:pointer}'
    '.lm-form :focus-visible,.lm-btn:focus-visible{outline:3px solid var(--link);outline-offset:2px}.lm-form .req{color:#8a1c1c}'
    '.lm-filters{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,180px),1fr));gap:10px 16px;margin:12px 0}.lm-filters label{display:block;font-weight:700;margin-bottom:4px}.lm-filters select,.lm-filters input{width:100%;min-height:48px;font:inherit}'
    '.lm-list{list-style:none;padding:0;margin:14px 0;display:grid;gap:14px}.lm-item{background:var(--card);border:1px solid var(--line);border-top:6px solid var(--green2);border-radius:16px;padding:14px 18px}'
    '.lm-item[hidden]{display:none}.lm-item h3{margin:.2em 0;font-size:1.2rem}.lm-item p{margin:.35em 0}.lm-meta{display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center;margin:.3em 0}'
    '.lm-tag{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);border-radius:999px;padding:2px 12px;font-weight:650;font-size:.92rem;background:var(--mint);color:#17231e}.lm-tag svg{width:17px;height:17px}'
    '.lm-price{font-size:1.25rem;font-weight:800}.lm-empty{background:var(--card);border:2px dashed var(--green2);border-radius:16px;padding:18px 22px;margin:14px 0}.lm-empty h3{margin:.1em 0 .3em}'
    '.lm-checks{list-style:none;padding:0;margin:10px 0}.lm-checks li{display:flex;gap:10px;align-items:flex-start;margin:10px 0}.lm-checks svg{width:26px;height:26px;flex:none;color:var(--green2)}.lm-checks .no svg{color:#b4513a}'
    '.lm-result{background:var(--card);border:1px solid var(--line);border-left:6px solid var(--green2);border-radius:14px;padding:10px 18px;margin:12px 0}.lm-result.warn{border-left-color:#b4513a}.lm-result h3{margin:.3em 0}'
    '.lm-result dl,.lm-facts{display:grid;grid-template-columns:minmax(110px,180px) 1fr;gap:4px 14px;margin:8px 0}.lm-result dt,.lm-facts dt{font-weight:700}.lm-result dd,.lm-facts dd{margin:0}.lm-flag{background:var(--note);color:#17231e;border-radius:10px;padding:8px 12px;margin:8px 0}'
    'main h2>svg{vertical-align:-4px;margin-right:9px;color:var(--green2)}'
    '.lm-tbl td:nth-child(2){white-space:nowrap}.lm-src .q{display:block;color:var(--soft)}'
    '@media(max-width:560px){.lm-result dl,.lm-facts{grid-template-columns:1fr}.lm-result dd,.lm-facts dd{margin-bottom:8px}}'
    '@media(max-width:700px){.lm-tbl,.lm-tbl tbody,.lm-tbl tr,.lm-tbl th,.lm-tbl td{display:block;width:auto}.lm-tbl thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}'
    '.lm-tbl tr{border:1px solid var(--line);border-radius:12px;padding:8px 12px;margin:8px 0}.lm-tbl th,.lm-tbl td{border:0;padding:3px 0}.lm-tbl td:nth-child(2){white-space:normal}}'
)


def _css():
    import compliance_hub
    return compliance_hub.CSS + CSS


def svg(name, size=24):
    import compliance_hub
    return compliance_hub.svg(name, size)


def crumbs(*trail):
    return '<p class="crumbs"><a href="index.html">Home</a> › ' + ' › '.join(trail) + '</p>'


def script():
    return f'<script src="../assets/site-forms.js?v=20261209"></script><script src="../assets/license-market.js?v={JS_VERSION}" defer></script>'


def who_runs(nat):
    return ('<p class="muted">The marketplace is independent work by Travis Vought, who spent 11 years in compliance at J.P. Morgan Asset Management. It is not a Veteran Home Guardians service. '
            f'Questions: <a href="mailto:{EMAIL}?subject=License%20marketplace">{EMAIL}</a>. '
            'This site publishes listings. It isn’t a broker, lawyer, escrow or adviser, takes no cut of a sale, and has no part in any deal. Not legal advice.</p>')


def section_nav(nat, here):
    items = [(MARKET, 'tag', 'Listings'), (POST, 'pen', 'Post a listing'), (LOOKUP, 'check', 'Check a license'), (TRANSFER, 'swap', 'Transfer rules'), (BROKERS, 'briefcase', 'Brokers'), (HOW, 'shield', 'How we check')]
    return ('<nav aria-label="License marketplace"><ul class="jump">' + ''.join(
        f'<li><a href="{p}"{" aria-current=page" if p == here else ""}>{svg_or(nat, i)}{t}</a></li>' for p, i, t in items) + '</ul></nav>')


def svg_or(nat, name):
    """Icons carry their own size, so one outside a styled box never fills the page."""
    return nat.icon(name).replace('<svg ', '<svg width="24" height="24" ', 1) if name in nat.ICON_PATHS else svg(name, 24)


def state_options(nat, names, codes=None, first_blank='Choose a state'):
    codes = in_order(codes or names, names)
    return f'<option value="">{first_blank}</option>' + ''.join(f'<option value="{c}">{nat.esc(names[c])}</option>' for c in codes)


def opts(d, blank):
    return f'<option value="">{blank}</option>' + ''.join(f'<option value="{k}">{v}</option>' for k, v in d.items())


def money(n):
    return f'${n:,.0f}'


def price_text(x):
    if x['kind'] == 'wanted':
        lo, hi = x.get('budget_min'), x.get('budget_max')
        return f'Budget {money(lo)} to {money(hi)}' if lo and hi else f'Budget up to {money(hi)}' if hi else 'Budget on request'
    return f'Asking {money(x["price"])}' if x.get('price') else ('Terms on request' if x['kind'] == 'partner' else 'Price on request')


def listing_page_name(x):
    return f'cannabis-license-listing-{x["id"]}.html'


def card(nat, names, x):
    label, ic = KINDS[x['kind']]
    esc = nat.esc
    where = ', '.join(names[s] for s in x['states']) + (f' · {esc(x["area"])}' if x.get('area') else '')
    held = '' if x['kind'] == 'wanted' else f'<span class="lm-tag">{svg_or(nat, "shield")}Confirmed with the license holder {nat.long_date(x["confirmed_on"])}</span>'
    return (f'<li class="lm-item" data-kind="{x["kind"]}" data-states="{" ".join(x["states"])}" data-types="{" ".join(x["types"])}" data-until="{x["until"]}" '
            f'data-price="{x.get("price") or x.get("budget_max") or ""}">'
            f'<div class="lm-meta"><span class="lm-tag">{svg_or(nat, ic)}{label}</span><span class="lm-tag">{svg_or(nat, "pin")}{where}</span></div>'
            f'<h3><a href="{listing_page_name(x)}">{esc(x["headline"])}</a></h3><p>{", ".join(TYPES[t] for t in x["types"])}</p>'
            f'<p class="lm-price">{price_text(x)}</p><div class="lm-meta">{held}<span class="muted">Runs until {nat.long_date(x["until"])}</span></div></li>')


def live(data, checks):
    """Listings to show, newest first. Order never depends on payment."""
    return sorted((x for x in data['listings'] if x['status'] == 'live' and list_now(x, checks) not in ('inactive', 'gone')),
                  key=lambda x: (x['posted_on'], x['id']), reverse=True)


# ---------------------------------------------------------------- pages

def market_page(nat, names, data, rules, checks):
    esc, shown = nat.esc, live(data, checks)
    covered = sum(len(d['rows']) for d in checks.values())
    body = [crumbs('Cannabis licenses for sale'), '<h1>Cannabis licenses for sale, wanted and looking for a partner</h1>', section_nav(nat, MARKET),
            '<div class="lm-hero"><p><strong>Free to post. Free to read. Nothing goes up until the license holder says yes.</strong></p>'
            '<p>We look each license up on the state’s own list, then confirm the listing with the holder through contact details the state or the business publishes, not the ones typed into the form. '
            'Buyers and sellers talk to each other directly, and we take no cut.</p>'
            f'<a class="cta gold" href="{POST}">{svg_or(nat, "pen")}Post a listing</a><a class="cta" href="{LOOKUP}">{svg_or(nat, "check")}Check a license</a></div>',
            '<section aria-labelledby="list-h"><h2 id="list-h">Listings</h2>'
            '<form class="lm-filters" id="lm-filters" onsubmit="return false" hidden>'
            f'<div><label for="lm-kind">Listing</label><select id="lm-kind"><option value="">Everything</option>{"".join(f"<option value={k}>{v[0]}</option>" for k, v in KINDS.items())}</select></div>'
            f'<div><label for="lm-state">State</label><select id="lm-state">{state_options(nat, names, first_blank="Every state")}</select></div>'
            f'<div><label for="lm-type">License type</label><select id="lm-type">{opts(TYPES, "Every type")}</select></div>'
            '<div><label for="lm-max">Price up to</label><select id="lm-max"><option value="">Any price</option>' + ''.join(f'<option value="{n}">{money(n)}</option>' for n in (50000, 100000, 250000, 500000, 1000000, 2500000)) + '</select></div></form>'
            '<p id="lm-count" class="muted" role="status" aria-live="polite"></p>'
            f'<ul class="lm-list" id="lm-list">{"".join(card(nat, names, x) for x in shown)}</ul>'
            f'<div class="lm-empty" id="lm-empty"{" hidden" if shown else ""}><h3>{"Nothing matches those filters" if shown else "No listings yet"}</h3>'
            '<p id="lm-empty-text">' + ('Try a wider search, or post what you’re looking for.' if shown else 'The marketplace opened December 22, 2026, and we don’t fill it with made-up or copied ads. '
            'Yours can be the first: sellers, buyers, courts and licensed brokers all post free.') + '</p>'
            f'<a class="cta gold" href="{POST}#sale">Sell a license</a><a class="cta" href="{POST}#wanted">Post what you want to buy</a></div></section>',
            '<section aria-labelledby="hw-h"><h2 id="hw-h">How it works</h2><ol class="lm-steps">'
            f'<li><span class="mi">{svg_or(nat, "pen")}</span><strong>You post</strong><p>One form. Sellers can keep the business name and license number off the page.</p></li>'
            f'<li><span class="mi">{svg_or(nat, "check")}</span><strong>We check the state list</strong><p>The license number, type and status, with the date of the list.</p></li>'
            f'<li><span class="mi">{svg_or(nat, "phone")}</span><strong>The holder confirms</strong><p>Through a contact the state or the business publishes. No answer, no listing.</p></li>'
            f'<li><span class="mi">{svg_or(nat, "people")}</span><strong>People reach you directly</strong><p>Your contact details are on the page. Listings run {data["listing_days"]} days, then you confirm again.</p></li></ol>'
            f'<p><a href="{HOW}">What a check proves, and what it doesn’t</a></p></section>',
            '<section aria-labelledby="cs-h"><h2 id="cs-h">Can that license be sold?</h2>'
            '<p>In most states the sale isn’t the hard part. Approval is. Some licenses can’t move at all, and social equity licenses usually have a lock on them.</p><ul class="stgrid">']
    for c in in_order(rules, names):
        body.append(f'<li><a href="{rules_page_name(nat, names[c])}"><strong>{esc(names[c])}</strong><span>{VERDICT[rules[c]["transferable"]][0]}</span></a></li>')
    body.append(f'</ul><p><a href="{TRANSFER}">Compare every state’s transfer rules</a></p></section>'
                '<section aria-labelledby="ck-h"><h2 id="ck-h">Look a license up before you call</h2>'
                f'<p>{covered:,} license records from {len(checks)} state programs’ own lists, each with the date of the list and the sale rule that touches it.</p>'
                f'<a class="cta" href="{LOOKUP}">{svg_or(nat, "check")}Check a license</a></section>')
    body.append(help_links(nat) + who_runs(nat) + script())
    ld = [nat.breadcrumbs([('Home', '')], MARKET, 'Cannabis licenses for sale')]
    return nat.shell('Cannabis licenses for sale and wanted', 'Buy, sell or find an operating partner for a cannabis license. Free to post, checked against the state’s own license list and confirmed with the license holder.',
                     ''.join(body), MARKET, 'the license marketplace', ld=ld, css=_css())


def help_links(nat):
    return ('<section aria-labelledby="hl-h"><h2 id="hl-h">Get the file ready</h2><ul>'
            '<li><a href="cannabis-compliance-templates.html">Free written policies for your state</a>: a buyer will ask for them, and so will the regulator.</li>'
            '<li><a href="cannabis-compliance.html#review">Have your procedures reviewed before a sale</a>: Travis Vought, email for a quote.</li>'
            '<li><a href="cannabis-licenses.html">Every licensed business, state by state</a></li></ul></section>')


def listing_page(nat, names, x, rules, data):
    esc = nat.esc
    label, ic = KINDS[x['kind']]
    code = x['states'][0]
    c, checks = x['contact'], x.get('checks') or {}
    facts = [('Where', ', '.join(names[s] for s in x['states']) + (f', {esc(x["area"])}' if x.get('area') else '')), ('License', ', '.join(TYPES[t] for t in x['types']) + (f' ({esc(x["license_type"])})' if x.get('license_type') else ''))]
    if x.get('business_name'):
        facts.append(('Business', esc(x['business_name'])))
    if x.get('license_number'):
        facts.append(('License number', esc(x['license_number'])))
    elif x.get('confidential'):
        facts.append(('License number', 'Checked, and kept private at the seller’s request. Ask the seller for it, then look it up yourself.'))
    if x.get('stage'):
        facts.append(('Stage', STAGE[x['stage']]))
    if x.get('includes'):
        facts.append(('Comes with', '; '.join(INCLUDES[i] for i in x['includes'])))
    if x.get('social_equity'):
        facts.append(('Social equity', {'yes': 'Yes. Read the lock-up rule for this state before you offer.', 'no': 'No', 'buyer': 'The buyer qualifies as social equity'}[x['social_equity']]))
    facts.append(('Price', price_text(x) + (f'. {esc(x["price_note"])}' if x.get('price_note') else '')))
    reach = []
    if c.get('email'):
        reach.append(f'<a href="mailto:{esc(c["email"])}?subject={esc(nat.quote(x["headline"]))}">{esc(c["email"])}</a>')
    if c.get('phone'):
        reach.append(f'<a href="tel:{re.sub(r"[^0-9+]", "", c["phone"])}">{esc(c["phone"])}</a>')
    if c.get('url'):
        reach.append(f'<a href="{esc(c["url"])}" target="_blank" rel="noopener nofollow">{esc(c["url"].split("//")[1].rstrip("/"))}</a>')
    rows = []
    ok = svg_or(nat, 'check')
    if checks.get('state_list'):
        s = checks['state_list']
        rows.append(f'<li>{ok}<span><strong>On the state’s list.</strong> {esc(s["status"])} on <a href="{esc(s["url"])}" target="_blank" rel="noopener">{esc(s["list"])}</a>, checked {nat.long_date(s["checked_on"])}.</span></li>')
    if checks.get('holder'):
        rows.append(f'<li>{ok}<span><strong>The license holder confirmed this listing</strong> on {nat.long_date(checks["holder"]["on"])}: {esc(checks["holder"]["how"])}.</span></li>')
    if checks.get('broker'):
        b = checks['broker']
        rows.append(f'<li>{ok}<span><strong>The broker showed us the holder’s written authority</strong> on {nat.long_date(b["authority_on"])}.'
                    + (f' License {esc(b["license"])}, <a href="{esc(b["url"])}" target="_blank" rel="noopener">look it up</a>.' if b.get('license') and b.get('url') else '') + '</span></li>')
    if not rows:
        rows.append(f'<li>{ok}<span>We confirmed the poster’s email or phone. We did not check their money or their eligibility.</span></li>')
    rule = rules.get(code)
    body = [crumbs(f'<a href="{MARKET}">Cannabis licenses for sale</a>', esc(x['headline'])),
            f'<p class="lm-meta"><span class="lm-tag">{svg_or(nat, ic)}{label}</span><span class="muted">Posted {nat.long_date(x["posted_on"])}. Runs until {nat.long_date(x["until"])}.</span></p>',
            f'<h1>{esc(x["headline"])}</h1>',
            f'<p id="lm-over" class="lm-flag" data-until="{x["until"]}" hidden><strong>This listing has ended.</strong> <a href="{MARKET}">See what’s listed now</a>.</p>',
            '<dl class="lm-facts">' + ''.join(f'<dt>{k}</dt><dd>{v}</dd>' for k, v in facts) + '</dl>',
            '<h2>In the poster’s own words</h2>' + ''.join(f'<p>{esc(p)}</p>' for p in x['body'].split('\n') if p.strip()),
            f'<h2>Contact</h2><p><strong>{esc(c.get("name") or c["role"])}</strong>{", " + esc(c["role"].lower()) if c.get("name") else ""}: {" · ".join(reach)}</p><p class="muted">You deal with them directly. We don’t pass messages or take part.</p>',
            f'<h2>What we checked</h2><ul class="lm-checks">{"".join(rows)}</ul><p><a href="{HOW}#limits">What this doesn’t tell you</a></p>']
    if rule:
        body.append(f'<h2>Before you offer</h2><p>{esc(rule["headline"])} <a href="{rules_page_name(nat, names[code])}">{esc(names[code])}’s transfer rules</a></p>')
    body.append(f'<p><a href="mailto:{EMAIL}?subject={nat.quote("Report listing " + x["id"])}">Report this listing</a></p>' + who_runs(nat) + script())
    return nat.shell(x['headline'], f'{label}: {", ".join(TYPES[t] for t in x["types"])} in {", ".join(names[s] for s in x["states"])}. {price_text(x)}.', ''.join(body), listing_page_name(x),
                     'the license marketplace', ld=[nat.breadcrumbs([('Home', ''), ('Cannabis licenses for sale', MARKET)], listing_page_name(x), x['headline'])], css=_css())


def field(nat, fid, label, kind='text', required=False, hint='', extra='', tag='input', inner=''):
    star = ' <span class="req">(required)</span>' if required else ' <span class="hint" style="display:inline">(optional)</span>'
    h = f'<span class="hint" id="{fid}-hint">{hint}</span>' if hint else ''
    attrs = f' id="{fid}" name="{fid}" data-label="{nat.esc(label)}"' + (' required aria-required="true"' if required else '') + (f' aria-describedby="{fid}-hint"' if hint else '') + extra
    box = f'<input type="{kind}"{attrs}>' if tag == 'input' else f'<{tag}{attrs}>{inner}</{tag}>'
    return f'<div class="field"><label for="{fid}">{label}{star}{h}</label>{box}</div>'


def post_page(nat, names, data):
    kinds = [('sale', 'I’m selling a license or a licensed business'), ('wanted', 'I want to buy'), ('partner', 'I need an operating partner'), ('court', 'Court, receiver or trustee sale')]
    F = lambda *a, **k: field(nat, *a, **k)
    types = ''.join(f'<label class="opt"><input type="checkbox" name="types" value="{v}">{v}</label>' for v in TYPES.values())
    includes = ''.join(f'<label class="opt"><input type="checkbox" name="includes" value="{v}">{v}</label>' for v in INCLUDES.values())
    body = [crumbs(f'<a href="{MARKET}">Cannabis licenses for sale</a>', 'Post a listing'), '<h1>Post a cannabis license listing</h1>', section_nav(nat, POST),
            f'<div class="lm-hero"><p><strong>Free, and it runs {data["listing_days"]} days.</strong> Nothing is published until we’ve matched the license to the state’s list and the license holder has confirmed it.</p>'
            '<p>Your words run as you write them. We don’t edit the pitch, suggest a price or bring you a buyer.</p></div>',
            '<noscript><p class="lm-flag">This form needs JavaScript. You can email the same details to <a href="mailto:' + EMAIL + '">' + EMAIL + '</a>.</p></noscript>',
            '<form class="lm-form" id="lm-post">',
            '<fieldset><legend>What are you posting? <span class="req">(required)</span></legend>' + ''.join(
                f'<label class="opt"><input type="radio" name="kind" value="{k}" data-label="{v}"{" checked" if k == "sale" else ""}>{v}</label>' for k, v in kinds) + '</fieldset>',
            '<fieldset data-for="sale partner court"><legend>The license</legend>'
            + F('p-state', 'State', required=True, tag='select', inner=state_options(nat, names))
            + F('p-number', 'License number', hint='As the state prints it. If your state gives no number, type “none”. We check it whether or not you publish it.', required=True, extra=' autocomplete="off"')
            + '<div id="p-match" role="status" aria-live="polite"></div>'
            + F('p-business', 'Legal name of the license holder', required=True, hint='The company or person on the license.')
            + '<label class="opt"><input type="checkbox" id="p-private" name="p-private" data-label="Keep name and number private">Keep the business name and license number off the page. We’ll show the state, type and area, and that the number was checked.</label>'
            + F('p-area', 'Area to show', hint='A county, city or region. Keep it as wide as you like.')
            + '</fieldset>',
            '<fieldset data-for="wanted"><legend>Where you want to buy <span class="req">(required)</span></legend>'
            + F('w-states', 'State or states', required=True, hint='For example: Minnesota, Ohio')
            + '<div class="two">' + F('w-min', 'Budget from', extra=' inputmode="numeric" placeholder="$"') + F('w-max', 'Budget up to', extra=' inputmode="numeric" placeholder="$"') + '</div>'
            + F('w-se', 'Do you qualify as a social equity buyer?', tag='select', inner='<option value="">Skip</option><option>Yes, verified by the state</option><option>I think so, not verified yet</option><option>No</option>') + '</fieldset>',
            f'<fieldset><legend>License type <span class="req">(tick at least one)</span></legend><div class="two">{types}</div></fieldset>',
            '<fieldset data-for="sale partner court"><legend>The deal</legend>'
            + F('p-price', 'Asking price', hint='A dollar figure, or leave it empty for “price on request”. For a partner, say what you’re after in the description.', extra=' inputmode="numeric" placeholder="$"')
            + F('p-stage', 'Where the business stands', tag='select', required=True, inner=opts(STAGE, 'Choose one'))
            + f'<div role="group" aria-labelledby="inc-l"><p id="inc-l" style="font-weight:700;margin:0">What comes with it</p><div class="two">{includes}</div></div>'
            + F('p-se', 'Is it a social equity license?', tag='select', required=True, inner='<option value="">Choose one</option><option>Yes</option><option>No</option><option>Not sure</option>', hint='Many states lock these for years, so buyers need to know.')
            + '</fieldset>',
            '<fieldset><legend>Your listing</legend>' + F('p-headline', 'Headline', required=True, hint='Up to 100 characters.', extra=' maxlength="100"')
            + F('p-body', 'Description', required=True, tag='textarea', hint='Up to 2,000 characters. No buildings or leases for sale here, no offers of shares or promised returns, and nothing you can’t back up.', extra=' maxlength="2000"') + '</fieldset>',
            '<fieldset><legend>You</legend>'
            + F('p-role', 'Your role', tag='select', required=True, inner='<option value="">Choose one</option><option data-for="sale partner">License holder or owner</option><option data-for="sale partner">Officer or manager of the license holder</option>'
                '<option data-for="wanted">Buyer</option><option>Broker</option><option>Attorney</option><option data-for="court">Receiver, trustee or court officer</option>')
            + '<div id="p-broker" hidden>' + F('p-broker-lic', 'Your broker license or registration number and state', hint='If your state licenses business or real estate brokers. You’ll also need the holder’s written authority to list.') + '</div>'
            + '<div class="two">' + F('p-name', 'Your name', required=True, extra=' autocomplete="name"') + F('p-email', 'Your email', 'email', required=True, extra=' autocomplete="email"')
            + F('p-phone', 'Your phone', 'tel', extra=' autocomplete="tel"') + '</div>'
            + F('p-public', 'Contact to publish', required=True, hint='The email, phone or web page buyers should use. It can be different from the one above. It will be public.')
            + '</fieldset>',
            '<fieldset><legend>Confirm</legend>'
            '<label class="opt" data-for="sale partner court"><input type="checkbox" id="p-auth" name="p-auth" data-label="Authority to list" required>I hold this license, or I have the holder’s written permission to list it.</label>'
            f'<label class="opt"><input type="checkbox" id="p-rules" name="p-rules" data-label="Read the ground rules" required><span>I’ve read the <a href="{HOW}#rules">ground rules</a>, and what I wrote is true.</span></label></fieldset>',
            '<button type="submit" data-mail="' + EMAIL + '">Send my listing</button><p data-form-status role="status" aria-live="polite" id="lm-status">'
            'Sending saves your answers to the private form inbox Travis Vought keeps for his sites. Only the parts marked for the page are ever published.</p></form>',
            '<section aria-labelledby="nx-h"><h2 id="nx-h">What happens next</h2><ol class="lm-steps">'
            '<li><strong>We match the license</strong><p>If it isn’t on the state’s list, we’ll ask you for the certificate.</p></li>'
            '<li><strong>We contact the holder</strong><p>Using contact details the state or the business publishes. If there are none, we ask for a document from the regulator that names you.</p></li>'
            '<li><strong>You see it first</strong><p>We send you the page as it will read. It goes up when you say yes.</p></li>'
            f'<li><strong>You stay in charge</strong><p>Change it, pause it or take it down with one email. After {data["listing_days"]} days it comes down unless you confirm it’s still good.</p></li></ol></section>',
            who_runs(nat) + script()]
    return nat.shell('Post a cannabis license for sale', 'List a cannabis license or licensed business for sale, post what you want to buy, or find an operating partner. Free, checked against the state’s list and confirmed with the holder.',
                     ''.join(body), POST, 'the listing form', ld=[nat.breadcrumbs([('Home', ''), ('Cannabis licenses for sale', MARKET)], POST, 'Post a listing')], css=_css())


def lookup_page(nat, names, rules, checks):
    esc = nat.esc
    codes = in_order(set(checks) | set(rules), names)
    info = {c: {'n': names[c], 'h': rules[c]['headline'] if c in rules else '', 'p': rules_page_name(nat, names[c]) if c in rules else '', 'v': VERDICT[rules[c]['transferable']][0] if c in rules else '',
                'd': 1 if c in checks else 0, 'o': checks.get(c, {}).get('only', ''), 'r': rules[c]['regulator']['url'] if c in rules else '', 'rn': rules[c]['regulator']['name'] if c in rules else ''} for c in codes}
    rows = ''.join(f'<tr><th scope="row">{esc(names[c])}</th><td>{len(checks[c]["rows"]):,}{" dispensaries" if checks[c].get("only") else ""}</td>'
                   f'<td>{"Number or name" if sum(1 for r in checks[c]["rows"] if r[0]) > len(checks[c]["rows"]) / 2 else "Name only: the state’s list gives no numbers"}</td>'
                   f'<td>{nat.long_date(max(s["on"] for s in checks[c]["sources"]))}</td></tr>' for c in in_order(checks, names))
    byhand = [names[c] for c in in_order(set(rules) - set(checks), names)]
    body = [crumbs(f'<a href="{MARKET}">Cannabis licenses for sale</a>', 'Check a license'), '<h1>Check a cannabis license</h1>', section_nav(nat, LOOKUP),
            '<p class="lede">See what the state’s own list says about a license, and which sale rule touches it, before you spend a dollar on it.</p>',
            '<form class="lm-form" id="lm-check" role="search" onsubmit="return false"><div class="two">'
            f'<div class="field"><label for="c-state">State</label><select id="c-state">{state_options(nat, names, codes)}</select></div>'
            '<div class="field"><label for="c-q">License number or business name</label><input id="c-q" type="search" autocomplete="off"></div></div>'
            '<button type="submit">Check it</button></form>'
            '<noscript><p class="lm-flag">The search needs JavaScript. Every license is also on the <a href="cannabis-licenses.html">state license pages</a>.</p></noscript>'
            '<div id="c-out" role="status" aria-live="polite"></div>',
            '<h2 id="proves">What a match tells you</h2><ul class="lm-checks">'
            f'<li>{svg_or(nat, "check")}<span>The license was on the state’s list on the date shown, with that type and status.</span></li>'
            f'<li class="no">{svg("x")}<span>Not that the person you’re talking to owns it, that it has no debts or violations, or that the state will approve a sale. Ask the regulator for the current status before money moves.</span></li></ul>',
            f'<h2 id="coverage">What’s covered</h2><div class="tbl" tabindex="0" role="region" aria-label="License lists by state"><table><caption class="muted">License records we can search, by state. Newest list retrieved {nat.long_date(max(s["on"] for c in checks for s in checks[c]["sources"]))}.</caption>'
            f'<thead><tr><th scope="col">State</th><th scope="col">Records</th><th scope="col">Search by</th><th scope="col">Copied</th></tr></thead><tbody>{rows}</tbody></table></div>'
            f'<p>Ohio’s growers, processors and labs, and every license in {esc(", ".join(byhand[:-1]) + " and " + byhand[-1])}, are checked by hand with the regulator.</p>',
            '<script type="application/json" id="lm-info">' + json.dumps({'states': info, 'flags': {k: v for k, v in FLAGS.items() if v}}, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/') + '</script>',
            who_runs(nat) + script()]
    return nat.shell('Check a cannabis license by number or name', 'Look up a cannabis license on the state’s own list: type, status, dates, and whether that license can be sold.', ''.join(body), LOOKUP,
                     'the license check', ld=[nat.breadcrumbs([('Home', ''), ('Cannabis licenses for sale', MARKET)], LOOKUP, 'Check a license')], css=_css())


def how_page(nat, data):
    yes, no = svg_or(nat, 'check'), svg('x')
    body = [crumbs(f'<a href="{MARKET}">Cannabis licenses for sale</a>', 'How we check'), '<h1>How listings are checked, and the ground rules</h1>', section_nav(nat, HOW),
            f'<p class="muted">Rules last updated {nat.long_date(RULES_UPDATED)}.</p>',
            '<h2 id="checks">The checks</h2><ol class="lm-steps">'
            f'<li><span class="mi">{svg_or(nat, "form")}</span><strong>The state’s list</strong><p>We find the license on the regulator’s own list and record the type, status and list date.</p></li>'
            f'<li><span class="mi">{svg_or(nat, "phone")}</span><strong>The holder</strong><p>We contact the license holder through a phone, email or address that the state or the business itself publishes. The contact on the form doesn’t count.</p></li>'
            f'<li><span class="mi">{svg_or(nat, "briefcase")}</span><strong>The broker</strong><p>Brokers show the holder’s written authority, and their own license where the state requires one.</p></li>'
            f'<li><span class="mi">{svg_or(nat, "calendar")}</span><strong>Again and again</strong><p>Each time we refresh a state’s list, a listing whose license went inactive or dropped off comes down. Every listing ends after {data["listing_days"]} days unless the holder confirms again.</p></li></ol>'
            '<p>If a holder can’t be reached that way, we ask for the license certificate and a document from the regulator that names the person. If that doesn’t settle it, the listing doesn’t run.</p>'
            '<p>For a private listing, we do the same checks and leave the name and number off the page. They’re kept out of this site’s public files too. The automatic re-check can’t see those, so we re-check them by hand.</p>',
            '<h2 id="limits">What a check doesn’t tell you</h2><ul class="lm-checks">'
            + ''.join(f'<li class="no">{no}<span>{t}</span></li>' for t in (
                'Who owns what share of the company, or what it owes in taxes, loans, judgments or fees.', 'Whether there are violations or an investigation open.',
                'Whether the price is fair, or anything the seller says about sales and profit is true.', 'Whether the state, or the city, will approve you as the buyer.',
                'A buyer’s money. For wanted listings we confirm only that the contact works.')) + '</ul>',
            '<h2 id="rules">Ground rules</h2><ul class="lm-checks">'
            + ''.join(f'<li>{yes}<span>{t}</span></li>' for t in (
                'Post only a license you hold, or have the holder’s written permission to list.', 'Say it if the license is social equity, conditional or provisional, or if the state has action pending against it.',
                'Post a buying ad only if you’re ready to show a seller proof of funds.'))
            + ''.join(f'<li class="no">{no}<span>{t}</span></li>' for t in (
                'No buildings, land or leases for sale. If premises go with the business, say “premises handled separately” and use a licensed real estate broker.',
                'No offers of shares, profit splits or promised returns. An operating partner listing is for someone to run part of the business, not for raising money.',
                'No cannabis or hemp products for sale.', 'No listing for a license the law says can’t be transferred, like a Minnesota hemp edible license or an Ohio provisional license.',
                'No deposits, escrow or documents through this site.')) + '</ul>',
            '<h2 id="money">Money</h2><p>Posting, browsing and checking are free. We never take a commission or a fee tied to a sale. Paying never buys a check, a better place in the list or a yes.</p>' + paid_block(nat, data)
            + '<h2 id="problem">Something wrong with a listing?</h2>'
            f'<p>If your license is listed and you didn’t agree to it, or something looks off, email <a href="mailto:{EMAIL}?subject=Report%20a%20license%20listing">{EMAIL}</a>. We take it down first and sort it out after.</p>'
            '<h2 id="data">What you send us</h2><p>Your form answers go to a private inbox. We publish only the parts marked for the page and use the rest to check the listing. We don’t sell or share it. <a href="privacy.html">Privacy</a></p>',
            who_runs(nat)]
    return nat.shell('How cannabis license listings are checked', 'What we check before a cannabis license listing goes up, what a check does not prove, and the ground rules for sellers, buyers and brokers.', ''.join(body), HOW,
                     'the marketplace rules', ld=[nat.breadcrumbs([('Home', ''), ('Cannabis licenses for sale', MARKET)], HOW, 'How we check')], css=_css())


def paid_block(nat, data):
    """Paid extras show only when the owner has turned them on and set prices. Off, this is empty."""
    paid = data['paid']
    if not paid['on']:
        return ''
    held = ', '.join(paid['held_states'])
    return ('<h3 id="paid">Optional extras</h3><ul class="paths3">' + ''.join(
        f'<li><h3>{nat.esc(p["name"])}</h3><p class="lm-price">{nat.esc(p["price"])}</p><p>{nat.esc(p["what"])}</p><a class="cta" href="{nat.esc(p["pay_url"])}">Choose</a></li>' for p in paid['plans'])
        + f'</ul><p class="muted">Not offered for listings in {held}.</p>')


def brokers_page(nat, names, data):
    esc = nat.esc
    law = json.loads(BROKER_LAW.read_text(encoding='utf-8'))
    word = {'yes': ('Yes', 'yes'), 'no': ('Not for a business-only sale', 'no'), 'unclear': ('Depends on the deal', 'depends')}
    rows = ''.join(f'<tr><th scope="row">{esc(names[c])}</th><td>{word[s["needs"]][0]}</td><td>{esc(s["text"])}</td><td><a href="{esc(s["url"])}" target="_blank" rel="noopener">{esc(s["citation"])}</a>{" (copy on another site)" if s.get("secondary") else ""}</td></tr>'
                   for c, s in sorted(law['states'].items(), key=lambda kv: ({'yes': 0, 'unclear': 1, 'no': 2}[kv[1]['needs']], names[kv[0]])))
    cards = ''.join(f'<li class="lm-item"><h3>{esc(b["name"])}</h3><p>{esc(b["about"])}</p><p>{", ".join(names[s] for s in b["states"])}</p>'
                    + ''.join(f'<p>{esc(names[l["state"]])} license {esc(l["number"])}: <a href="{esc(l["url"])}" target="_blank" rel="noopener">look it up</a>, checked {nat.long_date(l["checked_on"])}</p>' for l in b.get('licenses', []))
                    + f'<p><a href="{esc(b["url"])}" target="_blank" rel="noopener nofollow">{esc(b["url"].split("//")[1].rstrip("/"))}</a></p></li>' for b in data['brokers'])
    F = lambda *a, **k: field(nat, *a, **k)
    n_yes = [names[c] for c, s in law['states'].items() if s['needs'] == 'yes']
    n_yes.sort()
    body = [crumbs(f'<a href="{MARKET}">Cannabis licenses for sale</a>', 'Brokers'), '<h1>Cannabis license brokers</h1>', section_nav(nat, BROKERS),
            '<p class="lede">Brokers list for free, under their own name, with their own contact details. We don’t compete with you for the deal.</p>',
            '<h2 id="who">Broker profiles</h2>' + (f'<ul class="lm-list">{cards}</ul>' if cards else
            '<div class="lm-empty"><h3>No broker profiles yet</h3><p>We only show brokers who’ve asked to be here and whose license we’ve looked up. If that’s you, the form is below.</p><a class="cta gold" href="#join">Add your profile</a></div>'),
            '<h2 id="need">Where a broker needs a license to sell a business</h2>'
            f'<p>Of the {len(law["states"])} states we read, {len(n_yes)} license or register people who sell a business for someone else, even with no building in the deal: {esc(", ".join(n_yes[:-1]))} and {esc(n_yes[-1])}. '
            'Most others bring in real estate licensing once a building, and often a lease, is part of it. Selling your own business is a different question.</p>'
            '<div class="tbl" tabindex="0" role="region" aria-label="Broker licensing by state"><table class="lm-tbl"><caption class="muted">Does a broker need a license to sell a business?</caption><thead><tr><th scope="col">State</th><th scope="col">License needed</th><th scope="col">What the law says</th><th scope="col">Source</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div><p class="muted">Read {nat.long_date(law["checked_on"])}. This is our reading of the statute, not legal advice. Check with the licensing agency before you take a fee.</p>',
            '<h2 id="join">Add your profile</h2><form class="lm-form" data-siteform="License marketplace: broker profile" data-thanks="Thank you. We’ll look up your license and write back before anything is published." data-mailto="' + EMAIL + '">'
            '<div class="two">' + F('b-name', 'Your name', required=True, extra=' autocomplete="name" data-field="name"') + F('b-org', 'Company', required=True, extra=' autocomplete="organization" data-field="organization"')
            + F('b-email', 'Email', 'email', required=True, extra=' autocomplete="email" data-field="email"') + F('b-phone', 'Phone', 'tel', extra=' autocomplete="tel" data-field="phone"') + '</div>'
            + F('b-web', 'Website', 'url', extra=' data-field="website" placeholder="https://"') + F('b-states', 'States you work in', required=True, extra=' data-field="place"')
            + F('b-lic', 'License or registration numbers, with the state', hint='Or tell us why your state doesn’t require one.', required=True)
            + F('b-about', 'What you do, in your own words', tag='textarea', required=True, hint='Up to 600 characters.', extra=' maxlength="600" data-field="details"')
            + '<button type="submit">Send my profile</button><p data-form-status role="status" aria-live="polite">We look up your license and send you the profile to approve before it goes up.</p></form>',
            who_runs(nat) + script()]
    return nat.shell('Cannabis license brokers', 'Find a cannabis license broker whose license has been looked up, add your own profile free, and see which states require a license to broker a business sale.', ''.join(body), BROKERS,
                     'the broker page', ld=[nat.breadcrumbs([('Home', ''), ('Cannabis licenses for sale', MARKET)], BROKERS, 'Brokers')], css=_css())


KIND_WORD = {'statute': 'statute', 'rule': 'rule', 'regulator page': 'regulator’s page', 'form': 'state form', 'secondary copy': 'copy of the law on another site'}


def rules_page(nat, names, d, checks, compliance):
    esc, code, name = nat.esc, d['state'], names[d['state']]
    srcs, order = {s['id']: s for s in d['sources']}, []

    def cite(ids):
        out = []
        for i in ids:
            if i not in order:
                order.append(i)
            n = order.index(i) + 1
            out.append(f'<a href="#src-{n}" aria-label="Source {n}">[{n}]</a>')
        return ' <span class="cites">' + ''.join(out) + '</span>' if out else ''
    def ul(items):
        return '<ul>' + ''.join(f'<li>{esc(x["text"])}{cite(x["src"])}</li>' for x in items) + '</ul>'
    where = 'Ohio, the Heart of America' if code == 'OH' else name
    label, tone = VERDICT[d['transferable']]
    body = [crumbs(f'<a href="{MARKET}">Cannabis licenses for sale</a>', f'<a href="{TRANSFER}">Transfer rules</a>', esc(name)),
            f'<h1>Buying or selling a cannabis license in {esc(where)}</h1>',
            f'<div class="answer"><p><strong>Can it be sold? {label}.</strong></p><p>{esc(d["headline"])}</p></div>',
            f'<p class="muted">Rules read {nat.long_date(d["checked_on"])}. Regulator: <a href="{esc(d["regulator"]["url"])}" target="_blank" rel="noopener">{esc(d["regulator"]["name"])}</a>.</p>',
            f'<a class="cta gold" href="{MARKET}?state={code}">{svg_or(nat, "tag")}{esc(name)} listings</a><a class="cta" href="{LOOKUP}?state={code}">{svg_or(nat, "check")}Check a license</a>',
            f'<h2 id="steps">{svg_or(nat, "form")} The steps, in order</h2><ol class="steps">' + ''.join(f'<li>{esc(t)}</li>' for t in d['how']) + '</ol>']
    if d['limits']:
        body.append(f'<h2 id="limits">{svg_or(nat, "lock")} What can’t be sold, or not yet</h2>' + ul(d['limits']))
    body.append(f'<h2 id="facts">{svg_or(nat, "scale")} The rules that decide it</h2>' + ''.join(f'<h3>{esc(f["label"])}</h3><p>{esc(f["text"])}{cite(f["src"])}</p>' for f in d['facts']))
    if d['by_type']:
        body.append(f'<h2 id="types">{svg_or(nat, "tag")} By license type</h2><div class="tbl" tabindex="0" role="region" aria-label="Rules by license type"><table class="lm-tbl"><thead><tr><th scope="col">License</th><th scope="col">What to know</th></tr></thead><tbody>'
                    + ''.join(f'<tr><th scope="row">{esc(t["type"])}</th><td style="white-space:normal">{esc(t["text"])}{cite(t["src"])}</td></tr>' for t in d['by_type']) + '</tbody></table></div>')
    for key, title, ic in (('fees', 'What it costs', 'receipt'), ('timeline', 'How long it takes', 'calendar'), ('ownership_caps', 'How many one owner can hold', 'chart')):
        if d[key]:
            body.append(f'<h2 id="{key.replace("_", "-")}">{svg_or(nat, ic)} {title}</h2>' + ul(d[key]))
    if d['forms']:
        body.append(f'<h2 id="forms">{svg_or(nat, "form")} State forms</h2><ul>' + ''.join(f'<li><a href="{esc(f["url"])}" target="_blank" rel="noopener">{esc(f["title"])}</a>{cite(f["src"])}</li>' for f in d['forms']) + '</ul>')
    if d['gaps']:
        body.append(f'<h2 id="gaps">{svg_or(nat, "warning")} What we couldn’t confirm</h2><p>Ask the regulator about these before you rely on them.</p><ul>' + ''.join(f'<li>{esc(g)}</li>' for g in d['gaps']) + '</ul>')
    more = [f'<li><a href="{MARKET}">Licenses for sale and wanted</a></li>', f'<li><a href="{TRANSFER}">Compare other states’ transfer rules</a></li>', f'<li><a href="{nat.slug(name)}.html">{esc(name)} cannabis laws</a></li>']
    if code in checks and code != 'OH':
        more.append(f'<li><a href="{nat.slug(name)}-cannabis-licenses.html">Every licensed cannabis business in {esc(name)}</a></li>')
    if code == 'OH':
        more.append(f'<li><a href="{nat.OHIO_HOME}/directory.html">OhioWeed.org’s Ohio business directory</a></li>')
    if code in compliance:
        more.append(f'<li><a href="{nat.slug(name)}-cannabis-compliance.html">{esc(name)}’s business rules in plain words, with free policies</a></li>')
    body.append('<h2 id="more">Next</h2><ul>' + ''.join(more) + '</ul>')
    body.append('<h2 id="sources">Sources</h2><ol class="sources lm-src">' + ''.join(
        f'<li id="src-{n}"><a href="{esc(srcs[i]["url"])}" target="_blank" rel="noopener">{esc(srcs[i]["citation"] or srcs[i]["title"])}</a>: {esc(srcs[i]["title"])} · {esc(srcs[i]["publisher"])} · {KIND_WORD[srcs[i]["kind"]]}'
        f'{" · " + esc(srcs[i]["as_of"]) if srcs[i].get("as_of") else ""}</li>' for n, i in enumerate(order, 1)) + '</ol>' + who_runs(nat))
    page = rules_page_name(nat, name)
    return nat.shell(f'Can you sell a cannabis license in {name}?', d['headline'], ''.join(body), page, name,
                     ld=[nat.breadcrumbs([('Home', ''), ('Cannabis licenses for sale', MARKET), ('Transfer rules', TRANSFER)], page, name)], css=_css())


def transfer_page(nat, names, rules):
    esc = nat.esc
    n = Counter(d['transferable'] for d in rules.values())
    cell = {True: 'Before closing', False: 'After closing', None: 'See the page'}
    rows = ''.join(f'<tr><th scope="row"><a href="{rules_page_name(nat, names[c])}">{esc(names[c])}</a></th><td>{VERDICT[rules[c]["transferable"]][0]}</td><td>{cell[rules[c]["approval_before_closing"]]}</td><td>{esc(rules[c]["headline"])}</td></tr>'
                   for c in in_order(rules, names))
    body = [crumbs(f'<a href="{MARKET}">Cannabis licenses for sale</a>', 'Transfer rules'), '<h1>Can you sell a cannabis license? The rules in every state we’ve read</h1>', section_nav(nat, TRANSFER),
            f'<p class="lede">{len(rules)} states: {n["yes"]} let a license or licensed company change hands with approval, {n["limited"]} do with real limits, and {n["no"]} {"doesn’t" if n["no"] == 1 else "don’t"} at all. Every page names the law or agency behind each answer.</p>',
            '<h2 id="patterns">What comes up again and again</h2><ul class="lm-checks">'
            + ''.join(f'<li>{svg_or(nat, i)}<span><strong>{h}</strong> {t}</span></li>' for i, h, t in (
                ('box', 'You usually buy the company, not the license.', 'In many states the license stays put and the owners change, so the company’s debts and history come with it.'),
                ('lock', 'Social equity licenses are usually locked.', 'Three to five years is common, unless the buyer qualifies too.'),
                ('form', 'Provisional and conditional licenses mostly can’t move.', 'Check that the license is final before you talk price.'),
                ('warning', 'Running it early can cost you the license.', 'A management deal that hands over control often counts as a transfer.'),
                ('pin', 'The local approval often starts over.', 'A city or county permit may not follow the license.'))) + '</ul>',
            '<h2 id="states">State by state</h2><div class="tbl" tabindex="0" role="region" aria-label="License transfer rules by state"><table class="lm-tbl"><caption class="muted">Can a cannabis license be sold?</caption><thead><tr><th scope="col">State</th><th scope="col">Can it be sold?</th><th scope="col">State approval</th><th scope="col">The short version</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div>', who_runs(nat)]
    return nat.shell('Can you sell a cannabis license? Transfer rules by state', f'Cannabis license transfer rules for {len(rules)} states side by side: what can be sold, who must approve it, and the locks on social equity licenses.', ''.join(body), TRANSFER,
                     'the transfer rules', ld=[nat.breadcrumbs([('Home', ''), ('Cannabis licenses for sale', MARKET)], TRANSFER, 'Transfer rules')], css=_css())


def pages(nat):
    names = json.loads((ROOT / 'data/state-permissions.json').read_text(encoding='utf-8'))['jurisdictions']
    data, rules, checks = load_market(), load_rules(), check_data()
    compliance = {f.stem for f in (ROOT / 'data/compliance/states').glob('*.json')}
    out = {MARKET: market_page(nat, names, data, rules, checks), POST: post_page(nat, names, data), LOOKUP: lookup_page(nat, names, rules, checks),
           HOW: how_page(nat, data), BROKERS: brokers_page(nat, names, data), TRANSFER: transfer_page(nat, names, rules)}
    for d in rules.values():
        out[rules_page_name(nat, names[d['state']])] = rules_page(nat, names, d, checks, compliance)
    for x in live(data, checks):
        out[listing_page_name(x)] = listing_page(nat, names, x, rules, data)
    return out

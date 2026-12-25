"""Compliance hub on the-reefer.com: data checks and pages (hub, compare, policy builder, one page per state).

Owner direction, December 18, 2026. Data: data/compliance/ (see data/compliance/SCHEMA.md).
Usage: python3 compliance_hub.py --check data/compliance/states/CA.json [more files]
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data/compliance'

CATEGORIES = {'cultivation', 'manufacturing', 'distribution', 'retail', 'delivery', 'testing', 'microbusiness', 'all'}
TOPICS = ['licensing', 'local-approval', 'track-trace', 'security', 'inventory-records', 'testing', 'packaging-labeling',
          'advertising', 'waste', 'pesticides-environment', 'employees', 'sales-limits', 'delivery-transport', 'taxes',
          'inspections-recalls', 'ownership-changes', 'banking']
POLICIES = ['security', 'inventory', 'track-trace', 'waste', 'recall', 'quality-testing', 'packaging-labeling', 'advertising',
            'employee-training', 'visitor-access', 'transport', 'sales-id', 'delivery', 'pesticide-ipm', 'emergency',
            'record-retention', 'diversion-prevention', 'odor-control', 'patient-privacy', 'complaints', 'bank-aml',
            'sanitation', 'water-environment', 'ownership-reporting', 'vendor-gifts']
METRICS = ['smallest_cultivation_annual_fee', 'application_fee', 'retail_excise_tax', 'other_cannabis_taxes', 'track_trace_system',
           'small_or_craft_cultivation_license', 'microbusiness_license', 'license_cap', 'local_opt_out', 'delivery_allowed',
           'social_equity_program', 'direct_to_consumer_from_farm']
HEMP_CATEGORIES = {'hemp-grower', 'hemp-processor', 'hemp-wholesale', 'hemp-retail', 'hemp-testing', 'all'}
HEMP_TOPICS = ['cannabis-law', 'licensing', 'growing-sampling', 'processing', 'products-allowed', 'retail-sales', 'age-id', 'testing',
               'packaging-labeling', 'advertising', 'waste-disposal', 'inventory-records', 'delivery-transport', 'local-rules', 'taxes',
               'inspections-recalls', 'employees', 'banking', 'federal-hemp']
HEMP_POLICIES = ['hemp-crop', 'hemp-processing', 'hemp-product-check', 'hemp-sales']
HEMP_SHARED = ['security', 'inventory', 'waste', 'recall', 'quality-testing', 'packaging-labeling', 'advertising', 'employee-training', 'transport',
               'record-retention', 'sanitation', 'complaints', 'bank-aml', 'ownership-reporting', 'visitor-access', 'emergency', 'pesticide-ipm']
HEMP_METRICS = ['grower_regulator', 'grower_fee', 'processor_license', 'processor_fee', 'retail_license', 'retail_fee', 'min_age', 'thc_limit',
                'smokable_hemp', 'converted_thc', 'product_tax', 'product_testing']
KINDS = {'statute', 'regulator', 'government', 'organization', 'compilation', 'news', 'research'}
DATE = re.compile(r'^20\d\d-\d\d-\d\d$')


def check_state(path):
    errors = []
    try:
        d = json.loads(Path(path).read_text(encoding='utf-8'))
    except Exception as exc:  # noqa: BLE001
        return [f'{path}: not valid JSON: {exc}']
    p = Path(path).stem
    err = errors.append
    hemp = Path(path).parent.name == 'hemp'  # hemp business guides: same shape, their own categories, topics, policies and measures
    categories, topics = (HEMP_CATEGORIES, HEMP_TOPICS) if hemp else (CATEGORIES, TOPICS)
    policies = HEMP_POLICIES + HEMP_SHARED if hemp else POLICIES
    compkey, metrics = ('hemp_comparison', HEMP_METRICS) if hemp else ('comparison', METRICS)
    if d.get('state') != p:
        err(f'{p}: "state" should be {p}')
    for key in ('name', 'program', 'as_of', 'summary', 'regulator', 'license_types', 'topics', 'policies', 'pain_points',
                compkey, 'legislature', 'sources') + (('cannabis_status', 'federal') if hemp else ()):
        if key not in d:
            err(f'{p}: missing "{key}"')
    if hemp:
        if d.get('program') != 'hemp':
            err(f'{p}: program must be hemp')
    elif d.get('program') not in ('adult-use', 'medical-only'):
        err(f'{p}: program must be adult-use or medical-only')
    srcs = {}
    for s in d.get('sources', []):
        sid = s.get('id')
        if not sid or sid in srcs:
            err(f'{p}: source id missing or repeated: {sid}')
        srcs[sid] = s
        if s.get('kind') not in KINDS:
            err(f'{p}: source {sid} kind {s.get("kind")!r}')
        if not str(s.get('url', '')).startswith('https://') and not str(s.get('url', '')).startswith('http://'):
            err(f'{p}: source {sid} needs a url')
        if not DATE.match(str(s.get('retrieved_on', ''))):
            err(f'{p}: source {sid} retrieved_on must be YYYY-MM-DD')
        for f in ('title', 'publisher'):
            if not s.get(f):
                err(f'{p}: source {sid} needs {f}')
    used = set()

    def refs(where, ids, required=True):
        if required and not ids:
            err(f'{p}: {where} has no source_ids')
        for sid in ids or []:
            used.add(sid)
            if sid not in srcs:
                err(f'{p}: {where} cites unknown source {sid}')

    refs('regulator', (d.get('regulator') or {}).get('source_ids'))
    for lt in d.get('license_types', []):
        if lt.get('category') not in categories:
            err(f'{p}: license {lt.get("id")} category {lt.get("category")!r}')
        refs(f'license {lt.get("id")}', lt.get('source_ids'))
    seen = set()
    for t in d.get('topics', []):
        tid = t.get('id')
        if tid not in topics:
            err(f'{p}: topic id {tid!r} is not a standard topic')
        if tid in seen:
            err(f'{p}: topic {tid} repeated')
        seen.add(tid)
        for c in t.get('applies_to', []):
            if c not in categories:
                err(f'{p}: topic {tid} applies_to {c!r}')
        if not t.get('plain'):
            err(f'{p}: topic {tid} needs plain')
        refs(f'topic {tid}', t.get('source_ids'))
        for q in t.get('qa', []):
            if q.get('a') not in ('yes', 'no', 'depends'):
                err(f'{p}: topic {tid} answer must be yes/no/depends: {q.get("q")}')
            if not q.get('q') or not q.get('detail'):
                err(f'{p}: topic {tid} question needs q and detail')
            refs(f'topic {tid} question', q.get('source_ids'))
    for pol in d.get('policies', []):
        if pol.get('policy') not in policies:
            err(f'{p}: policy id {pol.get("policy")!r} is not standard')
        if pol.get('required') not in ('required', 'expected'):
            err(f'{p}: policy {pol.get("policy")} required must be required/expected')
        for c in pol.get('applies_to', []):
            if c not in categories:
                err(f'{p}: policy {pol.get("policy")} applies_to {c!r}')
        refs(f'policy {pol.get("policy")}', pol.get('source_ids'))
    for pp in d.get('pain_points', []):
        for f in ('id', 'title', 'who', 'problem'):
            if not pp.get(f):
                err(f'{p}: pain point needs {f}')
        refs(f'pain point {pp.get("id")}', pp.get('source_ids'))
        for r in pp.get('reform_ideas', []):
            if not r.get('idea'):
                err(f'{p}: pain point {pp.get("id")} reform idea needs idea')
            refs(f'pain point {pp.get("id")} reform', r.get('source_ids'), required=False)
    comp = d.get(compkey, {})
    for m in metrics:
        if m not in comp:
            err(f'{p}: comparison missing {m} (use null when not established)')
        elif comp[m] is not None:
            if not comp[m].get('display'):
                err(f'{p}: comparison {m} needs display')
            refs(f'comparison {m}', comp[m].get('source_ids'))
    if hemp:
        cs = d.get('cannabis_status') or {}
        if cs.get('licensable') not in ('none', 'medical', 'tribal'):
            err(f'{p}: cannabis_status.licensable must be none, medical or tribal')
        for f in ('plain', 'illegal'):
            if not cs.get(f):
                err(f'{p}: cannabis_status needs {f}')
        refs('cannabis_status', cs.get('source_ids'))
        for i, x in enumerate(cs.get('pending') or []):
            if not x.get('text'):
                err(f'{p}: cannabis_status pending {i} needs text')
            refs(f'cannabis_status pending {i}', x.get('source_ids'))
        if not (d.get('federal') or {}).get('plain'):
            err(f'{p}: federal needs plain')
        refs('federal', (d.get('federal') or {}).get('source_ids'))
    if (hemp or p in ('GA', 'IA', 'TX')) and '\u2014' in json.dumps(d, ensure_ascii=False):
        err(f'{p}: no em dashes')
    leg = d.get('legislature') or {}
    if not str(leg.get('find_legislator_url', '')).startswith('http'):
        err(f'{p}: legislature.find_legislator_url missing')
    refs('legislature', leg.get('source_ids'))
    op = d.get('operating_rules') or {}
    for k in ('retention', 'camera_days'):
        if op.get(k):
            refs(f'operating_rules {k}', op[k].get('source_ids'))
    for i, pt in enumerate(op.get('points', [])):
        if not pt.get('text'):
            err(f'{p}: operating_rules point {i} needs text')
        for pid in pt.get('policies', []):
            if pid != 'all' and pid not in policies:
                err(f'{p}: operating_rules point {i} policy {pid!r}')
        refs(f'operating_rules point {i}', pt.get('source_ids'))
    unused = set(srcs) - used
    if unused:
        err(f'{p}: sources never cited (cite them or remove): {sorted(unused)}')
    return errors


# ---------------------------------------------------------------- pages
# Built through build_national.pages(), so these share the national shell (menu, footer, visit counter).
HUB = 'cannabis-compliance.html'
TEMPLATES = 'cannabis-compliance-templates.html'
COMPARE = 'cannabis-compliance-compare.html'
OHIO_PAGE = 'https://ohioweed.org/compliance.html'
AOV_PAGE = 'ohio-anything-of-value-policy.html'
PROCEDURES = 'cannabis-compliance-procedures.html'
CORE = [('security', 'lock', 'Security'), ('inventory', 'box', 'Inventory'), ('track-trace', 'tag', 'Track and trace'),
        ('advertising', 'chat', 'Advertising'), ('vendor-gifts', 'gift', 'Gifts and inducements')]
ALLOWED_FILLS = {'business', 'owner', 'owner_title', 'license', 'address', 'state_name', 'regulator', 'track_system',
                 'effective', 'review_date', 'phone', 'email', 'retention', 'camera_days'}

CAT_LABEL = {'cultivation': 'Growers', 'manufacturing': 'Manufacturers', 'distribution': 'Distributors', 'retail': 'Retailers',
             'delivery': 'Delivery', 'testing': 'Labs', 'microbusiness': 'Microbusinesses', 'all': 'Every license', 'hemp': 'Hemp',
             'hemp-grower': 'Hemp growers', 'hemp-processor': 'Hemp processors and makers', 'hemp-wholesale': 'Hemp wholesalers',
             'hemp-retail': 'Hemp stores', 'hemp-testing': 'Hemp labs'}
TOPIC_ICON = {'licensing': 'id', 'local-approval': 'pin', 'track-trace': 'tag', 'security': 'lock', 'inventory-records': 'box',
              'testing': 'flask', 'packaging-labeling': 'tag', 'advertising': 'chat', 'waste': 'trash', 'pesticides-environment': 'drop',
              'employees': 'people', 'sales-limits': 'scale', 'delivery-transport': 'truck', 'taxes': 'dollar',
              'inspections-recalls': 'alert', 'ownership-changes': 'doc', 'banking': 'dollar',
              'cannabis-law': 'scale', 'growing-sampling': 'leaf', 'processing': 'flask', 'products-allowed': 'check', 'retail-sales': 'store',
              'age-id': 'id', 'waste-disposal': 'trash', 'local-rules': 'pin', 'federal-hemp': 'book'}
METRIC_LABEL = {
    'smallest_cultivation_annual_fee': 'Smallest grow license, yearly fee', 'application_fee': 'Application fee',
    'retail_excise_tax': 'Cannabis tax on retail sales', 'other_cannabis_taxes': 'Other cannabis taxes',
    'track_trace_system': 'Track-and-trace system', 'small_or_craft_cultivation_license': 'Small or craft grow license',
    'microbusiness_license': 'Microbusiness license', 'license_cap': 'Cap on licenses', 'local_opt_out': 'Towns can say no',
    'delivery_allowed': 'Delivery allowed', 'social_equity_program': 'Social equity program',
    'direct_to_consumer_from_farm': 'Farms can sell straight to customers'}

HEMP_METRIC_LABEL = {
    'grower_regulator': 'Who licenses growers', 'grower_fee': 'Grower license fee', 'processor_license': 'Processor or maker license',
    'processor_fee': 'Processor or maker fee', 'retail_license': 'Store license', 'retail_fee': 'Store fee', 'min_age': 'Minimum age to buy',
    'thc_limit': 'THC limit', 'smokable_hemp': 'Smokable hemp', 'converted_thc': 'Delta-8 and similar', 'product_tax': 'Hemp product tax',
    'product_testing': 'Product testing'}

EXTRA_PATHS = {
    'box': 'M3 8l9-5 9 5v8l-9 5-9-5zM3 8l9 5 9-5M12 13v8',
    'download': 'M12 3v12M7 10l5 5 5-5M4 20h16',
    'pin': 'M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11zM12 12.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z',
    'trash': 'M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14M10 11v6M14 11v6',
    'truck': 'M3 6h11v10H3zM14 10h4l3 3v3h-7M7 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM17 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4z',
    'store': 'M4 10v10h16V10M3 10l2-6h14l2 6zM9 20v-6h6v6',
    'doc': 'M6 3h9l4 4v14H6zM14 3v5h5M9 12h7M9 16h7',
    'wind': 'M3 8h11a3 3 0 1 0-3-3M3 12h15a3 3 0 1 1-3 3M3 16h7',
    'fire': 'M12 3c1 4 5 5 5 10a5 5 0 0 1-10 0c0-2 1-3 2-4 0 2 1 3 2 3 0-4-1-6 1-9z',
    'megaphone': 'M3 10v4h4l7 4V6L7 10zM17 9a4 4 0 0 1 0 6M7 14l1 6h3l-1-5',
    'pen': 'M4 20l4-1 11-11-3-3L5 16zM14 6l3 3',
    'compare': 'M4 20V10M10 20V4M16 20v-8M22 20H2',
    'question': 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6M12 17h.01',
}


def _paths():
    import budtender_guide
    out = dict(budtender_guide.PATHS)
    out.update(EXTRA_PATHS)
    return out


def svg(name, size=None):
    d = _paths().get(name) or _paths()['doc']
    s = f' width="{size}" height="{size}"' if size else ''
    return (f'<svg aria-hidden="true" focusable="false" viewBox="0 0 24 24"{s} fill="none" stroke="currentColor" stroke-width="2" '
            f'stroke-linecap="round" stroke-linejoin="round"><path d="{d}"/></svg>')


def load_states():
    out = {}
    for f in sorted((DATA / 'states').glob('*.json')):
        d = json.loads(f.read_text(encoding='utf-8'))
        out[d['state']] = d
    return out


def load_hemp():
    """Hemp business guides (owner direction, December 24, 2026): their own pages, never mixed into the cannabis program figures."""
    out = {}
    for f in sorted((DATA / 'hemp').glob('*.json')):
        d = json.loads(f.read_text(encoding='utf-8'))
        out[d['state']] = d
    return out


def is_hemp(d):
    return d.get('program') == 'hemp'


def load_templates():
    pols, srcs = [], {}
    for f in sorted(DATA.glob('templates-*.json')):
        d = json.loads(f.read_text(encoding='utf-8'))
        pols += d['policies']
        for s in d.get('sources', []):
            srcs[s['id']] = s
    return pols, srcs


def load_hub():
    return json.loads((DATA / 'hub.json').read_text(encoding='utf-8'))


def state_page_name(nat, name):
    return nat.slug(name) + '-cannabis-compliance.html'


def hemp_page_name(nat, name):
    return nat.slug(name) + '-hemp-compliance.html'


def guide_name(nat, d):
    return hemp_page_name(nat, d['name']) if is_hemp(d) else state_page_name(nat, d['name'])


def policy_page(nat, d, policy_id):
    """The address of a state's policy document; a hemp guide's documents always say hemp."""
    if is_hemp(d):
        return f'{nat.slug(d["name"])}-hemp-{re.sub("^hemp-", "", policy_id)}-policy.html'
    return f'{nat.slug(d["name"])}-cannabis-{policy_id}-policy.html'


def and_list(items):
    items = list(items)
    return items[0] if len(items) == 1 else ' and '.join(items) if len(items) == 2 else ', '.join(items[:-1]) + ' and ' + items[-1]


def regulator_for(d, cats=()):
    """Who a rule's business answers to. A hemp state can split growers, makers and stores between agencies."""
    regs = d.get('regulators') or {}  # {category: agency}; a category it leaves out has no hemp licensing agency in that state
    if not regs:
        return d['regulator']['name']
    who = {'hemp-grower': 'growers', 'hemp-processor': 'makers', 'hemp-wholesale': 'wholesalers', 'hemp-retail': 'stores'}
    cats = set(cats or ['all'])
    if 'all' in cats:
        cats = set(who)
    cover = {}
    for c in [*who, *sorted(cats - set(who))]:
        if c in cats:
            if regs.get(c) or regs.get('all'):
                cover.setdefault(regs.get(c) or regs.get('all'), []).append(who.get(c, 'labs'))
    if not cover:
        return f'the agency that oversees your business ({d["name"]} has no hemp license for {and_list([who.get(c, "labs") for c in who if c in cats] or ["this work"])})'
    if len(cover) == 1:
        return next(iter(cover))
    return 'the agency that licenses you (' + ', '.join(f'{n} for {and_list(w)}' for n, w in cover.items()) + ')'


def regulator_short(name):
    """The name used inside sentences: the header of a policy already says which agency that is."""
    return re.sub(r'^(the agency that (?:oversees|licenses)[^(]*?) \(.*\)$', r'\1', name)


def state_link(nat, code, name):
    """The line or lines a state's main page carries when the state has compliance data."""
    hemp = (f'<li><a href="{hemp_page_name(nat, name)}">Grow, make or sell hemp in {nat.esc(name)}?</a> The hemp business rules in plain words, '
            'with free written policies ready to adopt</li>') if (DATA / 'hemp' / f'{code}.json').exists() else ''
    if not (DATA / 'states' / f'{code}.json').exists():
        return hemp
    return hemp + (f'<li><a href="{state_page_name(nat, name)}">Run a cannabis business in {nat.esc(name)}?</a> The rules in plain words, '
            'yes and no answers, free written policies ready to adopt, and how to ask lawmakers to fix rules that don’t work</li>')


class Cites:
    def __init__(self, nat, sources, prefix='src'):
        self.nat, self.sources, self.order, self.prefix = nat, sources, [], prefix

    def __call__(self, ids):
        out = []
        for sid in ids or []:
            if sid not in self.sources:
                raise SystemExit(f'compliance: unknown source {sid}')
            if sid not in self.order:
                self.order.append(sid)
            n = self.order.index(sid) + 1
            out.append(f'<a href="#{self.prefix}-{n}" aria-label="Source {n}">[{n}]</a>')
        return (' <span class="cites">' + ''.join(out) + '</span>') if out else ''

    def render(self, heading='Sources'):
        from permissions_page import KIND_LABEL
        esc = self.nat.esc
        if not self.order:
            return ''
        rows = []
        for n, sid in enumerate(self.order, 1):
            s = self.sources[sid]
            rows.append(f'<li id="{self.prefix}-{n}"><a href="{esc(s["url"])}" target="_blank" rel="noopener">{esc(s["title"])}</a> · '
                        f'{esc(s["publisher"])} · {esc(KIND_LABEL.get(s["kind"], s["kind"]))} · checked {self.nat.long_date(s["retrieved_on"])}</li>')
        return f'<h2 id="sources">{heading}</h2><ol class="sources">' + ''.join(rows) + '</ol>'


CSS = (
    '.ch-hero{background:var(--card);border:1px solid var(--line);border-left:6px solid var(--gold);border-radius:14px;padding:14px 20px;margin:12px 0}'
    '.ch-hero p{margin:.35em 0}.ch-hero .big{font-size:1.18rem;font-weight:750}'
    '.mi{display:inline-grid;place-items:center;width:40px;height:40px;border-radius:10px;background:var(--mint);color:var(--green);flex:none}.mi svg{width:24px;height:24px}'
    '.jump{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0;padding:0;list-style:none}.jump a{display:inline-flex;align-items:center;gap:6px;min-height:44px;padding:6px 14px;border-radius:999px;'
    'background:var(--card);border:1px solid var(--line);text-decoration:none;color:var(--ink);font-weight:650}.jump a svg{width:18px;height:18px;color:var(--green2)}'
    '.jump a:hover,.jump a:focus-visible{border-color:var(--green2);background:var(--mint)}'
    '.cta{display:inline-flex;align-items:center;gap:8px;min-height:52px;padding:0 22px;border-radius:12px;background:var(--green);color:#fff;font-weight:800;text-decoration:none;margin:6px 10px 6px 0}'
    '.cta.gold{background:var(--gold);color:#221c08}.cta svg{width:22px;height:22px}.cta:hover,.cta:focus-visible{outline:3px solid var(--ink);outline-offset:2px}'
    '.paths3{list-style:none;padding:0;margin:16px 0;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,270px),1fr));gap:14px}'
    '.paths3 li{background:var(--card);border:1px solid var(--line);border-top:6px solid var(--green2);border-radius:16px;padding:16px 18px;display:flex;flex-direction:column;gap:6px}'
    '.paths3 li.gold{border-top-color:var(--gold)}.paths3 h2,.paths3 h3{margin:.2em 0;font-size:1.3rem}.paths3 p{margin:0}.paths3 .cta{margin-top:auto;align-self:flex-start}'
    '.stgrid{list-style:none;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,210px),1fr));gap:10px;margin:10px 0}'
    '.stgrid a{display:flex;flex-direction:column;min-height:64px;padding:10px 14px;background:var(--card);border:1px solid var(--line);border-radius:12px;text-decoration:none;color:var(--ink)}'
    '.stgrid a strong{color:var(--link);text-decoration:underline;text-underline-offset:3px}.stgrid a span{font-size:.88rem;color:var(--soft)}'
    '.stgrid a:hover,.stgrid a:focus-visible{border-color:var(--green2);box-shadow:0 6px 18px rgba(23,35,30,.1)}'
    '.topic{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:14px 20px;margin:16px 0;scroll-margin-top:12px}'
    '.topic>header{display:flex;gap:12px;align-items:center}.topic>header h3{margin:0;font-size:1.25rem}.who{font-size:.9rem;color:var(--soft);margin:2px 0 0}'
    '.qa{list-style:none;padding:0;margin:10px 0}.qa li{display:grid;grid-template-columns:76px 1fr;gap:4px 12px;padding:10px 0;border-top:1px solid var(--line)}'
    '.qa .q{font-weight:700;margin:0}.qa p{margin:.15em 0}.qa .cit{font-size:.88rem;color:var(--soft)}'
    '.yn{display:inline-flex;align-items:center;justify-content:center;gap:4px;min-height:30px;padding:2px 8px;border-radius:999px;font-weight:800;font-size:.85rem;color:#fff;align-self:start}'
    '.yn svg{width:16px;height:16px}.yn.yes{background:#2f6b28}.yn.no{background:#9a3b27}.yn.depends{background:#7a5b00}'
    '.tbl{overflow-x:auto;margin:10px 0;border:1px solid var(--line);border-radius:12px}.tbl:focus-visible{outline:3px solid var(--link)}'
    '.tbl table{border-collapse:collapse;width:100%;min-width:640px;background:var(--card)}.tbl th,.tbl td{text-align:left;vertical-align:top;padding:8px 10px;border-bottom:1px solid var(--line);font-size:.95rem}'
    '.tbl thead th{background:var(--mint)}.tbl tbody th{font-weight:700}'
    '.pain{background:var(--card);border:1px solid var(--line);border-left:6px solid #b4513a;border-radius:14px;padding:12px 20px;margin:16px 0}'
    '.pain h3{margin:.3em 0}.pain .else{background:var(--mint);border-radius:10px;padding:8px 12px}.pain ul{margin:.3em 0}'
    '.req{background:var(--note);border-radius:10px;padding:8px 14px;margin:8px 0}'
    '.pol{border-top:1px solid var(--line);padding:10px 0}.pol h3{display:flex;gap:8px;align-items:center;margin:.2em 0;font-size:1.08rem}'
    '.badge{display:inline-block;padding:1px 9px;border-radius:999px;font-size:.8rem;font-weight:800;color:#fff;background:#2f6b28;vertical-align:2px}.badge.exp{background:#5a5a5a}'
    'details.more summary{cursor:pointer;font-weight:700;color:var(--link);min-height:44px;display:flex;align-items:center}'
    '.offer{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:10px 22px 14px;margin:24px 0}.offer h2{display:flex;align-items:center;gap:10px;font-size:1.25rem}'
    '.give{background:var(--mint);border-radius:16px;padding:10px 22px 16px;margin:24px 0}.give h2{display:flex;align-items:center;gap:10px}.give h2 svg{color:#b4513a}'
    '.bars{list-style:none;padding:0;margin:10px 0;max-width:760px}.bars li{display:grid;grid-template-columns:150px 1fr 90px;gap:10px;align-items:center;margin:4px 0;font-size:.93rem}'
    '.bars .bar{background:var(--mint);border-radius:6px;min-height:26px;position:relative}.bars .bar span{display:block;height:100%;min-height:26px;background:var(--green2);border-radius:6px}'
    '.bars b{color:var(--ink)}'
    '.letter label{display:block;font-weight:700;margin:10px 0 4px}.letter input[type=text],.letter select,.letter textarea{font:inherit;width:100%;max-width:640px;padding:8px;border:1px solid var(--soft);border-radius:8px;background:var(--card);color:var(--ink)}'
    '.letter textarea{min-height:280px;max-width:820px}.letter fieldset{border:1px solid var(--line);border-radius:12px;padding:8px 14px;margin:10px 0}'
    '.letter fieldset label{display:flex;gap:8px;align-items:flex-start;font-weight:600;min-height:44px}.letter input[type=checkbox]{width:22px;height:22px;flex:none;margin-top:3px}'
    '.btns{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}.btns button,.btns a.b{font:inherit;font-weight:800;min-height:48px;padding:0 18px;border-radius:10px;border:2px solid var(--green);background:var(--card);color:var(--ink);cursor:pointer;display:inline-flex;align-items:center;text-decoration:none}'
    '.btns button.primary{background:var(--green);color:#fff}.btns button:focus-visible,.btns a.b:focus-visible{outline:3px solid var(--link);outline-offset:2px}'
    '.sources{font-size:.9rem}.sources li{margin:.3em 0;overflow-wrap:anywhere}'
    '@media(max-width:560px){.qa li{grid-template-columns:1fr}.bars li{grid-template-columns:1fr 70px}.bars li a{grid-column:1/-1}}'
    '@media(prefers-color-scheme:dark){.cta{background:#2f6d50}}'
)


def yn(a):
    label = {'yes': 'Yes', 'no': 'No', 'depends': 'Depends'}[a]
    ic = {'yes': 'check', 'no': 'x', 'depends': 'question'}[a]
    return f'<span class="yn {a}">{svg(ic)}{label}</span>'


def money(v):
    return f'${v:,.0f}' if v is not None else ''


def comparison(d):
    return d['hemp_comparison'] if is_hemp(d) else d['comparison']


def metric_stats(states, key, field):
    vals = sorted(comparison(d)[key][field] for d in states.values()
                  if comparison(d).get(key) and isinstance(comparison(d)[key].get(field), (int, float)))
    if not vals:
        return None
    mid = len(vals) // 2
    med = vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2
    return {'n': len(vals), 'median': med, 'min': vals[0], 'max': vals[-1], 'vals': vals}


def standing(value, stats):
    """A measurable comparison: how many programs with a figure charge less, the same, or more."""
    lower = sum(1 for v in stats['vals'] if v < value)
    higher = sum(1 for v in stats['vals'] if v > value)
    return lower, higher


HEMP_ONLY_FOR = {'pesticide-ipm': {'hemp-grower'}, 'water-environment': {'hemp-grower', 'hemp-processor'}, 'odor-control': {'hemp-grower', 'hemp-processor'}}


def fits(template, category):
    """Does a template suit this kind of business? A template marked "hemp" suits every hemp business, less the farm-only ones."""
    a = template['applies_to']
    if category in a:
        return True
    return category.startswith('hemp-') and 'hemp' in a and category in HEMP_ONLY_FOR.get(template['id'], {category})


def template_names():
    pols, _ = load_templates()
    return {p['id']: p['name'] for p in pols}


def federal_hemp():
    """data/hemp-federal.json, with its sources in the shape this module's source list uses."""
    f = json.loads((ROOT / 'data/hemp-federal.json').read_text(encoding='utf-8'))
    srcs = {}
    for s in f['sources']:
        law = re.search(r'U\.S\.C\.|\(enrolled\)|Public Laws', s['title'])
        srcs['fedhemp-' + s['id']] = {'title': s['title'], 'publisher': s['publisher'], 'url': s['url'], 'kind': 'statute' if law else 'government',
                                      'retrieved_on': s['checked']}
    return f, srcs


def cannabis_section(nat, d, cite):
    """What a hemp guide says about cannabis itself, so nobody takes it for a cannabis license guide."""
    esc, c, name = nat.esc, d['cannabis_status'], d['name']
    pending = ''.join(f'<li>{esc(x["text"])}{cite(x.get("source_ids"))}</li>' for x in c.get('pending') or [])
    guide = (f'<p><a href="{state_page_name(nat, name)}">{esc(name)} medical cannabis compliance guide</a>: licenses, rules and free policies for that program.</p>'
             if (DATA / 'states' / f'{d["state"]}.json').exists() else '')
    return ('<section id="cannabis" aria-labelledby="can-h"><h2 id="can-h">' + svg('scale', 26) + f' Cannabis in {esc(name)}</h2>'
            f'<p><strong>Can anyone get a license to grow, make or sell cannabis here?</strong> {esc(c["plain"])}{cite(c["source_ids"])}</p>{guide}'
            f'<h3>What stays illegal</h3><p>{esc(c["illegal"])}{cite(c["source_ids"])}</p>'
            + (f'<h3>Bills and reform</h3><ul>{pending}</ul>' if pending else '') + '</section>')


def federal_section(nat, d, cite, fed):
    esc, name = nat.esc, d['name']
    fc = lambda ids: cite(['fedhemp-' + i for i in ids or []])  # noqa: E731
    prods = ''.join(f'<li><strong>{esc(x["name"])}:</strong> {esc(x["verdict"])}.{fc(x["source_ids"])}</li>' for x in fed['products'])
    grow = ''.join(f'<li><strong>{esc(x["title"])}:</strong> {esc(x["text"])}{fc(x["source_ids"])}</li>' for x in fed.get('growers') or [])
    return ('<section id="federal" aria-labelledby="fed-h"><h2 id="fed-h">' + svg('book', 26) + ' Federal hemp rules that apply in every state</h2>'
            f'<h3>How the federal change lands in {esc(name)}</h3><p>{esc(d["federal"]["plain"])}{cite(d["federal"]["source_ids"])}</p>'
            f'<h3>Which products still count as hemp under federal law</h3><ul>{prods}</ul>'
            + (f'<h3>If you grow hemp</h3><ul>{grow}</ul>' if grow else '')
            + '<p><a href="hemp.html">The federal hemp rules in full, with dates and sources</a></p></section>')


def set_types(d, hub):
    """(business type, policy ids) for every kind of business the state has rules or a license for, with the policies that apply to it."""
    tnames, out, seen = template_names(), [], set()
    licensed = {lt.get('category') for lt in d.get('license_types', [])}
    for bt in hub['business_types']:
        cat = bt['category']
        if cat in seen or cat.startswith('hemp-') != is_hemp(d):
            continue
        cats = {cat} | ({'hemp-wholesale'} if cat == 'hemp-retail' else set())
        if not (cats & licensed or any(cats & set(p.get('applies_to', [])) for p in d['policies'])):
            continue
        ids = []
        for p in d['policies']:
            a = set(p.get('applies_to') or ['all'])
            if p['policy'] in tnames and p['policy'] not in ids and (cat == 'microbusiness' or 'all' in a or a & cats):
                ids.append(p['policy'])
        if ids:
            seen.add(cat)
            out.append((bt, ids))
    return out


SET_CSS = ('.sets{list-style:none;padding:0;margin:12px 0;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:12px}'
           '.sets li{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 16px}.sets h3{margin:.1em 0;font-size:1.1rem;display:flex;gap:10px;align-items:center}'
           '.sets p{margin:.2em 0}#set-status{min-height:1.6em;font-weight:650}#set-print{display:none}'
           '@media print{body.printing-set>*:not(#set-print){display:none!important}body.printing-set #set-print{display:block;color:#111}'
           '#set-print .pdoc{break-before:page}#set-print table{border-collapse:collapse;width:100%;margin:8px 0}#set-print th,#set-print td{border:1px solid #999;padding:5px;text-align:left;vertical-align:top}'
           '#set-print thead{display:table-header-group}#set-print tr{break-inside:avoid}#set-print h2,#set-print h3{break-after:avoid}#set-print a{color:#111}}')


def set_section(nat, d, hub):
    """One download of every policy a kind of business needs in this state (owner direction, December 24, 2026)."""
    esc, name, tn = nat.esc, d['name'], template_names()
    types = set_types(d, hub)
    if not types:
        return ''
    ids = list(dict.fromkeys(i for _, x in types for i in x))
    docs = [[doc_title(d, tn[i]), policy_page(nat, d, i)] for i in ids]
    kind = 'hemp' if is_hemp(d) else 'cannabis'
    data = {'state': name, 'kind': kind, 'file': f'{nat.slug(name)}-{kind}', 'checked': nat.long_date(d['as_of']), 'docs': docs,
            'types': [{'id': bt['id'], 'name': bt['name'], 'docs': [ids.index(i) for i in x]} for bt, x in types]}
    cards = ''.join(f'<li><h3><span class="mi">{svg(bt["icon"])}</span>{esc(bt["name"])}</h3><p>{len(x)} {"policy" if len(x) == 1 else "policies"}</p>'
                    f'<div class="btns"><button type="button" class="primary" data-set="{bt["id"]}" aria-label="Download for Word: {esc(bt["name"])} set">Download for Word</button>'
                    f'<button type="button" data-set="{bt["id"]}" data-print aria-label="Print: {esc(bt["name"])} set">Print</button></div></li>' for bt, x in types)
    extra = (f'<li><a href="{AOV_PAGE}">Anything of value (gifts and inducements)</a>, every Ohio license, required January 1, 2027 (separate download)</li>' if d['state'] == 'OH' and not is_hemp(d) else '')
    links = ''.join(f'<li><a href="{h}">{esc(n)}</a></li>' for n, h in docs)
    return ('<section id="set" aria-labelledby="set-h"><h2 id="set-h">' + svg('download', 26) + ' Download the full set</h2>'
            f'<p>Every {esc(name)} {kind} policy your kind of business needs, in one Word file you can edit. Pick what you do.</p>'
            f'<ul class="sets">{cards}</ul><p id="set-status" role="status" aria-live="polite"></p>'
            f'<details class="more"><summary>Or open the policies one at a time ({len(docs)})</summary><ul>{links}{extra}</ul></details>'
            f'<script type="application/json" id="set-data">{_json_script(data)}</script>'
            '<script src="../assets/compliance-docx.js" defer></script><script src="../assets/compliance-set.js" defer></script></section>')


def doc_title(d, name):
    """A template's name on a state's page: hemp guides never call a policy a cannabis policy."""
    return re.sub(r'\b[Cc]annabis (and|or) hemp\b', lambda m: 'Hemp' if m.group(0)[0] == 'C' else 'hemp', name) if is_hemp(d) else name


def state_page(nat, d, states, hub):
    """One state's guide: its cannabis program, or (program "hemp") its hemp businesses."""
    esc = nat.esc
    code, name = d['state'], d['name']
    hemp = is_hemp(d)
    kind = 'hemp' if hemp else 'cannabis'
    fed, fedsrc = federal_hemp() if hemp else (None, {})
    cite = Cites(nat, {**fedsrc, **{s['id']: s for s in d['sources']}})
    names = {k: doc_title(d, v) for k, v in template_names().items()}
    page = guide_name(nat, d)
    small = [p for p in d['pain_points'] if re.search(r'small|craft|micro|cottage|tier 1|caregiver', p['who'] + ' ' + p['title'], re.I)]
    prog = 'adult use and medical' if d['program'] == 'adult-use' else 'medical only'
    reg = d['regulator']
    body = [f'<p class="crumbs"><a href="index.html">Home</a> › <a href="{HUB}">Cannabis business compliance</a> › {esc(name)}{" hemp" if hemp else ""}</p>',
            f'<h1>{esc(name)} hemp business compliance, in plain words</h1>' if hemp else f'<h1>{esc(name)} cannabis compliance, in plain words</h1>',
            nat.for_you((f'Growing, making or selling hemp in {esc(name)}?' if hemp else f'Running a licensed cannabis business in {esc(name)}, or thinking about it?')
                        + ' Here is what the rules ask of you, '
                        'in everyday words with straight yes and no answers, the written policies you need, and what you can do when a rule '
                        'doesn’t work in real life.'),
            f'<div class="ch-hero"><p class="big">{esc(d["summary"])}</p>'
            + (f'<p><strong>This is a guide to hemp, not cannabis.</strong> {esc(d["cannabis_status"]["plain"])}{cite(d["cannabis_status"]["source_ids"])} '
               + (f'<a href="{state_page_name(nat, name)}">Go to the {esc(name)} medical cannabis guide</a>.' if code in states else '<a href="#cannabis">More on cannabis here</a>.') + '</p>' if hemp else '')
            + (f'<p>Hemp agency:' if hemp else f'<p>Program: <strong>{prog}</strong> · Regulator:') + f' <a href="{esc(reg["url"])}" target="_blank" rel="noopener">{esc(reg["name"])}</a>{cite(reg["source_ids"])}'
            + (f' · <a href="{esc(reg["rules_url"])}" target="_blank" rel="noopener">The rules</a>' if reg.get('rules_url') else '')
            + (f' · <a href="{esc(reg["contact_url"])}" target="_blank" rel="noopener">Contact the regulator</a>' if reg.get('contact_url') else '')
            + f'</p><p class="muted">Researched {nat.long_date(d["as_of"])} from the sources listed at the bottom. Rules change: check the regulator’s current rules before you rely on any one answer.</p></div>',
            f'<a class="cta gold" href="#set">{svg("download")}Download the full policy set</a>'
            f'<a class="cta" href="{TEMPLATES}?state={code}{"&amp;type=hemp" if hemp else ""}">{svg("doc")}Build them with your details filled in</a>']
    if not hemp and (DATA / 'hemp' / f'{code}.json').exists():
        body.append(f'<p class="req">{svg("leaf", 20)} <strong>Hemp business?</strong> Hemp has its own licenses and rules here: <a href="{hemp_page_name(nat, name)}">{esc(name)} hemp business guide</a>.</p>')
    if code == 'OH' and not hemp:
        body.append(aov_callout(nat))
    jump = [('licenses', 'id', 'Licenses and fees'), ('rules', 'book', 'The rules, plain'), ('policies', 'doc', 'Written policies'),
            ('set', 'download', 'Download the full set'), ('pain', 'alert', 'Where the rules pinch'), ('compare', 'compare', 'How it compares'),
            ('lawmakers', 'megaphone', 'Tell your lawmakers')]
    if hemp:
        jump[1:1] = [('cannabis', 'scale', f'Cannabis in {esc(name)}'), ('federal', 'book', 'Federal hemp rules')]
    if small:
        jump.insert(0, ('small', 'leaf', 'Small operators'))
    body.append('<nav aria-label="On this page"><ul class="jump">' + ''.join(f'<li><a href="#{a}">{svg(i)}{t}</a></li>' for a, i, t in jump) + '</ul></nav>')
    if code == 'OH' and not hemp:
        body.append(f'<p class="req">Ohio businesses: <a href="{OHIO_PAGE}">OhioWeed.org’s policy page</a> has Ohio’s written-policy rules by license type and Travis’s Ohio policy builder.</p>')
    if small:
        body.append('<section id="small" aria-labelledby="small-h"><h2 id="small-h">If you’re a small operator</h2>'
                    '<p>These are the rules that land hardest on the smallest businesses here. Each one is below with the numbers, how other states handle it, '
                    'and changes you could ask for.</p><ul>' + ''.join(f'<li><a href="#pain-{esc(p["id"])}">{esc(p["title"])}</a> ({esc(p["who"])})</li>' for p in small)
                    + '</ul></section>')
    # licenses
    body.append('<section id="licenses" aria-labelledby="lic-h"><h2 id="lic-h">' + svg('id', 26) + ' Licenses and fees</h2>'
                f'<div class="tbl" tabindex="0" role="region" aria-label="{esc(name)} license types and fees"><table><thead><tr><th scope="col">License</th><th scope="col">Who it’s for</th>'
                '<th scope="col">What it lets you do</th><th scope="col">Application</th><th scope="col">Each year</th></tr></thead><tbody>')
    for lt in d['license_types']:
        body.append(f'<tr><th scope="row">{esc(lt["name"])}</th><td>{CAT_LABEL.get(lt["category"], lt["category"])}</td>'
                    f'<td>{esc(lt.get("plain") or "")}{cite(lt["source_ids"])}</td><td>{esc(lt.get("application_fee") or "Not found")}</td>'
                    f'<td>{esc(lt.get("annual_fee") or "Not found")}</td></tr>')
    body.append('</tbody></table></div><p class="muted">“Not found” means the sources we read did not give the figure, not that there is no fee.</p></section>')
    if hemp:
        body.append(cannabis_section(nat, d, cite))
        body.append(federal_section(nat, d, cite, fed))
    # topics
    body.append('<section id="rules" aria-labelledby="rules-h"><h2 id="rules-h">' + svg('book', 26) + f' The rules, in plain words</h2>'
                '<p>Each topic says who it applies to, what it means, and answers the questions owners ask most. '
                '<strong>Yes</strong> means the rule requires or allows it, <strong>No</strong> means it doesn’t, and <strong>Depends</strong> tells you what it turns on.</p>'
                '<nav aria-label="Topics"><ul class="jump">' + ''.join(f'<li><a href="#t-{esc(t["id"])}">{svg(TOPIC_ICON.get(t["id"], "doc"))}{esc(t["title"])}</a></li>' for t in d['topics'])
                + '</ul></nav>')
    for t in d['topics']:
        who = ', '.join(CAT_LABEL.get(c, c) for c in t.get('applies_to', [])) or 'Every license'
        body.append(f'<section class="topic" id="t-{esc(t["id"])}" aria-labelledby="t-{esc(t["id"])}-h"><header><span class="mi">{svg(TOPIC_ICON.get(t["id"], "doc"))}</span>'
                    f'<div><h3 id="t-{esc(t["id"])}-h">{esc(t["title"])}</h3><p class="who">Applies to: {esc(who)}</p></div></header>'
                    f'<p>{esc(t["plain"])}{cite(t["source_ids"])}</p>')
        if t.get('qa'):
            body.append('<ul class="qa">')
            for q in t['qa']:
                body.append(f'<li>{yn(q["a"])}<div><p class="q">{esc(q["q"])}</p><p>{esc(q["detail"])}{cite(q.get("source_ids"))}</p>'
                            + (f'<p class="cit">Rule: {esc(q["citation"])}</p>' if q.get('citation') else '') + '</div></li>')
            body.append('</ul>')
        body.append('</section>')
    body.append('</section>')
    # policies
    body.append('<section id="policies" aria-labelledby="pol-h"><h2 id="pol-h">' + svg('doc', 26) + ' Written policies you need</h2>'
                f'<p>These are the written plans and procedures {esc(name)}’s rules require (or that inspectors expect to see). '
                f'<a href="{TEMPLATES}?state={code}{"&amp;type=hemp" if hemp else ""}">The free builder</a> turns each one into a ready-to-edit document for your business, with these requirements printed above it.'
                + ('' if hemp else f' <a href="{PROCEDURES}#st-{code}">Compare the five core procedures with other states</a>.') + '</p>')
    for pol in d['policies']:
        who = ', '.join(CAT_LABEL.get(c, c) for c in pol.get('applies_to', []))
        badge = '<span class="badge">Required</span>' if pol['required'] == 'required' else '<span class="badge exp">Expected</span>'
        items = ''.join(f'<li>{esc(i)}</li>' for i in pol.get('must_include') or [])
        doclink = (f' <a href="{policy_page(nat, d, pol["policy"])}">Free {esc(name)} policy</a>' if pol['policy'] in names else '')
        body.append(f'<div class="pol"><h3>{svg("doc", 20)} {esc(names.get(pol["policy"], pol["policy"]))} {badge}{doclink}</h3>'
                    f'<p class="who">For: {esc(who)}' + (f' · Rule: {esc(pol["citation"])}' if pol.get('citation') else '') + f'{cite(pol["source_ids"])}</p>'
                    + (f'<details class="more"><summary>What it must cover ({len(pol["must_include"])})</summary><ul>{items}</ul></details>' if items else '') + '</div>')
    body.append(f'<p><a class="cta gold" href="{TEMPLATES}?state={code}{"&amp;type=hemp" if hemp else ""}">{svg("doc")}Build these policies free</a></p></section>')
    body.append(set_section(nat, d, hub))
    # pain points
    body.append('<section id="pain" aria-labelledby="pain-h"><h2 id="pain-h">' + svg('alert', 26) + ' Where the rules pinch</h2>'
                '<p>Rules are written by lawmakers and regulators, and they can be changed. These are the places where following the rules here costs '
                'businesses the most, with how other states handle the same thing and changes people could propose.</p>')
    for p in d['pain_points']:
        ideas = ''.join(f'<li>{esc(r["idea"])}' + (f' <span class="muted">({esc(r["example"])})</span>' if r.get('example') else '')
                        + f'{cite(r.get("source_ids"))}</li>' for r in p.get('reform_ideas', []))
        body.append(f'<article class="pain" id="pain-{esc(p["id"])}" aria-labelledby="pain-{esc(p["id"])}-h"><h3 id="pain-{esc(p["id"])}-h">{esc(p["title"])}</h3>'
                    f'<p class="who">Who it hits: {esc(p["who"])}</p><p>{esc(p["problem"])}{cite(p["source_ids"])}</p>'
                    + (f'<p class="else"><strong>Elsewhere:</strong> {esc(p["elsewhere"])}</p>' if p.get('elsewhere') else '')
                    + (f'<h4>Changes you could propose</h4><ul>{ideas}</ul>' if ideas else '') + '</article>')
    body.append('</section>')
    # comparison
    body.append('<section id="compare" aria-labelledby="cmp-h"><h2 id="cmp-h">' + svg('compare', 26) + f' How {esc(name)} compares</h2>')
    peers = load_hemp() if hemp else states
    lines = (('grower_fee', 'usd', 'lowest yearly grower license fee is', money), ('retail_fee', 'usd', 'yearly hemp store fee is', money)) if hemp else (
        ('smallest_cultivation_annual_fee', 'usd', 'smallest grow license costs', money), ('retail_excise_tax', 'pct', 'cannabis tax on retail sales is', lambda v: f'{v:g}%'))
    for key, field, label, fmt in lines:
        c = comparison(d).get(key)
        st = metric_stats(peers, key, field)
        if c and isinstance(c.get(field), (int, float)) and st and st['n'] > 2:
            lower, higher = standing(c[field], st)
            body.append(f'<p class="req">{esc(name)}’s {label} <strong>{fmt(c[field])}</strong>. Of the {st["n"]} {"hemp guides" if hemp else "programs"} where we found the figure, '
                        f'{lower} are lower and {higher} are higher; the middle figure is {fmt(st["median"])}. '
                        f'<a href="{COMPARE}{"#hemp" if hemp else ""}">See every state</a>.</p>')
    body.append(f'<div class="tbl" tabindex="0" role="region" aria-label="{esc(name)} compared"><table><thead><tr><th scope="col">Measure</th><th scope="col">{esc(name)}</th></tr></thead><tbody>')
    labels = HEMP_METRIC_LABEL if hemp else METRIC_LABEL
    for key in HEMP_METRICS if hemp else METRICS:
        c = comparison(d).get(key)
        val = (esc(c['display']) + cite(c.get('source_ids'))) if c else '<span class="muted">Not established yet</span>'
        body.append(f'<tr><th scope="row">{labels[key]}</th><td>{val}</td></tr>')
    body.append('</tbody></table></div>' + (f'<p><a href="{COMPARE}#hemp">Compare all {len(peers)} hemp guides side by side</a>.</p></section>' if hemp
                                            else f'<p><a href="{COMPARE}">Compare all {len(states)} programs side by side</a>.</p></section>'))
    # lawmakers + letter
    leg = d['legislature']
    comm = ''.join(f'<li>' + (f'<a href="{esc(c["url"])}" target="_blank" rel="noopener">{esc(c["name"])}</a>' if c.get('url') else esc(c['name'])) + '</li>'
                   for c in leg.get('committees') or [])
    letter_data = [{'id': p['id'], 'title': p['title'], 'problem': p['problem'],
                    'ideas': [r['idea'] + (f' ({r["example"]})' if r.get('example') else '') for r in p.get('reform_ideas', [])]}
                   for p in d['pain_points']]
    boxes = ''.join(f'<label><input type="checkbox" name="pain" value="{esc(p["id"])}"' + (' checked' if i == 0 else '') + f'> {esc(p["title"])}</label>'
                    for i, p in enumerate(d['pain_points']))
    body.append('<section id="lawmakers" aria-labelledby="law-h"><h2 id="law-h">' + svg('megaphone', 26) + ' Tell your lawmakers</h2>'
                '<p>If a rule makes it too hard to run an honest business, the people who can change it need to hear it from the people living with it. '
                'A short letter in your own words, with the numbers from your own business, gets read.</p>'
                f'<a class="cta" href="{esc(leg["find_legislator_url"])}" target="_blank" rel="noopener">{svg("pin")}Find who represents you in {esc(name)}</a>{cite(leg["source_ids"])}'
                + (f'<p>Committees that handle ' + kind + ' bills:</p><ul>{comm}</ul>' if comm else '')
                + (f'<p>The legislature: <a href="{esc(leg["legislature_url"])}" target="_blank" rel="noopener">{esc(leg["legislature_url"])}</a></p>' if leg.get('legislature_url') else '')
                + '<form class="letter" id="letter" aria-labelledby="letter-h"><h3 id="letter-h">Write a letter</h3>'
                '<p>Pick the issues, add your details, then edit the letter into your own words. Nothing you type leaves this page unless you send it yourself.</p>'
                f'<fieldset><legend>What do you want to raise?</legend>{boxes}</fieldset>'
                '<label for="l-who">I am</label><select id="l-who">' + ('<option value="run">running a hemp business</option><option value="work">working in the hemp industry</option><option value="patient">a hemp customer</option>'
                   '<option value="care">a voter who cares how hemp is regulated</option>' if hemp else
                   '<option value="run">running a licensed cannabis business</option><option value="work">working in the cannabis industry</option>'
                   '<option value="apply">trying to get a cannabis license</option><option value="patient">a patient or customer</option><option value="care">a voter who cares how cannabis is regulated</option>') + '</select>'
                '<label for="l-town">Your town or district (optional)</label><input type="text" id="l-town" autocomplete="address-level2">'
                '<label for="l-name">Your name (optional)</label><input type="text" id="l-name" autocomplete="name">'
                '<div class="btns"><button type="button" class="primary" id="l-make">Write my letter</button></div>'
                '<label for="l-text">Your letter (edit it freely)</label><textarea id="l-text"></textarea>'
                '<div class="btns"><button type="button" id="l-copy">Copy</button><a class="b" id="l-mail" href="mailto:">Open in my email</a>'
                '<button type="button" id="l-print">Print</button></div><p id="l-status" role="status" aria-live="polite" class="muted"></p></form>'
                f'<script type="application/json" id="letter-data">{_json_script({"state": name, "kind": kind, "issues": letter_data})}</script>'
                '<script src="../assets/compliance-letter.js" defer></script></section>')
    body.append(give_box(nat))
    if not hemp:
        body.append(f'<p class="req">{svg("doc", 20)} <strong>Buying or selling?</strong> <a href="cannabis-licenses-for-sale.html?state={d["state"]}">{nat.esc(d["name"])} licenses for sale and wanted</a>'
                + (f' · <a href="{nat.slug(d["name"])}-cannabis-license-transfer.html">who has to approve a sale</a>' if (ROOT / f'data/license-transfer-rules/{d["state"]}.json').exists() else '') + '</p>')
    body.append(review_box(nat, hub, short=True))
    body.append(f'<p class="also">More: <a href="{HUB}">Compliance in every state</a> · <a href="{nat.slug(name)}.html">{esc(name)} cannabis law for everyone</a>'
                f' · <a href="cannabis-veterans.html">Veterans and cannabis</a> · <a href="https://ohioweed.org/">OhioWeed.org</a></p>')
    body.append(cite.render())
    title = f'{name} hemp business compliance: rules in plain words, free policies' if hemp else f'{name} cannabis compliance: rules in plain words, free policies'
    desc = (f'{name} {kind} business compliance in plain words: licenses and fees, {sum(len(t["qa"]) for t in d["topics"])} yes and no answers, '
            'the written policies the rules require, free templates, and how to ask lawmakers to fix rules that don’t work.')
    return nat.shell(title, desc[:300], ''.join(body), page, name, css=CSS + SET_CSS,
                     ld=[nat.breadcrumbs([('Home', ''), ('Cannabis business compliance', HUB)], page, f'{name} hemp compliance' if hemp else f'{name} compliance')])


def _json_script(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')


def give_box(nat):
    """Owner direction, December 18, 2026: the hub is a free resource; people who get value from it may give to VHG."""
    return (f'<aside class="give" aria-labelledby="give-h"><h2 id="give-h">{svg("heart", 28)} Free to use, and it stays that way</h2>'
            '<p>Every page, answer and template here is free, with no sign-up. If it saved you time, money or a headache, you can give whatever it was worth '
            'to you to Veteran Home Guardians, the Ohio veteran nonprofit that shares this guide.</p>'
            f'<a class="cta" href="{nat.GIVING_TUESDAY}" data-track="compliance:give">{svg("heart")}Give to Veteran Home Guardians</a></aside>')


def review_box(nat, hub, short=False):
    esc = nat.esc
    r = hub['review']
    price = (f'<p><strong>Fee:</strong> {esc(r["price"])}</p>' if r.get('price') else '<p><strong>Fee:</strong> email for a quote.</p>')
    mail = f'mailto:{r["email"]}?subject=' + r['subject'].replace(' ', '%20')
    if short:
        return (f'<aside class="offer" aria-labelledby="rv-h"><h2 id="rv-h">{svg("check", 24)} Want someone to check your policies?</h2>'
                f'<p>{esc(r["who"])} reviews and signs off on procedures people build here. {esc(r["limits"])}</p>'
                f'<p><a href="{HUB}#review">How the review works</a> · <a href="{esc(mail)}">{esc(r["email"])}</a></p></aside>')
    steps = ''.join(f'<li>{esc(s)}</li>' for s in r['what'])
    return (f'<section class="offer" id="review" aria-labelledby="rv-h"><h2 id="rv-h">{svg("check", 24)} Want your procedures reviewed?</h2>'
            '<p>Building your own policies here is free and always will be. If you want a second set of eyes before an inspection, a bank meeting or a sale, '
            f'{esc(r["who"])} will review them.</p><p>{esc(r["background"])}</p><ol>{steps}</ol>{price}'
            f'<p class="muted">{esc(r["limits"])}</p><p><a href="{esc(mail)}">Ask Travis about a review</a></p></section>')


def aov_callout(nat):
    """The Ohio anything-of-value rule (OAC 1301:18-9-07, effective January 1, 2027) pointed to from the hub and the Ohio page."""
    return (f'<aside class="offer" aria-labelledby="aov-h"><h2 id="aov-h">{svg("gift", 24)} Ohio: a written anything-of-value policy is required from January 1, 2027</h2>'
            '<p>OAC 1301:18-9-07 bars gifts, rebates and perks that win or reward business with other licensees, and requires every Ohio licensee to keep '
            'written policies and procedures to prove it. Get the rule in plain words, a checklist and a full policy to fill in free.</p>'
            f'<p><a class="cta gold" href="{AOV_PAGE}">{svg("doc")}Get the free Ohio policy</a></p></aside>')


def updated(nat, states):
    return f'<p class="muted">Updated {nat.long_date(max(d["as_of"] for d in states.values()))}.</p>'


def hub_page(nat, states, hub):
    esc = nat.esc
    pols, _ = load_templates()
    hemp = load_hemp()
    total_qa = sum(len(t['qa']) for d in [*states.values(), *hemp.values()] for t in d['topics'])
    covered = set(states) | set(hemp)
    everywhere = 'Every state and DC' if len(covered) == 51 else f'{len(covered)} states'
    unlicensed = [d for c, d in hemp.items() if c not in states]
    groups = [('adult-use', 'Adult use and medical'), ('medical-only', 'Medical only')]
    body = ['<p class="crumbs"><a href="index.html">Home</a> › Cannabis business compliance</p>',
            '<h1>Cannabis compliance, made plain: free policies, straight answers, and a say in the rules</h1>',
            nat.for_you('Growers, makers, shops, labs and hemp businesses: the rules don’t have to be a mystery, and you shouldn’t need a consultant to write '
                        'your first set of policies. Everything here is free.'),
            f'<div class="ch-hero"><p class="big">{everywhere} · {len(states)} cannabis programs · {len(hemp)} hemp business guides · {total_qa:,} yes and no answers · {len(pols)} ready-to-adopt policies</p>'
            '<p>Every answer links to the rule or the regulator’s own page it came from, with the date we read it.</p>'
            '<p>Each policy says why the rule exists and how it gets checked, so you can run it, not just file it.</p></div>', updated(nat, states),
            '<ul class="paths3">'
            f'<li class="gold"><span class="mi">{svg("doc")}</span><h2>Build your written policies</h2><p>Pick your state and license type, fill in your business details, and get a full set of '
            'policies and procedures with your state’s requirements above each one. Print it or download it for Word.</p>'
            '<p>In a hurry? Each state guide has the full set in one download.</p>'
            f'<a class="cta gold" href="{TEMPLATES}">Start the free builder</a></li>'
            f'<li><span class="mi">{svg("book")}</span><h2>Understand your state’s rules</h2><p>Licenses and fees, track and trace, cameras, waste, labels, taxes and more, '
            'in everyday words with yes and no answers.</p><a class="cta" href="#states">Pick your state</a></li>'
            f'<li><span class="mi">{svg("megaphone")}</span><h2>Change a rule that doesn’t work</h2><p>See how your state stacks up, what other states do differently, '
            'and write your lawmakers with changes that already work somewhere else.</p>'
            f'<a class="cta" href="{COMPARE}">Compare the states</a></li></ul>',
            f'<p class="req">{svg("lock", 20)} <strong>The five procedures inspectors ask for most</strong>, security, inventory, track and trace, advertising, and gifts, '
            f'<a href="{PROCEDURES}">side by side for every state, with the exact rule</a>.</p>',
            f'<p class="req">{svg("doc", 20)} <strong>Free policy documents for your state:</strong> one ready-to-print policy for each state rule, with the citation built in. '
            '<a href="cannabis-compliance-documents.html">Find yours</a>.</p>', aov_callout(nat)]
    body.append('<section id="states" aria-labelledby="st-h"><h2 id="st-h">' + svg('pin', 26) + ' Pick your state</h2>')
    for prog, label in groups:
        items = [d for d in states.values() if d['program'] == prog]
        body.append(f'<h3>{label} ({len(items)})</h3><ul class="stgrid">')
        for d in sorted(items, key=lambda x: x['name']):
            body.append(f'<li><a href="{state_page_name(nat, d["name"])}"><strong>{esc(d["name"])}</strong>'
                        f'<span>{len(d["topics"])} topics · {sum(len(t["qa"]) for t in d["topics"])} answers · {len(d["policies"])} written policies</span></a></li>')
        body.append('</ul>')
    if hemp:
        body.append(f'<h3 id="hemp">{svg("leaf", 20)} Hemp business guides ({len(hemp)})</h3>'
                    '<p>For people who grow, process, make or sell hemp. These are hemp guides, not cannabis license guides.</p><ul class="stgrid">')
        for d in sorted(hemp.values(), key=lambda x: x['name']):
            body.append(f'<li><a href="{hemp_page_name(nat, d["name"])}"><strong>{esc(d["name"])} hemp</strong>'
                        f'<span>{len(d["topics"])} topics · {sum(len(t["qa"]) for t in d["topics"])} answers · {len(d["policies"])} written policies</span></a></li>')
        body.append('</ul>')
    if unlicensed:
        names = and_list([esc(d['name']) for d in sorted(unlicensed, key=lambda x: x['name'])])
        tribal = [esc(d['name']) for d in unlicensed if d['cannabis_status']['licensable'] == 'tribal']
        body.append(f'<p><strong>No state cannabis license today:</strong> {names}. Their guides cover hemp and say what stays illegal and which reform bills are pending.'
                    + (f' In {and_list(tribal)}, the Eastern Band of Cherokee Indians runs its own cannabis program on tribal land.' if tribal == ['North Carolina'] else '') + '</p>')
    body.append(f'<p class="muted">Ohio businesses: <a href="{OHIO_PAGE}">OhioWeed.org</a> also has Ohio’s written-policy rules by license type. '
                'The <a href="hemp.html">federal hemp rules</a> apply in every state.</p></section>')
    # small growers
    ca = states.get('CA')
    if ca:
        body.append('<section aria-labelledby="sg-h"><h2 id="sg-h">' + svg('leaf', 26) + ' Small and craft growers</h2>'
                    '<p>Small farms carry the same rulebook as big operators with a fraction of the staff. We started with California, where small growers stack state, '
                    'water board and county costs. The state pages lead with what lands hardest on small operators and what other states do instead.</p>'
                    '<ul>' + ''.join(f'<li><a href="{state_page_name(nat, "California")}#pain-{esc(p["id"])}">{esc(p["title"])}</a></li>' for p in ca['pain_points'])
                    + '</ul></section>')
    # what each business needs
    body.append('<section aria-labelledby="bt-h"><h2 id="bt-h">' + svg('people', 26) + ' What each kind of business needs on paper</h2><ul class="stgrid">')
    for bt in hub['business_types']:
        n = sum(1 for p in pols if fits(p, bt['category']))
        body.append(f'<li><a href="{TEMPLATES}?type={bt["id"]}"><strong>{esc(bt["name"])}</strong><span>{esc(bt["plain"])} {n} templates.</span></a></li>')
    body.append('</ul></section>')
    body.append('<section aria-labelledby="why-h"><h2 id="why-h">' + svg('scale', 26) + ' Following the rules, and changing them</h2>'
                '<p>Compliance keeps your license, your bank account and your people safe. But rules are written by people, and some of them cost small '
                'businesses more than they protect anyone. When a rule doesn’t work in real life, the fix is to tell the lawmakers and regulators who wrote it, '
                'with your own numbers. Each state page lists the costliest rules, how other states handle them, and a letter you can edit and send.</p>'
                f'<p><a href="{COMPARE}">See how all {len(states)} cannabis programs compare</a> · <a href="cannabis-votes.html">How lawmakers voted on cannabis</a></p></section>')
    body.append('<section aria-labelledby="other-h"><h2 id="other-h">' + svg('book', 26) + ' The other rules a cannabis business lives by</h2>'
                '<p>A license brings more than cannabis rules. The free <a href="https://travisvought.com/compliance/">Compliance School</a> covers the rest in the '
                'same plain words, with policies to build: <a href="https://travisvought.com/compliance/employers/">hiring and employing people</a>, '
                '<a href="https://travisvought.com/compliance/data-security/">customer data and card payments</a>, '
                '<a href="https://travisvought.com/compliance/aml/">cash reporting and anti-money laundering</a>, '
                '<a href="https://travisvought.com/compliance/accessibility/">ADA accessibility</a> and '
                '<a href="https://travisvought.com/compliance/tobacco-vape/">tobacco, vape and hemp retail</a>.</p></section>')
    body.append(give_box(nat))
    body.append(review_box(nat, hub))
    body.append('<section aria-labelledby="faq-h"><h2 id="faq-h">' + svg('question', 26) + ' Questions</h2>'
                '<h3>Is this legal advice?</h3><p>No. It is a plain-language summary of the cited rules, with the date each was read. Rules change and every license is '
                'different. For legal questions, talk to a lawyer licensed in your state.</p>'
                '<h3>Does the builder keep what I type?</h3><p>No. It runs in your browser. Nothing you type is sent to us or saved.</p>'
                '<h3>Does a gift under $100 count?</h3><p>Treat it as if it does. The rule itself, OAC 1301:18-1-01(A)(5)(c), describes other gifts costing “no more than” $100 a year, '
            'while the Division’s guidance counts them at $100 or more. This policy works under either reading: no gift of any size is tied to an order, renewal, referral or shelf space, '
            'and every gift is logged from the first dollar. <a href="https://codes.ohio.gov/ohio-administrative-code/rule-1301:18-1-01">Read the rule</a>.</p>'
            '<h3>Can I copy this for my association or my clients?</h3><p>Yes. It’s free under CC BY 4.0; credit The Reefer.</p>'
                f'<h3>Something’s wrong or out of date?</h3><p><a href="send.html#correction">Send a correction</a> and we’ll check it against the source.</p></section>')
    body.append('<p class="also">More help: <a href="cannabis-veterans.html">Veterans and cannabis</a> · <a href="cannabis-home-loans.html">Cannabis jobs and home loans</a>'
                ' · <a href="budtender-guide.html">Budtender training guide</a> · <a href="https://ohioweed.org/">OhioWeed.org</a> · <a href="https://mobilitytalk.org/">Mobility Talk</a> (disability)</p>')
    ld = [nat.breadcrumbs([('Home', '')], HUB, 'Cannabis business compliance'), {'@type': 'FAQPage', 'mainEntity': [
        {'@type': 'Question', 'name': 'Is this legal advice?', 'acceptedAnswer': {'@type': 'Answer', 'text': 'No. It is a plain-language summary of cited rules.'}},
        {'@type': 'Question', 'name': 'Does the builder keep what I type?', 'acceptedAnswer': {'@type': 'Answer', 'text': 'No. It runs in your browser and nothing is sent or saved.'}}]}]
    return nat.shell('Cannabis business compliance in every state: free policies and plain answers',
                     f'Free cannabis compliance help: {len(pols)} ready-to-adopt policies and procedures, {total_qa:,} yes and no answers for every state, '
                     'hemp business guides, state comparisons and letters to lawmakers.', ''.join(body), HUB, 'cannabis business compliance', ld=ld, css=CSS)


def compare_page(nat, states, hub):
    esc = nat.esc
    body = [f'<p class="crumbs"><a href="index.html">Home</a> › <a href="{HUB}">Cannabis business compliance</a> › Compare the states</p>',
            '<h1>How state cannabis programs compare for businesses</h1>',
            nat.for_you('Fees, taxes, license types and who can sell what, side by side. Use it to see where your state is costlier or stricter than others, '
                        'and to find a change that already works somewhere else.'),
            '<p class="muted">Each figure comes from that state’s page, where the source and the date it was read are listed. Blank means we haven’t confirmed it yet.</p>', updated(nat, states)]
    for key, field, label, fmt in (('smallest_cultivation_annual_fee', 'usd', 'Smallest grow license, yearly fee', money),
                                   ('retail_excise_tax', 'pct', 'Cannabis tax on retail sales (percent)', lambda v: f'{v:g}%')):
        rows = sorted(((d['comparison'][key][field], d) for d in states.values()
                       if d['comparison'].get(key) and isinstance(d['comparison'][key].get(field), (int, float))), key=lambda x: x[0])
        if not rows:
            continue
        top = max(v for v, _ in rows) or 1
        body.append(f'<h2>{svg("compare", 24)} {label}</h2><ul class="bars" aria-label="{label}, lowest to highest">')
        for v, d in rows:
            w = max(3, round(100 * v / top))
            body.append(f'<li><a href="{state_page_name(nat, d["name"])}#compare">{esc(d["name"])}</a><span class="bar" aria-hidden="true"><span style="width:{w}%"></span></span><b>{fmt(v)}</b></li>')
        body.append('</ul>')
    body.append('<h2>' + svg('compare', 24) + ' Every measure, every state</h2>'
                '<div class="tbl" tabindex="0" role="region" aria-label="All states compared"><table style="min-width:1400px"><thead><tr><th scope="col">State</th>'
                + ''.join(f'<th scope="col">{METRIC_LABEL[m]}</th>' for m in METRICS) + '</tr></thead><tbody>')
    for d in sorted(states.values(), key=lambda x: x['name']):
        cells = ''.join('<td>' + (esc(d['comparison'][m]['display']) if d['comparison'].get(m) else '') + '</td>' for m in METRICS)
        body.append(f'<tr><th scope="row"><a href="{state_page_name(nat, d["name"])}">{esc(d["name"])}</a></th>{cells}</tr>')
    body.append('</tbody></table></div>')
    hemp = load_hemp()
    if hemp:
        body.append('<h2 id="hemp">' + svg('leaf', 24) + ' Hemp business rules, state by state</h2>'
                    '<p>Licenses, fees and product limits for people who grow, make or sell hemp. These are hemp rules, not cannabis licenses. The <a href="hemp.html">federal hemp rules</a> apply in every state as well.</p>'
                    '<div class="tbl" tabindex="0" role="region" aria-label="Hemp states compared"><table style="min-width:1500px"><thead><tr><th scope="col">State</th>'
                    + ''.join(f'<th scope="col">{HEMP_METRIC_LABEL[m]}</th>' for m in HEMP_METRICS) + '</tr></thead><tbody>')
        for d in sorted(hemp.values(), key=lambda x: x['name']):
            cells = ''.join('<td>' + (esc(d['hemp_comparison'][m]['display']) if d['hemp_comparison'].get(m) else '') + '</td>' for m in HEMP_METRICS)
            body.append(f'<tr><th scope="row"><a href="{hemp_page_name(nat, d["name"])}">{esc(d["name"])}</a></th>{cells}</tr>')
        body.append('</tbody></table></div>')
    body.append('<h2>' + svg('megaphone', 24) + ' Changes people could propose, state by state</h2>'
                '<p>Each idea is tied to a state that already does it or a bill that was filed. Open a state to see the numbers behind it and to write your lawmakers.</p>')
    for d in sorted([*states.values(), *hemp.values()], key=lambda x: (x['name'], is_hemp(x))):
        ideas = [(p, r) for p in d['pain_points'] for r in p.get('reform_ideas', [])]
        if not ideas:
            continue
        body.append(f'<details class="more"><summary>{esc(d["name"])}{" (hemp)" if is_hemp(d) else ""}: {len(ideas)} {"idea" if len(ideas) == 1 else "ideas"}</summary><ul>'
                    + ''.join(f'<li><a href="{guide_name(nat, d)}#pain-{esc(p["id"])}">{esc(p["title"])}</a>: {esc(r["idea"])}'
                              + (f' <span class="muted">({esc(r["example"])})</span>' if r.get('example') else '') + '</li>' for p, r in ideas)
                    + '</ul></details>')
    body.append(give_box(nat))
    body.append(review_box(nat, hub, short=True))
    return nat.shell('Cannabis business rules compared, state by state', 'Cannabis license fees, taxes, license types and local rules for businesses, compared across '
                     f'{len(states)} state programs, plus hemp business rules in {len(hemp)} states, with reform ideas other states already use.', ''.join(body), COMPARE, 'cannabis compliance comparison', css=CSS,
                     ld=[nat.breadcrumbs([('Home', ''), ('Cannabis business compliance', HUB)], COMPARE, 'Compare the states')])


def procedures_page(nat, states, hub):
    """The five procedures operators ask about most, every state side by side (owner direction, December 20, 2026)."""
    esc = nat.esc
    css = CSS + ('.ptbl td{vertical-align:top;font-size:.92rem}.ptbl .rq{font-weight:800;color:#2f6b28}.ptbl .ex{font-weight:800;color:#5a5a5a}'
                 '.ptbl .no{color:#5a5a5a}.pst{border:1px solid var(--line);border-radius:12px;padding:6px 14px;margin:10px 0;background:var(--card)}'
                 '.pst h3{margin:.4em 0}.pst h4{margin:.8em 0 .2em}')
    def cell(pols, code=None, pid=None, name=None):
        if not pols:
            return '<td class="no">No written rule found</td>'
        req = any(p['required'] == 'required' for p in pols)
        cites = '; '.join(dict.fromkeys(p['citation'] for p in pols if p.get('citation')))
        doc = (f'<br><a href="{nat.slug(name)}-cannabis-{pid}-policy.html">Free policy</a>' if name and pid in tnames else '')
        return (f'<td><span class="{"rq" if req else "ex"}">{"Required" if req else "Expected"}</span>'
                + (f'<br>{esc(cites)}' if cites else '') + doc + '</td>')
    tnames = template_names()
    counts = {pid: sum(1 for d in states.values() if any(p['policy'] == pid for p in d['policies'])) for pid, _, _ in CORE}
    body = [f'<p class="crumbs"><a href="index.html">Home</a> › <a href="{HUB}">Cannabis business compliance</a> › The five core procedures</p>',
            '<h1>The five procedures inspectors ask for most, in every state</h1>',
            nat.for_you('Security, inventory, track and trace, advertising, and gifts to other businesses or customers. For each state: whether its rules '
                        'require a written procedure, the exact rule, what the procedure has to cover, and a free policy you can build for it.'),
            '<p class="muted">Every line comes from the state’s own regulator, statute or administrative code, read on the date shown in each state’s sources. '
            '“No written rule found” means we read the state’s rules and found none for that topic, not that anything goes.</p>', updated(nat, states),
            '<ul class="paths3">' + ''.join(f'<li><span class="mi">{svg(icon)}</span><h2>{label}</h2><p>{counts[pid]} of {len(states)} programs have a rule on it.</p></li>'
                                           for pid, icon, label in CORE) + '</ul>',
            '<h2>' + svg('compare', 24) + ' Every state at a glance</h2>'
            '<div class="tbl" tabindex="0" role="region" aria-label="Core procedures by state"><table class="ptbl" style="min-width:1100px"><thead><tr><th scope="col">State</th>'
            + ''.join(f'<th scope="col">{label}</th>' for _, _, label in CORE) + '</tr></thead><tbody>']
    for code, d in sorted(states.items(), key=lambda x: x[1]['name']):
        body.append(f'<tr><th scope="row"><a href="#st-{code}">{esc(d["name"])}</a></th>'
                    + ''.join(cell([p for p in d['policies'] if p['policy'] == pid], code, pid, d['name']) for pid, _, _ in CORE) + '</tr>')
    body.append('</tbody></table></div>')
    body.append('<h2>' + svg('doc', 24) + ' What each state’s procedures must cover</h2>')
    for code, d in sorted(states.items(), key=lambda x: x[1]['name']):
        smap = {s['id']: s for s in d['sources']}
        parts = []
        for pid, icon, label in CORE:
            pols = [p for p in d['policies'] if p['policy'] == pid]
            if not pols:
                continue
            for p in pols:
                who = ', '.join(CAT_LABEL.get(c, c) for c in p.get('applies_to', []))
                items = ''.join(f'<li>{esc(i)}</li>' for i in p.get('must_include') or [])
                links = ' · '.join(f'<a href="{esc(smap[s]["url"])}">{esc(smap[s]["title"])}</a>' for s in p['source_ids'] if s in smap)
                parts.append(f'<h4>{svg(icon, 18)} {label}: {"required" if p["required"] == "required" else "expected"}</h4>'
                             f'<p class="who">For: {esc(who)}' + (f' · Rule: {esc(p["citation"])}' if p.get('citation') else '') + '</p>'
                             + (f'<ul>{items}</ul>' if items else '') + (f'<p class="muted">Source: {links}</p>' if links else ''))
        missing = [label for pid, _, label in CORE if not any(p['policy'] == pid for p in d['policies'])]
        body.append(f'<details class="pst" id="st-{code}"><summary><strong>{esc(d["name"])}</strong> · {esc(d["regulator"]["name"])}</summary>'
                    + ''.join(parts)
                    + (f'<p class="muted">No written rule found for: {esc(", ".join(missing))}.</p>' if missing else '')
                    + f'<p><a class="cta gold" href="{TEMPLATES}?state={code}">{svg("doc")}Build {esc(d["name"])} policies free</a> '
                    f'<a href="{state_page_name(nat, d["name"])}">All of {esc(d["name"])}’s rules</a></p></details>')
    body.append(f'<p>Ohio operators: the anything-of-value policy is required from January 1, 2027. <a href="{AOV_PAGE}">Get the free Ohio policy and checklist</a>.</p>')
    body.append(give_box(nat))
    body.append(review_box(nat, hub, short=True))
    return nat.shell('Cannabis security, inventory, track and trace, advertising and gift rules by state',
                     f'The five cannabis compliance procedures inspectors ask for most, compared across {len(states)} state programs, with the exact rule, '
                     'what each procedure must cover, and a free policy builder.', ''.join(body), PROCEDURES, 'cannabis compliance procedures by state', css=css,
                     ld=[nat.breadcrumbs([('Home', ''), ('Cannabis business compliance', HUB)], PROCEDURES, 'The five core procedures')])


def builder_data(states, hub):
    import compliance_docs
    pols, srcs = load_templates()

    def one(d):
        smap = {s['id']: s for s in d['sources']}
        track = '' if is_hemp(d) else (d['comparison'].get('track_trace_system') or {}).get('display') or ''
        ret, cam = compliance_docs.state_fills(d)
        out = {'name': d['name'], 'regulator': d['regulator']['name'], 'track': re.split(r' \(|;|:', track)[0].strip(),
               'policies': [{'policy': p['policy'], 'required': p['required'], 'applies_to': p.get('applies_to', []),
                             'citation': p.get('citation') or '', 'must': p.get('must_include') or [],
                             'src': [{'title': smap[s]['title'], 'url': smap[s]['url']} for s in p['source_ids'][:2] if s in smap]}
                            for p in d['policies']],
               'points': [[pt['text'], pt.get('citation') or '', pt.get('policies', [])] for pt in (d.get('operating_rules') or {}).get('points', [])]}
        if ret:
            out['retention'] = ret
        if cam:
            out['camera'] = cam
        if is_hemp(d) and d.get('regulators'):
            out['regulators'] = {c: regulator_for(d, HEMP_GROUP[c]) for c in HEMP_GROUP}
        return out
    fed = {k: {'title': v['title'], 'url': v['url']} for k, v in srcs.items()}
    fit = {p['id']: [c for c in HEMP_GROUP if fits(p, c)] for p in pols}
    return {'templates': [{**p, 'applies_to': [a for a in p['applies_to'] if not a.startswith('hemp')] + fit[p['id']]} for p in pols], 'federal': fed,
            'states': {code: one(d) for code, d in states.items()}, 'hemp': {code: one(d) for code, d in load_hemp().items()},
            'types': hub['business_types'], 'sizes': hub['sizes']}


# The builder's three hemp choices, and the rule categories each one answers to.
HEMP_GROUP = {'hemp-grower': ['hemp-grower'], 'hemp-processor': ['hemp-processor'], 'hemp-retail': ['hemp-retail', 'hemp-wholesale']}


def templates_page(nat, states, hub):
    esc = nat.esc
    data = builder_data(states, hub)
    listed = {**{c: d['name'] + ' (hemp only)' for c, d in data['hemp'].items()}, **{c: d['name'] for c, d in states.items()}}
    opts = ''.join(f'<option value="{c}">{esc(n)}</option>' for c, n in sorted(listed.items(), key=lambda x: x[1]))
    types = ''.join(f'<label class="tcard"><input type="radio" name="type" value="{bt["id"]}"' + (' checked' if i == 0 else '') + f'><span class="mi">{svg(bt["icon"])}</span>'
                    f'<span><strong>{esc(bt["name"])}</strong><br><span class="muted">{esc(bt["plain"])}</span></span></label>' for i, bt in enumerate(hub['business_types']))
    sizes = ''.join(f'<label><input type="radio" name="size" value="{s["id"]}"' + (' checked' if i == 0 else '') + f'> {esc(s["name"])}</label>' for i, s in enumerate(hub['sizes']))
    fields = [('business', 'Business name', 'organization'), ('owner', 'Person responsible for compliance', 'name'), ('owner_title', 'Their title', 'organization-title'),
              ('license', 'License number', 'off'), ('address', 'Licensed premises address', 'street-address'), ('phone', 'Phone', 'tel'), ('email', 'Email', 'email'),
              ('effective', 'Effective date', 'off'), ('review_date', 'Next review date', 'off'),
              ('retention', 'How long you keep records (your state’s rule)', 'off'), ('camera_days', 'Days you keep camera footage (your state’s rule)', 'off')]
    inputs = ''.join(f'<div><label for="f-{k}">{label}</label><input type="text" id="f-{k}" data-fill="{k}" autocomplete="{ac}"></div>' for k, label, ac in fields)
    css = CSS + ('.builder fieldset{border:1px solid var(--line);border-radius:14px;padding:10px 16px 14px;margin:14px 0;background:var(--card)}'
                 '.builder legend{font-weight:800;font-size:1.1rem;padding:0 6px}.builder select,.builder input[type=text]{font:inherit;width:100%;padding:8px;border:1px solid var(--soft);border-radius:8px;background:var(--card);color:var(--ink);min-height:44px}'
                 '.builder label{font-weight:650}.fgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:10px 16px}'
                 '.tgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:10px}.tcard{display:flex;gap:10px;align-items:flex-start;border:1px solid var(--line);border-radius:12px;padding:10px;cursor:pointer}'
                 '.tcard:has(input:checked){border-color:var(--green2);background:var(--mint)}.builder input[type=radio],.builder input[type=checkbox]{width:22px;height:22px;flex:none;margin-top:3px}'
                 '#cb-policies label{display:flex;gap:8px;align-items:flex-start;min-height:40px}#cb-policies .tag{font-size:.8rem;font-weight:800;color:#fff;background:#2f6b28;border-radius:999px;padding:0 8px;margin-left:6px}'
                 '#cb-policies .tag.exp{background:#5a5a5a}#cb-out{background:#fff;color:#111;border:1px solid var(--line);border-radius:12px;padding:20px 28px;margin:16px 0}'
                 '#cb-out h1{font-size:1.8rem}#cb-out h2{border-top:3px solid #1d4a37;padding-top:10px;margin-top:2em}#cb-out table{border-collapse:collapse;width:100%;margin:8px 0}#cb-out th,#cb-out td{border:1px solid #999;padding:6px;text-align:left;vertical-align:top}'
                 '@media screen and (max-width:640px){#cb-out{padding:12px 14px}#cb-out table{display:block;overflow-x:auto}#cb-out th,#cb-out td{min-width:7.5em}}'
                 '#cb-out .why{border-left:4px solid #1d4a37;background:#f2f6f3;color:#111;padding:6px 12px;margin:8px 0}#cb-out .req{background:#fff4dc;color:#111}#cb-out .small{background:#e6f0e9;border-radius:8px;padding:8px 12px}#cb-out a{color:#1d5c7a}'
                 '@media print{header.site,footer.site,.no-print,.crumbs,.skip-link{display:none!important}main{max-width:none;padding:0}#cb-out{border:0;padding:0}#cb-out h2{break-before:page}'
                 '#cb-out h2,#cb-out h3{break-after:avoid}#cb-out thead{display:table-header-group}#cb-out tr{break-inside:avoid}#cb-out a{color:#111}}')
    body = [f'<p class="crumbs"><a href="index.html">Home</a> › <a href="{HUB}">Cannabis business compliance</a> › Policy builder</p>',
            '<h1>Free cannabis policy and procedure builder</h1>',
            '<div class="no-print">',
            nat.for_you('Pick your state and your kind of business, fill in your details, and get a full set of written policies and procedures, ready to print '
                        'or edit in Word. Each policy shows your state’s requirement above it, with the rule and a link, plus why the rule exists and how it gets checked.'),
            '<p class="muted">Runs in your browser: nothing you type is sent or saved. Each policy is ready to adopt once you fill in your details and sign it. Not legal advice. '
            f'Want them checked? <a href="{HUB}#review">Ask for a review</a>. Need policies for hiring, customer data, cash reporting or ADA access too? '
            'Build them in the free <a href="https://travisvought.com/compliance/builder/">Compliance School builder</a>.</p>', updated(nat, states),
            '<form class="builder" id="cb-form">',
            f'<fieldset><legend>1. Your state</legend><label for="cb-state">State</label><select id="cb-state"><option value="">Choose a state</option>{opts}'
            '<option value="NONE">Another place, or more than one state</option></select><p class="muted" id="cb-note" aria-live="polite"></p></fieldset>',
            f'<fieldset><legend>2. Your kind of business</legend><div class="tgrid">{types}</div></fieldset>',
            f'<fieldset><legend>3. How big is your team?</legend>{sizes}<p class="muted">Small teams get a short note in each policy on meeting it without paperwork you don’t need.</p></fieldset>',
            f'<fieldset><legend>4. Your details (optional; blanks print as lines to fill in)</legend><div class="fgrid">{inputs}</div></fieldset>',
            '<fieldset><legend>5. Policies to include</legend><p class="muted">We tick the ones your state requires for your license type. Add any others you want.</p>'
            '<div id="cb-policies"></div></fieldset>',
            '<div class="btns"><button type="button" class="primary" id="cb-make">Build my policies</button></div>',
            '<p id="cb-status" role="status" aria-live="polite"></p></form>',
            '<div class="btns" id="cb-tools" hidden><button type="button" id="cb-print">Print or save as PDF</button><button type="button" id="cb-word">Download for Word</button>'
            '<button type="button" id="cb-html">Download web page</button></div></div>',
            '<div id="cb-out" hidden tabindex="-1" aria-label="Your policies"></div>', '<div class="no-print">' + give_box(nat) + '</div>',
            f'<script type="application/json" id="cb-data">{_json_script(data)}</script><script src="../assets/compliance-docx.js" defer></script><script src="../assets/compliance-builder.js" defer></script>']
    return nat.shell('Free cannabis policy and procedure builder for every state', f'Build {len(data["templates"])} cannabis compliance policies and procedures '
                     'for your state and license type, free: security, inventory, track and trace, waste, recalls, sales and more, with your state’s rules above each one.',
                     ''.join(body), TEMPLATES, 'cannabis policy builder', css=css,
                     ld=[nat.breadcrumbs([('Home', ''), ('Cannabis business compliance', HUB)], TEMPLATES, 'Policy builder')])


def aov_page(nat):
    """Ohio's anything-of-value policy, required by OAC 1301:18-9-07 from January 1, 2027 (owner direction, December 20, 2026)."""
    from urllib.parse import quote
    esc = nat.esc
    d = json.loads((DATA / 'ohio-aov.json').read_text(encoding='utf-8'))
    tpl = json.loads((ROOT / 'data/anything-of-value-template.json').read_text(encoding='utf-8'))
    cite = Cites(nat, {s['id']: s for s in d['sources']})
    r = d['rule']
    reqs = ''.join(f'<li><span class="mi">{svg(q["icon"])}</span><span><strong>{esc(q["head"])}.</strong> {esc(q["plain"])} '
                   f'<span class="muted">{esc(q["citation"])}</span>{cite(q["source_ids"])}'
                   f'<span class="rq"><strong>Why it exists:</strong> {esc(q["why"])}</span>'
                   f'<span class="rq"><strong>What you will be asked to show:</strong> {esc(q["checked"])}</span></span></li>' for q in d['requirements'])
    defs = ''.join(f'<li>{esc(x)}</li>' for x in d['definition'])
    checks = ''.join(f'<li><span class="mi">{svg("check")}</span><span>{esc(x)}</span></li>' for x in d['checklist'])
    fields = [('company', 'Business name', 'organization'), ('license', 'License number', 'off'),
              ('officer', 'Compliance officer (name and title)', 'off'), ('approver', 'Who approves price and discount changes', 'off'),
              ('report_to', 'Who gets the quarterly findings (owners, board)', 'off'), ('alternate', 'Second person to report concerns to', 'off'),
              ('effective', 'Date you adopt it', 'off'), ('log_days', 'Business days to log a gift (default 5)', 'off'),
              ('train_days', 'Days after hire to train (default 30)', 'off')]
    inputs = ''.join(f'<div><label for="aov-{k}">{label}</label><input type="text" id="aov-{k}" data-fill="{k}" autocomplete="{ac}"></div>' for k, label, ac in fields)
    tiers = []
    for o in d['offers']:
        items = ''.join(f'<li>{esc(i)}</li>' for i in o['items'])
        href = o.get('href') or f'mailto:{d["contact"]}?subject=' + quote(o['subject'])
        tiers.append(f'<div class="tier{" best" if o["id"] == "fitted" else ""}"><h3>{esc(o["name"])}</h3><p class="price">{esc(o["price"])}</p>'
                     f'<p class="muted">{esc(o["price_note"])}</p><ul>{items}</ul><a class="cta{" gold" if o["id"] == "fitted" else ""}" href="{esc(href)}" '
                     f'data-track="aov:{o["id"]}">{esc(o["cta"])}</a></div>')
    css = CSS + ('.rq{display:block;margin-top:4px}.reqs,.checks{list-style:none;padding:0}.reqs li,.checks li{display:flex;gap:12px;align-items:flex-start;margin:10px 0}'
                 '.tiers{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr));gap:12px;margin:12px 0}'
                 '.tier{border:1px solid var(--line);border-radius:14px;padding:12px 16px;background:var(--card);display:flex;flex-direction:column}'
                 '.tier.best{border:2px solid var(--green2)}.tier .price{font-size:1.7rem;font-weight:800;margin:2px 0}.tier ul{padding-left:1.1em;flex:1}'
                 '.aov-form{border:1px solid var(--line);border-radius:14px;padding:10px 16px 14px;background:var(--card)}'
                 '.aov-form input{font:inherit;width:100%;padding:8px;border:1px solid var(--soft);border-radius:8px;background:var(--card);color:var(--ink);min-height:44px}'
                 '.aov-form label{font-weight:650}.fgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:10px 16px}'
                 '#aov-out{background:#fff;color:#111;border:1px solid var(--line);border-radius:12px;padding:20px 28px;margin:16px 0;max-height:70vh;overflow:auto}'
                 '#aov-out h1{font-size:1.6rem}#aov-out h2{border-top:3px solid #1d4a37;padding-top:8px;margin-top:1.6em;font-size:1.25rem}'
                 '#aov-out .tw{overflow-x:auto}#aov-out table{border-collapse:collapse;width:100%;margin:8px 0}#aov-out th,#aov-out td{border:1px solid #999;padding:6px;text-align:left;vertical-align:top}'
                 '#aov-out a{color:#1d5c7a}#aov-out .meta,#aov-out .note{color:#333}'
                 '@media print{body *{visibility:hidden}#aov-out,#aov-out *{visibility:visible}#aov-out{position:absolute;left:0;top:0;border:0;padding:0;max-height:none;overflow:visible}}')
    deadline = nat.long_date(d['deadline'])
    body = [f'<p class="crumbs"><a href="index.html">Home</a> › <a href="{HUB}">Cannabis business compliance</a> › '
            f'<a href="{state_page_name(nat, "Ohio")}">Ohio</a> › Anything-of-value policy</p>',
            '<h1>Ohio anything-of-value policy, required January 1, 2027</h1>',
            nat.for_you('Hold an Ohio cannabis license? From January 1, 2027 you need a written policy on gifts, discounts and other things of value you '
                        'give to, take from or trade with other licensees. Here is what the rule says, a checklist, and a full policy you can fill in and print free.'),
            f'<div class="ch-hero"><p class="big">{esc(r["citation"])}, “{esc(r["title"])},” takes effect {deadline}, and the Division of Cannabis Control '
            f'says it will enforce it from that date. It carries out {esc(r["statute"])}.{cite(r["source_ids"] + ["oh-dcc-aov-page", "oh-orc-3796-03"])}</p>'
            f'<p class="muted">We read the final rule and the Division’s guidance on {nat.long_date(d["as_of"])}. Updated {nat.long_date(d["as_of"])}.</p></div>',
            f'<a class="cta gold" href="#policy">{svg("doc")}Fill in the free policy</a><a class="cta" href="#options">{svg("check")}Have it fitted to your license</a>',
            f'<section aria-labelledby="req-h"><h2 id="req-h">{svg("book", 26)} What the rule requires</h2><ul class="reqs">{reqs}</ul></section>',
            f'<section aria-labelledby="def-h"><h2 id="def-h">{svg("gift", 26)} What counts as anything of value</h2><ul>{defs}</ul>'
            f'<p>{esc(d["definition_note"])}{cite(d["definition_source_ids"])}</p></section>',
            f'<section aria-labelledby="chk-h"><h2 id="chk-h">{svg("calendar", 26)} Ready by {deadline}: a checklist</h2><ul class="checks">{checks}</ul></section>',
            f'<section id="policy" aria-labelledby="pol-h"><h2 id="pol-h">{svg("pen", 26)} The free policy: fill in and print</h2>'
            '<p>This is the full policy, written the way anti-bribery programs are built in banking and other regulated industries, and checked against the rule '
            f'and the Division’s guidance. {esc(d["approach"])} Type your details and the policy below updates as you go. Blanks print as lines to fill in by hand.</p>'
            '<p class="muted">Runs in your browser: nothing you type is sent or saved. Ready to adopt once you fill in your details and sign it. Not legal advice.</p>'
            f'<form class="aov-form" id="aov-form"><div class="fgrid">{inputs}</div>'
            '<div class="btns"><button type="button" class="primary" id="aov-print">Print or save as PDF</button>'
            '<button type="button" id="aov-word">Download for Word</button></div><p id="aov-status" role="status" aria-live="polite"></p></form>'
            '<div id="aov-out" tabindex="0" role="region" aria-label="Your anything-of-value policy"></div>'
            f'<p>Need Ohio’s other written policies too, such as security, inventory and waste? Build them free with the '
            f'<a href="{OHIO_PAGE}">OhioWeed policy builder</a> or the <a href="{TEMPLATES}?state=OH">policy builder here</a>.</p></section>',
            f'<section id="options" aria-labelledby="opt-h"><h2 id="opt-h">{svg("dollar", 26)} Use it free, or have it fitted</h2>'
            f'<p>The free version is complete and yours to use. If you would rather have it written around your business, {esc(d["by"])} will do it. '
            f'{esc(d["background"])}</p><div class="tiers">{"".join(tiers)}</div>'
            f'<p class="muted">{esc(d["billing"])} {esc(d["fine_print"])}</p></section>',
            give_box(nat),
            cite.render(),
            '<section aria-labelledby="faq-h"><h2 id="faq-h">' + svg('question', 26) + ' Questions</h2>'
            '<h3>Does this cover gifts inside my own company?</h3><p>The rule is about other licensees. The Division’s guidance allows incentives within one commonly owned '
            'group of licensees, paid to your own staff for selling your own products, but never free cannabis. The policy covers this in section 4.</p>'
            '<h3>Is the $100 a year per person or per company?</h3><p>The guidance gives $100 or more in a calendar year without saying which. The policy counts both and '
            'uses the lower, until the Division says otherwise. Questions about the rule go to the Division’s Cannabis Service Center.</p>'
            '<h3>Does a gift under $100 count?</h3><p>Treat it as if it does. The rule itself, OAC 1301:18-1-01(A)(5)(c), describes other gifts costing “no more than” $100 a year, '
            'while the Division’s guidance counts them at $100 or more. This policy works under either reading: no gift of any size is tied to an order, renewal, referral or shelf space, '
            'and every gift is logged from the first dollar. <a href="https://codes.ohio.gov/ohio-administrative-code/rule-1301:18-1-01">Read the rule</a>.</p>'
            '<h3>Can I copy this for my association or my clients?</h3><p>Yes. It’s free under CC BY 4.0; credit The Reefer.</p></section>',
            f'<script type="application/json" id="aov-data">{_json_script({"title": tpl["title"], "legal_basis": tpl["legal_basis"], "blocks": tpl["blocks"]})}</script>'
            '<script src="../assets/compliance-docx.js" defer></script><script src="../assets/aov-policy.js" defer></script>']
    return nat.shell('Ohio anything-of-value policy, free (required January 1, 2027)',
                     'Ohio cannabis licensees need a written anything-of-value policy under OAC 1301:18-9-07 from January 1, 2027. '
                     'What the rule requires, a checklist, and a full policy to fill in and print free.',
                     ''.join(body), AOV_PAGE, 'Ohio anything-of-value policy', css=css,
                     ld=[nat.breadcrumbs([('Home', ''), ('Cannabis business compliance', HUB), ('Ohio', state_page_name(nat, 'Ohio'))], AOV_PAGE, 'Anything-of-value policy')])


def pages(nat):
    states, hub = load_states(), load_hub()
    pols, _ = load_templates()
    for p in pols:
        text = json.dumps(p)
        bad = set(re.findall(r'\{(\w+)\}', text)) - ALLOWED_FILLS
        if bad:
            raise SystemExit(f'compliance template {p["id"]} uses unknown fill-ins {sorted(bad)}')
    hemp = load_hemp()
    problems = [e for code in states for e in check_state(DATA / 'states' / f'{code}.json')]
    problems += [e for code in hemp for e in check_state(DATA / 'hemp' / f'{code}.json')]
    if problems:
        raise SystemExit('compliance data problems:\n' + '\n'.join(problems))
    out = {HUB: hub_page(nat, states, hub), COMPARE: compare_page(nat, states, hub), PROCEDURES: procedures_page(nat, states, hub), TEMPLATES: templates_page(nat, states, hub), AOV_PAGE: aov_page(nat)}
    import compliance_docs  # one free policy document per state rule (owner direction, December 21, 2026)
    docs, _ = compliance_docs.pages(nat, states, hub, pols, sys.modules[__name__], hemp)
    clash = sorted(set(docs) & set(out))
    if clash:
        raise SystemExit(f'compliance documents would overwrite: {clash}')
    out.update(docs)
    for d in [*states.values(), *hemp.values()]:
        out[guide_name(nat, d)] = state_page(nat, d, states, hub)
    return out


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == '--check':
        problems = [e for f in sys.argv[2:] for e in check_state(f)]
        print('\n'.join(problems) or 'OK')
        sys.exit(1 if problems else 0)
    print(__doc__)

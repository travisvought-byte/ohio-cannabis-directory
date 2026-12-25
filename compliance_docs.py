"""Free, ready-to-use cannabis compliance documents: one page per state rule that calls for a written policy.

Owner direction, December 21, 2026 (Travis Vought): "Build out more weed compliance docs. Build as many as are relevant."
Each page pairs a state's rule (citation, what it must cover, sources with the date read) from
data/compliance/states/<CODE>.json with the matching policy template from data/compliance/templates-*.json,
rendered as a full document with the state's details filled in and blanks for the business's own.
"""
import json
import re

BLANK = '__________'
DEFAULT_RETENTION = '7 years'
DEFAULT_CAMERA = '90'


def _short(v):
    v = re.split(r' \(|;|, kept|, unless', v)[0].strip().rstrip('.')
    return v[0].lower() + v[1:] if v[:7] in ('Current', 'Curren') else v


def state_fills(d):
    """(retention, camera_days, notes): the state's figures where its current rule was read, else our stated defaults."""
    op = d.get('operating_rules') or {}
    r, c = op.get('retention'), op.get('camera_days')
    ret = (r.get('short') or _short(r['value'])) if r else None
    if ret and len(ret) > 60:  # several periods in one sentence: the policy keeps everything for the longest of them
        years = [int(y) for y in re.findall(r'(\d+)\s+(?:calendar\s+)?years?', ret)]
        ret = f'{max(years)} years' if years else None
    if ret and re.match(r'(?i)(no|none|not)\b', ret):  # a sentence such as "No state rule" is not a period
        ret = None
    cam = None
    if c:
        m = re.match(r'\s*(\d+)', str(c['short'])) if c.get('short') else re.match(r'\s*(\d+)\s*(calendar\s+)?days', c['value'])
        cam = m.group(1) if m else None
    return ret, cam


INDEX = 'cannabis-compliance-documents.html'


def _fill(nat, s, v):
    return re.sub(r'\{(\w+)\}', lambda m: v.get(m.group(1), m.group(0)), nat.esc(s))


def hemp_words(t):
    """A shared template reworded for a hemp guide: hemp businesses do not grow, make or sell cannabis."""
    s = json.dumps(t, ensure_ascii=False)
    s = re.sub(r' ?Cannabis businesses often face close tax review, so keep complete records[^."]*\.', '', s)
    s = re.sub(r'\bcannabis (and|or) hemp\b', 'hemp', s)
    s = re.sub(r'\bCannabis (and|or) hemp\b', 'Hemp', s)
    if t['id'].startswith('hemp-'):  # written for hemp: where it says cannabis, it means cannabis
        return json.loads(s)
    return json.loads(re.sub(r'\bcannabis\b', 'hemp', re.sub(r'\bCannabis\b', 'Hemp', s)))


def log_rows(rows):
    """A blank log gets enough empty lines to use once printed."""
    if len(rows[0]) >= 4 and 1 < len(rows) < 9 and not any(c.strip() for r in rows[1:] for c in r):
        return rows + [[''] * len(rows[0])] * (9 - len(rows))
    return rows


def _blocks(nat, blocks, v):
    out = []
    for b in blocks:
        if 'p' in b:
            out.append(f'<p>{_fill(nat, b["p"], v)}</p>')
        elif 'ul' in b or 'ol' in b:
            tag = 'ul' if 'ul' in b else 'ol'
            out.append(f'<{tag}>' + ''.join(f'<li>{_fill(nat, i, v)}</li>' for i in b[tag]) + f'</{tag}>')
        elif 'table' in b:
            rows = log_rows(b['table'])
            form = len(rows[0]) == 2 and len(rows) > 1 and all(not re.sub(r'[\s_]|Initials', '', r[1]) for r in rows[1:])
            cls = ' class="form"' if form else ''
            out.append(f'<table{cls}><thead><tr>' + ''.join(f'<th scope="col">{_fill(nat, c, v)}</th>' for c in rows[0]) + '</tr></thead><tbody>'
                       + ''.join('<tr>' + ''.join(f'<td>{_fill(nat, c, v) or "&nbsp;"}</td>' for c in r) + '</tr>' for r in rows[1:]) + '</tbody></table>')
    return ''.join(out)


def available(states, templates):
    """(code, policy_id) pairs that get a document: the state has a rule and we have a template."""
    tids = {t['id'] for t in templates}
    return {(code, pid) for code, d in states.items() for pid in {p['policy'] for p in d['policies']} if pid in tids}


def pages(nat, states, hub, templates, ch, hemp=None):
    """Every state's policy documents: cannabis programs in `states`, hemp businesses in `hemp`."""
    out = {}
    have = set()
    for group, tmap in ((states, {t['id']: t for t in templates}), (hemp or {}, {t['id']: hemp_words(t) for t in templates})):
        done = available(group, templates)
        for code, pid in sorted(done):
            page, text = document(nat, group[code], tmap, pid, sorted(p for c, p in done if c == code and p != pid), ch)
            out[page] = text
        have |= {(('hemp-' if group is hemp else '') + c, p) for c, p in done}
    out[INDEX] = index_page(nat, states, hemp or {}, templates, ch)
    return out, have


def document(nat, d, tmap, pid, other_ids, ch):
    """One policy document: (page name, page)."""
    esc = nat.esc
    hemp = ch.is_hemp(d)
    kind = 'hemp' if hemp else 'cannabis'
    code, t, name = d['state'], tmap[pid], d['name']
    css = ch.CSS + ('#doc{background:#fff;color:#111;border:1px solid var(--line);border-radius:12px;padding:20px 28px;margin:16px 0}'
                    '#doc h2{border-top:3px solid #1d4a37;padding-top:10px;margin-top:1.6em}#doc table{border-collapse:collapse;width:100%;margin:8px 0}'
                    '#doc th,#doc td{border:1px solid #999;padding:6px;text-align:left;vertical-align:top}#doc a{color:#1d5c7a}'
                    '#doc .why{border-left:4px solid #1d4a37;background:#f2f6f3;padding:6px 12px;margin:8px 0}#doc .req{background:#fff4dc;padding:8px 12px;margin:8px 0;border-radius:6px}'
                    '#doc .small{background:#e6f0e9;border-radius:8px;padding:8px 12px}.dlist{columns:2 260px}.dlist li{break-inside:avoid;margin:.2em 0}'
                    '@media screen and (max-width:640px){#doc{padding:12px 14px}#doc table{display:block;overflow-x:auto}#doc th,#doc td{min-width:7.5em}#doc table.form td:last-child{width:100%}}'
                    '#doc table.form th:first-child{width:38%}#doc h2.doctitle{font-size:1.6rem!important}.dlist{padding-left:1.2em}@media print{@page{margin:.8in}header.site,footer.site,.no-print,.crumbs,.skip-link{display:none!important}main{max-width:none;padding:0}#doc{border:0;padding:0;margin:0;font-size:11pt}'
                    '#doc h2{break-after:avoid;font-size:14pt}#doc thead{display:table-header-group}#doc tr{break-inside:avoid}#doc a{color:#111}}')
    smap = {s['id']: s for s in d['sources']}
    _, srcs = ch.load_templates()
    track = '' if hemp else (d['comparison'].get('track_trace_system') or {}).get('display') or ''
    track = 'our lot and sales records' if hemp else re.split(r' \(|;|:', track)[0].strip() or 'the state track-and-trace system'
    rules = [p for p in d['policies'] if p['policy'] == pid]
    cats = list(dict.fromkeys(c for r in rules for c in r.get('applies_to', [])))
    regulator = ch.regulator_for(d, cats)
    v = {k: BLANK for k in ch.ALLOWED_FILLS}
    ret, cam = state_fills(d)
    v.update(state_name=esc(name), regulator=esc(ch.regulator_short(regulator)), track_system=esc(track),
             retention=esc(ret or DEFAULT_RETENTION), camera_days=esc(cam or DEFAULT_CAMERA))
    op = d.get('operating_rules') or {}
    uses_cam = '{camera_days}' in json.dumps(t)
    oprow = []
    for k, label, used, default in (('retention', 'Records are kept for', True, DEFAULT_RETENTION + ', our default'),
                                    ('camera_days', 'Camera video is kept for', uses_cam, DEFAULT_CAMERA + ' days, our default')):
        if not used:
            continue
        r = op.get(k)
        if r:
            src = '; '.join(f'<a href="{esc(smap[x]["url"])}">{esc(smap[x]["title"])}</a> (read {nat.long_date(smap[x]["retrieved_on"])})'
                            for x in r['source_ids'] if x in smap)
            oprow.append(f'<li><strong>{label}:</strong> {esc(r["value"])}' + (f' ({esc(r["citation"])})' if r.get('citation') else '')
                         + (f'. Source: {src}' if src else '') + '</li>')
        else:
            oprow.append(f'<li><strong>{label}:</strong> {esc(default)}. We could not confirm a general period in the current official '
                         f'{esc(name)} text, so this policy uses a period at least as long as the longest general period we confirmed in other states. '
                         'Keep longer if the state rule or a regulator asks.</li>')
    for pt in op.get('points', []):
        if pid in pt.get('policies', []) or 'all' in pt.get('policies', []):
            src = '; '.join(f'<a href="{esc(smap[x]["url"])}">{esc(smap[x]["title"])}</a>' for x in pt['source_ids'] if x in smap)
            oprow.append(f'<li>{esc(pt["text"])}' + (f' ({esc(pt["citation"])})' if pt.get('citation') else '')
                         + (f'. Source: {src}' if src else '') + '</li>')
    opbox = (f'<h2>{esc(name)} rules that set the deadlines and periods in this policy</h2><ul>' + ''.join(oprow) + '</ul>'
             f'<p>Where a step in this policy and one of these rules differ, follow the rule and record the change at the next review.</p>') if oprow else ''
    req = any(r['required'] == 'required' for r in rules)
    read = max((smap[sid]['retrieved_on'] for r in rules for sid in r['source_ids'] if sid in smap), default=d['as_of'])
    cites = '; '.join(dict.fromkeys(r['citation'] for r in rules if r.get('citation')))
    reqbox = ''
    for r in rules:
        who = ', '.join(ch.CAT_LABEL.get(c, c) for c in r.get('applies_to', []))
        srcs = '; '.join(f'<a href="{esc(smap[s]["url"])}">{esc(smap[s]["title"])}</a> (read {nat.long_date(smap[s]["retrieved_on"])})'
                         for s in r['source_ids'] if s in smap)
        reqbox += (f'<div class="req"><strong>What {esc(name)} requires' + (f' ({esc(who)})' if who else '') + ':</strong> '
                   + ('a written policy or these steps are required' if r['required'] == 'required' else 'inspectors expect to see this')
                   + (f' under {esc(r["citation"])}' if r.get('citation') else '') + '.'
                   + ('<ul>' + ''.join(f'<li>{esc(i)}</li>' for i in r.get('must_include') or []) + '</ul>' if r.get('must_include') else '')
                   + (f'<p>Source: {srcs}</p>' if srcs else '') + '</div>')
    doc = [f'<h2 class="doctitle" style="font-size:1.6rem;border:0;margin-top:0">{esc(t["name"])}</h2>',
           f'<p><strong>Business:</strong> {BLANK} · <strong>License:</strong> {BLANK} · <strong>State:</strong> {esc(name)}<br>'
           f'<strong>Regulator:</strong> {esc(regulator)} · <strong>Effective:</strong> {BLANK} · <strong>Next review:</strong> {BLANK}</p>',
           f'<p><strong>{_fill(nat, t["summary"], v)}</strong></p>']
    if t.get('risk'):
        doc.append(f'<div class="why"><p><strong>Why this policy exists:</strong> {_fill(nat, t["risk"], v)}</p>'
                   + (f'<p><strong>How it gets checked:</strong> {_fill(nat, t["tested"], v)}</p>' if t.get('tested') else '') + '</div>')
    doc.append(reqbox + opbox)
    for s in t['sections']:
        doc.append(f'<h2>{_fill(nat, s["h"], v)}</h2>' + _blocks(nat, s['blocks'], v))
    if t.get('small_operator'):
        doc.append(f'<div class="small"><strong>For a small team:</strong> {_fill(nat, t["small_operator"], v)}</div>')
    if t.get('records'):
        doc.append('<h2>Records this policy creates</h2><ul>' + ''.join(f'<li>{_fill(nat, r, v)}</li>' for r in t['records']) + '</ul>')
    fed = [srcs[s] for s in t.get('source_ids') or [] if s in srcs]
    if fed:
        doc.append('<p><small>Federal sources: ' + '; '.join(f'<a href="{esc(s["url"])}">{esc(s["title"])}</a>' for s in fed) + '</small></p>')
    doc.append(f'<p><small>Free from the-reefer.com. Built from {esc(name)}’s rules as read on the dates above and ready to adopt: fill in the blanks, '
               f'sign the adoption record and train your staff. The review schedule above keeps it current when the rule changes. '
               f'This is not legal advice.</small></p>')
    others = sorted((tmap[p]['name'], ch.policy_page(nat, d, p)) for p in other_ids)
    page = ch.policy_page(nat, d, pid)
    lname = t['name'].lower()
    title = lname if hemp and lname.startswith('hemp') else f'{kind} {lname}'
    article = 'an' if name[0] in 'AEIOU' else 'a'
    body = [f'<p class="crumbs no-print"><a href="index.html">Home</a> › <a href="{ch.HUB}">Cannabis business compliance</a> › '
            f'<a href="{ch.guide_name(nat, d)}">{esc(name)}{" hemp" if hemp else ""}</a> › {esc(t["name"])}</p>',
            '<div class="no-print">',
            f'<h1>{esc(name)} {esc(title)}: free policy and the rule</h1>',
            nat.for_you(f'A complete written {esc(lname)} policy for {article} {esc(name)} {kind} business, with {"the" if hemp else esc(name) + "’s"} rule'
                        + (f' ({esc(cites)})' if cites else '') + ' printed in it. Print it, or download it for Word, and fill in the blanks.'),
            f'<p class="req"><strong>{"Required" if req else "Expected by inspectors"} in {esc(name)}.</strong> '
            f'Want it written with your business details and your other policies? <a href="{ch.TEMPLATES}?state={code}{"&amp;type=hemp" if hemp else ""}">Use the free builder</a>. '
            f'Need them all? <a href="{ch.guide_name(nat, d)}#set">Download the full {esc(name)} set</a>. '
            f'Want it checked? <a href="{ch.HUB}#review">Ask for a review</a>.</p>',
            f'<p class="muted">Rule checked {nat.long_date(read)}.</p>',
            '<div class="btns"><button type="button" class="primary" id="d-print">Print or save as PDF</button>'
            '<button type="button" id="d-word">Download for Word</button></div><p id="d-status" role="status" aria-live="polite" class="muted"></p></div>',
            f'<article id="doc" aria-label="{esc(t["name"])} policy for {esc(name)}" data-file="{esc(page[:-5])}">' + ''.join(doc) + '</article>',
            '<div class="no-print">']
    if code == 'OH' and not hemp:
        body.append(f'<p>Ohio also requires a written anything-of-value policy from January 1, 2027. <a href="{ch.AOV_PAGE}">Get the free Ohio policy</a>.</p>')
    if others:
        body.append(f'<h2>More free {esc(name)} {"hemp " if hemp else ""}policies</h2><ul class="dlist">' + ''.join(f'<li><a href="{h}">{esc(n)}</a></li>' for n, h in others) + '</ul>')
    body.append('<p>' + (f'<a href="hemp.html">Federal hemp rules</a>' if hemp else f'<a href="{ch.PROCEDURES}">Compare the core procedures across every state</a>') + f' · <a href="{INDEX}">Every free policy document</a></p>')
    body.append(ch.give_box(nat) + '</div>')
    body.append('<script src="../assets/compliance-docx.js" defer></script><script src="../assets/compliance-doc.js" defer></script>')
    return page, nat.shell(f'{name} {title}: free policy template', f'Free {lname} policy for {name} {kind} businesses, '
                          f'with {"the" if hemp else name + "’s"} rule' + (f' ({cites})' if cites else '') + ' and what it must cover. Print it or download it for Word.',
                          ''.join(body), page, f'{name} {kind} compliance', css=css,
                          ld=[nat.breadcrumbs([('Home', ''), ('Cannabis business compliance', ch.HUB), (f'{name} hemp' if hemp else name, ch.guide_name(nat, d))], page, t['name'])])


def index_page(nat, states, hemp, templates, ch):
    """Every document on one page, by state, with each state's hemp documents under their own label."""
    esc = nat.esc
    tnames = {t['id']: t['name'] for t in templates}
    total = len(available(states, templates)) + len(available(hemp, templates))
    css = ch.CSS + '.dlist{columns:2 260px;padding-left:1.2em}.dlist li{break-inside:avoid;margin:.2em 0}.dlist a{display:inline-block;padding:3px 0}'
    body = [f'<p class="crumbs"><a href="index.html">Home</a> › <a href="{ch.HUB}">Cannabis business compliance</a> › Free policy documents</p>',
            '<h1>Free cannabis and hemp policy documents for every state</h1>',
            nat.for_you(f'{total} ready-to-use written policies, each built around one state’s rule with the citation, what it must cover, and the date we read it. '
                        'Pick your state, open a policy, and print it or download it for Word. Or get every policy your kind of business needs in one file.'), ch.updated(nat, states)]
    where = sorted({**{c: d['name'] for c, d in hemp.items()}, **{c: d['name'] for c, d in states.items()}}.items(), key=lambda x: x[1])
    body.append('<nav aria-label="States"><ul class="jump">' + ''.join(f'<li><a href="#d-{c}">{esc(n)}</a></li>' for c, n in where) + '</ul></nav>')
    for code, name in where:
        body.append(f'<h2 id="d-{code}">{esc(name)}</h2>')
        for d, label in ((states.get(code), 'Cannabis'), (hemp.get(code), 'Hemp')):
            if not d:
                continue
            ids = {p['policy'] for p in d['policies'] if p['policy'] in tnames}
            docs = sorted((ch.doc_title(d, tnames[i]), ch.policy_page(nat, d, i)) for i in ids)
            if not docs:
                continue
            extra = f'<li><a href="{ch.AOV_PAGE}">Anything of value (gifts and inducements), required January 1, 2027</a></li>' if code == 'OH' and label == 'Cannabis' else ''
            body.append(f'<h3>{label} businesses <span class="muted">({len(docs)})</span></h3>'
                        f'<p><a href="{ch.guide_name(nat, d)}#set">Download the full {esc(name)} {label.lower()} set by business type</a></p><ul class="dlist">{extra}'
                        + ''.join(f'<li><a href="{h}">{esc(n)}</a></li>' for n, h in docs) + '</ul>')
    body.append(ch.give_box(nat))
    return nat.shell('Free cannabis and hemp policy documents for every state', f'{total} free cannabis and hemp compliance policies built around each state’s rules: '
                     'security, inventory, track and trace, waste, recall, transport, training, ID checks, labels, advertising and more.',
                     ''.join(body), INDEX, 'cannabis policy documents', css=css,
                     ld=[nat.breadcrumbs([('Home', ''), ('Cannabis business compliance', ch.HUB)], INDEX, 'Free policy documents')])

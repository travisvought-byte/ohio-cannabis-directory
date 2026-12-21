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
    ret = _short(op['retention']['value']) if op.get('retention') else None
    cam = None
    if op.get('camera_days'):
        m = re.match(r'\s*(\d+)\s*(calendar\s+)?days', op['camera_days']['value'])
        cam = m.group(1) if m else None
    return ret, cam
INDEX = 'cannabis-compliance-documents.html'


def doc_name(nat, state_name, policy_id):
    return f'{nat.slug(state_name)}-cannabis-{policy_id}-policy.html'


def _fill(nat, s, v):
    return re.sub(r'\{(\w+)\}', lambda m: v.get(m.group(1), m.group(0)), nat.esc(s))


def _blocks(nat, blocks, v):
    out = []
    for b in blocks:
        if 'p' in b:
            out.append(f'<p>{_fill(nat, b["p"], v)}</p>')
        elif 'ul' in b or 'ol' in b:
            tag = 'ul' if 'ul' in b else 'ol'
            out.append(f'<{tag}>' + ''.join(f'<li>{_fill(nat, i, v)}</li>' for i in b[tag]) + f'</{tag}>')
        elif 'table' in b:
            rows = b['table']
            out.append('<table><thead><tr>' + ''.join(f'<th scope="col">{_fill(nat, c, v)}</th>' for c in rows[0]) + '</tr></thead><tbody>'
                       + ''.join('<tr>' + ''.join(f'<td>{_fill(nat, c, v) or "&nbsp;"}</td>' for c in r) + '</tr>' for r in rows[1:]) + '</tbody></table>')
    return ''.join(out)


def available(states, templates):
    """(code, policy_id) pairs that get a document: the state has a rule and we have a template."""
    tids = {t['id'] for t in templates}
    return {(code, pid) for code, d in states.items() for pid in {p['policy'] for p in d['policies']} if pid in tids}


def pages(nat, states, hub, templates, ch):
    esc = nat.esc
    tmap = {t['id']: t for t in templates}
    have = available(states, templates)
    css = ch.CSS + ('#doc{background:#fff;color:#111;border:1px solid var(--line);border-radius:12px;padding:20px 28px;margin:16px 0}'
                    '#doc h2{border-top:3px solid #1d4a37;padding-top:10px;margin-top:1.6em}#doc table{border-collapse:collapse;width:100%;margin:8px 0}'
                    '#doc th,#doc td{border:1px solid #999;padding:6px;text-align:left;vertical-align:top}#doc a{color:#1d5c7a}'
                    '#doc .why{border-left:4px solid #1d4a37;background:#f2f6f3;padding:6px 12px;margin:8px 0}#doc .req{background:#fff4dc;padding:8px 12px;margin:8px 0;border-radius:6px}'
                    '#doc .small{background:#e6f0e9;border-radius:8px;padding:8px 12px}.dlist{columns:2 260px}.dlist li{break-inside:avoid;margin:.2em 0}'
                    '@media print{header.site,footer.site,.no-print,.crumbs,.skip-link{display:none!important}main{max-width:none;padding:0}#doc{border:0;padding:0}}')
    out = {}
    for code, pid in sorted(have):
        d, t = states[code], tmap[pid]
        name = d['name']
        smap = {s['id']: s for s in d['sources']}
        track = (d['comparison'].get('track_trace_system') or {}).get('display') or ''
        track = re.split(r' \(|;|:', track)[0].strip() or 'the state track-and-trace system'
        v = {k: BLANK for k in ch.ALLOWED_FILLS}
        ret, cam = state_fills(d)
        v.update(state_name=esc(name), regulator=esc(d['regulator']['name']), track_system=esc(track),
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
        rules = [p for p in d['policies'] if p['policy'] == pid]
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
        doc = [f'<h2 style="font-size:1.6rem;border:0;margin-top:0">{esc(t["name"])}</h2>',
               f'<p><strong>Business:</strong> {BLANK} · <strong>License:</strong> {BLANK} · <strong>State:</strong> {esc(name)}<br>'
               f'<strong>Regulator:</strong> {esc(d["regulator"]["name"])} · <strong>Effective:</strong> {BLANK} · <strong>Next review:</strong> {BLANK}</p>',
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
        doc.append(f'<p><small>Free from the-reefer.com. Built from {esc(name)}’s rules as read on the dates above and ready to adopt: fill in the blanks, '
                   f'sign the adoption record and train your staff. The review schedule above keeps it current when the rule changes. '
                   f'This is not legal advice.</small></p>')
        others = sorted(((tmap[p]['name'], doc_name(nat, name, p)) for c, p in have if c == code and p != pid))
        page = doc_name(nat, name, pid)
        body = [f'<p class="crumbs no-print"><a href="index.html">Home</a> › <a href="{ch.HUB}">Cannabis business compliance</a> › '
                f'<a href="{ch.state_page_name(nat, name)}">{esc(name)}</a> › {esc(t["name"])}</p>',
                '<div class="no-print">',
                f'<h1>{esc(name)} cannabis {esc(t["name"].lower())}: free policy and the rule</h1>',
                nat.for_you(f'A complete written {esc(t["name"].lower())} policy for {"an" if name[0] in "AEIOU" else "a"} {esc(name)} cannabis business, with {esc(name)}’s rule'
                            + (f' ({esc(cites)})' if cites else '') + ' printed in it. Print it, or download it for Word, and fill in the blanks.'),
                f'<p class="req"><strong>{"Required" if req else "Expected by inspectors"} in {esc(name)}.</strong> '
                f'Want it written with your business details and your other policies? <a href="{ch.TEMPLATES}?state={code}">Use the free builder</a>. '
                f'Want it checked? <a href="{ch.HUB}#review">Ask for a review</a>.</p>',
                f'<p class="muted">Rule checked {nat.long_date(read)}.</p>',
                '<div class="btns"><button type="button" class="primary" id="d-print">Print or save as PDF</button>'
                '<button type="button" id="d-word">Download for Word</button></div></div>',
                f'<article id="doc" aria-label="{esc(t["name"])} policy for {esc(name)}" data-file="{esc(page[:-5])}">' + ''.join(doc) + '</article>',
                '<div class="no-print">']
        if code == 'OH':
            body.append(f'<p>Ohio also requires a written anything-of-value policy from January 1, 2027. <a href="{ch.AOV_PAGE}">Get the free Ohio policy</a>.</p>')
        if others:
            body.append(f'<h2>More free {esc(name)} policies</h2><ul class="dlist">' + ''.join(f'<li><a href="{h}">{esc(n)}</a></li>' for n, h in others) + '</ul>')
        body.append(f'<p><a href="{ch.PROCEDURES}">Compare the core procedures across every state</a> · <a href="{INDEX}">Every free policy document</a></p>')
        body.append(ch.give_box(nat) + '</div>')
        body.append('<script src="../assets/compliance-doc.js" defer></script>')
        out[page] = nat.shell(f'{name} cannabis {t["name"].lower()}: free policy template', f'Free {t["name"].lower()} policy for {name} cannabis businesses, '
                              f'with {name}’s rule' + (f' ({cites})' if cites else '') + ' and what it must cover. Print it or download it for Word.',
                              ''.join(body), page, f'{name} cannabis compliance', css=css,
                              ld=[nat.breadcrumbs([('Home', ''), ('Cannabis business compliance', ch.HUB), (name, ch.state_page_name(nat, name))], page, t['name'])])
    # index of every document
    body = [f'<p class="crumbs"><a href="index.html">Home</a> › <a href="{ch.HUB}">Cannabis business compliance</a> › Free policy documents</p>',
            '<h1>Free cannabis policy documents for every state</h1>',
            nat.for_you(f'{len(have)} ready-to-use written policies, each built around one state’s rule with the citation, what it must cover, and the date we read it. '
                        'Pick your state, open a policy, and print it or download it for Word.'), ch.updated(nat, states)]
    for code, d in sorted(states.items(), key=lambda x: x[1]['name']):
        docs = sorted((tmap[p]['name'], doc_name(nat, d['name'], p)) for c, p in have if c == code)
        if not docs:
            continue
        extra = f'<li><a href="{ch.AOV_PAGE}">Anything of value (gifts and inducements), required January 1, 2027</a></li>' if code == 'OH' else ''
        body.append(f'<h2 id="d-{code}">{esc(d["name"])} <span class="muted">({len(docs)})</span></h2><ul class="dlist">{extra}'
                    + ''.join(f'<li><a href="{h}">{esc(n)}</a></li>' for n, h in docs) + '</ul>')
    body.append(ch.give_box(nat))
    out[INDEX] = nat.shell('Free cannabis policy documents for every state', f'{len(have)} free cannabis compliance policies built around each state’s rules: '
                           'security, inventory, track and trace, waste, recall, transport, training, ID checks, labels, advertising and more.',
                           ''.join(body), INDEX, 'cannabis policy documents', css=css,
                           ld=[nat.breadcrumbs([('Home', ''), ('Cannabis business compliance', ch.HUB)], INDEX, 'Free policy documents')])
    return out, have

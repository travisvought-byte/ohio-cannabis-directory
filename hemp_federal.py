"""Federal hemp rules: national/hemp.html on the-reefer.com.

Owner direction, November 30, 2026: the federal hemp definition change (Public Law 119-37, sec. 781, with the start
date split by Public Law 119-103, sec. 2019) was covered only on the home page. This page explains it for buyers and
sellers in every state, and every state page links here from its law section. Canonical data: data/hemp-federal.json,
primary sources only, each with the date it was read. Built through build_national.pages(), so it shares the national
page shell (navigation, footer and visit counter).
"""
import json
from pathlib import Path

import state_hemp  # each state's own hemp THC rules, sortable and filterable (owner direction, November 30, 2026)

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data/hemp-federal.json'
NAME = 'hemp.html'
TITLE = 'Federal hemp rules'

STATUS = {  # a symbol beside every verdict's words and color, so no verdict rests on color alone
    'out': '✕',
    'check': '!',
    'ok': '✓',
}

CSS = ('.hsum{list-style:none;padding:0;margin:14px 0;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}'
       '.hsum li{background:var(--card);border:1px solid var(--line);border-top:5px solid var(--green2);border-radius:14px;padding:14px}'
       '.hsum strong{display:block;font-size:.8rem;letter-spacing:.07em;text-transform:uppercase;color:var(--green2)}.hsum p{margin:.3em 0 0}'
       '.hi2{display:grid;place-items:center;width:40px;height:40px;border-radius:10px;background:var(--mint);color:var(--green);margin-bottom:6px}.hi2 svg{width:24px;height:24px}'
       '.hline{list-style:none;padding:0;margin:14px 0;border-left:4px solid var(--gold)}.hline li{position:relative;padding:4px 0 12px 22px}'
       '.hline li::before{content:"";position:absolute;left:-9px;top:10px;width:14px;height:14px;border-radius:50%;background:var(--gold);border:2px solid var(--bg)}'
       '.hline time{font-weight:800;color:var(--green2)}.hline h3{margin:.1em 0}.hline li.now time{color:#7a1010}'
       '.hgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr));gap:12px;margin:12px 0}'
       '.hcard{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px}.hcard h3{margin:.1em 0 .3em}.hcard p{margin:.25em 0}'
       '.prod{border-left:6px solid var(--line)}.prod.out{border-left-color:#a90000}.prod.check{border-left-color:#b8860b}.prod.ok{border-left-color:#2e7d4f}'
       '.verdict2{display:inline-flex;align-items:center;gap:6px;font-weight:800;font-size:.85rem;border-radius:999px;padding:2px 10px;border:1px solid}'
       '.verdict2.out{background:#fbeaea;border-color:#a90000;color:#7a0000}.verdict2.check{background:#fff4dc;border-color:#b8860b;color:#664a00}'
       '.verdict2.ok{background:#e7f3eb;border-color:#2e7d4f;color:#1d5a37}'
       '.hcols{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}'
       '.hstates{columns:4 150px;list-style:none;padding:0;margin:8px 0}.hstates li{break-inside:avoid}.hstates a{display:inline-flex;min-height:36px;align-items:center}'
       '.hohio{background:var(--note);border-radius:12px;padding:10px 14px;max-width:70ch}'
       '@media(max-width:900px){.hsum{grid-template-columns:repeat(2,minmax(0,1fr))}}'
       '@media(max-width:620px){.hsum,.hcols{grid-template-columns:1fr}}'
       '@media (prefers-color-scheme:dark){.hi2,.hsum strong,.hline time{color:#a8dfbd}.hline li.now time{color:#f3b0a6}.verdict2.out{background:rgba(169,0,0,.25);color:#f3b0a6;border-color:#d0645a}'
       '.verdict2.check{background:rgba(184,134,11,.22);color:#f1d48a}.verdict2.ok{background:rgba(46,125,79,.25);color:#a3e2bb}.hohio{color:var(--ink)}}')


def load():
    return json.loads(DATA.read_text(encoding='utf-8'))


def state_line(nat):
    """The one line every state page carries in its law section (not a banner): a plain link to this page."""
    d = load()
    return (f'<p class="fedhemp" data-fedhemp><span class="qi" aria-hidden="true" style="display:inline-grid;vertical-align:-6px;margin-right:6px;'
            f'width:28px;height:28px;border-radius:8px;place-items:center;background:var(--mint);color:var(--green)">{nat.icon("leaf")}</span>'
            f'<a href="{NAME}">{nat.esc(d["state_line"])}</a></p>')


def home_link():
    return f' <a href="{NAME}">{load()["home_link"]}</a>.'


def page(nat, landing, perm, knowledge_sources=None):
    d = load()
    esc = nat.esc
    srcs = {s['id']: s for s in d['sources']}
    order = []

    def mark(ids):
        out = []
        for sid in ids:
            assert sid in srcs, f'hemp: unknown source {sid}'
            if sid not in order:
                order.append(sid)
            n = order.index(sid) + 1
            out.append(f'<a href="#hsrc-{n}" aria-label="Source {n}">[{n}]</a>')
        return ' <span class="cites">' + ''.join(out) + '</span>' if out else ''

    def ic(name):
        return f'<span class="hi2">{nat.icon(name)}</span>'

    main_date = nat.long_date(d['effective']['main'])
    body = ['<p class="crumbs"><a href="index.html">Home</a> › <a href="learn.html">Cannabis 101</a> › Federal hemp rules</p>',
            '<h1>Federal hemp rules have changed: what it means for you</h1>', nat.for_you(esc(landing['intro'])),
            f'<p class="answer"><strong>Short answer:</strong> since {esc(main_date)}, a hemp product sold anywhere in the US can hold no more than '
            '0.4 mg of total THC per container, THCA counts as THC, and lab-made cannabinoids are out. THC-A flower over 0.3% total THC, delta-8, and hemp THC '
            f'gummies and drinks over the cap no longer count as hemp. Low-THC CBD and farm hemp still do.{mark(["uscode-1639o", "hr6500-2019"])}</p>',
            '<nav class="onpage" aria-label="On this page"><a href="#when">When</a><a href="#what-changes">What changes</a>'
            '<a href="#products">Your products</a><a href="#buyers">If you buy</a><a href="#sellers">If you sell</a><a href="#growers">If you grow</a>'
            '<a href="#your-state">Your state</a><a href="#state-rules">State rules</a><a href="#sources">Sources</a></nav>',
            '<ul class="hsum" aria-label="The change in four points">']
    for s in d['summary']:
        body.append(f'<li>{ic(s["icon"])}<strong>{esc(s["label"])}</strong><p>{esc(s["text"])}{mark(s["source_ids"])}</p></li>')
    body.append('</ul>')

    body.append(nat.icon_heading(2, 'when', 'When it happens', 'calendar') + '<ol class="hline">')
    for t in d['timeline']:
        now = ' class="now"' if t['date'] == d['effective']['main'] else ''
        body.append(f'<li{now}><time datetime="{esc(t["date"])}">{esc(nat.long_date(t["date"]))}</time>'
                    f'<h3>{esc(t["title"])}</h3><p>{esc(t["text"])}{mark(t["source_ids"])}</p></li>')
    body.append('</ol>')

    body.append(nat.icon_heading(2, 'what-changes', 'What changes in the definition', 'scale') + '<div class="hgrid">')
    for c in d['changes']:
        body.append(f'<div class="hcard">{ic(c["icon"])}<h3>{esc(c["title"])}</h3><p>{esc(c["text"])}{mark(c["source_ids"])}</p></div>')
    body.append('</div>')

    body.append(nat.icon_heading(2, 'products', 'What it means for common products', 'bag')
                + f'<p>Each card says whether the product still counts as federal hemp under the rules in effect since {esc(main_date)}.</p><div class="hgrid">')
    for p in d['products']:
        sym = STATUS[p['status']]
        body.append(f'<article class="hcard prod {esc(p["status"])}">{ic(p["icon"])}<h3>{esc(p["name"])}</h3>'
                    f'<p><span class="verdict2 {esc(p["status"])}"><span aria-hidden="true">{sym}</span> {esc(p["verdict"])}</span></p>'
                    f'<p>{esc(p["text"])}{mark(p["source_ids"])}</p></article>')
    body.append('</div>')

    body.append('<div class="hcols"><section aria-labelledby="buyers">' + nat.icon_heading(2, 'buyers', 'If you buy hemp products', 'person'))
    for b in d['buyers']:
        body.append(f'<div class="hcard">{ic(b["icon"])}<h3>{esc(b["title"])}</h3><p>{esc(b["text"])}{mark(b["source_ids"])}</p></div>')
    body.append('</section><section aria-labelledby="sellers">' + nat.icon_heading(2, 'sellers', 'If you sell hemp products', 'briefcase'))
    for b in d['sellers']:
        body.append(f'<div class="hcard">{ic(b["icon"])}<h3>{esc(b["title"])}</h3><p>{esc(b["text"])}{mark(b["source_ids"])}</p></div>')
    body.append('</section></div>')

    if d.get('growers'):  # the December 23, 2026 farm bill, section 10005
        body.append(nat.icon_heading(2, 'growers', 'If you grow hemp', 'sprout') + '<div class="hgrid">')
        for b in d['growers']:
            body.append(f'<div class="hcard">{ic(b["icon"])}<h3>{esc(b["title"])}</h3><p>{esc(b["text"])}{mark(b["source_ids"])}</p></div>')
        body.append('</div>')

    oh = d['ohio']
    ohio_cite = ''
    if knowledge_sources and 'orc-928-01' in knowledge_sources:
        k = knowledge_sources['orc-928-01']
        srcs['orc-928-01'] = {'title': k['title'], 'url': k['url'], 'publisher': 'Ohio Legislative Service Commission', 'kind': 'primary',
                              'checked': None}
        ohio_cite = mark(['orc-928-01'])
    names = perm['jurisdictions']
    states = ''.join(f'<li><a href="{nat.slug(n)}.html#law">{esc(n)}</a></li>' for n in sorted(names.values()))
    body.append(nat.icon_heading(2, 'your-state', 'Your state can be stricter', 'pin')
                + '<p>The federal definition is a floor, not a permission slip. States write their own hemp and cannabis laws, and a state can ban '
                'or limit products that still meet the federal definition. Check your state’s page for what is legal where you live.</p>'
                f'<p class="hohio"><strong>Ohio:</strong> {esc(oh["text"])}{ohio_cite} <a href="{esc(oh["href"])}">Ohio’s law</a> · '
                f'<a href="{esc(oh["more"])}">Ohio’s hemp rules in detail</a></p>'
                f'<ul class="hstates" aria-label="State pages">{states}</ul>')
    body.append(state_hemp.table(nat, perm))

    body.append('<p>More: <a href="hemp-science.html">non-intoxicating hemp and cannabinoids, and who researches them</a> · <a href="learn.html">Cannabis 101</a> · <a href="law-adult-use.html">where adult use is legal</a> · '
                '<a href="medical.html">medical cards</a> · <a href="help.html">national help</a></p>')
    body.append(f'<p class="muted">Checked {esc(nat.long_date(d["as_of"]))} against the statute, the enrolled bill and federal agency pages. '
                'Congress can change the definition again. Not legal advice.</p>')
    body.append('<h2 id="sources">Sources</h2><ol class="sources">' + ''.join(
        f'<li id="hsrc-{n}"><a href="{esc(srcs[sid]["url"])}" target="_blank" rel="noopener">{esc(srcs[sid]["title"])}</a> · '
        f'{esc(srcs[sid]["publisher"])} · primary source'
        + (f' · checked {esc(nat.long_date(srcs[sid]["checked"]))}' if srcs[sid].get('checked') else ' · from this site’s Ohio hemp records')
        + '</li>' for n, sid in enumerate(order, 1)) + '</ol>')
    return nat.shell('Federal hemp rules: what changed December 11, 2026 for THC-A, delta-8, gummies and CBD',
                     'The federal hemp definition changed December 11, 2026: total THC including THCA, a 0.4 mg per container cap and no lab-made cannabinoids. '
                     'What it means for THC-A flower, delta-8, hemp gummies and CBD, with sources.',
                     ''.join(body), NAME, 'the federal hemp rules page',
                     ld=[nat.breadcrumbs([('Home', ''), ('Cannabis 101', 'learn.html')], NAME, TITLE)], css=CSS + state_hemp.TABLE_CSS)

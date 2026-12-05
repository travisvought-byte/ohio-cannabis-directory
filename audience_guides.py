"""Guides by who you are: veterans, gun owners, parents and cannabis workers buying a home (national/cannabis-veterans.html,
cannabis-guns.html, cannabis-parents.html, cannabis-home-loans.html on the-reefer.com).

Owner direction, November 30, 2026: a gap review found the cannabis site had almost nothing for veterans, gun owners,
or parents facing CPS or custody questions. Each page states only what the official page says (VA, OPM, ODNI, ATF, the
Federal Register, the Supreme Court, CDC, Poison Control, the Child Welfare Information Gateway), with a numbered
Sources list and the date each was read. Canonical data: data/audience-guides.json.

Owner direction, December 5, 2026: a veteran who worked in Ohio cannabis retail could not use a VA loan because lenders
would not count the pay. cannabis-home-loans.html puts in one place why lenders say no, what a worker can do now, and the
federal bill section that would change it. Lender rules are not published by any agency, so that guide also cites
lenders' own pages and news reports, each labeled as such in the Sources list (kinds 'lender' and 'secondary'), and
carries its own check date (as_of on the guide).

The federal scheduling status is never restated here. The veterans and gun owners pages show the "federal-schedule"
item from data/state-permissions.json word for word, with that item's own sources, so they always match the federal
law card on the help and compare pages.

Built through build_national.pages(), so the pages share the national shell (navigation, footer, visit counter).
Every state page carries one line linking every guide from its law section (state_line), and the help page lists them
(help_section). No banner at the top of any page.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data/audience-guides.json'
FEDERAL_ITEM = 'federal-schedule'  # the federal law card in data/state-permissions.json

KIND = {'primary': 'primary source', 'federal-card': 'source of the federal law card',
        'secondary': 'secondary source (news report or summary)', 'lender': 'lender’s own page'}
STATUS = {'ok': '✓', 'out': '✕', 'check': '!'}  # a symbol beside every verdict, so none rests on color alone

CSS = ('.agsum{display:flex;gap:14px;align-items:flex-start}.agsum .hi2{flex:none}'
       '.hi2{display:grid;place-items:center;width:40px;height:40px;border-radius:10px;background:var(--mint);color:var(--green);margin-bottom:6px}.hi2 svg{width:24px;height:24px}'
       '.aggrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr));gap:12px;margin:12px 0}'
       '.agcard{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px}.agcard h3{margin:.1em 0 .3em}.agcard p{margin:.25em 0}'
       '.agcard.ok{border-left:6px solid #2e7d4f}.agcard.out{border-left:6px solid #a90000}.agcard.check{border-left:6px solid #b8860b}'
       '.verdict3{display:inline-flex;align-items:center;gap:6px;font-weight:800;font-size:.85rem;border-radius:999px;padding:2px 10px;border:1px solid}'
       '.verdict3.ok{background:#e7f3eb;border-color:#2e7d4f;color:#1d5a37}.verdict3.out{background:#fbeaea;border-color:#a90000;color:#7a0000}'
       '.verdict3.check{background:#fff4dc;border-color:#b8860b;color:#664a00}'
       '.agq{margin:.4em 0;padding:8px 14px;border-left:4px solid var(--gold);background:var(--note);border-radius:0 10px 10px 0;max-width:70ch}.agq p{margin:0;font-style:italic}'
       '.agcall{display:flex;flex-wrap:wrap;align-items:center;gap:8px 16px;background:var(--card);border:2px solid var(--green2);border-radius:14px;padding:14px 18px;margin:12px 0;max-width:720px}'
       '.agcall .num{font-size:1.5rem;font-weight:800;min-height:44px;display:inline-flex;align-items:center}.agcall p{margin:0}'
       '.agfed{background:var(--card);border:1px solid var(--line);border-top:5px solid var(--green2);border-radius:14px;padding:14px 18px;max-width:820px}'
       '.agfed h3{margin:.1em 0 .4em}.agfed p{margin:.3em 0}'
       '.agnext{list-style:none;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,260px),1fr));gap:12px}'
       '.agnext a{display:grid;grid-template-columns:auto minmax(0,1fr);column-gap:12px;height:100%;background:var(--card);border:1px solid var(--line);'
       'border-radius:14px;padding:12px 14px;text-decoration:none;color:var(--ink)}.agnext a strong{color:var(--link);text-decoration:underline;text-underline-offset:3px}'
       '.agnext a>*{grid-column:2}.agnext a>.hi2{grid-column:1;grid-row:1/span 2}.agnext a span.d{color:var(--soft);font-size:.95rem}'
       '@media (prefers-color-scheme:dark){.hi2{color:#a8dfbd}.verdict3.ok{background:rgba(46,125,79,.25);color:#a3e2bb}'
       '.verdict3.out{background:rgba(169,0,0,.25);color:#f3b0a6;border-color:#d0645a}.verdict3.check{background:rgba(184,134,11,.22);color:#f1d48a}'
       '.agq{color:var(--ink)}}')


def load():
    return json.loads(DATA.read_text(encoding='utf-8'))


def names():
    return [g['name'] for g in load()['guides']]


def state_line(nat):
    """The one line every state page carries in its law section (not a banner): plain links to every guide."""
    d = load()
    links = ' · '.join(f'<a href="{nat.esc(g["name"])}">{nat.esc(g["short"])}</a>' for g in d['guides'])
    return (f'<p class="agline" data-audience><span class="qi" aria-hidden="true" style="display:inline-grid;vertical-align:-6px;margin-right:6px;'
            f'width:28px;height:28px;border-radius:8px;place-items:center;background:var(--mint);color:var(--green)">{nat.icon("people")}</span>'
            f'<strong>{nat.esc(d["state_line"])}:</strong> {links}</p>')


def help_section(nat, heading_id='guides-for-you'):
    """Cards for the help page: one per guide, led by who it is for."""
    d = load()
    cards = ''.join(
        f'<li><a href="{nat.esc(g["name"])}"><span class="hi2">{nat.icon(g["icon"])}</span><strong>{nat.esc(g["short"])}</strong>'
        f'<span class="d">{nat.esc(g["blurb"])}</span></a></li>' for g in d['guides'])
    return (f'<h2 id="{heading_id}" class="ih"><span class="hi">{nat.icon("people")}</span>Guides for veterans, gun owners, parents and cannabis workers</h2>'
            '<p>Federal rules, official guidance and lender rules for people whose cannabis questions come with more at stake.</p>'
            f'<ul class="agnext">{cards}</ul>')


def federal_item(perm):
    item = next(i for i in perm['national'] if i['id'] == FEDERAL_ITEM)
    by_id = {s['id']: s for s in perm['sources']}
    return item, [by_id[sid] for sid in item['source_ids']]


def page(nat, guide, landing, perm, data=None):
    d = data or load()
    esc = nat.esc
    srcs = {s['id']: s for s in d['sources']}
    fed, fed_sources = federal_item(perm)
    for s in fed_sources:  # the federal card's own sources, shown with the date the card's data says they were read
        srcs.setdefault('perm:' + s['id'], {'title': s['title'], 'url': s['url'], 'publisher': s['publisher'], 'kind': 'federal-card',
                                            'checked': s['retrieved_on']})
    order = []

    def mark(ids):
        out = []
        for sid in ids:
            assert sid in srcs, f'audience guides: unknown source {sid}'
            if sid not in order:
                order.append(sid)
            n = order.index(sid) + 1
            out.append(f'<a href="#agsrc-{n}" aria-label="Source {n}">[{n}]</a>')
        return ' <span class="cites">' + ''.join(out) + '</span>' if out else ''

    def ic(name):
        return f'<span class="hi2">{nat.icon(name)}</span>'

    trail = guide['crumb']
    body = [f'<p class="crumbs"><a href="index.html">Home</a> › <a href="help.html">Help by need</a> › {esc(trail)}</p>',
            f'<h1>{esc(guide["h1"])}</h1>', nat.for_you(esc(landing['intro'])),
            f'<p class="answer"><strong>Short answer:</strong> {esc(guide["answer"]["text"])}{mark(guide["answer"]["source_ids"])}</p>',
            '<nav class="onpage" aria-label="On this page">' + ''.join(f'<a href="#{esc(s["id"])}">{esc(s["heading"])}</a>' for s in guide['sections'])
            + '<a href="#more">More help</a><a href="#sources">Sources</a></nav>']

    for s in guide['sections']:
        body.append(nat.icon_heading(2, s['id'], esc(s['heading']), s['icon']))
        if s.get('lead'):
            body.append(f'<p>{esc(s["lead"])}</p>')
        if s.get('callout'):
            c = s['callout']
            body.append(f'<div class="agcall">{ic("phone")}<p><strong>{esc(c["label"])}:</strong> '
                        f'<a class="num" href="tel:{esc(c["tel"])}">{esc(c["phone"])}</a></p><p>{esc(c["text"])}{mark(c["source_ids"])}</p></div>')
        if s.get('federal'):
            body.append(f'<div class="agfed" data-federal="{esc(fed["id"])}"><h3>{esc(fed["title"])}</h3><p>{esc(fed["text"])}'
                        f'{mark(["perm:" + sid for sid in fed["source_ids"]])}</p>'
                        f'<p class="muted">The same federal law card as on <a href="help.html#federal-law">the help page</a>. '
                        f'Checked {esc(nat.long_date(fed["reviewed_on"]))}.</p></div>')
            if s.get('note'):
                body.append(f'<p>{esc(s["note"]["text"])}{mark(s["note"]["source_ids"])}</p>')
        if s.get('items'):
            body.append('<div class="aggrid">')
            for it in s['items']:
                status = it.get('status')
                cls = f' {status}' if status else ''
                verdict = (f'<p><span class="verdict3 {esc(status)}"><span aria-hidden="true">{STATUS[status]}</span> {esc(it["verdict"])}</span></p>'
                           if status else '')
                quote = f'<blockquote class="agq"><p>“{esc(it["quote"])}”</p></blockquote>' if it.get('quote') else ''
                text = esc(it['text'])
                if it.get('href'):
                    text += f' <a href="{esc(it["href"])}">{esc(it["link"])}</a>.'
                cite = mark(it['source_ids'])
                if quote and not it['text']:
                    quote = quote.replace('</p></blockquote>', f'{cite}</p></blockquote>')
                    para = ''
                else:
                    para = f'<p>{text}{cite}</p>'
                body.append(f'<article class="agcard{cls}">{ic(it["icon"])}<h3>{esc(it["title"])}</h3>{verdict}{quote}{para}</article>')
            body.append('</div>')

    more = ''.join(f'<li><a href="{esc(href)}">{ic(icon)}<strong>{esc(label)}</strong><span class="d">{esc(text)}</span></a></li>'
                   for href, label, text, icon in guide['next'])
    others = ' · '.join(f'<a href="{esc(g["name"])}">{esc(g["short"])}</a>' for g in d['guides'] if g['name'] != guide['name'])
    body.append(nat.icon_heading(2, 'more', 'More help', 'link') + f'<ul class="agnext">{more}</ul>'
                + f'<p>Other guides: {others} · <a href="help.html">help by need</a> · <a href="hemp.html">federal hemp rules</a></p>')
    checked = guide.get('checked_note', 'against each official page.')
    body.append(f'<p class="muted">Checked {esc(nat.long_date(guide.get("as_of", d["as_of"])))} {esc(checked)} {esc(guide["footnote"])}</p>')
    body.append('<h2 id="sources">Sources</h2><ol class="sources">' + ''.join(
        f'<li id="agsrc-{n}"><a href="{esc(srcs[sid]["url"])}" target="_blank" rel="noopener">{esc(srcs[sid]["title"])}</a> · '
        f'{esc(srcs[sid]["publisher"])} · {KIND[srcs[sid]["kind"]]} · checked {esc(nat.long_date(srcs[sid]["checked"]))}</li>'
        for n, sid in enumerate(order, 1)) + '</ol>')
    return nat.shell(guide['title'], guide['description'], ''.join(body), guide['name'], f'the {guide["short"].lower()} page',
                     ld=[nat.breadcrumbs([('Home', ''), ('Help by need', 'help.html')], guide['name'], trail)], css=CSS)


def pages(nat, landing_pages, perm):
    d = load()
    return {g['name']: page(nat, g, landing_pages[g['name']], perm, d) for g in d['guides']}

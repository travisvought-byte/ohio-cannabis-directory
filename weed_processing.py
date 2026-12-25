"""Mechanical cannabis processing: national/weed-processing.html on the-reefer.com.

Owner direction, December 23, 2026: explain the mechanical processes and how screen size sets the grade.
Canonical data: data/weed-processing.json. Companion to hash_myths.py, whose icons and helpers it reuses.
"""
import json
from pathlib import Path

import hash_myths

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data/weed-processing.json'
NAME = 'weed-processing.html'

PATHS = {**hash_myths.PATHS,
         'hand': 'M7 12V6a1.5 1.5 0 0 1 3 0v5M10 11V4.5a1.5 1.5 0 0 1 3 0V11M13 11V6a1.5 1.5 0 0 1 3 0v6M16 10a1.5 1.5 0 0 1 3 0v4a7 7 0 0 1-7 7c-3 0-4.5-1.5-6-4l-2-4a1.5 1.5 0 0 1 2.5-1.5L7 13',
         'flask': 'M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3M7.5 15h9',
         'bolt': 'M13 2 5 14h6l-1 8 8-12h-6z',
         'press': 'M4 4h16v4H4zM4 16h16v4H4zM12 8v8M9.5 10.5 12 8l2.5 2.5M9.5 13.5 12 16l2.5-2.5'}

CSS = ('.wp-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin:14px 0}'
       '.wp-card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;scroll-margin-top:16px}.wp-card h3{margin:.2em 0}.wp-card p{margin:.35em 0}'
       '.wp-num{font-size:1.7rem;font-weight:800;color:var(--green);line-height:1.1;margin:0}.wp-num small{font-size:.9rem;font-weight:600}'
       '.wp-hole{display:block;width:130px;height:130px;margin:0 auto 8px}.wp-hole .h{fill:var(--mint);stroke:var(--green2);stroke-width:3}.wp-hole .o{fill:none;stroke:#17231e;stroke-width:3;stroke-dasharray:7 5}.wp-hole .d{fill:var(--gold);stroke:#17231e;stroke-width:2}'
       '.wp-steps{list-style:none;padding:0;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;counter-reset:w}.wp-steps li{counter-increment:w}.wp-steps h3::before{content:counter(w) ". "}'
       '.wp-methods{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}'
       '.mi{display:grid;place-items:center;width:40px;height:40px;border-radius:10px;background:var(--mint);color:var(--green);margin-bottom:6px}.mi svg{width:24px;height:24px}'
       '.wp-scroll{overflow-x:auto}.wp-scroll table{width:100%;border-collapse:collapse;background:var(--card)}.wp-scroll th,.wp-scroll td{border:1px solid var(--line);padding:9px 11px;text-align:left;vertical-align:top}'
       '.wp-take{background:var(--mint);border-radius:14px;padding:18px;margin:22px 0}.wp-take h2{margin-top:0}'
       '@media (max-width:760px){.wp-grid,.wp-methods,.wp-steps{grid-template-columns:1fr}'
       '.wp-scroll thead{position:absolute;left:-9999px}.wp-scroll tr{display:block;border:1px solid var(--line);border-radius:12px;margin:0 0 10px;padding:8px 12px}.wp-scroll th,.wp-scroll td{display:block;border:0;padding:3px 0}}'
       '@media (prefers-color-scheme:dark){.mi,.wp-num{color:#a8dfbd}}')


def load():
    return json.loads(DATA.read_text(encoding='utf-8'))


def svg(name):
    return (f'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
            f'stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="{PATHS[name]}"/></svg>')


def hole(micron, head):
    """One screen hole and one resin head, both drawn to the same scale (1 unit = 1 micron)."""
    fits = 'fits through' if head < micron else ('is the same size as' if head == micron else 'is too big for')
    at = 120 - micron / 2
    return (f'<svg class="wp-hole" viewBox="0 0 240 240" role="img" aria-label="A {head} micron resin head {fits} a {micron} micron hole, drawn to scale.">'
            f'<rect class="h" x="{at:g}" y="{at:g}" width="{micron}" height="{micron}"/><circle class="d" cx="120" cy="120" r="{head / 2:g}"/>'
            + (f'<rect class="o" x="{at:g}" y="{at:g}" width="{micron}" height="{micron}"/>' if head > micron else '') + '</svg>')


def assay(a, esc, mark):
    """Classify, weigh, test, do the math. Totals are computed from the labeled example rows, never typed in."""
    rows = [(where, g, pct, g * pct * 10) for where, g, pct in a['example']]
    grams, mg = sum(r[1] for r in rows), sum(r[3] for r in rows)
    best = max(rows, key=lambda r: r[3])
    b = [f'<h2 id="test">{esc(a["title"])}</h2><p>{esc(a["text"])}{mark(a["text_sources"])}</p><p>{esc(a["gold"])}{mark(a["gold_sources"])}</p><ol class="wp-steps">']
    for s in a['steps']:
        b.append(f'<li class="wp-card"><span class="mi">{svg(s["icon"])}</span><h3>{esc(s["title"])}</h3><p>{esc(s["text"])}</p></li>')
    b.append(f'</ol><h3 id="math">What the math looks like</h3><p><strong>{esc(a["example_note"])}</strong></p>'
             '<div class="wp-scroll"><table><thead><tr><th scope="col">Class (microns)</th><th scope="col">Weight</th><th scope="col">THC test</th><th scope="col">THC in it</th><th scope="col">Share of all the THC</th></tr></thead><tbody>')
    for where, g, pct, m in rows:
        b.append(f'<tr><th scope="row">{esc(where)}</th><td>{g:g} g</td><td>{pct}% THC</td><td>{m:,.0f} mg</td><td>{m / mg:.0%} of the THC</td></tr>')
    b.append(f'<tr><th scope="row">All mixed together</th><td>{grams:g} g</td><td>{mg / grams / 10:.0f}% THC</td><td>{mg:,.0f} mg</td><td>100%</td></tr></tbody></table></div>'
             f'<p>Dump it all in one jar and you have {mg / grams / 10:.0f}% kief. Keep the classes apart and {best[1] / grams:.0%} of the weight is a {best[2]}% product holding {best[3] / mg:.0%} of the THC. It is the same plant and the same work, just sorted.</p>'
             '<h3>Keep in mind</h3><ul>' + ''.join(f'<li>{esc(x)}</li>' for x in a['disclaimers']) + '</ul>')
    return ''.join(b)


def page(nat, landing):
    d, esc = load(), nat.esc
    srcs = {s['id']: s for s in d['sources']}
    order = []

    def mark(ids):
        out = []
        for sid in ids:
            assert sid in srcs, f'weed-processing: unknown source {sid}'
            if sid not in order:
                order.append(sid)
            n = order.index(sid) + 1
            out.append(f'<a href="#psource-{n}" aria-label="Source {n}">[{n}]</a>')
        return ' <span class="cites">' + ''.join(out) + '</span>' if out else ''

    b = ['<p class="crumbs"><a href="index.html">Home</a> › <a href="learn.html">Cannabis 101</a> › Processing weed</p>',
         '<h1>Processing weed without chemicals</h1>', nat.for_you(esc(landing['intro'])),
         '<p class="onpage"><a href="#heads">What you\'re after</a> <a href="#screens">Screen sizes</a> <a href="#grades">Grades</a> <a href="#test">Test each class</a> '
         '<a href="#methods">Every method</a> <a href="#buying">Buying kief</a> <a href="#law">The law</a></p>',
         f'<h2 id="heads">What you\'re after: the resin heads</h2><p>{esc(d["idea"])}{mark(d["idea_sources"])}</p>',
         '<p>They\'re measured in microns. A micron is a thousandth of a millimeter.</p><div class="wp-grid">']
    for h in d['heads']:
        b.append(f'<div class="wp-card"><p class="wp-num">{esc(h["size"])} <small>microns</small></p><h3>{esc(h["name"])}</h3><p>{esc(h["text"])}{mark(h["source_ids"])}</p></div>')
    b.append(f'</div><h2 id="screens">What each screen size does</h2><p>The micron number is the size of the hole. The gold dot is a {d["head_micron"]} micron resin head, and the square is the hole, drawn to the same scale. A dashed square means the head is too big to fit.</p><div class="wp-grid">')
    for s in d['screens']:
        b.append(f'<div class="wp-card">{hole(s["micron"], d["head_micron"])}<p class="wp-num">{s["micron"]} <small>microns</small></p><h3>{esc(s["title"])}</h3><p>{esc(s["text"])}</p></div>')
    b.append('</div><p class="muted">These notes compare each hole with the head sizes measured in the studies above. Your strain may run bigger or smaller, so check what lands on each screen.</p>'
             '<h2 id="grades">Stack the screens and you get grades</h2>'
             f'<p>{esc(d["stack_note"])}</p>'
             '<div class="wp-scroll"><table><thead><tr><th scope="col">Where it lands</th><th scope="col">What it is</th><th scope="col">What it\'s good for</th></tr></thead><tbody>')
    for g in d['grades']:
        b.append(f'<tr><th scope="row">{esc(g["where"])}</th><td>{esc(g["what"])}</td><td>{esc(g["use"])}</td></tr>')
    t, gr = d['take'], d['grind']
    b.append(f'</tbody></table></div><section class="wp-take" aria-labelledby="take-h"><h2 id="take-h">{esc(t["title"])}</h2><p>{esc(t["text"])}</p><p class="muted">{esc(t["label"])}</p></section>'
             + assay(d['assay'], esc, mark) +
             f'<h2 id="grind">{esc(gr["title"])}</h2><p>{esc(gr["text"])}{mark(gr["source_ids"])}</p>'
             '<h2 id="methods">Every mechanical method, side by side</h2><div class="wp-methods">')
    for m in d['methods']:
        b.append(f'<article class="wp-card" id="{esc(m["id"])}"><span class="mi">{svg(m["icon"])}</span><h3>{esc(m["name"])}</h3><p>{esc(m["how"])}</p>'
                 f'<p><strong>Good:</strong> {esc(m["good"])}</p><p><strong>Catch:</strong> {esc(m["catch"])}{mark(m["source_ids"])}</p></article>')
    b.append('</div><h2 id="buying">Buying kief or sift? Ask these four things</h2><div class="wp-methods">')
    for q in d['buying']:
        b.append(f'<div class="wp-card"><h3>{esc(q["q"])}</h3><p>{esc(q["a"])}{mark(q["source_ids"])}</p></div>')
    b.append(f'</div><h2 id="law">Is it legal at home?</h2><p>{esc(d["law"]["text"])}{mark(d["law"]["source_ids"])} <a href="law-home-grow.html">Home grow law in every state</a>.</p>'
             '<p>More: <a href="cannabis-resin-crop.html">how hops and incense makers separate resin</a> · <a href="hash-myths.html">hash myths, busted</a> · <a href="learn.html#forms">product forms explained</a> · <a href="heritage.html#hash">hash traditions around the world</a> · <a href="budtender-guide.html">budtender training guide</a></p>'
             f'<p class="muted">Checked {nat.long_date(d["as_of"])}. Not legal advice.</p><h2 id="sources">Sources</h2><ol class="sources">')
    for n, sid in enumerate(order, 1):
        s = srcs[sid]
        b.append(f'<li id="psource-{n}"><a href="{esc(s["url"])}" target="_blank" rel="noopener">{esc(s["title"])}</a> · {s["kind"]} source · checked {nat.long_date(s["checked"])}</li>')
    b.append('</ol>')
    assert len(order) == len(srcs), f'weed-processing: uncited sources {set(srcs) - set(order)}'
    return nat.shell('Processing weed without chemicals: kief, dry sift, hash and rosin',
                     'What each micron screen size does, how to sort kief into grades, and every mechanical way to process cannabis: dry sift, static, dry ice, ice water, hash and rosin.',
                     ''.join(b), NAME, 'the processing page',
                     ld=[nat.breadcrumbs([('Home', ''), ('Cannabis 101', 'learn.html')], NAME, 'Processing weed')], css=CSS)

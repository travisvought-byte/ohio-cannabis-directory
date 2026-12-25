"""Cannabis is a resin crop: national/cannabis-resin-crop.html on the-reefer.com.

Owner direction, December 25, 2026: cannabis is one more resin plant. Show how incense, pine and hop
processors separate theirs and what cannabis can borrow. Canonical data: data/cannabis-resin-crop.json.
Reuses the icons and card styles of weed_processing.py.
"""
import json
from pathlib import Path

import weed_processing

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data/cannabis-resin-crop.json'
NAME = 'cannabis-resin-crop.html'

CSS = weed_processing.CSS + (
    '.rc-art{display:block;width:100%;max-width:340px;height:auto;margin:0 auto 10px;border-radius:10px}'
    '.rc-from{font-size:.85rem;font-weight:700;color:var(--soft)}'
    '.rc-warn{border-left:5px solid var(--gold);background:var(--card);padding:10px 14px}')

# Drawings carry their own background so they read the same in light and dark mode.
ART = {
    'inside': ('A tree trunk with a shallow cut in the bark. Drops of resin run out of the cut.',
               '<rect width="320" height="200" fill="#e6f0e9"/><rect x="105" y="0" width="110" height="200" fill="#7a5236"/>'
               '<path d="M125 0v200M195 0v70M195 130v70" stroke="#573821" stroke-width="4"/>'
               '<path d="M140 0v72M160 0v72M180 0v72" stroke="#e9b949" stroke-width="4" stroke-dasharray="10 7"/>'
               '<rect x="132" y="72" width="56" height="24" rx="6" fill="#d9b48f" stroke="#573821" stroke-width="3"/>'
               '<path d="M145 96c-9 16-9 28 0 28s9-12 0-28zM172 96c-13 26-13 46 0 46s13-20 0-46z" fill="#e9b949" stroke="#17231e" stroke-width="2"/>'),
    'outside': ('The surface of a flower seen up close. Round resin heads stand on short stalks above the leaf.',
                '<rect width="320" height="200" fill="#e6f0e9"/><path d="M0 150Q160 118 320 150V200H0z" fill="#2f6d50"/>'
                + ''.join(f'<path d="M{x} {y}V{y - h}" stroke="#8fbf9f" stroke-width="7"/><circle cx="{x}" cy="{y - h - 14}" r="18" fill="#e9b949" stroke="#17231e" stroke-width="2"/>'
                          for x, y, h in ((45, 146, 55), (100, 140, 70), (160, 138, 50), (220, 140, 72), (275, 146, 54))))}


def load():
    return json.loads(DATA.read_text(encoding='utf-8'))


def page(nat, landing):
    d, esc, svg = load(), nat.esc, weed_processing.svg
    srcs = {s['id']: s for s in d['sources']}
    order = []

    def mark(ids):
        out = []
        for sid in ids:
            assert sid in srcs, f'cannabis-resin-crop: unknown source {sid}'
            if sid not in order:
                order.append(sid)
            n = order.index(sid) + 1
            out.append(f'<a href="#rsource-{n}" aria-label="Source {n}">[{n}]</a>')
        return ' <span class="cites">' + ''.join(out) + '</span>'

    b = ['<p class="crumbs"><a href="index.html">Home</a> › <a href="learn.html">Cannabis 101</a> › Cannabis is a resin crop</p>',
         '<h1>Cannabis is a resin crop</h1>', nat.for_you(esc(landing['intro'])),
         f'<div class="answer"><p><strong>The short version:</strong> {esc(d["answer"])}{mark(d["answer_sources"])}</p></div>',
         '<p class="onpage"><a href="#where">Where the resin is</a> <a href="#crops">Five crops compared</a> <a href="#hops">How hops do it</a> '
         '<a href="#sticks">The sticks</a> <a href="#borrow">What to borrow</a> <a href="#law">The law</a></p>',
         '<h2 id="where">First question: where is the resin?</h2><p>That decides everything else.</p><div class="wp-methods">']
    for k in d['kinds']:
        alt, art = ART[k['art']]
        b.append(f'<div class="wp-card"><svg class="rc-art" viewBox="0 0 320 200" role="img" aria-label="{esc(alt)}">{art}</svg>'
                 f'<h3>{esc(k["title"])}</h3><p><strong>{esc(k["crops"])}</strong></p><p>{esc(k["text"])}{mark(k["source_ids"])}</p></div>')
    b.append('</div><h2 id="crops">Five resin crops, side by side</h2><div class="wp-scroll"><table><thead><tr><th scope="col">Crop</th><th scope="col">Where the resin is</th>'
             '<th scope="col">How they get it off</th><th scope="col">How they sort it</th></tr></thead><tbody>')
    for c in d['crops']:
        b.append(f'<tr><th scope="row">{esc(c["name"])}<br><span class="rc-from">{esc(c["used"])}</span></th><td>{esc(c["where"])}</td><td>{esc(c["how"])}</td><td>{esc(c["sort"])}{mark(c["source_ids"])}</td></tr>')
    h, t, w = d['hops'], d['drum'], d['why']
    b.append(f'</tbody></table></div><h2 id="hops">{esc(h["title"])}</h2><p>{esc(h["text"])}{mark(h["source_ids"])}</p><ol class="wp-steps">')
    for s in h['steps']:
        b.append(f'<li class="wp-card"><span class="mi">{svg(s["icon"])}</span><h3>{esc(s["title"])}</h3><p>{esc(s["text"])}{mark(s["source_ids"])}</p></li>')
    b.append(f'</ol><p class="rc-warn">{esc(h["warn"])}</p>'
             f'<section class="wp-take" aria-labelledby="sticks"><h2 id="sticks">{esc(t["title"])}</h2><p>{esc(t["text"])}</p><p class="muted">{esc(t["label"])}</p></section>'
             f'<h2 id="borrow">{esc(d["borrow"]["title"])}</h2><div class="wp-methods">')
    for i in d['borrow']['items']:
        b.append(f'<div class="wp-card"><span class="mi">{svg(i["icon"])}</span><p class="rc-from">{esc(i["from"])}</p><h3>{esc(i["title"])}</h3><p>{esc(i["text"])}{mark(i["source_ids"])}</p></div>')
    f = d['differs']
    b.append(f'</div><h2 id="limits">{esc(f["title"])}</h2><p>{esc(f["text"])} <a href="weed-processing.html#screens">{esc(f["link"])}</a>.</p>'
             f'<section class="wp-take" aria-labelledby="why"><h2 id="why">{esc(w["title"])}</h2><p>{esc(w["text"])}</p><p class="muted">{esc(w["label"])}</p></section>'
             f'<h2 id="law">Is it legal at home?</h2><p>{esc(d["law"]["text"])}{mark(d["law"]["source_ids"])} <a href="law-home-grow.html">Home grow law in every state</a>.</p>'
             '<p>More: <a href="weed-processing.html">every mechanical method and screen size</a> · <a href="hash-myths.html">hash myths, busted</a> · <a href="heritage.html#hash">hash traditions around the world</a></p>'
             f'<p class="muted">Checked {nat.long_date(d["as_of"])}. Not legal advice.</p><h2 id="sources">Sources</h2><ol class="sources">')
    for n, sid in enumerate(order, 1):
        s = srcs[sid]
        b.append(f'<li id="rsource-{n}"><a href="{esc(s["url"])}" target="_blank" rel="noopener">{esc(s["title"])}</a> · {s["kind"]} source · checked {nat.long_date(s["checked"])}</li>')
    b.append('</ol>')
    assert len(order) == len(srcs), f'cannabis-resin-crop: uncited sources {set(srcs) - set(order)}'
    return nat.shell('Cannabis is a resin crop: how hops and incense makers do it',
                     'Hops, frankincense, pine and rockrose all have resin worth collecting. How each one is separated and sorted, and what hash makers can borrow from them.',
                     ''.join(b), NAME, 'the resin crop page',
                     ld=[nat.breadcrumbs([('Home', ''), ('Cannabis 101', 'learn.html')], NAME, 'Cannabis is a resin crop')], css=CSS)

"""Non-intoxicating hemp and cannabinoids: national/hemp-science.html on the-reefer.com.

Owner direction, December 8, 2026: "make sure that we have a significant coverage of non-intoxicating hemp or
non-intoxicating cannabis research and education", including raw (non-decarboxylated) cannabinoids and other
non-psychoactive cannabinoids, with the hemp and marijuana line drawn the way the law and the industry draw it.

Canonical data: data/hemp-science.json.
  cannabinoids, decarboxylation, line, research_rules   plain-language science and law, each item citing sources
  positions        what each industry group says about the federal hemp redefinition, in its own published words
  programs         university, extension, state, federal, standards and nonprofit research and education programs,
                   each from its own official page with the date it was read
  attempts         pages that could not be read (blocked or failed): recorded, never counted as a review
Built through build_national.pages(), so it shares the national page shell (navigation, footer and visit counter).
Every state page's hemp section links to its own state's programs here.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data/hemp-science.json'
NAME = 'hemp-science.html'
TITLE = 'Hemp science and research'

# Intoxication, as a symbol and words beside its color, so no badge rests on color alone.
HIGH = {
    'no': ('✓', 'Not intoxicating'),
    'no-raw-but-yes-when-heated': ('!', 'Not intoxicating raw; becomes THC when heated'),
    'mild-or-unclear': ('~', 'Mixed or limited evidence'),
    'yes': ('✕', 'Intoxicating'),
}
HIGH_CLASS = {'no': 'ok', 'no-raw-but-yes-when-heated': 'check', 'mild-or-unclear': 'check', 'yes': 'out'}

TYPES = {
    'university-research': ('University research', 'book'),
    'research-center': ('Research center', 'chart'),
    'extension': ('Extension and grower education', 'sprout'),
    'course': ('Courses, certificates and degrees', 'form'),
    'state-agency': ('State agency', 'capitol'),
    'federal': ('Federal agency', 'shield'),
    'standards': ('Standards and testing methods', 'check'),
    'nonprofit': ('Nonprofit or trade group', 'people'),
    'tribal': ('Tribal program', 'globe'),
}
FOCUS = {
    'fiber': 'Fiber', 'grain': 'Grain', 'seed': 'Seed', 'breeding': 'Breeding', 'variety-trials': 'Variety trials',
    'production': 'Growing', 'cbd': 'CBD', 'minor-cannabinoids': 'CBG and other minor cannabinoids',
    'raw-cannabinoids': 'Raw (acid) cannabinoids', 'chemistry': 'Chemistry', 'testing': 'Testing', 'medical-research': 'Medical research',
    'policy': 'Policy', 'workforce': 'Jobs and training', 'processing': 'Processing', 'food-feed': 'Food and animal feed',
    'building-materials': 'Building materials', 'environment': 'Environment',
}
STATUS = {'active': 'Active', 'unclear': 'Not confirmed current', 'ended': 'Ended'}
SEGMENTS = {  # who a group mainly speaks for, in the group's own description
    'cannabinoid-products': 'CBD and hemp cannabinoid product makers',
    'cannabis-and-hemp': 'Cannabis and hemp businesses',
    'licensed-cannabis': 'State-licensed cannabis businesses',
    'farmers': 'Hemp farmers',
    'state-agriculture': 'State agriculture departments',
    'patients': 'Patients and families using CBD',
    'public-health': 'Public health and prevention groups',
    'drug-policy': 'Drug policy reform',
    'fiber-grain': 'Fiber, grain and industrial hemp',
}

CSS = ('.hsci-flow{list-style:none;padding:0;margin:14px 0;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;counter-reset:f}'
       '.hsci-flow li{position:relative;background:var(--card);border:1px solid var(--line);border-top:5px solid var(--green2);border-radius:14px;padding:12px 14px}'
       '.hsci-flow li strong{display:block;font-size:1.05rem}.hsci-flow li p{margin:.3em 0 0;font-size:.95rem}'
       '.hsci-flow li.heat{border-top-color:#b8860b}'
       '.hsci-flow li:not(:last-child)::after{content:"\\2192";position:absolute;right:-12px;top:40%;font-weight:800;color:var(--green2)}'
       '.hsci-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,310px),1fr));gap:12px;margin:12px 0}'
       '.hsci-card{background:var(--card);border:1px solid var(--line);border-left:6px solid var(--line);border-radius:14px;padding:14px 16px}'
       '.hsci-card.ok{border-left-color:#2e7d4f}.hsci-card.check{border-left-color:#b8860b}.hsci-card.out{border-left-color:#a90000}'
       '.hsci-card h3{margin:.1em 0 .3em}.hsci-card p{margin:.35em 0}.hsci-card .abbr{font-weight:800;color:var(--green2)}'
       '.hbadge{display:inline-flex;align-items:center;gap:6px;font-weight:800;font-size:.85rem;border-radius:999px;padding:2px 10px;border:1px solid}'
       '.hbadge.ok{background:#e7f3eb;border-color:#2e7d4f;color:#1d5a37}.hbadge.check{background:#fff4dc;border-color:#b8860b;color:#664a00}'
       '.hbadge.out{background:#fbeaea;border-color:#a90000;color:#7a0000}'
       '.hline2{list-style:none;padding:0;margin:14px 0;border-left:4px solid var(--gold)}.hline2 li{position:relative;padding:4px 0 12px 22px}'
       '.hline2 li::before{content:"";position:absolute;left:-9px;top:10px;width:14px;height:14px;border-radius:50%;background:var(--gold);border:2px solid var(--bg)}'
       '.hline2 h3{margin:.1em 0}'
       '.hpos{width:100%;border-collapse:collapse}.hpos th,.hpos td{text-align:left;vertical-align:top;padding:8px;border-bottom:1px solid var(--line);font-size:.95rem}'
       '.hsci-tools{display:flex;flex-wrap:wrap;gap:10px 18px;align-items:end;margin:10px 0}.hsci-tools label{display:block;font-weight:700}'
       '.hsci-tools select,.hsci-tools input{min-height:44px;font-size:1rem;padding:4px 8px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--ink)}'
       '.hstate{margin:18px 0}.hstate>h3{display:flex;align-items:center;gap:8px;border-bottom:2px solid var(--line);padding-bottom:4px}'
       '.hprog{list-style:none;padding:0;margin:8px 0;display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,330px),1fr));gap:12px}'
       '.hprog li{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px}'
       '.hprog h4{margin:.1em 0 .2em;font-size:1.05rem}.hprog p{margin:.3em 0}.hprog .kind{display:flex;align-items:center;gap:6px;font-size:.85rem;font-weight:700;color:var(--green2)}'
       '.hprog .kind svg{width:18px;height:18px}.hchips{display:flex;flex-wrap:wrap;gap:4px;list-style:none;padding:0;margin:6px 0}'
       '.hchips li{font-size:.8rem;border:1px solid var(--line);border-radius:999px;padding:1px 8px;background:var(--bg)}'
       '.hprog .meta{font-size:.88rem;color:var(--soft)}.hstat{font-size:.8rem;font-weight:700;border-radius:6px;padding:1px 6px;border:1px solid var(--line)}'
       '.hstates2{columns:5 130px;list-style:none;padding:0;margin:8px 0}.hstates2 li{break-inside:avoid}.hstates2 a{display:inline-flex;min-height:36px;align-items:center}'
       '@media(max-width:900px){.hsci-flow{grid-template-columns:repeat(2,minmax(0,1fr))}.hsci-flow li::after{display:none}}'
       '@media(max-width:620px){.hsci-flow{grid-template-columns:1fr}}'
       '@media (prefers-color-scheme:dark){.hsci-card .abbr,.hprog .kind{color:#a8dfbd}.hbadge.ok{background:rgba(46,125,79,.25);color:#a3e2bb}'
       '.hbadge.check{background:rgba(184,134,11,.22);color:#f1d48a}.hbadge.out{background:rgba(169,0,0,.25);color:#f3b0a6;border-color:#d0645a}}')

SCRIPT = ('<script>(function(){var r=document.getElementById("hsci-programs");if(!r)return;'
          'var st=document.getElementById("hp-state"),ty=document.getElementById("hp-type"),fo=document.getElementById("hp-focus"),'
          'q=document.getElementById("hp-search"),c=document.getElementById("hp-count"),items=r.querySelectorAll("li[data-prog]"),n=items.length;'
          'function apply(){var s=st.value,t=ty.value,f=fo.value,w=q.value.trim().toLowerCase(),k=0;'
          'Array.prototype.forEach.call(items,function(li){var h=(s&&li.getAttribute("data-state")!==s)||(t&&li.getAttribute("data-type")!==t)'
          '||(f&&(" "+li.getAttribute("data-focus")+" ").indexOf(" "+f+" ")<0)||(w&&li.textContent.toLowerCase().indexOf(w)<0);li.hidden=h;if(!h)k++});'
          'r.querySelectorAll("section.hstate").forEach(function(g){g.hidden=!g.querySelector("li[data-prog]:not([hidden])")});'
          'c.textContent="Showing "+k+" of "+n+" programs"}'
          '[st,ty,fo].forEach(function(e){e.addEventListener("change",apply)});q.addEventListener("input",apply);'
          'var m=location.hash.match(/^#hp-([a-z]{2})$/);if(m&&st.querySelector("option[value="+m[1].toUpperCase()+"]")){st.value=m[1].toUpperCase()}apply()})();</script>')


def as_printed(nat, value):
    """A page date as printed: ISO dates read as words, anything else as the source gave it."""
    return nat.long_date(value) if re.fullmatch(r'\d{4}-\d{2}-\d{2}', value or '') else value


def load():
    return json.loads(DATA.read_text(encoding='utf-8'))


def live(d):
    """Programs shown as current: everything but those whose own page says they ended."""
    return [p for p in d['programs'] if p['status'] != 'ended']


def by_state(d):
    out = {}
    for p in live(d):
        out.setdefault(p['state'], []).append(p)
    return out


def anchor(code):
    return f'hp-{code.lower()}'


def state_line(nat, code, place):
    """One line in a state's hemp section linking its research and education programs (or the national list)."""
    n = len(by_state(load()).get(code, []))
    if n:
        words = f'{n} hemp research and education program{"s" if n != 1 else ""} in {place}'
        return f'<p><a href="{NAME}#{anchor(code)}">{nat.esc(words)}</a>, with non-intoxicating cannabinoids explained.</p>'
    return (f'<p><a href="{NAME}#programs">Hemp research and education programs nationwide</a>, with non-intoxicating cannabinoids explained. '
            f'None listed for {nat.esc(place)} yet.</p>')


def page(nat, landing, perm):
    d = load()
    esc = nat.esc
    srcs = {s['id']: s for s in d['sources']}
    order = []

    def mark(ids):
        out = []
        for sid in ids:
            assert sid in srcs, f'hemp science: unknown source {sid}'
            if sid not in order:
                order.append(sid)
            n = order.index(sid) + 1
            out.append(f'<a href="#ssrc-{n}" aria-label="Source {n}">[{n}]</a>')
        return ' <span class="cites">' + ''.join(out) + '</span>' if out else ''

    names = dict(perm['jurisdictions'])
    names['US'] = 'National'
    groups = by_state(d)
    codes = sorted(groups, key=lambda c: (c != 'OH', c != 'US', names.get(c, c)))
    progs = live(d)
    n_states = len([c for c in groups if c != 'US'])

    body = ['<p class="crumbs"><a href="index.html">Home</a> › <a href="learn.html">Cannabis 101</a> › Hemp science and research</p>',
            '<h1>Non-intoxicating hemp and cannabinoids: the science, the law and who is researching it</h1>',
            nat.for_you(esc(landing['intro'])),
            f'<p class="answer"><strong>Short answer:</strong> {esc(d["short_answer"]["text"])}{mark(d["short_answer"]["source_ids"])}</p>',
            '<nav class="onpage" aria-label="On this page"><a href="#raw">Raw or heated</a><a href="#cannabinoids">The cannabinoids</a>'
            '<a href="#line">Where the law draws the line</a><a href="#industry">How the industry divides</a>'
            '<a href="#research-rules">Research rules</a><a href="#programs">Research and education programs</a><a href="#sources">Sources</a></nav>',
            nat.stat_tiles([('leaf', str(len(d['cannabinoids'])), 'cannabinoids explained'),
                            ('book', str(len(progs)), 'research and education programs'),
                            ('pin', str(n_states), 'states with a program listed'),
                            ('calendar', nat.long_date(d['as_of']), 'last checked')], 'This page in numbers')]

    # Raw or heated: a four-step picture, then the plain-language items.
    body.append(nat.icon_heading(2, 'raw', 'Raw or heated: why it matters', 'leaf'))
    body.append('<ol class="hsci-flow" aria-label="How the plant makes cannabinoids and what heat does">' + ''.join(
        f'<li class="{esc(f.get("kind", ""))}"><strong>{esc(f["title"])}</strong><p>{esc(f["text"])}{mark(f["source_ids"])}</p></li>'
        for f in d['flow']) + '</ol>')
    body.append('<div class="hsci-grid">' + ''.join(
        f'<div class="hsci-card" id="raw-{esc(it["id"])}"><h3>{esc(it["title"])}</h3><p>{esc(it["text"])}{mark(it["source_ids"])}</p></div>'
        for it in d['decarboxylation']) + '</div>')

    # The cannabinoids, each with an intoxication badge (symbol and words).
    body.append(nat.icon_heading(2, 'cannabinoids', 'The cannabinoids, one by one', 'pill'))
    body.append('<p>What each one is, whether it gets you high, what has actually been studied and what to watch for. '
                'Research levels are stated plainly: much of the work is still in cells and animals.</p>')
    key = ''.join(f'<li><span class="hbadge {HIGH_CLASS[k]}"><span aria-hidden="true">{sym}</span> {esc(words)}</span></li>' for k, (sym, words) in HIGH.items())
    body.append(f'<ul class="hchips" aria-label="What the badges mean">{key}</ul><div class="hsci-grid">')
    for c in d['cannabinoids']:
        sym, words = HIGH[c['intoxicating']]
        cls = HIGH_CLASS[c['intoxicating']]
        parts = [f'<article class="hsci-card {cls}" id="c-{esc(c["id"])}"><h3>{esc(c["name"])} <span class="abbr">({esc(c["abbr"])})</span></h3>',
                 f'<p><span class="hbadge {cls}"><span aria-hidden="true">{sym}</span> {esc(words)}</span></p>',
                 f'<p>{esc(c["text"])}</p>']
        if c.get('made_from'):
            parts.append(f'<p><strong>Made from:</strong> {esc(c["made_from"])}</p>')
        if c.get('research'):
            parts.append(f'<p><strong>Research:</strong> {esc(c["research"])}</p>')
        if c.get('cautions'):
            parts.append(f'<p><strong>Watch for:</strong> {esc(c["cautions"])}</p>')
        parts.append(f'<p class="muted">Sources{mark(c["source_ids"])}</p></article>')
        body.append(''.join(parts))
    body.append('</div>')

    # Where the law draws the line, as a timeline.
    body.append(nat.icon_heading(2, 'line', 'Where the law draws the line between hemp and marijuana', 'scale'))
    body.append('<p>Hemp and marijuana are the same plant, <i>Cannabis sativa</i> L. The difference is a legal line, and it has moved. '
                f'For what the newest federal change means for products you buy, see <a href="hemp.html">federal hemp rules</a>.</p><ol class="hline2">')
    for it in d['line']:
        when = f'<strong>{esc(it["when"])}</strong> ' if it.get('when') else ''
        body.append(f'<li id="line-{esc(it["id"])}">{when}<h3>{esc(it["title"])}</h3><p>{esc(it["text"])}{mark(it["source_ids"])}</p></li>')
    body.append('</ol>')

    # How the industry divides: each group in its own published words, side by side.
    body.append(nat.icon_heading(2, 'industry', 'How the hemp industry divides', 'people'))
    body.append(f'<p>{esc(d["industry_lead"]["text"])}{mark(d["industry_lead"]["source_ids"])} Each row says what the group itself publishes, with the date we read it. '
                'Listed side by side, not ranked: you decide.</p>')
    body.append('<div class="scroll" role="region" aria-label="Industry groups and their published positions" tabindex="0"><table class="hpos">'
                '<caption class="muted">What each group says on its own website about the federal hemp redefinition</caption>'
                '<thead><tr><th scope="col">Group</th><th scope="col">Speaks mainly for</th><th scope="col">What it says</th><th scope="col">Source</th></tr></thead><tbody>')
    for p in d['positions']:
        body.append(f'<tr><th scope="row">{esc(p["group"])}</th><td>{esc(SEGMENTS[p["segment"]])}</td><td>{esc(p["position"])}</td>'
                    f'<td><a href="{esc(p["url"])}" target="_blank" rel="noopener">{esc(p["source_title"])}</a>'
                    + (f' ({esc(as_printed(nat, p["page_date"]))})' if p.get('page_date') else '')
                    + f'<br><span class="muted">Read {esc(nat.long_date(p["checked"]))}</span></td></tr>')
    body.append('</tbody></table></div>')
    if d.get('industry_unread'):
        body.append(f'<p class="muted">{esc(d["industry_unread"])}</p>')

    # Research rules.
    body.append(nat.icon_heading(2, 'research-rules', 'How cannabinoid research works in the U.S.', 'gavel') + '<div class="hsci-grid">')
    for it in d['research_rules']:
        body.append(f'<div class="hsci-card" id="rr-{esc(it["id"])}"><h3>{esc(it["title"])}</h3><p>{esc(it["text"])}{mark(it["source_ids"])}</p></div>')
    body.append('</div>')

    # Programs, grouped by state (Ohio first, then national), filterable.
    tally_type, tally_focus = {}, {}
    for p in progs:
        tally_type[p['type']] = tally_type.get(p['type'], 0) + 1
        for f in p['focus']:
            tally_focus[f] = tally_focus.get(f, 0) + 1
    body.append(nat.icon_heading(2, 'programs', 'Research and education programs', 'book'))
    body.append(f'<p>{len(progs)} programs at universities, extension services, state and federal agencies, standards bodies and nonprofits, '
                'each read on its own official page. Ohio, the Heart of America, comes first, then national programs, then every other state. '
                'Programs that sell products are not listed. Nobody paid to be here.</p>')
    jump = ''.join(f'<li><a href="#{anchor(c)}">{esc(names.get(c, c))}</a> ({len(groups[c])})</li>' for c in codes)
    body.append(f'<ul class="hstates2" aria-label="Jump to a state">{jump}</ul>')
    st_opts = ''.join(f'<option value="{esc(c)}">{esc(names.get(c, c))} ({len(groups[c])})</option>' for c in codes)
    ty_opts = ''.join(f'<option value="{esc(t)}">{esc(TYPES[t][0])} ({tally_type[t]})</option>' for t in TYPES if t in tally_type)
    fo_opts = ''.join(f'<option value="{esc(f)}">{esc(FOCUS[f])} ({tally_focus[f]})</option>' for f in FOCUS if f in tally_focus)
    body.append('<div class="hsci-tools">'
                f'<div><label for="hp-state">State</label><select id="hp-state"><option value="">All states</option>{st_opts}</select></div>'
                f'<div><label for="hp-type">Kind of program</label><select id="hp-type"><option value="">All kinds</option>{ty_opts}</select></div>'
                f'<div><label for="hp-focus">Topic</label><select id="hp-focus"><option value="">All topics</option>{fo_opts}</select></div>'
                '<div><label for="hp-search">Search</label><input id="hp-search" type="search" autocomplete="off"></div></div>'
                f'<p id="hp-count" class="muted" aria-live="polite">Showing {len(progs)} of {len(progs)} programs</p><div id="hsci-programs">')
    for code in codes:
        place = names.get(code, code)
        body.append(f'<section class="hstate" id="{anchor(code)}" aria-labelledby="{anchor(code)}-h">'
                    f'<h3 id="{anchor(code)}-h">{esc(place)}</h3><ul class="hprog">')
        for p in sorted(groups[code], key=lambda p: (list(TYPES).index(p['type']), p['org'], p['name'])):
            label, ic = TYPES[p['type']]
            where = ', '.join(x for x in (p.get('address'), p.get('city'), (code if code != 'US' else '') + (' ' + p['zip'] if p.get('zip') else '')) if x and x.strip())
            if not (p.get('address') or p.get('city')):
                where = ''
            item = [f'<li data-prog id="p-{esc(p["id"])}" data-state="{esc(code)}" data-type="{esc(p["type"])}" data-focus="{esc(" ".join(p["focus"]))}">',
                    f'<p class="kind">{nat.icon(ic)}{esc(label)}</p>',
                    f'<h4><a href="{esc(p["url"])}" target="_blank" rel="noopener">{esc(p["name"])}</a></h4>']
            if p['org'] and p['org'] not in p['name']:
                item.append(f'<p class="meta">{esc(p["org"])}</p>')
            item.append(f'<p>{esc(p["summary"])}</p>')
            if p.get('offers'):
                item.append('<p><strong>Offers:</strong> ' + esc('; '.join(p['offers'])) + '</p>')
            item.append('<ul class="hchips" aria-label="Topics">' + ''.join(f'<li>{esc(FOCUS[f])}</li>' for f in p['focus']) + '</ul>')
            contact = [esc(where)] if where else []
            if p.get('phone'):
                contact.append(f'<a href="tel:{esc("".join(ch for ch in p["phone"] if ch.isdigit() or ch == "+"))}">{esc(p["phone"])}</a>')
            if p.get('email'):
                contact.append(f'<a href="mailto:{esc(p["email"])}">{esc(p["email"])}</a>')
            if contact:
                item.append('<p class="meta">' + ' · '.join(contact) + '</p>')
            status = f'<span class="hstat">{esc(STATUS[p["status"]])}</span> '
            dated = f' · page dated {esc(as_printed(nat, p["page_date"]))}' if p.get('page_date') else ''
            ein = f' · EIN {esc(p["ein"])}' if p.get('ein') else ''
            item.append(f'<p class="meta">{status}Source: <a href="{esc(p["url"])}" target="_blank" rel="noopener">{esc(p["publisher"])}</a>'
                        f'{dated}{ein} · read {esc(nat.long_date(p["checked"]))}</p></li>')
            body.append(''.join(item))
        body.append('</ul></section>')
    body.append('</div>' + SCRIPT)

    ended = [p for p in d['programs'] if p['status'] == 'ended']
    if ended:
        body.append('<h3 id="ended">Programs that have ended</h3><p class="muted">Kept for the record. Each one’s own page says it has ended.</p><ul>' + ''.join(
            f'<li><a href="{esc(p["url"])}" target="_blank" rel="noopener">{esc(p["name"])}</a>, {esc(p["org"])} ({esc(names.get(p["state"], p["state"]))})'
            + (f', page dated {esc(as_printed(nat, p["page_date"]))}' if p.get('page_date') else '') + f'. Read {esc(nat.long_date(p["checked"]))}.</li>'
            for p in sorted(ended, key=lambda p: (p['state'], p['name']))) + '</ul>')
    if d.get('attempts'):
        body.append(f'<p class="muted">{len(d["attempts"])} more official pages could not be read when we checked (blocked or not loading). '
                    'They are not listed until they can be read; we do not work around a block.</p>')

    body.append('<p>More: <a href="hemp.html">federal hemp rules</a> · <a href="hemp.html#state-rules">hemp THC rules in each state</a> · '
                '<a href="learn.html">Cannabis 101</a> · <a href="cannabis-licenses.html">licensed businesses</a> · '
                '<a href="https://ohioweed.org/knowledge.html">Ohio’s hemp rules</a></p>')
    body.append(f'<p class="muted">Checked {esc(nat.long_date(d["as_of"]))}. Education, not medical or legal advice: talk with a doctor or pharmacist '
                'before using a cannabinoid with other medicines. Corrections: <a href="mailto:travis@vethomeguard.org">travis@vethomeguard.org</a>.</p>')
    kinds = {'primary': 'primary source', 'government': 'government source', 'crs': 'Congressional Research Service', 'peer-reviewed': 'peer-reviewed study'}
    body.append('<h2 id="sources">Sources</h2><ol class="sources">' + ''.join(
        f'<li id="ssrc-{n}"><a href="{esc(srcs[sid]["url"])}" target="_blank" rel="noopener">{esc(srcs[sid]["title"])}</a> · '
        f'{esc(srcs[sid]["publisher"])} · {esc(kinds[srcs[sid]["kind"]])}'
        + (f' · {esc(srcs[sid]["date"])}' if srcs[sid].get('date') else '')
        + f' · checked {esc(nat.long_date(srcs[sid]["checked"]))}</li>' for n, sid in enumerate(order, 1)) + '</ol>')
    return nat.shell('Non-intoxicating hemp and cannabinoids: CBD, CBG, raw THCA and who researches them',
                     'CBD, CBG, CBC, CBDV and raw acid cannabinoids such as CBDA and THCA explained, where the law draws the hemp line, '
                     f'and {len(progs)} hemp research and education programs by state, each from its official source.',
                     ''.join(body), NAME, 'the hemp science and research page',
                     ld=[nat.breadcrumbs([('Home', ''), ('Cannabis 101', 'learn.html')], NAME, TITLE)], css=CSS)

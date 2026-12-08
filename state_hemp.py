"""State hemp THC rules: a section on every state page and a sortable, filterable table on national/hemp.html.

Owner direction, November 30, 2026: the federal hemp page (hemp_federal.py) explains the December 11, 2026 change, but
each state's own rules for hemp-derived THC products (delta-8, hemp delta-9 edibles and drinks, THCA flower) were
missing. Canonical data: data/state-hemp.json, official sources only (state statutes, agency pages, attorney general
opinions), each row with the date it was checked. A state that could not be confirmed is marked "not-confirmed" with a
blank summary, and the page says so plainly instead of guessing.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data/state-hemp.json'
ORDER = ['banned', 'restricted', 'unregulated', 'not-confirmed']  # sort order of the status column

# Pills reuse the federal page's verdict colors (out / check / ok) so a visitor learns one set; "nc" is new and grey.
PILL_CSS = ('.hpill{display:inline-flex;align-items:center;gap:6px;font-weight:800;font-size:.85rem;border-radius:999px;padding:2px 10px;border:1px solid;white-space:nowrap}'
            '.hpill.out{background:#fbeaea;border-color:#a90000;color:#7a0000}.hpill.check{background:#fff4dc;border-color:#b8860b;color:#664a00}'
            '.hpill.ok{background:#e7f3eb;border-color:#2e7d4f;color:#1d5a37}.hpill.nc{background:#f0f0f0;border-color:#6b6b6b;color:#333}'
            '.hpill.shop{background:var(--card);border-color:var(--line);color:var(--ink);font-weight:700}'
            '@media (prefers-color-scheme:dark){.hpill.out{background:rgba(169,0,0,.25);color:#f3b0a6;border-color:#d0645a}'
            '.hpill.check{background:rgba(184,134,11,.22);color:#f1d48a}.hpill.ok{background:rgba(46,125,79,.25);color:#a3e2bb}'
            '.hpill.nc{background:rgba(255,255,255,.08);color:#ddd;border-color:#999}}'
            '@media (forced-colors:active){.hpill{border-color:CanvasText}}')

STATE_CSS = PILL_CSS + (
    '.shemp{background:var(--card);border:1px solid var(--line);border-left:6px solid var(--green2);border-radius:14px;padding:12px 16px;margin:14px 0}'
    '.shemp h3{margin:.1em 0 .4em}.shemp .pills{display:flex;flex-wrap:wrap;gap:8px;margin:.3em 0}'
    '.hfacts{display:grid;grid-template-columns:max-content 1fr;gap:4px 14px;margin:.6em 0}.hfacts dt{font-weight:700}.hfacts dd{margin:0}'
    '.hfed{background:var(--note);border-radius:10px;padding:8px 12px;margin:.6em 0 .2em}'
    '@media(max-width:520px){.hfacts{grid-template-columns:1fr}.hfacts dd{margin-bottom:6px}}'
    '@media (prefers-color-scheme:dark){.hfed{color:var(--ink)}}')

TABLE_CSS = PILL_CSS + (
    '.hs-tally{list-style:none;padding:0;margin:10px 0;display:flex;flex-wrap:wrap;gap:8px 16px}'
    '.hs-tools{display:flex;flex-wrap:wrap;gap:10px 18px;align-items:end;margin:10px 0}.hs-tools label{display:block;font-weight:700}'
    '.hs-tools select,.hs-tools input{min-height:44px;font-size:1rem;padding:4px 8px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--ink)}'
    '#hs-table th button{all:unset;cursor:pointer;font-weight:800;display:inline-flex;align-items:center;gap:6px;min-height:44px}'
    '#hs-table th button:focus-visible{outline:3px solid var(--link);outline-offset:2px}'
    '#hs-table th button .arrow::after{content:"\\2195";opacity:.55}'
    '#hs-table th[aria-sort=ascending] button .arrow::after{content:"\\2191";opacity:1}#hs-table th[aria-sort=descending] button .arrow::after{content:"\\2193";opacity:1}'
    '#hs-table td,#hs-table th{font-size:.92rem}#hs-table tbody th{white-space:nowrap}#hs-table .law{min-width:14em}#hs-table .sum{min-width:20em}'
    '#hs-table .src{display:block;margin-top:4px}')


def load():
    return json.loads(DATA.read_text(encoding='utf-8'))


def pill(nat, data, status):
    s = data['statuses'][status]
    return (f'<span class="hpill {nat.esc(s["tone"])}" data-hemp-status="{nat.esc(status)}">'
            f'<span aria-hidden="true">{nat.esc(s["symbol"])}</span> {nat.esc(s["label"])}</span>')


def age_text(row):
    if row['min_age']:
        return f'{row["min_age"]} and older'
    if row['status'] == 'not-confirmed':
        return 'Not confirmed'
    if row['dispensary_only']:
        return 'Same as marijuana'
    return 'Not set in the sources checked'


def source_links(nat, row):
    return ' · '.join(f'<a href="{nat.esc(s["url"])}" target="_blank" rel="noopener">{nat.esc(s["title"])}</a> ({nat.esc(s["publisher"])})'
                      for s in row['sources'])


def federal_line(nat, data, place):
    return (f'<p class="hfed"><strong>Federal change:</strong> {nat.esc(data["federal_note"])} That may override rules in {nat.esc(place)} '
            f'that allowed stronger products. <a href="hemp.html">What the federal change means</a>.</p>')


def state_section(nat, code, name):
    """The hemp THC section inside a state's law section: an h3, the status, a plain summary, its sources and the federal note."""
    data = load()
    row = data['states'][code]
    esc = nat.esc
    place = 'the District of Columbia' if code == 'DC' else name
    out = [f'<section class="shemp" id="hemp-rules" aria-labelledby="hemp-rules-h" data-state-hemp="{esc(code)}">',
           f'<h3 id="hemp-rules-h">Hemp THC products in {esc(place)}</h3>',
           '<p class="muted">Delta-8, hemp delta-9 gummies and drinks, THCA flower and similar products sold as hemp.</p>',
           '<p class="pills">' + pill(nat, data, row['status'])
           + (' <span class="hpill shop">Licensed cannabis stores only</span>' if row['dispensary_only'] else '') + '</p>']
    if row['status'] == 'not-confirmed':
        out.append(f'<p>We have not yet confirmed {esc(place)}’s rules for hemp-derived THC products from an official source. '
                   'This does not mean these products are legal or illegal here. Check with the state agency before buying or selling.</p>')
    else:
        facts = [('Minimum age', esc(age_text(row))), ('Law or rule', esc(row['law']))]
        if row['agency']:
            agency = (f'<a href="{esc(row["agency_url"])}" target="_blank" rel="noopener">{esc(row["agency"])}</a>'
                      if row['agency_url'] else esc(row['agency']))
            facts.append(('Agency', agency))
        out.append(f'<p>{esc(row["summary"])}</p><dl class="hfacts">'
                   + ''.join(f'<dt>{k}</dt><dd>{v}</dd>' for k, v in facts) + '</dl>'
                   f'<p class="muted">Sources: {source_links(nat, row)} · checked {esc(nat.long_date(row["checked"]))}. '
                   'A plain-language summary, not legal advice: check with the state agency before buying or selling.</p>')
    out.append(federal_line(nat, data, place))
    import hemp_science  # the state's hemp research and education programs (owner direction, December 8, 2026)
    out.append(hemp_science.state_line(nat, code, place))
    out.append('<p><a href="hemp.html#state-rules">Compare hemp THC rules in every state</a></p></section>')
    return ''.join(out)


SCRIPT = ('<script>(function(){var t=document.getElementById("hs-table");if(!t)return;var b=t.tBodies[0],f=document.getElementById("hs-filter"),'
          'q=document.getElementById("hs-search"),c=document.getElementById("hs-count"),n=b.rows.length;'
          'function apply(){var s=f.value,w=q.value.trim().toLowerCase(),k=0;Array.prototype.forEach.call(b.rows,function(r){'
          'var h=(s&&r.getAttribute("data-status")!==s)||(w&&r.getAttribute("data-name").indexOf(w)<0);r.hidden=h;if(!h)k++});'
          'c.textContent="Showing "+k+" of "+n+" states and DC"}'
          'f.addEventListener("change",apply);q.addEventListener("input",apply);'
          't.querySelectorAll("thead button").forEach(function(btn){btn.addEventListener("click",function(){var th=btn.parentNode,'
          'i=+btn.getAttribute("data-col"),d=th.getAttribute("aria-sort")==="ascending"?-1:1;'
          't.querySelectorAll("thead th").forEach(function(x){x.removeAttribute("aria-sort")});th.setAttribute("aria-sort",d>0?"ascending":"descending");'
          'var rows=Array.prototype.slice.call(b.rows);rows.sort(function(x,y){var a=x.cells[i].getAttribute("data-sort"),z=y.cells[i].getAttribute("data-sort");'
          'return (a<z?-1:a>z?1:0)*d||x.getAttribute("data-name").localeCompare(y.getAttribute("data-name"))});'
          'rows.forEach(function(r){b.appendChild(r)})})});apply()})();</script>')


def table(nat, perm):
    """The every-state table on the federal hemp page: sortable by state, status and age, filterable by status and name."""
    data = load()
    esc = nat.esc
    names = perm['jurisdictions']
    tally = {s: sum(1 for r in data['states'].values() if r['status'] == s) for s in ORDER}
    total = len(names)
    rows = []
    for code in sorted(names, key=lambda c: names[c]):
        r = data['states'][code]
        page = nat.slug(names[code]) + '.html'
        status_cell = pill(nat, data, r['status']) + (' <span class="hpill shop">Licensed cannabis stores only</span>' if r['dispensary_only'] else '')
        if r['status'] == 'not-confirmed':
            summary, law = '<span class="muted">Not yet confirmed from an official source.</span>', ''
        else:
            summary = esc(r['summary'])
            law = (esc(r['law']) + ''.join(f'<a class="src" href="{esc(s["url"])}" target="_blank" rel="noopener">{esc(s["title"])}</a>' for s in r['sources']))
        age_sort = f'{r["min_age"]:03d}' if r['min_age'] else ('900' if r['status'] != 'not-confirmed' else '999')
        rows.append(f'<tr data-status="{esc(r["status"])}" data-name="{esc(names[code].lower())}">'
                    f'<th scope="row" data-sort="{esc(names[code])}"><a href="{esc(page)}#hemp-rules">{esc(names[code])}</a></th>'
                    f'<td data-sort="{ORDER.index(r["status"])}">{status_cell}</td>'
                    f'<td data-sort="{age_sort}">{esc(age_text(r))}</td>'
                    f'<td class="sum">{summary}</td><td class="law">{law}</td>'
                    f'<td data-sort="{esc(r["checked"] or "")}">{esc(nat.long_date(r["checked"])) if r["checked"] else "—"}</td></tr>')
    options = ''.join(f'<option value="{esc(s)}">{esc(data["statuses"][s]["label"])} ({tally[s]})</option>' for s in ORDER)
    key = ''.join(f'<li>{pill(nat, data, s)} <strong>{tally[s]}</strong> · {esc(data["statuses"][s]["text"])}</li>' for s in ORDER)
    confirmed = (f'{total - tally["not-confirmed"]} of {total} are confirmed so far; the rest are marked “Not confirmed” until an official source is read.'
                 if tally['not-confirmed'] else f'All {total} are confirmed from an official source.')

    def th(i, label):
        sort = ' aria-sort="ascending"' if i == 0 else ''
        return f'<th scope="col"{sort}><button type="button" data-col="{i}">{label}<span class="arrow" aria-hidden="true"></span></button></th>'

    head = (th(0, 'State') + th(1, 'Status') + th(2, 'Minimum age') + '<th scope="col">Summary</th><th scope="col">Law and sources</th>' + th(5, 'Checked'))
    return (nat.icon_heading(2, 'state-rules', 'Hemp THC rules in each state', 'pin')
            + '<p>What each state allows for hemp-derived THC products such as delta-8, hemp delta-9 gummies and drinks, and THCA flower. '
            'Every row comes from the state’s own statute, agency or attorney general, with the date it was checked. '
            f'{confirmed}</p>'
            f'<ul class="hs-tally" aria-label="How many states have each status">{key}</ul>'
            f'<p class="hfed"><strong>Federal change:</strong> {esc(data["federal_note"])} That may override state rules that allowed stronger products. '
            '<a href="#when">See the dates above</a>.</p>'
            '<div class="hs-tools"><div><label for="hs-filter">Show</label>'
            f'<select id="hs-filter"><option value="">All {total}</option>{options}</select></div>'
            '<div><label for="hs-search">Find a state</label><input id="hs-search" type="search" autocomplete="off"></div></div>'
            f'<p id="hs-count" class="muted" aria-live="polite">Showing {total} of {total} states and DC</p>'
            '<p class="muted">Select a column heading to sort. On a small screen, scroll the table sideways.</p>'
            '<div class="scroll" role="region" aria-label="Hemp THC rules by state" tabindex="0"><table id="hs-table">'
            '<caption class="muted">Hemp-derived THC rules in the 50 states and DC, checked '
            f'{esc(nat.long_date(data["as_of"]))}. Not legal advice: check with the state agency.</caption>'
            f'<thead><tr>{head}</tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div>' + SCRIPT)

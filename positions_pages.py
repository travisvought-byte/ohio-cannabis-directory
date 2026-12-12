"""Pages for who registered a position on each state's cannabis bills, and who runs those organizations.

Reads data/bill-positions/<CODE>.json (written by pipeline/bill_positions.py in GitHub Actions) and builds
cannabis-positions.html plus one <state>-cannabis-positions.html page per state with data. Owner direction,
December 12, 2026. Every position is shown as filed (support, oppose, amend, monitor); nothing is scored or judged.
Ohio's record is the hand-checked on-the-record.html page on ohioweed.org.
"""
import functools
import json
from collections import Counter, defaultdict
from pathlib import Path

import build_national as nat

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data/bill-positions'
HUB = 'cannabis-positions.html'
ORDER = ('Support', 'Oppose', 'Amend', 'Monitor', 'Undecided', 'Neutral')
TOPIC_LABEL = {'adult-use': 'Adult use', 'medical': 'Medical', 'hemp': 'Hemp and THC products', 'record': 'Record clearing',
               'decrim': 'Decriminalization', 'banking': 'Banking and taxes', 'other': 'Other cannabis'}
CSS = ('.p-table td{vertical-align:top}.p-table details{margin:.2rem 0}.p-also{font-weight:normal;font-size:.9em}.p-pos{font-weight:700}'
       '.p-find input{width:100%;max-width:28rem;padding:.4rem;font-size:1rem}')
FIND_JS = ('<script>(function(){var q=document.getElementById("p-q"),t=document.getElementById("p-orgs"),n=document.getElementById("p-count");'
           'if(!q||!t)return;q.parentNode.hidden=false;var rows=[].slice.call(t.tBodies[0].rows);'
           'function f(){var s=q.value.trim().toLowerCase(),c=0;rows.forEach(function(r){var m=!s||r.getAttribute("data-find").indexOf(s)>-1;'
           'r.hidden=!m;if(m)c++});n.textContent=c+" of "+rows.length+" organizations shown"}q.addEventListener("input",f);f()})();</script>')


@functools.lru_cache(maxsize=1)
def load():
    out = {}
    if DATA.is_dir():
        for p in sorted(DATA.glob('[A-Z][A-Z].json')):
            rec = json.loads(p.read_text(encoding='utf-8'))
            if rec.get('positions'):
                out[p.stem] = rec
    return out


def org_count(rec):
    import pipeline.bill_positions as bp
    return len({bp.norm_name(p['organization']) or p['organization'].lower() for p in rec['positions']})


def page_name(name):
    return f'{nat.slug(name)}-cannabis-positions.html'


def state_link(code, name):
    rec = load().get(code)
    if not rec:
        return ''
    orgs = org_count(rec)
    return (f'<li><a href="{page_name(name)}">Who took a position on {nat.esc(name)} cannabis bills</a>: '
            f'{orgs:,} organizations, as filed with the state, with their officers and directors where the IRS lists them</li>')


def long_date(iso):
    try:
        return nat.long_date(iso) if iso else ''
    except (ValueError, TypeError):
        return iso


def link(src, label=None):
    if not src or not src.get('url'):
        return nat.esc(label or (src or {}).get('name', ''))
    return f'<a href="{nat.esc(src["url"])}">{nat.esc(label or src.get("name") or "Source")}</a>'


def officers_html(org):
    if not org:
        return '<span class="muted">Not looked up (monitoring only)</span>'
    if not org.get('people'):
        return f'<span class="muted">{nat.esc(org.get("result", "Not found"))}</span>'
    people = ''.join(f'<li>{nat.esc(p["name"])}{", " + nat.esc(p["title"]) if p.get("title") else ""}</li>' for p in org['people'])
    form = f'IRS Form {nat.esc(org.get("form", ""))}, tax year {nat.esc(org.get("tax_year", ""))}'
    return (f'<details><summary>{len(org["people"])} listed</summary><ul>{people}</ul>'
            f'<p class="muted">{form}, EIN {nat.esc(org.get("ein", ""))}. '
            f'<a href="{nat.esc(org.get("profile", ""))}">Nonprofit profile</a> · <a href="{nat.esc(org.get("source", ""))}">IRS e-file release</a> (return {nat.esc(org.get("object_id", ""))})</p></details>')


def org_rows(rec):
    import pipeline.bill_positions as bp
    by_org = defaultdict(list)
    for p in rec['positions']:
        by_org[bp.norm_name(p['organization']) or p['organization'].lower()].append(p)
    # one row per organization however its name was spelled on each filing; the most used spelling leads
    spellings = {k: Counter(p['organization'] for p in v) for k, v in by_org.items()}
    names = {k: c.most_common(1)[0][0] for k, c in spellings.items()}
    lookups = rec.get('organizations', {})
    rows = []
    for key in sorted(by_org, key=lambda k: names[k].lower()):
        items = by_org[key]
        counts = Counter(p['position'] for p in items)
        summary = ', '.join(f'{pos} {counts[pos]}' for pos in ORDER if counts.get(pos)) or ', '.join(f'{k} {v}' for k, v in counts.items())
        lines = ''.join(
            f'<li><span class="p-pos">{nat.esc(p["position"])}</span> {nat.esc(p["bill"])}: {nat.esc(p.get("bill_title", ""))}'
            f'{" (" + nat.esc(p["position_dates"]) + ")" if p.get("position_dates") else ""}'
            f'{"; lobbyist " + nat.esc(", ".join(sorted({l.get("firm") or l.get("name") or "" for l in p.get("lobbyists", [])} - {""}))) if p.get("lobbyists") else ""}'
            f'. {link(p.get("source"), "Filing")}</li>' for p in sorted(items, key=lambda p: (p['bill'], p['position'])))
        org = lookups.get(key)
        people = ' '.join(x['name'] for x in (org or {}).get('people', []))
        others = sorted(set(spellings[key]) - {names[key]})
        also = f'<br><span class="p-also">Also filed as {nat.esc("; ".join(others))}</span>' if others else ''
        find = ' '.join([names[key], *others, summary, people, ' '.join(p['bill'] for p in items)]).lower()
        rows.append(f'<tr data-find="{nat.esc(find)}"><th scope="row">{nat.esc(names[key])}{also}</th><td>{nat.esc(summary)}</td>'
                    f'<td><details><summary>{len(items)} filed</summary><ul>{lines}</ul></details></td><td>{officers_html(org)}</td></tr>')
    return rows


def state_body(code, name, rec):
    rows = org_rows(rec)
    counts = Counter(p['position'] for p in rec['positions'])
    bills = {p['bill'] for p in rec['positions']}
    with_people = sum(1 for o in rec.get('organizations', {}).values() if o.get('people'))
    sources = ''.join(f'<li>{link({"url": a.get("url"), "name": a.get("url") or a.get("source", "")})}: '
                      f'{nat.esc(a.get("result", ""))}, {"read " + long_date(a["read_on"]) if a.get("read_on") else "tried " + long_date(a.get("tried_on", ""))}</li>'
                      for a in rec.get('sources_read', [])[:40])
    body = [f'<p class="crumbs"><a href="{HUB}">Positions on cannabis bills</a> › {nat.esc(name)}</p>',
            f'<h1>Who took a position on {nat.esc(name)} cannabis bills</h1>',
            f'<p>Companies and organizations that registered a position on a {nat.esc(name)} cannabis bill, as filed with the state, '
            'and the officers and directors their IRS filings list. Every filing is linked. Updated '
            f'{long_date(rec["checked_on"])}.</p>',
            nat.stat_tiles([('people', f'{len(rows):,}', 'organizations'), ('form', f'{len(bills):,}', 'cannabis bills'),
                            ('check', f'{counts.get("Support", 0):,}', 'support filings'), ('gavel', f'{counts.get("Oppose", 0):,}', 'oppose filings')],
                           'The record at a glance'),
            '<nav class="onpage" aria-label="On this page"><a href="#orgs">Organizations</a><a href="#about">About this record</a>'
            '<a href="#sources">Sources</a></nav>',
            '<h2 id="orgs">Organizations and their positions</h2>'
            '<p class="p-find" hidden><label for="p-q">Find an organization, person or bill</label><input id="p-q" type="search" '
            'autocomplete="off" placeholder="Name, officer, bill number or position"></p><p id="p-count" class="muted" role="status" aria-live="polite"></p>'
            '<div class="scroll" role="region" aria-label="Organizations and their positions" tabindex="0"><table id="p-orgs" class="p-table">'
            f'<caption>Positions filed on {nat.esc(name)} cannabis bills</caption><thead><tr>'
            + ''.join(f'<th scope="col">{h}</th>' for h in ('Organization', 'Positions filed', 'Each filing', 'Officers and directors'))
            + f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div>',
            '<h2 id="about">About this record</h2><ul>'
            '<li>Every position is shown the way it was filed: support, oppose, amend or monitor. Nothing is scored, ranked or judged here.</li>'
            '<li>Officers and directors come from the organization’s most recent e-filed IRS Form 990, matched only when the IRS name and state '
            f'match exactly. {with_people:,} organizations had one. Businesses that file no Form 990 list no officers here.</li>'
            '<li>Bills are matched by cannabis terms in the bill’s title or summary, as the state lists it.</li>'
            + ('<li>Some Colorado filings name a rulemaking (RULES) or another subject (OTHER) in place of a bill, as filed.</li>' if code == 'CO' else '')
            + f'<li>Something wrong? <a href="{nat.esc(nat.correction_url(name))}">Suggest a correction</a>.</li></ul>',
            f'<h2 id="more">More on {nat.esc(name)}</h2><ul><li><a href="{nat.slug(name)}.html">{nat.esc(name)} cannabis laws</a></li>'
            + nat.vote_state_link(code, name) +
            '<li><a href="https://abuseofoffice.org/">Abuse of Office</a>: the public record on officials charged or found to have abused their office.</li></ul>',
            f'<h2 id="sources">Sources</h2><ul>{sources}</ul>']
    return ''.join(body) + FIND_JS


def hub_body(data, names):
    rows = ''.join(
        f'<tr><th scope="row"><a href="{page_name(names[c])}">{nat.esc(names[c])}</a></th>'
        f'<td>{len({p["organization"].lower() for p in r["positions"]}):,}</td><td>{len(r["positions"]):,}</td>'
        f'<td>{long_date(r["checked_on"])}</td></tr>' for c, r in sorted(data.items(), key=lambda kv: names[kv[0]]))
    filings = sum(len(r['positions']) for r in data.values())
    orgs = sum(org_count(r) for r in data.values())
    return ('<p class="crumbs"><a href="index.html">Home</a> › Positions on cannabis bills</p>'
            '<h1>Who took a position on cannabis bills, state by state</h1>'
            '<p>Companies and organizations that registered support, opposition, amendments or monitoring on cannabis bills, '
            'as filed with each state, with the officers and directors their IRS filings list. Nothing here is scored or ranked.</p>'
            + nat.stat_tiles([('capitol', str(len(data)), 'states'), ('people', f'{orgs:,}', 'organizations'),
                              ('form', f'{filings:,}', 'filings')], 'The record at a glance') +
            f'<p><a href="{nat.OHIO_HOME}/on-the-record.html">Ohio’s record</a> covers testimony, registered lobbying and Form 990s '
            'on Ohio’s cannabis bills.</p>'
            '<div class="scroll" role="region" aria-label="States with records" tabindex="0"><table><caption>States with records</caption>'
            '<thead><tr><th scope="col">State</th><th scope="col">Organizations</th><th scope="col">Filings</th><th scope="col">Updated</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div>'
            '<p>More states are added as their lobbying and testimony records are read. A state is listed only once its own records are in.</p>')


def pages():
    names = json.loads((ROOT / 'data/state-permissions.json').read_text(encoding='utf-8'))['jurisdictions']
    data = {c: r for c, r in load().items() if c in names}
    out = {}
    if not data:
        return out
    out[HUB] = nat.shell('Who took a position on cannabis bills, state by state',
                         'Companies and organizations that registered positions on cannabis bills, with their officers and directors.',
                         hub_body(data, names), HUB, 'cannabis positions', css=CSS,
                         ld=[nat.breadcrumbs([('Home', 'index.html')], HUB, 'Positions on cannabis bills')])
    for code, rec in data.items():
        name = names[code]
        page = page_name(name)
        out[page] = nat.shell(f'Who took a position on {name} cannabis bills',
                              f'Organizations that registered positions on {name} cannabis bills, as filed, with their officers and directors.',
                              state_body(code, name, rec), page, name, css=CSS,
                              ld=[nat.breadcrumbs([('Positions on cannabis bills', HUB)], page, name)])
    return out

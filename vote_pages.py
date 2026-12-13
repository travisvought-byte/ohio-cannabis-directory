"""How each state's lawmakers voted on cannabis: one page per state, from data/state-votes/<CODE>.json.

Owner direction, December 12, 2026 ("Add votes for all states"). Built into national/ by build_national.py.
Votes are shown as the legislature recorded them, every roll call linked to its official page. The page
rates no one and takes no side (AGENTS.md: present the record side by side; visitors decide).
"""
import functools
import html
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import build_national as nat

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data/state-votes'
HUB = 'cannabis-votes.html'
TOPIC_LABEL = {'adult-use': 'Adult use', 'medical': 'Medical', 'hemp': 'Hemp and THC products', 'record': 'Record clearing',
               'decrim': 'Possession and penalties', 'banking': 'Banking, tax and business', 'other': 'Other cannabis'}
STATUS = {0: 'Pre-filed or not stated', 1: 'Introduced', 2: 'Passed one chamber', 3: 'Passed both chambers', 4: 'Signed into law',
          5: 'Vetoed', 6: 'Failed', 7: 'Veto overridden', 8: 'Chaptered', 9: 'Referred', 10: 'Reported favorably',
          11: 'Reported unfavorably', 12: 'Draft'}
PARTY = {'D': 'Democrat', 'R': 'Republican', 'I': 'Independent', 'G': 'Green', 'L': 'Libertarian', 'N': 'Nonpartisan', 'DFL': 'Democratic-Farmer-Labor'}
CSS = ('.v-y{font-weight:700}.v-n{font-weight:700;text-decoration:underline dotted}.v-o{font-style:italic}'
       '.v-tally{white-space:nowrap}.v-find{max-width:520px;margin:10px 0}.v-find label{display:block;font-weight:700;margin-bottom:4px}'
       '.v-find input{width:100%;min-height:44px;font:inherit;padding:6px 8px;border:2px solid var(--line);border-radius:8px;'
       'background:var(--card);color:inherit}.v-table details summary{cursor:pointer;min-height:24px}'
       '.v-table details ul{margin:6px 0 0;padding-left:1.1em}.v-table .sub{display:block;font-size:.9em;color:var(--soft)}'
       '.v-sym{display:inline-block;min-width:1.2em;font-weight:700}')
FIND_JS = ('<script>(function(){var q=document.getElementById("v-q"),t=document.getElementById("v-people"),n=document.getElementById("v-count");'
           'if(!q||!t)return;q.parentNode.hidden=false;var rows=t.tBodies[0].rows;function run(){var w=q.value.trim().toLowerCase(),hit=0;'
           'for(var i=0;i<rows.length;i++){var ok=!w||rows[i].getAttribute("data-find").indexOf(w)>-1;rows[i].hidden=!ok;if(ok)hit++}'
           'n.textContent=hit+" of "+rows.length+" lawmakers shown"}q.addEventListener("input",run);run()})();</script>')


@functools.lru_cache(maxsize=1)
def load():
    out = {}
    if DATA.exists():
        for path in sorted(DATA.glob('[A-Z][A-Z].json')):
            rec = json.loads(path.read_text(encoding='utf-8'))
            if rec.get('roll_calls') or rec.get('bills'):
                out[rec['state']] = rec
    return out


def page_name(name):
    return nat.slug(name) + '-cannabis-votes.html'


def state_link(code, name):
    """The line a state's main page carries when the state has vote records."""
    rec = load().get(code)
    if not rec:
        return ''
    return (f'<li><a href="{page_name(name)}">How {nat.esc(name)} lawmakers voted on cannabis</a>: '
            f'{len(rec["roll_calls"]):,} roll calls on {len(rec["bills"]):,} bills, every one linked to the legislature’s record</li>')


def esc(v):
    return html.escape(str(v if v is not None else ''), quote=True)


def vote_kind(text):
    t = (text or '').strip().lower()
    if t in ('yea', 'yes', 'aye', 'y'):
        return 'y'
    if t in ('nay', 'no', 'n'):
        return 'n'
    return 'o'


def vote_label(text):
    k = vote_kind(text)
    sym = {'y': '✓', 'n': '✗', 'o': '–'}[k]
    word = {'y': 'Yes', 'n': 'No'}.get(k) or {'nv': 'Not voting', 'absent': 'Absent', 'excused': 'Excused'}.get((text or '').strip().lower(), text or 'Not recorded')
    return f'<span class="v-{k}"><span class="v-sym" aria-hidden="true">{sym}</span>{esc(word)}</span>'


def district_text(person):
    d = person.get('district') or ''
    m = re.match(r'^([HS])D-0*(\w+)$', d)
    if m:
        return ('House' if m[1] == 'H' else 'Senate') + ' District ' + m[2]
    return d


def role_text(person):
    role = {'Rep': 'Representative', 'Sen': 'Senator'}.get(person.get('role'), person.get('role') or '')
    party = PARTY.get(person.get('party'), person.get('party') or '')
    return ', '.join(p for p in (role, party, district_text(person)) if p)


def long_or(value):
    return nat.long_date(value) if value else ''


def chamber_of(rc):
    return {'H': 'House', 'S': 'Senate', 'A': 'Assembly', 'J': 'Joint'}.get(rc.get('chamber'), rc.get('chamber') or '')


def record_link(item, label='Official record'):
    url = item.get('state_link') or item.get('url')
    if not url:
        return ''
    return f'<a href="{esc(url)}" target="_blank" rel="noopener">{esc(label)}</a>'


def people_rows(rec):
    bills = {b['bill_id']: b for b in rec['bills']}
    sponsored = defaultdict(list)
    for b in rec['bills']:
        for sp in b.get('sponsors') or []:
            sponsored[str(sp.get('people_id'))].append(b)
    votes = defaultdict(list)
    for rc in rec['roll_calls']:
        for v in rc.get('votes') or []:
            votes[str(v['people_id'])].append((rc, v.get('vote_text')))
    rows = []
    for pid, person in rec['people'].items():
        passage = [(rc, t) for rc, t in votes.get(pid, []) if rc.get('is_passage')]
        tally = Counter(vote_kind(t) for _, t in passage)
        name = person.get('name') or ' '.join(p for p in (person.get('first_name'), person.get('last_name')) if p)
        last = max([rc.get('session_name') or '' for rc, _ in votes.get(pid, [])]
                   + [b.get('session_name') or '' for b in sponsored.get(pid, [])] or [''])
        spons = sorted({f'{b.get("bill_number")} ({b.get("session_name")})' for b in sponsored.get(pid, [])})
        items = ''.join(f'<li>{long_or(rc.get("date"))}: {esc(rc.get("bill_number"))}, {esc(chamber_of(rc))}, {esc(rc.get("desc"))}: '
                        f'{vote_label(t)} {record_link(rc, "record")}</li>'
                        for rc, t in sorted(passage, key=lambda x: x[0].get('date') or '', reverse=True))
        detail = (f'<details><summary>{len(passage)} passage vote{"s" if len(passage) != 1 else ""}</summary><ul>{items}</ul></details>'
                  if passage else '<span class="muted">No passage votes recorded on these bills</span>')
        find = ' '.join([name, role_text(person), ' '.join(spons)]).lower()
        rows.append((person.get('last_name') or name, f'<tr data-find="{esc(find)}"><th scope="row">{esc(name)}'
                     f'<span class="sub">{esc(role_text(person))}</span><span class="sub">Last session on record: {esc(last)}</span></th>'
                     f'<td class="v-tally">{tally["y"]} yes · {tally["n"]} no · {tally["o"]} other</td>'
                     f'<td>{esc(", ".join(spons)) or "<span class=muted>None</span>"}</td><td>{detail}</td></tr>'))
    return [r for _, r in sorted(rows, key=lambda x: x[0].lower())]


def bills_section(rec):
    by_session = defaultdict(list)
    for b in rec['bills']:
        by_session[b.get('session_name') or ''].append(b)
    order = [s['session_name'] for s in rec['sessions'] if s.get('session_name') in by_session]
    out = ['<h2 id="bills">The bills</h2><p>Every bill in these sessions whose title, subject or summary names cannabis, marijuana, hemp or THC. '
           'The bill number links to the legislature’s own page, with its text and full history.</p>']
    people = rec['people']
    for sess in order:
        rows = []
        for b in sorted(by_session[sess], key=lambda b: b.get('bill_number') or ''):
            sponsors = ', '.join((people.get(str(sp.get('people_id'))) or sp).get('name') or '' for sp in (b.get('sponsors') or [])[:6])
            more = len(b.get('sponsors') or []) - 6
            if more > 0:
                sponsors += f' and {more} more'
            rows.append(f'<tr><th scope="row">{record_link(b, b.get("bill_number") or "Bill")}</th><td>{esc(b.get("title"))}</td>'
                        f'<td>{esc(TOPIC_LABEL.get(b.get("topic"), "Other cannabis"))}</td>'
                        f'<td>{esc(STATUS.get(b.get("status"), b.get("status")))}{(" · " + long_or(b.get("status_date"))) if b.get("status_date") else ""}</td>'
                        f'<td>{esc(sponsors)}</td><td>{len(b.get("votes") or [])}</td></tr>')
        out.append(f'<h3>{esc(sess)}</h3><div class="scroll" role="region" aria-label="Cannabis bills, {esc(sess)}" tabindex="0"><table>'
                   f'<caption>Cannabis bills, {esc(sess)}</caption><thead><tr>'
                   + ''.join(f'<th scope="col">{h}</th>' for h in ('Bill', 'Title', 'Topic', 'Status', 'Sponsors', 'Roll calls'))
                   + f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')
    return ''.join(out)


def rolls_section(rec):
    rows = []
    for rc in rec['roll_calls']:
        counts = Counter(vote_kind(v.get('vote_text')) for v in rc.get('votes') or [])
        yea = rc.get('yea', counts['y'])
        nay = rc.get('nay', counts['n'])
        other = (rc.get('nv') or 0) + (rc.get('absent') or 0) if 'nv' in rc else counts['o']
        result = {1: 'Passed', 0: 'Failed'}.get(rc.get('passed'), '')
        kind = 'Passage' if rc.get('is_passage') else 'Other motion'
        rows.append(f'<tr><td>{long_or(rc.get("date"))}</td><th scope="row">{esc(rc.get("bill_number"))}</th><td>{esc(chamber_of(rc))}</td>'
                    f'<td>{esc(rc.get("desc"))}<span class="sub">{kind}</span></td><td>{yea}</td><td>{nay}</td><td>{other}</td>'
                    f'<td>{result}</td><td>{record_link(rc)}</td></tr>')
    return ('<h2 id="roll-calls">Every roll call</h2><p>Newest first, including amendments and other motions. “Passage” marks the votes '
            'on passing a bill or agreeing to a final version; those are the ones on each lawmaker’s list above.</p>'
            '<div class="scroll" role="region" aria-label="Every cannabis roll call" tabindex="0"><table><caption>Every cannabis roll call</caption><thead><tr>'
            + ''.join(f'<th scope="col">{h}</th>' for h in ('Date', 'Bill', 'Chamber', 'Motion', 'Yes', 'No', 'Not voting or absent', 'Result', 'Record'))
            + f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def sources_section(rec, name):
    s = rec['source']
    sess = ''.join(f'<li>{esc(x.get("session_name"))}: {x.get("cannabis_bills", 0):,} cannabis bills of {x.get("bills_total", 0):,}, '
                   f'dataset of {long_or(x.get("dataset_date"))}</li>' for x in rec['sessions'])
    return (f'<h2 id="sources">Sources</h2><ol class="sources"><li>The {esc(name)} legislature’s own bill and roll-call pages, linked on every row above.</li>'
            f'<li><a href="{esc(s["url"])}" target="_blank" rel="noopener">{esc(s["name"])}</a> bulk datasets'
            + (f', <a href="{esc(s["license_url"])}" target="_blank" rel="noopener">{esc(s["license"])}</a>' if s.get('license') else '')
            + f', retrieved {long_or(rec["checked_on"])}. '
            f'{esc(s.get("note", ""))}<ul>{sess}</ul></li>' + party_source(rec) + '</ol>')


def party_source(rec):
    ps = rec.get('party_source')
    if not ps:
        return ''
    return (f'<li>Party: <a href="{esc(ps["url"])}" target="_blank" rel="noopener">{esc(ps["name"])}</a>, '
            f'<a href="{esc(ps["license_url"])}" target="_blank" rel="noopener">{esc(ps["license"])}</a>, read '
            f'{long_or(ps.get("read_on"))}. {esc(ps.get("note", ""))} Filled for {ps.get("filled", 0):,} lawmakers; '
            f'{ps.get("still_blank", 0):,} left blank.</li>')


def related(code, name):
    import licensee_pages
    import positions_pages
    extra = ('<h2 id="more">More on {0}</h2><ul><li><a href="{1}.html">{0} cannabis laws, medical cards and where to buy</a></li>'
             '{2}<li><a href="https://libertarianenough.org/">Libertarian Enough</a>: a quiz on where you stand, whatever your party.</li>'
             '<li><a href="https://abuseofoffice.org/">Abuse of Office</a>: the public record on officials charged or found to have abused their office.</li></ul>'
             ).format(nat.esc(name), nat.slug(name),
                      (f'<li><a href="{nat.OHIO_HOME}/lawmakers.html">Ohio lawmakers, the official roster with contact links</a> and '
                      f'<a href="{nat.OHIO_HOME}/on-the-record.html">who testified and lobbied on Ohio’s cannabis bills</a></li>' if code == 'OH' else '') + positions_pages.state_link(code, name))
    return extra + licensee_pages.related(code, name)


def state_body(code, name, rec):
    where = 'Ohio, the Heart of America' if code == 'OH' else name
    passage = sum(1 for rc in rec['roll_calls'] if rc.get('is_passage'))
    years = [s.get('year_start') for s in rec['sessions'] if s.get('year_start')] + [s.get('year_end') for s in rec['sessions'] if s.get('year_end')]
    span = f'{min(years)}–{max(years)}' if years else ''
    topics = Counter(b.get('topic') for b in rec['bills'])
    rows = people_rows(rec)
    body = [f'<p class="crumbs"><a href="{HUB}">Cannabis votes</a> › {nat.esc(name)}</p>',
            f'<h1>How {nat.esc(where)} lawmakers voted on cannabis</h1>',
            f'<p>{len(rec["bills"]):,} cannabis bills from {span} sessions, {len(rec["roll_calls"]):,} recorded roll calls and '
            f'{len(rec["people"]):,} lawmakers who voted on or sponsored one. Every vote is shown the way the legislature recorded it, '
            f'with a link to its own record. Updated {long_or(rec["checked_on"])}.</p>',
            nat.stat_tiles([('form', f'{len(rec["bills"]):,}', 'cannabis bills'), ('check', f'{len(rec["roll_calls"]):,}', 'roll calls'),
                            ('gavel', f'{passage:,}', 'votes on passage'), ('people', f'{len(rec["people"]):,}', 'lawmakers')], 'The record at a glance'),
            '<p>Bills by topic: ' + nat.esc(', '.join(f'{TOPIC_LABEL.get(k, k)} {n}' for k, n in topics.most_common())) + '.</p>',
            '<nav class="onpage" aria-label="On this page"><a href="#lawmakers">Lawmakers</a><a href="#bills">Bills</a>'
            '<a href="#roll-calls">Every roll call</a><a href="#about">About this record</a><a href="#sources">Sources</a></nav>',
            '<h2 id="lawmakers">Lawmakers</h2><p>Each lawmaker’s yes and no votes on passing these bills, and the cannabis bills they sponsored. '
            'Open a row for each vote. Lawmakers who have left office stay on the record.</p>'
            '<p class="v-find" hidden><label for="v-q">Find a lawmaker</label><input id="v-q" type="search" autocomplete="off" '
            'placeholder="Name, party, district or bill number"></p><p id="v-count" class="muted" role="status" aria-live="polite"></p>'
            '<div class="scroll" role="region" aria-label="Lawmakers and their cannabis votes" tabindex="0"><table id="v-people" class="v-table">'
            f'<caption>{nat.esc(name)} lawmakers and their cannabis votes</caption><thead><tr>'
            + ''.join(f'<th scope="col">{h}</th>' for h in ('Lawmaker', 'Passage votes', 'Cannabis bills sponsored', 'Each vote'))
            + f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
            '<p class="muted">✓ Yes, ✗ No, – not voting, absent or excused, as the legislature recorded it.</p>',
            bills_section(rec), rolls_section(rec),
            '<h2 id="about">About this record</h2><ul>'
            '<li>Bills are matched by their title, subject or the opening of their summary. A large bill that only touches cannabis deep inside '
            '(a state budget, for one) is left out, so a vote on it does not appear here.</li>'
            '<li>Votes are copied as recorded: yes, no, not voting, absent or excused. Nothing is scored, ranked or judged here.</li>'
            '<li>Names, parties and districts are as listed for each lawmaker’s most recent session in these records.</li>'
            f'<li>Something wrong? <a href="{nat.esc(nat.correction_url(name))}">Suggest a correction</a>.</li></ul>',
            related(code, name), sources_section(rec, name)]
    return ''.join(body) + FIND_JS


def hub_body(data, names):
    rows = []
    for code, name in sorted(names.items(), key=lambda kv: kv[1]):
        rec = data.get(code)
        if not rec:
            continue
        rows.append(f'<tr><th scope="row"><a href="{page_name(name)}">{nat.esc(name)}</a></th><td>{len(rec["bills"]):,}</td>'
                    f'<td>{len(rec["roll_calls"]):,}</td><td>{len(rec["people"]):,}</td><td>{long_or(rec["checked_on"])}</td></tr>')
    missing = [name for code, name in sorted(names.items(), key=lambda kv: kv[1]) if code not in data]
    bills = sum(len(r['bills']) for r in data.values())
    rolls = sum(len(r['roll_calls']) for r in data.values())
    return ('<p class="crumbs"><a href="index.html">Home</a> › Cannabis votes</p>'
            '<h1>How lawmakers voted on cannabis, state by state</h1>'
            f'<p>{rolls:,} roll calls on {bills:,} cannabis bills in {len(data)} states: medical, adult use, hemp and THC products, '
            'record clearing, penalties and the business rules. Every vote links to the legislature’s own record. Nothing here is scored or ranked.</p>'
            + nat.stat_tiles([('capitol', str(len(data)), 'states'), ('form', f'{bills:,}', 'bills'), ('check', f'{rolls:,}', 'roll calls')], 'Votes at a glance')
            + '<div class="scroll" role="region" aria-label="States with cannabis votes" tabindex="0"><table><caption>States with cannabis votes</caption>'
            '<thead><tr><th scope="col">State</th><th scope="col">Bills</th><th scope="col">Roll calls</th><th scope="col">Lawmakers</th>'
            f'<th scope="col">Updated</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
            + (f'<h2 id="not-yet">Not listed yet</h2><p>{nat.esc(", ".join(missing))}.</p>' if missing else '')
            + '<p><a href="index.html#map">Cannabis laws in every state</a></p>')


def pages():
    names = json.loads((ROOT / 'data/state-permissions.json').read_text(encoding='utf-8'))['jurisdictions']
    data = {c: r for c, r in load().items() if c in names}
    out = {}
    if not data:
        return out
    out[HUB] = nat.shell('How lawmakers voted on cannabis, state by state',
                         'Every state legislator’s recorded votes on cannabis bills: medical, adult use, hemp, record clearing and more, '
                         'each linked to the official roll call.', hub_body(data, names), HUB, 'cannabis votes', css=CSS,
                         ld=[nat.breadcrumbs([('Home', 'index.html')], HUB, 'Cannabis votes')])
    for code, rec in data.items():
        name = names[code]
        page = page_name(name)
        where = 'Ohio, the Heart of America' if code == 'OH' else name
        out[page] = nat.shell(f'How {where} lawmakers voted on cannabis',
                              f'{len(rec["roll_calls"]):,} roll calls on {len(rec["bills"]):,} cannabis bills in {name}: '
                              'how each lawmaker voted, with links to the official record.',
                              state_body(code, name, rec), page, name, css=CSS,
                              ld=[nat.breadcrumbs([('Cannabis votes', HUB)], page, name)])
    return out

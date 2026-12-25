"""RETIRED Dec 25, 2026: legislature.mi.gov robots.txt disallows /Search/ExecuteSearch (seen in the Dec 23, 2026 run), so this reader is no
longer run (the state now comes from LegiScan, pipeline/legiscan_votes.py). Kept for its tests and history.

Michigan cannabis roll calls from the Michigan Legislature's own website, with no key. Writes data/state-votes/MI.json
through pipeline.votes_common.build_record, so vote_pages.py builds the page. Owner direction, December 12, 2026.
Run in GitHub Actions (.github/workflows/open-state-votes.yml): python -m pipeline.mi_votes

Source: www.legislature.mi.gov. Its Automated Data Collection Policy (legislature.mi.gov/Home/AutomatedDataCollectionPolicy,
read December 13, 2026) permits automated collection at no more than one request per second; the Fetcher waits 1.1 seconds
between requests. The site has no robots.txt.
- Bills: the Legislative Document Search, /Search/ExecuteSearch?docTypes=Bills&sessions=2023-2024, lists every bill of
  a two-year session with its official description ("Marihuana: licensing; ...") and last action. A bill counts when
  that description names marihuana, cannabis, hemp or THC (votes_common.CANNABIS).
- Roll calls: each bill's page (/Bills/Bill?ObjectName=2023-HB-4127) lists its history; a floor roll call reads
  "passed; given immediate effect Roll Call # 545 Yeas 56 Nays 53 Excused 0 Not Voting 1", with the House or Senate
  Journal it is printed in (e.g. 2023-HJ-11-09-097).
- Names: that journal, /documents/2023-2024/journal/House/htm/2023-HJ-11-09-097.htm, prints the roll call as
  "Roll Call No. 545 Yeas—56" followed by the names, then "Nays—53", "Excused—0" and "Not Voting—1".

Names are printed as the journals print them (surname, with an initial where two members share it); party and
district are filled later from the Open States people dataset (pipeline/party_fill.py), labeled as a secondary
source. A roll call whose names do not add up to the totals printed in the journal and in the bill history is skipped
and logged rather than guessed. Committee votes are not printed member by member in the journals and are not read."""
import html as _html
import re
import time
from datetime import date

from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, carry_forward, slug, write

STATE = 'MI'
BASE = 'https://www.legislature.mi.gov'
SEARCH = BASE + '/Search/ExecuteSearch?docTypes=Bills&sessions={s}'
BILL = BASE + '/Bills/Bill?ObjectName={obj}'
JOURNAL = BASE + '/documents/{s}/journal/{body}/htm/{obj}.htm'
POLICY = BASE + '/Home/AutomatedDataCollectionPolicy'
ROW = re.compile(r'(?is)<a href="/Home/GetObject\?objectName=(\d{4}-(?:HB|SB)-\d+)">.*?</a>\s*</td>\s*<td[^>]*>([^<]*)</td>'
                 r'\s*<td[^>]*>(.*?)</td>')
HIST = re.compile(r'(?is)<tr>\s*<td>\s*(\d{1,2}/\d{1,2}/\d{4})\s*</td>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*</tr>')
ROLL = re.compile(r'(?i)roll call\s*#\s*(\d+)\s*yeas\s*(\d+)\s*nays\s*(\d+)(?:\s*excused\s*(\d+))?(?:\s*not voting\s*(\d+))?')
PARA = re.compile(r'(?is)<p\b([^>]*)>(.*?)</p>')
HEAD = re.compile(r'(Yeas|Nays|Excused|Not Voting)\s*[—–-]\s*(\d+)', re.I)
SECTION_VOTE = {'yeas': 'Yea', 'nays': 'Nay', 'excused': 'Excused', 'not voting': 'Not voting'}
SKIPPED = []
NOT_READ = []
BUDGET = 105 * 60  # seconds; the pull job stops at 120 minutes, so the newest sessions are read first


def bienniums(today=None):
    y = (today or date.today()).year
    first = FROM_YEAR if FROM_YEAR % 2 else FROM_YEAR - 1
    return [f'{s}-{s + 1}' for s in range(first, y + 1, 2)]


def text(fragment):
    t = _html.unescape(re.sub(r'(?is)<br[^>]*>', ' ', fragment))
    t = re.sub(r'<[^>]+>', '', t).replace('\xa0', ' ')
    return re.sub(r'[ \t]*\r?\n[ \t]*', ' ', t).strip()


def decode(raw):
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        return raw.decode('cp1252', 'replace')


def bill_list(page):
    """[(objectName, type, description, last action)] from a Legislative Document Search page."""
    out = []
    for obj, kind, desc in ROW.findall(page):
        parts = re.split(r'(?i)<br\s*/?>\s*Last Action:', desc, maxsplit=1)
        out.append((obj, text(kind), text(parts[0]), text(parts[1]) if len(parts) > 1 else None))
    return out


def history(page):
    """Roll call rows of a bill page: dicts with date, journal objectName, page, action, number and printed tally."""
    out = []
    for d, jcell, action in HIST.findall(page):
        act = text(action)
        m = ROLL.search(act)
        j = re.search(r"objectName=(\d{4}-[HS]J-\d{2}-\d{2}-\d+)", jcell)
        if not m or not j:
            continue
        pg = re.search(r'Pg\.\s*(\d+)', text(jcell))
        mo, da, yr = (int(x) for x in d.split('/'))
        out.append({'date': f'{yr}-{mo:02d}-{da:02d}', 'journal': j[1], 'page': pg[1] if pg else None,
                    'action': ROLL.sub('', act).strip(' ;,'), 'number': int(m[1]),
                    'tally': {k: int(v) for k, v in zip(('yea', 'nay', 'excused', 'not_voting'), m.groups()[1:]) if v}})
    return out


def journal_rolls(page):
    """{roll call number: {section: (printed count, [names])}} from a House or Senate Journal page."""
    out, cur, sec = {}, None, None
    for attrs, body in PARA.findall(page):
        cls = (re.search(r'class=["\']?([\w-]+)', attrs) or [None, ''])[1]
        t = text(body)
        if cls.lower() == 'rollcallheading':
            m = re.search(r'Roll Call No\.\s*(\d+)', t)
            if m:
                cur = out.setdefault(int(m[1]), {})
            for h, n in HEAD.findall(t):
                if cur is not None:
                    sec = h.lower()
                    cur[sec] = (int(n), [])
            continue
        if re.search(r'RC$', cls) and cur is not None and sec:
            cur[sec][1].extend(names_in(body))
            continue
        if t and cur is not None:
            cur, sec = None, None
    if not out and re.search(r'Roll Call No\.', text(page)):
        return journal_rolls_table(page)
    return out


BLOCK = re.compile(r'(?is)<(p|h4)\b[^>]*>(.*?)</\1\s*>')  # the 2017-18 journals write "</P\n>"
NAMEISH = re.compile(r"(?:(?:[A-Z][\w'’.\-]*|de|van|von|la|du|del)(?:\s+|$))+")


def journal_rolls_table(page):
    """The same, for the journal layout used from 2025: each roll call is a table whose heading cells read
    "Roll Call No. 339" and "Yeas—30", with the names in cells one per line (single spaces), followed by "Excused—2"
    and "Not Voting—0" headings with their names. A two-word surname cannot be told from two names in that layout, so
    the counts check below catches it and the roll call is skipped rather than guessed."""
    out, cur, sec = {}, None, None
    for _, body in BLOCK.findall(page):
        t = text(body)
        if not t:
            continue
        m = re.search(r'Roll Call No\.\s*(\d+)', t)
        if m:
            cur, sec = out.setdefault(int(m[1]), {}), None
            for h, n in HEAD.findall(t):
                sec = h.lower()
                cur[sec] = (int(n), [])
            continue
        heads = HEAD.findall(t)
        if heads and cur is not None and HEAD.sub('', t).strip() == '':
            for h, n in heads:
                sec = h.lower()
                cur[sec] = (int(n), [])
            continue
        if cur is not None and sec and NAMEISH.fullmatch(t.strip() + ' '):
            parts = (t.split('\t') if '\t' in t else  # 2017-18: names separated by tabs
                     re.split(r'\s{2,}', t) if re.search(r'\s{2,}', t) else t.split())
            cur[sec][1].extend(x.strip() for x in parts if x.strip())
            continue
        cur, sec = None, None
    return out


def names_in(fragment):
    """Names in one roll call line. The journals separate names with runs of spaces; a line break inside a run is a
    separator, while a bare line break joins a name that wrapped (\"McDonald\nRivet\" is one senator)."""
    t = _html.unescape(re.sub(r'<[^>]+>', '', fragment)).replace('\xa0', ' ')
    t = re.sub(r'[ \t]{2,}\r?\n[ \t]*|[ \t]*\r?\n[ \t]{2,}', '   ', t)
    t = re.sub(r'[ \t]?\r?\n[ \t]?', ' ', t)
    return [n.strip() for n in re.split(r'\s{2,}', t) if n.strip()]


FIRST_STEP = re.compile(r'^(referred to committee|introduced by|read a first time)', re.I)


def never_left_committee(obj, kind, last):
    """True when a bill's last action is still its first step in its own chamber (House actions are printed in lower
    case, Senate actions in UPPER CASE), so it has had no floor roll call and its page need not be opened."""
    if not last or not FIRST_STEP.match(last):
        return False
    senate_text = last.upper() == last
    return senate_text == ('-SB-' in obj)


def biennium_of(obj):
    y = int(obj[:4])
    s = y if y % 2 else y - 1
    return f'{s}-{s + 1}'


def bill_label(obj):
    m = re.match(r'(\d{4})-(HB|SB)-0*(\d+)', obj)
    return f'{m[2]} {int(m[3])}'


def rolls_for(obj, desc, last, rows, journals, people):
    sname = biennium_of(obj)
    y1 = int(sname[:4])
    out = []
    for r in rows:
        body = 'House' if '-HJ-' in r['journal'] else 'Senate'
        ch = body[0]
        block = (journals.get(r['journal']) or {}).get(r['number'])
        label = f'{sname} {bill_label(obj)} roll call {r["number"]} ({body})'
        if not block:
            SKIPPED.append(f'{label}: not found in {r["journal"]}')
            continue
        votes, ok = [], True
        for sec, vt in SECTION_VOTE.items():
            printed = r['tally'].get({'yeas': 'yea', 'nays': 'nay', 'excused': 'excused', 'not voting': 'not_voting'}[sec])
            if ch == 'H' and sec in ('excused', 'not voting') and sec not in block:
                # The House Journal names only the yeas and nays (then "In The Chair"); members excused or not voting
                # are counted in the bill history but not named, so they stay counts only.
                continue
            n, names = block.get(sec, (0, []))
            if len(names) != n or (printed is not None and printed != n):
                SKIPPED.append(f'{label}: {sec} printed {n} (history {printed}), names {len(names)}')
                ok = False
                break
            for nm in names:
                pk = f'{ch}{y1}-{slug(nm)}'
                people.setdefault(pk, {'name': nm, 'last_name': nm.split(',')[0].strip(), 'party': None,
                                       'district': None, 'role': 'Rep' if ch == 'H' else 'Sen'})
                votes.append((pk, vt))
        if not ok or not votes:
            continue
        act = r['action']
        passage = bool(re.search(r'(?i)\bpass(ed)?\b|concurred in|conference report|overrid|repass', act)) and \
            not re.search(r'(?i)reconsider|amendment\(s\) (adopted|defeated)|substitute', act)
        source = JOURNAL.format(s=sname, body=body, obj=r['journal'])
        out.append({'session_name': f'{sname} Regular Session', 'year_start': y1, 'year_end': y1 + 1,
                    'bill': bill_label(obj), 'title': desc, 'bill_link': BILL.format(obj=obj), 'status': last,
                    'date': r['date'], 'chamber': ch, 'committee': None,
                    'motion': f'{act} (roll call {r["number"]}, {body} Journal page {r["page"]})' if r['page'] else
                              f'{act} (roll call {r["number"]})',
                    'source': source, 'votes': votes, 'passage': passage,
                    'tally': {k: v for k, v in r['tally'].items()}, 'seq': r['number']})
    return out


def run(today=None):
    f = Fetcher(delay=1.1, timeout=180)
    rolls, people, cache, t0 = [], {}, {}, time.monotonic()
    failed_bills, failed_links = set(), set()
    for s in reversed(bienniums(today)):
        if time.monotonic() - t0 > BUDGET:
            NOT_READ.append(s)
            print(f'MI {s}: not read this run (time budget)')
            continue
        try:
            items = bill_list(decode(f.get(SEARCH.format(s=s))))
        except Exception as e:  # noqa: BLE001
            print(f'MI {s}: bill list failed ({e})')
            continue
        matched = [it for it in items if CANNABIS.search(it[2])]
        picked = [it for it in matched if not never_left_committee(*it[:2], it[3])]
        got = 0
        for i, (obj, _kind, desc, last) in enumerate(picked):
            if time.monotonic() - t0 > BUDGET + 5 * 60:
                NOT_READ.append(f'{s} (bills after {picked[i - 1][0] if i else "the first"})')
                print(f'MI {s}: stopped at {obj} (time budget)')
                break
            try:
                rows = history(decode(f.get(BILL.format(obj=obj))))
            except Exception as e:  # noqa: BLE001
                print(f'MI {obj}: bill page failed ({e})')
                failed_bills.add(f'{STATE}|{s} Regular Session|{bill_label(obj)}')
                continue
            for r in rows:
                j = r['journal']
                if j not in cache:
                    body = 'House' if '-HJ-' in j else 'Senate'
                    try:
                        cache[j] = journal_rolls(decode(f.get(JOURNAL.format(s=biennium_of(j), body=body, obj=j))))
                    except Exception as e:  # noqa: BLE001
                        print(f'MI journal {j}: failed ({e})')
                        failed_links.add(JOURNAL.format(s=biennium_of(j), body=body, obj=j))
                        cache[j] = {}
            new = rolls_for(obj, desc, last, rows, cache, people)
            rolls += new
            got += len(new)
        print(f'MI {s}: {len(items)} bills, {len(matched)} cannabis bills, {len(picked)} past their first committee, '
              f'{got} roll calls', flush=True)
    for x in SKIPPED:
        print('MI skipped:', x)
    return write(STATE, carry_forward(STATE, record(rolls, people, f.log), failed_bills, failed_links))


def record(rolls, people, log=None):
    return build_record(
        STATE, rolls, people,
        {'name': 'Michigan Legislature: bill histories and the House and Senate Journals (legislature.mi.gov)',
         'url': BASE + '/Legislature/Journals', 'publisher': 'Michigan Legislative Service Bureau, Michigan House and Senate',
         'policy': POLICY,
         'note': 'Floor roll calls as printed in the House and Senate Journals, matched to each bill through its history. '
                 'The House Journal names only members voting yea or nay; members excused or not voting in the House are '
                 'counted from the bill history but not named. '
                 'Collected under the Legislature’s Automated Data Collection Policy (no more than one request per second).',
         'retrieved_on': date.today().isoformat()},
        {'bill_match': 'official bill description names marihuana, cannabis, hemp or THC; bills whose last action is '
                       'still their first referral in their own chamber are not opened (no floor vote yet)',
         'chambers': 'House and Senate floor votes', 'skipped': SKIPPED,
         'sessions_not_read': NOT_READ},
        log)


if __name__ == '__main__':
    raise SystemExit(run())

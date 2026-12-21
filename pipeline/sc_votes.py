"""South Carolina cannabis roll calls from the South Carolina Legislature's own website (scstatehouse.gov), with no key,
account or terms. Writes data/state-votes/SC.json through pipeline.votes_common.build_record, so vote_pages.py builds
the page. Owner direction, December 12, 2026. Run in GitHub Actions: python -m pipeline.sc_votes

Pages read (all on www.scstatehouse.gov, run by the Legislative Services Agency):
- Bills: "Search Legislation by Bill History Actions" (/actionsearch.php). Asked for one session and the action
  "Roll call" (/actionsearch.php?op=actionsearch&session=125&actioncode=345&summary=T&headerfooter=1), it prints every
  bill of that two-year session that has a recorded vote in its history, each with its number, type, sponsors,
  official title and full history of actions, every action linked to the House or Senate Journal page it is printed
  on. The action code is read each run from the session's own action list (/actionsearch.php?session=125). One
  request per session (about 5 MB) replaces looking bills up by number, which the bill-number search answers only 20
  at a time. A bill counts when its official title names cannabis, marijuana, hemp, THC or CBD (votes_common.CANNABIS).
  A history row "Roll call Yeas-97 Nays-0 (House Journal-page 23)" marks a recorded floor vote; the action just
  before it on the same day, in the same chamber, says what was voted on.
- Names: the House and Senate Journals (/sess123_2019-2020/hj19/20190221.htm, /sess125_2023-2024/sj24/20240214.htm)
  print each recorded vote as "Yeas 97; Nays 0" (House) or "Ayes 24; Nays 19" (Senate), then the members by name
  under "Those who voted in the affirmative are:" / "in the negative are:" (House) or AYES / NAYS (Senate), each list
  closed by "Total--N". A journal roll call is matched to a bill when it falls in that bill's part of the journal
  (after the bill's heading "H. 3449 (Word version) -- Reps. ...") and its printed totals equal the totals in the
  bill's history. When the bill has as many history roll calls with those totals that day as the journal has, they
  are paired in order; otherwise the roll call is skipped and logged rather than guessed.

robots.txt (read December 21, 2026) disallows /testing/, /images/, /jpeg/, /gif/, /dashboard/, /sys/, /query,
/votehistory and /pdfvotehistory.php, and sets no Crawl-delay. So the keyword search (query.php) and the roll call
vote history pages (votehistory.php) are NOT used; bills are listed through actionsearch.php and names come from the
journals, neither of which robots.txt disallows (billsearch.php, also allowed, is only linked as each bill's page; it
prints bills in the same markup, which the test fixtures use). The Fetcher checks robots.txt before every request and waits
2 seconds between requests. The directory indexes (/sess125_2023-2024/, .../sj24/) answer 403 and are not used.

Two requests per session (5 sessions, 2017-2018 on, about 30 MB in all) plus one per journal day that holds a cannabis
roll call: about 30-60 requests (December 2026: one cannabis bill a session has a recorded vote), under 10 minutes.
Newest sessions are read first, with a time budget.

A roll call is kept only when the names under each heading add up to the printed "Total--N", those totals equal the
"Yeas/Ayes N; Nays N" line, and that line equals the bill history. Names are printed as the journals print them
(surname, with a first name where two members share a surname); party and district are left blank for
pipeline/party_fill.py. Committee votes are not printed member by member in the journals and are not read. A roll
call whose journal was not found or not readable is logged in SKIPPED (a failed retrieval is not a review)."""
import html as _html
import re
import time
from datetime import date

from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, carry_forward, slug, write

STATE = 'SC'
BASE = 'https://www.scstatehouse.gov'
ACTIONS = BASE + '/actionsearch.php?session={s}'
SEARCH = BASE + '/actionsearch.php?op=actionsearch&session={s}&actioncode={code}&summary=T&headerfooter=1'
BILL = BASE + '/billsearch.php?billnumbers={n}&session={s}&summary=B'
SKIPPED = []
NOT_READ = []
BUDGET = 100 * 60  # seconds; the pull job stops at 120 minutes, so the newest sessions are read first

ITEM = re.compile(r'(?is)<div class="bill-list-item"[^>]*>(.*?)(?=<div class="bill-list-item"|</div>\s*<script>|\Z)')
HEAD = re.compile(r'(?s)<a name="(\d+)"></a><span[^>]*>\s*([HS])[ *](\d+)(.*?)\s*,\s*By\b(.*?)</span>')
ROW = re.compile(r'(?is)<td class="actiondate[^"]*"[^>]*>(.*?)</td>\s*<td class="actionchamber[^"]*"[^>]*>(.*?)</td>\s*'
                 r'<td class="actionitem[^"]*"[^>]*>(.*?)</td>')
ROLL = re.compile(r'(?i)\broll call\b.*?\b(?:yeas|ayes)-(\d+)\s+nays-(\d+)(?:\s+abstain-(\d+))?')
JLINK = re.compile(r'href="((?:https?://www\.scstatehouse\.gov)?/sess\d+_\d{4}-\d{4}/([hs])j\d\d/(\d{8})[a-z]?\.htm)(?:#p(\d+))?"', re.I)
NO_RESULT = re.compile(r'(?i)search could not be completed')
# A bill's own part of a journal starts at its heading: the bill link followed by its sponsors, "H. 3449 (Word version) -- Reps."
BILL_HEAD = re.compile(r'(?is)<a href="[^"]*billnumbers=(\d+)[^"]*">\s*([HS])\.\s*(\d+)\s*</a>\s*(?:\((?:<a [^>]*>)?Word(?:</a>)?\s*version\)\s*)?--')
MENTION = re.compile(r'\b([HS])\.\s*(\d{1,4})\b')
TALLY = re.compile(r'(?i)<center>\s*(?:<b>)?\s*(?:Ayes|Yeas)\s+(\d+)\s*;\s*Nays\s+(\d+)(?:\s*;\s*Abstain\s+(\d+))?')
SECTION = [(re.compile(r'(?i)^(?:AYES|Those who voted in the affirmative are:?)$'), 'yea'),
           (re.compile(r'(?i)^(?:NAYS|Those who voted in the negative are:?)$'), 'nay'),
           (re.compile(r'(?i)^(?:ABSTAIN|Those who abstained (?:from voting )?are:?)$'), 'abstain')]
TOTAL = re.compile(r'^Total\s*--\s*(\d+)$')
VOTE_TEXT = {'yea': 'Yea', 'nay': 'Nay', 'abstain': 'Abstain'}
PASSES = re.compile(r'(?i)read (the )?third time|concurred in|conference (committee )?report|adopted conference|'
                    r'free conference|veto overridden|overrid|enrolled|ratif')
NOT_PASS = re.compile(r'(?i)amendment (tabled|adopted|rejected)|motion|reconsider|recommit|special order|cloture|table')


def sessions(today=None):
    """[(session number, first year, second year)], newest first, from 2017-2018 (the 122nd) on."""
    y = (today or date.today()).year
    out, s, y1 = [], 122, 2017
    while y1 <= y:
        if y1 + 1 >= FROM_YEAR:
            out.append((s, y1, y1 + 1))
        s, y1 = s + 1, y1 + 2
    return list(reversed(out))


def text(fragment):
    t = _html.unescape(re.sub(r'(?is)<br[^>]*>', ' ', fragment))
    t = re.sub(r'<[^>]+>', '', t).replace('\xa0', ' ')
    return re.sub(r'\s+', ' ', t).strip()


def decode(raw):
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        return raw.decode('cp1252', 'replace')


def us_date(d):
    m = re.match(r'\s*(\d{1,2})/(\d{1,2})/(\d{2,4})', d or '')
    if not m:
        return None
    y = int(m[3]) + (2000 if len(m[3]) == 2 else 0)
    return f'{y}-{int(m[1]):02d}-{int(m[2]):02d}'


def bill_list(page):
    """Bills on a bill-number search page: dicts with chamber prefix, number, type, sponsors, title, act and history."""
    out = []
    for block in ITEM.findall(page):
        h = HEAD.search(block)
        if not h:
            continue
        rest = block[h.end():]
        cut = re.search(r'(?i)<br class="nodisplay"|<table class="billactions"', rest)
        body = rest[:cut.start()] if cut else rest
        body = re.sub(r'(?is)^\s*Similar\s*\(.*?\)\s*<br\s*/?>', '', body)
        meta = text(h[4])
        act = re.search(r'Act #0*(\d+) of (\d{4})', meta)
        rows = []
        for d, ch, item in ROW.findall(block):
            j = JLINK.search(item)
            rows.append({'date': us_date(text(d)), 'chamber': text(ch) or None, 'action': text(item),
                         'journal': (BASE + j[1] if j[1].startswith('/') else j[1]) if j else None,
                         'journal_page': j[4] if j else None})
        out.append({'prefix': h[2], 'number': int(h[3]), 'type': re.sub(r'^\(.*?\)\s*', '', meta).strip(),
                    'act': f'Act No. {act[1]} of {act[2]}' if act else None, 'sponsors': text(h[5]),
                    'title': text(body), 'history': rows})
    return out


def roll_rows(history):
    """History rows that are recorded floor votes, each with the action voted on (the row just before it the same day,
    in the same chamber) and the printed totals."""
    out = []
    for i, r in enumerate(history):
        m = ROLL.search(r['action'])
        if not m:
            continue
        motion = None
        for p in reversed(history[:i]):
            if p['date'] != r['date'] or p['chamber'] != r['chamber']:
                break
            if not ROLL.search(p['action']):
                motion = re.sub(r'\s*\((?:House|Senate) Journal-page \d+\)\s*$', '', p['action']).strip()
                break
        tally = {'yea': int(m[1]), 'nay': int(m[2])}
        if m[3]:
            tally['abstain'] = int(m[3])
        out.append(dict(r, motion=motion, tally=tally))
    return out


def _lines(fragment):
    """(in_pre, line) for a journal fragment, with tags removed and <pre> lines marked."""
    t = re.sub(r'(?i)<pre[^>]*>', '\n\x01\n', fragment)
    t = re.sub(r'(?i)</pre\s*>', '\n\x02\n', t)
    t = re.sub(r'(?i)<br\s*/?>|</?p\b[^>]*>|</?center[^>]*>', '\n', t)
    t = _html.unescape(re.sub(r'<[^>]+>', '', t)).replace('\xa0', ' ')
    pre = False
    for ln in t.split('\n'):
        if ln.strip() == '\x01':
            pre = True
        elif ln.strip() == '\x02':
            pre = False
        elif ln.strip():
            yield pre, ln.rstrip()


def parse_block(fragment):
    """{section: (printed total, [names])} for one roll call's text, read up to its last "Total--N"."""
    out, cur, names = {}, None, []
    for pre, ln in _lines(fragment):
        s = ln.strip()
        if pre:
            if cur:
                names.extend(n.strip() for n in re.split(r'\s{2,}', s) if n.strip())
            continue
        m = TOTAL.match(s)
        if m:
            if cur and cur not in out:
                out[cur] = (int(m[1]), names)
            cur, names = None, []
            continue
        for pat, sec in SECTION:
            if pat.match(s):
                cur, names = sec, []
                break
    return out


def journal_rolls(page):
    """Roll calls printed in a House or Senate Journal page, in order: dicts with the printed totals, the sections
    with names, the bill whose part of the journal they fall in ('H 3449') and the bills named just before them."""
    heads = [(m.start(), f'{m[2]} {int(m[3])}') for m in BILL_HEAD.finditer(page)]
    tallies = list(TALLY.finditer(page))
    out = []
    for i, m in enumerate(tallies):
        end = tallies[i + 1].start() if i + 1 < len(tallies) else len(page)
        nxt = next((p for p, _ in heads if p > m.start()), None)
        if nxt is not None:
            end = min(end, nxt)
        bill = next((b for p, b in reversed(heads) if p < m.start()), None)
        since = max([p for p, _ in heads if p < m.start()] + [tallies[i - 1].end() if i else 0])
        mentions = {f'{a} {int(b)}' for a, b in MENTION.findall(text(page[since:m.start()]))}
        tally = {'yea': int(m[1]), 'nay': int(m[2])}
        if m[3]:
            tally['abstain'] = int(m[3])
        out.append({'tally': tally, 'sections': parse_block(page[m.end():end]), 'bill': bill, 'mentions': mentions,
                    'seq': i + 1})
    return out


def match(label, rows, rolls):
    """Pairs a bill's history roll calls in one journal with that journal's roll calls: [(row, roll or None, why)]."""
    out = []
    groups = {}
    for r in rows:
        groups.setdefault(tuple(sorted(r['tally'].items())), []).append(r)
    for key, rs in groups.items():
        tk = dict(key)
        same = lambda x: x['tally']['yea'] == tk['yea'] and x['tally']['nay'] == tk['nay']  # noqa: E731
        cands = [x for x in rolls if x['bill'] == label and same(x)]
        if not cands:
            cands = [x for x in rolls if label in x['mentions'] and same(x)]
        if len(cands) == len(rs):
            out += [(r, c, None) for r, c in zip(rs, cands)]
        else:
            why = (f'printed Yeas {tk["yea"]} Nays {tk["nay"]} not found in the journal' if not cands else
                   f'{len(rs)} history roll call(s) with Yeas {tk["yea"]} Nays {tk["nay"]} but {len(cands)} in the journal')
            out += [(r, None, why) for r in rs]
    return out


def check(roll, tally):
    """None when every printed list adds up and the totals agree with the history; otherwise the reason."""
    secs = roll['sections']
    for sec in ('yea', 'nay', 'abstain'):
        want = tally.get(sec, roll['tally'].get(sec))
        if want is None and sec not in secs:
            continue
        if sec not in secs:
            if want == 0 and sec == 'abstain':
                continue
            return f'{sec} list not found'
        n, names = secs[sec]
        if len(names) != n or (want is not None and want != n) or roll['tally'].get(sec, n) != n:
            return f'{sec} printed {roll["tally"].get(sec)} (Total--{n}, history {want}), names {len(names)}'
    return None


def is_passage(motion):
    return bool(motion and PASSES.search(motion) and not NOT_PASS.search(motion))


def rolls_for(bill, s, y1, journals, people):
    """Roll call dicts for build_record from one bill's history and the journals already read (url -> rolls)."""
    label = f'{bill["prefix"]} {bill["number"]}'
    sname = f'{y1}-{y1 + 1} Regular Session'
    rows = roll_rows(bill['history'])
    by_journal = {}
    for r in rows:
        if not r['journal']:
            SKIPPED.append(f'{s} {label} {r["date"]} ({r["chamber"]}): history gives no journal page for this roll call')
            continue
        by_journal.setdefault(r['journal'].split('#')[0], []).append(r)
    out = []
    for url, rs in by_journal.items():
        body = 'House' if '/hj' in url.lower() else 'Senate'
        ch = body[0]
        rolls = journals.get(url)
        if rolls is None:
            for r in rs:
                SKIPPED.append(f'{s} {label} {r["date"]} ({body}): journal not read')
            continue
        for r, roll, why in match(label, rs, rolls):
            tag = f'{s} {label} {r["date"]} ({body}) Yeas {r["tally"]["yea"]} Nays {r["tally"]["nay"]}'
            if roll is None:
                SKIPPED.append(f'{tag}: {why}')
                continue
            why = check(roll, r['tally'])
            if why:
                SKIPPED.append(f'{tag}: {why}')
                continue
            jd = re.search(r'/(\d{4})(\d{2})(\d{2})[a-z]?\.htm', url)
            day = f'{jd[1]}-{jd[2]}-{jd[3]}' if jd else r['date']
            if r['date'] and day != r['date']:
                SKIPPED.append(f'{tag}: history date {r["date"]} differs from the journal day {day}; journal day used')
            votes = []
            for sec in ('yea', 'nay', 'abstain'):
                for nm in roll['sections'].get(sec, (0, []))[1]:
                    pk = f'{ch}{s}-{slug(nm)}'
                    people.setdefault(pk, {'name': nm, 'last_name': nm.split(',')[0].strip(), 'party': None,
                                           'district': None, 'role': 'Rep' if ch == 'H' else 'Sen'})
                    votes.append((pk, VOTE_TEXT[sec]))
            page = f' ({body} Journal page {r["journal_page"]})' if r['journal_page'] else ''
            motion = r['motion'] or 'Roll call'
            out.append({'session_name': sname, 'year_start': y1, 'year_end': y1 + 1, 'bill': label,
                        'title': bill['title'], 'bill_link': BILL.format(n=bill['number'], s=s),
                        'status': (bill['history'][-1]['action'] if bill['history'] else None),
                        'date': day, 'chamber': ch, 'committee': None,
                        'motion': f'{motion}{page}',
                        'source': url, 'votes': votes, 'passage': is_passage(r['motion']),
                        'tally': dict(roll['tally']), 'seq': roll['seq']})
    return out


def roll_call_code(page):
    """The value of the action "Roll call" in a session's action list (actionsearch.php?session=N)."""
    m = re.search(r'(?i)<option[^>]*value="(\d+)"[^>]*>\s*Roll call\s*(?=<|$)', page)
    return m[1] if m else None


def bills_with_roll_calls(f, s):
    code = roll_call_code(decode(f.get(ACTIONS.format(s=s))))
    if not code:
        raise RuntimeError('no "Roll call" action in the session\'s action list')
    url = SEARCH.format(s=s, code=code)
    for attempt in range(2):
        page = decode(f.get(url))
        if not NO_RESULT.search(page):
            return bill_list(page)
        time.sleep(60)
    raise RuntimeError('the site answered "The search could not be completed right now"')


def old_bills(session_names):
    """Bill ids of the last published file in the given sessions, so they are carried forward when a session's bill
    list could not be read this run."""
    import json
    from pipeline.votes_common import OUT
    path = OUT / f'{STATE}.json'
    if not session_names or not path.exists():
        return set()
    old = json.loads(path.read_text(encoding='utf-8'))
    return {b['bill_id'] for b in old.get('bills', []) if b.get('session_name') in session_names}


def run(today=None):
    f = Fetcher(delay=2.0, timeout=300)
    rolls, people, cache, t0 = [], {}, {}, time.monotonic()
    failed_links, failed_sessions = set(), set()
    for s, y1, y2 in sessions(today):
        sname = f'{y1}-{y2} Regular Session'
        if time.monotonic() - t0 > BUDGET:
            NOT_READ.append(f'{s} ({y1}-{y2})')
            failed_sessions.add(sname)
            print(f'SC {s}: not read this run (time budget)')
            continue
        try:
            bills = bills_with_roll_calls(f, s)
        except Exception as e:  # noqa: BLE001
            print(f'SC {s} ({y1}-{y2}): bill list failed ({e})')
            NOT_READ.append(f'{s} ({y1}-{y2}): bill list failed')
            failed_sessions.add(sname)
            continue
        matched = [b for b in bills if CANNABIS.search(b['title'])]
        with_rolls = [b for b in matched if roll_rows(b['history'])]
        got = 0
        for b in with_rolls:
            for r in roll_rows(b['history']):
                if not r['journal']:
                    continue
                url = r['journal'].split('#')[0]
                if url not in cache:
                    try:
                        cache[url] = journal_rolls(decode(f.get(url)))
                    except Exception as e:  # noqa: BLE001
                        print(f'SC journal {url}: failed ({e})')
                        failed_links.add(url)
                        cache[url] = None
            new = rolls_for(b, s, y1, cache, people)
            rolls += new
            got += len(new)
        print(f'SC {s} ({y1}-{y2}): {len(bills)} bills with a recorded vote, {len(matched)} cannabis bills, '
              f'{len(with_rolls)} with a journal-linked roll call, {got} roll calls kept, '
              f'{sum(1 for x in cache.values() if x is not None)} journals read so far', flush=True)
    for x in SKIPPED:
        print('SC skipped:', x)
    for x in NOT_READ:
        print('SC not read:', x)
    rec = record(rolls, people, f.log)
    return write(STATE, carry_forward(STATE, rec, old_bills(failed_sessions), failed_links))


def record(rolls, people, log=None):
    return build_record(
        STATE, rolls, people,
        {'name': 'South Carolina Legislature: bill histories and the House and Senate Journals (scstatehouse.gov)',
         'url': BASE + '/legislation.php', 'publisher': 'South Carolina Legislative Services Agency',
         'note': 'Floor roll calls as printed in the House and Senate Journals, matched to each bill through its '
                 'history of actions (billsearch.php). The roll call vote history pages (votehistory.php) are '
                 'disallowed by the site\'s robots.txt and are not used.',
         'retrieved_on': date.today().isoformat()},
        {'bill_match': 'official bill title names cannabis, marijuana, hemp, THC or CBD',
         'chambers': 'House and Senate floor votes', 'skipped': SKIPPED, 'sessions_not_read': NOT_READ},
        log)


if __name__ == '__main__':
    raise SystemExit(run())

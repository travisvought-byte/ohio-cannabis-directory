"""Vermont cannabis roll calls from the House and Senate Journals on the Vermont General Assembly's own website, with no
key. Writes data/state-votes/VT.json through pipeline.votes_common.build_record, so vote_pages.py builds the page. Owner
direction, December 12, 2026. Run in GitHub Actions: python -m pipeline.vt_votes  (needs poppler's pdftotext)

Source: legislature.vermont.gov. Its robots.txt (read December 21, 2026) sets Crawl-delay: 30 and disallows
/bill/loadBillDetailedStatus/, /bill/loadBillRollCalls/, /bill/loadBillRollCallDetails/ and /bill/loadBillsIntroduced/,
so the bill pages' status and roll-call tabs (filled from those addresses) are not read. votes_common.Fetcher honours
the robots rules and waits 30 seconds between requests, so a run makes about 150 requests in about 75 minutes and stops
on a time budget (BUDGET), newest biennium first.
- Bills: the "Bills Passed" lists, /bill/loadBillsPassed/<year>/house, /senate and /both (the data behind
  /bill/passed/<year>, not disallowed), give every bill passed by the House, by the Senate and by both in a biennium,
  with its official title, the date of passage and its act number. A bill counts when that title names cannabis,
  marijuana, hemp or THC (votes_common.CANNABIS).
- Journal days: /house/service/<year>/journal and /senate/service/<year>/journal link one PDF per legislative day
  (/Documents/<year>/Docs/JOURNAL/hj170104.pdf, sj...), with its date.
- Roll calls: the journals print each roll call in full. House: "The Clerk proceeded to call the roll and the question,
  Shall the bill pass?, was decided in the affirmative. Yeas, 90. Nays, 54." then "Those who voted in the affirmative
  are:" and "Those who voted in the negative are:" (names as "Surname of Town", in columns) and "Those members absent
  with leave of the House and not voting are:". Senate: "... was decided in the affirmative on a roll call, Yeas 23,
  Nays 6." then "Those Senators who voted in the affirmative were: Ashe, Balint, ..." and the same for the negative
  and for those absent and not voting. A roll call belongs to the bill whose heading ("H. 511", "S. 54.") is the last
  one printed before it; one under a resolution, a nomination or no heading is not used.
- Which journals are read: for each cannabis bill, the chamber's journal on the day the list gives for its passage
  and the legislative day before it (second reading and amendments are usually voted the day before third reading);
  for a bill passed by both, each chamber's journals counted back from the "both" date (up to WALK days) until one
  takes the bill up (concurrence, further amendment, conference report). Roll calls on any cannabis bill of the
  biennium are kept from every journal read.

Not used: the Legislature's API (/docs/api/v1/) needs a key; the Calendar & Journal full-text search
(/house/CalendarJournalSearchForm) answers 400 without a session form token, so it is not used. Special sessions (2018,
2021) are not read (no cannabis bills). Bills that never passed either chamber are not in the lists, so a floor roll
call on a bill that failed in its first chamber is not found; nor is a concurrence vote taken more than WALK days
before the "both" date.

Names are printed as the journals print them ("Ancel of Calais" in the House, surnames in the Senate); party and
district are filled later from the Open States people dataset (pipeline/party_fill.py), labeled as a secondary source.
A roll call whose names do not add up to the printed Yeas and Nays is skipped and logged rather than guessed."""
import json
import re
import shutil
import subprocess
import time
from datetime import date, datetime

from pipeline.votes_common import CANNABIS, FROM_YEAR, OUT, Fetcher, build_record, carry_forward, slug, write

STATE = 'VT'
BASE = 'https://legislature.vermont.gov'
PASSED = BASE + '/bill/loadBillsPassed/{y}/{which}'
JOURNALS = BASE + '/{body}/service/{y}/journal'
BILL_PAGE = BASE + '/bill/status/{y}/{bill}'
ROBOTS = BASE + '/robots.txt'
WALK = 6
BUDGET = 100 * 60  # seconds; at 30 seconds a request this is about 200 requests
SKIPPED, NOT_READ = [], []

JOURNAL_LINK = re.compile(r'href="(/Documents/\d{4}/Docs/JOURNAL/([hs])j\d{6}[a-z]?\.pdf)(?:\?[^"]*)?"[^>]*>\s*'
                          r'(?:\w+day,\s*)?(\w+ \d{1,2}, \d{4})', re.I)
PAGE_HEAD = re.compile(r'^\s*(?:\d+\s+)?JOURNAL OF THE (?:HOUSE|SENATE)(?:\s+\d+)?\s*$'
                       r'|^\s*(?:\d+\s+)?(?:MON|TUES|WEDNES|THURS|FRI|SATUR|SUN)DAY, [A-Z]+ \d{1,2}, \d{4}(?:\s+\d+)?\s*$'
                       r'|^\s*Printed on 100% Recycled Paper\s*$')
MARK = re.compile(r'^[ \t]*(?:(?P<bill>[HS])\.[ \t]?(?P<num>\d+)\.?[ \t]*$'
                  r'|(?P<res>J\.R\.[HS]\.|[HS]\.C\.R\.|[HS]\.R\.|J\.R\.)[ \t]?\d+\.?[ \t]*$'
                  r'|(?P<nom>The nominations? of\b))', re.M)
INLINE = re.compile(r'\bentitled:?[ \t]*\n[ \t]*(?P<bill>[HS])\.[ \t]?(?P<num>\d+)\.[ \t]+An act\b')
H_ROLL = re.compile(r'was\s+decided\s+in\s+the\s+(affirmative|negative)\.\s+Yeas,\s*(\d+)\.\s+Nays,\s*(\d+)\.')
S_ROLL = re.compile(r'on\s+a\s+roll\s+call(?:\s+required\s+by\s+the\s+Vermont\s+Constitution)?,?\s+Yeas,?\s*(\d+),?\s+'
                    r'Nays,?\s*(\d+)')
H_HEAD = re.compile(r'^\s*(?:Those|The)\s+(?:members?\s+)?(who voted in the affirmative|who voted in the negative|'
                    r'[A-Za-z ]*?not voting)\s+(?:are|is|were|was):\s*(.*)$')
S_HEAD = re.compile(r'(?:Those\s+Senators|The\s+Senator)\s+(who\s+voted\s+in\s+the\s+affirmative|who\s+voted\s+in\s+the\s+'
                    r'negative|[a-z ]*?not\s+voting)\s+(?:were|was):', re.I)
NAME = re.compile(r"^[A-Z][\w.'’-]*(?:,? [A-Z][\w.'’-]*)*,?(?: of(?: [A-Z][\w.'’-]*)*)?$")
PASSAGE = re.compile(r'(?i)^shall the bill pass\b|concur in the (house|senate) proposals? of amendment|'
                     r'committee of conference|notwithstanding|^shall the (house|senate) concur\b')


def bienniums(today=None):
    y = (today or date.today()).year
    last = y if y % 2 == 0 else y + 1
    first = FROM_YEAR + 1 if FROM_YEAR % 2 else FROM_YEAR
    return list(range(last, first - 1, -2))


def us_date(s):
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', s or '')
    return f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}' if m else None


def passed_list(raw):
    """[{bill, date, title, act}] from a loadBillsPassed answer."""
    out = []
    for row in json.loads(raw).get('data') or []:
        bill = (row.get('BillNumber') or '').strip()
        if not re.match(r'^[HS]\.\d+$', bill):
            continue
        out.append({'bill': bill, 'date': us_date(row.get('SortMeetingDate')), 'title': (row.get('Title') or '').strip(),
                    'act': (row.get('ActNo') or '').strip()})
    return out


def journal_days(page):
    """[(date, url)] for the day journals linked on a journal list page, oldest first."""
    out = {}
    for path, _kind, when in JOURNAL_LINK.findall(page):
        try:
            d = datetime.strptime(when, '%B %d, %Y').date().isoformat()
        except ValueError:
            continue
        out.setdefault(BASE + path, d)
    return sorted((d, u) for u, d in out.items())


def pdf_text(raw):
    exe = shutil.which('pdftotext')
    if not exe:
        raise RuntimeError('pdftotext is not installed')
    return subprocess.run([exe, '-layout', '-enc', 'UTF-8', '-', '-'], input=raw, capture_output=True, check=True,
                          timeout=300).stdout.decode('utf-8', 'replace')


def clean(text):
    """Journal text without page headers, footers and form feeds."""
    return '\n'.join(ln for ln in text.replace('\f', '\n').replace('\u200b', '').split('\n') if not PAGE_HEAD.match(ln))


def flat(s):
    return re.sub(r'\s+', ' ', s).strip()


def bill_at(text, pos):
    """The bill whose heading is the last one printed before pos ('H.511'), or None under a resolution or nomination.
    Headings are a bill number on a line of its own, or "... bill entitled:" followed by "H. 688. An act ..." (how the
    Senate prints a veto override); bill numbers inside messages from the other chamber are not headings."""
    marks = [(m.start(), m) for m in MARK.finditer(text, 0, pos)]
    marks += [(m.start('bill'), m) for m in INLINE.finditer(text, 0, pos)]
    if not marks:
        return None
    last = max(marks, key=lambda x: x[0])[1]
    if last.re is INLINE or last['bill']:
        return f'{last["bill"]}.{int(last["num"])}'
    return None


def bills_taken_up(text):
    """Bills with a heading of their own in a journal (the floor took them up that day)."""
    return {f'{m["bill"]}.{int(m["num"])}' for m in MARK.finditer(text) if m['bill']}


def tokens(line):
    """[(start column, text)] for the pieces of a line set two or more spaces apart."""
    return [(m.start(), m.group()) for m in re.finditer(r'\S+(?: \S+)*', line)]


def name_line(line):
    toks = tokens(line)
    if not toks or len(toks) > 4:
        return False
    for _, t in toks:
        t = t.rstrip(' *').lstrip('*')
        if len(t) > 48 or t.startswith('Rep.') or not NAME.match(t):
            return False
    return True


def house_names(lines):
    """Names in a House column block; a piece without ' of ' (a town carried to the next line) joins the name above it
    in the same column."""
    names, prev = [], []  # prev: [(column, index in names)] of the line above
    for line in lines:
        cur = []
        for col, t in tokens(line):
            t = re.sub(r'\s*\*$', '', t).lstrip('*').strip()
            if ' of ' in t or t.endswith(' of') or not prev:
                names.append(t)
                cur.append((col, len(names) - 1))
                continue
            _, i = min(prev, key=lambda p: abs(p[0] - col))
            names[i] = f'{names[i]} {t}'
            cur.append((col, i))
        prev = cur
    return names


def house_sections(after):
    """{vote text: [names]} from the lines that follow a House roll call."""
    out, key, block, started = {}, None, [], False
    lines = after.split('\n')
    i = 0
    while i < len(lines):
        line = lines[i]
        h = H_HEAD.match(line)
        if h:
            if key:
                out[key] = house_names(block)
            what = h[1]
            key = 'Yea' if 'affirmative' in what else 'Nay' if 'negative' in what else \
                  'Absent' if 'absent' in what else 'Not voting'
            block, started = [], True
            rest = h[2].strip()
            if rest and not re.match(r'(?i)none\.?$', rest):
                block.append(' ' * (len(line) - len(line.lstrip())) + rest)
        elif not line.strip():
            if started and i + 1 < len(lines) and not H_HEAD.match(lines[i + 1]) and not name_line(lines[i + 1]):
                break
        elif key and name_line(line):
            block.append(line)
        elif started:
            break
        i += 1
        if i > 400:
            break
    if key:
        out[key] = house_names(block)
    return out


def house_rolls(text):
    """House roll calls in one cleaned journal: dicts with bill, question, result, yeas, nays, votes {kind: names}."""
    out = []
    for m in H_ROLL.finditer(text):
        before = text[max(0, m.start() - 2500):m.start()]
        q = list(re.finditer(r'(?:the\s+)?question,\s', before))
        question = flat(before[q[-1].end():]) if q else ''
        question = question.rstrip(' ,')
        out.append({'bill': bill_at(text, m.start()), 'question': question, 'result': m[1],
                    'yeas': int(m[2]), 'nays': int(m[3]), 'votes': house_sections(text[m.end():m.end() + 20000])})
    return out


def senate_names(s):
    s = flat(s).rstrip('.').strip()
    if not s or re.match(r'(?i)^none$', s):
        return []
    return [n.strip().lstrip('*').strip() for n in s.split(',') if n.strip()]


def senate_rolls(text):
    """Senate roll calls in one cleaned journal: dicts with bill, question, yeas, nays, votes {kind: names}."""
    out = []
    found = list(S_ROLL.finditer(text))
    for j, m in enumerate(found):
        before = text[max(0, m.start() - 1500):m.start()]
        starts = [p.end() for p in re.finditer(r'\n[ ]{2,}(?=\S)', before)]
        para = before[starts[-1] if starts else 0:]
        q = list(re.finditer(r'question,\s', para))
        if q:
            question = flat(para[q[-1].end():])
        else:
            question = flat(re.sub(r'^\s*Thereupon,\s*', '', para))
        question = re.sub(r',?\s*(?:which\s+)?was\s+(?:decided\s+in\s+the\s+(?:affirmative|negative)|agreed\s+to)\s*$', '',
                          question)
        question = question.rstrip(' ,')
        tail = text[m.end():min(m.end() + 6000, found[j + 1].start() if j + 1 < len(found) else len(text))]
        votes, heads = {}, list(S_HEAD.finditer(tail))
        for i, h in enumerate(heads):
            what = flat(h[1]).lower()
            key = 'Yea' if 'affirmative' in what else 'Nay' if 'negative' in what else \
                  'Absent' if 'absent' in what else 'Not voting'
            if key in votes:
                break
            end = heads[i + 1].start() if i + 1 < len(heads) else len(tail)
            body = tail[h.end():end]
            stop = re.search(r'\.\s*(?:\n|$)', body)
            votes[key] = senate_names(body[:stop.start()] if stop else body)
        out.append({'bill': bill_at(text, m.start()), 'question': question, 'yeas': int(m[1]), 'nays': int(m[2]),
                    'votes': votes})
    return out


def session_of(y):
    return f'{y - 1}-{y} Session'


def to_rolls(chamber, rcs, bills, y, url, day, people, seq0=0):
    """votes_common roll dicts for the roll calls on cannabis bills (bills: {'H.511': {title, act}})."""
    out = []
    sname = session_of(y)
    word = 'House' if chamber == 'H' else 'Senate'
    for i, rc in enumerate(rcs):
        if rc['bill'] not in bills:
            continue
        yes, no = rc['votes'].get('Yea', []), rc['votes'].get('Nay', [])
        if len(yes) != rc['yeas'] or len(no) != rc['nays']:
            SKIPPED.append(f'{word} {day} {rc["bill"]}: printed {rc["yeas"]}-{rc["nays"]}, names {len(yes)}-{len(no)} '
                           f'({url})')
            continue
        votes = []
        for kind in ('Yea', 'Nay', 'Absent', 'Not voting'):
            for nm in rc['votes'].get(kind, []):
                pk = f'{chamber}{y}-{slug(nm)}'
                last = re.split(r',| of ', nm)[0].strip()
                people.setdefault(pk, {'name': nm, 'last_name': last, 'party': None, 'district': None,
                                       'role': 'Rep' if chamber == 'H' else 'Sen'})
                votes.append((pk, kind))
        q = rc['question'] or 'Roll call'
        info = bills[rc['bill']]
        tally = {'yea': rc['yeas'], 'nay': rc['nays']}
        out.append({'session_name': sname, 'year_start': y - 1, 'year_end': y, 'bill': rc['bill'],
                    'title': info.get('title') or '', 'bill_link': BILL_PAGE.format(y=y, bill=rc['bill']),
                    'status': f'Act {info["act"]}' if info.get('act') else None, 'date': day, 'chamber': chamber,
                    'committee': None, 'motion': q[0].upper() + q[1:], 'source': url, 'votes': votes,
                    'passage': bool(PASSAGE.search(q)) and not re.search(r'(?i)^shall the (bill|amendment) be', q),
                    'result': rc.get('result'), 'tally': tally, 'seq': seq0 + i})
    return out


def plan(days, lists):
    """Journal reads for one biennium. days: {'H': [(date, url)], 'S': [...]}; lists: {'house'|'senate'|'both':
    {bill: date}}. Returns (fixed [(chamber, date, url)], walks [(bill, chamber, [(date, url) newest first])])."""
    fixed, walks = [], []

    def upto(ch, d):
        return [x for x in days[ch] if x[0] <= d]

    for which, ch in (('house', 'H'), ('senate', 'S')):
        for bill, d in sorted(lists.get(which, {}).items()):
            if not d:
                continue
            for dd, u in upto(ch, d)[-2:]:
                fixed.append((ch, dd, u))
    for bill, d in sorted(lists.get('both', {}).items()):
        if not d:
            continue
        for ch in ('H', 'S'):
            walks.append((bill, ch, list(reversed(upto(ch, d)[-WALK:]))))
    seen, uniq = set(), []
    for f in fixed:
        if f[2] not in seen:
            seen.add(f[2])
            uniq.append(f)
    return uniq, walks


def old_bill_ids(sessions):
    path = OUT / f'{STATE}.json'
    if not sessions or not path.exists():
        return set()
    old = json.loads(path.read_text(encoding='utf-8'))
    return {b['bill_id'] for b in old.get('bills', []) if b.get('session_name') in sessions}


def run(today=None):
    f = Fetcher(delay=30, timeout=180)
    rolls, people, t0 = [], {}, time.monotonic()
    failed_links, not_read_sessions = set(), set()
    for y in bienniums(today):
        sname = session_of(y)
        if time.monotonic() - t0 > BUDGET:
            NOT_READ.append(sname)
            not_read_sessions.add(sname)
            print(f'VT {sname}: not read this run (time budget)', flush=True)
            continue
        lists, bills = {}, {}
        try:
            for which in ('house', 'senate', 'both'):
                rows = passed_list(f.get(PASSED.format(y=y, which=which)))
                lists[which] = {r['bill']: r['date'] for r in rows if CANNABIS.search(r['title'])}
                for r in rows:
                    if CANNABIS.search(r['title']):
                        bills.setdefault(r['bill'], {'title': r['title'], 'act': r['act']})
            days = {ch: journal_days(f.text(JOURNALS.format(body=body, y=y)))
                    for ch, body in (('H', 'house'), ('S', 'senate'))}
        except Exception as e:  # noqa: BLE001
            print(f'VT {sname}: lists failed ({e})', flush=True)
            not_read_sessions.add(sname)
            continue
        fixed, walks = plan(days, lists)
        cache, got = {}, 0

        def read(ch, d, url):
            if url in cache:
                return cache[url]
            try:
                text = clean(pdf_text(f.get(url)))
            except Exception as e:  # noqa: BLE001
                print(f'VT journal {url} failed ({e})', flush=True)
                failed_links.add(url)
                cache[url] = None
                return None
            rcs = house_rolls(text) if ch == 'H' else senate_rolls(text)
            new = to_rolls(ch, rcs, bills, y, url, d, people, seq0=len(cache) * 100)
            cache[url] = {'taken_up': bills_taken_up(text), 'rolls': new}
            print(f'VT {"House" if ch == "H" else "Senate"} {d}: {len(rcs)} roll calls, {len(new)} on cannabis bills',
                  flush=True)
            return cache[url]

        stopped = False
        for ch, d, url in fixed:
            if time.monotonic() - t0 > BUDGET + 5 * 60:
                stopped = True
                break
            read(ch, d, url)
        for bill, ch, cands in walks:
            if stopped or time.monotonic() - t0 > BUDGET + 5 * 60:
                stopped = True
                break
            for d, url in cands:
                got_day = read(ch, d, url)
                if got_day and bill in got_day['taken_up']:
                    break
        if stopped:
            NOT_READ.append(f'{sname} (some journal days)')
            print(f'VT {sname}: stopped early (time budget)', flush=True)
        for v in cache.values():
            if v:
                rolls += v['rolls']
                got += len(v['rolls'])
        print(f'VT {sname}: {len(bills)} cannabis bills passed a chamber ({", ".join(sorted(bills)) or "none"}), '
              f'{len(cache)} journals read, {got} roll calls', flush=True)
    for s in SKIPPED:
        print('VT skipped (names do not match printed totals):', s)
    rec = record(rolls, people, f.log)
    return write(STATE, carry_forward(STATE, rec, old_bill_ids(not_read_sessions), failed_links))


def record(rolls, people, log=None):
    return build_record(
        STATE, rolls, people,
        {'name': 'Vermont General Assembly: House and Senate Journals (legislature.vermont.gov)',
         'url': BASE + '/house/service/2026/journal', 'publisher': 'Vermont General Assembly', 'robots': ROBOTS,
         'note': 'Floor roll calls as printed in the daily House and Senate Journals, for bills on the Legislature\'s '
                 '"Bills Passed" lists. The site\'s robots.txt closes the bill pages\' status and roll-call data, so the '
                 'journals are the source; it asks for 30 seconds between requests, so only the journal days around '
                 'each cannabis bill\'s passage are read.',
         'retrieved_on': date.today().isoformat()},
        {'bill_match': 'official title on the Bills Passed lists names cannabis, marijuana, hemp or THC',
         'chambers': 'House and Senate floor votes', 'journal_days': 'the day of passage in each chamber and the '
         'legislative day before it; for bills passed by both, each chamber\'s days back from final passage (up to '
         f'{WALK}) until the bill is taken up',
         'skipped': SKIPPED, 'sessions_not_read': NOT_READ},
        log)


if __name__ == '__main__':
    raise SystemExit(run())

"""Wyoming cannabis roll calls from the Wyoming Legislature's own public site (Legislative Service Office), with no
account, key or terms. Writes data/state-votes/WY.json through pipeline.votes_common. Owner direction, December 12,
2026: "Add votes for all states". Run in GitHub Actions: python -m pipeline.wy_votes

Pages read:
- Bill list: https://web.wyoleg.gov/LsoService/api/BillInformation?$filter=Year eq <year>&... , the JSON list the
  wyoleg.gov bill pages load, one call per year from 2017 on. Each bill carries its number, catch title
  (shortTitle), sponsor, last action and status. A bill is opened when its catch title names cannabis, marijuana,
  hemp, THC or CBD (votes_common.CANNABIS).
- Bill digest: https://wyoleg.gov/<year>/Digest/<bill>.pdf, the Legislature's own digest of the bill. It prints the
  full "AN ACT relating to ..." title and every action by date; each recorded vote follows its action as a
  "ROLL CALL" block naming the members by vote ("Ayes: Representative(s) ...", "Nays: ...", "Excused: ...",
  "Absent: ...", "Conflicts: ...") and closing with the printed totals ("Ayes 60 Nays 0 Excused 0 Absent 0
  Conflicts 0"). Read as layout text with poppler's pdftotext.

Floor votes only: a roll call is kept when its action is a House or Senate floor action ("H 3rd Reading:Passed
60-0-0-0-0", "S Introduced and Referred to ...", "H Concur:Passed ...", a committee-of-the-whole amendment), and only
when the names parsed for each vote add up to the printed totals; otherwise it is skipped and logged. Committee roll
calls ("H01 - Judiciary:Recommend Do Pass ...") are printed in the digest too but are not included. "Conflicts"
(members who declared a conflict and did not vote) is recorded as Abstain. A bill's title is its catch title from
the list; the digest's full "AN ACT relating to ..." title is kept as act_title on the bill. Members are named by
surname as the digest prints them (with the initial or first name the digest adds where two share a surname); the
titles "President" and "Speaker" are dropped from the name. Where an addition can only be told from another roll
call ("Larsen, Lloyd, Locke"), all of a run's digests are read first and the additions found in roll calls that
matched their totals are used for the same chamber and legislature. Party and district are not printed in the
digest and are left blank (filled later from Open States, a secondary source).

Each year is its own session: odd years are the General Session, even years the Budget Session. Bills the list marks
with a special session value are named "<year> Special Session"; their digest is looked for at the same address and
logged if missing.

robots.txt: https://wyoleg.gov/robots.txt and https://web.wyoleg.gov/robots.txt both answer 404 (no rules), checked
December 21, 2026; requests are spaced a second apart. About 10 list calls plus one digest per cannabis bill
(roughly 5-12 a year), so a run takes a few minutes. Not used: the LsoService bill detail calls under wyoleg.gov
(answered 404 and, on December 13, HTTP 500); the digest already holds the votes."""
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import date

from pipeline import votes_common as vc

STATE = 'WY'
API = 'https://web.wyoleg.gov/LsoService/api/BillInformation'
LIST = (API + '?$filter=Year%20eq%20{year}&$orderby=BillNum&state=All&billType=All&committee=All&legislator=All'
        '&topic=All')
DIGEST = 'https://wyoleg.gov/{year}/Digest/{bill}.pdf'
BILL_PAGE = 'https://wyoleg.gov/Legislation/{year}/{bill}'
BILL_NO = re.compile(r'^([A-Z]+?)0*(\d+)$')
ACTION = re.compile(r'^\s*(\d{1,2})/(\d{1,2})/(\d{4})\s+(.+?)\s*$')
FLOOR = re.compile(r'^([HS])\s+(.+)$')  # "H 3rd Reading:Passed ..."; committees read "H01 - Judiciary:..."
ROLL_HEAD = re.compile(r'^\s*ROLL CALL\s*$')
LIST_LINE = re.compile(r'^\s*(Ayes|Nays|Excused|Absent|Conflicts):\s*(?:Representatives?|Senators?)(?:\(s\))?\s+(.*)$')
TOTALS = re.compile(r'^\s*Ayes\s+(\d+)\s+Nays\s+(\d+)\s+Excused\s+(\d+)\s+Absent\s+(\d+)\s+Conflicts\s+(\d+)\s*$')
VOTE_OF = {'Ayes': 'Yea', 'Nays': 'Nay', 'Excused': 'Excused', 'Absent': 'Absent', 'Conflicts': 'Abstain'}
TALLY_KEY = {'Ayes': 'yea', 'Nays': 'nay', 'Excused': 'excused', 'Absent': 'absent', 'Conflicts': 'conflicts'}
TITLES = re.compile(r'^(President|Speaker|Vice President|Majority Floor Leader|Minority Floor Leader)\s+')
AMENDMENT = re.compile(r'\b([HS][BFJR]\d{4}[A-Z0-9]+)/(ADOPTED|FAILED)\b')
ACT_TITLE = re.compile(r'(?s)\n\s*(AN ACT\b.*?)\n\s*\n')
SKIPPED, NOT_READ = [], []


def pdf_text(raw):
    exe = shutil.which('pdftotext')
    if not exe:
        raise RuntimeError('pdftotext is not installed')
    return subprocess.run([exe, '-layout', '-enc', 'UTF-8', '-', '-'], input=raw, capture_output=True, check=True,
                          timeout=300).stdout.decode('utf-8', 'replace')


def years(today=None):
    return list(range((today or date.today()).year, vc.FROM_YEAR - 1, -1))


def session_name(year, special=None):
    if special not in (None, '', 0, '0'):
        return f'{year} Special Session'
    return f'{year} General Session' if year % 2 else f'{year} Budget Session'


def label(bill):
    m = BILL_NO.match(bill)
    return f'{m[1]} {int(m[2])}' if m else bill


def cannabis_bills(listing):
    """[(billNum, catch title, bill dict)] for bills whose catch title names cannabis, from the year's JSON list."""
    data = json.loads(listing) if isinstance(listing, (str, bytes)) else listing
    out = []
    for b in data:
        title = re.sub(r'\s+', ' ', b.get('shortTitle') or '').strip()
        if b.get('billNum') and vc.CANNABIS.search(title):
            out.append((b['billNum'], title, b))
    return out


def act_title(text):
    m = ACT_TITLE.search(text)
    return re.sub(r'\s+', ' ', m[1]).strip() if m else None


def _key(name):
    return re.sub(r'[^a-z]', '', name.lower())


def split_names(chunks, known=()):
    """{vote word: [names]} from the joined name text of each list. The digest separates members with commas and adds
    an initial or first name after the surname where two members' names are alike ("Campbell, K", "Burkhart, Jr",
    "Zwonitzer, Dan", "Larsen, Lloyd"). Each list is in alphabetical order as printed, so a token is read as such an
    addition when it is two letters or fewer (or Jr/Sr), when it follows a surname the roll call prints more than once,
    or when it falls out of the alphabetical order of the names around it, or when the pair was read that way in
    another roll call of the same chamber and legislature that matched its totals (known). A wrong reading changes
    the count, and the count must match the printed total, so a doubtful list is skipped rather than kept."""
    raw = {}
    for word, text in chunks.items():
        text = re.sub(r'\s+', ' ', text)
        text = re.sub(r'([A-Za-z])- ([A-Za-z])', r'\1-\2', text)  # a name broken across lines: "Rodriguez- Williams"
        raw[word] = [t.strip() for t in text.split(',') if t.strip()]
    counts = Counter(_key(t) for toks in raw.values() for t in toks)
    out = {}
    for word, toks in raw.items():
        short = [len(t) <= 2 or t in ('Jr', 'Sr', 'II', 'III') for t in toks]
        names = []
        for i, t in enumerate(toks):
            if not names:
                names.append(t)
                continue
            prev = names[-1].split(',')[0]
            nxt = next((toks[j] for j in range(i + 1, len(toks)) if not short[j]), None)
            if counts[_key(t)] > 1 and not short[i]:
                qualifier = False  # a surname the roll call prints more than once ("Zwonitzer")
            else:
                qualifier = (short[i] or counts[_key(prev)] > 1 or _key(t) < _key(prev) or f'{names[-1]}, {t}' in known
                             or (nxt is not None and _key(t) > _key(nxt)))
            if qualifier and ',' not in names[-1]:
                names[-1] = f'{names[-1]}, {t}'
            else:
                names.append(t)
        out[word] = [TITLES.sub('', n).strip() for n in names]
    return out


def roll_calls(text):
    """[{'month','day','year','action','lists','totals','seq'}] for every ROLL CALL block, tied to the dated action
    line above it."""
    lines = text.splitlines()
    out, last, i = [], None, 0
    while i < len(lines):
        m = ACTION.match(lines[i])
        if m:
            last = (int(m[1]), int(m[2]), int(m[3]), m[4])
        if ROLL_HEAD.match(lines[i]):
            chunks, word, totals, j = {}, None, None, i + 1
            while j < len(lines) and j < i + 80:
                ln = lines[j]
                t = TOTALS.match(ln)
                if t:
                    totals = dict(zip(('Ayes', 'Nays', 'Excused', 'Absent', 'Conflicts'), map(int, t.groups())))
                    break
                lm = LIST_LINE.match(ln)
                if lm:
                    word = lm[1]
                    chunks[word] = lm[2]
                elif ACTION.match(ln):
                    break
                elif word and ln.strip():
                    chunks[word] += ' ' + ln.strip()
                j += 1
            out.append({'when': last, 'chunks': chunks, 'totals': totals, 'seq': len(out) + 1})
            i = j
        i += 1
    return out


def roll_for(year, bill, title, rc, people, special=None, act=None, status=None, known=None, log=True):
    """The roll call as a votes_common roll, or None (a committee vote, or logged in SKIPPED when log is set).
    known: {(chamber, first year of the legislature): set of qualified names}, read and added to."""
    skipped = SKIPPED if log else []
    sname = session_name(year, special)
    where = f'{sname} {label(bill)} roll call {rc["seq"]}'
    if not rc['when']:
        skipped.append(f'{where}: no dated action above the roll call')
        return None
    month, day, yr, action = rc['when']
    fl = FLOOR.match(action)
    if not fl:
        return None  # a committee roll call: not included
    ch, motion = fl[1], fl[2]
    if not rc['totals']:
        skipped.append(f'{where} ({action}): printed totals not found')
        return None
    biennium = year if year % 2 else year - 1
    known = {} if known is None else known
    names = split_names(rc['chunks'], known.get((ch, biennium), ()))
    counts = {w: len(names.get(w, [])) for w in rc['totals']}
    if counts != rc['totals']:
        skipped.append(f'{where} ({action}): names parsed {counts} do not match the printed totals {rc["totals"]}')
        return None
    try:
        when = date(yr, month, day).isoformat()
    except ValueError:
        skipped.append(f'{where}: date not readable')
        return None
    known.setdefault((ch, biennium), set()).update(n for ns in names.values() for n in ns if ', ' in n)
    votes = []
    for word, ns in names.items():
        for n in ns:
            pk = f'{ch}{biennium}-{vc.slug(n)}'
            people.setdefault(pk, {'name': n, 'last_name': n.split(',')[0], 'party': None, 'district': None,
                                   'role': 'Rep' if ch == 'H' else 'Sen'})
            votes.append((pk, VOTE_OF[word]))
    am = AMENDMENT.search(motion)
    if am:
        passed = am[2] == 'ADOPTED'
    elif re.search(r':\s*Passed\b', motion):
        passed = True
    elif re.search(r':\s*Failed\b', motion):
        passed = False
    else:
        passed = None
    passage = not am and bool(re.search(r'(?i)3rd Reading|Concur|JCC|Conference|Override', motion))
    return {'session_name': sname, 'year_start': year, 'year_end': year, 'bill': label(bill),
            'title': title, 'act_title': act, 'bill_link': BILL_PAGE.format(year=year, bill=bill),
            'status': status, 'date': when, 'chamber': ch, 'committee': None, 'motion': motion,
            'source': DIGEST.format(year=year, bill=bill), 'votes': votes, 'passage': passage, 'passed': passed,
            'tally': {TALLY_KEY[k]: v for k, v in rc['totals'].items()}, 'seq': rc['seq']}


def collect(pending, people):
    """Roll calls from [(year, bill, title, rc, special, act, status)]. A first pass learns the qualified names
    ("Larsen, Lloyd") from roll calls that match their totals; a second pass reads every roll call with them."""
    known = {}
    for p in pending:
        roll_for(*p[:3], p[3], {}, *p[4:], known=known, log=False)
    out = []
    for p in pending:
        r = roll_for(*p[:3], p[3], people, *p[4:], known=known)
        if r:
            out.append(r)
    return out


def run():
    f = vc.Fetcher(delay=1.0, timeout=120)
    rolls, people, pending, counted = [], {}, [], {}
    for year in years():
        try:
            picked = cannabis_bills(f.text(LIST.format(year=year)))
        except Exception as e:  # noqa: BLE001
            NOT_READ.append(f'{year}: bill list not read ({e})')
            print(f'WY {year}: bill list not read ({e})')
            continue
        for bill, title, b in picked:
            try:
                text = pdf_text(f.get(DIGEST.format(year=year, bill=bill)))
            except Exception as e:  # noqa: BLE001
                SKIPPED.append(f'{year} {label(bill)}: digest not read ({e})')
                continue
            act = act_title(text)
            pending += [(year, bill, title, rc, b.get('specialSessionValue'), act, b.get('lastAction'))
                        for rc in roll_calls(text)]
        counted[year] = len(picked)
    rolls += collect(pending, people)
    for year, n in counted.items():
        print(f'WY {year}: {n} cannabis bills, {sum(r["year_start"] == year for r in rolls)} floor roll calls')
    for s in NOT_READ:
        print('WY not read:', s)
    for s in SKIPPED:
        print('WY skipped:', s)
    return vc.write(STATE, record(rolls, people, f.log))


def record(rolls, people, log=None):
    rec = vc.build_record(
        STATE, rolls, people,
        {'name': 'Wyoming Legislature (Legislative Service Office): bill list and bill digests',
         'url': 'https://wyoleg.gov/', 'publisher': 'Wyoming Legislature, Legislative Service Office',
         'note': 'Each bill’s digest on wyoleg.gov prints every action by date and, for recorded votes, the members '
                 'by vote with the printed totals. Members are named by surname as the digest prints them. Party is '
                 'not printed there; where shown it comes from the Open States people dataset (secondary).',
         'retrieved_on': date.today().isoformat()},
        {'bill_match': 'Catch title (shortTitle) in the Legislature’s bill list names cannabis, marijuana, hemp, THC '
                       'or CBD',
         'chambers': 'House and Senate floor votes (committee roll calls in the digest are not included)',
         'passage': 'Third reading, concurrence and conference committee report votes; amendment and introduction '
                    'votes are not passage votes.',
         'vote_codes': 'Ayes -> Yea, Nays -> Nay, Excused -> Excused, Absent -> Absent, Conflicts -> Abstain.',
         'skipped': SKIPPED, 'not_read': NOT_READ},
        log)
    acts = {f'{STATE}|{r["session_name"]}|{r["bill"]}': r.get('act_title') for r in rolls}
    for b in rec['bills']:
        b['act_title'] = acts.get(b['bill_id'])  # the digest's full "AN ACT relating to ..." title
    return rec


if __name__ == '__main__':
    sys.exit(run())

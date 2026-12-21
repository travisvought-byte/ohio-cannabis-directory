"""Maine cannabis roll calls from the Maine Legislature's own pages and files on legislature.maine.gov (House Clerk and
Secretary of the Senate), with no key or account. Writes data/state-votes/ME.json through
pipeline.votes_common.build_record, so vote_pages.py builds the page. Owner direction, December 12, 2026. Run in GitHub
Actions: python -m pipeline.me_votes

robots.txt (https://legislature.maine.gov/robots.txt, checked Dec 21, 2026) disallows only /bills/default_ps.asp,
/legis/bills/default_ps.asp, /bills/search_ps.asp, /legis/bills/search_ps.asp, /LawMakerWeb and /legis/LawMakerWeb, and
sets no Crawl-delay; the Fetcher checks it on every request and waits 1 second between requests. Legislatures are read
newest first (133rd to 128th; the 128th, 2017-2018, is the first from FROM_YEAR) and the run stops on a time budget.

House (pages on legislature.maine.gov/house):
- Roll call index, /house/house/Documents/RollCalls?Legislature=<n>: one row per House roll call with its number, date,
  paper (LD 1719, HP 96 ...), the paper's official title and the motion. A roll call counts when its title names
  cannabis, marijuana, hemp or THC (votes_common.CANNABIS).
- 131st Legislature on: the roll call sheets, one PDF per vote, listed at /house/house/Documents/RollCallPDF?Legislature=<n>
  (e.g. /house/Repository/Documents/132/RollCalls/028.423.132S1.pdf). Each prints the number, LD, date, motion, the
  totals (YES, NO, NV, EXC DAY, EXC VOTE, RES, VACANT), the result and every member as "Y Abdi, M.H." (Y yes, N no,
  X not voting, E excused). The sheet's number, paper and date must match the index row.
- 128th to 130th Legislatures (no sheets are published for them): the daily Journal and Legislative Record, listed at
  /house/house/Documents/LegislativeRecord?Legislature=<n> (file names end in the session date). The record of the vote's
  date is read with pdftotext -layout, its two text columns are split apart and "ROLL CALL NO. 653V / YEA - ... /
  NAY - ... / ABSENT - ... / EXCUSED - ... / Yes, 109; No, 39; Absent, 3; Excused, 0." is read.

Senate (pages on legislature.maine.gov linked from /records/roll-calls and /senate/senate-record/9413):
- Roll call pages per Legislature (/131st-roll-calls, /records/128th-roll-calls ...): one line per roll call with its
  number, date, paper, title and motion; cannabis papers are picked by title as for the House.
- 131st Legislature on: each line links a roll call sheet (/uploads/visual_edit/roll-call-357-ld-544.pdf) that prints
  the totals (YEA, NAY, ABSENT, EXCUSED), the result and two blocks of "Surname  X" rows under the heads
  "Yea Nay Abs Exc"; see parse_senate_sheet for how the marks are read.
- 128th to 130th Legislatures: the 128th's and 130th's lines link LawMakerWeb (closed by robots.txt) and the 129th's
  sheets are use_record images without text, so the vote is read from the daily Senate Record (listed on the
  Legislature's Senate Records page, file names carry the date): "ROLL CALL (#4) / YEAS: Senators: ... / NAYS: ... /
  EXCUSED: Senator: DION / 33 Senators having voted in the affirmative and No Senator having voted in the negative,
  with 2 Senators being excused ...".

A roll call is kept only when the member names read add up to every total the source prints; otherwise it is skipped
and listed in SKIPPED (printed in the run log and kept in the file's rules). Party and district are not printed in
these files and are left blank. Bill links go to the Legislature's bill page (/legis/bills/display_ps.asp?LD=<n>&snum=<n>).

Not used, and why:
- LawMakerWeb (the index's "View" links, the 128th and 130th Senate roll call links, bill summaries) is closed by
  robots.txt on legislature.maine.gov and is not read on www.mainelegislature.org either.
- Committee votes are not published member by member in these files.
Needs pdftotext (poppler-utils)."""
import argparse
import html as _html
import re
import shutil
import subprocess
import sys
import time
from collections import defaultdict
from datetime import date, timedelta

from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, carry_forward, slug, write

STATE = 'ME'
SITE = 'https://legislature.maine.gov'
INDEX = SITE + '/house/house/Documents/RollCalls?Legislature={leg}'
PDF_LIST = SITE + '/house/house/Documents/RollCallPDF?Legislature={leg}'
RECORD_LIST = SITE + '/house/house/Documents/LegislativeRecord?Legislature={leg}'
LEGISLATURES = (133, 132, 131, 130, 129, 128)  # newest first; the 128th is 2017-2018
SHEETS_FROM = 131  # roll call sheets (PDF per vote) exist from the 131st Legislature on
BUDGET = 45 * 60  # seconds; the pull job (all pullers) stops at 120 minutes; a full run is about 10 minutes
SKIPPED = []
NOT_READ = []
SHEET_CODES = {'Y': 'Yea', 'N': 'Nay', 'X': 'Not voting', 'E': 'Excused'}
RECORD_LABELS = {'YEA': 'Yea', 'NAY': 'Nay', 'ABSENT': 'Absent', 'EXCUSED': 'Excused'}
# Final-action motions in the House index: enactment, passage, veto reconsideration (override) and concurrence.
ME_PASSAGE = re.compile(r'\benact|\bengross|\bveto\b|\boverr?ide\b|final passage|^\s*passage\b|concur', re.I)
ME_NOT_PASSAGE = re.compile(r'\bindef|\btable\b|\bcommit\b|\badopt\b|\binsist\b|\b[HS][A-Z]?S?-\d|'
                            r'reconsider(?!ation\s*-\s*veto)', re.I)
SENATE_ROLLS = SITE + '/records/roll-calls'
SENATE_RECORDS = SITE + '/senate/senate-record/9413'


def ordinal(n):
    return f'{n}{"th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")}'


def session_of(leg):
    y = 2 * leg + 1761  # the 128th Legislature's regular sessions were held in 2017 and 2018
    return f'{ordinal(leg)} Legislature ({y}-{y + 1})', y, y + 1


def pdf_text(raw):
    exe = shutil.which('pdftotext')
    if not exe:
        raise RuntimeError('pdftotext is not installed')
    return subprocess.run([exe, '-layout', '-enc', 'UTF-8', '-', '-'], input=raw, capture_output=True, check=True,
                          timeout=180).stdout.decode('utf-8', 'replace')


def is_me_passage(motion):
    m = motion or ''
    return bool(ME_PASSAGE.search(m)) and not ME_NOT_PASSAGE.search(m)


# ---- the House roll call index -------------------------------------------------------------------------------------

def _cell(html):
    return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', html))).strip()


def parse_index(html):
    """[{rc, date, paper, title, motion}] from the House roll call index page."""
    body = html.split('<tbody', 1)[-1]
    out = []
    for row in re.findall(r'<tr[^>]*>(.*?)</tr>', body, re.S):
        cells = re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)
        if len(cells) < 5:
            continue
        rc, when, paper = _cell(cells[0]), _cell(cells[1]), _cell(cells[2])
        t = re.search(r'title="([^"]*)"', cells[3])
        title = re.sub(r'\s+', ' ', _html.unescape(t[1])).strip() if t else _cell(cells[3])
        d = re.fullmatch(r'(\d{1,2})/(\d{1,2})/(\d{4})', when)
        if not rc.isdigit() or not d:
            continue
        pm = re.fullmatch(r'([A-Z]{2,3})\s*0*(\d+)', paper)
        out.append({'rc': int(rc), 'date': f'{d[3]}-{int(d[1]):02d}-{int(d[2]):02d}',
                    'paper': f'{pm[1]} {int(pm[2])}' if pm else paper, 'title': title, 'motion': _cell(cells[4])})
    return out


def bill_link(paper, leg):
    m = re.fullmatch(r'LD (\d+)', paper or '')
    return f'{SITE}/legis/bills/display_ps.asp?LD={m[1]}&snum={leg}' if m else None


# ---- roll call sheets (131st Legislature on) -----------------------------------------------------------------------

def sheet_links(html, leg):
    """{roll call number: sheet url} from the Roll Call PDFs page of one Legislature."""
    out = {}
    for href in re.findall(r'href="([^"]+\.pdf)"', html, re.I):
        m = re.search(r'/RollCalls/(\d+)\.(\d+)\.(\d+)([RS]\d+)\.pdf$', href, re.I)
        if not m or int(m[3]) != leg:  # the 132nd page also lists the 133rd's first sheet
            continue
        out[int(m[2])] = SITE + href if href.startswith('/') else href
    return out


SHEET_TOTALS = re.compile(r'YES:\s*(\d+)\s+NO:\s*(\d+)\s+NV:\s*(\d+)\s+EXC DAY:\s*(\d+)\s+EXC VOTE:\s*(\d+)'
                          r'(?:\s+RES:\s*(\d+))?\s+VACANT:\s*(\d+)\s+MOTION:\s*([A-Z]+)')
CODE_TOKEN = re.compile(r'([YNXE])(?:\s+(\S.*))?')


def _looks_name(s):
    return bool(re.match(r"(?:Mr\.|Madam)\s+Speaker$|[A-Z][A-Za-z'’\-]+(?:\s[A-Z][A-Za-z'’\-]+)*,", s))


def parse_sheet(text):
    """One House roll call sheet: (roll, problem)."""
    head = re.search(r'ROLL CALL NO\.\s*(\d+)', text)
    tot = SHEET_TOTALS.search(text)
    if not head or not tot:
        return None, 'no roll call number or totals line'
    when = re.search(r'DATE:\s*(\d{1,2})/(\d{1,2})/(\d{4})', text)
    paper = re.search(r'^\s*([A-Z]{2,3})\s+(\d+)\s{2,}(\S.*)$', text[:tot.start()], re.M)
    motion = re.search(r'MOTION:\s*(.*?)\s{2,}VOTES REQUIRED:\s*(\d+)', text)
    sess = re.search(r'(First|Second|Third)\s+(Regular|Special)\s+Session', text)
    entries, problem = [], None
    body = text[tot.end():]
    stop = re.search(r'^\s*EXCUSED DAY:', body, re.M)
    for ln in (body[:stop.start()] if stop else body).splitlines():
        toks = [t for t in re.split(r'\s{2,}', ln.strip()) if t]
        if not toks:
            continue
        pending, found = None, False
        for tok in toks:
            m = CODE_TOKEN.fullmatch(tok)
            if m and (m[2] is None or _looks_name(m[2])):
                if m[2]:
                    entries.append([m[1], m[2]])
                    pending = None
                else:
                    pending = m[1]
                found = True
            elif pending and _looks_name(tok):
                entries.append([pending, tok])
                pending, found = None, True
            else:  # a name the sheet wrapped onto the next line ("Schmersal-Burgess," / "T.L.")
                open_ = [e for e in entries if e[1].endswith(',')]
                if open_ and not found and re.fullmatch(r'[A-Z][A-Za-z.\s]*', tok):
                    open_[0][1] += ' ' + tok
                else:
                    problem = problem or f'unreadable text in the vote list: {tok!r}'
        if pending:
            problem = problem or f'vote code {pending} without a name'
    if not entries:
        return None, 'no vote entries'
    tally = {'yes': int(tot[1]), 'no': int(tot[2]), 'nv': int(tot[3]), 'exc_day': int(tot[4]), 'exc_vote': int(tot[5]),
             'res': int(tot[6]) if tot[6] else 0, 'vacant': int(tot[7])}
    count = defaultdict(int)
    for c, _ in entries:
        count[c] += 1
    for code, key in (('Y', 'yes'), ('N', 'no'), ('X', 'nv')):
        if count[code] != tally[key]:
            problem = problem or f'{key.upper()}: printed {tally[key]}, read {count[code]}'
    if count['E'] != tally['exc_day'] + tally['exc_vote'] + tally['res']:
        problem = problem or (f"EXC DAY + EXC VOTE + RES: printed {tally['exc_day'] + tally['exc_vote'] + tally['res']}, "
                              f"read {count['E']}")
    if tally['exc_vote'] or tally['res']:
        problem = problem or 'excused or restricted votes printed; the sheet does not mark them apart from excused days'
    if problem:
        return None, problem
    if not when:
        return None, 'no date'
    return {'rc': int(head[1]), 'date': f'{when[3]}-{int(when[1]):02d}-{int(when[2]):02d}',
            'paper': f'{paper[1]} {int(paper[2])}' if paper else None, 'short_title': paper[3].strip() if paper else None,
            'motion': motion[1].strip() if motion else None, 'votes_required': int(motion[2]) if motion else None,
            'result': tot[8], 'session': f'{sess[1]} {sess[2]} Session' if sess else None, 'tally': tally,
            'votes': [(name.strip(), SHEET_CODES[c]) for c, name in entries]}, None


def sheet_person(printed, leg):
    if re.fullmatch(r'(Mr\.|Madam)\s+Speaker', printed):
        return f'H{leg}-speaker', {'name': f'Speaker of the House ({ordinal(leg)} Legislature)', 'last_name': None,
                                   'party': None, 'district': None, 'role': 'Rep'}
    last, _, first = printed.partition(',')
    return f'H-{slug(last)}-{slug(first)}', {'name': printed, 'last_name': last.strip(), 'party': None,
                                             'district': None, 'role': 'Rep'}


# ---- the Journal and Legislative Record (128th to 130th Legislatures) ----------------------------------------------

def record_links(html, leg):
    """{'YYYY-MM-DD': [record urls]} from the Legislative Records page of one Legislature."""
    out = defaultdict(list)
    for href in re.findall(r'href="([^"]+\.pdf)"', html, re.I):
        m = re.search(rf'/{leg}/LegislativeRecords/[^/]*_(\d{{4}})(\d{{2}})(\d{{2}})\.pdf$', href, re.I)
        if m:
            url = SITE + href if href.startswith('/') else href
            if url not in out[f'{m[1]}-{m[2]}-{m[3]}']:
                out[f'{m[1]}-{m[2]}-{m[3]}'].append(url)
    return dict(out)


RUNNING_HEAD = re.compile(r'^\s*((JOURNAL AND )?LEGISLATIVE RECORD\s*-\s*(HOUSE|SENATE)\b.*|[HS]-\d+|\d+)\s*$')


def split_columns(page):
    """A two-column page of layout text as one column of text: the left column, then the right."""
    lines = [ln.rstrip() for ln in page.splitlines() if not RUNNING_HEAD.match(ln)]
    full = [ln for ln in lines if ln.strip()]
    if not full:
        return ''
    width = max(len(ln) for ln in full)
    best, score = None, -1
    for c in range(int(width * 0.3), int(width * 0.7)):
        s = sum(1 for ln in full if len(ln) <= c or ln[c] == ' ')
        if s > score or (s == score and abs(c - width / 2) < abs(best - width / 2)):
            best, score = c, s
    if best is None or score < 0.97 * len(full):
        return '\n'.join(lines)
    return '\n'.join([ln[:best] for ln in lines] + [ln[best:] for ln in lines])


def record_text(layout):
    return '\n'.join(split_columns(p) for p in layout.split('\f'))


RECORD_HEAD = re.compile(r'ROLL CALL NO\.\s*(\d+)([A-Z]?)\b')
RECORD_TALLY = re.compile(r'Yes,\s*(\d+);\s*No,\s*(\d+);\s*Absent,\s*(\d+);\s*Excused,\s*(\d+)\.?')
RECORD_LIST_RE = re.compile(r'\b(YEA|NAY|ABSENT|EXCUSED)\s*[-–—]\s*')


def record_rolls(text):
    """{roll call number: (roll, problem)} for every roll call printed in one day's record (column text)."""
    out = {}
    for m in RECORD_HEAD.finditer(text):
        n = int(m[1])
        t = RECORD_TALLY.search(text, m.end(), m.end() + 6000)
        if not t:
            out.setdefault(n, (None, 'no "Yes, n; No, n; Absent, n; Excused, n." line after the roll call'))
            continue
        block = re.sub(r'\s+', ' ', text[m.end():t.start()])
        block = re.sub(r'(?<=[a-z])-\s+(?=[A-Z])', '-', block)  # a name split at a hyphen across lines
        parts = RECORD_LIST_RE.split(block)
        lists, problem = {}, None
        if parts[0].strip():
            problem = f'text before the vote lists: {parts[0].strip()[:60]!r}'
        for label, names in zip(parts[1::2], parts[2::2]):
            names = names.strip()
            if not names.endswith('.'):
                problem = problem or f'{label} list does not end with a period'
            names = [x.strip() for x in names.rstrip('.').split(',') if x.strip()]
            if [x.upper() for x in names] == ['NONE']:
                names = []
            if label in lists:
                problem = problem or f'{label} printed twice'
            lists[label] = names
            for x in names:
                if not re.fullmatch(r"(Mr\.|Madam) Speaker|[A-Z][A-Za-z'’\-]+(?: [A-Z][A-Za-z'’\-]+)*(?: [A-Z])?", x):
                    problem = problem or f'unreadable name {x!r} in {label}'
        tally = {'yes': int(t[1]), 'no': int(t[2]), 'absent': int(t[3]), 'excused': int(t[4])}
        for label, key in (('YEA', 'yes'), ('NAY', 'no'), ('ABSENT', 'absent'), ('EXCUSED', 'excused')):
            if label == 'EXCUSED' and label not in lists and tally[key] and not problem:
                continue  # the Record counts excused members without listing them: kept, counted but not named
            if len(lists.get(label, [])) != tally[key]:
                problem = problem or f'{label}: printed {tally[key]}, read {len(lists.get(label, []))}'
        if problem:
            out.setdefault(n, (None, problem))
            continue
        out[n] = ({'rc': n, 'suffix': m[2] or None, 'tally': tally,
                   'votes': [(x, RECORD_LABELS[label]) for label in RECORD_LABELS for x in lists.get(label, [])]}, None)
    return out


def record_person(printed, leg):
    if re.fullmatch(r'(Mr\.|Madam)\s+Speaker', printed):
        return f'H{leg}-speaker', {'name': f'Speaker of the House ({ordinal(leg)} Legislature)', 'last_name': None,
                                   'party': None, 'district': None, 'role': 'Rep'}
    m = re.fullmatch(r'(.+?) ([A-Z])', printed)
    last = m[1] if m else printed
    return f'H{leg}-{slug(printed)}', {'name': printed, 'last_name': last, 'party': None, 'district': None, 'role': 'Rep'}


# ---- Senate roll calls (129th Legislature on) ---------------------------------------------------------------------

def senate_pages(html):
    """{legislature: url} from the Senate's roll call page (/records/roll-calls)."""
    out = {}
    for href, n in re.findall(r'<a href="([^"]+)"[^>]*>\s*(\d{3})(?:st|nd|rd|th) Roll Calls', html):
        out.setdefault(int(n), SITE + href if href.startswith('/') else href)
    return out


def _date(text):
    m = re.fullmatch(r'(\d{1,2})[-/](\d{1,2})[-/](\d{2}|\d{4})', text.strip())
    if not m:
        return None
    y = int(m[3]) + (2000 if len(m[3]) == 2 else 0)
    return f'{y}-{int(m[1]):02d}-{int(m[2]):02d}'


SENATE_ROW = re.compile(r'^#?\s*(?:Roll Call Number\s*)?(\d+)\s*\(([\d/-]+)\)\s*([A-Z]{2,3})\s*0*(\d+)\s*[-–]\s*(.*?)\s*'
                        r'\(Motion:\s*(.*?)\)\s*$')


def parse_senate_index(html):
    """[{rc, date, paper, title, motion, url}] from one Legislature's Senate roll call page. A row whose link is not a
    roll call file on this site (the 128th's rows link to LawMakerWeb) has url None."""
    body = html.split('id="content"', 1)[-1]
    out = []
    for p in re.findall(r'<p[^>]*>(.*?)</p>', body, re.S):
        href = re.search(r'<a href="([^"]+)"', p)
        text = _cell(p)
        m = SENATE_ROW.match(text)
        if not m or not href:
            continue
        link = href[1]
        url = (SITE + link if link.startswith('/') else link) if re.search(r'/uploads/.+\.pdf$', link, re.I) else None
        out.append({'rc': int(m[1]), 'date': _date(m[2]), 'paper': f'{m[3]} {int(m[4])}', 'title': m[5].strip(' "“”'),
                    'motion': m[6].strip(), 'url': url})
    return out


SENATE_TOTALS = re.compile(r'YEA:\s*(\d+)\s+NAY:\s*(\d+)\s+ABSENT:\s*(\d+)\s+EXCUSED:\s*(\d+)\s+MOTION:\s*([A-Z]+)')
SENATE_NAME = re.compile(r"[A-Z][A-Za-z.'’\-]+(?: [A-Z][A-Za-z.'’\-]+)*")
SENATE_CATS = (('yea', 'Yea'), ('nay', 'Nay'), ('absent', 'Absent'), ('excused', 'Excused'))
MONTH = {m: i for i, m in enumerate('January February March April May June July August September October November '
                                    'December'.split(), 1)}


def mark_columns(marks, tally):
    """Which vote each mark position stands for: ({(block, offset): vote}, None), or (None, why). Within a block the
    marks fall in up to four columns, left to right Yea, Nay, Abs, Exc; the blocks are not always set on the same grid,
    so each block's columns are matched, in order, to the totals that are not zero, and the match is kept only when
    exactly one way of doing so gives every printed total."""
    from itertools import combinations, product
    cats = [v for k, v in SENATE_CATS if tally[k]]
    blocks = defaultdict(list)
    for _, b, off in marks:
        blocks[b].append(off)
    cols = {}
    for b, offs in blocks.items():
        groups = []
        for off in sorted(set(offs)):
            if groups and off - groups[-1][-1] <= 2:
                groups[-1].append(off)
            else:
                groups.append([off])
        cols[b] = groups
    if any(len(g) > len(cats) for g in cols.values()):
        return None, 'more mark columns than non-zero totals'
    order = sorted(cols)
    fits = []
    for pick in product(*[list(combinations(cats, len(cols[b]))) for b in order]):
        where = {(b, o): pick[i][j] for i, b in enumerate(order) for j, g in enumerate(cols[b]) for o in g}
        got = defaultdict(int)
        for _, b, off in marks:
            got[where[(b, off)]] += 1
        if all(got[v] == tally[k] for k, v in SENATE_CATS):
            fits.append(where)
    if len(fits) != 1:
        return None, ('no reading of the mark columns gives the printed totals' if not fits else
                      'the mark columns can be read more than one way')
    return fits[0], None


def parse_senate_sheet(text):
    """One Senate roll call sheet: (roll, problem). Members are set in two blocks of 'Name  X' rows under the column
    heads 'Yea Nay Abs Exc'; each X is read by its distance from its block's 'Yea' head, the marks are grouped by
    position, and the groups (left to right) are matched to the printed totals that are not zero."""
    tot = SENATE_TOTALS.search(text)
    if not tot:
        return None, 'no totals line'
    tally = {k: int(tot[i]) for i, (k, _) in enumerate(SENATE_CATS, 1)}
    lines = text[tot.end():].splitlines()
    hdr = next((i for i, ln in enumerate(lines) if re.search(r'\bYea\s+Nay\s+Abs\s+Exc\b', ln)), None)
    if hdr is None:
        return None, 'no column heads'
    heads = [m.start() for m in re.finditer(r'\bYea\b', lines[hdr])]  # one per block of names
    marks, names, problem = [], [], None
    for ln in lines[hdr + 1:]:
        cut = ln.find('TOTALS')
        part = ln if cut < 0 else ln[:cut]
        row = [(m.start(), m[0]) for m in SENATE_NAME.finditer(part)]
        xs = [m.start() for m in re.finditer(r'(?<!\S)X(?!\S)', part)]
        if not row and not xs:
            if cut >= 0:
                break
            if names:
                break  # the list is over
            continue
        names += [n for _, n in row]
        for x in xs:
            left = [(pos, n) for pos, n in row if pos < x]
            anchor = [h for h in heads if h <= x + 3]
            if not left or not anchor:
                problem = problem or f'a mark with no name on line {ln.strip()[:40]!r}'
                continue
            marks.append((left[-1][1], len(anchor) - 1, x - anchor[-1]))
        if cut >= 0:
            break
    per = defaultdict(int)
    for n, _, _ in marks:
        per[n] += 1
    if any(per[n] != 1 for n in names) or len(per) != len(names):
        problem = problem or 'a member with no mark or more than one'
    votes = []
    if not problem:
        where, why = mark_columns(marks, tally)
        if where is None:
            problem = why
        else:
            votes = [(n, where[(b, o)]) for n, b, o in marks]
    note = re.search(r'((?:Senator\s+[A-Z][^,]*?,?\s+(?:and\s+)?)+)excused\.', re.sub(r'\s+', ' ', text[tot.end():]))
    if not problem and note:  # the sheet's own line naming the excused members must agree with the marks
        named = sorted(re.findall(r'Senator\s+([A-Z][^,]*?)(?=,|\s+and\s+|\s*$)', note[1].strip()))
        if named != sorted(n for n, v in votes if v == 'Excused'):
            problem = f'excused line names {named}, marks read {sorted(n for n, v in votes if v == "Excused")}'
    if problem:
        return None, problem
    head = text[:tot.start()]
    d = re.search(r'DATE:\s*([A-Z][a-z]+)\s+(\d{1,2}),\s*(\d{4})', head)
    ld = re.search(r'\b(LD|SP|HP|SC|SO|HO)\s+(\d+)\s*$', head.splitlines()[0] if head else '')
    q = re.search(r'Question:\s*(.*?)(?:\n\s*\n|$)', head, re.S)
    mover = re.search(r'Motion by (Senator .+?)\s*$', head, re.M)
    rc = re.search(r'ROLL CALL #\s*(\d+)', text)
    return {'rc': int(rc[1]) if rc else None,
            'date': f'{d[3]}-{MONTH[d[1]]:02d}-{int(d[2]):02d}' if d and d[1] in MONTH else None,
            'paper': f'{ld[1]} {int(ld[2])}' if ld else None,
            'question': re.sub(r'\s+', ' ', q[1]).strip() if q else None, 'moved_by': mover[1] if mover else None,
            'result': tot[5], 'tally': tally, 'votes': votes}, None


def senate_record_pages(html):
    """{legislature: url} from the Senate Records page (/senate/senate-record/9413)."""
    out = {}
    for href, n in re.findall(r'<a href="([^"]+)"[^>]*>\s*(\d{3})(?:st|nd|rd|th) Senate Records', html):
        out.setdefault(int(n), SITE + href if href.startswith('/') else href)
    return out


def senate_record_links(html):
    """{'YYYY-MM-DD': [urls]} from one Legislature's Senate Records page. The file name carries a date
    (01-12-07-2016r2.pdf, 03-01-14-25r2-3.pdf) and the link text the day it covers ("Thursday, January 5"): a file
    can hold two days, so both dates are kept."""
    out = defaultdict(list)
    for href, label in re.findall(r'<a href="([^"]+\.pdf)"[^>]*>(.*?)</a>', html, re.I | re.S):
        m = re.search(r'/\d+-(\d{2})-(\d{2})-(\d{2}|\d{4})r\d[^/]*\.pdf$', href, re.I)
        if not m:
            continue
        url = SITE + href if href.startswith('/') else href
        year = int(m[3]) + (2000 if len(m[3]) == 2 else 0)
        dates = {f'{year}-{int(m[1]):02d}-{int(m[2]):02d}'}
        t = re.search(r'([A-Z][a-z]+)\s+(\d{1,2})\b', _cell(label))
        if t and t[1] in MONTH:
            dates.add(f'{year}-{MONTH[t[1]]:02d}-{int(t[2]):02d}')
        for d in dates:
            if url not in out[d]:
                out[d].append(url)
    return dict(out)


SENATE_REC_HEAD = re.compile(r'ROLL CALL \(#\s*(\d+)\)')
SENATE_REC_LIST = re.compile(r'\b(YEAS|NAYS|ABSENT|EXCUSED)\s*:\s*Senators?\s*:\s*')
SENATE_REC_LABELS = {'YEAS': 'Yea', 'NAYS': 'Nay', 'ABSENT': 'Absent', 'EXCUSED': 'Excused'}


def _num(text):
    return 0 if text.lower() in ('no', 'none') else int(text)


def senate_record_rolls(text):
    """{roll call number: (roll, problem)} for every Senate roll call in one day's Senate Record (column text):
    "ROLL CALL (#3) / YEAS: Senators: ... / NAYS: Senators: ... / EXCUSED: Senator: DION / No Senator having voted in
    the affirmative and 34 Senators having voted in the negative, with 1 Senator being excused ..."."""
    out = {}
    for m in SENATE_REC_HEAD.finditer(text):
        n = int(m[1])
        end = re.compile(r'(No|\d+)\s+Senators?\s+having\s+voted\s+in\s+the\s+affirmative').search(text, m.end(), m.end() + 5000)
        if not end:
            out.setdefault(n, (None, 'no "... having voted in the affirmative" sentence after the roll call'))
            continue
        sent = re.sub(r'\s+', ' ', text[end.start():end.start() + 600])
        neg = re.search(r'(No|\d+)\s+Senators?\s+having\s+voted\s+in\s+the\s+negative', sent)
        absent = re.search(r'(No|\d+)\s+Senators?\s+being\s+absent', sent)
        exc = re.search(r'(No|\d+)\s+Senators?\s+being\s+excused', sent)
        if not neg:
            out.setdefault(n, (None, 'no count of negative votes in the closing sentence'))
            continue
        tally = {'yeas': _num(end[1]), 'nays': _num(neg[1]), 'absent': _num(absent[1]) if absent else 0,
                 'excused': _num(exc[1]) if exc else 0}
        block = re.sub(r'\s+', ' ', text[m.end():end.start()])
        block = re.sub(r'(?<=[A-Z])-\s+(?=[A-Z])', '-', block)
        parts = SENATE_REC_LIST.split(block)
        lists, problem = {}, None
        if parts[0].strip():
            problem = f'text before the vote lists: {parts[0].strip()[:60]!r}'
        for label, names in zip(parts[1::2], parts[2::2]):
            names = [x.strip() for x in names.strip().rstrip('.').split(',') if x.strip()]
            if [x.upper() for x in names] == ['NONE']:
                names = []
            if label in lists:
                problem = problem or f'{label} printed twice'
            lists[label] = names
            for x in names:
                if not re.fullmatch(r"[A-Z][A-Z'’\-]+(?: [A-Z][A-Z'’\-]+)*", x):
                    problem = problem or f'unreadable name {x!r} in {label}'
        for label, key in (('YEAS', 'yeas'), ('NAYS', 'nays'), ('ABSENT', 'absent'), ('EXCUSED', 'excused')):
            if len(lists.get(label, [])) != tally[key]:
                problem = problem or f'{label}: printed {tally[key]}, read {len(lists.get(label, []))}'
        if problem:
            out.setdefault(n, (None, problem))
            continue
        out[n] = ({'rc': n, 'tally': tally, 'votes': [(x, SENATE_REC_LABELS[lab]) for lab in SENATE_REC_LABELS
                                                     for x in lists.get(lab, [])]}, None)
    return out


def senate_person(printed, leg):
    """Sheets print 'Bailey', records 'BAILEY' or 'PRESIDENT THIBODEAU' (kept as printed, less the title): one key
    per surname and Legislature."""
    name = re.sub(r'^PRESIDENT\s+', '', printed.strip())  # the presiding officer, printed last in records
    return f'S{leg}-{slug(name)}', {'name': name, 'last_name': name, 'party': None, 'district': None, 'role': 'Sen'}


# ---- run -----------------------------------------------------------------------------------------------------------

def roll_from(row, leg, chamber, parsed, source, people, person):
    sname, y0, y1 = session_of(leg)
    votes = []
    for printed, vote in parsed['votes']:
        key, p = person(printed, leg)
        people.setdefault(key, p)
        votes.append((key, vote))
    motion = row['motion'] or parsed.get('motion') or ''
    out = {'session_name': sname, 'year_start': y0, 'year_end': y1, 'bill': row['paper'], 'title': row['title'],
           'bill_link': bill_link(row['paper'], leg), 'date': row['date'], 'chamber': chamber, 'committee': None,
           'motion': motion, 'source': source, 'seq': f"rc{row['rc']}", 'votes': votes, 'tally': parsed['tally'],
           'passage': is_me_passage(motion)}
    if parsed.get('result'):
        out['result'] = parsed['result']
    return out


class Run:
    def __init__(self, fetcher, budget=BUDGET):
        self.f, self.t0, self.budget = fetcher, time.monotonic(), budget
        self.rolls, self.people, self.failed, self.cache = [], {}, set(), {}
        self.lost = set()  # (session, chamber) whose list page could not be read: their old roll calls are kept

    def lost_bills(self, path=None):
        """Bill ids of the last published file in a session and chamber whose list page failed this run."""
        import json
        from pipeline.votes_common import OUT
        path = path or OUT / f'{STATE}.json'
        if not self.lost or not path.exists():
            return set()
        old = json.loads(path.read_text(encoding='utf-8'))
        return {x['bill_id'] for x in old.get('roll_calls', []) if (x['session_name'], x['chamber']) in self.lost}

    def over(self):
        return time.monotonic() - self.t0 > self.budget

    def text(self, url):
        try:
            return self.f.text(url)
        except Exception as e:  # noqa: BLE001
            print(f'ME {url}: {e}')
            self.failed.add(url)
            return None

    def pdf(self, url):
        try:
            return pdf_text(self.f.get(url))
        except Exception as e:  # noqa: BLE001
            print(f'ME {url}: {e}')
            self.failed.add(url)
            return None

    def from_records(self, row, records, read):
        """(roll, source, problem) for one index row from the daily record of its date (or of the next day, for a
        sitting that ran past midnight)."""
        nxt = (date.fromisoformat(row['date']) + timedelta(days=1)).isoformat()
        near = [d for d in (row['date'], nxt) if d in records]
        problem, source = f"no record dated {row['date']}", None
        for d in near:
            for url in records[d]:
                if url not in self.cache:
                    t = self.pdf(url)
                    self.cache[url] = read(record_text(t)) if t else {}
                hit = self.cache[url].get(row['rc'])
                if hit:
                    return hit[0], url, hit[1]
                problem = f"roll call {row['rc']} not found in the record of {d}"
        return None, source, problem

    def keep(self, label, row, parsed, source, problem, leg, chamber, person):
        if not parsed:
            SKIPPED.append(f"{label} RC {row['rc']} {row['paper']} {row['date']}{' (' + source + ')' if source else ''}: "
                           f"{problem}")
            return 0
        self.rolls.append(roll_from(row, leg, chamber, parsed, source, self.people, person))
        return 1

    def house(self, leg):
        sname = session_of(leg)[0]
        label = f'{sname} House'
        html = self.text(INDEX.format(leg=leg))
        if html is None:
            self.lost.add((sname, 'H'))
            return
        rows = parse_index(html)
        picked = [r for r in rows if CANNABIS.search(r['title']) and int(r['date'][:4]) >= FROM_YEAR]
        print(f'ME {label}: {len(rows)} roll calls in the index, {len(picked)} on cannabis papers')
        if not picked:
            return
        kept = 0
        if leg >= SHEETS_FROM:
            listing = self.text(PDF_LIST.format(leg=leg))
            if listing is None:
                self.lost.add((sname, 'H'))
                return
            links = sheet_links(listing, leg)
            for row in picked:
                if self.over():
                    NOT_READ.append(f"{label} RC {row['rc']} ({row['paper']})")
                    continue
                url = links.get(row['rc'])
                parsed, problem = None, 'no roll call PDF listed'
                if url:
                    t = self.pdf(url)
                    parsed, problem = parse_sheet(t) if t else (None, 'roll call PDF could not be read')
                if parsed and (parsed['rc'] != row['rc'] or parsed['date'] != row['date']
                               or (parsed['paper'] and parsed['paper'] != row['paper'])):
                    parsed, problem = None, (f"sheet says RC {parsed['rc']} {parsed['paper']} {parsed['date']}, "
                                             f"index says RC {row['rc']} {row['paper']} {row['date']}")
                kept += self.keep(label, row, parsed, url, problem, leg, 'H', sheet_person)
        else:
            listing = self.text(RECORD_LIST.format(leg=leg))
            if listing is None:
                self.lost.add((sname, 'H'))
                return
            records = record_links(listing, leg)
            for row in picked:
                if self.over():
                    NOT_READ.append(f"{label} RC {row['rc']} ({row['paper']})")
                    continue
                parsed, source, problem = self.from_records(row, records, record_rolls)
                kept += self.keep(label, row, parsed, source, problem, leg, 'H', record_person)
        print(f'ME {label}: {kept} roll calls kept')

    def senate(self, leg, index_url, records_url):
        sname = session_of(leg)[0]
        label = f'{sname} Senate'
        if not index_url:
            print(f'ME {label}: no roll call page linked from {SENATE_ROLLS}')
            return
        html = self.text(index_url)
        if html is None:
            self.lost.add((sname, 'S'))
            return
        rows = parse_senate_index(html)
        picked = [r for r in rows if r['date'] and CANNABIS.search(r['title']) and int(r['date'][:4]) >= FROM_YEAR]
        print(f'ME {label}: {len(rows)} roll calls on its page, {len(picked)} on cannabis papers')
        if not picked:
            return
        records = None
        kept = 0
        for row in picked:
            if self.over():
                NOT_READ.append(f"{label} RC {row['rc']} ({row['paper']})")
                continue
            parsed, source, problem, use_record = None, row['url'], None, leg < SHEETS_FROM or not row['url']
            if not use_record:
                t = self.pdf(row['url'])
                parsed, problem = parse_senate_sheet(t) if t else (None, 'roll call PDF could not be read')
                if parsed and ((parsed['rc'] and parsed['rc'] != row['rc']) or parsed['date'] != row['date']
                               or (parsed['paper'] and parsed['paper'] != row['paper'])):
                    parsed, problem = None, (f"sheet says RC {parsed['rc']} {parsed['paper']} {parsed['date']}, "
                                             f"page says RC {row['rc']} {row['paper']} {row['date']}")
                use_record = t is not None and not t.strip()  # a sheet with no text layer: try the day's Senate Record
            if use_record:
                # 128th and 130th rows link to LawMakerWeb (closed by robots.txt) and the 129th's sheets are use_record
                # images: their votes are read from the Senate Record of the day.
                if records is None:
                    listing = self.text(records_url) if records_url else None
                    if listing is None:
                        self.lost.add((sname, 'S'))
                    records = senate_record_links(listing) if listing else {}
                parsed, source, problem = self.from_records(row, records, senate_record_rolls)
            kept += self.keep(label, row, parsed, source, problem, leg, 'S', senate_person)
        print(f'ME {label}: {kept} roll calls kept')


def run(budget=BUDGET):
    r = Run(Fetcher(delay=1.0, timeout=180), budget)
    rolls_page, records_page = r.text(SENATE_ROLLS), r.text(SENATE_RECORDS)
    senate_index = senate_pages(rolls_page or '')
    senate_records = senate_record_pages(records_page or '')
    if rolls_page is None:
        r.lost |= {(session_of(leg)[0], 'S') for leg in LEGISLATURES}
    for leg in LEGISLATURES:
        if r.over():
            NOT_READ.append(session_of(leg)[0])
            continue
        r.house(leg)
        r.senate(leg, senate_index.get(leg), senate_records.get(leg))
    for x in SKIPPED:
        print('ME SKIPPED:', x)
    for x in NOT_READ:
        print('ME NOT READ (time budget):', x)
    rec = build_record(STATE, r.rolls, r.people, SOURCE, dict(RULES, skipped=SKIPPED, sessions_not_read=NOT_READ), r.f.log)
    return carry_forward(STATE, rec, failed_bills=r.lost_bills(), failed_links=r.failed)


SOURCE = {'name': 'Maine House roll call index, roll call sheets and Journal and Legislative Record; Maine Senate roll '
                  'call pages, roll call sheets and Senate Record',
          'url': SITE + '/house/house/Documents/RollCalls',
          'note': 'Floor roll calls only. From the 131st Legislature on, votes come from each chamber’s roll call sheets '
                  '(one PDF per vote); for the 128th to 130th Legislatures, from the House’s daily Journal and '
                  'Legislative Record and the Senate’s daily Senate Record. These print surnames (House sheets add '
                  'initials, the House record an initial where two members share a surname), so party and district are '
                  'blank here. Where the House record counts excused members without listing them, the vote is kept '
                  'with the excused members counted but not named.'}
RULES = {'vote_codes': 'House sheets: Y → Yea, N → Nay, X → Not voting, E → Excused. House record: YEA → Yea, NAY → Nay, '
                       'ABSENT → Absent, EXCUSED → Excused. Senate sheets: a mark under Yea, Nay, Abs or Exc → Yea, Nay, '
                       'Absent, Excused. Senate Record: YEAS, NAYS, ABSENT, EXCUSED → Yea, Nay, Absent, Excused.',
         'passage': 'Motions on enactment, passage to be engrossed, passage, reconsideration after a veto (override) and '
                    'concurrence count as passage votes; committee report, amendment, tabling, postponement, insist and '
                    'other reconsideration votes do not.',
         'chambers': 'House and Senate floor votes',
         'unreadable': 'A roll call whose names do not add up to every printed total is skipped and listed.'}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--budget-minutes', type=float, default=BUDGET / 60)
    a = ap.parse_args(argv)
    return write(STATE, run(a.budget_minutes * 60))


if __name__ == '__main__':
    sys.exit(main())

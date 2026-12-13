"""Maryland cannabis roll calls from the General Assembly's own website (mgaleg.maryland.gov), with no key. Writes
data/state-votes/MD.json through pipeline.votes_common.build_record, so vote_pages.py builds the page.
Owner direction, December 12, 2026. Run in GitHub Actions: python -m pipeline.md_votes

mgaleg.maryland.gov answers 404 for robots.txt, which means no rules; Fetcher still checks it on every run.
- Bills: each session's bill master list, https://mgaleg.maryland.gov/<code>/misc/billsmasterlist/legislation.json
  (code 2021RS, 2022RS ...), gives every bill and resolution with its official title, status and cross-file. A bill
  counts when its title names cannabis, marijuana, hemp or THC (votes_common.CANNABIS). When a session has no master
  list, the bill index pages (/mgawebsite/Legislation/Index/house|senate?ys=<code>) are read instead and each
  candidate's title is taken from its own bill page.
- Roll calls: each cannabis bill's page (/mgawebsite/Legislation/Details/hb0032?ys=2021RS) links, in its history
  table, every floor roll call PDF (/<code>/votes/house/1179.pdf, /<code>/votes/senate/0107.pdf) and every
  committee voting record PDF (/<code>/votes_comm/sb0125_ehe.pdf).
- Floor PDFs list surnames (an initial only where two members share one) under "Voting Yea - n", "Voting Nay - n",
  "Not Voting - n", "Excused from Voting - n" and "Excused (Absent) - n", with the motion ("On Third Reading") and
  the calendar date in the header. The presiding officer is printed as "Speaker" or "Mr. President".
- Committee PDFs are a table: Name, then a mark under Yea, Nay, Abstain, Excused or Absent, and a Totals row.

The vote PDFs give no party or district, so those are left blank. Names are read from pdftotext's layout text; a roll
call whose names do not add up to the printed count (or whose committee marks cannot be placed in one column) is
skipped and logged rather than guessed."""
import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import date
from urllib.parse import urljoin

from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, slug, strip_tags, write

STATE = 'MD'
BASE = 'https://mgaleg.maryland.gov'
MASTER = BASE + '/{code}/misc/billsmasterlist/legislation.json'
DETAIL = BASE + '/mgawebsite/Legislation/Details/{bill}?ys={code}'
INDEX = BASE + '/mgawebsite/Legislation/Index/{chamber}?ys={code}'
SPECIAL_SESSIONS = ['2021S1']  # the December 2021 special session; others are found on the index page when listed

FLOOR_HEAD = re.compile(r'(Voting Yea|Voting Nay|Not Voting|Excused from Voting|Excused \(Absent\))\s*-\s*(\d+)')
FLOOR_CODES = {'Voting Yea': 'Yea', 'Voting Nay': 'Nay', 'Not Voting': 'Not voting', 'Excused from Voting': 'Excused',
               'Excused (Absent)': 'Absent'}
TALLY_KEY = {'Voting Yea': 'yea', 'Voting Nay': 'nay', 'Not Voting': 'not_voting', 'Excused from Voting': 'excused',
             'Excused (Absent)': 'absent'}
COMMITTEE_COLS = ('Yea', 'Nay', 'Abstain', 'Excused', 'Absent')
COMMITTEE_CODES = {'Yea': 'Yea', 'Nay': 'Nay', 'Abstain': 'Abstain', 'Excused': 'Excused', 'Absent': 'Absent'}
MONTHS = {m: i for i, m in enumerate(('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'), 1)}
NOISE = re.compile(r'-?\s*COPY\s*-?|\*\s*Indicates Vote Change', re.I)
HEADER_LINE = re.compile(r'SEQ NO\.|Calendar Date:|Legislative Date:|Presiding:|Regular Session|Special Session|'
                         r'Maryland House of Delegates|Senate of Maryland', re.I)
PRESIDING = re.compile(r'^(Speaker|Mr\. President|Madam President|President)$')


class Deadline:
    def __init__(self, minutes):
        self.end = time.time() + minutes * 60

    def passed(self):
        return time.time() > self.end


# ---- sessions and bills -------------------------------------------------------------------------------------------

def session_codes(index_html, last_year):
    """Newest first: every regular session from FROM_YEAR, the known special sessions and any session code the index
    page links (ys=2021RS, ys=2021S1)."""
    codes = {f'{y}RS' for y in range(FROM_YEAR, last_year + 1)} | {c for c in SPECIAL_SESSIONS if int(c[:4]) <= last_year}
    for c in re.findall(r'ys=(\d{4}(?:RS|[Ss]\d))', index_html or ''):
        if FROM_YEAR <= int(c[:4]) <= last_year:
            codes.add(c.upper())
    return sorted(codes, key=lambda c: (c[:4], c[4:] != 'RS', c[4:]), reverse=True)


def session_name(code, from_list=None):
    if from_list:
        return from_list
    m = re.fullmatch(r'(\d{4})(RS|S(\d))', code)
    if not m:
        return code
    if m[2] == 'RS':
        return f'{m[1]} Regular Session'
    return f'{m[1]} Special Session' + (f' {m[3]}' if m[3] != '1' else '')


def bill_display(number):
    """'HB0032' -> 'HB 32'."""
    m = re.fullmatch(r'([A-Z]+)0*(\d+)', (number or '').strip().upper())
    return f'{m[1]} {int(m[2])}' if m else (number or '').strip()


def master_bills(raw):
    """Cannabis bills from a bill master list: [{'number': 'HB0032', 'title', 'status', 'crossfile', 'session'}]."""
    rows = json.loads(raw.decode('utf-8-sig') if isinstance(raw, bytes) else raw)
    out = []
    for r in rows if isinstance(rows, list) else []:
        number = (r.get('BillNumber') or '').strip().upper()
        title = (r.get('Title') or '').strip()
        if not number or number.startswith('CH') or not CANNABIS.search(title):  # CH rows are chapter numbers
            continue
        out.append({'number': number, 'title': title, 'status': (r.get('Status') or '').strip() or None,
                    'crossfile': (r.get('CrossfileBillNumber') or '').strip() or None,
                    'session': (r.get('YearAndSession') or '').strip() or None})
    return out


def index_candidates(html):
    """Bill numbers from a bill index page whose row text names cannabis; titles are confirmed on the bill page."""
    out = []
    for row in re.findall(r'(?is)<tr[^>]*>(.*?)</tr>', html):
        m = re.search(r'Legislation/Details/([a-z]{2,3}\d{3,4})\?ys=', row, re.I)
        if m and CANNABIS.search(strip_tags(row)):
            n = m[1].upper()
            if n not in out:
                out.append(n)
    return out


def bill_page(html, page_url):
    """Title and vote links from a bill page: {'title', 'floor': [(url, action)], 'committee': [(url, chamber, name)]}."""
    t = re.search(r'(?is)<dt[^>]*>\s*Title\s*</dt>\s*<dd[^>]*>(.*?)</dd>', html)
    title = strip_tags(t[1]).replace('\n', ' ').strip() if t else None
    floor, committee, seen = [], [], set()
    for row in re.findall(r'(?is)<tr[^>]*>(.*?)</tr>', html):
        for m in re.finditer(r'''(?is)<a[^>]+href=["']([^"']*votes(?:_comm)?/[^"']+\.pdf)["'][^>]*>(.*?)</a>''', row):
            url = urljoin(page_url, m[1].strip())
            if url in seen:
                continue
            seen.add(url)
            text = strip_tags(m[2]).replace('\n', ' ').strip()
            if '/votes_comm/' in url.lower():
                c = re.search(r'Vote\s*-\s*(House|Senate)\s*-\s*Committee\s*-\s*(.+)', text, re.I)
                committee.append((url, ({'house': 'H', 'senate': 'S'}[c[1].lower()] if c else None),
                                  c[2].strip() if c else None))
            else:
                cells = [strip_tags(x).replace('\n', ' ').strip() for x in re.findall(r'(?is)<td[^>]*>(.*?)</td>', row)]
                action = next((x for x in cells if text and text in x), text)
                floor.append((url, re.sub(r'\s*\(\d+-\d+\)\s*$', '', action).strip()))
    return {'title': title, 'floor': floor, 'committee': committee}


# ---- floor roll call PDFs -----------------------------------------------------------------------------------------

def pdf_text(raw, layout=True):
    exe = shutil.which('pdftotext')
    if not exe:
        raise RuntimeError('pdftotext is not installed')
    args = [exe] + (['-layout'] if layout else []) + ['-enc', 'UTF-8', '-', '-']
    return subprocess.run(args, input=raw, capture_output=True, check=True, timeout=120).stdout.decode('utf-8', 'replace')


def cells(line):
    """(start column, text) for each run of text separated by two or more spaces."""
    return [(m.start(), m.group()) for m in re.finditer(r'\S+(?: \S+)*', line)]


def clean_name(name):
    return re.sub(r'\s+', ' ', name.replace('*', '')).strip()


def split_tokens(text):
    """Names from text whose columns are separated by single spaces: 'Barnes, D.' and 'Mr. President' stay whole."""
    toks, out = text.split(), []
    i = 0
    while i < len(toks):
        t = toks[i]
        if t in ('Mr.', 'Madam') and i + 1 < len(toks):
            t, i = f'{t} {toks[i + 1]}', i + 1
        elif t.endswith(',') and i + 1 < len(toks) and re.fullmatch(r'[A-Z]\.?\*?', toks[i + 1]):
            t, i = f'{t} {toks[i + 1]}', i + 1
        out.append(t)
        i += 1
    return out


def floor_names(lines):
    """{heading label: (printed count, [cells])} from the lines of a floor roll call; headings may share a line, in
    which case each heading owns the columns from its start to the next heading's start."""
    groups, regions = {}, []
    for ln in lines:
        heads = list(FLOOR_HEAD.finditer(ln))
        if heads:
            regions = [(h.start(), h[1]) for h in heads]
            for h in heads:
                groups[h[1]] = (int(h[2]), [])
            continue
        if not regions or HEADER_LINE.search(ln):
            continue
        ln = NOISE.sub(lambda m: ' ' * len(m.group()), ln)
        for start, text in cells(ln):
            owner = regions[0][1]
            for col, label in regions:
                if start + 3 >= col:
                    owner = label
            groups[owner][1].append(text)
    return groups


def parse_floor(text, url=''):
    """One floor roll call from a floor vote PDF's layout text. Returns (roll, problem)."""
    head = '\n'.join(text.splitlines()[:25])
    chamber = 'S' if re.search(r'Senate of Maryland', head, re.I) else 'H' if re.search(r'House of Delegates', head, re.I) else None
    if not chamber:
        chamber = 'S' if '/votes/senate/' in url.lower() else 'H' if '/votes/house/' in url.lower() else None
    if not chamber:
        return None, 'no chamber'
    d = re.search(r'Calendar Date:\s*([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2}),\s*(\d{4})', text)
    if not d or d[1].lower() not in MONTHS:
        return None, 'no calendar date'
    day = f'{d[3]}-{MONTHS[d[1].lower()]:02d}-{int(d[2]):02d}'
    seq = re.search(r'SEQ NO\.\s*(\d+)', text)
    first = FLOOR_HEAD.search(text)
    motion = re.search(r'(?m)(?:^|\s{2,})(On [A-Z][^\n]*?)\s*(?=\s{2,}|$)', text[:first.start()] if first else text)
    tot = re.search(r'(\d+)\s+Yeas\s+(\d+)\s+Nays\s+(\d+)\s+Not Voting\s+(\d+)\s+Excused\s+(\d+)\s+Absent', text)
    groups = floor_names(text.splitlines())
    if not groups:
        return None, 'no vote headings'
    votes, tally, changed = [], {}, []
    for label, (count, found) in groups.items():
        names = [clean_name(c) for c in found if clean_name(c)]
        if len(names) != count:
            names = [clean_name(t) for t in split_tokens(' '.join(found)) if clean_name(t)]
        if len(names) != count:
            return None, f'{label}: printed {count}, read {len(names)}'
        changed += [clean_name(c) for c in found if '*' in c]
        tally[TALLY_KEY[label]] = count
        votes += [(n, FLOOR_CODES[label]) for n in names]
    if tot:
        printed = dict(zip(('yea', 'nay', 'not_voting', 'excused', 'absent'), map(int, tot.groups())))
        if any(tally.get(k, 0) != v for k, v in printed.items()):
            return None, f'totals line {printed} does not match the groups {tally}'
    if not votes:
        return None, 'no names'
    return {'chamber': chamber, 'date': day, 'seq': seq[1] if seq else '', 'motion': motion[1].strip() if motion else '',
            'votes': votes, 'tally': tally, 'vote_changes': changed}, None


# ---- committee voting record PDFs ---------------------------------------------------------------------------------

NAME_CELL = re.compile(r"^([A-Z][A-Za-z'\-]+(?: [A-Z][A-Za-z'\-]+)*, [A-Z]\.?(?: ?[A-Z]\.)?)(?:,\s*(Vice Chair|Vice|Chair|Co-Chair))?$")


def parse_committee(text):
    """Every vote in a committee voting record's layout text. Returns [(roll or None, problem)]."""
    out, cols, rows, when, motion, billno = [], None, [], None, '', None
    for ln in text.splitlines():
        d = re.search(r'Vote Date:\s*(\d{1,2})/(\d{1,2})/(\d{4})', ln)
        if d:
            when = f'{d[3]}-{int(d[1]):02d}-{int(d[2]):02d}'
        a = re.search(r'Final Action:\s*(\S.*?)(?=\s{2,}|$)', ln)
        if a:
            motion = f'Final Action: {a[1].strip()}'
        b = re.search(r'Bill/Resolution Number:\s*([A-Z]+)\s*0*(\d+)', ln)
        if b:
            billno = f'{b[1]} {int(b[2])}'
        words = {m.group(): m.start() for m in re.finditer(r'[A-Za-z]+', ln)}
        if all(c in words for c in COMMITTEE_COLS) and 'Totals' not in ln:
            cols = [(c, words[c] + len(c) / 2) for c in COMMITTEE_COLS]
            rows = []
            continue
        t = re.match(r'^\s*Totals\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s*$', ln)
        if t:
            printed = dict(zip(COMMITTEE_COLS, map(int, t.groups())))
            out.append(_committee_vote(cols, rows, printed, when, motion, billno))
            cols, rows = None, []
            continue
        if cols:
            cs = cells(ln)
            if cs:
                m = NAME_CELL.match(cs[0][1].strip())
                if m and any(re.search(r'(?i)does not vote', c) for _, c in cs[1:]):
                    continue  # "Chair generally does not vote": not a vote, and not in the Totals row
                if m:
                    role = 'Vice Chair' if m[2] == 'Vice' else m[2]  # the sheet wraps "Vice Chair" onto two lines
                    rows.append((m[1], role, cs[1:]))
    return out


def _committee_vote(cols, rows, printed, when, motion, billno):
    if not cols:
        return None, 'no column header'
    if not when:
        return None, 'no vote date'
    votes, tally = [], dict.fromkeys(COMMITTEE_COLS, 0)
    for name, role, marks in rows:
        if len(marks) != 1:
            return None, f'{name}: {len(marks)} marks'
        start, mark = marks[0]
        centre = start + len(mark) / 2
        col = min(cols, key=lambda c: abs(c[1] - centre))[0]
        tally[col] += 1
        votes.append((name, COMMITTEE_CODES[col], role))
    if tally != printed:
        return None, f'marks {tally} do not match the Totals row {printed}'
    if not votes:
        return None, 'no members'
    return {'date': when, 'motion': motion, 'bill': billno, 'votes': votes,
            'tally': {k.lower(): v for k, v in printed.items()}}, None


# ---- people -------------------------------------------------------------------------------------------------------

def person(chamber, name, sname, code):
    """Key and record for a printed name. The presiding officer ("Speaker", "Mr. President") is kept per session,
    because the printed title does not say who held the chair."""
    if PRESIDING.match(name):
        title = 'Speaker' if name == 'Speaker' else 'President of the Senate'
        return f'{chamber}-{slug(title)}-{code.lower()}', {
            'name': f'{title} ({sname})', 'last_name': None, 'party': None, 'district': None, 'role': title}
    last = re.sub(r',\s*[A-Z]\.?(?: ?[A-Z]\.)?$', '', name).strip()
    return f'{chamber}-{slug(name)}', {'name': name, 'last_name': last, 'party': None, 'district': None,
                                       'role': 'Delegate' if chamber == 'H' else 'Sen'}


def committee_key(chamber, name, floor_seen):
    """Committee records print 'Pinsky, P.'; floor records print 'Pinsky' unless two members share the surname. Use
    the floor form when the floor records of that chamber show exactly one member with that surname."""
    if (chamber, name) in floor_seen:
        return name
    last = re.sub(r',.*$', '', name).strip()
    same = {n for c, n in floor_seen if c == chamber and re.sub(r',.*$', '', n).strip() == last}
    if same == {last}:
        return last
    return name


# ---- run ----------------------------------------------------------------------------------------------------------

def get_pdf(f, url):
    for attempt in range(2):
        raw = f.get(url)
        if raw[:5] == b'%PDF-':
            return raw
        time.sleep(5)
    f.log.append({'url': url, 'tried_on': date.today().isoformat(), 'result': 'failed: not a PDF (error page)'})
    raise ValueError('not a PDF')


def skip(f, url, why):
    print(f'MD: skipped {url}: {why}')
    f.log.append({'url': url, 'tried_on': date.today().isoformat(), 'result': f'roll call skipped: {why}'})


def run(budget_minutes=40, delay=1.0, last_year=None):
    last_year = last_year or date.today().year
    f = Fetcher(delay=delay)
    deadline = Deadline(budget_minutes)
    try:
        index_html = f.text(INDEX.format(chamber='house', code=f'{last_year}RS'))
    except Exception as e:  # noqa: BLE001
        print(f'MD: index page failed: {e}')
        index_html = ''
    rolls, people, committee_raw, floor_seen = [], {}, [], set()
    for code in session_codes(index_html, last_year):
        if deadline.passed():
            f.log.append({'url': MASTER.format(code=code), 'tried_on': date.today().isoformat(),
                          'result': 'skipped: run time budget used up'})
            continue
        year = int(code[:4])
        try:
            bills = master_bills(f.get(MASTER.format(code=code)))
        except Exception as e:  # noqa: BLE001
            print(f'MD {code}: master list failed ({e}); reading the bill index')
            bills = []
            for ch in ('house', 'senate'):
                try:
                    for n in index_candidates(f.text(INDEX.format(chamber=ch, code=code))):
                        bills.append({'number': n, 'title': None, 'status': None, 'crossfile': None, 'session': None})
                except Exception as e2:  # noqa: BLE001
                    print(f'MD {code}: {ch} index failed: {e2}')
        print(f'MD {code}: {len(bills)} cannabis bills')
        for b in bills:
            if deadline.passed():
                break
            bill = bill_display(b['number'])
            link = DETAIL.format(bill=b['number'].lower(), code=code)
            try:
                page = bill_page(f.text(link), link)
            except Exception as e:  # noqa: BLE001
                print(f'MD {code} {bill}: bill page failed: {e}')
                continue
            title = b['title'] or page['title'] or ''
            if not b['title'] and not CANNABIS.search(title):
                continue
            sname = session_name(code, b['session'])
            common = {'session_name': sname, 'year_start': year, 'year_end': year, 'bill': bill, 'title': title,
                      'bill_link': link, 'status': b['status']}
            for url, action in page['floor']:
                if deadline.passed():
                    break
                try:
                    rc, problem = parse_floor(pdf_text(get_pdf(f, url)), url)
                except Exception as e:  # noqa: BLE001
                    print(f'MD {code} {bill}: {url} failed: {e}')
                    continue
                if not rc:
                    skip(f, url, problem)
                    continue
                votes = []
                for name, vote in rc['votes']:
                    key, p = person(rc['chamber'], name, sname, code)
                    people.setdefault(key, p)
                    if not PRESIDING.match(name):
                        floor_seen.add((rc['chamber'], name))
                    votes.append((key, vote))
                rolls.append({**common, 'date': rc['date'], 'chamber': rc['chamber'], 'committee': None,
                              'motion': rc['motion'] or action, 'source': url, 'seq': rc['seq'], 'votes': votes,
                              'tally': rc['tally']})
            for url, chamber, committee in page['committee']:
                if deadline.passed():
                    break
                try:
                    parsed = parse_committee(pdf_text(get_pdf(f, url)))
                except Exception as e:  # noqa: BLE001
                    print(f'MD {code} {bill}: {url} failed: {e}')
                    continue
                if not parsed:
                    skip(f, url, 'no committee vote found')
                for n, (rc, problem) in enumerate(parsed, 1):
                    if not rc:
                        skip(f, url, f'vote {n}: {problem}')
                    elif rc['bill'] and rc['bill'] != bill:
                        skip(f, url, f'vote {n}: record is for {rc["bill"]}, not {bill}')
                    elif not chamber:
                        skip(f, url, f'vote {n}: committee chamber not given on the bill page')
                    else:
                        committee_raw.append((common, rc, chamber, committee or url.rsplit('_', 1)[-1][:-4].upper(), url, n))
    for common, rc, chamber, committee, url, n in committee_raw:
        votes = []
        for name, vote, _role in rc['votes']:
            key, p = person(chamber, committee_key(chamber, name, floor_seen), common['session_name'], '')
            people.setdefault(key, p)
            votes.append((key, vote))
        rolls.append({**common, 'date': rc['date'], 'chamber': chamber, 'committee': committee, 'motion': rc['motion'],
                      'source': url, 'seq': n, 'votes': votes, 'tally': rc['tally'], 'passage': False})
    rec = build_record(STATE, rolls, people, source={
        'name': 'Maryland General Assembly (mgaleg.maryland.gov)',
        'url': 'https://mgaleg.maryland.gov/mgawebsite/Legislation/Index/house',
        'note': 'Bills come from each session’s bill master list; every roll call links to the floor vote or committee '
                'voting record PDF it was read from. The vote records print surnames only (an initial where two members '
                'share one), so party and district are not given; the presiding officer is printed only as “Speaker” '
                'or “Mr. President”.'},
        rules={'vote_codes': 'Floor: Voting Yea → Yea, Voting Nay → Nay, Not Voting → Not voting, Excused from Voting → '
                             'Excused, Excused (Absent) → Absent. Committee: a mark under Yea, Nay, Abstain, Excused or '
                             'Absent → the same.',
               'passage': 'Floor votes whose printed motion reads as passage (On Third Reading, motion to concur, '
                          'conference committee report, veto override), worked out by votes_common.is_passage; committee '
                          'votes are never passage votes.',
               'unreadable': 'A roll call whose names do not add up to the printed counts, or whose committee marks do '
                             'not match the Totals row, is skipped and logged.'},
        retrievals=f.log)
    return write(STATE, rec)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--budget-minutes', type=float, default=40)
    ap.add_argument('--delay', type=float, default=1.0)
    ap.add_argument('--to-year', type=int, default=None)
    a = ap.parse_args(argv)
    return run(a.budget_minutes, a.delay, a.to_year)


if __name__ == '__main__':
    sys.exit(main())

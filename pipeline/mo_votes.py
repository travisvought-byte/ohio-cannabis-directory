"""Missouri cannabis roll calls from the Missouri House's own XML exports and roll call PDFs, and from the Missouri
Senate's own journals, with no key. Writes data/state-votes/MO.json through pipeline.votes_common.build_record, so
vote_pages.py builds the page. Owner direction, December 12, 2026. Run in GitHub Actions
(.github/workflows/state-votes.yml): python -m pipeline.mo_votes

House (documents.house.mo.gov; robots.txt sets Crawl-delay: 20, which the Fetcher keeps, and the House asks that the
XML not be pulled more than once every half hour):
- Sessions: https://documents.house.mo.gov/XMLPastExports.html links one zip per session
  (https://documents.house.mo.gov/xml/<id>.zip, e.g. 171 = 2017 Regular Session) holding every bill's XML file.
- Bills: each BillInformation file gives the bill number, Title/LongTitle and ShortTitle, its Actions and, under
  BillText/RollCalls and Amendment/RollCalls, a RollCallPDF for every recorded House roll call. A bill counts when its
  title names cannabis, marijuana, hemp or THC (votes_common.CANNABIS).
- Votes: each roll call PDF (e.g. /billtracking/bills171/rollcalls/038.004.pdf) lists every representative as
  "Y - NAME", "N - NAME", "P - NAME" or "@ - NAME" (absent), with "Total Yes/No/Present/Absent" lines. A surname is
  followed by the district number where two members share it. Party and district come from the representative
  XML files in the same zip when they are there and the surname matches one member only.

Senate (www.senate.mo.gov; robots.txt disallows only /Trade/ and /DistrictWebApps/): the Senate publishes member-level
votes only in its daily journals, https://www.senate.mo.gov/<YY>info/pdf-jrnl/DAY<NN>.pdf. The House XML gives the
date of each Senate action on a bill ("... (S)"); the journal of that date is found by its printed header ("THIRTY-
FOURTH DAY - MONDAY, MARCH 10, 2025") and every "by the following vote:" block whose sentence names the bill is read
("YEAS—Senators ... —27", "NAYS—Senators ...", "Absent—Senators ...", "Absent with leave—Senators ..."). Only regular
sessions are looked up; the journals list surnames only, so Senate party and district are blank.

Committee votes are not published member by member in these files and are not read. A roll call whose names do not
add up to the printed totals is skipped and logged rather than guessed."""
import argparse
import io
import re
import shutil
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET
import zipfile
from datetime import date
from urllib.parse import urljoin

from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, is_passage, slug, write

STATE = 'MO'
HOUSE = 'https://documents.house.mo.gov/'
PAST = HOUSE + 'XMLPastExports.html'
SENATE = 'https://www.senate.mo.gov/'
JOURNAL = SENATE + '{yy:02d}info/pdf-jrnl/DAY{day:02d}.pdf'
BILL_PAGE = 'https://house.mo.gov/Bill.aspx?bill={bill}&year={year}&code=R'
HOUSE_CODES = {'Y': 'Yea', 'N': 'Nay', 'P': 'Present', '@': 'Absent'}
SENATE_CODES = {'YEAS': 'Yea', 'NAYS': 'Nay', 'PRESENT': 'Present', 'ABSENT': 'Absent', 'ABSENT WITH LEAVE': 'Excused'}
TOTAL_FOR = {'yes': 'Y', 'no': 'N', 'present': 'P', 'absent': '@'}
PARTY = {'republican': 'R', 'democrat': 'D', 'democratic': 'D', 'independent': 'I', 'libertarian': 'L'}
BILL_RE = re.compile(r'\b(HJR|SJR|HCR|SCR|HB|SB|HR|SR)\s*0*(\d+)\b', re.I)
HOUSE_PASSAGE = re.compile(r'third read|3rd read|final passage|truly agreed|finally passed|concur|conference|'
                           r'override|veto', re.I)
SENATE_ACTION = re.compile(r'third read|passed|adopted|concur|override|truly agreed|perfected', re.I)
MONTHS = {m: i for i, m in enumerate(('JANUARY FEBRUARY MARCH APRIL MAY JUNE JULY AUGUST SEPTEMBER OCTOBER NOVEMBER '
                                      'DECEMBER').split(), 1)}
MON3 = {k[:3]: v for k, v in MONTHS.items()}


class Deadline:
    def __init__(self, minutes):
        self.end = time.time() + minutes * 60

    def over(self):
        return time.time() > self.end


def pdf_text(raw, layout=True):
    exe = shutil.which('pdftotext')
    if not exe:
        raise RuntimeError('pdftotext is not installed')
    args = [exe] + (['-layout'] if layout else []) + ['-enc', 'UTF-8', '-', '-']
    return subprocess.run(args, input=raw, capture_output=True, check=True, timeout=180).stdout.decode('utf-8', 'replace')


# ---- sessions and the XML zips ------------------------------------------------------------------------------------

def past_sessions(html, from_year=FROM_YEAR):
    """[(label, year, zip url)] from XMLPastExports.html, newest first."""
    out = []
    for href, label in re.findall(r'''<a[^>]+href=["']([^"']+\.zip)["'][^>]*>\s*([^<]+?)\s*</a>''', html, re.I):
        m = re.match(r'(\d{4})\b', label)
        if m and int(m[1]) >= from_year:
            out.append((label.strip(), int(m[1]), urljoin(PAST, href)))
    return sorted(out, key=lambda s: (s[1], s[2]), reverse=True)


def _local(tag):
    return tag.rsplit('}', 1)[-1]


def _child(el, name):
    for c in el:
        if _local(c.tag) == name:
            return c
    return None


def _text(el, *path):
    for name in path:
        if el is None:
            return None
        el = _child(el, name)
    return (el.text or '').strip() if el is not None and el.text else None


def _all(el, name):
    return [c for c in el.iter() if _local(c.tag) == name]


def bill_number(*texts):
    for t in texts:
        m = BILL_RE.search(t or '')
        if m:
            return f'{m[1].upper()} {int(m[2])}'
    return None


def parse_date(text):
    t = (text or '').strip()
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', t)
    if m:
        return f'{m[1]}-{m[2]}-{m[3]}'
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', t)
    if m:
        return f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}'
    m = re.search(r'\b(\d{1,2})\s+([A-Za-z]{3})[a-z]*\.?,?\s+(\d{4})\b', t)  # 'Wed, 08 Mar 2017 ...'
    if m and m[2].upper() in MON3:
        return f'{m[3]}-{MON3[m[2].upper()]:02d}-{int(m[1]):02d}'
    m = re.search(r'\b([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})\b', t)  # 'March 8, 2017'
    if m and m[1].upper() in MON3:
        return f'{m[3]}-{MON3[m[1].upper()]:02d}-{int(m[2]):02d}'
    return None


def read_bill(root, file_name=''):
    """A cannabis bill's facts from one BillInformation element, or None when its title does not match."""
    long_t = _text(root, 'Title', 'LongTitle') or ''
    short_t = _text(root, 'Title', 'ShortTitle') or ''
    if not CANNABIS.search(f'{long_t} {short_t}'):
        return None
    bill = bill_number(_text(root, 'BillNumber'), _text(root, 'CurrentBillString'), file_name)
    if not bill:
        return None
    house_rolls, seen = [], set()
    for where in ('BillText', 'Amendment'):
        for part in [c for c in root if _local(c.tag) == where]:
            for rc in _all(part, 'RollCall'):
                pdf = _text(rc, 'RollCallPDF')
                if not pdf:
                    continue
                url = urljoin(HOUSE, pdf)
                if url in seen:
                    continue
                seen.add(url)
                house_rolls.append({'url': url, 'kind': where, 'day': _text(rc, 'SessionDay'),
                                    'number': _text(rc, 'RollCallNumber'),
                                    'totals': {k: _text(rc, f'Total{k.title()}') for k in ('yes', 'no', 'present')}})
    senate_dates, house_actions = set(), []
    for act in [c for c in root if _local(c.tag) == 'Action']:
        desc = _text(act, 'Description') or ''
        rc = _child(act, 'RollCall')
        if rc is not None and '(H)' in desc:
            d = parse_date(_text(act, 'PubDate'))
            yes, no = _text(rc, 'TotalYes'), _text(rc, 'TotalNo')
            if d and (yes or '').isdigit() and (no or '').isdigit():
                house_actions.append({'date': d, 'yes': int(yes), 'no': int(no), 'description': desc.strip()})
        if '(S)' in desc and SENATE_ACTION.search(desc) and not re.search(r'do pass', desc, re.I):
            d = parse_date(_text(act, 'PubDate'))
            if d:
                senate_dates.add(d)
    return {'bill': bill, 'title': long_t or short_t, 'short_title': short_t, 'status': _text(root, 'LastAction'),
            'house_rolls': house_rolls, 'senate_dates': sorted(senate_dates), 'house_actions': house_actions}


def read_member(root):
    info = _child(root, 'RepresentativeInfo')
    if info is None:
        return None
    last, first = _text(info, 'LastName'), _text(info, 'FirstName')
    if not last:
        return None
    party = _text(info, 'Party')
    return {'last': last, 'first': first, 'district': _text(info, 'DistrictNum'),
            'party': PARTY.get((party or '').lower(), party)}


def read_zip(raw):
    """(cannabis bills, members) from one session zip."""
    bills, members = {}, []
    z = zipfile.ZipFile(io.BytesIO(raw))
    for info in z.infolist():
        if not info.filename.lower().endswith('.xml'):
            continue
        try:
            root = ET.fromstring(z.read(info))
        except ET.ParseError:
            continue
        for el in ([root] if _local(root.tag) in ('BillInformation', 'RepresentativeData') else
                   [e for e in root.iter() if _local(e.tag) in ('BillInformation', 'RepresentativeData')]):
            if _local(el.tag) == 'RepresentativeData':
                m = read_member(el)
                if m:
                    members.append(m)
                continue
            b = read_bill(el, info.filename.rsplit('/', 1)[-1])
            if b and b['bill'] not in bills:
                bills[b['bill']] = b
            elif b:  # the same bill in two files: keep every roll call link
                have = {r['url'] for r in bills[b['bill']]['house_rolls']}
                bills[b['bill']]['house_rolls'] += [r for r in b['house_rolls'] if r['url'] not in have]
                bills[b['bill']]['senate_dates'] = sorted(set(bills[b['bill']]['senate_dates']) | set(b['senate_dates']))
    return list(bills.values()), members


# ---- House roll call PDFs -----------------------------------------------------------------------------------------

ENTRY = re.compile(r'(?:(?<=\s)|^)([A-Z@])\s+-\s+(\S.*?)(?=\s+[A-Z@]\s+-\s|\s*$)')
HEADER_LINE = re.compile(r'(?i)state of missouri|regular session|extraordinary session|special session|general assembly|'
                         r'^\s*session day\b|^\s*roll call\b|^\s*date\b|^\s*\d{1,2}/\d{1,2}/\d{4}\s*$|^\s*total\b|vacanc')


def vote_line(line):
    """[(code, name)] when the whole line is roll call entries, else None."""
    s = line.strip()
    if not s:
        return None
    found = list(ENTRY.finditer(s))
    if not found or found[0].start() != 0:
        return None
    rebuilt = '  '.join(m.group(0).strip() for m in found)
    if re.sub(r'\s+', '', rebuilt) != re.sub(r'\s+', '', s):
        return None
    return [(m[1], re.sub(r'\s{2,}', ' ', m[2]).strip()) for m in found]


def parse_house_roll(text):
    """One House roll call from its PDF text: (roll, problem)."""
    lines = text.replace('\f', '\n').splitlines()
    entries, motion, first_vote = [], [], None
    for i, ln in enumerate(lines):
        v = vote_line(ln)
        if v:
            if first_vote is None:
                first_vote = i
            entries += v
        elif first_vote is None and ln.strip() and not HEADER_LINE.search(ln):
            motion.append(re.sub(r'\s{2,}', ' ', ln.strip()))
    if not entries:
        return None, 'no vote entries'
    odd = sorted({c for c, _ in entries if c not in HOUSE_CODES})
    if odd:
        return None, f'unknown vote codes {odd}'
    totals = {k.lower(): int(n) for k, n in re.findall(r'Total[ \t]+(Yes|No|Present|Absent)[ \t]*:[ \t]*(\d+)', text, re.I)}
    if not totals:
        return None, 'no printed totals readable'
    for k, n in totals.items():
        got = sum(1 for c, _ in entries if c == TOTAL_FOR[k])
        if got != n:
            return None, f'Total {k}: printed {n}, read {got}'
    d = re.search(r'\b(\d{1,2})/(\d{1,2})/(\d{4})\b', text)
    if not d:
        return None, 'no date'
    day = re.search(r'Session Day\s*(\d+)', text, re.I)
    num = re.search(r'Roll Call\s*(\d+)', text, re.I)
    return {'date': f'{d[3]}-{int(d[1]):02d}-{int(d[2]):02d}', 'session_day': day[1] if day else None,
            'number': num[1] if num else None, 'motion': ' — '.join(motion), 'tally': totals,
            'votes': [(name, HOUSE_CODES[c]) for c, name in entries]}, None


def house_action(bill, parsed):
    """The bill's House action that printed this roll call's date, yeas and nays, when exactly one does."""
    tally = parsed.get('tally') or {}
    hits = [a for a in bill.get('house_actions') or []
            if a['date'] == parsed['date'] and a['yes'] == tally.get('yes') and a['no'] == tally.get('no')]
    return hits[0]['description'] if len(hits) == 1 else None


def house_passage(kind, motion):
    """BillText roll calls on third reading, final passage, concurrence, conference reports or veto overrides."""
    if kind != 'BillText':
        return False
    heads = ' '.join(part.split(':', 1)[0] for part in motion.split(' — '))
    return bool(HOUSE_PASSAGE.search(heads))


class Members:
    """The session's representatives from the zip's representative files, to match printed surnames."""

    def __init__(self, members):
        self.by_last = {}
        for m in members:
            self.by_last.setdefault(m['last'].upper(), []).append(m)

    def person(self, printed, year):
        m = re.fullmatch(r'(.+?)\s+(\d{1,3})', printed.strip())
        last, district = (m[1], m[2]) if m else (printed.strip(), None)
        if re.fullmatch(r'(MR\.?\s+)?SPEAKER', last, re.I):
            return f'H-speaker-{year}', {'name': 'Speaker', 'last_name': None, 'party': None, 'district': None, 'role': 'Rep'}
        cands = self.by_last.get(last.upper(), [])
        if district:
            cands = [c for c in cands if (c.get('district') or '').lstrip('0') == district.lstrip('0')]
        if len(cands) == 1:
            c = cands[0]
            name = f"{c.get('first') or ''} {c['last']}".strip()
            return f"H-{slug(c['last'])}-{slug(c.get('first'))}", {
                'name': name, 'last_name': c['last'], 'party': c.get('party'),
                'district': c.get('district') or district, 'role': 'Rep', 'printed_name': printed}
        key = f'H-{slug(printed)}'
        return key, {'name': printed, 'last_name': last, 'party': None, 'district': district, 'role': 'Rep'}


# ---- Senate journals ----------------------------------------------------------------------------------------------

def journal_date(text):
    m = re.search(r'\bDAY\s*[—–-]+\s*(?:MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY|SUNDAY)\s*,\s*([A-Z]+)\s+(\d{1,2})\s*,\s*'
                  r'(\d{4})', text.upper())
    if not m or m[1] not in MONTHS:
        return None
    return f'{m[3]}-{MONTHS[m[1]]:02d}-{int(m[2]):02d}'


RUNNING_HEAD = re.compile(r'(?i)^\s*(\d+\s+)?journal of the senate(\s+\d+)?\s*$|'
                          r'^\s*(\d+\s+)?[a-z]+(?:-[a-z]+)*\s+day\s*[—–-]+\s*[a-z]+day,\s+[a-z]+\s+\d{1,2},\s+\d{4}(\s+\d+)?\s*$')
SENTENCE_END = re.compile(r'(?<!No)(?<!Nos)(?<!RSMo)\.\s+(?=[A-Z])')


def journal_flat(text):
    lines = [ln for ln in text.replace('\f', '\n').splitlines() if not RUNNING_HEAD.match(ln)]
    # an all-capitals line is a heading ("THIRD READING OF HOUSE BILLS"): it ends whatever sentence came before
    lines = ['.' if re.search(r'[A-Z]{2}', ln) and not re.search(r'[a-z]', ln) else ln for ln in lines]
    flat = ' '.join(ln.strip() for ln in lines if ln.strip())
    flat = re.sub(r'\s*(?:—|–|--)\s*', ' — ', flat)
    return re.sub(r'\s+', ' ', flat)


HEAD_LINE = re.compile(r'^\s*(YEAS|NAYS|Absent with leave|Absent|Present|PRESENT)\s*[—–-]+\s*Senators?\b\s*(.*)$')
COUNT_END = re.compile(r'\s*[—–-]+\s*(\d+|None)\s*$')
FOLLOWING_VOTE = re.compile(r'by\s+the\s+following\s+vote\s*:', re.I)


def _block_names(chunk):
    """Names on one line of a vote list: the journal sets them in columns two or more spaces apart."""
    # a long name such as "Brown (26th Dist.)" can fill its column and leave one space before the next
    return [n.strip() for n in re.split(r'\s{2,}|\t|(?<=\))\s+', chunk.strip()) if n.strip()]


def vote_block(lines):
    """(votes, tally, problem) from the layout lines that follow 'by the following vote:'."""
    votes, tally, problem, label, names = [], {}, None, None, []

    def close(count):
        nonlocal problem, label, names
        code = SENATE_CODES[label]
        n = 0 if count == 'None' else int(count)
        if len(names) != n:
            problem = problem or f'{label}: printed {n}, read {len(names)}'
        tally[label.lower().replace(' ', '_')] = n
        votes.extend((x, code) for x in names)
        label, names = None, []

    for ln in lines:
        if not ln.strip() or RUNNING_HEAD.match(ln) or re.fullmatch(r'\s*\d+\s*', ln):
            continue
        h = HEAD_LINE.match(ln)
        if h:
            if label:
                problem = problem or f'{label.upper()}: no count printed'
                close(len(names))
            label, rest = h[1].upper(), h[2]
        elif label:
            rest = ln
        else:
            break  # the list is over ("Vacancies—None", or the next sentence)
        c = COUNT_END.search(rest)
        names += _block_names(rest[:c.start()] if c else rest)
        if c:
            close(c[1])
    if label:
        problem = problem or f'{label}: list ran off the page'
    return votes, tally, problem


def journal_votes(text):
    """[(lead sentence, votes, tally, problem)] for every 'by the following vote:' block of a journal's layout text."""
    out, prev = [], 0
    for m in FOLLOWING_VOTE.finditer(text):
        window = journal_flat(text[max(prev, m.start() - 1500):m.start()])
        ends = list(SENTENCE_END.finditer(window))
        lead = (window[ends[-1].end():] if ends else window).strip() + ' by the following vote'
        after = text[m.end():]
        first, _, rest = after.partition('\n')
        lines = ([first] if first.strip() else []) + rest.splitlines()[:120]
        votes, tally, problem = vote_block(lines)
        prev = m.end()
        if 'YEAS' not in {k.upper() for k in tally}:
            problem = problem or 'no YEAS list after "by the following vote"'
        out.append((lead, votes, tally, problem))
    return out


def names_bill(sentence, bill):
    prefix, num = bill.split()
    return bool(re.search(rf'\b{prefix}s?\s+(?:No\.\s*)?(?:\d+\s*(?:,|&|and)\s*)*{num}\b', sentence))


def senate_person(name):
    m = re.fullmatch(r'(.+?)\s+\((\d+)(?:st|nd|rd|th)?(?:\s+Dist\.?)?\)', name)
    last, district = (m[1], m[2]) if m else (name, None)
    name = f'{last} ({district})' if district else name
    return f'S-{slug(name)}', {'name': name, 'last_name': last, 'party': None, 'district': district, 'role': 'Sen'}


class Journals:
    """Finds the Senate journal of a date by its printed header (day numbers rise with dates)."""

    def __init__(self, fetcher, deadline):
        self.f, self.deadline, self.dates, self.texts = fetcher, deadline, {}, {}

    def fetch(self, year, day):
        url = JOURNAL.format(yy=year % 100, day=day)
        if url not in self.dates:
            try:
                raw = self.f.get(url)
                # the vote lists are set in columns, which only the layout text keeps in rows
                self.texts[url] = pdf_text(raw)
                self.dates[url] = journal_date(pdf_text(raw, layout=False)) or journal_date(self.texts[url])
            except Exception as e:  # noqa: BLE001
                print(f'MO Senate journal {url}: {e}')
                self.dates[url] = None
        return url, self.dates[url]

    def find(self, year, when, hi=110):
        lo = 1
        while lo <= hi and not self.deadline.over():
            mid = (lo + hi) // 2
            url, d = self.fetch(year, mid)
            probe = mid
            # a missing journal (a gap in the numbering) is not the end of the session: look a day or two on
            while d is None and probe < min(hi, mid + 2):
                probe += 1
                url, d = self.fetch(year, probe)
            if d is None or d > when:
                hi = mid - 1
            elif d < when:
                lo = probe + 1
            else:
                return url, self.texts.get(url)
        return None, None


# ---- run ----------------------------------------------------------------------------------------------------------

def house_worker(tasks, f, deadline, out):
    for t in tasks:
        if deadline.over():
            f.log.append({'url': t['url'], 'tried_on': date.today().isoformat(), 'result': 'skipped: run time budget used up'})
            continue
        try:
            parsed, problem = parse_house_roll(pdf_text(f.get(t['url'])))
        except Exception as e:  # noqa: BLE001
            print(f"MO House {t['bill']['bill']} {t['url']}: failed: {e}")
            continue
        if not parsed:
            f.log.append({'url': t['url'], 'tried_on': date.today().isoformat(), 'result': f'roll call skipped: {problem}'})
            out['skipped'].append({'url': t['url'], 'reason': problem})
            continue
        votes = []
        for printed, vote in parsed['votes']:
            key, p = t['members'].person(printed, t['year'])
            out['people'].setdefault(key, p)
            votes.append((key, vote))
        b = t['bill']
        motion = parsed['motion'] or ('Amendment' if t['kind'] == 'Amendment' else '')
        action = house_action(b, parsed)
        passage = house_passage(t['kind'], parsed['motion'])
        if action:
            # The bill's own action line names the motion; the sheet's heading follows it.
            motion = f'{action} — {motion}' if motion else action
            passage = passage or house_passage(t['kind'], action.split(' (H)')[0])
        out['rolls'].append({
            'session_name': t['session'], 'year_start': t['year'], 'year_end': t['year'], 'bill': b['bill'],
            'title': b['title'], 'bill_link': t['bill_link'], 'status': b['status'], 'date': parsed['date'],
            'chamber': 'H', 'committee': None, 'motion': motion,
            'source': t['url'], 'seq': f"{parsed['session_day'] or t['day']}.{parsed['number'] or t['number']}",
            'votes': votes, 'tally': parsed['tally'], 'passage': passage})


def senate_worker(tasks, f, deadline, out):
    journals, done = Journals(f, deadline), set()
    for t in tasks:
        if deadline.over():
            out['notes'].append(f"Senate {t['date']} {t['bill']['bill']}: skipped, run time budget used up")
            continue
        url, text = journals.find(t['year'], t['date'])
        if not text:
            f.log.append({'url': f"{SENATE}{t['year'] % 100:02d}info/pdf-jrnl/", 'tried_on': date.today().isoformat(),
                          'result': f"no Senate journal found for {t['date']} ({t['bill']['bill']})"})
            continue
        for n, (lead, names, tally, problem) in enumerate(journal_votes(text), 1):
            if not names_bill(lead, t['bill']['bill']) or (url, n) in done:
                continue
            done.add((url, n))
            if problem:
                f.log.append({'url': url, 'tried_on': date.today().isoformat(), 'result': f'vote {n} skipped: {problem}'})
                out['skipped'].append({'url': url, 'vote': n, 'reason': problem})
                continue
            votes = []
            for name, vote in names:
                key, p = senate_person(name)
                out['people'].setdefault(key, p)
                votes.append((key, vote))
            b = t['bill']
            out['rolls'].append({
                'session_name': t['session'], 'year_start': t['year'], 'year_end': t['year'], 'bill': b['bill'],
                'title': b['title'], 'bill_link': t['bill_link'], 'status': b['status'], 'date': t['date'], 'chamber': 'S',
                'committee': None, 'motion': lead[:400], 'source': url, 'seq': f'j{n}', 'votes': votes, 'tally': tally,
                'passage': is_passage(lead)})


def run(budget_minutes=40, house_delay=20.0, senate_delay=2.0):
    deadline = Deadline(budget_minutes)
    fh, fs = Fetcher(delay=house_delay, timeout=300), Fetcher(delay=senate_delay, timeout=180)
    try:
        sessions = past_sessions(fh.text(PAST))
    except Exception as e:  # noqa: BLE001
        print(f'MO: session list failed: {e}')
        return build_record(STATE, [], {}, SOURCE, RULES, fh.log)
    print(f'MO: {len(sessions)} sessions from {FROM_YEAR}')
    passage_tasks, amendment_tasks, senate_tasks = [], [], []
    for label, year, zurl in sessions:
        if deadline.over():
            fh.log.append({'url': zurl, 'tried_on': date.today().isoformat(), 'result': 'skipped: run time budget used up'})
            continue
        try:
            bills, members = read_zip(fh.get(zurl))
        except Exception as e:  # noqa: BLE001
            print(f'MO {label}: zip failed: {e}')
            continue
        regular = 'regular' in label.lower()
        index = Members(members)
        print(f'MO {label}: {len(bills)} cannabis bills, {len(members)} representative files')
        for b in bills:
            link = BILL_PAGE.format(bill=b['bill'].replace(' ', ''), year=year) if regular else None
            for r in b['house_rolls']:
                t = dict(r, bill=b, year=year, session=label, bill_link=link, members=index)
                (passage_tasks if r['kind'] == 'BillText' else amendment_tasks).append(t)
            if regular:
                senate_tasks += [{'bill': b, 'year': year, 'session': label, 'bill_link': link, 'date': d}
                                 for d in b['senate_dates']]
    out = {'rolls': [], 'people': {}, 'skipped': [], 'notes': []}
    workers = [threading.Thread(target=house_worker, args=(passage_tasks + amendment_tasks, fh, deadline, out)),
               threading.Thread(target=senate_worker, args=(senate_tasks, fs, deadline, out))]
    for w in workers:
        w.start()
    for w in workers:
        w.join()
    if out['skipped']:
        print(f"MO: {len(out['skipped'])} roll calls skipped as unreadable: {out['skipped'][:20]}")
    for n in out['notes'][:20]:
        print('MO:', n)
    return build_record(STATE, out['rolls'], out['people'], SOURCE, RULES, fh.log + fs.log)


SOURCE = {'name': 'Missouri House of Representatives XML exports and roll calls; Missouri Senate journals', 'url': PAST,
          'note': 'House roll calls come from the House’s own roll call PDFs linked in its XML exports; they print surnames '
                  '(with a district number where two members share one), and party and district are added from the '
                  'representative files in the same export when one member matches. Senate roll calls come from the '
                  'Senate’s daily journals, which list surnames only, so Senate party and district are blank; only '
                  'regular-session journals are looked up. Committee votes are not published member by member here.'}
RULES = {'vote_codes': 'House roll calls: Y → Yea, N → Nay, P → Present, @ → Absent. Senate journals: YEAS → Yea, NAYS → Nay, '
                       'Present → Present, Absent → Absent, Absent with leave → Excused.',
         'passage': 'House: roll calls on a bill version whose motion reads third reading, final passage, truly agreed, '
                    'concurrence, conference report or veto override; amendment roll calls and perfection are not passage. '
                    'Senate: the journal sentence reads as passage (votes_common.is_passage), e.g. "read the 3rd time and '
                    'passed".',
         'unreadable': 'A roll call whose names do not add up to the printed totals is skipped and logged.'}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--budget-minutes', type=float, default=40)
    a = ap.parse_args(argv)
    return write(STATE, run(a.budget_minutes))


if __name__ == '__main__':
    sys.exit(main())

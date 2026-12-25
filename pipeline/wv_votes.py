"""RETIRED Dec 25, 2026: wvlegislature.gov robots.txt disallows /Bill_Status/ (seen in the Dec 23, 2026 run), so this reader is no
longer run (the state now comes from LegiScan, pipeline/legiscan_votes.py). Kept for its tests and history.

West Virginia cannabis roll calls from the Legislature's own Bill Status pages and roll-call PDFs, with no key.
Writes data/state-votes/WV.json through pipeline.votes_common.build_record, so vote_pages.py builds the page.
Owner direction, December 12, 2026. Run in GitHub Actions (.github/workflows/state-votes.yml).

Source: www.wvlegislature.gov (robots.txt allows /Bill_Status and /legisdocs).
- Bills: /Bill_Status/Bills_all_bills.cfm?year=<y>&sessiontype=<RS|1X|2X...>&btype=<bill|res> lists every bill or
  resolution of a session with its title. A bill counts when that title names cannabis, marijuana, hemp or THC
  (votes_common.CANNABIS).
- Votes: each bill's history page (/Bill_Status/Bills_history.cfm?input=<n>&year=<y>&sessiontype=<s>&btype=bill) has a
  "ROLL CALL VOTES" list linking each roll call PDF (/legisdocs/<y>/<s>/votes/house/00357.pdf,
  /legisdocs/<y>/<s>/votes/senate/04-05-0389.pdf) with the action it records; its action table dates each one.
- House PDFs list surnames in columns under YEAS, NAYS and NOT VOTING (or ABSENT / EXCUSED) with printed totals.
  Senate PDFs print each senator's code before the surname (Y yea, N nay, A absent, E excused) with totals.

The PDFs give surnames only (with an initial where two members share one), so party and district are left blank.
Committee votes are not roll calls on these pages and are not read. The names are read from pdftotext's layout text;
a roll call whose names do not add up to the printed totals is skipped and logged rather than guessed."""
import re
import shutil
import subprocess
import sys
from datetime import date, datetime
from urllib.parse import urljoin

from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, slug, strip_tags, write

SITE = 'https://www.wvlegislature.gov'
LIST = SITE + '/Bill_Status/Bills_all_bills.cfm?year={year}&sessiontype={stype}&btype={btype}'
ORDINAL = ('First', 'Second', 'Third', 'Fourth', 'Fifth', 'Sixth', 'Seventh')
HOUSE_CODES = {'YEAS': 'Yea', 'NAYS': 'Nay', 'NOT VOTING': 'Not voting', 'ABSENT': 'Absent', 'EXCUSED': 'Excused',
               'ABSTAINING': 'Abstain', 'PRESENT': 'Present'}
HOUSE_TALLY = {'YEAS': 'yea', 'NAYS': 'nay', 'NOT VOTING': 'not_voting', 'ABSENT': 'absent', 'EXCUSED': 'excused',
               'ABSTAINING': 'abstain', 'PRESENT': 'present'}
SENATE_CODES = {'Y': 'Yea', 'N': 'Nay', 'A': 'Absent', 'E': 'Excused'}
SENATE_TALLY = {'Y': 'yea', 'N': 'nay', 'A': 'absent', 'E': 'excused'}
HOUSE_HEADING = re.compile(r'^\s*(YEAS|NAYS|NOT VOTING|ABSENT|EXCUSED|ABSTAINING|PRESENT)\s*:\s*(\d+)\s*$')
SENATE_TOTALS = re.compile(r'Yea:\s*(\d+)\s+Nay:\s*(\d+)\s+Absent:\s*(\d+)\s+Excused:\s*(\d+)', re.I)
SENATE_NAME = r"[A-Z][A-Za-z'.\-]*(?: [A-Z][A-Za-z'.\-]*)*?\*?"  # a trailing * marks a proxy vote
SENATE_CELL = re.compile(rf'([YNAE]) +({SENATE_NAME})(?=\s{{2,}}|\s+[YNAE] +[A-Z]|\s*$)')
SENATE_LINE = re.compile(rf'\s*(?:[YNAE] +{SENATE_NAME}(?:\s{{2,}}|\s+(?=[YNAE] +[A-Z])|\s*$))+')
PASSAGE_LABEL = re.compile(r'\bpass(ed|age)?\b|\bconcur', re.I)
NOT_PASSAGE_LABEL = re.compile(r'^\s*(amendment|motion|reconsider|lay|table|refer|effective)|effective (from|date)', re.I)


def session_name(year, stype):
    if stype == 'RS':
        return f'{year} Regular Session'
    n = int(stype[:-1])
    return f'{year} {ORDINAL[n - 1] if n <= len(ORDINAL) else str(n) + "th"} Special Session'


# ---- bill lists and history pages ---------------------------------------------------------------------------------

def bill_list(html, page_url):
    """[(bill number, history url, title)] from a Bills_all_bills.cfm page."""
    out, seen = [], set()
    for row in re.findall(r'(?is)<tr[^>]*>(.*?)</tr>', html):
        cells = re.findall(r'(?is)<td[^>]*>(.*?)</td>', row)
        if len(cells) < 2:
            continue
        m = re.search(r'''(?is)<a[^>]+href=["']([^"']+)["'][^>]*>(.*?)</a>''', cells[0])
        if not m:
            continue
        number = re.sub(r'\s+', ' ', strip_tags(m[2])).strip()
        if not re.fullmatch(r'[HS][A-Z]{1,3} ?\d+', number) or number in seen:
            continue
        seen.add(number)
        number = re.sub(r'^([A-Z]+) ?(\d+)$', r'\1 \2', number)
        out.append((number, urljoin(page_url, m[1].replace('&amp;', '&')), strip_tags(cells[1]).replace('\n', ' ').strip()))
    return out


def history_votes(html, page_url):
    """Roll call PDFs on a bill history page: [(chamber, pdf url, label, roll number, action date)], and last action."""
    dates = {}
    for row in re.findall(r'(?is)<tr[^>]*class=["\'][^"\']*actionrows[^>]*>(.*?)</tr>', html):
        h = re.search(r'''href=["']([^"']+\.pdf)["']''', row, re.I)
        d = re.search(r'\b(\d{2})/(\d{2})/(\d{2})\b', strip_tags(row))
        if h and d:
            dates.setdefault(urljoin(page_url, h[1]), f'20{d[3]}-{d[1]}-{d[2]}')
    out = []
    block = re.search(r'(?is)ROLL CALL VOTES:.*?</tr>', html)
    for ch, href, label in re.findall(r'''(?is)\b(House|Senate)\s*-\s*<a[^>]+href=["']([^"']+\.pdf)["'][^>]*>(.*?)</a>''',
                                      block.group() if block else ''):
        url = urljoin(page_url, href)
        text = re.sub(r'\s+', ' ', strip_tags(label)).strip()
        roll = re.search(r'\(Roll No\.?\s*(\d+)\)', text, re.I)
        motion = re.sub(r'\s*\(Roll No\.?\s*\d+\)\s*$', '', text, flags=re.I).strip()
        out.append((ch[0], url, motion, roll[1] if roll else None, dates.get(url)))
    last = re.search(r'(?is)LAST ACTION:\s*</strong>\s*</td>\s*<td[^>]*>(.*?)</td>', html)
    status = re.sub(r'\s+', ' ', strip_tags(last[1])).strip() if last else None
    return out, status


def is_passage_label(label):
    return bool(PASSAGE_LABEL.search(label or '')) and not NOT_PASSAGE_LABEL.search(label or '')


# ---- roll call PDFs -----------------------------------------------------------------------------------------------

def pdf_text(raw):
    """Layout text of a PDF with poppler's pdftotext (installed by the workflow)."""
    exe = shutil.which('pdftotext')
    if not exe:
        raise RuntimeError('pdftotext is not installed')
    return subprocess.run([exe, '-layout', '-enc', 'UTF-8', '-', '-'], input=raw, capture_output=True, check=True,
                          timeout=120).stdout.decode('utf-8', 'replace')


def column_names(lines):
    """Names laid out in columns, or None when the columns cannot be read with certainty (cells are separated by two
    or more spaces and each has to start at a column position of the widest row)."""
    rows = [[(m.start(), m.group()) for m in re.finditer(r'\S+(?: \S+)*', ln)] for ln in lines if ln.strip()]
    if not rows:
        return []
    starts = [s for s, _ in max(rows, key=len)]
    out = []
    for row in rows:
        for s, name in row:
            if not any(abs(s - c) <= 2 for c in starts):
                return None
            out.append(name)
    return out


def printed_date(text):
    m = re.search(r'\b(\d{1,2})/(\d{1,2})/(\d{4})\b', text)
    if m:
        return f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}'
    m = re.search(r'\b(January|February|March|April|May|June|July|August|September|October|November|December) (\d{1,2}), (\d{4})\b', text)
    if m:
        return datetime.strptime(f'{m[1]} {m[2]} {m[3]}', '%B %d %Y').date().isoformat()
    return None


def parse_house(text):
    """(roll, problem) for a House roll call PDF."""
    lines = text.replace('\f', '\n').splitlines()
    heads = [(i, m[1], int(m[2])) for i, m in ((i, HOUSE_HEADING.match(ln)) for i, ln in enumerate(lines)) if m]
    if not heads:
        return None, 'no vote headings'
    last = {label: n for n, (_, label, _) in enumerate(heads)}  # a summary may list the labels first
    votes, tally = [], {}
    for label, n in last.items():
        i, _, count = heads[n]
        end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        names = column_names(lines[i + 1:end])
        if names is None:
            return None, f'{label}: names not in clean columns'
        if len(names) != count:
            return None, f'{label}: printed {count}, read {len(names)}'
        tally[HOUSE_TALLY[label]] = count
        votes += [(name, HOUSE_CODES[label]) for name in names]
    result = re.search(r'\b(PASSED|FAILED|ADOPTED|REJECTED)\b', '\n'.join(lines[:heads[0][0]]))
    return {'chamber': 'H', 'date': printed_date('\n'.join(lines[:heads[0][0]])), 'votes': votes, 'tally': tally,
            'result': result[1].title() if result else None}, None


def parse_senate(text):
    """(roll, problem) for a Senate roll call PDF: cells like 'Y AZINGER' with printed totals."""
    m = SENATE_TOTALS.search(text)
    if not m:
        return None, 'no printed totals'
    printed = dict(zip('YNAE', map(int, m.groups())))
    votes = []
    for ln in text.replace('\f', '\n').splitlines():
        if ln.strip() and SENATE_LINE.fullmatch(ln):
            votes += [(name.strip().rstrip('*').strip(), code) for code, name in SENATE_CELL.findall(ln)]
    got = {c: sum(1 for _, v in votes if v == c) for c in 'YNAE'}
    if got != printed:
        return None, f'printed {printed}, read {got}'
    if not votes:
        return None, 'no names'
    return {'chamber': 'S', 'date': printed_date(text), 'votes': [(n, SENATE_CODES[c]) for n, c in votes],
            'tally': {SENATE_TALLY[c]: printed[c] for c in 'YNAE'}, 'result': None}, None


def person(chamber, name, sname):
    """Key and record for a printed name. 'Speaker Armstead' is Armstead; 'MR PRESIDENT' (the Senate's presiding
    officer, unnamed in the record) gets one entry per session."""
    name = re.sub(r'^Speaker\s+', '', name).strip()
    if re.fullmatch(r'(?i)mr\.? president', name):
        return f'{chamber}-presiding-officer-{slug(sname)}', {'name': f'{name} ({sname})', 'last_name': None, 'party': None,
                                                             'district': None, 'role': 'Sen'}
    last = re.sub(r',\s*[A-Z][A-Za-z]?\.?$', '', name).strip()
    return f'{chamber}-{slug(name)}', {'name': name, 'last_name': last, 'party': None, 'district': None,
                                       'role': 'Delegate' if chamber == 'H' else 'Sen'}


# ---- run ----------------------------------------------------------------------------------------------------------

def run(last_year=None):
    last_year = last_year or date.today().year
    f = Fetcher(delay=1.0)
    rolls, people, skipped, lists_read = [], {}, [], 0
    for year in range(last_year, FROM_YEAR - 1, -1):
        for n in range(0, 8):
            stype = 'RS' if n == 0 else f'{n}X'
            sname = session_name(year, stype)
            bills = []
            for btype in ('bill', 'res'):
                url = LIST.format(year=year, stype=stype, btype=btype)
                try:
                    bills += bill_list(f.text(url), url)
                    lists_read += 1
                except Exception as e:  # noqa: BLE001
                    print(f'WV {sname} {btype}: list failed: {e}')
            if not bills and n > 0:
                break  # special sessions are numbered in order: no list for this one means no later ones
            hits = [b for b in bills if CANNABIS.search(b[2])]
            print(f'WV {sname}: {len(bills)} bills and resolutions, {len(hits)} cannabis')
            for bill, hist_url, title in hits:
                try:
                    items, status = history_votes(f.text(hist_url), hist_url)
                except Exception as e:  # noqa: BLE001
                    print(f'WV {sname} {bill}: history failed: {e}')
                    continue
                for ch, pdf_url, motion, roll_no, action_date in items:
                    try:
                        text = pdf_text(f.get(pdf_url))
                    except Exception as e:  # noqa: BLE001
                        print(f'WV {sname} {bill}: vote PDF failed {pdf_url}: {e}')
                        continue
                    rc, problem = (parse_house if ch == 'H' else parse_senate)(text)
                    when = (rc or {}).get('date') or action_date
                    if rc and not when:
                        rc, problem = None, 'no date in the PDF or on the bill page'
                    if not rc:
                        skipped.append({'url': pdf_url, 'reason': problem})
                        f.log.append({'url': pdf_url, 'tried_on': date.today().isoformat(), 'result': f'skipped: {problem}'})
                        continue
                    votes = []
                    for name, vote in rc['votes']:
                        key, p = person(ch, name, sname)
                        people.setdefault(key, p)
                        votes.append((key, vote))
                    rolls.append({'session_name': sname, 'year_start': year, 'year_end': year, 'bill': bill, 'title': title,
                                  'bill_link': hist_url, 'status': status, 'date': when, 'chamber': ch, 'committee': None,
                                  'motion': motion, 'source': pdf_url, 'seq': roll_no or '', 'votes': votes,
                                  'tally': rc['tally'], 'result': rc.get('result'), 'passage': is_passage_label(motion)})
    if skipped:
        print(f'WV: {len(skipped)} roll calls skipped as unreadable: {skipped[:20]}')
    if not lists_read:
        print('WV: no bill list could be read')
    rec = build_record('WV', rolls, people, source={
        'name': 'West Virginia Legislature: Bill Status and roll call records',
        'url': SITE + '/Bill_Status/bill_status.cfm',
        'note': 'Roll call PDFs linked from each bill’s history page; every roll call links to the PDF it came from. '
                'The records list surnames only (with an initial where two members share one), so party and district are '
                'not given, and the Senate’s presiding officer is printed only as “Mr. President”. Committee votes are not '
                'recorded as roll calls on these pages.'},
        rules={'vote_codes': 'House: YEAS → Yea, NAYS → Nay, NOT VOTING → Not voting, ABSENT → Absent, EXCUSED → Excused. '
                             'Senate: Y → Yea, N → Nay, A → Absent, E → Excused. A roll call with any other code is skipped.',
               'passage': 'The action the bill page gives for the roll call names passage or concurrence (“Passed House”, '
                          '“House concurred in Senate amendment and passed bill”); amendment, motion and effective-date votes '
                          'are not passage votes.',
               'unreadable': 'A roll call whose names do not add up to the printed totals is skipped and logged.'},
        retrievals=f.log)
    return write('WV', rec)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--to-year', type=int, default=date.today().year)
    a = ap.parse_args(argv)
    return run(a.to_year)


if __name__ == '__main__':
    sys.exit(main())

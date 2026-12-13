"""New Mexico cannabis roll calls from the Legislature's own bill lists, bill pages and roll call PDFs, with no key.
Writes data/state-votes/NM.json through pipeline.votes_common.build_record, so vote_pages.py builds the page.
Owner direction, December 12, 2026. Run in GitHub Actions (.github/workflows/state-votes.yml): python -m pipeline.nm_votes

Source: www.nmlegis.gov (robots.txt disallows only *.axd for all agents).
- Sessions: the session menu on /Legislation/Legislation_List (each option's value is the session's id, its label
  e.g. "2021 Regular", "2021 Special", "2022 3rd Special").
- Bills: /Legislation/Legislation_List?Session=<id> lists every bill, memorial and resolution of a session with its
  title (Bill ID, Title, Sponsor, Actions, Session). A bill counts when its title names cannabis, marijuana, hemp or THC
  (votes_common.CANNABIS).
- Votes: each bill's page (/Legislation/Legislation?chamber=H&legType=B&legNo=12&year=21) links its final roll calls
  (/Sessions/21%20Regular/votes/HB0012HVOTE.pdf, "Final House Vote"); the session's votes folder
  (/Sessions/21%20Regular/votes/) is also listed so further roll call files on the bill (HB0012HVOTE2.PDF) are read.
- Each roll call PDF is the chamber's official roll call: date, RCS number, the motion ("F I N A L P A S S A G E"),
  printed totals (YEAS, NAYS, EXCUSED, ABSENT, PNV), and each member's surname with an X under YEA, NAY, PNV
  (present, not voting), EXC or ABSENT.

The roll calls give surnames (with initials where two members share one) and no party or district, so those are left
blank. Committee votes are in committee reports, not roll call files, and are not read. The X marks are matched to their
columns from pdftotext's layout text; a page whose marks cannot be placed with certainty, or whose marks do not add up
to the printed totals, is skipped and logged rather than guessed."""
import argparse
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from datetime import date
from html import unescape
from urllib.parse import quote, unquote, urljoin

from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, slug, strip_tags, write

STATE = 'NM'
SITE = 'https://www.nmlegis.gov'
LIST = SITE + '/Legislation/Legislation_List'
VOTES_DIR = SITE + '/Sessions/{folder}/votes/'
SESSION_LABEL = re.compile(r'^(\d{4}) (Regular|(?:\d(?:st|nd|rd|th) )?Special|Extraordinary)\b')
VOTE_FILE = re.compile(r'^([A-Z]+?)0*(\d+)([HS])VOTE([A-Z0-9]*)\.PDF$', re.I)
COLUMN = {'YEA': 'Yea', 'YEAS': 'Yea', 'YES': 'Yea', 'NAY': 'Nay', 'NAYS': 'Nay', 'NO': 'Nay', 'PNV': 'Present',
          'EXC': 'Excused', 'EXCUSED': 'Excused', 'ABS': 'Absent', 'ABSENT': 'Absent'}
TOTAL_KEY = {'YEAS': 'Yea', 'NAYS': 'Nay', 'EXCUSED': 'Excused', 'ABSENT': 'Absent', 'PNV': 'Present'}
NAME_LABEL = re.compile(r'\b(REPRESENTATIVE|SENATOR|MEMBER|NAME)\b')
END_ROWS = re.compile(r'CERTIFIED|\((Speaker|Chief Clerk|President|Presiding Officer)\)|via Virtual|^\s*X\*?\s*-', re.I)
MARK = re.compile(r'^X\*?$')
PASSAGE = re.compile(r'PASSAGE|CONCUR|OVERRIDE|ADOPTION|ADOPT')
NOT_PASSAGE = re.compile(r'AMENDMENT|TABLE|RECONSIDER|REFER|POSTPONE|MOTIONTO')


class Deadline:
    def __init__(self, minutes):
        self.end = time.time() + minutes * 60

    def over(self):
        return time.time() > self.end


def session_name(label):
    return f'{label} Session'


# ---- sessions and bill lists ----------------------------------------------------------------------------------------

def session_options(html):
    """[(session id, label, year)] from the session menu, newest first, years FROM_YEAR on."""
    out, seen = [], set()
    for value, label in re.findall(r'''(?is)<option[^>]*value=["']([^"']+)["'][^>]*>(.*?)</option>''', html):
        label = re.sub(r'\s+', ' ', strip_tags(label)).replace('*', '').strip()
        m = SESSION_LABEL.match(label)
        if not m or value in seen or int(m[1]) < FROM_YEAR:
            continue
        seen.add(value)
        out.append((value, label, int(m[1])))
    return out


def bill_code(text):
    """'*HB 12' -> ('HB', 12)."""
    m = re.search(r'([A-Z]{1,4})\s*0*(\d+)', (text or '').replace('*', ''))
    return (m[1], int(m[2])) if m else None


def bill_list(html, page_url):
    """[(bill, bill page url, title, actions)] from a Legislation_List page."""
    out, seen = [], set()
    for row in re.findall(r'(?is)<tr[^>]*>(.*?)</tr>', html):
        cells = re.findall(r'(?is)<td[^>]*>(.*?)</td>', row)
        for i, cell in enumerate(cells):
            m = re.search(r'''(?is)<a[^>]+href=["']([^"']*Legislation/Legislation\?[^"']*)["'][^>]*>(.*?)</a>''', cell)
            if not m:
                continue
            code = bill_code(strip_tags(m[2]))
            if not code or code in seen or i + 1 >= len(cells):
                break
            seen.add(code)
            title = re.sub(r'\s+', ' ', strip_tags(cells[i + 1])).strip()
            actions = re.sub(r'\s+', ' ', strip_tags(cells[i + 3])).strip() if i + 3 < len(cells) else None
            out.append((f'{code[0]} {code[1]}', urljoin(page_url, unescape(m[1])), title, actions or None))
            break
    return out


def list_label(html):
    """The session a Legislation_List page shows, from its rows' Session column (the last cell)."""
    labels = Counter()
    for row in re.findall(r'(?is)<tr[^>]*>(.*?)</tr>', html):
        cells = re.findall(r'(?is)<td[^>]*>(.*?)</td>', row)
        if cells and 'Legislation/Legislation?' in row:
            label = re.sub(r'\s+', ' ', strip_tags(cells[-1])).replace('*', '').strip()
            if SESSION_LABEL.match(label):
                labels[label] += 1
    return labels.most_common(1)[0][0] if labels else None


def has_pager(html):
    return bool(re.search(r'Page\$\d+|Page \d+ of \d+|>\s*Next\s*<', html))


# ---- bill pages and vote folders ------------------------------------------------------------------------------------

def norm_url(url):
    """Quote spaces in a /Sessions/ link ('/Sessions/21 Regular/' -> '/Sessions/21%20Regular/')."""
    return quote(unquote(url), safe=':/?&=%#')


def bill_page_votes(html, page_url):
    """(folder, [vote pdf urls]) from a bill page: the session folder its documents sit in and its roll call links."""
    links = [norm_url(urljoin(page_url, unescape(h))) for h in re.findall(r'''(?i)href=["']([^"']*/Sessions/[^"']+)["']''', html)]
    folders = Counter(unquote(m[1]) for m in (re.search(r'/Sessions/([^/]+)/(?:bills|votes|final|firs|Floor_Amendments)/', u, re.I)
                                              for u in links) if m)
    votes = [u for u in links if re.search(r'/votes/[^/]+\.pdf$', u, re.I)]
    return (folders.most_common(1)[0][0] if folders else None), list(dict.fromkeys(votes))


def folder_files(html, page_url):
    """{file name upper case: url} from an IIS folder listing."""
    out = {}
    for href in re.findall(r'''(?i)<a[^>]+href=["']([^"']+\.pdf)["']''', html):
        url = norm_url(urljoin(page_url, unescape(href)))
        out[unquote(url.rsplit('/', 1)[-1]).upper()] = url
    return out


def files_for(code, files):
    """[(chamber, url)] of the standard roll call files on one bill: HB0012HVOTE.PDF, HB0012SVOTE2.PDF..."""
    out = []
    for name, url in sorted(files.items()):
        m = VOTE_FILE.match(name)
        if m and m[1].upper() == code[0] and int(m[2]) == code[1]:
            out.append((m[3].upper(), url))
    return out


# ---- roll call PDFs -------------------------------------------------------------------------------------------------

def pdf_text(raw):
    exe = shutil.which('pdftotext')
    if not exe:
        raise RuntimeError('pdftotext is not installed')
    return subprocess.run([exe, '-layout', '-enc', 'UTF-8', '-', '-'], input=raw, capture_output=True, check=True,
                          timeout=120).stdout.decode('utf-8', 'replace')


def chunks(line):
    """[(start, text)] of the cells on a layout line (cells are two or more spaces apart); a mark that sits one space
    after a name ('Cadena X') is split off."""
    out = []
    for m in re.finditer(r'\S+(?: \S+)*', line):
        text, start = m.group(), m.start()
        t = re.match(r'^(.*\S) (X\*?)$', text)
        if t and not MARK.match(text):
            out += [(start, t[1]), (start + len(t[1]) + 1, t[2])]
        else:
            out.append((start, text))
    return out


WORDS = ('CONCURRENCE', 'RECONSIDER', 'AMENDMENTS', 'AMENDMENT', 'COMMITTEE', 'SUBSTITUTE', 'ADOPTION', 'OVERRIDE',
         'PASSAGE', 'AMENDED', 'MESSAGE', 'MOTION', 'SENATE', 'REPORT', 'RECEDE', 'CONCUR', 'FINAL', 'HOUSE', 'TABLE', 'REFER',
         'ADOPT', 'VETO', 'FROM', 'THE', 'AND', 'NOT', 'TO', 'IN', 'OF', 'AS', 'ON', 'BY')


def words_of(run):
    """'FINALPASSAGE' -> 'FINAL PASSAGE' when the run splits wholly into known words; otherwise the run unchanged."""
    def split(s):
        if not s:
            return []
        for w in WORDS:
            if s.startswith(w):
                rest = split(s[len(w):])
                if rest is not None:
                    return [w] + rest
        return None
    got = split(run)
    return ' '.join(got) if got else run


def motion_of(lines):
    """The motion line, printed letter-spaced ('F I N A L   P A S S A G E'), as words."""
    for ln in lines:
        s = ln.strip()
        if re.fullmatch(r'(?:[A-Z&] ){3,}[A-Z&](?:\s{2,}(?:[A-Z&] )*[A-Z&])*', s):
            return ' '.join(words_of(w.replace(' ', '')) for w in re.split(r'\s{2,}', s))
    for ln in lines:
        if re.search(r'\b(FINAL PASSAGE|CONCUR|ADOPTION|OVERRIDE)\b', ln):
            return ln.strip()
    return None


def parse_page(text):
    """(roll, problem) for one page of a roll call PDF."""
    lines = text.splitlines()
    head = next((i for i, ln in enumerate(lines) if NAME_LABEL.search(ln) and re.search(r'\bYEAS?\b', ln) and re.search(r'\bNAYS?\b', ln)), None)
    if head is None:
        return None, 'no column header'
    header = lines[head]
    panels = [m.start() for m in NAME_LABEL.finditer(header)]
    cols = [(m.start(), m.end(), COLUMN[m[1]]) for m in re.finditer(r'\b(YEAS?|YES|NAYS?|NO|PNV|EXC(?:USED)?|ABS(?:ENT)?)\b', header)]
    top = '\n'.join(lines[:head])
    printed = {}
    for k, n in re.findall(r'\b(YEAS|NAYS|EXCUSED|ABSENT|PNV)\s*:\s*(\d+)', text):
        printed.setdefault(TOTAL_KEY[k], int(n))
    if 'Yea' not in printed or 'Nay' not in printed:
        return None, 'no printed totals'

    # A panel starts just after the last vote column of the panel before it, so names set a little left of their
    # header still fall in the right panel.
    bounds = [0]
    for p in panels[1:]:
        before = [b for a, b, _ in cols if a < p]
        bounds.append((max(before) + 2) if before else p - 2)

    def panel_of(pos):
        return max(i for i, b in enumerate(bounds) if pos >= b)

    votes = []
    for ln in lines[head + 1:]:
        if END_ROWS.search(ln):
            break
        cells = chunks(ln)
        if not cells:
            continue
        by_panel = {}
        for start, cell in cells:
            by_panel.setdefault(panel_of(start), []).append((start, cell))
        for p, items in sorted(by_panel.items()):
            names = [c for s, c in items if not MARK.match(c)]
            marks = [s for s, c in items if MARK.match(c)]
            if not marks and all(re.match(r'(?i)vacan|page \d', c) for c in names):
                continue  # a vacant seat or a page number, not a member
            if len(names) != 1 or len(marks) != 1:
                return None, f'row not one name and one mark: {ln.strip()!r}'
            near = [(abs(marks[0] - (a + b) / 2), v, a, b) for a, b, v in cols if panel_of(a) == p]
            if not near:
                return None, 'mark outside the vote columns'
            dist, vote, a, b = min(near)
            if not (a - 3 <= marks[0] <= b + 1):
                return None, f'mark not under a column: {ln.strip()!r}'
            votes.append((names[0], vote))
    if not votes:
        return None, 'no names'
    got = Counter(v for _, v in votes)
    for k in ('Yea', 'Nay', 'Excused', 'Absent', 'Present'):
        if got.get(k, 0) != printed.get(k, 0):
            return None, f'printed {printed}, read {dict(got)}'
    d = re.search(r'DATE:\s*(\d{1,2})/(\d{1,2})/(\d{4})', text)
    rcs = re.search(r'RCS#\s*(\d+)', text)
    chamber = 'S' if re.search(r'\bSENATE\b', top) and not re.search(r'HOUSE OF REPRESENTATIVES', top) else \
              'H' if re.search(r'HOUSE OF REPRESENTATIVES', top) else None
    motion = motion_of(lines[:head])
    return {'date': f'{d[3]}-{int(d[1]):02d}-{int(d[2]):02d}' if d else None, 'rcs': rcs[1] if rcs else '', 'chamber': chamber,
            'motion': motion, 'votes': votes, 'tally': {k.lower(): v for k, v in printed.items()}}, None


def parse_pdf_text(text):
    """[(roll or None, problem)] for each page of a roll call PDF's layout text."""
    return [parse_page(page) for page in text.split('\f') if page.strip()]


def is_passage(motion):
    m = re.sub(r'\s+', '', (motion or '').upper())
    return bool(PASSAGE.search(m)) and not NOT_PASSAGE.search(m)


def person(chamber, name):
    last = name.split(',')[0].strip()
    return f'{chamber}-{slug(name)}', {'name': name, 'last_name': last, 'party': None, 'district': None,
                                       'role': 'Rep' if chamber == 'H' else 'Sen'}


# ---- run ------------------------------------------------------------------------------------------------------------

def run(budget_minutes=40, delay=1.0):
    f, clock = Fetcher(delay=delay), Deadline(budget_minutes)
    rolls, people, skipped, lists_read, folders, cache = [], {}, [], 0, {}, {}
    today = date.today().isoformat()
    try:
        options = session_options(f.text(LIST))
    except Exception as e:  # noqa: BLE001
        print(f'NM: session menu failed: {e}')
        options = []
    if not options:
        # The session ids seen on the site (Session=58 is 2020 Regular) are numbers; read a span of them and take each
        # page's session from its own rows, so nothing is assumed about which id is which session.
        print('NM: no sessions found in the session menu; reading session ids 50-90 and their own labels')
        for sid in range(90, 49, -1):
            url = f'{LIST}?Session={sid}'
            try:
                cache[url] = f.text(url, quiet=True)
            except Exception:  # noqa: BLE001
                continue
            label = list_label(cache[url])
            m = SESSION_LABEL.match(label or '')
            if m and int(m[1]) >= FROM_YEAR:
                options.append((str(sid), label, int(m[1])))
    for sid, label, year in options:
        sname = session_name(label)
        url = f'{LIST}?Session={quote(sid)}'
        if clock.over():
            f.log.append({'url': url, 'tried_on': today, 'result': 'skipped: run time budget used up'})
            continue
        try:
            if url in cache:
                html = cache.pop(url)
                f.log.append({'url': url, 'read_on': today, 'bytes': len(html)})
            else:
                html = f.text(url)
        except Exception as e:  # noqa: BLE001
            print(f'NM {sname}: list failed: {e}')
            continue
        bills = bill_list(html, url)
        if not bills:
            f.log.append({'url': url, 'tried_on': today, 'result': 'skipped: no bills listed on the page'})
            continue
        lists_read += 1
        if has_pager(html):
            print(f'NM {sname}: the list shows a pager; only the bills on the first page were read')
            f.log.append({'url': url, 'read_on': today, 'note': 'list shows a pager; later pages not read'})
        hits = [b for b in bills if CANNABIS.search(b[2])]
        print(f'NM {sname}: {len(bills)} bills, {len(hits)} cannabis')
        for bill, page, title, actions in hits:
            if clock.over():
                f.log.append({'url': page, 'tried_on': today, 'result': 'skipped: run time budget used up'})
                continue
            try:
                folder, linked = bill_page_votes(f.text(page), page)
            except Exception as e:  # noqa: BLE001
                print(f'NM {sname} {bill}: bill page failed: {e}')
                continue
            files = {unquote(u.rsplit('/', 1)[-1]).upper(): u for u in linked}
            if folder:
                if folder not in folders:
                    durl = norm_url(VOTES_DIR.format(folder=folder))
                    try:
                        folders[folder] = folder_files(f.text(durl), durl)
                    except Exception as e:  # noqa: BLE001
                        print(f'NM {sname}: votes folder failed {durl}: {e}')
                        folders[folder] = {}
                for k, v in folders[folder].items():
                    files.setdefault(k, v)
            code = bill_code(bill)
            for ch, pdf_url in files_for(code, files):
                try:
                    pages = parse_pdf_text(pdf_text(f.get(pdf_url)))
                except Exception as e:  # noqa: BLE001
                    print(f'NM {sname} {bill}: vote PDF failed {pdf_url}: {e}')
                    continue
                if not pages:
                    pages = [(None, 'no text in the PDF (a scan?)')]
                for n, (rc, problem) in enumerate(pages, 1):
                    if rc and not rc['date']:
                        rc, problem = None, 'no date printed'
                    if rc and rc['chamber'] and rc['chamber'] != ch:
                        rc, problem = None, f'file is marked {ch} but the page is the other chamber'
                    if not rc:
                        skipped.append({'url': pdf_url, 'page': n, 'reason': problem})
                        f.log.append({'url': pdf_url, 'tried_on': today, 'result': f'skipped page {n}: {problem}'})
                        continue
                    votes = []
                    for name, vote in rc['votes']:
                        key, p = person(ch, name)
                        people.setdefault(key, p)
                        votes.append((key, vote))
                    rolls.append({'session_name': sname, 'year_start': year, 'year_end': year, 'bill': bill, 'title': title,
                                  'bill_link': page, 'status': actions, 'date': rc['date'], 'chamber': ch, 'committee': None,
                                  'motion': rc['motion'] or 'Roll call', 'source': pdf_url, 'seq': rc['rcs'] or n,
                                  'votes': votes, 'tally': rc['tally'], 'passage': is_passage(rc['motion'])})
    if skipped:
        print(f'NM: {len(skipped)} roll call pages skipped as unreadable: {skipped[:20]}')
    if not lists_read:
        print('NM: no bill list could be read')
    return build_record(STATE, rolls, people, source={
        'name': 'New Mexico Legislature: legislation lists, bill pages and roll call records',
        'url': LIST,
        'note': 'Official roll call PDFs linked from each bill’s page or kept in the session’s votes folder; every roll call '
                'links to the PDF it came from. The roll calls list surnames (with initials where two members share one) and '
                'no party or district. Committee votes are in committee reports, not roll call files, and are not included.'},
        rules={'vote_codes': 'An X (or X*, a vote cast on the virtual console) under YEA → Yea, NAY → Nay, PNV (present, not '
                             'voting) → Present, EXC → Excused, ABSENT → Absent.',
               'passage': 'The motion printed on the roll call names final passage, concurrence, adoption or a veto override '
                          '(“F I N A L  P A S S A G E”); amendment, tabling and other motions are not passage votes.',
               'unreadable': 'A roll call page whose marks cannot be placed under a column, or do not add up to the printed '
                             'totals, is skipped and logged.'},
        retrievals=f.log)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--budget-minutes', type=float, default=40)
    ap.add_argument('--delay', type=float, default=1.0)
    a = ap.parse_args(argv)
    return write(STATE, run(a.budget_minutes, a.delay))


if __name__ == '__main__':
    sys.exit(main())

"""Kentucky cannabis roll calls from the General Assembly's own Legislative Record, with no key. Writes
data/state-votes/KY.json through pipeline.votes_common.build_record, so vote_pages.py builds the page.
Owner direction, December 12, 2026. Run in GitHub Actions (.github/workflows/state-votes.yml).

Source: the Legislative Research Commission's Legislative Record on apps.legislature.ky.gov (no robots.txt; the
site answers 404 for it, which means no rules).
- Sessions: the archive https://apps.legislature.ky.gov/record/pastses.html and the current list on
  https://legislature.ky.gov/Legislation/Pages/default.aspx link each session as /record/<YY>rs/record.html or
  /record/<YY>ss/record.html.
- Bills: /record/<code>/all_bills_resolutions_title.html lists every bill and resolution with its official title
  ("AN ACT relating to ..."). A bill counts when that title names cannabis, marijuana, hemp or THC (votes_common.CANNABIS).
- Votes: each bill page (/record/<code>/hb47.html) links its vote history PDF (/record/<code>/hb47/vote_history.pdf)
  holding every floor roll call on the bill, House and Senate, with the members' surnames in columns under YEAS,
  NAYS, ABSTAINED (House) or PASSES (Senate) and NOT VOTING.

The vote PDFs give surnames only (with an initial where two members share a surname), so party and district are left
blank. Committee votes are not in the vote history and are not read. The names are read from pdftotext's layout text;
a roll call whose columns cannot be read with certainty (the names found do not match the printed count, or a name
does not sit in a column) is skipped and logged rather than guessed."""
import re
import shutil
import subprocess
import sys
from datetime import date
from urllib.parse import urljoin

from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, slug, strip_tags, write

BASE = 'https://apps.legislature.ky.gov/record/'
SESSION_LISTS = ('https://apps.legislature.ky.gov/record/pastses.html',
                 'https://legislature.ky.gov/Legislation/Pages/default.aspx')
VOTE_CODES = {'YEAS': 'Yea', 'NAYS': 'Nay', 'ABSTAINED': 'Abstain', 'PASSES': 'Abstain', 'NOT VOTING': 'Not voting'}
TALLY_KEY = {'YEAS': 'yea', 'NAYS': 'nay', 'ABSTAINED': 'abstain', 'PASSES': 'passes', 'NOT VOTING': 'not_voting'}
KIND = {'rs': 'Regular Session', 'ss': 'Special Session'}
PREFIX = {'hb': 'HB', 'sb': 'SB', 'hr': 'HR', 'sr': 'SR', 'hcr': 'HCR', 'scr': 'SCR', 'hjr': 'HJR', 'sjr': 'SJR'}
HEADING = re.compile(r'^\s*(YEAS|NAYS|ABSTAINED|PASSES|NOT VOTING)\s*:\s*(\d+)\s*$')
HEADER = re.compile(r'(?i)^\s*commonwealth of kentucky\b')
TIME = re.compile(r'\s(\d{1,2}:\d{2}:\d{2}\s*[AP]M)\s*$', re.I)


# ---- sessions and bills -------------------------------------------------------------------------------------------

def session_codes(html_pages, last_year):
    """Session codes ('23rs', '22ss') from the session list pages, plus every regular session from FROM_YEAR."""
    codes = set()
    for html in html_pages:
        for yy, kind in re.findall(r'/record/(\d\d)(rs|ss)/record\.html', html, re.I):
            codes.add(f'{yy}{kind.lower()}')
    for y in range(FROM_YEAR, last_year + 1):
        codes.add(f'{y % 100:02d}rs')
    return sorted((c for c in codes if 2000 + int(c[:2]) >= FROM_YEAR), key=lambda c: (c[:2], c[2:]), reverse=True)


def session_name(code):
    return f'{2000 + int(code[:2])} {KIND[code[2:]]}'


def bill_number(page):
    """'hb360' -> 'HB 360'."""
    m = re.fullmatch(r'([a-z]+)(\d+)', page.lower())
    return f'{PREFIX.get(m[1], m[1].upper())} {int(m[2])}' if m else page.upper()


def title_list(html, page_url):
    """Rows of all_bills_resolutions_title.html: [(page_name, bill page url, title)]."""
    out, seen = [], set()
    for row in re.findall(r'(?is)<tr[^>]*>(.*?)</tr>', html):
        cells = re.findall(r'(?is)<td[^>]*>(.*?)</td>', row)
        if len(cells) < 2:
            continue
        m = re.search(r'''href=["']([^"']*?/?([a-z]{2,3}\d+)\.html)["']''', cells[0], re.I)
        if not m:
            continue
        page = m[2].lower()
        if page in seen:
            continue
        seen.add(page)
        title = strip_tags(cells[-1]).replace('\n', ' ').strip()
        out.append((page, urljoin(page_url, m[1]), title))
    if out:
        return out
    # Fallback when the list is not a table: the title is the 'AN ACT ...' or '... RESOLUTION ...' text after each link.
    links = list(re.finditer(r'''(?is)<a[^>]+href=["']([^"']*?/?([a-z]{2,3}\d+)\.html)["'][^>]*>.*?</a>''', html))
    for n, m in enumerate(links):
        page = m[2].lower()
        if page in seen:
            continue
        seg = strip_tags(html[m.end():links[n + 1].start() if n + 1 < len(links) else len(html)])
        t = re.search(r'\b(AN ACT|AN? (?:JOINT |CONCURRENT |SIMPLE )?RESOLUTION)\b[^\n]*', seg)
        if t:
            seen.add(page)
            out.append((page, urljoin(page_url, m[1]), t.group().strip()))
    return out


def bill_page_info(html, page_url):
    """The vote history PDF link and the last action from a bill page."""
    m = re.search(r'''href=["']([^"']*vote_history\.pdf)["']''', html, re.I)
    last = re.search(r'(?i)\bLast Action\s*:?\s*([^\n]+)', strip_tags(html))
    status = last[1].strip() if last else None
    return (urljoin(page_url, m[1]) if m else None), status


# ---- the vote history PDF -----------------------------------------------------------------------------------------

def pdf_text(raw):
    """Layout text of a PDF with poppler's pdftotext (installed by the workflow)."""
    exe = shutil.which('pdftotext')
    if not exe:
        raise RuntimeError('pdftotext is not installed')
    return subprocess.run([exe, '-layout', '-enc', 'UTF-8', '-', '-'], input=raw, capture_output=True, check=True,
                          timeout=120).stdout.decode('utf-8', 'replace')


def column_names(lines):
    """Names laid out in columns, one per cell, or None when the columns cannot be read with certainty. Cells are
    separated by two or more spaces; every cell has to start at one of the column positions of the widest row."""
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


def split_blocks(text):
    """One block of lines per roll call: each starts at a 'Commonwealth of Kentucky' header."""
    blocks, cur = [], []
    for ln in text.replace('\f', '\n').splitlines():
        if HEADER.match(ln) and any(x.strip() for x in cur):
            blocks.append(cur)
            cur = []
        cur.append(ln)
    if any(x.strip() for x in cur):
        blocks.append(cur)
    return blocks


def parse_block(lines):
    """One roll call from its block of layout lines. Returns (roll, problem): roll is None when the block cannot be
    read with certainty, and problem says why."""
    head = '\n'.join(lines[:4]).upper()
    chamber = 'S' if 'SENATE' in head else 'H' if 'HOUSE OF REPRESENTATIVES' in head else None
    if not chamber:
        return None, 'no chamber in header'
    number = date_s = motion = None
    for i, ln in enumerate(lines):
        m = re.search(r'\b(RCS|RSN)#\s*(\d+)', ln)
        if m and number is None:
            number = m[2]
            for nxt in lines[i + 1:i + 4]:
                d = re.search(r'\b(\d{1,2})/(\d{1,2})/(\d{4})\b', nxt)
                if d:
                    date_s = f'{d[3]}-{int(d[1]):02d}-{int(d[2]):02d}'
                t = TIME.search(nxt)
                if t and nxt[:t.start()].strip():
                    motion = re.sub(r'\s{2,}', ' ', nxt[:t.start()].strip())
            break
    if not (number and date_s):
        return None, 'no roll call number or date'
    heads = [(i, HEADING.match(ln)) for i, ln in enumerate(lines)]
    heads = [(i, m[1], int(m[2])) for i, m in heads if m]
    last = {}
    for n, (i, label, count) in enumerate(heads):
        last[label] = n  # the summary lists each label first; the name section is the last heading with that label
    votes, tally = [], {}
    for label, n in last.items():
        i, _, count = heads[n]
        end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        names = column_names(lines[i + 1:end])
        if names is None:
            return None, f'{label}: names not in clean columns'
        if len(names) != count:
            return None, f'{label}: printed {count}, read {len(names)}'
        tally[TALLY_KEY[label]] = count
        votes += [(name, VOTE_CODES[label]) for name in names]
    if not votes:
        return None, 'no names'
    return {'chamber': chamber, 'number': number, 'date': date_s, 'motion': motion or '', 'votes': votes,
            'tally': tally}, None


def parse_vote_history(text):
    """[(roll or None, problem)] for every roll call in a vote history PDF's layout text."""
    return [parse_block(b) for b in split_blocks(text)]


def person(chamber, name):
    """Key and person record for a surname as printed ('Bratcher K.', 'Huff T', 'Frazier Gordon')."""
    key = f'{chamber}-{slug(name)}'
    last = re.sub(r'\s+[A-Z]\.?$', '', name).strip()
    return key, {'name': name, 'last_name': last, 'party': None, 'district': None,
                 'role': 'Rep' if chamber == 'H' else 'Sen'}


def to_rolls(parsed, code, bill, title, bill_link, status, source):
    rolls, people = [], {}
    year = 2000 + int(code[:2])
    for rc in parsed:
        votes = []
        for name, vote in rc['votes']:
            key, p = person(rc['chamber'], name)
            people.setdefault(key, p)
            votes.append((key, vote))
        rolls.append({'session_name': session_name(code), 'year_start': year, 'year_end': year, 'bill': bill,
                      'title': title, 'bill_link': bill_link, 'status': status, 'date': rc['date'],
                      'chamber': rc['chamber'], 'committee': None, 'motion': rc['motion'], 'source': source,
                      'seq': rc['number'], 'votes': votes, 'tally': rc['tally']})
    return rolls, people


# ---- run ----------------------------------------------------------------------------------------------------------

def run(last_year=None):
    last_year = last_year or date.today().year
    f = Fetcher(delay=1.0)
    lists = []
    for url in SESSION_LISTS:
        try:
            lists.append(f.text(url))
        except Exception as e:  # noqa: BLE001
            print(f'KY: session list failed {url}: {e}')
    rolls, people, skipped = [], {}, []
    for code in session_codes(lists, last_year):
        list_url = f'{BASE}{code}/all_bills_resolutions_title.html'
        try:
            bills = title_list(f.text(list_url), list_url)
        except Exception as e:  # noqa: BLE001
            print(f'KY {code}: bill list failed: {e}')
            continue
        hits = [b for b in bills if CANNABIS.search(b[2])]
        print(f'KY {code}: {len(bills)} bills and resolutions, {len(hits)} cannabis')
        for page, bill_url, title in hits:
            bill = bill_number(page)
            try:
                pdf_url, status = bill_page_info(f.text(bill_url), bill_url)
                if not pdf_url:
                    continue
                parsed = parse_vote_history(pdf_text(f.get(pdf_url)))
            except Exception as e:  # noqa: BLE001
                print(f'KY {code} {bill}: failed: {e}')
                continue
            good = []
            for n, (rc, problem) in enumerate(parsed, 1):
                if rc:
                    good.append(rc)
                else:
                    skipped.append({'url': pdf_url, 'roll_call': n, 'reason': problem})
                    f.log.append({'url': pdf_url, 'tried_on': date.today().isoformat(),
                                  'result': f'roll call {n} skipped: {problem}'})
            r, p = to_rolls(good, code, bill, title, bill_url, status, pdf_url)
            rolls += r
            for k, v in p.items():
                people.setdefault(k, v)
    if skipped:
        print(f'KY: {len(skipped)} roll calls skipped as unreadable: {skipped[:20]}')
    rec = build_record('KY', rolls, people, source={
        'name': 'Kentucky General Assembly: Legislative Record (Legislative Research Commission)',
        'url': 'https://apps.legislature.ky.gov/record/pastses.html',
        'note': 'Each bill’s vote history PDF from the Legislative Record; every roll call links to the PDF it came from. '
                'The vote records list surnames only (with an initial where two members share one), so party and '
                'district are not given; committee votes are not in these files.'},
        rules={'vote_codes': 'YEAS → Yea, NAYS → Nay, ABSTAINED (House) → Abstain, PASSES (a senator who passes when '
                             'called, Senate) → Abstain, NOT VOTING → Not voting.',
               'passage': 'Floor votes whose motion reads as passage (Pass, Final Passage, concurrence, conference '
                          'report, veto override), not amendment votes; worked out by votes_common.is_passage.',
               'unreadable': 'A roll call whose name columns do not add up to the printed count is skipped and logged.'},
        retrievals=f.log)
    return write('KY', rec)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--to-year', type=int, default=date.today().year)
    a = ap.parse_args(argv)
    return run(a.to_year)


if __name__ == '__main__':
    sys.exit(main())

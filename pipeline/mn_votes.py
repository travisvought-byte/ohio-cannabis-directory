"""Minnesota cannabis roll calls from the Minnesota House's own recorded floor votes, with no key. Writes
data/state-votes/MN.json through pipeline.votes_common.build_record, so vote_pages.py builds the page. Owner direction,
December 12, 2026. Run in GitHub Actions (.github/workflows/open-state-votes.yml): python -m pipeline.mn_votes

Source: the House Chamber Voting System pages on www.house.mn.gov (robots.txt disallows only /Fiscal2/).
- Sessions: https://www.house.mn.gov/Votes/Summary/<key> links every session (e.g. 300 = 2023 - 2024 Regular Session).
- Bills: the page's own data call, POST https://www.house.mn.gov/Votes/GetVoteSummary {"SessionKey": <key>,
  "sortOption": "BillNumber"}, lists every bill with a recorded House floor vote, with its official short description.
  A bill counts when that description names cannabis, marijuana, hemp or THC (votes_common.CANNABIS).
- Votes: https://www.house.mn.gov/votes/Details?BillNumber=HF0100&SessionKey=300 gives each roll call: the action
  ("CALENDAR FOR THE DAY", "Amendment"), the amendment number and author, the printed yeas and nays, the House Journal
  page, the date, and the names of those who voted yes and no.

The House lists yes and no votes only; members who did not vote are not named, so the page shows yes and no. Names are
printed as the House prints them (surname, with initials where two members share it); party and district are filled
later from the Open States people dataset (pipeline/party_fill.py), labeled as a secondary source. A roll call whose
names do not add up to the printed totals is skipped and logged rather than guessed. Committee votes are not in this
system and are not read.

Senate: the Senate prints its roll calls only in the Senate Journal. The journal list on www.senate.mn
(https://www.senate.mn/journals/journal_list.php) links one PDF per legislative day for the current biennium only
(2025-2026, including the 2025 special session); earlier Senate journals are not linked there, so Senate votes before
2025 are not read. Each day's journal is read as layout text (poppler's pdftotext). A roll call is the paragraph "The
roll was called, and there were yeas N and nays N, as follows:" with the names under "Those who voted in the
affirmative were:" and "Those who voted in the negative were:". It is tied to the bill named in the nearest earlier
"S.F. No. N was read the third time", "moved to amend S.F. No. N", "Conference Committee Report on S.F. No. N" or
"S.F. No. N: A bill for an act" line, with no section heading in between; the question voted on is the journal's own
"The question was taken on ..." sentence. A bill counts when its official title in the journal ("A bill for an act
relating to ...") names cannabis, marijuana, hemp or THC. A roll call whose names do not add up to the printed totals,
or whose bill cannot be told, is skipped and logged rather than guessed."""
import html as _html
import json
import re
import shutil
import subprocess
from datetime import date, datetime

from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, slug, write

STATE = 'MN'
BASE = 'https://www.house.mn.gov'
SUMMARY = BASE + '/Votes/Summary/{key}'
LIST = BASE + '/Votes/GetVoteSummary'
DETAILS = BASE + '/votes/Details?BillNumber={bill}&SessionKey={key}'
BILL_PAGE = 'https://www.revisor.mn.gov/bills/bill.php?b={body}&f={bill}&ssn={ssn}&y={year}'
SESSION_LINK = re.compile(r'href="/Votes/Summary/(\d+)"[^>]*>\s*([^<]+?)\s*<', re.I)
SESSION_NAME = re.compile(r'(\d{4})(?:\s*-\s*(\d{4}))?\s+(.*Session)', re.I)
BILL_NO = re.compile(r'^(HF|SF)0*(\d+)$', re.I)
SKIPPED = []
JOURNAL_LIST = 'https://www.senate.mn/journals/journal_list.php'
JOURNAL_BASE = 'https://www.senate.mn'
JOURNAL_FILE = re.compile(r'href="(/journals/+(\d{4})-(\d{4})/(\d{4})(\d{2})(\d{2})\d*(_ss\d+)?\.pdf)"', re.I)
EVEN_HEAD = re.compile(r'^\s*(\d+[a-z]?)\s+JOURNAL OF THE SENATE\s+\[\s*\d+\w*\s+DAY\s*$', re.I)
ODD_HEAD = re.compile(r'^\s*\d+\w*\s+DAY\]\s+[A-Z]+DAY,\s+[A-Z]+\s+\d{1,2},\s+\d{4}\s+(\d+[a-z]?)\s*$', re.I)
DAY_DATE = re.compile(r'St\. Paul, Minnesota, \w+day, (\w+ \d{1,2}, \d{4})')
TITLE = re.compile(r'([SH])\.F\. No\. (\d+):?\s+A bill for an act\s+(.{20,900}?)(?:\.\s*\n|$)', re.S)
TITLE_CC = re.compile(r'REPORT ON ([SH])\.F\. No\. (\d+)\s+A bill for an act\s+(.{20,900}?)(?:\.\s*\n|$)', re.S)
MARK = re.compile(r'([SH])\.F\. No\. (\d+)(?=:\s+A bill| was read the third time| and the Conference Committee Report)'
                  r'|moved to amend ([SH])\.F\. No\. (\d+)'
                  r'|Conference Committee Report\s+on\s+([SH])\.F\. No\. (\d+)')
BARRIER = re.compile(r'\n\s*(?:INTRODUCTION AND FIRST READING|MOTIONS AND RESOLUTIONS|MESSAGES FROM THE HOUSE|'
                     r'REPORTS OF COMMITTEES|SECOND READING|EXECUTIVE AND OFFICIAL COMMUNICATIONS|MEMBERS EXCUSED|'
                     r'ADJOURNMENT|CALL OF THE SENATE|RECESS)\b[^\n]*\n')
ROLL = re.compile(r'The roll was called, and there were yeas (\d+) and nays (\d+), as follows:')
QUESTION = re.compile(r'The question was taken on (.{5,300}?)\.\s*(?=\n)', re.S)
STOP = re.compile(r'Pursuant to Rule|Those who voted in the negative were:|\n\s*(?:The |So |Senator |Senators )')


def sessions(page):
    """[(key, name, year_start, year_end)] from the Summary page's session links."""
    out, seen = [], set()
    for key, name in SESSION_LINK.findall(page):
        name = _html.unescape(name).strip()
        m = SESSION_NAME.search(name)
        if not m or key in seen:
            continue
        seen.add(key)
        y1 = int(m[1])
        out.append((int(key), f'{m[1]}{"-" + m[2] if m[2] else ""} {m[3].strip()}', y1, int(m[2] or y1)))
    return out


def cell_text(td):
    return [_html.unescape(re.sub(r'<[^>]+>', '', p)).replace('\xa0', ' ').strip()
            for p in re.split(r'(?i)<br\s*/?>', td) if re.sub(r'<[^>]+>', '', p).strip()]


def names(block):
    return [n for n in (_html.unescape(re.sub(r'<[^>]+>', '', t)).replace('\xa0', ' ').strip()
                        for t in re.findall(r'(?is)<td>(.*?)(?=<td>|</tr>|</table>)', block)) if n]


def us_date(text):
    m = re.search(r'(\d{1,2})/(\d{1,2})/(\d{4})', text or '')
    return f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}' if m else None


def details(page):
    """Roll calls on one Details page: dicts with motion, amendment, yeas/nays printed, journal page, date, yes, no."""
    out = []
    for panel in re.split(r'(?i)<div class="collapsible-panel"', page)[1:]:
        head = re.search(r'(?is)<tbody>(.*?)</tbody>', panel)
        if not head:
            continue
        tds = re.findall(r'(?is)<td[^>]*>(.*?)</td>', head[1])
        if len(tds) < 7:
            continue
        desc, amend = cell_text(tds[1]), cell_text(tds[2])
        try:
            yeas, nays = int(re.sub(r'\D', '', tds[3]) or 0), int(re.sub(r'\D', '', tds[4]) or 0)
        except ValueError:
            continue
        yes_part = re.search(r'(?is)voted in the affirmative were:(.*?)</table>', panel)
        no_part = re.search(r'(?is)voted in the negative were:(.*?)</table>', panel)
        out.append({'action': [d for d in desc if not re.match(r'(?i)^[HS]\.F\. NO\.', d)], 'amendment': amend,
                    'yeas': yeas, 'nays': nays, 'journal_page': cell_text(tds[5])[0] if cell_text(tds[5]) else None,
                    'date': us_date(tds[6]), 'yes': names(yes_part[1]) if yes_part else [],
                    'no': names(no_part[1]) if no_part else []})
    return out


def motion_of(rc):
    words = ' / '.join(a.title() if a.isupper() else a for a in rc['action']) or 'Floor vote'
    if rc['amendment']:
        words += ': amendment ' + ' by '.join(rc['amendment'][:2])
    if rc['journal_page']:
        words += f' (House Journal page {rc["journal_page"]})'
    return words


def bill_label(number):
    m = BILL_NO.match(number or '')
    return (f'{m[1].upper()} {int(m[2])}', m[1].upper()) if m else (number, None)


def rolls_for(key, sname, y1, y2, bill, info, page, people, source_url):
    label, kind = bill_label(bill)
    ssn = info.get('SessionNumber') or 0
    leg = info.get('LegislativeYear') or key
    link = BILL_PAGE.format(body='House' if kind == 'HF' else 'Senate', bill=bill.upper(), ssn=ssn, year=y1)
    out = []
    for i, rc in enumerate(details(page)):
        if len(rc['yes']) != rc['yeas'] or len(rc['no']) != rc['nays']:
            SKIPPED.append(f'{sname} {label} {rc["date"]}: printed {rc["yeas"]}-{rc["nays"]}, '
                           f'names {len(rc["yes"])}-{len(rc["no"])}')
            continue
        votes = []
        for nm, vt in [(n, 'Yea') for n in rc['yes']] + [(n, 'Nay') for n in rc['no']]:
            pk = f'H{leg}-{slug(nm)}'
            people.setdefault(pk, {'name': nm, 'last_name': nm.split(',')[0].strip(), 'party': None, 'district': None,
                                   'role': 'Rep'})
            votes.append((pk, vt))
        motion = motion_of(rc)
        last = rc['action'][-1] if rc['action'] else ''
        passage = not rc['amendment'] and bool(re.match(r'(?i)(re)?passage\b', last.strip()))
        out.append({'session_name': sname, 'year_start': y1, 'year_end': y2, 'bill': label,
                    'title': info.get('ShortDescription') or '', 'bill_link': link, 'date': rc['date'], 'chamber': 'H',
                    'committee': None, 'motion': motion, 'source': source_url, 'votes': votes, 'passage': passage,
                    'tally': {'yea': rc['yeas'], 'nay': rc['nays']}, 'seq': i})
    return out


def pdf_text(raw):
    exe = shutil.which('pdftotext')
    if not exe:
        raise RuntimeError('pdftotext is not installed')
    return subprocess.run([exe, '-layout', '-enc', 'UTF-8', '-', '-'], input=raw, capture_output=True, check=True,
                          timeout=300).stdout.decode('utf-8', 'replace')


def journal_files(page):
    """[(url, session_name, year_start, year_end, file_date, special)] for each day's journal on the list page."""
    out, seen = [], set()
    for path, b1, b2, y, mo, d, ss in JOURNAL_FILE.findall(page):
        url = JOURNAL_BASE + re.sub(r'/journals/+', '/journals/', path)
        if url in seen:
            continue
        seen.add(url)
        if ss:
            n = int(re.sub(r'\D', '', ss))
            name = f'{y} {["", "First", "Second", "Third", "Fourth"][n] if n < 5 else str(n)} Special Session'
            out.append((url, name, int(y), int(y), f'{y}-{mo}-{d}', n))
        else:
            out.append((url, f'{b1}-{b2} Regular Session', int(b1), int(b2), f'{y}-{mo}-{d}', 0))
    return out


def clean_journal(text):
    """(text without page headers or zero-width spaces, [(offset, page number)])."""
    parts, pages, pos = [], [], 0
    for page in text.replace('\u200b', '').split('\f'):
        keep, num = [], None
        for line in page.split('\n'):
            m = EVEN_HEAD.match(line) or ODD_HEAD.match(line)
            if m:
                num = num or m[1]
                continue
            keep.append(line)
        chunk = '\n'.join(keep) + '\n'
        pages.append((pos, num))
        parts.append(chunk)
        pos += len(chunk)
    return ''.join(parts), pages


def page_at(pages, offset):
    num = None
    for start, n in pages:
        if start > offset:
            break
        num = n or num
    return num


def name_list(block):
    return [t.strip() for line in block.split('\n') for t in re.split(r'\s{2,}', line) if t.strip()]


def titles_in(text, titles):
    """Record each bill's official title ("relating to ...") from the journal, first one seen wins."""
    for rx in (TITLE, TITLE_CC):
        for kind, num, title in rx.findall(text):
            title = re.sub(r'\s+', ' ', title).strip()
            short = re.split(r';\s*(?:amending|proposing|repealing)\b', title)[0].strip()
            titles.setdefault(f'{kind}F {int(num)}', 'A bill for an act ' + short)


def senate_rolls(text, pages):
    """Roll calls in one day's journal: dicts with bill (or None), question, yeas, nays, yes, no, page."""
    out = []
    for m in ROLL.finditer(text):
        yeas, nays = int(m[1]), int(m[2])
        before = text[max(0, m.start() - 60000):m.start()]
        q = list(QUESTION.finditer(before[-3000:]))
        question = re.sub(r'\s+', ' ', q[-1][1]).strip() if q else ''
        marks = list(MARK.finditer(before))
        bill = None
        if marks:
            last = marks[-1]
            g = [x for x in last.groups() if x]
            if not BARRIER.search(before[last.end():]):
                bill = f'{g[0]}F {int(g[1])}'
        rest = text[m.end():m.end() + 6000]
        yes, no = [], []
        a = re.match(r'\s*Those who voted in the affirmative were:', rest)
        cur = 0
        if a:
            stop = STOP.search(rest, a.end())
            yes = name_list(rest[a.end():stop.start() if stop else len(rest)])
            cur = stop.start() if stop else len(rest)
            if rest[cur:].startswith('Pursuant to Rule'):
                nxt = re.search(r'\n\s*\n|Those who voted in the negative were:', rest[cur:])
                cur += nxt.start() if nxt else 0
        n = re.match(r'\s*Those who voted in the negative were:', rest[cur:])
        if n:
            start = cur + n.end()
            stop = STOP.search(rest, start)
            no = name_list(rest[start:stop.start() if stop else len(rest)])
        out.append({'bill': bill, 'question': question, 'yeas': yeas, 'nays': nays, 'yes': yes, 'no': no,
                    'page': page_at(pages, m.start())})
    return out


def senate_record_rolls(day, rcs, titles, people, url, seq0=0):
    """Turn one journal's cannabis roll calls into votes_common roll dicts."""
    _, sname, y1, y2, fdate, special = day['file']
    out = []
    for i, rc in enumerate(rcs):
        if not rc['bill'] or not CANNABIS.search(titles.get(rc['bill'], '')):
            continue
        if re.search(r'(?i)\bresolution\b', rc['question']):
            continue
        label = rc['bill']
        if len(rc['yes']) != rc['yeas'] or len(rc['no']) != rc['nays']:
            SKIPPED.append(f'Senate {sname} {label} {day["date"]} page {rc["page"]}: printed {rc["yeas"]}-{rc["nays"]}, '
                           f'names {len(rc["yes"])}-{len(rc["no"])}')
            continue
        votes = []
        for nm, vt in [(n, 'Yea') for n in rc['yes']] + [(n, 'Nay') for n in rc['no']]:
            pk = f'S{y1}-{slug(nm)}'
            people.setdefault(pk, {'name': nm, 'last_name': nm, 'party': None, 'district': None, 'role': 'Sen'})
            votes.append((pk, vt))
        q = rc['question'] or 'Floor vote'
        motion = q[0].upper() + q[1:] + (f' (Senate Journal page {rc["page"]})' if rc['page'] else '')
        link = BILL_PAGE.format(body='House' if label.startswith('HF') else 'Senate', bill=label.replace(' ', ''),
                                ssn=special, year=y1 if not special else fdate[:4])
        out.append({'session_name': sname, 'year_start': y1, 'year_end': y2, 'bill': label,
                    'title': titles.get(label, ''), 'bill_link': link, 'date': day['date'], 'chamber': 'S',
                    'committee': None, 'motion': motion, 'source': url, 'votes': votes,
                    'passage': bool(re.match(r'(?i)(?:the )?(?:re)?passage of the bill', q)),
                    'tally': {'yea': rc['yeas'], 'nay': rc['nays']}, 'seq': seq0 + i})
    return out


def senate(f, people, titles):
    """All cannabis Senate roll calls in the journals the Senate links. Titles from every day are read first, since a
    bill's title is printed when it is introduced, often days before its floor vote."""
    try:
        listing = f.get(JOURNAL_LIST).decode('utf-8', 'replace')
    except Exception as e:  # noqa: BLE001
        print(f'MN Senate journal list failed ({e})')
        return []
    days = []
    for fl in journal_files(listing):
        if fl[3] < FROM_YEAR:
            continue
        try:
            text, pages = clean_journal(pdf_text(f.get(fl[0])))
        except Exception as e:  # noqa: BLE001
            print(f'MN Senate journal {fl[0]} failed ({e})')
            continue
        dm = DAY_DATE.search(text)
        try:
            d = datetime.strptime(dm[1], '%B %d, %Y').date().isoformat() if dm else fl[4]
        except ValueError:
            d = fl[4]
        titles_in(text, titles)
        days.append({'file': fl, 'date': d, 'rcs': senate_rolls(text, pages)})
    rolls = []
    for day in days:
        new = senate_record_rolls(day, day['rcs'], titles, people, day['file'][0], seq0=1000 + len(rolls))
        rolls += new
        nb = sum(1 for r in day['rcs'] if r['bill'] is None)
        print(f'MN Senate {day["date"]} ({day["file"][0].rsplit("/", 1)[-1]}): {len(day["rcs"])} roll calls, '
              f'{len(new)} on cannabis bills, {nb} not tied to a bill')
    print('MN Senate cannabis bills voted:', sorted({r['bill'] for r in rolls}))
    return rolls


def run(today=None):
    f = Fetcher(delay=1.5, timeout=120)
    first = SUMMARY.format(key=300)
    page = f.get(first).decode('utf-8', 'replace')
    rolls, people, motions = [], {}, set()
    for key, sname, y1, y2 in sessions(page):
        if y2 < FROM_YEAR:
            continue
        try:
            items = json.loads(f.get(LIST, data=json.dumps({'SessionKey': key, 'sortOption': 'BillNumber'}).encode(),
                                     headers={'Content-Type': 'application/json; charset=utf-8'}))
        except Exception as e:  # noqa: BLE001
            print(f'MN {sname}: bill list failed ({e})')
            continue
        picked = [it for it in items if CANNABIS.search(it.get('ShortDescription') or '')]
        got = 0
        for it in picked:
            url = DETAILS.format(bill=it['Number'], key=key)
            try:
                det = f.get(url).decode('utf-8', 'replace')
            except Exception as e:  # noqa: BLE001
                print(f'MN {sname} {it["Number"]}: vote page failed ({e})')
                continue
            new = rolls_for(key, sname, y1, y2, it['Number'], it, det, people, url)
            motions.update(r['motion'].split(' (House Journal')[0].split(': amendment')[0] for r in new)
            rolls += new
            got += len(new)
        print(f'MN {sname} (key {key}): {len(items)} bills with House floor votes, {len(picked)} cannabis bills, '
              f'{got} roll calls')
    print('MN actions seen:', sorted(motions))
    rolls += senate(f, people, {})
    for s in SKIPPED:
        print('MN skipped (names do not match printed totals):', s)
    return write(STATE, record(rolls, people, f.log))


def record(rolls, people, log=None):
    return build_record(
        STATE, rolls, people,
        {'name': 'Minnesota House of Representatives: recorded roll call floor votes (House Chamber Voting System)',
         'url': SUMMARY.format(key=300), 'publisher': 'Minnesota House of Representatives',
         'note': 'House floor votes come from the House Chamber Voting System; the House says the House Journal is the '
                 'official record of each roll call, and each vote shows its journal page. Senate floor votes come '
                 'from the Senate Journal PDFs linked at ' + JOURNAL_LIST + ', which links the 2025-2026 journals '
                 'only, so Senate votes before 2025 are not shown. Both chambers print yes and no votes only; '
                 'members not voting are not named.',
         'retrieved_on': date.today().isoformat()},
        {'bill_match': "official short description names cannabis, marijuana, hemp or THC",
         'chambers': 'House floor votes (2017 on); Senate floor votes (2025 on, from the Senate Journal)',
         'skipped': SKIPPED},
        log)


if __name__ == '__main__':
    raise SystemExit(run())

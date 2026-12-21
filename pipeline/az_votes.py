"""Arizona cannabis roll calls from the Arizona House and Senate Journals, the chambers' own official record (no key).
Writes data/state-votes/AZ.json through pipeline.votes_common.build_record, so vote_pages.py builds the page. Owner
direction, December 12, 2026. Run in GitHub Actions: python -m pipeline.az_votes

Where Arizona publishes its votes (checked December 21, 2026):
- www.azleg.gov (robots.txt: "User-agent: *", "Crawl-delay: 120"; disallows /FormatDocument.asp, /DocumentsForBill.asp,
  /xml/, /search/, /Wordpress/ and others) has no roll-call pages of its own. Its bill pages and vote details live on
  apps.azleg.gov, whose robots.txt disallows everything, so they are not read. Its "Introduced Bills" page
  (www.azleg.gov/bills/) lists the bills of the session the site currently shows (bill number, short title and a
  link to apps.azleg.gov/BillStatus/BillOverview/<id>); the session is chosen in the browser, not in the address
  (?SessionID= is ignored), so it is read once, only to link the current session's bills to their bill pages.
  At 120 seconds a request, reading bill histories there is not practical and is not needed.
- The House Journal and the Senate Journal print every floor roll call with each member's name. Each chamber posts
  one PDF per year on its own site: the list https://www.azhouse.gov/house-journal/ links
  https://www.azhouse.gov/HouseJournals/<year> House Journal.pdf, and https://www.azsenate.gov/senate-journals/ links
  https://www.azsenate.gov/SenateJournals/<year> Senate Journal.pdf, each with its "Last Modified" date. Both sites'
  robots.txt disallow only their WordPress admin folder and set no crawl delay; requests are spaced 2 seconds apart.
  A year's journal is posted after the session ends (December 2026: the 2026 House Journal is posted, the 2026 Senate
  Journal is not yet), so the newest year of one chamber can be missing until the clerk posts it.

How a journal is read (poppler's pdftotext -layout; about 20 PDFs of 6-17 MB from 2017 on, newest first):
- Each page starts with the clerk's running head ("JOURNAL OF THE HOUSE  81", "Thursday, February 13, 2025  167",
  "Thirty-second Day"); the date in that head is the legislative day of the page and is the date given to its votes.
  The head is removed before reading, since a page break can fall inside a roll call. A vote printed on a page where
  a day ends (ADJOURNMENT ... ATTEST) and after that point is skipped and logged rather than dated by guess.
- A floor roll call is a measure line ("House Bill 2179: An Act amending section 36-2859, ARS; relating to marijuana.")
  followed directly by "AYES 51: names", "NAYS 3: names" (the Senate prints "NOES"), "NOT VOTING 6: names" and any
  "EXCUSED" or "ABSENT" lists. The question is the clerk's sentence above it ("The following measure was read the third
  time by number and title, PASSED on roll call vote ...") or, without one, the section head (CONSENT CALENDAR).
  The clerk's note printed under a roll call ("(Requirement For Enactment Initiative Referendum)", "(Senate Bill 1009
  passed with the emergency.)") is kept as the vote's result note.
- A measure counts when its official title in the journal names cannabis, marijuana, hemp or THC
  (votes_common.CANNABIS). A roll call is kept only when the names under each list add up to the number the clerk
  printed for it; otherwise it is skipped and logged.
- A year's journal also holds that year's special sessions, each opened by a cover page ("FIFTY-FIFTH LEGISLATURE
  FIRST SPECIAL SESSION ... SESSION CONVENED TUESDAY, JUNE 15, 2021 ... ADJOURNED SINE DIE THURSDAY, JUNE 17 2021").
  Votes after such a cover are filed under that special session when their date falls inside its dates; a vote dated
  outside them is skipped and logged. (In the 2021 House Journal the special session follows the regular session's
  sine die and index.)
- The clerk's printed count and the names under it sometimes differ in the journal itself (2021 House Journal, June
  25: "AYES 56" over 55 names for SB 1833 and SB 1834); such roll calls are skipped and logged, never completed.

Cost of a run: three small pages (the two journal lists and www.azleg.gov/bills/) and one PDF per chamber and year,
about 19 PDFs and 200 MB for 2017-2026, so a single run reads the whole history in roughly 10-20 minutes; the time
budget (BUDGET) only matters if the chamber sites slow down, and journals left unread are listed in the record.

Names are printed as the clerk prints them (surname, with an initial where two members share it, e.g. "Carter N",
and in some years the district, e.g. "Farnsworth D (16)"); "Speaker" and "President" before the presiding officer's
name and the "*" that marked members voting remotely in 2021 are dropped from the name. Party and district are not
printed beside the votes and are filled later from the Open States people dataset (pipeline/party_fill.py), labeled as
a secondary source. (Each journal's front matter lists the members with party and city under their full names, which
is not the form the roll calls print, so it is not matched here.) Committee votes are not printed member by member
in the journals and are not read."""
import re
import shutil
import subprocess
import time
import unicodedata
from datetime import date, datetime
from urllib.parse import quote

from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, slug, write

STATE = 'AZ'
LISTS = {'H': 'https://www.azhouse.gov/house-journal/', 'S': 'https://www.azsenate.gov/senate-journals/'}
BILLS = 'https://www.azleg.gov/bills/'
BUDGET = 100 * 60  # seconds; the pull job stops at 120 minutes, so the newest journals are read first
SKIPPED, NOT_READ = [], []

JOURNAL_LINK = re.compile(r'href="(https://www\.az(?:house|senate)\.gov/(?:House|Senate)Journals/(\d{4}) (?:House|Senate) '
                          r'Journal\.pdf)"[^>]*>[^<]*</a>\s*</th>\s*<td[^>]*>\s*([\d/]*)', re.I)
BILL_ROW = re.compile(r'href="(https://apps\.azleg\.gov/BillStatus/BillOverview/\d+)"[^>]*>\s*([A-Z]{2,4})(\d+)\s*</a>'
                      r'\s*</th>\s*<td>([^<]*)</td>')
SESSION_OPTION = re.compile(r'id="SessionControl"\s*>\s*<option value="\d+">(\d{4}) - ([^<]+)</option>')

MONTHS = 'January|February|March|April|May|June|July|August|September|October|November|December'
WEEKDAY_DATE = rf'(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),\s+(?:{MONTHS})\s+\d{{1,2}},\s+\d{{4}}'
HEAD_JOURNAL = re.compile(r'^\s*(?:(\d+)\s+)?JOURNAL OF THE (?:HOUSE|SENATE)(?:\s+(\d+))?\s*$')
HEAD_DATE = re.compile(rf'^\s*(?:(\d+)\s+)?({WEEKDAY_DATE})(?:\s+(\d+))?\s*$')
HEAD_DAY = re.compile(r'^\s*(?:[A-Z][a-z]+[- ])*[A-Z][a-z]+(?:-[a-z]+)? [Dd]ay\s*$')
COVER = re.compile(r'LEGISLATURE\s+(FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|SEVENTH)\s+(REGULAR|SPECIAL)\s+SESSION\b')
CONVENED = re.compile(r'SESSION CONVENED\s+[A-Z]+,\s+([A-Z]+ \d{1,2},? \d{4})')
ADJOURNED = re.compile(r'ADJOURNED SINE DIE\s+[A-Z]+,\s+([A-Z]+ \d{1,2},? \d{4})')

KINDS = {'Bill': 'B', 'Concurrent Resolution': 'CR', 'Joint Resolution': 'JR', 'Concurrent Memorial': 'CM',
         'Joint Memorial': 'JM', 'Memorial': 'M', 'Resolution': 'R'}
MEASURE = re.compile(r'^\s*(House|Senate) (Bill|Concurrent Resolution|Joint Resolution|Concurrent Memorial|Joint Memorial|'
                     r'Memorial|Resolution) (\d+)(?:\s*\(([^)]*)\))?:\s+(.*)$')
VOTE_HEAD = re.compile(r'^\s*(AYES|NAYS|NOES|NOT VOTING|EXCUSED|ABSENT|PRESENT)\s+(\d+)\s*:\s*(.*)$')
VOTE_TEXT = {'AYES': 'Yea', 'NAYS': 'Nay', 'NOES': 'Nay', 'NOT VOTING': 'Not voting', 'EXCUSED': 'Excused',
             'ABSENT': 'Absent', 'PRESENT': 'Present'}
TALLY_KEY = {'AYES': 'yea', 'NAYS': 'nay', 'NOES': 'nay', 'NOT VOTING': 'not_voting', 'EXCUSED': 'excused',
             'ABSENT': 'absent', 'PRESENT': 'present'}
SECTION = re.compile(r"^\s{6,}([A-Z][A-Z0-9 ,&'’/-]{3,}[A-Z])\s*$")  # a centered head, e.g. THIRD READING OF BILLS
CAPS = re.compile(r"^\s*[A-Z][A-Z0-9 ,&'’/.:-]{3,}\s*$")  # any line in capitals ends a list of names
PREAMBLE = re.compile(r'^\s*The following (?:measures?|bills?|memorials?|resolutions?)\b', re.I)
REMOTE_NOTE = re.compile(r'^\s*\*\s*-?\s*Member', re.I)
NAME = re.compile(r"^[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'’\-]*(?: [A-Za-zÀ-ÖØ-öø-ÿ'’\-]+){0,3}(?: \(\d{1,2}\))?$")
TITLE_PREFIX = re.compile(r'^(?:Speaker Pro Tem(?:pore)?|President Pro Tem(?:pore)?|Speaker|President)\s+')
PASSAGE_RX = re.compile(r'third (?:time|reading)|final (?:time|reading|passage)|consent calendar', re.I)
DAY_END = re.compile(r'^\s*ATTEST:\s*$')
ORDINAL = {'FIRST': 'First', 'SECOND': 'Second', 'THIRD': 'Third', 'FOURTH': 'Fourth', 'FIFTH': 'Fifth',
           'SIXTH': 'Sixth', 'SEVENTH': 'Seventh'}


def journal_list(page):
    """[(url, year, last_modified 'MM/DD/YYYY' or '')] from a chamber's journal list, years from FROM_YEAR, newest first."""
    out = {}
    for url, year, mod in JOURNAL_LINK.findall(page):
        if int(year) >= FROM_YEAR:
            out.setdefault(int(year), (url, int(year), mod))
    return [out[y] for y in sorted(out, reverse=True)]


def current_bills(page):
    """(year, session words, {bill label: (link, short title)}) from www.azleg.gov/bills/ for the session it shows."""
    m = SESSION_OPTION.search(page)
    rows = {f'{p} {int(n)}': (link, t.strip()) for link, p, n, t in BILL_ROW.findall(page)}
    return (int(m[1]), m[2].strip(), rows) if m else (None, None, rows)


def pdf_text(raw):
    exe = shutil.which('pdftotext')
    if not exe:
        raise RuntimeError('pdftotext (poppler) is not installed')
    return subprocess.run([exe, '-layout', '-enc', 'UTF-8', '-', '-'], input=raw, capture_output=True, check=True,
                          timeout=600).stdout.decode('utf-8', 'replace')


def parse_date(text):
    t = re.sub(r'\s+', ' ', text.replace(',', ', ')).replace(' ,', ',').strip()
    for fmt in ('%A, %B %d, %Y', '%B %d, %Y', '%B %d %Y'):
        try:
            return datetime.strptime(re.sub(r',\s*,', ',', t).title(), fmt).date().isoformat()
        except ValueError:
            continue
    return None


def pages_of(text):
    """[{'lines', 'date', 'page', 'cover'}] for each page: the running head is removed and its date and page number kept;
    'cover' holds (kind, ordinal, convened, adjourned) for a session cover page."""
    out = []
    for raw in text.split('\f'):
        lines = raw.replace('\u200b', '').split('\n')
        when = num = None
        seen = 0
        keep = []
        for ln in lines:
            if seen < 4 and ln.strip():
                seen += 1
                mj, md, mday = HEAD_JOURNAL.match(ln), HEAD_DATE.match(ln), HEAD_DAY.match(ln)
                if mj:
                    num = num or mj[1] or mj[2]
                    continue
                if md:
                    when = when or parse_date(md[2])
                    num = num or md[1] or md[3]
                    continue
                if mday and (when or num):
                    continue
                seen = 4  # the head is over at the first other line
            keep.append(ln)
        cover = None
        flat = re.sub(r'\s+', ' ', raw)
        m = COVER.search(flat)
        if m and not when:
            c, a = CONVENED.search(flat), ADJOURNED.search(flat)
            cover = (m[2].title(), ORDINAL[m[1]], parse_date(c[1]) if c else None, parse_date(a[1]) if a else None)
        out.append({'lines': keep, 'date': when, 'page': num, 'cover': cover})
    return out


def label_of(house, kind, number):
    return f'{house[0]}{KINDS[kind]} {int(number)}'


def names_of(text):
    names = []
    for part in text.split(','):
        n = re.sub(r'\s+', ' ', part).strip().strip('*').strip()
        if n:
            names.append(n)
    return names


def is_stop(line):
    s = line.strip()
    return (not s or s.startswith('(') or bool(MEASURE.match(line)) or bool(PREAMBLE.match(line))
            or bool(REMOTE_NOTE.match(line)) or bool(CAPS.match(line)) or bool(DAY_END.match(line)))


def names_line(line):
    toks = [t.strip().strip('*').strip() for t in line.split(',')]
    toks = [t for t in toks if t]
    return bool(toks) and all(NAME.match(TITLE_PREFIX.sub('', re.sub(r'\s+', ' ', t))) for t in toks)


def read_votes(flat, i):
    """Vote lists starting at flat[i] (an AYES line): ([(head, printed n, [names])], index after, note or None)."""
    lists, cur, n = [], None, len(flat)
    while i < n:
        ln = flat[i][0]
        m = VOTE_HEAD.match(ln)
        if m:
            cur = [m[1], int(m[2]), m[3]]
            lists.append(cur)
            i += 1
            continue
        if cur is not None and ln.strip() and not is_stop(ln) and names_line(ln):
            cur[2] += ' ' + ln.strip()
            i += 1
            continue
        if not ln.strip():  # a blank line ends the roll call unless another list, or a page break inside one, follows
            j = i
            while j < n and not flat[j][0].strip():
                j += 1
            if j < n and (VOTE_HEAD.match(flat[j][0]) or (flat[j][1] != flat[i - 1][1] and cur is not None
                                                         and not is_stop(flat[j][0]) and names_line(flat[j][0]))):
                i = j
                continue
        break
    k = i
    while k < n and k - i < 3 and (not flat[k][0].strip() or REMOTE_NOTE.match(flat[k][0])):
        k += 1
    notes = []
    while k < n and flat[k][0].strip().startswith('(') and len(notes) < 3:
        buf, j = flat[k][0].strip(), k
        while buf.count('(') > buf.count(')') and j + 1 < n and j - k < 4:
            j += 1
            buf += ' ' + flat[j][0].strip()
        notes.append(re.sub(r'\s+', ' ', buf).strip())
        i = k = j + 1
    note = ' '.join(notes) or None
    return [(h, c, names_of(t)) for h, c, t in lists], i, note


def journal_rolls(text):
    """Every floor roll call on a measure in one journal: dicts with bill label, title, substitute note, question,
    section, page, date, session (kind, ordinal, convened, adjourned) or None, vote lists, note and day_end flag."""
    flat = []  # (line, page index)
    pages = pages_of(text)
    for pi, pg in enumerate(pages):
        flat += [(ln, pi) for ln in pg['lines']]
    out, section, preamble, session = [], None, None, None
    day_end_at = {}  # page index -> line index of the last ATTEST seen on it
    i, n = 0, len(flat)
    last_page = -1
    while i < n:
        ln, pi = flat[i]
        if pi != last_page:
            last_page = pi
            cov = pages[pi]['cover']
            if cov:
                if not (cov[2] and cov[3]) and session and session[:2] == cov[:2]:
                    cov = session  # a roster page inside the same session repeats its name without its dates
                session, section, preamble = cov, None, None
        if DAY_END.match(ln):
            day_end_at[pi] = i
            section = preamble = None
            i += 1
            continue
        sm = SECTION.match(ln)
        if sm and not VOTE_HEAD.match(ln):
            section, preamble = re.sub(r'\s+', ' ', sm[1]).strip(), None
            i += 1
            continue
        if PREAMBLE.match(ln):
            buf, j = ln.strip(), i
            while not re.search(r'[:.]\s*$', buf) and j + 1 < n and j - i < 5:
                j += 1
                buf += ' ' + flat[j][0].strip()
            preamble = re.sub(r'\s+', ' ', buf).strip().rstrip(':').strip()
            i = j + 1
            continue
        m = MEASURE.match(ln)
        if not m:
            i += 1
            continue
        title, j = m[5].strip(), i + 1
        while j < n and j - i <= 14 and not VOTE_HEAD.match(flat[j][0]):
            s = flat[j][0]
            if MEASURE.match(s) or PREAMBLE.match(s) or (SECTION.match(s) and s.strip()) or DAY_END.match(s):
                break
            if s.strip():
                title += ' ' + s.strip()
            j += 1
        title = re.sub(r'\s+', ' ', title).strip()
        if j >= n or not VOTE_HEAD.match(flat[j][0]) or not re.match(r'(An Act|A [A-Z][a-z]+ ?[A-Za-z]*)\b', title) \
                or 'Referred to' in title or not title.endswith('.'):
            i = j if j > i else i + 1
            continue
        vote_page = flat[j][1]
        lists, after, note = read_votes(flat, j)
        out.append({'bill': label_of(m[1], m[2], m[3]), 'title': title, 'substitute': m[4], 'question': preamble,
                    'section': section, 'page': pages[vote_page]['page'], 'date': pages[vote_page]['date'],
                    'session': session, 'lists': lists, 'note': note,
                    'day_end': vote_page in day_end_at})
        i = after
    return out


def session_of(rc, year):
    """(session name, why the vote is skipped or None). The session is the one whose cover page the vote follows; its
    printed dates must hold the vote's date."""
    s = rc['session']
    if not s:
        return f'{year} Regular Session', None
    name = f'{year} Regular Session' if s[0] == 'Regular' else f'{year} {s[1]} Special Session'
    if s[2] and s[3]:
        if rc['date'] and not s[2] <= rc['date'] <= s[3]:
            return name, f'dated {rc["date"]}, outside the {name} ({s[2]} to {s[3]}) whose cover it follows'
    elif s[0] == 'Special':
        return name, f'follows the {name} cover, which prints no dates to check the vote against'
    return name, None


def person(name, ch, year):
    """(key, record) for a printed name."""
    clean = TITLE_PREFIX.sub('', name).strip()
    leg = 53 + (year - 2017) // 2
    last = re.sub(r'\s*\(\d+\)\s*$', '', clean).strip()
    folded = unicodedata.normalize('NFKD', clean).encode('ascii', 'ignore').decode()  # Gabaldón and Gabaldon are one key
    return f'{ch}{leg}-{slug(folded)}', {'name': clean, 'last_name': last, 'party': None, 'district': None,
                                        'role': 'Rep' if ch == 'H' else 'Sen'}


def motion_of(rc):
    q = rc['question'] or (rc['section'].title() if rc['section'] else 'Floor vote')
    if rc['substitute']:
        q += f' ({rc["substitute"]})'
    if rc['page']:
        q += f' (Journal page {rc["page"]})'
    return q


def passed_of(rc):
    q = rc['question'] or ''
    if re.search(r'\bFAILED\b', q, re.I):
        return False
    if re.search(r'\bPASSED\b', q, re.I):
        return True
    return None


def rolls_for(year, ch, url, rcs, people, links=None, seq0=0):
    """votes_common roll dicts for the cannabis roll calls of one journal."""
    out, links = [], links or {}
    body = 'House' if ch == 'H' else 'Senate'
    for k, rc in enumerate(rcs):
        if not CANNABIS.search(rc['title']):
            continue
        sname, why = session_of(rc, year)
        where = f'{body} {year} {rc["bill"]} page {rc["page"]}'
        if not rc['date']:
            SKIPPED.append(f'{where}: no date in the page head')
            continue
        if rc['day_end']:
            SKIPPED.append(f'{where}: printed after a day’s adjournment on the same page; date not certain')
            continue
        if why:
            SKIPPED.append(f'{where}: {why}')
            continue
        bad = [f'{h} {c} but {len(ns)} names' for h, c, ns in rc['lists'] if len(ns) != c]
        odd = [x for _, _, ns in rc['lists'] for x in ns if not NAME.match(TITLE_PREFIX.sub('', x))]
        if not rc['lists'] or rc['lists'][0][0] != 'AYES' or bad or odd:
            SKIPPED.append(f'{where} ({rc["date"]}): ' + ('; '.join(bad) if bad else
                           f'unreadable names {odd[:3]}' if odd else 'no AYES list'))
            continue
        votes, tally, seen = [], {}, set()
        for h, c, ns in rc['lists']:
            tally[TALLY_KEY[h]] = tally.get(TALLY_KEY[h], 0) + c
            for nm in ns:
                key, rec = person(nm, ch, year)
                people.setdefault(key, rec)
                votes.append((key, VOTE_TEXT[h]))
                seen.add(key)
        if len(seen) != len(votes):
            SKIPPED.append(f'{where} ({rc["date"]}): a member is listed twice')
            continue
        q = (rc['question'] or '') + ' ' + (rc['section'] or '')
        link = None
        if links.get('_year') == year and sname.endswith('Regular Session') and rc['bill'] in links:
            href, short = links[rc['bill']]
            link = href if CANNABIS.search(short) else None  # the listed bill of that number must be a cannabis bill too
        out.append({'session_name': sname, 'year_start': year, 'year_end': year, 'bill': rc['bill'],
                    'title': rc['title'], 'bill_link': link, 'status': None, 'date': rc['date'], 'chamber': ch,
                    'committee': None, 'motion': motion_of(rc), 'source': url, 'votes': votes,
                    'passage': bool(PASSAGE_RX.search(q)), 'passed': passed_of(rc), 'result': rc['note'],
                    'tally': tally, 'seq': seq0 + k})
    return out


def run():
    f = Fetcher(delay=2.0, timeout=300)
    rolls, people, t0 = [], {}, time.monotonic()
    links = {}
    try:
        yr, words, rows = current_bills(f.get(BILLS).decode('utf-8', 'replace'))
        if yr and 'Regular Session' in (words or ''):
            links = {k: v for k, v in rows.items()}
            links['_year'] = yr
        print(f'AZ {BILLS}: {len(rows)} bills listed for {yr} {words}')
    except Exception as e:  # noqa: BLE001
        print(f'AZ bill list {BILLS} not read ({e}); bill links left blank')
    jobs = []
    for ch, lst in LISTS.items():
        try:
            jobs += [(year, ch, url, mod) for url, year, mod in journal_list(f.get(lst).decode('utf-8', 'replace'))]
        except Exception as e:  # noqa: BLE001
            print(f'AZ {lst}: journal list failed ({e})')
    jobs.sort(key=lambda j: (j[0], j[1]), reverse=True)
    for year, ch, url, mod in jobs:
        body = 'House' if ch == 'H' else 'Senate'
        if time.monotonic() - t0 > BUDGET:
            NOT_READ.append(f'{year} {body} Journal')
            print(f'AZ {year} {body} Journal: not read this run (time budget)')
            continue
        try:
            text = pdf_text(f.get(quote(url, safe=':/')))
        except Exception as e:  # noqa: BLE001
            print(f'AZ {year} {body} Journal failed ({e})')
            NOT_READ.append(f'{year} {body} Journal (failed: {e})')
            continue
        rcs = journal_rolls(text)
        new = rolls_for(year, ch, quote(url, safe=':/'), rcs, people, links, seq0=len(rolls))
        rolls += new
        print(f'AZ {year} {body} Journal (last modified {mod or "not shown"}): {len(rcs)} measure roll calls, '
              f'{len(new)} on cannabis measures {sorted({r["bill"] for r in new})}', flush=True)
    for s in SKIPPED:
        print('AZ skipped:', s)
    return write(STATE, record(rolls, people, f.log))


def record(rolls, people, log=None):
    return build_record(
        STATE, rolls, people,
        {'name': 'Arizona House Journal and Senate Journal (annual PDFs posted by each chamber)',
         'url': LISTS['H'], 'senate_url': LISTS['S'], 'publisher': 'Arizona House of Representatives; Arizona State Senate',
         'note': 'Floor roll calls as printed in the House and Senate Journals, the official record of each chamber, '
                 'posted once a year after the session. A year whose journal is not yet posted has no votes here '
                 'for that chamber. Members are named as the clerk prints them (surname, with an initial or district '
                 'where two share it). Party is not printed; where shown it comes from the Open States people '
                 'dataset (secondary). The Legislature’s bill-status pages on apps.azleg.gov are closed to automated '
                 'reading by its robots.txt and were not read.',
         'retrieved_on': date.today().isoformat()},
        {'bill_match': 'official title in the journal names cannabis, marijuana, hemp or THC',
         'chambers': 'House and Senate floor roll calls (committee votes are not printed member by member)',
         'passage': 'Third reading, final reading or final passage, and consent calendar votes on the measure',
         'vote_codes': 'AYES -> Yea, NAYS and NOES -> Nay, NOT VOTING -> Not voting, EXCUSED -> Excused, ABSENT -> Absent',
         'dates': 'The legislative day printed in the journal page head where the roll call appears',
         'skipped': SKIPPED, 'sessions_not_read': NOT_READ},
        log)


if __name__ == '__main__':
    raise SystemExit(run())

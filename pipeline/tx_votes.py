"""Texas cannabis roll calls from the Texas House and Senate Journals as the Legislature's own journal sites publish
them, with no key or account. Writes data/state-votes/TX.json through pipeline.votes_common.build_record, so
vote_pages.py builds the page. Owner direction, December 12, 2026. Run in GitHub Actions: python -m pipeline.tx_votes

What is read (all public, no sign-in):
- The journal list. The House Journal (journals.house.texas.gov) and Senate Journal (journals.senate.texas.gov) sites
  are one-page apps that list each legislature's journals from the Texas Legislative Council's journal service:
  https://salsajournalwebservices.legis.texas.gov/api/v1/JournalWebSite/journals-for-legislature/<leg>/<H|S> gives every
  session of that legislature (R, 1, 2, ...) with each journal day's date, page range and file path, and
  .../index-data/<leg>/<H|S> gives the session's index documents. The same calls the sites make in a browser.
- The bill histories. Each finished session's index documents include the chamber's bill histories (House:
  "Bill Histories and Bills by Author", e.g. /HJRNL/86R/PDF/86RHISTORIES&AUTHORS.PDF; Senate: "HISTORIES", e.g.
  /SJRNL/86R/PDF/86RSJHISTORIES.PDF). Each entry gives the bill number, its caption ("Relating to ...") and every
  action with its journal page, including "Record vote (RV#780) 2404" (House) or "Record vote 1959" (Senate). A bill
  counts when its caption names cannabis, marihuana, hemp or THC (votes_common.CANNABIS). Read with pdftotext -layout.
- The daily journals. The page of each record vote on a cannabis bill is matched to its journal day by the page range,
  and that day's HTML journal is read (e.g. /HJRNL/86R/HTML/86RDAY54FINAL.HTM, /SJRNL/86R/HTML/86RSJ05-15-F.HTM).
  Every record vote inside that bill's sections of the day is kept:
  House: "CSHB 63, as amended, was passed to engrossment by (Record 780): 98 Yeas, 43 Nays, 3 Present, not voting."
  followed by "Yeas — ...; ...", "Nays — ...", "Present, not voting — ...", "Absent, Excused — ...", "Absent — ...".
  Senate: "The bill was read third time and was passed by the following vote: Yeas 19, Nays 12." followed by
  "Yeas: ..., ...", "Nays: ...", "Absent: ...", "Absent-excused: ...". Where the Senate Journal prints "(Same as previous
  roll call)", the names of the roll call just before it on that day are used, as the journal says.
  A session whose bill histories are not published yet (a session still under way) is read day by day instead, and a
  bill counts when the caption the journal prints for it names cannabis.

Rules kept: a roll call is kept only when the names add up to every total the journal prints (yeas, nays and, in the
House, present not voting); otherwise it is skipped and logged. The Senate prints no names for most unanimous votes
("Yeas 31, Nays 0."); those are skipped and logged rather than filled in. Members are named as the journal prints
them (surnames, with initials where two share one; "Mr. Speaker" as printed); party and district are not printed and
stay blank. Dates are the journal's legislative date.

Not used: Texas Legislature Online (capitol.texas.gov) bill pages and vote reports, because its robots.txt disallows
/BillLookup/, /Reports/ and /Search/ (checked Dec 21, 2026); lrl.texas.gov, whose robots.txt disallows PDFs and
Anthropic's crawlers; house.texas.gov, whose robots.txt disallows ClaudeBot and anthropic-ai. The journal hosts and
the journal service had no robots.txt (the hosts answer every path with the app page; the service answers 404) on
Dec 21, 2026, so robots.txt allows them. The Legislative Council hosts refused connections from some GitHub Actions
runs and answered others on Dec 21, 2026: a day or session that cannot be reached is logged as an attempt, and the
roll calls read from it before are carried forward (votes_common.carry_forward)."""
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import date
from html import unescape

from pipeline.votes_common import CANNABIS, FROM_YEAR, OUT, Fetcher, build_record, carry_forward, slug, write

STATE = 'TX'
API = 'https://salsajournalwebservices.legis.texas.gov/api/v1/JournalWebSite/'
HOST = {'H': 'https://journals.house.texas.gov', 'S': 'https://journals.senate.texas.gov'}
BILL_PAGE = 'https://capitol.texas.gov/BillLookup/History.aspx?LegSess={code}&Bill={bill}'
FIRST_LEG = 85 + (FROM_YEAR - 2017) // 2  # the 85th Legislature met in 2017
BUDGET = 100 * 60  # seconds; the pull job stops at 120 minutes, so the newest legislatures are read first
SKIPPED = []
NOT_READ = []
CHAMBER_WORD = {'H': 'House', 'S': 'Senate'}
KIND = {'BILL': 'B', 'JOINT RESOLUTION': 'JR', 'CONCURRENT RESOLUTION': 'CR'}
BILL_RE = re.compile(r'\b(?:C\.?\s?S\.?\s?)?(HJR|SJR|HCR|SCR|HB|SB)(?:i|\s|\xa0)?(\d+)\b')
WORDS_RE = re.compile(r'\b(HOUSE|SENATE)\s+(BILL|JOINT RESOLUTION|CONCURRENT RESOLUTION)\s+(\d+)\b')
ENTRY_RE = re.compile(r'^[ \t]*(HJR|SJR|HCR|SCR|HB|SB)(?:i|[ \t\xa0])?(\d+)[.,](?:ii|i|[ \t\xa0])*(?=\S)', re.M)
RECORD_VOTE = re.compile(r'Record\s+vote(?:\s*\(RV#\s*(\d+)\))?\s+(\d+)')
HEADER_LINE = re.compile(r'^\s*[A-Z]?\d+\s{2,}[A-Z][A-Z ,.—–\-]+?\s{2,}[A-Z]?\d+\s*$', re.M)
HOUSE_VOTE = re.compile(r'\(Record\s+(\d+)\):\s*(\d+)\s+Yeas?,\s*(\d+)\s+Nays?(?:,\s*(\d+)\s+Present,\s*not\s+voting)?', re.I)
SENATE_VOTE = re.compile(r'by the following vote:\s*Yeas\s+(\d+),\s*Nays\s+(\d+)(?:,\s*Present[- ]not voting\s+(\d+))?', re.I)
HOUSE_LISTS = [('Present, not voting', 'Present'), ('Absent, Excused, Committee Meeting', 'Excused'),
               ('Absent, Excused', 'Excused'), ('Absent', 'Absent'), ('Yeas', 'Yea'), ('Nays', 'Nay')]
SENATE_LISTS = [('Present-not voting', 'Present'), ('Present, not voting', 'Present'), ('Absent-excused', 'Excused'),
                ('Absent', 'Absent'), ('Yeas', 'Yea'), ('Nays', 'Nay')]
KEEP_SECTION = re.compile(r'REMARKS|STATEMENTS? OF VOTE|REASONS? FOR VOTE|^AMENDMENT|VOTE RECONSIDERED|MOTION TO|in Chair|'
                          r'consideration continued', re.I)
ORDINAL = {'1': '1st', '2': '2nd', '3': '3rd', '4': '4th', '5': '5th', '6': '6th'}


# ---- the journal list ---------------------------------------------------------------------------------------------

def sessions_of(data):
    """[{'leg', 'code' (e.g. '86R', '871'), 'name', 'year', 'days': [{'date', 'file', 'path', 'lo', 'hi', 'day'}]}]
    from the journal service's journals-for-legislature answer."""
    out = []
    for s in data or []:
        days = []
        for ld in s.get('legislativeDates') or []:
            for d in ld.get('legislativeDays') or []:
                lo = hi = None
                m = re.match(r'\s*(\d+)\s*-\s*(\d+)', d.get('pageRange') or '')
                if m:
                    lo, hi = int(m.group(1)), int(m.group(2))
                days.append({'date': ld.get('legislativeDate'), 'file': d.get('fileName'), 'path': d.get('htmlPath'),
                             'pdf': d.get('pdfPath'), 'lo': lo, 'hi': hi, 'day': d.get('legislativeDay'),
                             # supplements and addenda (remarks, maps) number their pages apart and hold no votes
                             'extra': bool(re.search(r'(?i)supplement|addend', d.get('legislativeDay') or ''))})
        if not days:
            continue
        sess = str(s.get('session') or 'R')
        year = int(min(d['date'] for d in days if d['date'])[:4])
        name = f'{year} Regular Session' if sess == 'R' else f'{year} {ORDINAL.get(sess, sess + "th")} Called Session'
        out.append({'leg': str(s.get('legislature')), 'session': sess, 'code': f'{s.get("legislature")}{sess}',
                    'name': name, 'year': year, 'days': days})
    return out


def histories_path(index_data, session):
    """File path of the session's bill histories among its index documents, or None (not published yet)."""
    for s in index_data or []:
        if str(s.get('session')) != session:
            continue
        for d in s.get('indexDataDtos') or []:
            if re.search(r'histor', (d.get('indexDocumentDisplayName') or '') + (d.get('indexDocumentName') or ''), re.I):
                return d.get('indexDocumentFilePath')
    return None


def days_for_page(days, page):
    return [d for d in days if not d['extra'] and d['lo'] is not None and d['lo'] <= page <= d['hi']]


# ---- bill histories (pdftotext -layout text) ----------------------------------------------------------------------

def pdf_text(raw):
    exe = shutil.which('pdftotext')
    if not exe:
        raise RuntimeError('pdftotext is not installed')
    return subprocess.run([exe, '-layout', '-enc', 'UTF-8', '-', '-'], input=raw, capture_output=True, check=True,
                          timeout=600).stdout.decode('utf-8', 'replace')


def clean_caption(text):
    t = re.sub(r'\s+', ' ', text.replace('\xa0', ' ')).strip()
    t = re.sub(r'(?<=[.,;:)])i{1,2}(?=[A-Z(“"])', ' ', t)  # pdftotext prints some fixed spaces as "i"
    return re.sub(r'\s*i?—A\d+\s*$', '', t).strip()


def histories(text):
    """{'HB 63': {'title': 'Relating to ...', 'votes': [(rv or None, page), ...]}} from a bill histories document.
    Entries of the by-author lists (no actions) are left out."""
    text = HEADER_LINE.sub('', text)
    marks = list(ENTRY_RE.finditer(text))
    out = {}
    for i, m in enumerate(marks):
        body = text[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(text)]
        if not re.search(r'Read first time|Received from|Filed|Reported|Laid before', body):
            continue
        cap = re.split(r'\n\s*(?:Author|Co-?author|Senate Sponsor|House Sponsor|Sponsor|Companion|Read first time|'
                       r'Received from|Filed)', body, maxsplit=1)[0]
        bill = f'{m.group(1)} {int(m.group(2))}'
        e = out.setdefault(bill, {'title': clean_caption(cap), 'votes': []})
        for v in RECORD_VOTE.finditer(body):
            rv = int(v.group(1)) if v.group(1) else None
            if rv is None or (rv, int(v.group(2))) not in e['votes']:  # the Senate gives pages only, one per vote
                e['votes'].append((rv, int(v.group(2))))
    return out


# ---- the daily journal (HTML) -------------------------------------------------------------------------------------

def paragraphs(html):
    """[(is_heading, text)] in order from a House or Senate Journal HTML file."""
    out = []
    for m in re.finditer(r'(?is)<div class="textpara"([^>]*)>(.*?)</div>', html):
        style, inner = m.group(1), m.group(2)
        inner = re.sub(r'(?i)<br[^>]*>', ' / ', inner)
        text = unescape(re.sub(r'<[^>]+>', '', inner)).replace('\xa0', ' ')
        text = re.sub(r'\s+', ' ', text).strip()
        if not text:
            continue
        heading = 'text-align:center' in style.replace(' ', '') and re.match(r'(?is)\s*<b>', inner) is not None
        out.append((heading, text))
    return out


def bill_in(text):
    """'HB 63' for the first bill a heading or sentence names, or None."""
    a = BILL_RE.search(text)
    w = WORDS_RE.search(text)
    if w and (not a or w.start() < a.start()):
        return f'{w.group(1)[0]}{KIND[w.group(2)]} {int(w.group(3))}'
    return f'{a.group(1)} {int(a.group(2))}' if a else None


def split_names(text, chamber):
    t = text.strip()
    if not re.search(r',\s*(?:[A-Z]\.)+$', t):  # the list's closing period, unless it is part of an initial
        t = t[:-1] if t.endswith('.') else t
    if chamber == 'H':
        raw = [x.strip() for x in t.split(';')]
    else:
        raw = []
        for x in (y.strip() for y in t.split(',')):
            if raw and re.fullmatch(r'(?:[A-Z]\.)+', x):  # "Hinojosa, A." is one senator
                raw[-1] = f'{raw[-1]}, {x}'
            else:
                raw.append(x)
    names = []
    for x in raw:
        x = re.sub(r'\s*\(C\)\s*$', '', x).strip()  # "(C)" marks the member in the chair
        if x:
            names.append(x)
    return names


def name_lists(paras, i, chamber):
    """The vote lists in the paragraphs after paras[i]: ({vote_text: [names]}, index after them)."""
    lists = HOUSE_LISTS if chamber == 'H' else SENATE_LISTS
    got, j = {}, i + 1
    while j < len(paras) and not paras[j][0]:
        t = paras[j][1]
        for label, vt in lists:
            m = re.match(re.escape(label) + (r'\s*—\s*' if chamber == 'H' else r'\s*:\s*'), t)
            if m:
                got.setdefault(vt, []).extend(split_names(t[m.end():], chamber))
                break
        else:
            break
        j += 1
    return got, j


def day_rolls(html, chamber, wanted=None, captions=None):
    """Record votes in one day's journal: [{'bill', 'motion', 'record', 'tally', 'lists', 'note'}] for the bills in
    `wanted` (a set of 'HB 63' labels). With wanted=None, a bill counts when the caption printed for it in the journal
    names cannabis (captions collects {'HB 63': caption} as it goes)."""
    paras = paragraphs(html)
    captions = {} if captions is None else captions
    out, current, prev_senate, moved = [], None, None, None
    for i, (heading, text) in enumerate(paras):
        if heading:
            b = bill_in(text)
            if b:
                current = b
            elif not KEEP_SECTION.search(text):
                current = None
            moved = None
            continue
        if re.search(r'\bmoved (to|that)\b', text):
            moved = text
        m_cap = re.match(r'(?:C\.?S\.?)?(HJR|SJR|HCR|SCR|HB|SB) (\d+), (?:A (?:bill|joint resolution|concurrent resolution) '
                         r'to be entitled An Act )?([Rr]elating to .*)', text)
        if m_cap:
            cap = m_cap.group(3).strip()
            captions.setdefault(f'{m_cap.group(1)} {int(m_cap.group(2))}', cap[:1].upper() + cap[1:])
        if chamber == 'H':
            m = HOUSE_VOTE.search(text)
        else:
            m = SENATE_VOTE.search(text)
        if not m:
            continue
        lead = bill_in(text[:m.start()])
        bill = lead if lead and chamber == 'H' and re.match(r'\s*(?:C\.?S\.?)?(HJR|SJR|HCR|SCR|HB|SB) ', text) else current
        lists, _ = name_lists(paras, i, chamber)
        if chamber == 'H':
            rec = int(m.group(1))
            tally = {'yea': int(m.group(2)), 'nay': int(m.group(3))}
            if m.group(4) is not None:
                tally['present_not_voting'] = int(m.group(4))
            motion = re.sub(r'\s+by\s*$', '', text[:m.start()].strip()) + f' (Record {rec})'
        else:
            rec = None
            tally = {'yea': int(m.group(1)), 'nay': int(m.group(2))}
            if m.group(3) is not None:
                tally['present_not_voting'] = int(m.group(3))
            motion = re.sub(r'\s+by\s*$', '', text[:m.start()].strip())
            if re.match(r'(?i)the motion (prevailed|lost|failed)', motion) and moved:
                motion = f'{moved.rstrip(":. ")}: {motion}'
            if not lists and re.search(r'same as previous roll call', text, re.I) and prev_senate and \
                    prev_senate['tally'] == tally:
                lists = {k: list(v) for k, v in prev_senate['lists'].items()}
            if lists:
                prev_senate = {'tally': tally, 'lists': lists}
        keep = bill is not None and (bill in wanted if wanted is not None else
                                     bool(CANNABIS.search(captions.get(bill, ''))))
        if keep:
            out.append({'bill': bill, 'motion': motion, 'record': rec, 'tally': tally, 'lists': lists})
    return out


def check(r):
    """None when the names add up to every printed total, else the reason."""
    want = {'Yea': r['tally']['yea'], 'Nay': r['tally']['nay']}
    if 'present_not_voting' in r['tally']:
        want['Present'] = r['tally']['present_not_voting']
    if not r['lists']:
        return 'no member names printed'
    for vt, n in want.items():
        if len(r['lists'].get(vt, [])) != n:
            return f'{vt} printed {n}, names {len(r["lists"].get(vt, []))}'
    return None


def is_passage(chamber, motion):
    """Final passage, concurrence, a conference committee report or a veto override; not amendments, readings short of
    passage (passed to engrossment, to third reading) or procedural motions."""
    m = motion or ''
    if re.search(r'(?i)to table|tabled|reconsider|postpone|recommit|previous question|point of order|appeal|'
                 r'not concur|refuse to concur|request (the appointment of )?a conference', m):
        return False
    if re.search(r'(?i)\bconcur|conference committee report|override', m):
        return True
    if re.search(r'(?i)amendment|suspend|engrossment|to third reading', m):
        return False
    return bool(re.search(r'(?i)\bwas (finally )?passed\b|read third time and was passed|finally passed|\badopted\b', m))


# ---- run ----------------------------------------------------------------------------------------------------------

def legislatures(today=None):
    y = (today or date.today()).year
    return list(range(FIRST_LEG, 85 + (y - 2017) // 2 + 2))  # the next one too, once its journals are listed


def to_rolls(day_out, s, chamber, day, src, titles, people):
    rolls = []
    for n, r in enumerate(day_out):
        label = f'{s["code"]} {chamber} {day["date"]} {r["bill"]} {r["motion"][:80]}'
        why = check(r)
        if why:
            SKIPPED.append(f'{label}: {why}')
            continue
        votes = []
        for vt, names in r['lists'].items():
            for nm in names:
                pk = f'{chamber}{s["leg"]}-{slug(nm)}'
                people.setdefault(pk, {'name': nm, 'last_name': nm.split(',')[0].strip(), 'party': None,
                                       'district': None, 'role': 'Rep' if chamber == 'H' else 'Sen'})
                votes.append((pk, vt))
        rolls.append({'session_name': s['name'], 'year_start': s['year'], 'year_end': s['year'], 'bill': r['bill'],
                      'title': titles.get(r['bill']) or '', 'bill_link': BILL_PAGE.format(code=s['code'],
                                                                                         bill=r['bill'].replace(' ', '')),
                      'date': day['date'], 'chamber': chamber, 'committee': None,
                      'motion': f'{r["motion"]} ({CHAMBER_WORD[chamber]} Journal, {day.get("day") or ""} day, '
                                f'pages {day["lo"]}-{day["hi"]})',
                      'source': src, 'votes': votes, 'passage': is_passage(chamber, r['motion']), 'tally': r['tally'],
                      'seq': r['record'] if r['record'] is not None else n})
    return rolls


def run(today=None):
    f = Fetcher(delay=1.0, timeout=180)
    rolls, people, t0 = [], {}, time.monotonic()
    failed_bills, failed_links, failed_years = set(), set(), set()
    for leg in reversed(legislatures(today)):
        year = 2017 + 2 * (leg - 85)
        if time.monotonic() - t0 > BUDGET:
            NOT_READ.append(f'{leg}th Legislature')
            print(f'TX {leg}: not read this run (time budget)')
            continue
        for ch in ('H', 'S'):
            try:
                sess = sessions_of(json.loads(f.text(f'{API}journals-for-legislature/{leg}/{ch}')))
            except Exception as e:  # noqa: BLE001  (the next legislature answers 500 until its journals exist)
                print(f'TX {leg} {ch}: journal list not read ({e})')
                if leg <= 85 + ((today or date.today()).year - 2017) // 2:
                    failed_years.update({year, year + 1})
                continue
            try:
                index = json.loads(f.text(f'{API}index-data/{leg}/{ch}'))
            except Exception as e:  # noqa: BLE001
                print(f'TX {leg} {ch}: index list not read ({e}); reading the journals day by day')
                index = []
            for s in sess:
                rolls += read_session(f, s, ch, index, people, failed_links, failed_years, t0)
    for x in SKIPPED:
        print('TX skipped:', x)
    if failed_years:
        failed_bills |= old_bills_in(failed_years)
    return write(STATE, carry_forward(STATE, record(rolls, people, f.log), failed_bills, failed_links))


def read_session(f, s, ch, index, people, failed_links, failed_years, t0):
    hpath = histories_path(index, s['session'])
    titles, wanted, days = {}, None, [d for d in s['days'] if not d['extra']]
    expected = 0
    if hpath:
        try:
            hist = histories(pdf_text(f.get(HOST[ch] + hpath)))
        except Exception as e:  # noqa: BLE001
            print(f'TX {s["code"]} {ch}: bill histories not read ({e})')
            failed_years.add(s['year'])
            return []
        cann = {b: e for b, e in hist.items() if CANNABIS.search(e['title'])}
        titles = {b: e['title'] for b, e in hist.items()}
        wanted = set(cann)
        pages = sorted({p for e in cann.values() for _rv, p in e['votes']})
        expected = sum(len(e['votes']) for e in cann.values())
        days = []
        for p in pages:
            for d in days_for_page(s['days'], p):
                if d not in days:
                    days.append(d)
        print(f'TX {s["code"]} {ch}: {len(hist)} bills in the histories, {len(cann)} cannabis bills, '
              f'{expected} record votes on them, {len(days)} journal days to read', flush=True)
    else:
        print(f'TX {s["code"]} {ch}: no bill histories yet; reading all {len(days)} journal days', flush=True)
    out, captions = [], {}
    for d in days:
        if time.monotonic() - t0 > BUDGET + 10 * 60:
            NOT_READ.append(f'{s["code"]} {ch} (journal days from {d["date"]})')
            print(f'TX {s["code"]} {ch}: stopped at {d["date"]} (time budget)')
            break
        src = HOST[ch] + d['path']
        try:
            html = f.text(src)
        except Exception as e:  # noqa: BLE001
            print(f'TX {s["code"]} {ch} {d["date"]}: journal not read ({e})')
            failed_links.add(src)
            continue
        found = day_rolls(html, ch, wanted, captions)
        if wanted is None:
            for r in found:
                titles.setdefault(r['bill'], captions.get(r['bill'], ''))
        out += to_rolls(found, s, ch, d, src, titles, people)
    if hpath and len(out) < expected:
        print(f'TX {s["code"]} {ch}: {len(out)} of {expected} record votes kept (see skipped)')
    print(f'TX {s["code"]} {ch}: {len(out)} roll calls', flush=True)
    return out


def old_bills_in(years):
    """Bill ids in the last published file whose session year could not be listed this run (for carry_forward)."""
    path = OUT / f'{STATE}.json'
    if not path.exists():
        return set()
    old = json.loads(path.read_text(encoding='utf-8'))
    return {b['bill_id'] for b in old.get('bills', []) if int(b['session_name'][:4]) in years}


def record(rolls, people, log=None):
    return build_record(
        STATE, rolls, people,
        {'name': 'Texas House and Senate Journals: bill histories and daily journals (journals.house.texas.gov, '
                 'journals.senate.texas.gov)',
         'url': 'https://journals.house.texas.gov/', 'publisher': 'Texas House of Representatives, Texas Senate and '
                                                                  'Texas Legislative Council',
         'note': 'Floor record votes as printed in the House and Senate Journals, found through each chamber\'s bill '
                 'histories. Members are named as the journals print them; the Senate prints no names for most '
                 'unanimous votes, and those are not included.',
         'retrieved_on': date.today().isoformat()},
        {'bill_match': 'bill caption in the chamber\'s bill histories (or, before those are published, in the journal) '
                       'names marihuana, cannabis, hemp or THC',
         'chambers': 'House and Senate floor record votes', 'skipped': SKIPPED, 'sessions_not_read': NOT_READ},
        log)


if __name__ == '__main__':
    sys.exit(run())

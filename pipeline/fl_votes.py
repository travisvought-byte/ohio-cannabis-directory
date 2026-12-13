"""Florida cannabis roll calls from the Florida Senate's own site, with no key. Writes data/state-votes/FL.json
through pipeline.votes_common.build_record, so vote_pages.py builds the page. Owner direction, December 13, 2026.
Run in GitHub Actions (python -m pipeline.fl_votes).

Source: www.flsenate.gov, which carries every House and Senate bill. Its robots.txt allows /Session/ and asks for a
10-second crawl delay, which Fetcher keeps.
- Sessions: the SessionYear list on every Session page (values 2026, 2026D, 2025A, 2024O...). Organizational
  sessions (…O) take no bills and are skipped; regular and special sessions of 2017 or later are read.
- Bills: /Session/Bills/<session>?chamber=both lists a session's bills, 50 a page, with the short title; paging
  follows the page's own "next" link. A regular session has about 1,800 bills, so for regular sessions the list is
  narrowed with the page's own search term (…&searchQuery=marijuana, then cannabis, hemp and so on), which searches
  the bill text; special sessions are listed whole. A bill counts when its short title names cannabis, marijuana,
  hemp or THC (votes_common.CANNABIS).
- Votes: the bill page /Session/Bill/<session>/<number> has a Vote History tab with Senate committee vote records
  (/Vote/<date time>~S00008A Vote Record.PDF) and floor roll calls of both chambers
  (/Vote/SenateVote_s00008Ae1003.PDF, /Vote/HouseVote_s00008Ae2491.PDF).
- Floor PDFs: "Yeas - 28 Nays - 8 Not Voting - 3" and a grid of "N Baxley-12 Y Galvano-21 EX Rodriguez-37"
  (Y Yea, N Nay, EX Excused, AV Abstain; a member with no code did not vote).
- Senate committee PDFs: one row per member with an X under Yea or Nay for the final action, and printed TOTALS.

The floor PDFs give each member's surname (with an initial where two share one) and district, but no party, so party
is left blank. House committee votes are published on the House's own site, not here, and are not read. A roll call
whose names do not add up to the printed totals is skipped and logged rather than guessed.

Because of the 10-second crawl delay a full pull takes longer than one run's time budget, so each run reads the
sessions it has not finished yet (newest first) plus the current year's, and keeps the roll calls of sessions that an
earlier run read in full from the previous data/state-votes/FL.json, with their earlier retrieval entries."""
import html as _html
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import date
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

from pipeline.votes_common import CANNABIS, FROM_YEAR, OUT, Fetcher, build_record, slug, write

STATE = 'FL'
SITE = 'https://www.flsenate.gov'
LIST_URL = SITE + '/Session/Bills/{code}?chamber=both'
SEARCH_URL = SITE + '/Session/Bills/{code}?chamber=both&searchQuery={term}'
BILL_URL = SITE + '/Session/Bill/{code}/{num}'
SEARCH_TERMS = ('marijuana', 'cannabis', 'hemp', 'cannabidiol', 'THC')
FLOOR_CODES = {'Y': 'Yea', 'N': 'Nay', 'EX': 'Excused', 'AV': 'Abstain', '': 'Not voting'}
TOTALS = re.compile(r'Yeas\s*-\s*(\d+)\s+Nays\s*-\s*(\d+)\s+Not\s+Voting\s*-\s*(\d+)', re.I)
ENTRY = re.compile(r"(?:(?<=\s)|^)(?:(Y|N|EX|AV)\s+)?((?:President\s+|Speaker\s+)?[A-Z][A-Za-z'.,()À-ÿ ]*?)-(\d{1,3})(?=\s|$)")
AFTER_GRID = re.compile(r'(?i)votes? after roll ?call|vote changes?|^\s*\*')
NOT_PASSAGE_FL = re.compile(r'(?i)amendment|reconsider|\btable\b|recommit|refer|postpone|withdraw|substitute motion')


# ---- small helpers ------------------------------------------------------------------------------------------------

def clean(text):
    return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', text or '')).replace('\xa0', ' ')).strip()


def safe_url(url):
    """The URL as it must be requested: vote file names carry spaces ("2017-06-08 0800AM~S00008A Vote Record.PDF")."""
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, quote(p.path, safe="/~:%-._()"), p.query, p.fragment))


def us_date(text):
    m = re.search(r'(\d{1,2})/(\d{1,2})/(\d{4})', text or '')
    return f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}' if m else ''


def session_name(code):
    """'2017' -> '2017 Regular Session'; '2017A' -> '2017 Special Session A'; '2019I' -> '2019 Special Session I'."""
    m = re.fullmatch(r'(\d{4})\s*([A-Z]?)', code)
    if not m:
        return code
    return f'{m[1]} Regular Session' if not m[2] else f'{m[1]} Special Session {m[2]}'


def pdf_text(raw, layout=True):
    exe = shutil.which('pdftotext')
    if not exe:
        raise RuntimeError('pdftotext is not installed')
    args = [exe, '-enc', 'UTF-8'] + (['-layout'] if layout else []) + ['-', '-']
    return subprocess.run(args, input=raw, capture_output=True, check=True, timeout=120).stdout.decode('utf-8', 'replace')


class Deadline:
    def __init__(self, minutes):
        self.end = time.time() + minutes * 60

    def late(self):
        return time.time() > self.end


# ---- session list and bill lists ------------------------------------------------------------------------------------

def session_codes(html, last_year):
    """Regular and special session codes of 2017 or later from the page's SessionYear list, newest first."""
    m = re.search(r'(?is)<select[^>]*name="SessionYear"[^>]*>(.*?)</select>', html)
    codes = re.findall(r'(?i)<option[^>]*value="([^"]+)"', m[1]) if m else []
    out = []
    for c in codes:
        c = c.strip()
        mm = re.fullmatch(r'(\d{4})([A-Z]?)', c)
        if not mm or mm[2] == 'O' or not (FROM_YEAR <= int(mm[1]) <= last_year + 1):
            continue
        out.append(c)
    return out


def parse_bill_list(html, code):
    """([(number in URL, printed number, short title)], printed total or None, next page URL or None). Each bill's
    number links to /Session/Bill/<session>/<number>; its short title is the next table cell in the same row."""
    rows, seen = [], set()
    pat = re.compile(r'(?is)<a[^>]*href="(?:https?://(?:www\.)?flsenate\.gov)?/Session/Bill/' + re.escape(code) +
                     r'/(\w+)/?"[^>]*>\s*([HS][A-Z]{0,3}\s*\d+\s*-?\s*[A-Z]?)\s*</a>')
    for m in pat.finditer(html):
        num, label = m[1], clean(m[2])
        if num in seen:
            continue
        rest = html[m.end():]
        stop = re.search(r'(?i)<tr\b|</tbody>|</table>', rest)
        cell = re.search(r'(?is)<td[^>]*>(.*?)</td>', rest[:stop.start()] if stop else rest)
        if not cell:
            continue
        seen.add(num)
        rows.append((num, label, clean(cell[1])))
    total = re.search(r'(\d[\d,]*)\s+Bills?\s+Found', html, re.I)
    nxt = re.search(r'(?is)<a[^>]*class="[^"]*\bnext\b[^"]*"[^>]*href="([^"]+)"', html) or \
        re.search(r'(?is)<a[^>]*href="([^"]+)"[^>]*class="[^"]*\bnext\b[^"]*"', html)
    return rows, int(total[1].replace(',', '')) if total else None, (urljoin(SITE + '/', _html.unescape(nxt[1])) if nxt else None)


# ---- bill page ------------------------------------------------------------------------------------------------------

def parse_bill_page(html, page_url):
    """Bill number, short title, last action and the vote records listed in the Vote History tab."""
    h2 = re.search(r'(?is)<h2>\s*(.*?)\s*</h2>', html)
    head = clean(h2[1]) if h2 else ''
    m = re.match(r'([HS][A-Z]{0,3}\s*\d+(?:-[A-Z])?)\s*:\s*(.*)', head)
    bill, title = (m[1], m[2]) if m else (None, head or None)
    last = re.search(r'(?is)<span class="bold">\s*Last Action:\s*</span>(.*?)(?:<br|<span class="bold">)', html)
    status = clean(last[1]) if last else None
    tab = re.search(r'(?is)<div[^>]*id="tabBodyVoteHistory"[^>]*>(.*?)(?=<div[^>]*class="tabbody|\Z)', html)
    committee, floor = [], []
    if tab:
        body = tab[1]
        parts = re.split(r'(?i)<h4[^>]*>\s*Vote History\s*-\s*', body)
        for part in parts[1:]:
            kind = 'floor' if part.lower().startswith('floor') else 'committee'
            for tr in re.findall(r'(?is)<tr>(.*?)</tr>', part):
                tds = re.findall(r'(?is)<td[^>]*>(.*?)(?=<td|</tr>|\Z)', tr)
                a = re.search(r'(?is)<a[^>]*href="([^"]+\.pdf)"[^>]*>(.*?)</a>', tr)
                if not a or len(tds) < 3:
                    continue
                url = safe_url(urljoin(page_url, _html.unescape(a[1])))
                printed = clean(a[2])
                if kind == 'committee':
                    committee.append({'version': clean(tds[0]), 'committee': clean(tds[1]), 'date': us_date(clean(tds[2])),
                                      'url': url, 'printed': printed})
                else:
                    label = clean(tds[0])
                    ch = clean(tds[2])
                    floor.append({'version': label, 'date': us_date(clean(tds[1])),
                                  'chamber': 'S' if ch.lower().startswith('senate') else 'H' if ch.lower().startswith('house') else
                                  ('S' if 'SenateVote' in url else 'H' if 'HouseVote' in url else ''),
                                  'url': url, 'printed': printed, 'amendment': bool(re.search(r'(?i)amendment', label))})
    return {'bill': bill, 'title': title, 'status': status, 'committee': committee, 'floor': floor}


def printed_tally(text):
    """'7 Yeas - 0 Nays' -> {'yea': 7, 'nay': 0}."""
    m = re.search(r'(\d+)\s*Yeas?\s*-\s*(\d+)\s*Nays?', text or '', re.I)
    return {'yea': int(m[1]), 'nay': int(m[2])} if m else None


# ---- vote PDFs ------------------------------------------------------------------------------------------------------

def parse_floor(text):
    """(roll, problem) from a floor vote PDF's layout text: motion, printed totals and each member's vote."""
    lines = text.replace('\f', '\n').splitlines()
    ti = next((i for i, ln in enumerate(lines) if TOTALS.search(ln)), None)
    if ti is None:
        return None, 'no printed totals'
    yeas, nays, nv = (int(x) for x in TOTALS.search(lines[ti]).groups())
    head = [ln.strip() for ln in lines[:ti] if ln.strip()]
    cal = next((i for i, ln in enumerate(head) if re.match(r'(?i)calendar page', ln)), None)
    after = head[cal + 1:] if cal is not None else head[-3:]
    bill_line = after[0] if after and re.match(r'^[HS][A-Z]{0,3}\s*\d+', after[0]) else None
    motion = ', '.join(x for x in after[1 if bill_line else 0:] if not re.search(r'(?i)^(sequence|session day|y=yea)', x)) or None
    presiding = None
    votes, problems = [], []
    for ln in lines[ti + 1:]:
        if AFTER_GRID.search(ln):
            break
        s = ln.strip()
        if not s:
            continue
        pm = re.match(r'(?i)presiding\s*-\s*(.*)', s)
        if pm:
            presiding = pm[1].strip()
            continue
        found = list(ENTRY.finditer(ln))
        rest = ENTRY.sub(' ', ln).strip()
        if rest and not found:
            continue  # a header or footer line
        if rest:
            problems.append(f'unread text in grid: {rest[:40]}')
        for m in found:
            name = re.sub(r'^(President|Speaker)\s+', '', m[2].strip())
            votes.append((name, m[3], FLOOR_CODES[m[1] or '']))
    if problems:
        return None, problems[0]
    got_y = sum(v == 'Yea' for _, _, v in votes)
    got_n = sum(v == 'Nay' for _, _, v in votes)
    got_o = len(votes) - got_y - got_n
    if (got_y, got_n, got_o) != (yeas, nays, nv):
        return None, f'printed {yeas}-{nays}-{nv}, read {got_y}-{got_n}-{got_o}'
    return {'motion': motion, 'bill_line': bill_line, 'presiding': presiding, 'votes': votes,
            'tally': {'yea': yeas, 'nay': nays, 'not_voting': nv}}, None


def parse_committee(text):
    """(roll, problem) from a Senate committee vote record: the final action and the X marks in its Yea/Nay columns.
    Members with no mark did not vote; VA (vote after roll call) and VC (vote change) count as votes, as the sheet does."""
    lines = text.replace('\f', '\n').splitlines()
    motion = None
    for ln in lines:
        m = re.search(r'(?i)final action:\s*(.*)', ln)
        if m:
            motion = m[1].strip() or motion
    top = next((i for i, ln in enumerate(lines) if re.search(r'^\s+Yea\s+Nay\b', ln)), None)
    if top is None:
        return None, 'no Yea/Nay header'
    yea_end = lines[top].index('Yea') + len('Yea')
    nay_begin = lines[top].index('Nay')
    votes = []
    member = re.compile(r"^(\s*)(?:(X|VA|VC)\s+)?([A-Z][a-z\u00e0-\u00ff'][\w'\-. ]*?)(?:,\s*[A-Z][A-Z ]*)?(?:\s{2,}.*)?$")
    for ln in lines[top + 1:]:
        if not ln.strip():
            if votes:
                break
            continue
        if re.search(r'(?i)totals', ln):
            break
        m = member.match(ln)
        if not m:
            return None, f'unreadable member line: {ln.strip()[:40]}'
        name = re.sub(r'(\s+X)+$', '', m[3]).strip()
        if m[2]:
            col = len(m[1])
            if col <= yea_end:
                votes.append((name, 'Yea'))
            elif col >= nay_begin:
                votes.append((name, 'Nay'))
            else:
                return None, f'mark between columns for {name}'
        else:
            votes.append((name, 'Not voting'))
    tot = None
    for i, ln in enumerate(lines):
        if re.search(r'TOTALS', ln):
            nums = re.findall(r'(?<![\d/:])\b(\d{1,3})\b(?![\d/:])', ln)
            j = i - 1
            while len(nums) < 2 and j >= 0:
                if lines[j].strip():
                    nums = re.findall(r'(?<![\d/:])\b(\d{1,3})\b(?![\d/:])', lines[j])
                    break
                j -= 1
            if len(nums) >= 2:
                tot = nums[:2]
            break
    if not tot:
        return None, 'no printed totals'
    yeas, nays = int(tot[0]), int(tot[1])
    got = (sum(v == 'Yea' for _, v in votes), sum(v == 'Nay' for _, v in votes))
    if got != (yeas, nays):
        return None, f'printed {yeas}-{nays}, read {got[0]}-{got[1]}'
    return {'motion': motion, 'votes': votes, 'tally': {'yea': yeas, 'nay': nays}}, None


def floor_person(chamber, name, district):
    last = name.split(',')[0].strip()
    key = f'{chamber}-{slug(name)}' + (f'-{district}' if district else '')
    return key, {'name': name, 'last_name': last, 'party': None, 'district': district,
                 'role': 'Rep' if chamber == 'H' else 'Sen'}


# ---- earlier runs ---------------------------------------------------------------------------------------------------

def previous(state, keep=None, path=None, skip=()):
    """Roll calls (build_record input shape), people and retrieval entries read back from the state's previous output
    file (the sessions named in `keep`, or all of them, less those in `skip`), so a run that reads only part of the
    sessions keeps the rest."""
    path = path or OUT / f'{state}.json'
    try:
        rec = json.loads(path.read_text(encoding='utf-8'))
    except Exception:  # noqa: BLE001  (no earlier file)
        return [], {}, [], {}
    years = {s['session_name']: (s.get('year_start'), s.get('year_end'), s.get('dataset_date')) for s in rec.get('sessions', [])}
    bills = {b['bill_id']: b for b in rec.get('bills', [])}
    pre = f'{state}-'
    rolls, people, urls = [], {}, set()
    for r in rec.get('roll_calls', []):
        sname = r['session_name']
        if (keep is not None and sname not in keep) or sname in skip:
            continue
        b = bills.get(r['bill_id'], {})
        desc = r.get('desc') or ''
        cm = re.match(r'Committee vote \((.*)\): (.*)$', desc, re.S)
        committee, motion = (cm[1], cm[2]) if cm else (None, re.sub(r'^Floor vote: ', '', desc))
        votes = []
        for v in r.get('votes', []):
            key = v['people_id'][len(pre):] if v['people_id'].startswith(pre) else v['people_id']
            votes.append((key, v['vote_text']))
            p = rec.get('people', {}).get(v['people_id'])
            if p and key not in people:
                people[key] = {k: p.get(k) for k in ('name', 'last_name', 'party', 'district', 'role')}
        ys, ye, _ = years.get(sname, (None, None, None))
        rolls.append({'session_name': sname, 'year_start': ys, 'year_end': ye, 'bill': r['bill_number'],
                      'title': b.get('title'), 'bill_link': b.get('state_link'), 'status': b.get('status'),
                      'date': r['date'], 'chamber': r['chamber'], 'committee': committee, 'motion': motion,
                      'source': r['source_file'], 'seq': r['roll_call_id'].rsplit('|', 1)[-1], 'votes': votes,
                      'tally': r.get('printed_tally'), 'passage': bool(r.get('is_passage')), 'result': r.get('vote_result'),
                      'passed': r.get('passed')})
        urls.add(r['source_file'])
    kept_log = [e for e in rec.get('retrievals', []) if e.get('url') in urls]
    dates = {s: d for s, (_, _, d) in years.items() if (keep is None or s in keep) and s not in skip}
    return rolls, people, kept_log, {'complete': rec.get('complete_sessions', []), 'dataset_dates': dates}


def previous_complete(state, path=None):
    try:
        return json.loads((path or OUT / f'{state}.json').read_text(encoding='utf-8')).get('complete_sessions', [])
    except Exception:  # noqa: BLE001
        return []


def finish(state, rolls, people, source, rules, log, complete, carried_dates):
    rec = build_record(state, rolls, people, source=source, rules=rules, retrievals=log)
    for s in rec['sessions']:
        if s['session_name'] in carried_dates and carried_dates[s['session_name']]:
            s['dataset_date'] = carried_dates[s['session_name']]
    rec['complete_sessions'] = sorted(complete)
    return rec


# ---- run ------------------------------------------------------------------------------------------------------------

def run(budget_minutes=40, delay=1.0, today=None):
    today = today or date.today()
    dl = Deadline(budget_minutes)
    f = Fetcher(delay=delay)
    rolls, people, skipped = [], {}, []
    complete_before = set(previous_complete(STATE))

    def note(url, why):
        skipped.append({'url': url, 'reason': why})
        f.log.append({'url': url, 'tried_on': today.isoformat(), 'result': f'skipped: {why}'})

    codes = []
    try:
        codes = session_codes(f.text(LIST_URL.format(code=today.year)), today.year)
    except Exception as e:  # noqa: BLE001
        print(f'FL session list not read: {e}')
    if not codes:
        codes = [str(y) for y in range(today.year, FROM_YEAR - 1, -1)]
    # sessions an earlier run read in full and that cannot change any more are kept as they were
    closed = {c for c in codes if int(c[:4]) < today.year and session_name(c) in complete_before}
    # sessions no earlier run finished come first (newest first); this year's finished sessions are read again last
    todo = sorted((c for c in codes if c not in closed), key=lambda c: (session_name(c) in complete_before, -int(c[:4])))
    print(f'FL: {len(codes)} sessions, {len(closed)} kept from the earlier run, {len(todo)} to read')
    done, unfinished = set(), set()
    for code in todo:
        if dl.late():
            note(LIST_URL.format(code=code), 'run time budget used up')
            continue
        sname = session_name(code)
        year = int(code[:4])
        hits, complete = {}, True
        urls = [LIST_URL.format(code=code)] if re.search(r'[A-Z]$', code) else \
            [SEARCH_URL.format(code=code, term=quote(t)) for t in SEARCH_TERMS]
        for url in urls:
            pages, seen_rows, printed, first = 0, 0, None, url
            while url and pages < 60:
                if dl.late():
                    complete = False
                    note(url, 'run time budget used up')
                    break
                try:
                    html = f.text(url)
                    if 'Found' not in html and 'SessionYear' not in html:  # a short error page served as 200
                        html = f.text(url)
                except Exception as e:  # noqa: BLE001
                    print(f'FL {sname}: list page failed {url}: {e}')
                    complete = False
                    break
                rows, total, nxt = parse_bill_list(html, code)
                printed = printed if printed is not None else total
                seen_rows += len(rows)
                for num, label, title in rows:
                    if CANNABIS.search(title):
                        hits.setdefault(num, (label, title))
                pages += 1
                url = nxt if nxt and rows else None
            if complete and printed and seen_rows < printed:
                note(first, f'list read {seen_rows} of the {printed} bills it counts')
                complete = False
        print(f'FL {sname}: {len(hits)} cannabis bills by short title')
        for num, (label, list_title) in sorted(hits.items()):
            if dl.late():
                complete = False
                note(BILL_URL.format(code=code, num=num), 'run time budget used up')
                continue
            bill_url = BILL_URL.format(code=code, num=num)
            try:
                page = parse_bill_page(f.text(bill_url), bill_url)
            except Exception as e:  # noqa: BLE001
                print(f'FL {sname} {label}: bill page failed: {e}')
                complete = False
                continue
            title = page['title'] or list_title
            bill = page['bill'] or label
            base = {'session_name': sname, 'year_start': year, 'year_end': year, 'bill': bill, 'title': title,
                    'bill_link': bill_url, 'status': page['status']}
            for v in page['floor']:
                if dl.late():
                    complete = False
                    note(v['url'], 'run time budget used up')
                    break
                try:
                    raw = f.get(v['url'])
                    if not raw.startswith(b'%PDF'):
                        raw = f.get(v['url'])
                    if not raw.startswith(b'%PDF'):
                        note(v['url'], 'not a PDF')
                        continue
                    rc, problem = parse_floor(pdf_text(raw))
                except Exception as e:  # noqa: BLE001
                    print(f'FL {sname} {bill}: vote file failed {v["url"]}: {e}')
                    complete = False
                    continue
                if not rc:
                    note(v['url'], problem)
                    continue
                ch = v['chamber']
                vs = []
                for name, district, vote in rc['votes']:
                    key, p = floor_person(ch, name, district)
                    people.setdefault(key, p)
                    vs.append((key, vote))
                motion = rc['motion'] or (f"Amendment roll call ({v['version']})" if v['amendment'] else f"Roll call on {v['version']}")
                passage = not v['amendment'] and not NOT_PASSAGE_FL.search(motion)
                rolls.append(dict(base, date=v['date'], chamber=ch, committee=None, motion=motion, source=v['url'],
                                  seq=v['url'].rsplit('/', 1)[-1], votes=vs, tally=rc['tally'], passage=passage))
            for v in page['committee']:
                if dl.late():
                    complete = False
                    note(v['url'], 'run time budget used up')
                    break
                try:
                    raw = f.get(v['url'])
                    if not raw.startswith(b'%PDF'):
                        note(v['url'], 'not a PDF')
                        continue
                    rc, problem = parse_committee(pdf_text(raw))
                except Exception as e:  # noqa: BLE001
                    print(f'FL {sname} {bill}: committee vote file failed {v["url"]}: {e}')
                    complete = False
                    continue
                if rc and printed_tally(v['printed']) and printed_tally(v['printed']) != rc['tally']:
                    rc, problem = None, f"bill page shows {v['printed']}, file totals {rc['tally']}"
                if not rc:
                    note(v['url'], problem)
                    continue
                rolls.append(dict(base, date=v['date'], chamber='S', committee=v['committee'],
                                  motion=rc['motion'] or 'Final action', source=v['url'],
                                  seq=v['url'].rsplit('/', 1)[-1], votes=[('@' + n, vote) for n, vote in rc['votes']],
                                  tally=rc['tally'], passage=False))
        (done if complete else unfinished).add(sname)
    link_committee_members(rolls, people)
    # keep what earlier runs read for sessions this run did not finish (or did not reach)
    carried_rolls, carried_people, carried_log, info = previous(STATE, skip=done)
    read_sources = {r['source'] for r in rolls}
    extra = [r for r in carried_rolls if r['source'] not in read_sources]
    for k, p in carried_people.items():
        people.setdefault(k, p)
    rolls += extra
    complete = done | (set(info.get('complete', [])) - unfinished)
    if skipped:
        print(f'FL: {len(skipped)} roll calls or pages skipped: {skipped[:20]}')
    print(f'FL: {len(rolls) - len(extra)} roll calls read this run, {len(extra)} kept from the earlier run')
    return finish(STATE, rolls, people, source={
        'name': 'The Florida Senate: bills, bill histories and vote records',
        'url': SITE + '/Session/Bills',
        'note': 'Each cannabis bill’s page on flsenate.gov and the vote record PDFs its Vote History tab links: floor roll '
                'calls of both chambers and Senate committee votes; every roll call links to the PDF it came from. Floor '
                'records give each member’s surname and district but not party, so party is left blank. Senate committee '
                'records give surnames only. House committee votes are published on the House’s own site and are not read.'},
        rules={'vote_codes': 'Floor records: Y → Yea, N → Nay, EX → Excused, AV → Abstain, and a member printed with no '
                             'code → Not voting (the record counts EX, AV and no code together as “Not Voting”). Senate '
                             'committee records: an X (or VA, vote after roll call; VC, vote change) under Yea → Yea, under '
                             'Nay → Nay, no mark → Not voting.',
               'passage': 'Floor roll calls on a bill version (third reading, passage as amended, concurrence) are passage '
                          'votes; roll calls the Vote History lists against an amendment, and motions to reconsider, table '
                          'or refer, are not. Committee votes are never counted as passage.',
               'bills': 'A bill counts when its short title names cannabis, marijuana, hemp or THC. Regular sessions are '
                        'narrowed first with the bill search’s own search term (marijuana, cannabis, hemp, cannabidiol, '
                        'THC); special sessions are listed whole.',
               'unreadable': 'A roll call whose names do not add up to the printed totals, or whose committee totals differ '
                             'from the bill page, is skipped and logged.',
               'incremental': 'Sessions read in full by an earlier run and closed before this year are kept from that run.'},
        log=f.log + carried_log, complete=complete, carried_dates={s: d for s, d in info.get('dataset_dates', {}).items()
                                                                    if s not in done})


def link_committee_members(rolls, people):
    """Committee records print surnames only. Give each committee voter the floor key of the one Senator of that name
    found in the same session's floor roll calls (or, failing that, in any session read); otherwise a key of its own."""
    by_session, anywhere = {}, {}
    for r in rolls:
        if r['committee'] is None and r['chamber'] == 'S':
            for key, _ in r['votes']:
                name = (people.get(key) or {}).get('name') or ''
                by_session.setdefault((r['session_name'], slug(name)), set()).add(key)
                anywhere.setdefault(slug(name), set()).add(key)
    for r in rolls:
        if r['committee'] is None:
            continue
        out = []
        for key, vote in r['votes']:
            if not key.startswith('@'):
                out.append((key, vote))
                continue
            name = key[1:]
            hit = by_session.get((r['session_name'], slug(name))) or anywhere.get(slug(name)) or set()
            if len(hit) == 1:
                k = next(iter(hit))
            else:
                k = f'S-{slug(name)}'
                people.setdefault(k, {'name': name, 'last_name': name, 'party': None, 'district': None, 'role': 'Sen'})
            out.append((k, vote))
        r['votes'] = out


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--budget-minutes', type=float, default=40)
    ap.add_argument('--delay', type=float, default=1.0, help='seconds between requests (robots.txt crawl-delay wins when longer)')
    a = ap.parse_args(argv)
    return write(STATE, run(a.budget_minutes, a.delay))


if __name__ == '__main__':
    sys.exit(main())

"""Idaho cannabis roll calls from the Legislature's own session pages, with no key. Writes data/state-votes/ID.json
through pipeline.votes_common.build_record, so vote_pages.py builds the page. Owner direction, December 12, 2026.
Run in GitHub Actions (.github/workflows/state-votes.yml): python -m pipeline.id_votes

Source: legislature.idaho.gov (robots.txt disallows only /wp-admin/, calendar views and one uploads file).
- Bills: /sessioninfo/<session>/legislation/minidata/ lists every bill, resolution and memorial of a session with its
  short title and status (<session> is the year, or e.g. 2020spcl for a special session). When a session has no
  minidata page, the session's /legislation/ index is read instead.
- Votes: each bill's page (/sessioninfo/<session>/legislation/H0095/) prints its history; a floor roll call is printed
  inside the action that records it: "Read Third Time in Full – PASSED - 68-2-0", then "AYES – names",
  "NAYS – names", "Absent – names" (the Senate prints "Absent and excused"), then "Floor Sponsor" and "Title apvd".

A bill counts when its short title names cannabis, marijuana, hemp or THC (votes_common.CANNABIS). Short titles are
brief ("Animal remedies, hemp"), so a bill whose short title names drugs or controlled substances is also opened and
counted when the description on its own page names cannabis. The pages give surnames only, with the district in
parentheses where two members share a surname ("Dixon(1)"); party is not given and is left blank. The chamber of a
roll call is read from its size (the House has 70 members, the Senate 35). Committee votes are not printed on the bill
pages and are not read. A roll call whose names do not add up to the printed totals is skipped and logged."""
import argparse
import re
import sys
import time
from datetime import date

from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, slug, strip_tags, write

STATE = 'ID'
SITE = 'https://legislature.idaho.gov'
MINIDATA = SITE + '/sessioninfo/{session}/legislation/minidata/'
INDEX = SITE + '/sessioninfo/{session}/legislation/'
BILL = SITE + '/sessioninfo/{session}/legislation/{bill}/'
# Short titles worth opening to read the bill's description (cannabis may only show there).
MAYBE = re.compile(r'controlled sub|\bdrugs?\b|paraphernalia|psychoactive|narcotic|intoxica', re.I)
DASH = r'\s*(?:--|[-–—])\s*'
RESULT = re.compile(r'\b(PASSED|FAILED|ADOPTED|CARRIED|LOST|DEFEATED|PREVAILED)\s*(?:--|[-–—])\s*(\d+)\s*-\s*(\d+)\s*-\s*(\d+)')
AYES = re.compile(r'\bAYES' + DASH, re.I)
NAYS = re.compile(r'\bNAYS' + DASH, re.I)
ABSENT = re.compile(r'\bAbsent(?: and excused)?' + DASH, re.I)
END = re.compile(r'\bPaired Votes?\b|\bFloor Sponsors?\b|\bTitle ap(?:p)?(?:vd|roved)\b|\(Pair', re.I)
PASSAGE = re.compile(r'third time|concur|veto|override', re.I)
NOT_PASSAGE = re.compile(r'amendment|amend\b|reconsider|table|refer|postpone|suspend', re.I)
VOTE_CODES = {'AYES': 'Yea', 'NAYS': 'Nay', 'Absent': 'Absent'}


class Deadline:
    def __init__(self, minutes):
        self.end = time.time() + minutes * 60

    def over(self):
        return time.time() > self.end


def sessions(last_year):
    """(session path, name, year), newest first: each regular session and a possible special session."""
    out = []
    for y in range(last_year, FROM_YEAR - 1, -1):
        out.append((f'{y}spcl', f'{y} Extraordinary Session', y))
        out.append((str(y), f'{y} Regular Session', y))
    return out


# ---- bill lists -----------------------------------------------------------------------------------------------------

def bill_list(html, session):
    """[(bill id, short title, status)] from a minidata page or a legislation index. The bill id is the one in the
    link (H0095); the displayed one may carry an amendment letter (S1099a)."""
    out, seen = [], set()
    link = re.compile(r'''(?is)<a[^>]+href=["'](?:https?://legislature\.idaho\.gov)?/sessioninfo/''' + re.escape(session)
                      + r'''/legislation/([A-Z]{1,4}\d{1,4})/?["'][^>]*>(.*?)</a>''')
    for row in re.findall(r'(?is)<tr[^>]*>(.*?)</tr>', html):
        cells = re.findall(r'(?is)<td[^>]*>(.*?)</td>', row)
        for i, cell in enumerate(cells):
            m = link.search(cell)
            if not m:
                continue
            bill = m[1].upper()
            if bill in seen:
                break
            rest = [re.sub(r'\s+', ' ', strip_tags(c)).strip() for c in cells[i + 1:]]
            rest = [c for c in rest if c and c != '+']
            if not rest:
                break
            seen.add(bill)
            out.append((bill, rest[0], rest[-1] if len(rest) > 1 else None))
            break
    return out


# ---- bill pages -----------------------------------------------------------------------------------------------------

def description(html):
    """The bill's description: the row after the one naming the sponsor ("by AGRICULTURAL AFFAIRS COMMITTEE")."""
    rows = [re.sub(r'\s+', ' ', strip_tags(r)).strip() for r in re.findall(r'(?is)<tr[^>]*>(.*?)</tr>', html)]
    for i, r in enumerate(rows):
        if re.search(r'(?:^|\s)by [A-Z]', r) and i + 1 < len(rows) and rows[i + 1]:
            return rows[i + 1]
    return None


def history(html):
    """[(MM/DD or '', action text)] for every history row, in page order."""
    out = []
    for row in re.findall(r'(?is)<tr[^>]*>(.*?)</tr>', html):
        cells = [re.sub(r'\s+', ' ', strip_tags(c)).strip() for c in re.findall(r'(?is)<td[^>]*>(.*?)</td>', row)]
        when = next((c for c in cells if re.fullmatch(r'\d{2}/\d{2}', c)), None)
        text = max(cells, key=len) if cells else ''
        if when is None and not any(c == '' for c in cells[:2]):
            continue  # not a history row (history rows have a date cell, blank when the date is the row above's)
        out.append((when or '', text))
    return out


def names(text):
    text = text.strip().rstrip(',').strip()
    if not text or re.fullmatch(r'(?i)none\.?', text):
        return []
    return [n.strip() for n in text.split(',') if n.strip()]


def parse_vote(action):
    """(roll, problem) for one history action, or (None, None) when it records no roll call."""
    res = RESULT.search(action)
    a, n, ab = AYES.search(action), NAYS.search(action), ABSENT.search(action)
    if not (res and a):
        return None, None
    if not (n and ab and a.start() < n.start() < ab.start()):
        return None, 'vote lists not in AYES, NAYS, Absent order'
    end = END.search(action, ab.end())
    lists = {'AYES': names(action[a.end():n.start()]), 'NAYS': names(action[n.end():ab.start()]),
             'Absent': names(action[ab.end():end.start() if end else len(action)])}
    printed = {'yea': int(res[2]), 'nay': int(res[3]), 'absent': int(res[4])}
    got = {'yea': len(lists['AYES']), 'nay': len(lists['NAYS']), 'absent': len(lists['Absent'])}
    if got != printed:
        return None, f'printed {printed}, read {got}'
    motion = re.sub(r'\s*(?:--|[-–—])\s*$', '', action[:res.start()]).strip(' –-')
    total = sum(printed.values())
    chamber = 'H' if total > 45 else 'S'
    votes = [(nm, VOTE_CODES[k]) for k in ('AYES', 'NAYS', 'Absent') for nm in lists[k]]
    return {'motion': motion or res[1].title(), 'result': res[1].title(), 'chamber': chamber, 'votes': votes,
            'tally': printed, 'absent_label': ab.group().strip(' –-')}, None


def person(chamber, name, sname):
    """Key and record for a printed name: 'Dixon(1)' is Dixon of district 1; 'Dunn(Carlson)' is printed as is;
    'Mr. Speaker' (the Speaker, unnamed in the record) gets one entry per session."""
    role = 'Rep' if chamber == 'H' else 'Sen'
    if re.fullmatch(r'(?i)(mr\.?|madam) (speaker|president)', name):
        return f'{chamber}-presiding-officer-{slug(sname)}', {'name': f'{name} ({sname})', 'last_name': None, 'party': None,
                                                             'district': None, 'role': role}
    m = re.fullmatch(r'(.+?)\s*\((\d+)\)', name)
    if m:
        return f'{chamber}-{slug(m[1])}-d{m[2]}', {'name': m[1], 'last_name': m[1], 'party': None, 'district': m[2], 'role': role}
    last = re.sub(r'\s*\(.*\)$', '', name).strip()
    return f'{chamber}-{slug(name)}', {'name': name, 'last_name': last, 'party': None, 'district': None, 'role': role}


def bill_rolls(html, session, sname, year, bill, title, status, url):
    """(roll calls, problems) on one bill page."""
    rolls, problems, last_date, seq = [], [], None, 0
    for when, action in history(html):
        if when:
            last_date = f'{year}-{when[:2]}-{when[3:]}'
        rc, problem = parse_vote(action)
        if problem:
            problems.append(f'{bill} {when}: {problem}')
        if not rc:
            continue
        if not last_date:
            problems.append(f'{bill}: roll call with no date')
            continue
        seq += 1
        rolls.append({'session_name': sname, 'year_start': year, 'year_end': year, 'bill': bill, 'title': title,
                      'bill_link': url, 'status': status, 'date': last_date, 'chamber': rc['chamber'], 'committee': None,
                      'motion': rc['motion'], 'source': url, 'seq': seq, 'votes': rc['votes'], 'tally': rc['tally'],
                      'result': rc['result'], 'passage': bool(PASSAGE.search(rc['motion'])) and not NOT_PASSAGE.search(rc['motion'])})
    return rolls, problems


# ---- run ------------------------------------------------------------------------------------------------------------

def run(last_year=None, budget_minutes=40, delay=1.0):
    last_year = last_year or date.today().year
    f, clock = Fetcher(delay=delay), Deadline(budget_minutes)
    rolls, people, lists_read, skipped = [], {}, 0, []
    for session, sname, year in sessions(last_year):
        if clock.over():
            f.log.append({'url': MINIDATA.format(session=session), 'tried_on': date.today().isoformat(),
                          'result': 'skipped: run time budget used up'})
            continue
        bills = []
        for url in (MINIDATA.format(session=session), INDEX.format(session=session)):
            try:
                bills = bill_list(f.text(url), session)
            except Exception as e:  # noqa: BLE001
                print(f'ID {sname}: list failed {url}: {e}')
                continue
            if bills:
                lists_read += 1
                break
            f.log.append({'url': url, 'tried_on': date.today().isoformat(), 'result': 'skipped: no bills listed on the page'})
        if not bills:
            continue
        sure = [b for b in bills if CANNABIS.search(b[1])]
        maybe = [b for b in bills if not CANNABIS.search(b[1]) and MAYBE.search(b[1])]
        print(f'ID {sname}: {len(bills)} bills, {len(sure)} cannabis by short title, {len(maybe)} to check')
        for bill, short, status in sure + maybe:
            url = BILL.format(session=session, bill=bill)
            if clock.over():
                f.log.append({'url': url, 'tried_on': date.today().isoformat(), 'result': 'skipped: run time budget used up'})
                continue
            try:
                html = f.text(url)
            except Exception as e:  # noqa: BLE001
                print(f'ID {sname} {bill}: page failed: {e}')
                continue
            desc = description(html)
            if (bill, short, status) in maybe and not CANNABIS.search(desc or ''):
                continue
            title = desc or short
            got, problems = bill_rolls(html, session, sname, year, bill, title, status, url)
            if not got and not problems and not history(html):
                f.log.append({'url': url, 'tried_on': date.today().isoformat(), 'result': 'skipped: no bill history on the page'})
            for p in problems:
                skipped.append(p)
                f.log.append({'url': url, 'tried_on': date.today().isoformat(), 'result': f'skipped roll call: {p}'})
            for rc in got:
                votes = []
                for nm, v in rc['votes']:
                    key, p = person(rc['chamber'], nm, sname)
                    people.setdefault(key, p)
                    votes.append((key, v))
                rc['votes'] = votes
                rolls.append(rc)
    if skipped:
        print(f'ID: {len(skipped)} roll calls skipped as unreadable: {skipped[:20]}')
    if not lists_read:
        print('ID: no bill list could be read')
    return build_record(STATE, rolls, people, source={
        'name': 'Idaho Legislature: session legislation pages',
        'url': SITE + '/sessioninfo/',
        'note': 'Roll calls printed in each bill’s history on its own page; every roll call links to that page. The pages list '
                'surnames only, with the district in parentheses where two members share a surname, so party and most '
                'districts are not given; the Speaker is printed only as “Mr. Speaker”. Committee votes are not printed on '
                'the bill pages.'},
        rules={'vote_codes': 'AYES → Yea, NAYS → Nay, Absent (House) and Absent and excused (Senate) → Absent. Paired votes are '
                             'already counted in the AYES and NAYS lists, as the pages say.',
               'passage': 'The action names a third reading, concurrence or veto override (“Read Third Time in Full – PASSED”); '
                          'amendment, referral and other motions are not passage votes.',
               'chamber': 'Read from the size of the roll call: more than 45 members is the House (70 seats), otherwise the '
                          'Senate (35 seats).',
               'dates': 'The history row’s date (month and day) in the session’s year; a row printed without a date takes the '
                        'date of the row above it, as the page lays it out.',
               'unreadable': 'A roll call whose names do not add up to the printed totals is skipped and logged.'},
        retrievals=f.log)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--to-year', type=int, default=date.today().year)
    ap.add_argument('--budget-minutes', type=float, default=40)
    ap.add_argument('--delay', type=float, default=1.0)
    a = ap.parse_args(argv)
    return write(STATE, run(a.to_year, a.budget_minutes, a.delay))


if __name__ == '__main__':
    sys.exit(main())

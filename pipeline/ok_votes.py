"""Oklahoma cannabis roll calls from the Oklahoma House of Representatives' own published floor-vote files, with no
key, account or terms. Writes data/state-votes/OK.json through pipeline.votes_common. Owner direction, December 12,
2026 ("Add votes for all states"). Run in GitHub Actions: python -m pipeline.ok_votes

What is read, and why
- The House's "House Floor Votes" page (https://former.okhouse.gov/Legislation/ShowVotes.aspx, linked as "Floor Votes"
  from www.okhouse.gov) lists every House floor roll call and opens each one from a plain text file the House
  publishes at https://former.okhouse.gov/<NN>LEG/OKH<rcs>.TXT, where NN is the Legislature (56 = 2017-2018 ...
  60 = 2025-2026) and <rcs> is the five-digit House roll call (RCS) number, counted from 1 in each Legislature.
  The list page itself changes year and page only by ASP.NET postbacks, so the puller reads the files directly, in
  RCS order, until 40 numbers in a row are missing.
- Each file prints the session ("First Regular Session", "Second Extraordinary Session"), the measure number, its
  official short title and principal author, the action voted on ("THIRD READING", "FOURTH READING", "VETO OVERRIDE
  WITHOUT EMER.", "EMERGENCY", ...), the result, the RCS number, the date and time, the totals (YEAS, NAYS, EXC,
  C/P = constitutional privilege, VAC) and each member by surname under each heading. A roll call is kept only when
  the names under every heading add up to the totals the file prints; otherwise it is skipped and logged.
- A measure counts when its short title on any of its roll call files names cannabis, marijuana, hemp or THC
  (votes_common.CANNABIS). Files that name no measure (procedural motions) are not kept.

Time budget and the scan record
- About 2,000 files per Legislature (roughly 9,500 from 2017 on) cannot all be read in one 120-minute job, so the
  newest Legislature is read first and the run stops after BUDGET seconds. How far each Legislature has been read,
  and which of its files are cannabis roll calls, is kept in the published file under rules.scan, so the next run
  goes on from there and re-reads every cannabis file it already found (every published roll call is read again on
  every run). A Legislature that is over and has been read to its end is marked complete and only its cannabis files
  are re-read. Files that failed with an error other than "not found" are retried on the next run.

robots.txt and sources not used
- former.okhouse.gov and www.okhouse.gov publish no robots.txt (404, checked December 21, 2026), so nothing is
  disallowed; requests are spaced DELAY seconds apart.
- www.oklegislature.gov (bill pages, Senate and House vote documents) and webserver1.lsb.state.ok.us (the bill and
  vote document server) are not used: their robots.txt disallows every path for all crawlers but named search
  engines ("User-agent: *" then "Disallow: /") and names ClaudeBot with "Disallow: /". So no bill page link is given.
- Senate votes are not included: every page on www.oksenate.gov (journals included) answered with a repeating 307
  redirect when checked on December 21, 2026, which is not worked around. The Senate prints its roll calls only
  there and on the closed hosts above.
- The House's bound "Master Journals" (former.okhouse.gov/Journals/MJ/, 2018 to 2023) print the same roll calls;
  the vote files are used instead because they cover every year from 2017 and give totals and names in fixed
  columns. Party is not printed; it is filled later from Open States (pipeline/party_fill.py), labeled secondary.
"""
import json
import re
import sys
import time
from datetime import date

from pipeline import votes_common as vc

STATE = 'OK'
BASE = 'https://former.okhouse.gov'
LIST_PAGE = BASE + '/Legislation/ShowVotes.aspx'
FILE = BASE + '/{leg}LEG/OKH{n:05d}.TXT'
FIRST_LEG = 56            # the 56th Legislature met in 2017 and 2018 (vc.FROM_YEAR = 2017)
GAP = 40                  # this many missing numbers in a row ends a Legislature's files
FAIL_STOP = 5             # this many failed requests in a row stops the scan of a Legislature for this run
DELAY = 0.6
BUDGET = 100 * 60         # seconds; the pull job stops at 120 minutes
SKIPPED, NOT_READ, READ = [], [], []
DOWN = []                 # set when the site stops answering, so later Legislatures are not tried this run

WORD_NUM = {'fifty-sixth': 56, 'fifty-seventh': 57, 'fifty-eighth': 58, 'fifty-ninth': 59, 'sixtieth': 60,
            'sixty-first': 61, 'sixty-second': 62, 'sixty-third': 63, 'sixty-fourth': 64}
ORDINALS = ('First', 'Second', 'Third', 'Fourth', 'Fifth', 'Sixth')
SESSION = re.compile(r'\b(First|Second|Third|Fourth|Fifth|Sixth)\s+(Regular|Extraordinary|Special)\s+Session\b', re.I)
LEG_NUM = re.compile(r'\b(\d{2})(?:st|nd|rd|th)\s+Oklahoma\s+Legislature\b', re.I)
LEG_WORD = re.compile(r'\b([A-Za-z]+(?:-[A-Za-z]+)?)\s+Legislature\b')
TOP = re.compile(r'^\s*(YEAS|NAYS|EXC|C/P|VAC)\s*:\s*(\d+)', re.I)
RCS = re.compile(r'RCS#\s*(\d+)')
WHEN = re.compile(r'\b(\d{1,2})/(\d{1,2})/(\d{4})\b')
CLOCK = re.compile(r'\b(\d{1,2}:\d{2}\s*[AP]M)\b', re.I)
HEADING = re.compile(r'^\s*(YEAS|NAYS|EXCUSED|CONSTITUTIONAL PRIVILEGE|VACANCY|VACANCIES|VACANT)\s*:\s*(\d+)\s*$', re.I)
BILL = re.compile(r'^(?:(HOUSE|SENATE)\s+(BILL|JOINT RESOLUTION|CONCURRENT RESOLUTION|RESOLUTION)\s+(\d+[A-Z]*)'
                  r'|(HB|SB|HJR|SJR|HCR|SCR|HR|SR)\s*(\d+[A-Z]*))$', re.I)
KIND = {('HOUSE', 'BILL'): 'HB', ('SENATE', 'BILL'): 'SB', ('HOUSE', 'JOINT RESOLUTION'): 'HJR',
        ('SENATE', 'JOINT RESOLUTION'): 'SJR', ('HOUSE', 'CONCURRENT RESOLUTION'): 'HCR',
        ('SENATE', 'CONCURRENT RESOLUTION'): 'SCR', ('HOUSE', 'RESOLUTION'): 'HR', ('SENATE', 'RESOLUTION'): 'SR'}
TOP_KEY = {'YEAS': 'yea', 'NAYS': 'nay', 'EXC': 'excused', 'C/P': 'constitutional_privilege', 'VAC': 'vacant'}
HEAD_KEY = {'YEAS': 'yea', 'NAYS': 'nay', 'EXCUSED': 'excused', 'CONSTITUTIONAL PRIVILEGE': 'constitutional_privilege',
            'VACANCY': 'vacant', 'VACANCIES': 'vacant', 'VACANT': 'vacant'}
VOTE_OF = {'yea': 'Yea', 'nay': 'Nay', 'excused': 'Excused', 'constitutional_privilege': 'Abstain'}
PASSAGE = re.compile(r'(?i)third reading|fourth reading|final passage|veto override|override|conference committee report|'
                     r'\bCCR\b|re-?pass|adopt(ion)? of (the )?conference')
NOT_PASSAGE = re.compile(r'(?i)amendment|reconsider|table|suspend|rules|motion|previous question')


def ordinal(n):
    return f'{n}{"th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")}'


def legislature_years(leg):
    y1 = 2017 + 2 * (leg - FIRST_LEG)
    return y1, y1 + 1


def current_leg(today=None):
    return FIRST_LEG + ((today or date.today()).year - 2017) // 2


def decode(raw):
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        return raw.decode('cp1252', 'replace')


def cols(line):
    return [c.strip() for c in re.split(r'\s{2,}', line.strip()) if c.strip()]


def bill_label(text):
    m = BILL.match(re.sub(r'\s+', ' ', text.strip()))
    if not m:
        return None
    if m[1]:
        return f'{KIND[(m[1].upper(), m[2].upper())]} {m[3].upper()}'
    return f'{m[4].upper()} {m[5].upper()}'


def parse_vote(text):
    """One House roll call file -> dict, or None when the file holds no roll call."""
    lines = text.replace('\r', '').split('\n')
    top_at = next((i for i, ln in enumerate(lines) if TOP.match(ln) and TOP.match(ln)[1].upper() == 'YEAS'), None)
    if top_at is None:
        return None
    head = '\n'.join(lines[:top_at])
    sm = SESSION.search(head)
    lm = LEG_NUM.search(head)
    leg = int(lm[1]) if lm else None
    if leg is None:
        for w in LEG_WORD.findall(head):
            if w.lower() in WORD_NUM:
                leg = WORD_NUM[w.lower()]
    groups, cur = [], []
    for ln in lines[:top_at]:
        if ln.strip():
            cur.append(ln)
        elif cur:
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    body = [g for g in groups if not re.search(r'(?i)OKLAHOMA HOUSE OF REPRESENTATIVES|\bSession\b|\bLegislature\b',
                                                 ' '.join(g))]
    if not body:
        return None
    action_group = body[-1]
    bill_group = body[-2] if len(body) > 1 else None
    action_words, result = [], None
    for k, ln in enumerate(action_group):
        c = cols(ln)
        if not c:
            continue
        action_words.append(c[0])
        if k == 0 and len(c) > 1:
            result = c[1]
    bill = title = author = None
    if bill_group:
        first = cols(bill_group[0])
        bill = bill_label(first[0]) if first else None
        rest = [cols(ln) for ln in bill_group[1:]]
        title_parts = [' '.join(first[1:])] + [c[1] if len(c) > 1 else (c[0] if ln.startswith(' ' * 20) else '')
                                    for c, ln in zip(rest, bill_group[1:]) if c]
        author = rest[0][0] if rest and rest[0] and not bill_group[1].startswith(' ' * 20) else None
        title = re.sub(r'\s+', ' ', ' '.join(p for p in title_parts if p)).strip() or None
    tally, rcs, when, clock = {}, None, None, None
    k = top_at
    while k < len(lines) and (TOP.match(lines[k]) or not lines[k].strip() and k == top_at):
        m = TOP.match(lines[k])
        if m:
            tally[TOP_KEY[m[1].upper()]] = int(m[2])
        rcs = rcs or (RCS.search(lines[k]) and int(RCS.search(lines[k])[1]))
        when = when or WHEN.search(lines[k])
        clock = clock or CLOCK.search(lines[k])
        k += 1
    names, counts, heading = {}, {}, None
    for ln in lines[k:]:
        h = HEADING.match(ln)
        if h:
            heading = HEAD_KEY[h[1].upper()]
            counts[heading] = int(h[2])
            names.setdefault(heading, [])
            continue
        if heading and ln.strip():
            names[heading] += cols(ln)
    date_iso = None
    if when:
        try:
            date_iso = date(int(when[3]), int(when[1]), int(when[2])).isoformat()
        except ValueError:
            date_iso = None
    return {'legislature': leg, 'session': sm[0].title() if sm else None, 'session_ordinal': sm[1].title() if sm else None,
            'session_kind': sm[2].title() if sm else None, 'bill': bill, 'title': title, 'author': author,
            'action': re.sub(r'\s+', ' ', ' '.join(action_words)).strip(), 'result': result, 'rcs': rcs,
            'date': date_iso, 'time': clock[1].upper() if clock else None, 'tally': tally, 'counts': counts, 'names': names}


def session_of(v, leg):
    """(session_name, year_start, year_end). A regular session is named for its Legislature's two years, since bills
    carry over from the first year to the second; an extraordinary session for its own year."""
    y1, y2 = legislature_years(leg)
    if (v.get('session_kind') or 'Regular') == 'Regular':
        return f'{y1}-{y2} Regular Session', y1, y2
    year = int(v['date'][:4]) if v.get('date') else y1
    return f'{year} {v["session_ordinal"]} {v["session_kind"]} Session', year, year


def is_passage(action):
    return bool(PASSAGE.search(action or '')) and not NOT_PASSAGE.search(action or '')


def roll_for(v, leg, url, people):
    """votes_common roll dict for one parsed file, or None (logged in SKIPPED) when names and totals disagree."""
    where = f'{ordinal(leg)} Legislature RCS {v.get("rcs")} {v.get("bill")} {v.get("date")}'
    if not v.get('date'):
        SKIPPED.append(f'{where}: no date printed')
        return None
    for key, n in v['tally'].items():
        if key == 'vacant':
            continue
        listed = len(v['names'].get(key, []))
        if listed != n or v['counts'].get(key, n) != n:
            SKIPPED.append(f'{where}: {key} printed {n}, names listed {listed}')
            return None
    for key in v['names']:
        if key not in v['tally'] and key != 'vacant' and v['names'][key]:
            SKIPPED.append(f'{where}: names under {key} with no printed total')
            return None
    sname, y1, y2 = session_of(v, leg)
    votes = []
    for key in ('yea', 'nay', 'excused', 'constitutional_privilege'):
        for name in v['names'].get(key, []):
            pk = f'H{leg}-{vc.slug(name)}'
            people.setdefault(pk, {'name': name, 'last_name': re.sub(r'\s*\(.*?\)\s*', '', name).strip() or name,
                                   'party': None, 'district': None, 'role': 'Rep'})
            votes.append((pk, VOTE_OF[key]))
    motion = v['action'].title() if v['action'].isupper() else v['action']
    motion += f' (House RCS {v["rcs"]}' + (f', {v["time"]})' if v.get('time') else ')')
    res = (v.get('result') or '').upper()
    return {'session_name': sname, 'year_start': y1, 'year_end': y2, 'bill': v['bill'], 'title': v.get('title') or '',
            'bill_link': None, 'status': None, 'date': v['date'], 'chamber': 'H', 'committee': None, 'motion': motion,
            'source': url, 'votes': votes, 'passage': is_passage(v['action']),
            'passed': True if res.startswith('PASS') or res.startswith('ADOPT') else False if res.startswith('FAIL') else None,
            'result': v.get('result'), 'tally': dict(v['tally']), 'seq': v['rcs']}


def previous_scan(path=None):
    p = path or (vc.OUT / f'{STATE}.json')
    try:
        return json.loads(p.read_text(encoding='utf-8')).get('rules', {}).get('scan', {}) or {}
    except (OSError, ValueError):
        return {}


def fetch(f, leg, n):
    """(text, 'ok' | 'missing' | 'failed' | 'refused'); 'refused' means robots.txt disallows the file."""
    url = FILE.format(leg=leg, n=n)
    try:
        return decode(f.get(url, quiet=True)), 'ok'
    except PermissionError:
        return None, 'refused'
    except Exception as e:  # noqa: BLE001
        if getattr(e, 'code', None) in (404, 410):
            return None, 'missing'
        return None, 'failed'


def scan_legislature(f, leg, state, today, t0, people, failed_links):
    """Read one Legislature's files: its known cannabis files again, earlier failures, then new numbers. Returns the
    roll dicts kept and the updated scan state."""
    state = {'read_to': int(state.get('read_to') or 0), 'complete': bool(state.get('complete')),
             'cannabis_rcs': sorted({int(x) for x in state.get('cannabis_rcs') or []}),
             'cannabis_bills': sorted(set(state.get('cannabis_bills') or [])),
             'retry': sorted({int(x) for x in state.get('retry') or []})}
    parsed, retry = {}, []
    for n in sorted(set(state['cannabis_rcs']) | set(state['retry'])):
        text, st = fetch(f, leg, n)
        if st == 'ok':
            parsed[n] = parse_vote(text)
        elif st in ('failed', 'refused') or n in state['cannabis_rcs']:
            retry.append(n)
            if n in state['cannabis_rcs']:
                failed_links.add(FILE.format(leg=leg, n=n))
    over = leg < current_leg(today)
    stopped = False
    if DOWN and not state['complete']:
        NOT_READ.append(f'{ordinal(leg)} Legislature from RCS {state["read_to"] + 1} (site not answering this run)')
        stopped = True
    if not state['complete'] and not DOWN:
        n, misses, last, streak = state['read_to'], 0, state['read_to'], []
        while misses < GAP:
            if time.monotonic() - t0 > BUDGET:
                NOT_READ.append(f'{ordinal(leg)} Legislature from RCS {last + 1}')
                stopped = True
                break
            n += 1
            text, st = fetch(f, leg, n)
            if st == 'refused':
                NOT_READ.append(f'{ordinal(leg)} Legislature from RCS {last + 1} (robots.txt now disallows the files)')
                stopped = True
                break
            if st == 'failed':
                streak.append(n)
                if len(streak) >= FAIL_STOP:  # the site is not answering: stop here and start again from here next run
                    NOT_READ.append(f'{ordinal(leg)} Legislature from RCS {last + 1} ({FAIL_STOP} requests in a row failed)')
                    stopped = True
                    DOWN.append(leg)
                    break
                continue
            retry += streak  # isolated failures between answered requests are read again next run
            streak = []
            if st == 'missing':
                misses += 1
                continue
            misses = 0
            last = n
            parsed[n] = parse_vote(text)
        state['read_to'] = last
        state['complete'] = over and not stopped and last > 0  # a Legislature with no file found is tried again
    bills = set(state['cannabis_bills'])
    for v in parsed.values():
        if v and v.get('bill') and vc.CANNABIS.search(v.get('title') or ''):
            bills.add(v['bill'])
    rolls, rcs = [], set()
    for n, v in sorted(parsed.items()):
        if not v or not v.get('bill') or v['bill'] not in bills:
            continue
        if v.get('legislature') not in (None, leg):
            SKIPPED.append(f'{ordinal(leg)} Legislature RCS {n}: file names the {v["legislature"]}th Legislature')
            continue
        rcs.add(n)
        READ.append({'url': FILE.format(leg=leg, n=n), 'read_on': date.today().isoformat()})
        r = roll_for(v, leg, FILE.format(leg=leg, n=n), people)
        if r:
            rolls.append(r)
    # A cannabis file that could not be read this run stays on the list, so it is read again next time.
    rcs |= {n for n in retry if n in state['cannabis_rcs']}
    state.update(cannabis_rcs=sorted(rcs), cannabis_bills=sorted(bills), retry=sorted(set(retry)))
    return rolls, state


def run(today=None):
    today = today or date.today()
    f = vc.Fetcher(delay=DELAY, timeout=60)
    t0 = time.monotonic()
    old = previous_scan()
    scan, rolls, people, failed_links = {}, [], {}, set()
    for leg in range(current_leg(today), FIRST_LEG - 1, -1):
        st = old.get(str(leg), {})
        before = int(st.get('read_to') or 0)
        new, scan[str(leg)] = scan_legislature(f, leg, st, today, t0, people, failed_links)
        rolls += new
        s = scan[str(leg)]
        print(f'OK {ordinal(leg)} Legislature: files read to RCS {s["read_to"]} (from {before}), '
              f'complete {s["complete"]}, cannabis bills {len(s["cannabis_bills"])}, cannabis roll calls kept {len(new)}, '
              f'to retry {len(s["retry"])}')
    for s in NOT_READ:
        print('OK not read this run (time budget):', s)
    for s in SKIPPED:
        print('OK skipped:', s)
    log = [e for e in f.log if not ('HTTP Error 404' in e.get('result', '') and '/OKH' in e.get('url', ''))] + READ
    rec = record(rolls, people, log, scan)
    rec = vc.carry_forward(STATE, rec, failed_links=failed_links)
    return vc.write(STATE, rec)


def record(rolls, people, log=None, scan=None):
    return vc.build_record(
        STATE, rolls, people,
        {'name': 'Oklahoma House of Representatives: House floor roll call files (House Floor Votes)',
         'url': LIST_PAGE, 'publisher': 'Oklahoma House of Representatives',
         'note': 'Each House floor roll call is published by the House as a text file (former.okhouse.gov/<NN>LEG/'
                 'OKH<number>.TXT) that the House Floor Votes page opens; it prints the measure, its short title, the '
                 'action, the result, the date and every member by surname under Yeas, Nays, Excused and '
                 'Constitutional Privilege. Members are named as the House prints them (with an initial where two '
                 'share a surname, and "Mr. Speaker" for the Speaker). Party is not printed there; where shown it '
                 'comes from the Open States people dataset (secondary). Senate votes are not shown: the Senate '
                 'website answered every request with a repeating redirect, and the Legislature\'s shared bill and '
                 'vote servers (www.oklegislature.gov, webserver1.lsb.state.ok.us) disallow crawlers in robots.txt.',
         'retrieved_on': date.today().isoformat()},
        {'bill_match': 'the short title printed on any of the measure\'s House roll call files names cannabis, '
                       'marijuana, hemp or THC',
         'chambers': 'House floor votes only (committee votes and Senate votes are not included)',
         'passage': 'Third reading, fourth reading (final passage after Senate amendments or conference), and veto '
                    'override votes; emergency-clause, amendment, rules and other motions are not passage votes.',
         'vote_codes': 'Yeas -> Yea, Nays -> Nay, Excused -> Excused, Constitutional Privilege (the House\'s own heading) '
                       '-> Abstain.',
         'skipped': SKIPPED, 'sessions_not_read': NOT_READ, 'scan': scan or {}},
        log)


if __name__ == '__main__':
    sys.exit(run())

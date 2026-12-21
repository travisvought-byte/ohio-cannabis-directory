"""Wisconsin cannabis roll calls from the Wisconsin Legislature's own document site (docs.legis.wisconsin.gov), which
needs no account, key or acceptance of terms. Writes data/state-votes/WI.json through pipeline.votes_common.
Owner direction, December 12-13, 2026: "Add votes for all states". Run: python -m pipeline.wi_votes

Pages read, for each two-year session from 2017 on (newest first), regular session only:
- /<year>/proposals/reg/asm/bill/ and /<year>/proposals/reg/sen/bill/: every Assembly and Senate bill of the session
  with its status and official relating clause ("Relating to: the definition of hemp."). Bills whose relating clause
  names cannabis, marijuana, hemp, THC or CBD (vc.CANNABIS) are kept.
- /<year>/related/votes/assembly/ and /<year>/related/votes/senate/: the list of every recorded floor roll call of the
  session, each with its proposal ("(REG AB440)") and vote question ("PASSAGE", "CONCURRENCE", "TABLE AMENDMENT").
- /<year>/related/votes/assembly/avNNNN and /senate/svNNNN: the roll call itself, for the cannabis bills only. The
  Assembly page prints the totals (AYES, NAYS, NOT VOTING, PAIRED) and a row per member with the mark (Y, N or x for
  not voting) and party (R, D); the Speaker's row is printed as SPEAKER and named from the page header ("Speaker Vos").
  The Senate page prints each total with the members under it (no party). Both print the sequence number and the
  date and time of the vote.
A roll call is kept only when the members listed add up to every total the page prints; otherwise it is skipped and
listed in rules.skipped. Votes taken by voice are not recorded as roll calls by the Legislature and so do not appear.

robots.txt (checked December 21, 2026) disallows only /frame, /scroll/, /feed/, /doc/feed/, /breadcrumbs/,
/preferences, /search and one LRB PDF, and sets no Crawl-delay; none of the pages above is disallowed. Requests are
spaced a second apart; about 4 list pages per session plus one page per cannabis roll call (well under 150 requests).
Not used: the site's /search (disallowed), the RSS feeds (disallowed), bill history pages (the lists above already give
status and relating clause), special and extraordinary sessions (no cannabis bills in 2017-2025), and committee votes
(printed only as totals in the histories, without member names)."""
import html
import re
import sys
import time
from datetime import date, datetime

from pipeline import votes_common as vc

STATE = 'WI'
BASE = 'https://docs.legis.wisconsin.gov'
BILLS = BASE + '/{y}/proposals/reg/{house}/bill/'
VOTES = BASE + '/{y}/related/votes/{chamber}/'
HOUSES = (('asm', 'AB'), ('sen', 'SB'))
CHAMBERS = (('assembly', 'A'), ('senate', 'S'))
BILL_ROW = re.compile(r'(?s)<li class="(?:odd|even)"><div class="row-fluid"><div class="span3"><a href="(/(\d{4})/proposals/reg/'
                      r'(?:asm|sen)/bill/([as]b)(\d+))">[^<]*</a></div>\s*<div class="span3">([^<]*)</div>\s*'
                      r'<div class="span6">(.*?)</div>')
VOTE_ROW = re.compile(r'(?s)<a href="(/\d{4}/related/votes/(?:assembly|senate)/([as]v\d+))">[^<]*</a></div>\s*'
                      r'<div class="span3"><a [^>]*>\((\w+) ([A-Z]+)(\d+)\)</a></div>\s*<div class="span6">(.*?)</div>')
TOTAL = re.compile(r'(AYES|NAYS|NOT VOTING|PAIRED|ABSENT|EXCUSED)\s*-\s*(\d+)')
TOTAL_KEY = {'AYES': 'yea', 'NAYS': 'nay', 'NOT VOTING': 'not_voting', 'PAIRED': 'paired', 'ABSENT': 'absent',
             'EXCUSED': 'excused'}
KEY_VOTE = {'yea': 'Yea', 'nay': 'Nay', 'not_voting': 'Not voting', 'absent': 'Absent', 'excused': 'Excused'}
WHEN = re.compile(r'SEQUENCE NO\.\s*(\d+)\s*<br>\s*\w+,\s*(\w+ \d{1,2}, \d{4})\s*<br>\s*([\d:]+\s*[AP]M)?')
PASSAGE_Q = re.compile(r'^(PASSAGE|CONCURRENCE)\b|NOTWITHSTANDING THE OBJECTIONS')
SKIPPED, NOT_READ = [], []
BUDGET = 100 * 60  # seconds; the pull job stops at 120 minutes, so the newest sessions are read first


def clean(fragment):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', fragment or ''))).replace('\xa0', ' ').strip()


def sessions(today=None):
    """Biennium start years from the current one back to vc.FROM_YEAR (Wisconsin sessions start in odd years)."""
    y = (today or date.today()).year
    y = y if y % 2 else y - 1
    return list(range(y, vc.FROM_YEAR - 1, -2))


def session_name(year):
    return f'{year} Regular Session'


def bills(page):
    """{'AB503': {'label': 'AB 503', 'status': ..., 'title': relating clause, 'link': ...}} from a bill list."""
    out = {}
    for path, _y, kind, n, status, rel in BILL_ROW.findall(page):
        title = clean(rel)  # the official relating clause as printed ("Relating to: ...")
        out[f'{kind.upper()}{n}'] = {'label': f'{kind.upper()} {n}', 'status': clean(status), 'title': title,
                                     'link': BASE + path}
    return out


def votes_list(page):
    """[(vote url, vote id e.g. 'av0005', session key e.g. 'REG', bill id e.g. 'AB1', question)] from a vote list."""
    return [(BASE + path, vid, key, f'{kind}{n}', clean(q)) for path, vid, key, kind, n, q in VOTE_ROW.findall(page)]


def _cells(row):
    return [clean(c) for c in re.findall(r'(?s)<td[^>]*>(.*?)</td>', row)]


def parse_vote(page):
    """Everything a roll-call page prints: header, totals, members, presiding officer, sequence number, date, time."""
    out = {'session': None, 'bill': None, 'by': None, 'caption': None, 'question': None, 'detail': None,
           'totals': {}, 'members': [], 'unmarked': [], 'presiding': None, 'vacancies': None, 'seq': None,
           'date': None, 'time': None, 'speaker': None}
    m = re.search(r'<strong>\s*(\d{4} [^<]*Session)\s*</strong>', page)
    out['session'] = clean(m[1]) if m else None
    m = re.search(r'<strong>\s*Speaker ([^<]+)</strong>', page)
    out['speaker'] = clean(m[1]) if m else None
    m = re.search(r'(?s)<b style="font-size: 1.2em">([^<]+)</b>(.*?)</p>', page)
    if m:
        out['bill'] = clean(m[1])
        parts = [clean(p) for p in re.split(r'<br\s*/?>', m[2])]
        parts = [p for p in parts if p]
        if parts and parts[0].startswith('BY '):
            out['by'] = parts.pop(0)[3:].strip()
        q = re.search(r'<b>([^<]+)</b>', m[2])
        out['question'] = clean(q[1]) if q else None
        rest = [p for p in parts if p != out['question']]
        if rest:
            out['caption'] = rest[0]
        if len(rest) > 1:
            out['detail'] = '; '.join(rest[1:])
    for label, n in TOTAL.findall(clean(page)):
        out['totals'].setdefault(TOTAL_KEY[label], int(n))
    if 'assembly-names' in page:
        for row in re.findall(r'(?s)<tr>(.*?)</tr>', page):
            if 'class="name"' not in row:
                continue
            c = _cells(row)
            if len(c) != 5:
                continue
            name, party = c[3], c[4] or None
            if re.search(r'(?i)vacant', name):
                continue
            mark = [i for i in range(3) if c[i]]
            if len(mark) != 1:
                out['unmarked'].append(name)
                continue
            out['members'].append((name, ('Yea', 'Nay', 'Not voting')[mark[0]], party))
    else:
        for label, n, block in re.findall(r'(?s)<td class="vote-count">\s*([A-Z ]+?)\s*-\s*(\d+)\s*</td>\s*<td>\s*'
                                          r'<table class="senate-names">(.*?)</table>', page):
            key = TOTAL_KEY.get(label.strip())
            for name in re.findall(r'<td>([^<]+)</td>', block):
                name = clean(name)
                if name:
                    out['members'].append((name, KEY_VOTE.get(key, 'Paired' if key == 'paired' else None), None))
    m = re.search(r'(?:PRESIDING|IN CHAIR):\s*([^<]+)<', page)
    out['presiding'] = clean(m[1]) if m else None
    m = re.search(r'<p[^>]*>\s*((?:NO )?VACANT DISTRICTS?[^<]*)</p>', page)
    out['vacancies'] = clean(m[1]) if m else None
    m = WHEN.search(page)
    if m:
        out['seq'] = int(m[1])
        try:
            out['date'] = datetime.strptime(m[2], '%B %d, %Y').date().isoformat()
        except ValueError:
            out['date'] = None
        out['time'] = clean(m[3]) if m[3] else None
    return out


def roll_for(year, chamber, bill_id, bill, url, page, people):
    """A roll call for build_record(), or None (logged in SKIPPED) when the members do not add up to the printed totals."""
    v = parse_vote(page)
    where = f'{session_name(year)} {bill["label"]} {url.rsplit("/", 1)[-1]}'
    t = v['totals']
    if not v['date']:
        SKIPPED.append(f'{where}: vote date not printed or not readable')
        return None
    if not t or 'yea' not in t or 'nay' not in t:
        SKIPPED.append(f'{where}: totals not printed or not readable')
        return None
    if v['bill'] and v['bill'].replace(' ', '') != bill_id:
        SKIPPED.append(f'{where}: page is for {v["bill"]}, not {bill["label"]}')
        return None
    if v['unmarked']:
        SKIPPED.append(f'{where}: members without a single vote mark {v["unmarked"]}')
        return None
    if any(x[1] is None or x[1] == 'Paired' for x in v['members']):
        SKIPPED.append(f'{where}: paired or unrecognised vote groups printed; not kept')
        return None
    count = {k: sum(1 for x in v['members'] if x[1] == KEY_VOTE[k]) for k in KEY_VOTE}
    printed = dict(t)
    if t.get('paired'):
        SKIPPED.append(f'{where}: {t["paired"]} paired votes printed without names in a form this reader handles')
        return None
    if any(count.get(k, 0) != t.get(k, 0) for k in KEY_VOTE) or len(v['members']) != sum(t.values()):
        SKIPPED.append(f'{where}: members listed {len(v["members"])} {count} do not match the printed totals {t}')
        return None
    names = [x[0] for x in v['members']]
    if len(set(names)) != len(names):
        SKIPPED.append(f'{where}: the same name is printed twice; members cannot be told apart')
        return None
    out = []
    for name, vote, party in v['members']:
        role = 'Rep' if chamber == 'A' else 'Sen'
        shown = name
        if chamber == 'A' and name == 'SPEAKER' and v['speaker']:
            shown, role = v['speaker'].upper(), 'Speaker'
        pk = f'{chamber}{year}-{vc.slug(shown)}'
        p = people.setdefault(pk, {'name': shown, 'last_name': shown, 'party': None, 'district': None, 'role': role})
        if party and not p.get('party'):
            p['party'] = party
        out.append((pk, vote))
    q = v['question'] or ''
    motion = q + (f' ({v["detail"]})' if v['detail'] else '')
    return {'session_name': session_name(year), 'year_start': year, 'year_end': year + 1, 'bill': bill['label'],
            'title': bill['title'], 'bill_link': bill['link'], 'status': bill['status'], 'date': v['date'],
            'chamber': chamber, 'committee': None, 'motion': motion, 'source': url, 'votes': out,
            'passage': bool(PASSAGE_Q.search(q)) and not v['detail'], 'passed': None, 'tally': printed,
            'seq': v['seq'], 'time': v['time'], 'presiding': v['presiding'], 'caption': v['caption'], 'by': v['by']}


def run():
    f = vc.Fetcher(delay=1.0, timeout=120)
    rolls, people, t0 = [], {}, time.monotonic()
    for year in sessions():
        if time.monotonic() - t0 > BUDGET:
            NOT_READ.append(session_name(year))
            continue
        picked = {}
        for house, _ in HOUSES:
            try:
                picked.update({k: b for k, b in bills(f.text(BILLS.format(y=year, house=house))).items()
                               if vc.CANNABIS.search(b['title'])})
            except Exception as e:  # noqa: BLE001
                SKIPPED.append(f'{session_name(year)} {house} bill list not read ({e})')
        got = {}
        for word, ch in CHAMBERS:
            try:
                listed = votes_list(f.text(VOTES.format(y=year, chamber=word)))
            except Exception as e:  # noqa: BLE001
                SKIPPED.append(f'{session_name(year)} {word} vote list not read ({e})')
                continue
            for url, _vid, key, bill_id, _q in listed:
                if key != 'REG' or bill_id not in picked:
                    continue
                try:
                    page = f.text(url)
                except Exception as e:  # noqa: BLE001
                    SKIPPED.append(f'{session_name(year)} {picked[bill_id]["label"]}: {url} not read ({e})')
                    continue
                r = roll_for(year, ch, bill_id, picked[bill_id], url, page, people)
                if r:
                    rolls.append(r)
                    got[ch] = got.get(ch, 0) + 1
        print(f'WI {session_name(year)}: {len(picked)} cannabis bills, {got.get("A", 0)} Assembly and '
              f'{got.get("S", 0)} Senate floor roll calls')
    for s in SKIPPED:
        print('WI skipped:', s)
    for s in NOT_READ:
        print('WI not read (time budget):', s)
    return vc.write(STATE, record(rolls, people, f.log))


def record(rolls, people, log=None):
    return vc.build_record(
        STATE, rolls, people,
        {'name': 'Wisconsin State Legislature document site: bill lists and Assembly and Senate floor roll calls',
         'url': BASE + '/', 'publisher': 'Wisconsin State Legislature (Legislative Reference Bureau)',
         'note': 'Each session’s bill lists give the official relating clause and status; the Legislature’s vote '
                 'pages print each floor roll call with its totals, the members, the sequence number and the date. '
                 'Members are named by surname as the pages print them. Party is printed on Assembly roll calls and '
                 'kept as printed; it is not printed on Senate roll calls, so there it comes from the Open States '
                 'people dataset (secondary) where shown. Voice votes are not recorded as roll calls.',
         'retrieved_on': date.today().isoformat()},
        {'bill_match': 'Official relating clause names cannabis, marijuana, hemp, THC or CBD',
         'sessions': 'Regular sessions from 2017 on (special and extraordinary sessions are not read)',
         'chambers': 'Assembly and Senate floor roll calls (committee votes are not included)',
         'passage': 'Questions of passage, concurrence, or passage notwithstanding the governor’s objections; '
                    'amendment, tabling, referral and procedural questions are not passage votes.',
         'vote_codes': 'Assembly Y -> Yea, N -> Nay, x (NV column) -> Not voting; Senate AYES -> Yea, NAYS -> Nay, '
                       'NOT VOTING -> Not voting. Roll calls with paired votes are skipped.',
         'skipped': SKIPPED, 'sessions_not_read': NOT_READ},
        log)


if __name__ == '__main__':
    sys.exit(run())

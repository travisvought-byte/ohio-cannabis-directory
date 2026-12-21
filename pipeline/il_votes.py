"""Illinois cannabis floor roll calls from the Illinois General Assembly's own website (www.ilga.gov), which needs no
account, key or terms. Writes data/state-votes/IL.json through pipeline.votes_common. Owner direction, December 12, 2026:
"Add votes for all states". Run in GitHub Actions: python -m pipeline.il_votes  (needs pdftotext from poppler-utils)

TLS: www.ilga.gov sends its *.ilga.gov certificate without the issuing intermediate ("Sectigo Public Server
Authentication CA OV R40", which chains to Sectigo Public Server Authentication Root R46, already in the system store),
so Python failed with "unable to get local issuer certificate" (GitHub Actions, December 21, 2026). That public
intermediate is committed as pipeline/certs/il-sectigo-public-server-authentication-ca-ov-r40.pem (taken from the
certificate chain logged with the site's own certificate in Certificate Transparency and checked to Root R46) and added
to the normal system CA store for full verification. Verification is never turned off.

robots.txt (www.ilga.gov, read December 21, 2026): disallows /account, /admin, /search and /api for all agents and asks
for "Crawl-delay: 10" in a second "User-agent: *" group. urllib.robotparser keeps only the first "*" group, so the
ten-second delay is set here directly. The file also points automated systems to the file repository ftp.ilga.gov;
that repository holds bill status XML and bill text but no vote records, so the roll calls are read from the vote PDFs
the website links.

Pages read, newest General Assembly first (100th GA, 2017-2018, onward):
- /ga: the General Assembly selector (value "15|101" = site id 15, 101st GA). The current GA is the default; an older
  GA is chosen the way the site's own selector does it, with the cookies ILGA.Web.GAId, ILGA.Web.GANum and ILGA.Web.GALabel.
- /Legislation: the House Bill and Senate Bill number ranges of that GA, then each range page
  /Legislation/RegularSession/HB?num1=..&num2=..: every bill with its official short description and LegId.
  Bills whose short description names cannabis, marijuana, hemp or THC (vc.CANNABIS) are opened.
- /Legislation/BillStatus/VoteHistory?GAID=..&DocNum=..&DocTypeID=..&LegId=..&SessionID=..: the bill's "Voting Record"
  (floor votes; the "Committee Hearing Votes" table is not used).
- /Documents/legislation/votehistory/<GA>/<house|senate>/<file>.pdf: the roll call, read with pdftotext -layout. It
  prints the date, "<n> YEAS <n> NAYS <n> PRESENT" and each member's mark (Y, N, P, NV, E = excused, A = absent).
A roll call is kept only when the members marked Y, N and P add up to the printed yeas, nays and present.
Expected size: about 60-90 list pages per GA plus one page per cannabis bill and one PDF per floor vote, at ten seconds
each; newest GAs are read first and the run stops on a time budget (older GAs then keep their last published votes).
The LegiScan copy of Illinois is not used here, and nothing comes from third-party sites."""
import html
import json
import re
import urllib.parse
import shutil
import ssl
import subprocess
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

from pipeline import votes_common as vc

STATE = 'IL'
BASE = 'https://www.ilga.gov'
GA_PAGE = BASE + '/ga'
LEGISLATION = BASE + '/Legislation'
BILL = BASE + '/Legislation/BillStatus?DocNum={n}&GAID={gaid}&DocTypeID={t}&LegId={leg}&SessionID={sid}'
VOTES = BASE + '/Legislation/BillStatus/VoteHistory?GAID={gaid}&DocNum={n}&DocTypeID={t}&LegId={leg}&SessionID={sid}'
PDF = BASE + '/Documents/legislation/votehistory/{path}'
CERT = Path(__file__).resolve().parent / 'certs' / 'il-sectigo-public-server-authentication-ca-ov-r40.pem'
CRAWL_DELAY = 10.0  # robots.txt "Crawl-delay: 10" (second "User-agent: *" group, which robotparser does not read)
BUDGET = 100 * 60  # seconds; the pull job stops at 120 minutes
KINDS = ('HB', 'SB')
CHAMBER_OF = {'HB': 'H', 'SB': 'S'}
MARKS = {'Y': 'Yea', 'N': 'Nay', 'P': 'Present', 'NV': 'Not voting', 'E': 'Excused', 'A': 'Absent'}
MONTHS = {m: i for i, m in enumerate('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(), 1)}

GA_OPTION = re.compile(r'<option value="(\d+)\|(\d+)">\s*(\d+)(?:st|nd|rd|th) General Assembly \((\d{4})-(\d{4})\)')
GA_HEADING = re.compile(r'(?:Bills and Resolutions|House Bills|Senate Bills) - (\d+)(?:st|nd|rd|th) General Assembly '
                        r'\((\d{4})-(\d{4})\)')
RANGE = re.compile(r'href="(/Legislation/RegularSession/(HB|SB)\?num1=\d+&amp;num2=\d+&amp;DocTypeID=(?:HB|SB)'
                   r'&amp;GaId=\d+&amp;SessionId=\d+)"')
BILL_LINK = re.compile(r'<a href="/Legislation/BillStatus\?DocNum=(\d+)&amp;GAID=(\d+)&amp;DocTypeID=(HB|SB)&amp;'
                       r'LegId=(\d+)&amp;SessionID=(\d+)">\s*(.*?)\s*</a>', re.S)
VOTE_ROW = re.compile(r'<a href="(?:\.\./)*Documents/legislation/votehistory/(\d+/(house|senate)/[^"/]+\.pdf)"[^>]*>'
                      r'\s*(.*?)\s*</a>\s*</td>\s*<td[^>]*>\s*(House|Senate)\s*</td>', re.S | re.I)
TALLY = re.compile(r'(\d+)\s+YEAS\s+(\d+)\s+NAYS\s+(\d+)\s+PRESENT', re.I)
DATE_LINE = re.compile(r'^\s*([A-Z][a-z]{2}) (\d{1,2}), (\d{4})\s*$', re.M)
NUMBER = re.compile(r'\bNO\.\s*(\d+)')
MARK = re.compile(r'(?:(?<=\s)|^)(NV|Y|N|P|E|A)\s+(\S.*?)(?=\s+(?:NV|Y|N|P|E|A)\s+\S|\s*$)')
RESULTS = {'PASSED': True, 'ADOPTED': True, 'CONCURRED': True, 'OVERRIDDEN': True, 'LOST': False, 'FAILED': False}
SKIPPED, NOT_READ = [], []


def ordinal(n):
    return f'{n}{"th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")}'


def session_name(ga, y1, y2):
    return f'{ordinal(ga)} General Assembly ({y1}-{y2})'


def install_tls():
    """System CAs plus the committed public intermediate, for every urllib request in this process (full verification)."""
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(cafile=str(CERT))
    urllib.request.install_opener(urllib.request.build_opener(urllib.request.HTTPSHandler(context=ctx)))
    return ctx


def assemblies(ga_page, current=None):
    """[(site id, GA number, first year, last year)] newest first, from vc.FROM_YEAR on. current is the default GA read
    from /Legislation (it is not listed among the "previous" GAs)."""
    out = {int(n): (int(i), int(n), int(a), int(b)) for i, n, _, a, b in GA_OPTION.findall(ga_page)}
    if current:
        out[current[1]] = current
    return sorted((g for g in out.values() if g[3] >= vc.FROM_YEAR), key=lambda g: g[1], reverse=True)


def heading_ga(page):
    m = GA_HEADING.search(page)
    return (int(m[1]), int(m[2]), int(m[3])) if m else None


def ranges(page):
    """[(kind, url)] for the House Bill and Senate Bill number ranges listed on /Legislation."""
    seen, out = set(), []
    for href, kind in RANGE.findall(page):
        if href not in seen:
            seen.add(href)
            out.append((kind, BASE + html.unescape(href)))
    return out


def current_ga_id(page):
    m = re.search(r'GaId=(\d+)', page)
    return int(m[1]) if m else None


def bills(page):
    """{(kind, number): {'kind','number','gaid','legid','sid','title'}} from a range page."""
    out = {}
    for n, gaid, kind, leg, sid, text in BILL_LINK.findall(page):
        text = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', text))).replace('\xa0', ' ').strip()
        b = out.setdefault((kind, int(n)), {'kind': kind, 'number': int(n), 'gaid': int(gaid), 'legid': int(leg),
                                            'sid': int(sid), 'title': None})
        if not re.fullmatch(rf'{kind}0*{int(n)}', text):
            b['title'] = text
    return out


def floor_votes(page):
    """[(pdf path under votehistory/, chamber 'H'/'S', link label)] from the "Voting Record" table of a VoteHistory page."""
    page = page.split('Committee Hearing Votes')[0]
    out = []
    for path, _folder, label, chamber in VOTE_ROW.findall(page):
        if '/committeevotes/' in path:
            continue
        out.append((path, 'H' if chamber.lower() == 'house' else 'S', re.sub(r'\s+', ' ', html.unescape(label)).strip()))
    return out


def pdf_text(raw):
    exe = shutil.which('pdftotext')
    if not exe:
        raise RuntimeError('pdftotext is not installed')
    return subprocess.run([exe, '-layout', '-enc', 'UTF-8', '-', '-'], input=raw, capture_output=True, check=True,
                          timeout=180).stdout.decode('utf-8', 'replace')


def parse_roll(text):
    """The printed roll call: {'number','date','tally','heading','result','marks'}; None when the page is not one."""
    tally = TALLY.search(text)
    when = DATE_LINE.search(text)
    if not tally or not when or when[1] not in MONTHS:
        return None
    head = [ln.strip() for ln in text[:when.start()].splitlines() if ln.strip() and not ln.strip().startswith('___')]
    marks = []
    for ln in text[tally.end():].splitlines():
        if re.search(r'Denotes|^\s*$', ln):
            continue
        marks += [(m[1], m[2].strip()) for m in MARK.finditer(ln.strip())]
    num = NUMBER.search(text[:when.start()])
    last = head[-1].upper() if head else ''
    return {'number': int(num[1]) if num else None,
            'date': date(int(when[3]), MONTHS[when[1]], int(when[2])).isoformat(),
            'tally': {'yea': int(tally[1]), 'nay': int(tally[2]), 'present': int(tally[3])},
            'heading': head, 'result': RESULTS.get(last), 'marks': marks}


def motion_of(label):
    """'HB0022 - Third Reading - Apr 09, 2025' -> 'HB0022 - Third Reading'."""
    return re.sub(r'\s*-\s*[A-Z][a-z]{2} \d{1,2}, \d{4}\s*$', '', label).strip()


def is_passage(motion):
    return bool(re.search(r'(?i)third reading|concurrence|concur|override|final action|recede', motion))


def roll_for(ga, bill, chamber, path, label, text, people):
    gnum, y1, y2 = ga[1], ga[2], ga[3]
    sname = session_name(gnum, y1, y2)
    lab = f'{bill["kind"]} {bill["number"]}'
    where = f'{sname} {lab} {label}'
    r = parse_roll(text)
    if not r:
        SKIPPED.append(f'{where}: roll call PDF not readable (no tally or date)')
        return None
    if any(m not in MARKS for m, _ in r['marks']):
        SKIPPED.append(f'{where}: unknown vote mark')
        return None
    counts = {k: sum(1 for m, _ in r['marks'] if m == c) for k, c in (('yea', 'Y'), ('nay', 'N'), ('present', 'P'))}
    names = [n for _, n in r['marks']]
    if counts != r['tally'] or len(set(names)) != len(names):
        SKIPPED.append(f'{where}: members listed (yeas {counts["yea"]}, nays {counts["nay"]}, present {counts["present"]}) '
                       f'do not match the printed tally {r["tally"]}')
        return None
    printed_date = re.search(r'([A-Z][a-z]{2}) (\d{1,2}), (\d{4})\s*$', label)
    if printed_date and printed_date[1] in MONTHS:
        d2 = date(int(printed_date[3]), MONTHS[printed_date[1]], int(printed_date[2])).isoformat()
        if d2 != r['date']:
            SKIPPED.append(f'{where}: note only, the PDF prints {r["date"]} (used) and the link says {d2}')
    votes = []
    for m, name in r['marks']:
        pk = f'{chamber}{gnum}-{vc.slug(name)}'
        people.setdefault(pk, {'name': name, 'last_name': name.split(',')[0].strip(), 'party': None, 'district': None,
                               'role': 'Rep' if chamber == 'H' else 'Sen'})
        votes.append((pk, MARKS[m]))
    motion = motion_of(label)
    result_word = next((w for w in RESULTS if r['heading'] and r['heading'][-1].upper() == w), None)
    link = BILL.format(n=bill['number'], gaid=bill['gaid'], t=bill['kind'], leg=bill['legid'], sid=bill['sid'])
    return {'session_name': sname, 'year_start': y1, 'year_end': y2, 'bill': lab, 'title': bill['title'] or '',
            'bill_link': link, 'status': None, 'date': r['date'], 'chamber': chamber, 'committee': None,
            'motion': motion + (f': {result_word}' if result_word else ''),
            'source': PDF.format(path=path), 'votes': votes, 'passage': is_passage(motion), 'passed': r['result'],
            'tally': r['tally'], 'seq': f'{r["number"]}-{path.rsplit("/", 1)[-1]}'}


def old_bill_ids(sessions):
    path = vc.OUT / f'{STATE}.json'
    if not sessions or not path.exists():
        return set()
    old = json.loads(path.read_text(encoding='utf-8'))
    return {b['bill_id'] for b in old.get('bills', []) if b.get('session_name') in sessions}


def finished_sessions():
    """Sessions an earlier run read in full: the file's own sessions_complete list, or for a file written before that
    list existed, its sessions that are not named in sessions_not_read."""
    path = vc.OUT / f'{STATE}.json'
    if not path.exists():
        return set()
    old = json.loads(path.read_text(encoding='utf-8'))
    rules = old.get('rules', {})
    if 'sessions_complete' in rules:
        return set(rules['sessions_complete'])
    not_read = ' '.join(rules.get('sessions_not_read', []))
    return {x['session_name'] for x in old.get('sessions', []) if x['session_name'] not in not_read}


def ga_cookie(gaid, gnum, y1, y2):
    """The cookies the site's own General Assembly selector sets (ILGA.Web.GAId, GANum and GALabel, as in its /ga page
    script); without GALabel the site keeps showing the current General Assembly (probe, December 21, 2026)."""
    n = int(gnum)
    suffix = 'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')
    label = urllib.parse.quote(f'{n}{suffix} General Assembly ({y1}-{y2})', safe="-_.!~*'()")  # as encodeURIComponent
    return f'ILGA.Web.GAId={gaid}; ILGA.Web.GANum={gnum}; ILGA.Web.GALabel={label}'


def run():
    install_tls()
    f = vc.Fetcher(delay=CRAWL_DELAY, timeout=120)
    t0 = time.monotonic()
    rolls, people, failed_bills, failed_links, partial = [], {}, set(), set(), set()
    try:
        leg = f.text(LEGISLATION)
        cur = heading_ga(leg)
        gas = assemblies(f.text(GA_PAGE), (current_ga_id(leg), *cur) if cur and current_ga_id(leg) else None)
    except Exception as e:  # noqa: BLE001
        print(f'IL: General Assembly list failed ({e})')
        return 1
    done_before, complete = finished_sessions(), set()
    for ga in gas:
        gaid, gnum, y1, y2 = ga
        sname = session_name(gnum, y1, y2)
        if sname in done_before and not (cur and cur[0] == gnum):
            # a past General Assembly read in full by an earlier run: its votes are final, so they are kept as read
            # then (marked with that date) and the time goes to General Assemblies not yet read
            print(f'IL {sname}: read in full on an earlier run; kept')
            failed_bills |= old_bill_ids({sname})
            complete.add(sname)
            continue
        if time.monotonic() - t0 > BUDGET:
            NOT_READ.append(sname)
            partial.add(sname)
            print(f'IL {sname}: not read this run (time budget)')
            continue
        hdr = {'Cookie': ga_cookie(gaid, gnum, y1, y2)}
        try:
            page = leg if cur and cur[0] == gnum else f.text(LEGISLATION, headers=hdr)
        except Exception as e:  # noqa: BLE001
            print(f'IL {sname}: bill ranges failed ({e})')
            partial.add(sname)
            continue
        if (heading_ga(page) or (None,))[0] != gnum:
            print(f'IL {sname}: the site showed {heading_ga(page)} instead; not read')
            NOT_READ.append(f'{sname} (site did not switch General Assembly)')
            partial.add(sname)
            continue
        listed = {}
        for kind, url in ranges(page):
            if time.monotonic() - t0 > BUDGET:
                NOT_READ.append(f'{sname} (bill lists from {url})')
                partial.add(sname)
                break
            try:
                rp = f.text(url, headers=hdr)
            except Exception as e:  # noqa: BLE001
                print(f'IL {sname}: list failed {url} ({e})')
                partial.add(sname)
                continue
            if (heading_ga(rp) or (None,))[0] != gnum:
                print(f'IL {sname}: list {url} showed another General Assembly; skipped')
                partial.add(sname)
                continue
            listed.update(bills(rp))
        picked = [b for b in listed.values() if b['title'] and vc.CANNABIS.search(b['title'])]
        picked.sort(key=lambda b: (b['kind'], b['number']))
        got = 0
        for i, b in enumerate(picked):
            bid = f'{STATE}|{sname}|{b["kind"]} {b["number"]}'
            if time.monotonic() - t0 > BUDGET + 8 * 60:
                NOT_READ.append(f'{sname} (bills from {b["kind"]} {b["number"]})')
                failed_bills.update(f'{STATE}|{sname}|{x["kind"]} {x["number"]}' for x in picked[i:])
                break
            try:
                vh = f.text(VOTES.format(gaid=b['gaid'], n=b['number'], t=b['kind'], leg=b['legid'], sid=b['sid']),
                            headers=hdr)
            except Exception as e:  # noqa: BLE001
                SKIPPED.append(f'{sname} {b["kind"]} {b["number"]}: vote history not read ({e})')
                failed_bills.add(bid)
                continue
            for path, chamber, label in floor_votes(vh):
                url = PDF.format(path=path)
                try:
                    text = pdf_text(f.get(url, headers=hdr))
                except Exception as e:  # noqa: BLE001
                    SKIPPED.append(f'{sname} {b["kind"]} {b["number"]}: roll call {path} not read ({e})')
                    failed_links.add(url)
                    continue
                r = roll_for(ga, b, chamber, path, label, text, people)
                if r:
                    rolls.append(r)
                    got += 1
        print(f'IL {sname}: {len(listed)} bills listed, {len(picked)} cannabis bills, {got} floor roll calls', flush=True)
        if sname not in partial:
            complete.add(sname)
    seen = {f'{STATE}|{r["session_name"]}|{r["bill"]}' for r in rolls}
    failed_bills |= old_bill_ids(partial) - seen
    for s in SKIPPED:
        print('IL skipped:', s)
    rec = vc.carry_forward(STATE, record(rolls, people, f.log), failed_bills, failed_links)
    rec['rules']['sessions_complete'] = sorted(complete)
    return vc.write(STATE, rec)


def record(rolls, people, log=None):
    return vc.build_record(
        STATE, rolls, people,
        {'name': 'Illinois General Assembly (ilga.gov): bill lists, vote histories and roll call PDFs',
         'url': BASE + '/Legislation', 'publisher': 'Illinois General Assembly, Legislative Information System',
         'note': 'Floor roll calls as printed in the House and Senate roll call PDFs linked from each bill\'s Votes tab. '
                 'Members are named as the roll call prints them (surname, with an initial or first name where two '
                 'share a surname). Party is not printed there; where shown it comes from the Open States people '
                 'dataset (secondary). Requests are spaced ten seconds apart, as the site\'s robots.txt asks.',
         'retrieved_on': date.today().isoformat()},
        {'bill_match': 'official short description on the General Assembly\'s bill list names cannabis, marijuana, '
                       'hemp or THC',
         'chambers': 'House and Senate floor votes (committee hearing votes are not included)',
         'passage': 'Third reading, concurrence and override votes.',
         'vote_codes': 'Y -> Yea, N -> Nay, P -> Present, NV -> Not voting, E -> Excused, A -> Absent.',
         'tally_check': 'Kept only when the members marked Y, N and P match the printed yeas, nays and present.',
         'skipped': SKIPPED, 'sessions_not_read': NOT_READ},
        log)


if __name__ == '__main__':
    sys.exit(run())

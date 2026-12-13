"""Delaware cannabis roll calls from the General Assembly's own website (legis.delaware.gov), with no key. Writes
data/state-votes/DE.json through pipeline.votes_common.build_record, so vote_pages.py builds the page.
Owner direction, December 12, 2026. Run in GitHub Actions: python -m pipeline.de_votes

legis.delaware.gov answers 404 for robots.txt, which means no rules; Fetcher still checks it on every run. The site
refuses bursts of requests, so the puller waits between requests.
- Bills: the All Legislation search the site's own pages use, POST /json/AllLegislation/GetAllLegislation with the
  General Assembly number (149 = 2017-2018, 150 = 2019-2020 ...), twenty rows a page with each bill's
  LegislationId, display code ("HB 73", "HS 2 for HB 2") and long title. A bill counts when its long or short title
  names cannabis, marijuana, hemp or THC (votes_common.CANNABIS). Amendments are not listed.
- Members: POST /json/Search/GetFullLegislatorList for the same General Assembly gives each member's short name (as
  printed on roll calls), display name, person id, chamber and district.
- Roll calls: the public RSS feed /rss/RssFeeds/RollCallsByLegislation?legislationId=<id> lists every roll call on a
  bill, each with its roll call id, the time it was taken and every member's short name and vote code. Each roll
  call's own record (POST /json/RollCall/GetRollCallVoteByRollCallId) gives its chamber, result (Passed, Failed,
  Rescinded) and printed counts, and its roll call report PDF (/json/RollCallController/GenerateRollCallPdf) names the
  motion when the vote was not on the bill itself (a veto override, a motion to suspend rules).

The roll call feed gives no party, so party is left blank unless the member list gives one; district comes from the
member list. Committee votes are not published member by member and are not read. Rescinded roll calls are dropped,
as the legislature voids them."""
import argparse
import html as htmllib
import http.cookiejar
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import date
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode

from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, slug, write

STATE = 'DE'
BASE = 'https://legis.delaware.gov'
SEARCH = BASE + '/json/AllLegislation/GetAllLegislation'
MEMBERS = BASE + '/json/Search/GetFullLegislatorList'
RSS = BASE + '/rss/RssFeeds/RollCallsByLegislation?legislationId={id}'
ROLL = BASE + '/json/RollCall/GetRollCallVoteByRollCallId'
PDF = BASE + '/json/RollCallController/GenerateRollCallPdf?rollCallId={id}&chamberId={chamber}'
BILL = BASE + '/BillDetail?legislationId={id}'
CHAMBER_ID = {'S': 1, 'H': 2}
CHAMBER_OF = {1: 'S', 2: 'H', '1': 'S', '2': 'H', 'Senate': 'S', 'House': 'H'}
SEATS = {'S': 21, 'H': 41}  # Delaware Constitution, art. II, sec. 2
VOTE_CODES = {'Y': 'Yea', 'N': 'Nay', 'A': 'Absent', 'NV': 'Not voting', 'X': 'Not voting'}
FORM_HEADERS = {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest',
                'Accept': 'application/json, text/javascript, */*; q=0.01'}
PAGE_SIZE = 20


class Deadline:
    def __init__(self, minutes):
        self.end = time.time() + minutes * 60

    def passed(self):
        return time.time() > self.end


def ordinal(n):
    return f'{n}{"th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")}'


def ga_years(ga):
    """General Assembly 149 sat in 2017-2018; each one sits two years."""
    start = 2017 + 2 * (ga - 149)
    return start, start + 1


def ga_of(year):
    return 149 + (year - 2017) // 2


def session_name(ga):
    s, e = ga_years(ga)
    return f'{ordinal(ga)} General Assembly ({s}-{e})'


# ---- JSON from the site's search pages ----------------------------------------------------------------------------

def post_json(f, url, form, tries=3):
    """The site answers some requests with an empty body (nothing to return) or a short HTML error page with HTTP 200;
    an empty body is None, an error page is retried and then logged."""
    body = urlencode(form).encode()
    for attempt in range(tries):
        raw = f.get(url, data=body, headers=FORM_HEADERS, method='POST', quiet=True)
        if not raw.strip():
            return None
        try:
            data = json.loads(raw.decode('utf-8-sig'))
            f.log.append({'url': url, 'form': form, 'read_on': date.today().isoformat(), 'bytes': len(raw)})
            return data
        except ValueError:
            time.sleep(5 * (attempt + 1))
    f.log.append({'url': url, 'form': form, 'tried_on': date.today().isoformat(), 'result': 'failed: answer was not JSON'})
    raise ValueError(f'not JSON from {url}')


def search_form(ga, page):
    return {'page': page, 'pageSize': PAGE_SIZE, 'selectedGA[0]': ga, 'coSponsorCheck': 'True',
            'selectedLegislationTypeId[0]': '1', 'selectedLegislationTypeId[1]': '2', 'selectedLegislationTypeId[2]': '3',
            'selectedLegislationTypeId[3]': '4', 'selectedLegislationTypeId[4]': '6',  # 5 is Amendment
            'sort': '', 'group': '', 'filter': '', 'sponsorName': '', 'fromIntroDate': '', 'toIntroDate': ''}


def status_of(row):
    for k in ('StatusName', 'LegislationStatusName', 'LegislationStatus', 'Status'):
        if isinstance(row.get(k), str) and row[k].strip():
            return row[k].strip()
    return None


def cannabis_rows(rows):
    """[{'id', 'bill', 'title', 'status'}] for the rows whose long or short title names cannabis."""
    out = []
    for r in rows or []:
        title = (r.get('LongTitle') or '').strip()
        short = (r.get('ShortTitle') or '').strip()
        if r.get('LegislationId') and (CANNABIS.search(title) or CANNABIS.search(short)):
            out.append({'id': r['LegislationId'], 'bill': (r.get('LegislationDisplayCode') or '').strip(),
                        'title': title or short, 'status': status_of(r)})
    return out


def collect_bills(f, ga, deadline):
    """Every page of a General Assembly's legislation list, until a page comes back empty or the total is reached."""
    found, seen, page, total = [], 0, 1, None
    while not deadline.passed():
        data = post_json(f, SEARCH, search_form(ga, page))
        rows = (data or {}).get('Data') or []
        if total is None:
            total = (data or {}).get('Total')
        if not rows:
            break
        seen += len(rows)
        found += cannabis_rows(rows)
        if total is not None and seen >= int(total):
            break
        page += 1
    return found, seen, total


def party_of(row):
    for k in ('PartyCode', 'PartyName', 'Party', 'PartyAbbreviation'):
        if isinstance(row.get(k), str) and row[k].strip():
            return row[k].strip()
    return None


def member_index(rows):
    """{(chamber, short name): person record with 'key'} from the member list; chamber None when not given."""
    out = {}
    for r in rows or []:
        short = str(r.get('ShortName') or '').strip()
        if not short:
            continue
        ch = CHAMBER_OF.get(r.get('ChamberId')) or CHAMBER_OF.get(r.get('ChamberName'))
        pid = r.get('PersonId')
        dist = r.get('DistrictNumber')
        rec = {'key': f'p{pid}' if pid else f'{ch or "X"}-{slug(short)}', 'name': (r.get('DisplayName') or short).strip(),
               'last_name': re.sub(r'^[A-Z]\.\s+', '', short), 'party': party_of(r),
               'district': str(dist) if dist not in (None, '') else None,
               'role': {'S': 'Sen', 'H': 'Rep'}.get(ch), 'short_name': short, 'person_id': pid, 'chamber': ch}
        out[(ch, short)] = rec
        out.setdefault((None, short), rec)
    return out


# ---- the roll call feed -------------------------------------------------------------------------------------------

def parse_rss(xml):
    """[{'id', 'date', 'taken', 'title', 'link', 'votes': [(short name, code)]}] from a RollCallsByLegislation feed."""
    out = []
    for item in re.findall(r'(?is)<item>(.*?)</item>', xml):
        def tag(name):
            m = re.search(rf'(?is)<{name}[^>]*>(.*?)</{name}>', item)
            return m[1].strip() if m else ''
        desc = tag('description')
        desc = re.sub(r'(?s)^<!\[CDATA\[(.*)\]\]>$', r'\1', desc)
        desc = htmllib.unescape(desc) if '&lt;' in desc else desc
        votes = []
        for row in re.findall(r'(?is)<tr[^>]*>(.*?)</tr>', desc):
            tds = [htmllib.unescape(re.sub(r'<[^>]+>', '', c)).strip() for c in re.findall(r'(?is)<td[^>]*>(.*?)</td>', row)]
            if len(tds) >= 2 and tds[0]:
                votes.append((tds[0], tds[1].upper()))
        when = None
        try:
            when = parsedate_to_datetime(tag('pubDate')).date().isoformat()
        except (TypeError, ValueError):
            m = re.search(r'taken on (\d{1,2})/(\d{1,2})/(\d{4})', tag('title'))
            if m:
                when = f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}'
        out.append({'id': tag('guid'), 'date': when, 'title': htmllib.unescape(tag('title')), 'link': tag('link'),
                    'votes': votes})
    return out


def chamber_of(votes, members, roll=None):
    """The roll call's chamber: from its own record when read; otherwise from where its members sit on the member
    list; otherwise from its size (21 senators, 41 representatives)."""
    if roll and CHAMBER_OF.get(roll.get('ChamberName')):
        return CHAMBER_OF[roll['ChamberName']], 'roll call record'
    seen = [members[(None, n)]['chamber'] for n, _ in votes if (None, n) in members and members[(None, n)]['chamber']]
    if seen:
        ch = max(set(seen), key=seen.count)
        if seen.count(ch) >= 0.8 * len(votes):
            return ch, 'member list'
    if 0 < len(votes) <= SEATS['S']:
        return 'S', 'number of seats'
    if SEATS['S'] < len(votes) <= SEATS['H']:
        return 'H', 'number of seats'
    return None, None


def check_counts(votes, roll):
    """Compare the feed's votes with the roll call record's printed counts. Returns a problem or None."""
    if not roll:
        return None
    mine = {'Yea': 0, 'Nay': 0, 'Absent': 0, 'Not voting': 0}
    for _, v in votes:
        mine[v] = mine.get(v, 0) + 1
    theirs = {'Yea': roll.get('YesVoteCount'), 'Nay': roll.get('NoVoteCount'), 'Absent': roll.get('AbsentVoteCount'),
              'Not voting': roll.get('NotVotingCount')}
    bad = {k: (mine[k], v) for k, v in theirs.items() if v not in (None, '') and int(v) != mine[k]}
    return f'feed vs record counts differ: {bad}' if bad else None


# ---- the roll call report PDF (motion) ----------------------------------------------------------------------------

def pdf_text(raw):
    exe = shutil.which('pdftotext')
    if not exe:
        raise RuntimeError('pdftotext is not installed')
    return subprocess.run([exe, '-enc', 'UTF-8', '-', '-'], input=raw, capture_output=True, check=True,
                          timeout=120).stdout.decode('utf-8', 'replace')


def report_motion(text):
    """(motion, is_passage) from a roll call report's text. The report prints 'Motion:' and 'Reason Taken:' lines
    above the long title when the vote was not on the bill itself, or names a consent calendar; a report naming no
    motion is a roll call on the bill. Returns (None, None) when the text has no header to read."""
    motions, label = {}, None
    lines = [ln.strip() for ln in text.splitlines()]
    if not any(re.match(r'(Long Title|Vote requirement|Motion|Reason Taken)\s*:', ln, re.I) for ln in lines):
        return None, None
    for ln in lines:
        if not ln:
            continue
        if re.match(r'(Long Title|Vote requirement)\s*:', ln, re.I):
            break
        m = re.match(r'(Motion|Reason Taken)\s*:\s*(.*)', ln, re.I)
        if m:
            label = m[1].title()
            motions[label] = m[2].strip()
        elif re.search(r'Consent (Calendar|Agenda)', ln, re.I):
            return ln, True
        elif label and (label == 'Reason Taken' or not motions[label]):
            motions[label] = f'{motions[label]} {ln}'.strip()
    motion = motions.get('Motion', '')
    if motion in ('', 'Other'):
        motion = motions.get('Reason Taken') or motion
    if not motion:
        return 'Roll call on the bill (the report names no other motion)', True
    if re.search(r'veto override|repass', motion, re.I):
        return motion, True
    if re.match(r'^[A-Z]{1,4} \d+\b.*\b(Passed|Failed|Defeated)\b', motion):  # "HB 160 Mulrooney Passed"
        return motion, True
    return motion, False


# ---- run ----------------------------------------------------------------------------------------------------------

def use_cookies():
    """The site keeps an ASP.NET session cookie; keep cookies for this run (Fetcher uses urllib's default opener)."""
    urllib.request.install_opener(urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())))


def person_for(chamber, short, members):
    m = members.get((chamber, short)) or members.get((None, short))
    if m and (m['chamber'] in (None, chamber)):
        return m['key'], {k: m[k] for k in ('name', 'last_name', 'party', 'district')} | {'role': m['role'] or {'S': 'Sen', 'H': 'Rep'}.get(chamber)}
    return f'{chamber or "X"}-{slug(short)}', {'name': short, 'last_name': re.sub(r'^[A-Z]\.\s+', '', short), 'party': None,
                                               'district': None, 'role': {'S': 'Sen', 'H': 'Rep'}.get(chamber)}


def to_rolls(items, bill, ga, members, rolls_info, motions, rss_url):
    """Roll calls for build_record from parsed feed items. rolls_info: roll call id -> record (or None);
    motions: roll call id -> (motion, is_passage) or (None, None). Returns (rolls, people, problems)."""
    s, e = ga_years(ga)
    out, people, problems = [], {}, []
    for it in items:
        roll = rolls_info.get(it['id'])
        if roll and str(roll.get('RollCallStatus') or '').lower() == 'rescinded':
            problems.append((it['id'], 'rescinded'))
            continue
        if not it['date'] or not it['votes']:
            problems.append((it['id'], 'no date or no votes'))
            continue
        unknown = sorted({c for _, c in it['votes'] if c not in VOTE_CODES})
        if unknown:
            problems.append((it['id'], f'unknown vote codes {unknown}'))
            continue
        votes_raw = [(n, VOTE_CODES[c]) for n, c in it['votes']]
        ch, how = chamber_of(votes_raw, members, roll)
        if not ch:
            problems.append((it['id'], 'chamber unknown'))
            continue
        bad = check_counts(votes_raw, roll)
        if bad:
            problems.append((it['id'], bad))  # logged; the feed's votes are kept as printed
        votes = []
        for name, v in votes_raw:
            key, p = person_for(ch, name, members)
            people.setdefault(key, p)
            votes.append((key, v))
        motion, passage = motions.get(it['id'], (None, None))
        rc = {'session_name': session_name(ga), 'year_start': s, 'year_end': e, 'bill': bill['bill'], 'title': bill['title'],
              'bill_link': BILL.format(id=bill['id']), 'status': bill['status'], 'date': it['date'], 'chamber': ch,
              'committee': None, 'motion': motion or '', 'source': rss_url, 'seq': it['id'], 'votes': votes,
              'chamber_from': how}
        if passage is not None:
            rc['passage'] = passage
        if roll:
            rc['result'] = roll.get('RollCallStatus')
            rc['passed'] = {'passed': True, 'failed': False}.get(str(roll.get('RollCallStatus') or '').lower())
            rc['tally'] = {k: roll.get(f) for k, f in (('yea', 'YesVoteCount'), ('nay', 'NoVoteCount'),
                           ('not_voting', 'NotVotingCount'), ('absent', 'AbsentVoteCount'), ('conflict', 'ConflictVoteCount'),
                           ('vacant', 'VacantVoteCount')) if roll.get(f) not in (None, '')}
        out.append(rc)
    return out, people, problems


def run(budget_minutes=40, delay=1.0, last_year=None):
    last_year = last_year or date.today().year
    use_cookies()
    f = Fetcher(delay=delay)
    deadline = Deadline(budget_minutes)
    try:
        f.get(BASE + '/', quiet=True)  # opens the site's session, as a browser would
    except Exception as e:  # noqa: BLE001
        print(f'DE: home page failed: {e}')
    rolls, people, problems = [], {}, []
    for ga in range(ga_of(last_year), ga_of(FROM_YEAR) - 1, -1):  # newest first
        if deadline.passed():
            f.log.append({'url': SEARCH, 'form': {'selectedGA[0]': ga}, 'tried_on': date.today().isoformat(),
                          'result': 'skipped: run time budget used up'})
            continue
        try:
            bills, seen, total = collect_bills(f, ga, deadline)
        except Exception as e:  # noqa: BLE001
            print(f'DE GA {ga}: legislation list failed: {e}')
            continue
        print(f'DE GA {ga}: {seen} of {total} listed, {len(bills)} cannabis')
        try:
            members = member_index((post_json(f, MEMBERS, {'value': '', 'selectedGAs[0]': ga, 'sort': '', 'group': '',
                                                           'filter': ''}) or {}).get('Data'))
        except Exception as e:  # noqa: BLE001
            print(f'DE GA {ga}: member list failed: {e}')
            members = {}
        for bill in bills:
            if deadline.passed():
                break
            rss_url = RSS.format(id=bill['id'])
            try:
                xml = f.text(rss_url)
                if '<rss' not in xml[:500]:  # a short error page served with HTTP 200: try once more
                    time.sleep(5)
                    xml = f.text(rss_url)
                if '<rss' not in xml[:500]:
                    f.log.append({'url': rss_url, 'tried_on': date.today().isoformat(), 'result': 'failed: not an RSS feed'})
                    raise ValueError('not an RSS feed')
                items = parse_rss(xml)
            except Exception as e:  # noqa: BLE001
                print(f'DE GA {ga} {bill["bill"]}: roll call feed failed: {e}')
                continue
            info, motions = {}, {}
            for it in items:
                if deadline.passed() or not it['id']:
                    break
                try:
                    info[it['id']] = (post_json(f, ROLL, {'rollCallId': it['id'], 'sort': '', 'group': '', 'filter': ''})
                                      or {}).get('Model')
                except Exception as e:  # noqa: BLE001
                    print(f'DE {bill["bill"]} roll call {it["id"]}: record failed: {e}')
                ch, _ = chamber_of([(n, VOTE_CODES.get(c, c)) for n, c in it['votes']], members, info.get(it['id']))
                if not ch:
                    continue
                url = PDF.format(id=it['id'], chamber=CHAMBER_ID[ch])
                try:
                    raw = f.get(url)
                    motions[it['id']] = report_motion(pdf_text(raw)) if raw[:5] == b'%PDF-' else (None, None)
                    if raw[:5] != b'%PDF-':
                        f.log.append({'url': url, 'tried_on': date.today().isoformat(), 'result': 'failed: not a PDF'})
                except Exception as e:  # noqa: BLE001
                    print(f'DE {bill["bill"]} roll call {it["id"]}: report failed: {e}')
            r, p, prob = to_rolls(items, bill, ga, members, info, motions, rss_url)
            rolls += r
            for k, v in p.items():
                people.setdefault(k, v)
            for rid, why in prob:
                problems.append({'bill': bill['bill'], 'roll_call': rid, 'reason': why})
                f.log.append({'url': rss_url, 'roll_call': rid, 'tried_on': date.today().isoformat(), 'result': f'note: {why}'})
    if problems:
        print(f'DE: {len(problems)} roll call notes: {problems[:20]}')
    rec = build_record(STATE, rolls, people, source={
        'name': 'Delaware General Assembly (legis.delaware.gov)',
        'url': 'https://legis.delaware.gov/AllLegislation',
        'note': 'Bills come from the General Assembly’s legislation search; every roll call links to the bill’s public '
                'roll call feed it was read from, which prints each member’s short name and vote. Names, districts and '
                'any party come from the General Assembly’s member list; committee votes are not published member by member.'},
        rules={'vote_codes': 'Roll call feed: Y → Yea, N → Nay, A → Absent, NV → Not voting, X → Not voting (the feed '
                             'gives no legend for X; each roll call’s Not voting count is checked against the printed '
                             'NotVotingCount of its roll call record and any difference is logged). A roll call with any '
                             'other code is skipped and logged.',
               'passage': 'A roll call is a passage vote when its roll call report names no motion other than the bill '
                          '(or names a consent calendar or a veto override); a report naming another motion is not. When '
                          'the report cannot be read, passage is worked out from the motion text (votes_common.is_passage), '
                          'which leaves such roll calls unmarked.',
               'chamber': 'From the roll call record; otherwise from the member list; otherwise from its size (21 senators, '
                          '41 representatives).',
               'rescinded': 'Rescinded roll calls are dropped.'},
        retrievals=f.log)
    return write(STATE, rec)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--budget-minutes', type=float, default=40)
    ap.add_argument('--delay', type=float, default=1.0)
    ap.add_argument('--to-year', type=int, default=None)
    a = ap.parse_args(argv)
    return run(a.budget_minutes, a.delay, a.to_year)


if __name__ == '__main__':
    sys.exit(main())

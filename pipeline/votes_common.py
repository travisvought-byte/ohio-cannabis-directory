"""Shared parts of the no-key state roll-call pullers (pipeline/<xx>_votes.py), so each puller only fetches and parses
its legislature's own pages, files or feed. build_record() turns a list of plain roll calls into the record shape of
pipeline/legiscan_votes.py, which vote_pages.py renders as the state's vote page. Owner direction, December 12, 2026.

A roll call handed to build_record() is a dict:
  session_name  e.g. '2021 Regular Session'          year_start, year_end  ints
  bill          e.g. 'HB 1234'                       title                 the bill's official title or caption
  bill_link     the bill's page on the legislature's site (or None)
  status        optional current status text
  date          'YYYY-MM-DD'                         chamber  'H', 'S', 'A' (Assembly) or 'L' (one-house legislature)
  committee     committee name for a committee vote, None for a floor vote
  motion        the motion or action voted on        source   the page or file this roll call was read from
  votes         list of (person_key, vote_text); vote_text one of VOTE_TEXTS
  passage       optional bool; otherwise worked out from the motion with PASSAGE
  tally         optional dict of the legislature's own printed totals {'yea': n, 'nay': n, ...}; kept as printed
people: person_key -> {'name', 'last_name', 'party', 'district', 'role'} (fields the source does not give are None).
"""
import re
import time
import urllib.error
import urllib.request
import urllib.robotparser
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from pipeline.legiscan_votes import CANNABIS, FROM_YEAR, topic_of  # noqa: F401  (re-exported for the pullers)

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'state-votes'
UA = 'the-reefer.com public-record directory (state cannabis votes)'
VOTE_TEXTS = ('Yea', 'Nay', 'Not voting', 'Absent', 'Excused', 'Abstain', 'Present')
PASSAGE = re.compile(r'third reading|3rd reading|final passage|final action|\bpass(age|ed)?\b|concur|adopt(ion)? of (the )?conference|'
                     r'conference (committee )?report|override|re-?pass', re.I)
NOT_PASSAGE = re.compile(r'amendment|amend\b|to table|reconsider|recommit|refer|postpone|suspend|lay (it )?on the table', re.I)
CHAMBER_ROLE = {'H': 'Rep', 'S': 'Sen', 'A': 'Assembly member', 'L': 'Sen'}
NOT_VOTING = {'Not voting', 'Abstain', 'Present', 'Excused'}


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', (text or '').lower()).strip('-') or 'x'


def is_passage(motion):
    m = motion or ''
    return bool(PASSAGE.search(m)) and not NOT_PASSAGE.search(m)


def robots_lines(text):
    """robots.txt lines for urllib.robotparser without blank lines: the parser ends a group at a blank line, so a file
    that writes "User-agent: *", a blank line, then "Disallow: /" would otherwise read as allowing everything (seen on
    the Oklahoma Legislature's hosts, Dec 21, 2026). A new User-agent line after rules still starts a new group."""
    return [ln for ln in text.splitlines() if ln.strip()]


class Fetcher:
    """Polite GET/POST with robots.txt checks, a delay per host and a retrieval log. A refused or failed request is
    logged as an attempt, never as a review."""

    def __init__(self, delay=1.0, timeout=90):
        self.delay, self.timeout, self.log, self._robots, self._last = delay, timeout, [], {}, {}
        self.host_delay = {}  # hosts that answered 429 get a longer wait

    def allowed(self, url):
        p = urlsplit(url)
        base = f'{p.scheme}://{p.netloc}'
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                with urllib.request.urlopen(urllib.request.Request(base + '/robots.txt', headers={'User-Agent': UA}), timeout=30) as r:
                    rp.parse(robots_lines(r.read().decode('utf-8', 'replace')))
                crawl = rp.crawl_delay(UA)
            except urllib.error.HTTPError as e:
                rp.parse([] if e.code in (404, 410) else ['User-agent: *', 'Disallow: /'])
                crawl = None
            except Exception:  # noqa: BLE001  (robots.txt unreachable: try once more, then stay off the host)
                try:
                    with urllib.request.urlopen(urllib.request.Request(base + '/robots.txt', headers={'User-Agent': UA}), timeout=60) as r:
                        rp.parse(robots_lines(r.read().decode('utf-8', 'replace')))
                    crawl = rp.crawl_delay(UA)
                except urllib.error.HTTPError as e:
                    rp.parse([] if e.code in (404, 410) else ['User-agent: *', 'Disallow: /'])
                    crawl = None
                except Exception:  # noqa: BLE001
                    rp.parse(['User-agent: *', 'Disallow: /'])
                    crawl = None
            self._robots[base] = (rp, float(crawl) if crawl else None)
        return self._robots[base][0].can_fetch(UA, url)

    def get(self, url, data=None, headers=None, method=None, quiet=False):
        if not self.allowed(url):
            self.log.append({'url': url, 'tried_on': date.today().isoformat(), 'result': 'skipped: robots.txt disallows'})
            raise PermissionError(f'robots.txt disallows {url}')
        host = urlsplit(url).netloc
        wait = max(self.delay, self.host_delay.get(host, 0), self._robots.get(f'{urlsplit(url).scheme}://{host}', (None, None))[1] or 0)
        since = time.time() - self._last.get(host, 0)
        if since < wait:
            time.sleep(wait - since)
        h = {'User-Agent': UA, 'Accept': '*/*'}
        h.update(headers or {})
        err = None
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, data=data, headers=h, method=method)
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    body = r.read()
                self._last[host] = time.time()
                if not quiet:
                    self.log.append({'url': url, 'read_on': date.today().isoformat(), 'bytes': len(body)})
                return body
            except urllib.error.HTTPError as e:
                err = e
                self._last[host] = time.time()
                if e.code in (403, 404, 410, 401):
                    break
                if e.code == 429:  # asked to slow down: wait as long as the site says (or a minute), and slow later requests
                    try:
                        wait = min(int(e.headers.get('Retry-After') or 60), 300)
                    except ValueError:
                        wait = 60
                    self.host_delay[host] = min(max(self.host_delay.get(host, self.delay), self.delay, 0.5) * 2, 30)
                    time.sleep(wait)
                    continue
                time.sleep(5 * (attempt + 1))
            except Exception as e:  # noqa: BLE001
                err = e
                time.sleep(5 * (attempt + 1))
        self.log.append({'url': url, 'tried_on': date.today().isoformat(), 'result': f'failed: {err}'})
        raise err

    def text(self, url, encoding='utf-8', **kw):
        return self.get(url, **kw).decode(encoding, 'replace')


def strip_tags(html):
    html = re.sub(r'(?is)<(script|style)[^>]*>.*?</\1>', ' ', html)
    html = re.sub(r'(?i)<br\s*/?>|</(p|div|tr|li|h\d|table)>', '\n', html)
    text = re.sub(r'<[^>]+>', ' ', html)
    import html as _h
    text = _h.unescape(text).replace('\xa0', ' ')
    return '\n'.join(re.sub(r'[ \t]+', ' ', ln).strip() for ln in text.splitlines() if ln.strip())


def build_record(state, rolls, people, source, rules, retrievals=None):
    out_bills, out_rolls, out_people = {}, [], {}
    sessions = defaultdict(lambda: {'bills': set()})
    for rc in rolls:
        sname = rc['session_name']
        sessions[sname]['bills'].add(rc['bill'])
        sessions[sname].update(year_start=rc.get('year_start'), year_end=rc.get('year_end'))
        bid = f'{state}|{sname}|{rc["bill"]}'
        ch = rc.get('chamber') or ''
        comm = rc.get('committee')
        rid = f"{state}|{sname}|{rc['bill']}|{rc['date']}|{ch}|{comm or 'floor'}|{rc.get('motion', '')}|{rc.get('seq', '')}"
        vs, tally = [], Counter()
        for key, vote in rc['votes']:
            pid = f'{state}-{key}'
            if pid not in out_people:
                p = dict(people.get(key) or {})
                out_people[pid] = {'people_id': pid, 'name': p.get('name') or key, 'last_name': p.get('last_name'),
                                   'role': p.get('role') or CHAMBER_ROLE.get(ch, ''), 'party': p.get('party'),
                                   'district': p.get('district'), 'source_session': sname}
            vs.append({'people_id': pid, 'vote_text': vote})
            tally[vote] += 1
        passage = rc['passage'] if 'passage' in rc else (comm is None and is_passage(rc.get('motion')))
        chamber_word = {'H': 'House', 'S': 'Senate', 'A': 'Assembly', 'L': 'Legislature'}.get(ch, ch)
        out_rolls.append({
            'roll_call_id': rid, 'bill_id': bid, 'bill_number': rc['bill'], 'session_name': sname, 'date': rc['date'],
            'chamber': ch, 'desc': (f'Committee vote ({comm}): ' if comm else 'Floor vote: ') + (rc.get('motion') or ''),
            'location': f'{chamber_word} {"committee " + comm if comm else "floor"}', 'yea': tally['Yea'], 'nay': tally['Nay'],
            'nv': sum(tally[t] for t in NOT_VOTING), 'absent': tally['Absent'], 'abstain': tally['Abstain'],
            'excused': tally['Excused'], 'passed': rc.get('passed'), 'vote_result': rc.get('result'),
            'printed_tally': rc.get('tally'), 'is_passage': bool(passage), 'state_link': rc['source'], 'source_file': rc['source'],
            'votes': vs})
        b = out_bills.get(bid)
        if not b:
            title = rc.get('title') or ''
            b = out_bills[bid] = {'bill_id': bid, 'bill_number': rc['bill'], 'title': title, 'topic': topic_of(title),
                                  'matched_on': 'title', 'session_name': sname, 'status': rc.get('status'), 'status_date': None,
                                  'state_link': rc.get('bill_link'), 'votes': []}
        b['votes'].append({'roll_call_id': rid})
    out_sessions = [{'session_name': s, 'year_start': v.get('year_start'), 'year_end': v.get('year_end'),
                     'cannabis_bills': len(v['bills']), 'dataset_date': date.today().isoformat()} for s, v in sessions.items()]
    return {
        'schema_version': 1, 'state': state, 'checked_on': date.today().isoformat(), 'source': source,
        'rules': {'from_year': FROM_YEAR, 'cannabis_match': CANNABIS.pattern, **rules},
        'sessions': sorted(out_sessions, key=lambda s: (s['year_start'] or 0, s['session_name']), reverse=True),
        'bills': sorted(out_bills.values(), key=lambda b: (b['session_name'], b['bill_number']), reverse=True),
        'roll_calls': sorted(out_rolls, key=lambda r: (r['date'], r['roll_call_id']), reverse=True),
        'people': dict(sorted(out_people.items())), 'retrievals': retrievals or [],
    }


def carry_forward(state, rec, failed_bills=(), failed_links=()):
    """Keeps roll calls from the last published file when this run could not read their bill page (bill ids in
    failed_bills) or their journal (source links in failed_links): a failed retrieval is not a review, so a vote is not
    dropped because a site refused a connection that day. Each kept roll call is marked with the date it was last
    read, and the record lists what was kept."""
    import json
    failed_bills, failed_links = set(failed_bills), set(failed_links)
    path = OUT / f'{state}.json'
    if not (failed_bills or failed_links) or not path.exists():
        return rec
    old = json.loads(path.read_text(encoding='utf-8'))
    have = {r['roll_call_id'] for r in rec['roll_calls']}
    bills = {b['bill_id']: b for b in rec['bills']}
    old_bills = {b['bill_id']: b for b in old.get('bills', [])}
    kept = []
    for r in old.get('roll_calls', []):
        if r['roll_call_id'] in have or not (r['bill_id'] in failed_bills or r.get('source_file') in failed_links):
            continue
        r = dict(r, carried_forward_from=r.get('carried_forward_from') or old.get('checked_on'))
        rec['roll_calls'].append(r)
        kept.append(r['roll_call_id'])
        for v in r['votes']:
            if v['people_id'] not in rec['people'] and v['people_id'] in old.get('people', {}):
                rec['people'][v['people_id']] = old['people'][v['people_id']]
        b = bills.get(r['bill_id'])
        if not b and r['bill_id'] in old_bills:
            b = bills[r['bill_id']] = dict(old_bills[r['bill_id']], votes=[])
            rec['bills'].append(b)
        if b is not None and {'roll_call_id': r['roll_call_id']} not in b['votes']:
            b['votes'].append({'roll_call_id': r['roll_call_id']})
    if kept:
        names = {b['session_name'] for b in rec['bills']}
        for sname in names - {x['session_name'] for x in rec['sessions']}:
            prev = next((x for x in old.get('sessions', []) if x['session_name'] == sname), None)
            if prev:
                rec['sessions'].append(dict(prev))
        for x in rec['sessions']:
            x['cannabis_bills'] = sum(1 for b in rec['bills'] if b['session_name'] == x['session_name'])
        rec['sessions'].sort(key=lambda x: (x['year_start'] or 0, x['session_name']), reverse=True)
        rec['bills'].sort(key=lambda b: (b['session_name'], b['bill_number']), reverse=True)
        rec['roll_calls'].sort(key=lambda r: (r['date'], r['roll_call_id']), reverse=True)
        rec['people'] = dict(sorted(rec['people'].items()))
        rec['rules']['carried_forward'] = {
            'count': len(kept),
            'note': 'Roll calls kept from the previous file because this run could not reach their bill page or '
                    'journal; each is marked with the date it was last read.'}
        print(f'{state}: kept {len(kept)} roll calls from the previous file (sources unreachable this run)')
    return rec


def write(state, rec):
    import json
    missing = sum(1 for p in rec['people'].values() if not p.get('party'))
    print(f"{state}: bills {len(rec['bills'])}, roll calls {len(rec['roll_calls'])} "
          f"({sum(r['is_passage'] for r in rec['roll_calls'])} passage), people {len(rec['people'])}, without party {missing}")
    if not rec['roll_calls']:
        print(f'{state}: no roll calls found; nothing written')
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f'{state}.json').write_text(json.dumps(rec, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    return 0

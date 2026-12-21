"""Indiana cannabis roll calls from the Indiana General Assembly's own website, iga.in.gov, with no key or account.
Writes data/state-votes/IN.json through pipeline.votes_common.build_record, so vote_pages.py builds the page.
Owner direction, December 12, 2026. Run in GitHub Actions: python -m pipeline.in_votes
(the module is named in_votes; `in` is a Python keyword, so other code loads it with importlib.import_module).

iga.in.gov is a JavaScript app. It loads its data from the site's own JSON paths under https://iga.in.gov/api and links
each roll call as a PDF under https://iga.in.gov/pdf-documents/. Both were found in the app's own code
(/static/js/main.*.js, read December 21, 2026) and need no key, account or terms. Pages read:
- /api/getSessionYears: the sessions (e.g. session_2025, 124th General Assembly; special sessions such as session_2022ss1).
  Sessions from 2017 on are read, newest first.
- /api/getBills?session_lpid=session_2025: every bill and resolution of a session with its official short description
  ("Craft hemp flower and THC products."). A bill counts when that description names cannabis, marijuana, hemp, THC or
  CBD (votes_common.CANNABIS).
- /api/getBillDetails?session_lpid=...&bill_basename=SB0478: the bill's actions and its floor roll calls, each with the
  roll call number, chamber and the totals the Legislature records ("Third reading: passed; Roll Call 202: yeas 40,
  nays 9").
- /pdf-documents/<assembly>/<year>/<origin chamber>/bills/<bill>/rollcalls/<bill>.<number>_<S|H>.pdf: the roll call
  itself, read with pdftotext -layout: date, result, printed totals (Yea, Nay, Excused, Not Voting) and each member by
  surname under YEA, NAY, EXCUSED and NOT VOTING. This is the same URL the bill page links.
- /api/getLegislators?session_lpid=...: the session's members with first and last name, district and party as the
  Legislature prints them. A printed surname ("Smith, V", "Walker G", "Ford J.D.") is matched to one member of that
  chamber; where it fits no member or more than one ("Mr. Speaker", two senators named Young), the name is kept as
  printed and party is left blank for the later Open States step (pipeline/party_fill.py).

A roll call is kept only when the names listed under each heading add up to the totals printed on the roll call and the
yeas and nays match the totals in the bill record; otherwise it is skipped and logged (SKIPPED). Committee votes
(votesheets) are not read.

robots.txt (https://iga.in.gov/robots.txt, read December 21, 2026) has rules only for Googlebot, Bingbot and Slurp
(Disallow /search/ and /pdf-documents/, Request-rate 1/5, Visit-time 0300-1200); it has no "User-agent: *" group, so
other agents are not restricted. The Fetcher still checks it on every run, and requests are spaced 5 seconds apart to
keep to the 1-per-5-seconds rate it asks of crawlers. About 12 session lists, 150 bill records, 15 member lists and
50-80 roll call PDFs: roughly 230 requests, about 20 minutes.
Not used: the General Assembly's separate API at api.iga.in.gov, which needs a key; the site search (/search/, which
robots.txt closes to the listed crawlers); and the House and Senate Journals, which the app lists through a third-party
content service (Sanity) rather than iga.in.gov and which the roll call PDFs make unnecessary."""
import json
import re
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime

from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, carry_forward, slug, write

STATE = 'IN'
BASE = 'https://iga.in.gov'
API = BASE + '/api'
SESSIONS = API + '/getSessionYears'
BILLS = API + '/getBills?session_lpid={lpid}'
DETAILS = API + '/getBillDetails?session_lpid={lpid}&bill_basename={base}'
LEGISLATORS = API + '/getLegislators?session_lpid={lpid}'
ROLLCALL = BASE + '/pdf-documents/{assembly}/{year}/{origin}/{kind}/{base}/rollcalls/{base}.{rc}_{ch}.pdf'
DELAY = 5.0  # robots.txt asks crawlers for one request per 5 seconds
BUDGET = 100 * 60  # seconds; the pull job stops at 120 minutes, so the newest sessions are read first
MONTHS = {m: i for i, m in enumerate(('JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'), 1)}
HEADINGS = {'YEA': 'Yea', 'NAY': 'Nay', 'EXCUSED': 'Excused', 'NOTVOTING': 'Not voting'}
TALLY_KEY = {'Yea': 'yea', 'Nay': 'nay', 'Excused': 'excused', 'Not Voting': 'not_voting'}
PARTY = {'republican': 'R', 'democrat': 'D', 'democratic': 'D', 'independent': 'I', 'libertarian': 'L'}
ORDINAL = {1: '1st', 2: '2nd', 3: '3rd'}
SKIPPED = []
NOT_READ = []


def sessions(doc, today=None):
    """[(lpid, year text, assembly id, first year, session name)] from getSessionYears, newest first."""
    out = []
    last = (today or date.today()).year + 1
    for s in doc.get('years') or []:
        m = re.fullmatch(r'(\d{4})(?:ss(\d+))?', str(s.get('year') or ''))
        if not m or not (FROM_YEAR <= int(m.group(1)) <= last):
            continue
        y, n = int(m.group(1)), m.group(2)
        name = f'{y} {ORDINAL.get(int(n), n + "th")} Special Session' if n else f'{y} Regular Session'
        out.append((s['lpid'], s['year'], str(s['assembly_id']), y, name))
    return sorted(out, key=lambda s: (s[3], s[0]), reverse=True)


def cannabis_bills(doc):
    """Bills and resolutions of a getBills list whose official short description is about cannabis."""
    return [b for b in doc.get('bills') or [] if CANNABIS.search(b.get('description') or '')]


def pdf_text(raw):
    with tempfile.NamedTemporaryFile(suffix='.pdf') as t:
        t.write(raw)
        t.flush()
        return subprocess.run(['pdftotext', '-layout', t.name, '-'], capture_output=True, text=True, check=True).stdout


def parse_rollcall(text):
    """A roll call PDF's text -> dict with number, date, result, printed tally and the names under each heading.
    Returns None when the page does not read as a roll call; 'problem' says what did not fit."""
    lines = text.replace('\f', '\n').splitlines()
    out = {'number': None, 'date': None, 'result': None, 'tally': {}, 'members': {}, 'lines': [], 'problem': None}
    m = re.search(r'\b(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)\s+(\d{1,2}),\s+(\d{4})\b', text)
    if m:
        out['date'] = date(int(m.group(3)), MONTHS[m.group(1)], int(m.group(2))).isoformat()
    i, result = 0, []
    while i < len(lines):
        rm = re.search(r'Roll Call\s+(\d+):\s*(.*)$', lines[i])
        if rm:
            out['number'] = int(rm.group(1))
            result.append(rm.group(2).strip())
            i += 1
            while i < len(lines) and lines[i].strip() and not re.search(r'\s(Yea|Nay|Excused|Not Voting)\s+\d+\s*$', lines[i]):
                result.append(lines[i].strip())
                i += 1
            break
        i += 1
    if out['number'] is None:
        return None
    out['result'] = ' '.join(r for r in result if r) or None
    while i < len(lines) and not re.search(r'^\s*Presiding:', lines[i]):
        tm = re.match(r'^\s*(.*?)\s{2,}(Yea|Nay|Excused|Not Voting)\s+(\d+)\s*$', lines[i])
        if tm:
            out['tally'][TALLY_KEY[tm.group(2)]] = int(tm.group(3))
            if tm.group(1).strip():
                out['lines'].append(tm.group(1).strip())
        elif lines[i].strip():
            out['lines'].append(lines[i].strip())
        i += 1
    if 'yea' not in out['tally'] or 'nay' not in out['tally']:
        out['problem'] = 'printed totals not found'
        return out
    heading, counts = None, {}
    for ln in lines[i + 1:]:
        s = ln.strip()
        if not s or re.fullmatch(r'v\.\s*\d+(\.\d+)*', s):
            continue
        hm = re.fullmatch(r'([A-Z]+)-(\d+)', re.sub(r'\s+', '', s))
        if hm and hm.group(1) in HEADINGS:
            heading = HEADINGS[hm.group(1)]
            counts[heading] = int(hm.group(2))
            out['members'].setdefault(heading, [])
            continue
        if hm or heading is None:
            out['problem'] = f'unrecognised line {s!r}'
            return out
        out['members'][heading] += [n.strip() for n in re.split(r'\s{2,}', s) if n.strip()]
    out['heading_counts'] = counts
    return out


def check(rc, api_row):
    """Why a parsed roll call cannot be kept, or None when the names add up to every printed total."""
    if rc.get('problem'):
        return rc['problem']
    t, mem, heads = rc['tally'], rc['members'], rc.get('heading_counts', {})
    for vote, key in (('Yea', 'yea'), ('Nay', 'nay'), ('Excused', 'excused'), ('Not voting', 'not_voting')):
        n = len(mem.get(vote, []))
        if key in t and n != t[key]:
            return f'{n} names under {vote} but the roll call prints {t[key]}'
        if vote in heads and n != heads[vote]:
            return f'{n} names under {vote} but its heading says {heads[vote]}'
    if sum(len(v) for v in mem.values()) != sum(t.values()):
        return f'{sum(len(v) for v in mem.values())} names but the printed totals add up to {sum(t.values())}'
    for key in ('yea', 'nay'):
        v = api_row.get(key)
        if (v or 0) != t[key]:
            return f'{key} {t[key]} on the roll call but {v} in the bill record'
    if api_row.get('vote_rc_number') and str(rc['number']) != str(api_row['vote_rc_number']).lstrip('0'):
        return f'roll call number {rc["number"]} does not match {api_row["vote_rc_number"]}'
    return None


class Members:
    """Matches printed surnames to the session's member list from getLegislators."""

    def __init__(self, doc, assembly):
        self.assembly = assembly
        self.by = {'S': [], 'H': []}
        for p in doc.get('legislators') or []:
            ch = {'senator': 'S', 'representative': 'H'}.get((p.get('honorific') or '').lower())
            if ch:
                self.by[ch].append(p)

    def find(self, printed, ch):
        people = self.by.get(ch, [])
        low = printed.lower()
        hits = [p for p in people if (p.get('lastname') or '').lower() == low]
        if not hits:
            m = re.fullmatch(r'(.+?)(?:,\s*|\s+)([A-Z][A-Za-z.\'-]*)', printed)
            if m:
                last, first = m.group(1).lower(), m.group(2).rstrip('.').lower()
                hits = [p for p in people if (p.get('lastname') or '').lower() == last
                        and (p.get('firstname') or '').lower().startswith(first)]
        return hits[0] if len(hits) == 1 else None

    def person(self, printed, ch):
        role = 'Sen' if ch == 'S' else 'Rep'
        p = self.find(printed, ch)
        if not p:
            return f'{ch}{self.assembly}-{slug(printed)}', {
                'name': printed, 'last_name': None if printed.lower() == 'mr. speaker' else printed.split(',')[0],
                'party': None, 'district': None, 'role': role}
        name = ' '.join(x for x in (p.get('firstname'), p.get('lastname')) if x)
        return p['lpid'], {'name': name, 'last_name': p.get('lastname'), 'party': PARTY.get((p.get('party') or '').lower()),
                           'district': str(p['district']) if p.get('district') is not None else None, 'role': role}


def is_passage(row, action_text):
    text = f'{row.get("event_lpid") or ""} {action_text or ""}'
    if re.search(r'(?i)concur', text):
        return True
    if re.search(r'(?i)amend|reconsider|recommit|table|postpone', text):
        return False
    return bool(re.search(r'(?i)3rd|third reading|ccr|conference committee report|override|final passage', text))


def result_of(*texts):
    t = ' '.join(x for x in texts if x)
    if re.search(r'(?i)\b(failed|defeated|lost|rejected)\b', t):
        return False
    if re.search(r'(?i)\b(passed|adopted|concurred|sustained|overrid)', t):
        return True
    return None


def action_date(a):
    try:
        return datetime.strptime((a or {}).get('date') or '', '%m/%d/%Y, %H:%M:%S').date().isoformat()
    except ValueError:
        return None


def rollcall_url(sess, bill, row):
    lpid, year, assembly, *_ = sess
    base = bill['base_name']
    origin = bill.get('origin_chamber') or ('senate' if base.startswith('S') else 'house')
    kind = 'bills' if base[1:2] == 'B' else 'resolutions'
    return ROLLCALL.format(assembly=assembly, year=year, origin=origin, kind=kind, base=base,
                           rc=str(row['vote_rc_number']).strip(), ch=(row.get('chamber') or ' ')[0].upper())


def bill_label(b):
    return b.get('label') or f'{b.get("prefix")} {int(b.get("number") or 0)}'


def roll_for(sess, listed, details, row, text, members, people, url):
    """One roll call dict for build_record, or None (logged in SKIPPED) when it cannot be kept."""
    lpid, year, assembly, y, sname = sess
    bill = details.get('bill') or {}
    label = bill_label(listed)
    ch = (row.get('chamber') or ' ')[0].upper()
    where = f'{sname} {label} roll call {row.get("vote_rc_number")} ({ch})'
    if ch not in ('H', 'S'):
        SKIPPED.append(f'{where}: chamber not given')
        return None
    rc = parse_rollcall(text)
    if rc is None:
        SKIPPED.append(f'{where}: the PDF does not read as a roll call')
        return None
    why = check(rc, row)
    if why:
        SKIPPED.append(f'{where}: {why}')
        return None
    acts = {a.get('id'): a for a in details.get('bill_actions') or []}
    act = acts.get(row.get('billaction_id')) or {}
    when = rc['date'] or action_date(act)
    if not when:
        SKIPPED.append(f'{where}: no date on the roll call or in the bill record')
        return None
    votes = []
    for vote in ('Yea', 'Nay', 'Excused', 'Not voting'):
        for printed in rc['members'].get(vote, []):
            key, info = members.person(printed, ch)
            people.setdefault(key, info)
            votes.append((key, vote))
    motion = act.get('text') or rc['result'] or ''
    tally = dict(rc['tally'])
    return {'session_name': sname, 'year_start': y, 'year_end': y, 'bill': label,
            'title': bill.get('short_description') or listed.get('description') or '',
            'bill_link': BASE + listed['url'] if listed.get('url') else None,
            'status': listed.get('public_law_label') or ('Dead' if bill.get('dead') else None),
            'date': when, 'chamber': ch, 'committee': None, 'motion': motion, 'source': url, 'votes': votes,
            'passage': is_passage(row, act.get('text')), 'passed': result_of(rc['result'], act.get('text')),
            'result': rc['result'], 'tally': tally, 'seq': rc['number']}


def get_json(f, url):
    return json.loads(f.text(url))


def run():
    f = Fetcher(delay=DELAY, timeout=120)
    started = time.time()
    rolls, people, failed_bills, failed_links = [], {}, set(), set()
    for sess in sessions(get_json(f, SESSIONS)):
        lpid, year, assembly, y, sname = sess
        if time.time() - started > BUDGET:
            NOT_READ.append(sname)
            continue
        try:
            picked = cannabis_bills(get_json(f, BILLS.format(lpid=lpid)))
        except Exception as e:  # noqa: BLE001
            print(f'IN {sname}: bill list not read ({e})')
            NOT_READ.append(sname)
            continue
        members, got, voted = None, 0, 0
        for listed in picked:
            label = bill_label(listed)
            if time.time() - started > BUDGET:
                NOT_READ.append(f'{sname} {label}')
                continue
            try:
                details = get_json(f, DETAILS.format(lpid=lpid, base=listed['base_name']))
            except Exception as e:  # noqa: BLE001
                SKIPPED.append(f'{sname} {label}: bill record not read ({e})')
                failed_bills.add(f'{STATE}|{sname}|{label}')
                continue
            rows = [r for r in details.get('roll_calls') or [] if r.get('vote_rc_number')]
            if rows:
                voted += 1
            if rows and members is None:
                try:
                    members = Members(get_json(f, LEGISLATORS.format(lpid=lpid)), assembly)
                except Exception as e:  # noqa: BLE001
                    print(f'IN {sname}: member list not read ({e}); names kept as printed')
                    members = Members({}, assembly)
            for row in rows:
                url = rollcall_url(sess, details.get('bill') or listed, row)
                try:
                    text = pdf_text(f.get(url))
                except Exception as e:  # noqa: BLE001
                    SKIPPED.append(f'{sname} {label} roll call {row["vote_rc_number"]}: PDF not read ({e})')
                    failed_links.add(url)
                    continue
                r = roll_for(sess, listed, details, row, text, members, people, url)
                if r:
                    rolls.append(r)
                    got += 1
        print(f'IN {sname}: {len(picked)} cannabis bills, {voted} with floor roll calls, {got} roll calls kept')
    for s in SKIPPED:
        print('IN skipped:', s)
    if NOT_READ:
        print('IN not read (time budget or failed list):', '; '.join(NOT_READ))
    rec = carry_forward(STATE, record(rolls, people, f.log), failed_bills, failed_links)
    return write(STATE, rec)


def record(rolls, people, log=None):
    return build_record(
        STATE, rolls, people,
        {'name': 'Indiana General Assembly (iga.in.gov): bill records, roll call PDFs and member lists',
         'url': BASE + '/', 'publisher': 'Indiana General Assembly',
         'note': 'Each bill record on iga.in.gov lists its floor roll calls with the recorded totals and links the roll '
                 'call PDF, which names each member by surname under Yea, Nay, Excused and Not Voting. Names are matched '
                 'to the session member list on iga.in.gov, which gives first name, district and party; a surname that '
                 'fits no member or more than one is kept as printed. The General Assembly API at api.iga.in.gov was '
                 'not used because it requires a key.',
         'retrieved_on': date.today().isoformat()},
        {'bill_match': 'Official short description on iga.in.gov names cannabis, marijuana, hemp, THC or CBD',
         'chambers': 'House and Senate floor roll calls (committee votesheets are not included)',
         'passage': 'Third reading, conference committee report, concurrence and veto override roll calls; amendment '
                    'and procedural roll calls are not passage votes.',
         'vote_codes': 'YEA -> Yea, NAY -> Nay, EXCUSED -> Excused, NOT VOTING -> Not voting (as printed on the roll call).',
         'skipped': SKIPPED, 'not_read': NOT_READ},
        log)


if __name__ == '__main__':
    sys.exit(run())

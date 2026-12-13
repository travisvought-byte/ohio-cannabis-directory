"""North Carolina cannabis roll calls from the General Assembly's own pages on ncleg.gov, with no key. Writes
data/state-votes/NC.json through pipeline.votes_common.build_record, so vote_pages.py builds the page. Owner direction,
December 12, 2026. Run in GitHub Actions: python -m pipeline.nc_votes

Pages read (robots.txt: crawl-delay 2, which the Fetcher honours):
- Every bill of a session with its short title, as an RSS feed:
  https://www.ncleg.gov/Legislation/Bills/ByKeyword/<session>/All/RSS
- Every floor roll call of a session and chamber, with its bill and motion:
  https://www.ncleg.gov/Legislation/Votes/RollCallVoteHistory/<session>/<H|S>
- One roll call with each member's vote, grouped by vote and party ("Ayes (Democrat): ..."):
  https://www.ncleg.gov/Legislation/Votes/RollCallVoteTranscript/<session>/<H|S>/<RCS#>
- A bill's own page (https://www.ncleg.gov/BillLookUp/<session>/<bill>), read only for bills with roll calls whose short
  title points at farm, agriculture, controlled-substance or compassionate-care law, to check the General Assembly's own
  subject keywords (for example MARIJUANA, HEMP & HEMP PRODUCTS, MEDICAL CANNABIS COMN.).

A session is named by the odd year that starts the biennium (2021 = 2021-2022 Session); extra sessions are 2017E1,
2017E2 and so on. A bill counts as a cannabis bill when its short title names cannabis, marijuana, hemp or THC (the
pattern shared by every puller), or, for the bills whose page was read, when its subject keywords do. Transcripts list
surnames (with an initial where two members share one) under a party heading, so party comes from that heading;
districts are not on these pages and are left blank. Committee votes in North Carolina are not recorded by member on
these pages, so only floor roll calls are listed."""
import argparse
import re
import sys
import time
from datetime import date
from html import unescape

from pipeline import votes_common as vc

BASE = 'https://www.ncleg.gov'
RSS = BASE + '/Legislation/Bills/ByKeyword/{session}/All/RSS'
INDEX = BASE + '/Legislation/Votes/RollCallVoteHistory/{session}/{ch}'
TRANSCRIPT = BASE + '/Legislation/Votes/RollCallVoteTranscript/{session}/{ch}/{rcs}'
BILL_PAGE = BASE + '/BillLookUp/{session}/{bill}'
DELAY = 2  # robots.txt crawl-delay
FIRST_YEAR = 2017
VOTE_GROUPS = {'ayes': 'Yea', 'noes': 'Nay', 'not voting': 'Not voting', 'excused absence': 'Absent', 'excused vote': 'Excused'}
PARTY = {'democrat': 'D', 'democratic': 'D', 'republican': 'R', 'libertarian': 'L', 'unaffiliated': 'U', 'independent': 'I'}
PASSAGE = re.compile(r'third reading|\bconcur|conference report|override', re.I)
NOT_PASSAGE = re.compile(r'amendment|not concur|non-?concur|motion \d+ to (table|refer|re-?refer|reconsider|adjourn|postpone)|'
                         r'\bto table\b|reconsider|re-?refer|sustain', re.I)
KEYWORD_HINT = re.compile(r'compassionate|farm act|agricultur|controlled subst|cannabi|marijuana|hemp|\bTHC\b|\bCBD\b', re.I)


def session_years(session):
    y = int(session[:4])
    return y, y + 1


def session_name(session):
    y, z = session_years(session)
    m = re.fullmatch(r'\d{4}E(\d+)', session)
    return f'{y}-{z} Session' + (f', Extra Session {m[1]}' if m else '')


def cell_text(html):
    return re.sub(r'\s+', ' ', unescape(re.sub(r'<[^>]+>', ' ', html or ''))).strip()


def parse_rss(xml, session=None):
    """Bills of a session: key ('S711') -> {'bill': 'SB 711', 'title': ..., 'link': ..., 'status': ...}. With a session,
    items whose link names another session are left out (a feed for a session that does not exist must not borrow one)."""
    out = {}
    for item in re.findall(r'<item>(.*?)</item>', xml, re.S):
        link = re.search(r'<link>\s*(.*?)\s*</link>', item, re.S)
        title = re.search(r'<title>\s*(.*?)\s*</title>', item, re.S)
        desc = re.search(r'<description>\s*(.*?)\s*</description>', item, re.S)
        if not link or not title:
            continue
        link = unescape(link[1]).strip()
        m = re.search(r'/BillLook[uU]p/([^/]+)/([A-Za-z]+\d+)', link)
        if not m or (session and m[1].upper() != session.upper()):
            continue
        t = unescape(title[1]).strip()
        num, _, short = t.partition(' - ')
        status = unescape(desc[1]).strip() if desc else None
        out[m[2].upper()] = {'bill': num.strip(), 'title': short.strip() or t, 'link': link,
                             'status': re.sub(r'^Last action:\s*', '', status or '') or None}
    return out


def parse_index(html, session=None):
    """Roll calls in a chamber's vote history: list of dicts with rcs, bill key, subject, date, result, printed tally.
    With a session, a bill link to another session leaves bill_key empty."""
    out = []
    for row in re.findall(r'<tr[^>]*>(.*?)</tr>', html, re.S | re.I):
        cells = re.findall(r'<td[^>]*>(.*?)</td>', row, re.S | re.I)
        if len(cells) < 13:
            continue
        rcs = cell_text(cells[0])
        if not rcs.isdigit():
            continue
        m = re.search(r'/BillLook[uU]p/([^/"]+)/([A-Za-z]+\d+)', cells[3])
        if m and session and m[1].upper() != session.upper():
            m = None
        nums = [cell_text(c) for c in cells[7:13]]
        out.append({'rcs': int(rcs), 'bill_key': m[2].upper() if m else None, 'doc': cell_text(cells[3]),
                    'subject': cell_text(cells[4]), 'when': cell_text(cells[5]), 'result': cell_text(cells[6]),
                    'tally': dict(zip(('aye', 'no', 'not_voting', 'excused_absence', 'excused_vote', 'total'),
                                      (int(n) if n.isdigit() else n for n in nums)))})
    return out


def mdy(text):
    m = re.search(r'(\d{1,2})/(\d{1,2})/(\d{4})', text or '')
    return f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}' if m else None


def field(html, label):
    m = re.search(r'<span class="fw-bold">\s*' + re.escape(label) + r'\s*:?\s*</span>(.*?)</div>', html, re.S | re.I)
    return cell_text(m[1]) if m else None


def parse_transcript(html):
    """One roll call: motion, outcome, time, printed totals and (vote_text, party, name) for every member."""
    votes = []
    for m in re.finditer(r'<span class="fw-bold">\s*([A-Za-z ]+?)\s*\(([^)]*)\)\s*</span>\s*</div>\s*<div class="col-12">(.*?)</div>',
                         html, re.S):
        group, party, names = m[1].strip().lower(), cell_text(m[2]), cell_text(m[3])
        vote = VOTE_GROUPS.get(group)
        if not vote:
            continue
        for name in (n.strip() for n in names.split(';')):
            if name:
                votes.append((vote, party, name))
    tally = {}
    for label, key in (('Total votes', 'total'), ('Ayes', 'yea'), ('Noes', 'nay'), ('Not Voting', 'not_voting'),
                       ('Excused Absence', 'excused_absence'), ('Excused Vote', 'excused_vote')):
        v = field(html, label)
        if v is not None and v.isdigit():
            tally[key] = int(v)
    bill = re.search(r'<a href="/BillLook[uU]p/[^/"]+/([A-Za-z]+\d+)">([^<]*)</a>\s*:\s*</span>(.*?)</div>', html, re.S)
    return {'motion': field(html, 'Vote'), 'outcome': field(html, 'Outcome'), 'time': field(html, 'Time'), 'tally': tally,
            'bill_key': bill[1].upper() if bill else None, 'bill_title': cell_text(bill[3]) if bill else None, 'votes': votes}


def keywords_of(html):
    """The General Assembly's subject keywords from a bill page."""
    m = re.search(r'>\s*Keywords:\s*</div>\s*<div[^>]*>(.*?)</div>', html, re.S | re.I)
    text = cell_text(m[1]) if m else ''
    if not text:
        t = vc.strip_tags(html)
        k = re.search(r'\nKeywords:\n(.*?)\n', t)
        text = k[1] if k else ''
    return [k.strip() for k in text.split(';') if k.strip()]


def passage_of(motion):
    m = motion or ''
    return bool(PASSAGE.search(m)) and not NOT_PASSAGE.search(m)


def person_key(chamber, name):
    return f'{chamber}-{vc.slug(name)}'


def last_name(name):
    return re.sub(r'^([A-Z][a-z]?\.\s*)+', '', name).strip() or name


def roll_from(session, ch, bill, row, tr, source):
    """A build_record roll call plus the people it names."""
    y, z = session_years(session)
    people, votes = {}, []
    for vote, party, name in tr['votes']:
        key = person_key(ch, name)
        votes.append((key, vote))
        people[key] = {'name': name, 'last_name': last_name(name), 'party': PARTY.get(party.lower(), party or None),
                       'party_name': party or None, 'district': None, 'role': vc.CHAMBER_ROLE[ch]}
    motion = tr['motion'] or row.get('subject')
    return {'session_name': session_name(session), 'year_start': y, 'year_end': z, 'bill': bill['bill'], 'title': bill['title'],
            'bill_link': bill['link'], 'status': bill.get('status'), 'date': mdy(tr['time']) or mdy(row.get('when')),
            'chamber': ch, 'committee': None, 'motion': motion, 'source': source, 'votes': votes,
            'passage': passage_of(motion), 'result': tr.get('outcome') or row.get('result'),
            'tally': tr['tally'] or row.get('tally'), 'seq': row['rcs']}, people


def sessions_to_try(today):
    last = today.year if today.year % 2 else today.year - 1
    out = []
    for y in range(last, FIRST_YEAR - 1, -2):
        out.append(str(y))
        out += [f'{y}E{n}' for n in range(1, 6)]
    return out


def run(minutes, only=None):
    f = vc.Fetcher(delay=DELAY)
    deadline = time.time() + minutes * 60
    rolls, people, matched_on = [], {}, {}
    for session in (only or sessions_to_try(date.today())):
        checked = set()
        if time.time() > deadline:
            print(f'NC: time budget reached before session {session}')
            break
        try:
            bills = parse_rss(f.text(RSS.format(session=session)), session)
        except Exception as e:  # noqa: BLE001  (an extra session that does not exist fails here; logged by the Fetcher)
            print(f'NC {session}: bill list not read ({e})')
            continue
        if not bills:
            continue
        cannabis = {k: b for k, b in bills.items() if vc.CANNABIS.search(b['title'])}
        for k in cannabis:
            matched_on[(session_name(session), cannabis[k]['bill'])] = 'title'
        for ch in 'HS':
            try:
                index = parse_index(f.text(INDEX.format(session=session, ch=ch)), session)
            except Exception as e:  # noqa: BLE001
                print(f'NC {session} {ch}: roll-call index not read ({e})')
                continue
            voted = {r['bill_key'] for r in index if r['bill_key'] in bills}
            for k in sorted(voted - set(cannabis) - checked):
                if not KEYWORD_HINT.search(bills[k]['title']) or time.time() > deadline:
                    continue
                checked.add(k)
                try:
                    kws = keywords_of(f.text(BILL_PAGE.format(session=session, bill=k)))
                except Exception as e:  # noqa: BLE001
                    print(f'NC {session} {k}: bill page not read ({e})')
                    continue
                hit = [kw for kw in kws if vc.CANNABIS.search(kw)]
                if hit:
                    cannabis[k] = dict(bills[k], keywords=kws)
                    matched_on[(session_name(session), bills[k]['bill'])] = 'keywords: ' + '; '.join(hit)
            for row in index:
                k = row['bill_key']
                if k not in cannabis:
                    continue
                if time.time() > deadline:
                    print(f'NC: time budget reached in {session} {ch}')
                    break
                url = TRANSCRIPT.format(session=session, ch=ch, rcs=row['rcs'])
                try:
                    tr = parse_transcript(f.text(url))
                except Exception as e:  # noqa: BLE001
                    print(f'NC {session} {ch} RCS {row["rcs"]}: transcript not read ({e})')
                    continue
                if not tr['votes']:
                    print(f'NC {session} {ch} RCS {row["rcs"]}: no member votes found on the transcript')
                    continue
                rc, ppl = roll_from(session, ch, cannabis[k], row, tr, url)
                rolls.append(rc)
                for key, p in ppl.items():
                    people.setdefault(key, p)
    return rolls, people, matched_on, f.log


def record(rolls, people, matched_on, log):
    rec = vc.build_record('NC', rolls, people, SOURCE, RULES, retrievals=log)
    for pid, p in rec['people'].items():
        extra = people.get(pid[len('NC-'):]) or {}
        if extra.get('party_name'):
            p['party_name'] = extra['party_name']
    for b in rec['bills']:
        b['matched_on'] = matched_on.get((b['session_name'], b['bill_number']), 'title')
    return rec


SOURCE = {'name': 'North Carolina General Assembly: bill lists, roll-call vote history and vote transcripts on ncleg.gov',
          'url': BASE + '/Legislation/Votes',
          'note': 'The General Assembly’s own session bill lists and roll-call transcripts; every roll call links to its transcript. '
                  'Transcripts name members by surname (with an initial where two share one) under a party heading, so party comes '
                  'from that heading. Districts are not on these pages. Committee votes are not recorded by member.'}
RULES = {'vote_codes': 'Transcript headings: Ayes = Yea, Noes = Nay, Not Voting = Not voting, Excused Absence = Absent, '
                       'Excused Vote (excused from voting) = Excused.',
         'passage': 'floor votes on third reading, concurrence, conference reports and veto overrides; second readings, '
                    'amendments and procedural motions are listed as other votes',
         'sessions': 'regular sessions are named by the odd year that starts the biennium; extra sessions as 2017E1, 2017E2 ...',
         'matching': 'short title matches the shared cannabis pattern, or the bill page’s subject keywords do (read only for bills '
                     'with roll calls whose short title names farm, agriculture, controlled-substance or compassionate-care law)'}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--minutes', type=float, default=45, help='stop fetching after this many minutes and write what was read')
    ap.add_argument('--session', action='append', help='only these sessions (e.g. 2021, 2017E2)')
    a = ap.parse_args(argv)
    rolls, people, matched_on, log = run(a.minutes, a.session)
    rec = record(rolls, people, matched_on, log)
    return vc.write('NC', rec)


if __name__ == '__main__':
    sys.exit(main())

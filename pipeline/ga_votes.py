"""Georgia cannabis roll calls from the Georgia General Assembly's own public web services, with no key or account.
Writes data/state-votes/GA.json through pipeline.votes_common.build_record, so vote_pages.py builds the page.
Owner direction, December 12, 2026. Run in GitHub Actions: python -m pipeline.ga_votes

Source: webservices.legis.ga.gov, the SOAP 1.1 services the General Assembly publishes for its own site (WSDLs at
http://webservices.legis.ga.gov/GGAServices/<Votes|Legislation|Session|Members>/Service.svc?wsdl, read December 21,
2026). They answer only over plain http (https on that host timed out on December 21, 2026); they need no key, account
or terms. http://webservices.legis.ga.gov/robots.txt answers 404 (no rules); the Fetcher checks it on every run.
Every request is a SOAP POST (Content-Type text/xml; charset=utf-8, with the operation's SOAPAction). Calls made:
- Session/Service.svc GetSessions: every session with its id ("2023-2024 Regular Session", id 1031; special sessions
  such as "2023 Special Session"). Sessions ending in 2017 or later are read, newest first.
- Members/Service.svc GetMembersBySession(SessionId): each member of that session with id, first and last name,
  chamber, district number and party as the Assembly prints them.
- Legislation/Service.svc GetLegislationForSession(SessionId): every bill and resolution of the session with its id,
  number ("HB 1322") and official caption ("Georgia Hemp Farming Act; regulate consumable hemp products").
- Legislation/Service.svc GetLegislationSearchResultsPaged(Keywords, Session): the Assembly's own keyword search, run
  for marijuana, cannabis, hemp, THC, cannabidiol and CBD (100 a page). It finds bills whose caption does not name the
  subject ("Georgia's Hope Act; enact", the 2019 low THC oil law). Its hits are leads only.
- Legislation/Service.svc GetLegislationDetail(LegislationId): the bill's caption, official title ("A BILL to be
  entitled an Act ... low THC oil ..."), current status, latest version and its list of floor votes (vote id, chamber,
  motion caption such as "PASSAGE BY SUBSTITUTE", date and printed totals). A bill counts when its caption or its
  official title names cannabis, marijuana, hemp, THC or CBD (votes_common.CANNABIS).
- Votes/Service.svc GetVote(VoteId): the roll call itself: chamber, date and time, motion, the item(s) voted on, the
  printed totals (Yeas, Nays, Not Voting, Excused) and every member by id and printed name ("ALBERS, 56TH") with how
  that member voted (Yea, Nay, Excused, NotVoting).

A roll call is kept only when the members listed under each vote add up to the totals printed on that roll call and
the bill is among the items it says were voted on; a member marked "Unknown" or any count that does not add up skips
the roll call, which is logged (SKIPPED). Party and district come from the Members service (the Assembly's own record);
a member missing from the session's member list keeps the printed name and district and a blank party. The bill link
is the bill's latest version as the Legislation service links it (www.legis.ga.gov/api/legislation/document/...); the
site's own bill pages could not be checked (www.legis.ga.gov timed out from GitHub Actions on December 21, 2026), so no
page address is built. Each roll call cites the GetVote call it was read from (the services have no per-vote page). Committee votes are not published by these services.
About 10 sessions: per session one member list, one bill list, 6-10 search pages, one detail per caption match or
search lead (30-60) and one call per roll call: roughly 700-900 requests, 1.5 seconds apart, about 20-25 minutes.
Not used: www.legis.ga.gov's own app API (it needs a token the app generates) and https on the services host (it does
not answer)."""
import re
import time
import xml.etree.ElementTree as ET
from datetime import date

from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, carry_forward, write

STATE = 'GA'
HOST = 'http://webservices.legis.ga.gov'
SVC = {'Session': HOST + '/Session/Service.svc', 'Members': HOST + '/Members/Service.svc',
       'Legislation': HOST + '/Legislation/Service.svc', 'Votes': HOST + '/Votes/Service.svc'}
WSDL = HOST + '/GGAServices/{}/Service.svc?wsdl'
ACTION = {  # the SOAPAction each operation's binding names in its WSDL
    'GetSessions': 'GetSessions',
    'GetMembersBySession': 'http://www.legis.ga.gov/2009/01/01/services/MemberFinder/GetMembersBySession',
    'GetLegislationForSession': 'http://www.legis.ga.gov/2009/01/01/services/LegislationSearch/GetLegislationForSession',
    'GetLegislationDetail': 'http://www.legis.ga.gov/2009/01/01/services/LegislationSearch/GetLegislationDetail',
    'GetLegislationSearchResultsPaged':
        'http://www.legis.ga.gov/2009/01/01/services/LegislationSearch/GetLegislationSearchResultsPaged',
    'GetVote': 'http://www.legis.ga.gov/2009/01/01/services/VoteFinder/GetVote'}
SERVICE_OF = {'GetSessions': 'Session', 'GetMembersBySession': 'Members', 'GetLegislationForSession': 'Legislation',
              'GetLegislationDetail': 'Legislation', 'GetLegislationSearchResultsPaged': 'Legislation', 'GetVote': 'Votes'}
SNS = 'http://www.legis.ga.gov/2009/01/01/services/'
D = '{http://www.legis.ga.gov/2009/01/01/data/}'
XSI_NIL = '{http://www.w3.org/2001/XMLSchema-instance}nil'
VOTE_TEXT = {'Yea': 'Yea', 'Nay': 'Nay', 'Excused': 'Excused', 'NotVoting': 'Not voting'}
TOTAL_KEY = {'Yea': 'Yeas', 'Nay': 'Nays', 'Excused': 'Excused', 'NotVoting': 'NotVoting'}
PARTY = {'democrat': 'D', 'republican': 'R', 'independent': 'I'}
SKIPPED = []
NOT_READ = []
BUDGET = 100 * 60  # seconds; the pull job stops at 120 minutes, so the newest sessions are read first


KEYWORDS = ('marijuana', 'cannabis', 'hemp', 'THC', 'cannabidiol', 'CBD')  # the Assembly's own search, for bills whose
PAGE = 100                                                               # caption does not name it (e.g. "Georgia's Hope Act")


def envelope(op, **params):
    inner = ''.join(f'<{k}>{v}</{k}>' for k, v in params.items())
    if op == 'GetLegislationSearchResultsPaged':  # Constraints holds data-namespace elements
        inner = (f'<Constraints xmlns:d="{D[1:-1]}"><d:Keywords>{params["Keywords"]}</d:Keywords>'
                 f'<d:Session><d:Id>{params["SessionId"]}</d:Id></d:Session></Constraints>'
                 f'<PageSize>{params["PageSize"]}</PageSize><StartIndex>{params["StartIndex"]}</StartIndex>')
    return (f'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><{op} xmlns="{SNS}">{inner}'
            f'</{op}></s:Body></s:Envelope>').encode('utf-8')


def call(f, op, **params):
    """One SOAP call through the Fetcher; returns the raw response bytes."""
    return f.get(SVC[SERVICE_OF[op]], data=envelope(op, **params), method='POST',
                 headers={'Content-Type': 'text/xml; charset=utf-8', 'SOAPAction': ACTION[op]})


def cite(op, **params):
    """The service call a record was read from, as a citation (the services have no per-record web page)."""
    return f'{SVC[SERVICE_OF[op]]} ({op}, ' + ', '.join(f'{k} {v}' for k, v in params.items()) + ')'


def result(raw, op):
    root = ET.fromstring(raw)
    node = root.find(f'.//{{{SNS}}}{op}Result')
    if node is None:
        raise ValueError(f'{op}: no {op}Result in the response')
    return node


def tx(node, path):
    if node is None:
        return None
    el = node.find(path)
    if el is None or el.get(XSI_NIL) == 'true':
        return None
    t = (el.text or '').strip()
    return t or None


def years_of(desc):
    m = re.match(r'\s*(\d{4})(?:\s*-\s*(\d{4}))?', desc or '')
    if not m:
        return None, None
    return int(m[1]), int(m[2] or m[1])


def sessions(raw):
    """[(session id, description, year_start, year_end)] from 2017 on, newest first."""
    out = []
    for s in result(raw, 'GetSessions').findall(f'{D}Session'):
        sid, desc = int(tx(s, f'{D}Id')), tx(s, f'{D}Description')
        y1, y2 = years_of(desc)
        if y1 and y2 >= FROM_YEAR:
            out.append((sid, desc, y1, y2))
    return sorted(out, key=lambda x: (x[3], x[2], x[0]), reverse=True)


def members(raw):
    """{member id: {'name', 'last_name', 'party', 'district', 'role'}} from GetMembersBySession."""
    out = {}
    for m in result(raw, 'GetMembersBySession').findall(f'{D}MemberListing'):
        mid = tx(m, f'{D}Id')
        if not mid:
            continue
        name = m.find(f'{D}Name')
        first, last = tx(name, f'{D}First'), tx(name, f'{D}Last')
        suffix = tx(name, f'{D}Suffix')
        full = ' '.join(x for x in (first, last) if x) + (f', {suffix}' if suffix else '')
        dist = m.find(f'{D}District')
        kind = tx(dist, f'{D}Type')
        party = tx(m, f'{D}Party')
        out[int(mid)] = {'name': full or None, 'last_name': last, 'party': PARTY.get((party or '').lower(), party),
                         'district': tx(dist, f'{D}Number'), 'role': {'House': 'Rep', 'Senate': 'Sen'}.get(kind),
                         'chamber': (kind or '')[:1] or None}
    return out


def bill_index(raw):
    """[(legislation id, 'HB 1322', caption)] from GetLegislationForSession."""
    out = []
    for x in result(raw, 'GetLegislationForSession').findall(f'{D}LegislationIndex'):
        cap = re.sub(r'\s+', ' ', tx(x, f'{D}Caption') or '').strip()
        out.append((int(tx(x, f'{D}Id')), re.sub(r'\s+', ' ', tx(x, f'{D}Description') or '').strip(), cap))
    return out


def search_page(raw):
    """([(legislation id, 'HB 324', caption)], total) from one GetLegislationSearchResultsPaged page."""
    r = result(raw, 'GetLegislationSearchResultsPaged')
    out = []
    for x in r.findall(f'{D}Page/{D}LegislationSearchResult'):
        num = f"{tx(x, f'{D}DocumentType')} {tx(x, f'{D}Number')}{tx(x, f'{D}Suffix') or ''}"
        out.append((int(tx(x, f'{D}Id')), num, re.sub(r'\s+', ' ', tx(x, f'{D}Caption') or '').strip()))
    return out, int(tx(r, f'{D}Total') or 0)


def keyword_hits(f, sid, label):
    """Bills the Assembly's own search finds for each cannabis keyword in one session: {id: (number, caption)}.
    These are leads only; a bill counts when its caption or official title matches CANNABIS."""
    hits = {}
    for kw in KEYWORDS:
        start = 0
        while True:
            try:
                rows, total = search_page(call(f, 'GetLegislationSearchResultsPaged', Keywords=kw, SessionId=sid,
                                               PageSize=PAGE, StartIndex=start))
            except Exception as e:  # noqa: BLE001
                print(f'GA {label}: search "{kw}" failed at {start} ({e}); caption matches still read')
                break
            for lid, num, cap in rows:
                hits.setdefault(lid, (num, cap))
            start += PAGE
            if not rows or start >= total:
                break
    return hits


def detail(raw):
    """Caption, status and floor vote listings of a bill from GetLegislationDetail."""
    r = result(raw, 'GetLegislationDetail')
    st = r.find(f'{D}Status')
    status = tx(st, f'{D}Description')
    sdate = (tx(st, f'{D}Date') or '')[:10] or None
    votes = []
    for v in r.findall(f'{D}Votes/{D}VoteListing'):
        votes.append({'vote_id': int(tx(v, f'{D}VoteId')), 'branch': tx(v, f'{D}Branch'), 'caption': tx(v, f'{D}Caption'),
                      'date': (tx(v, f'{D}Date') or '')[:10], 'number': tx(v, f'{D}Number'),
                      'tally': {k: int(tx(v, f'{D}{k}') or 0) for k in ('Yeas', 'Nays', 'NotVoting', 'Excused')}})
    doc = tx(r, f'{D}LatestVersion/{D}Url')
    return {'id': int(tx(r, f'{D}Id')), 'bill': f"{tx(r, f'{D}DocumentType')} {tx(r, f'{D}Number')}{tx(r, f'{D}Suffix') or ''}",
            'caption': re.sub(r'\s+', ' ', tx(r, f'{D}Caption') or '').strip(), 'status': status, 'status_date': sdate,
            'summary': tx(r, f'{D}Summary'), 'latest_version': doc, 'votes': votes}


def vote(raw):
    """One roll call from GetVote: chamber, date, time, motion, items voted on, printed totals and member votes."""
    r = result(raw, 'GetVote')
    items = [int(tx(i, f'{D}LegislationId')) for i in r.findall(f'{D}Legislation/{D}ItemVotedOn') if tx(i, f'{D}LegislationId')]
    mv = []
    for m in r.findall(f'{D}Votes/{D}MemberVote'):
        mem = m.find(f'{D}Member')
        mid = tx(mem, f'{D}Id')
        mv.append((int(mid) if mid else None, tx(mem, f'{D}Name'), tx(m, f'{D}MemberVoted')))
    return {'vote_id': int(tx(r, f'{D}VoteId')), 'branch': tx(r, f'{D}Branch'), 'caption': tx(r, f'{D}Caption'),
            'date': (tx(r, f'{D}Date') or '')[:10], 'time': tx(r, f'{D}Time'), 'description': tx(r, f'{D}Description'),
            'number': tx(r, f'{D}Number'), 'tag': tx(r, f'{D}Tag'), 'items': items,
            'tally': {k: int(tx(r, f'{D}{k}') or 0) for k in ('Yeas', 'Nays', 'NotVoting', 'Excused')}, 'members': mv}


NOT_PASS = re.compile(r'(?i)reconsider|\btable\b|previous question|recommit|disagree|recede|\binsist|roll call|attendance|'
                      r'adjourn|calendar|\bamend(ment)?\s*#|adoption of (the )?(floor )?amend|by the sen(ator)? from')
PASS = re.compile(r'(?i)\bpassage\b|^\s*adopt(ion)?\b|\bagree to\b|override|conference')


def is_passage(caption):
    """Passage of the bill or resolution, the other chamber's version agreed to, a veto override or a conference report;
    not amendments, procedural motions or attendance. "ADOPTION OF CONSTITUTIONAL AMENDMENT" is a resolution's passage."""
    c = caption or ''
    if re.search(r'(?i)constitutional amendment', c) and not re.search(r'(?i)reconsider|table|previous question', c):
        return True
    return bool(PASS.search(c)) and not NOT_PASS.search(c)


def printed_district(name):
    m = re.search(r',\s*(\d+)(?:ST|ND|RD|TH)\s*$', name or '', re.I)
    return m[1] if m else None


def roll(sess, bill, v, roster, people):
    """A build_record roll call from one GetVote result, or None (logged in SKIPPED) when it does not add up."""
    sid, sname, y1, y2 = sess
    ch = {'House': 'H', 'Senate': 'S'}.get(v['branch'])
    label = f"{sname} {bill['bill']} {v['description'] or v['vote_id']}"
    if not ch:
        SKIPPED.append(f'{label}: chamber not given ({v["branch"]})')
        return None
    if bill['id'] not in v['items']:
        SKIPPED.append(f'{label}: the roll call does not list this bill among the items voted on ({v["items"]})')
        return None
    unknown = [n for _, n, how in v['members'] if how not in VOTE_TEXT]
    if unknown:
        SKIPPED.append(f'{label}: {len(unknown)} member(s) with no recorded vote ({", ".join(map(str, unknown[:5]))})')
        return None
    counts = {k: sum(1 for *_, how in v['members'] if how == k) for k in VOTE_TEXT}
    bad = [f'{TOTAL_KEY[k]} printed {v["tally"][TOTAL_KEY[k]]}, names {counts[k]}' for k in VOTE_TEXT
           if counts[k] != v['tally'][TOTAL_KEY[k]]]
    if bad:
        SKIPPED.append(f'{label}: ' + '; '.join(bad))
        return None
    votes = []
    for mid, printed, how in v['members']:
        if mid is None:
            SKIPPED.append(f'{label}: a member without an id ({printed})')
            return None
        pk = f'{ch}{y1}-{mid}'
        if pk not in people:
            m = roster.get(mid) or {}
            last = m.get('last_name') or (printed or '').split(',')[0].strip().title() or None
            people[pk] = {'name': m.get('name') or printed, 'last_name': last, 'party': m.get('party'),
                          'district': m.get('district') or printed_district(printed),
                          'role': m.get('role') or ('Rep' if ch == 'H' else 'Sen'), 'printed_name': printed,
                          'member_id': mid}
        votes.append((pk, VOTE_TEXT[how]))
    motion = v['caption'] or ''
    num = f"{v['branch']} Vote #{v['number']}" if v['number'] else v['description']
    return {'session_name': sname, 'year_start': y1, 'year_end': y2, 'bill': bill['bill'], 'title': bill['caption'],
            'bill_link': bill.get('latest_version'),
            'status': f"{bill['status']} ({bill['status_date']})" if bill['status'] and bill['status_date'] else bill['status'],
            'date': v['date'], 'chamber': ch, 'committee': None,
            'motion': f"{motion.strip()} ({num}{', ' + v['time'] if v['time'] else ''})",
            'source': cite('GetVote', VoteId=v['vote_id']), 'votes': votes, 'passage': is_passage(motion),
            'tally': {'yea': v['tally']['Yeas'], 'nay': v['tally']['Nays'], 'not_voting': v['tally']['NotVoting'],
                      'excused': v['tally']['Excused']},
            'seq': v['vote_id']}


def run(today=None):
    f = Fetcher(delay=1.5, timeout=180)
    rolls, people, t0 = [], {}, time.monotonic()
    failed_bills = set()
    try:
        sess_list = sessions(call(f, 'GetSessions'))
    except Exception as e:  # noqa: BLE001
        print(f'GA: session list failed ({e}); nothing read')
        return write(STATE, record([], {}, f.log))  # writes nothing, so the last published file stays
    for sess in sess_list:
        sid, sname = sess[0], sess[1]
        if time.monotonic() - t0 > BUDGET:
            NOT_READ.append(sname)
            print(f'GA {sname}: not read this run (time budget)')
            continue
        try:
            index = bill_index(call(f, 'GetLegislationForSession', SessionId=sid))
        except Exception as e:  # noqa: BLE001
            print(f'GA {sname}: bill list failed ({e})')
            NOT_READ.append(sname)
            continue
        try:
            roster = members(call(f, 'GetMembersBySession', SessionId=sid))
        except Exception as e:  # noqa: BLE001
            print(f'GA {sname}: member list failed ({e}); names kept as printed, party blank')
            roster = {}
        seen, picked = set(), []
        for lid, num, cap in index:  # keep each bill once
            if lid not in seen and CANNABIS.search(cap):
                seen.add(lid)
                picked.append((lid, num, cap))
        by_caption = len(picked)
        for lid, (num, cap) in keyword_hits(f, sid, sname).items():
            if lid not in seen:
                seen.add(lid)
                picked.append((lid, num, cap))
        got = with_votes = kept = 0
        for lid, num, cap in picked:
            try:
                b = detail(call(f, 'GetLegislationDetail', LegislationId=lid))
            except Exception as e:  # noqa: BLE001
                print(f'GA {sname} {num}: bill detail failed ({e})')
                failed_bills.add(f'{STATE}|{sname}|{num}')
                continue
            if not (CANNABIS.search(b['caption']) or CANNABIS.search(b['summary'] or '')):
                continue  # a search lead whose caption and official title do not name cannabis
            kept += 1
            b['matched_on'] = 'caption' if CANNABIS.search(b['caption']) else 'official title'
            with_votes += bool(b['votes'])
            for listing in b['votes']:
                try:
                    v = vote(call(f, 'GetVote', VoteId=listing['vote_id']))
                except Exception as e:  # noqa: BLE001
                    print(f'GA {sname} {b["bill"]} vote {listing["vote_id"]}: failed ({e})')
                    failed_bills.add(f'{STATE}|{sname}|{b["bill"]}')
                    continue
                if v['tally'] != listing['tally']:
                    SKIPPED.append(f'{sname} {b["bill"]} vote {listing["vote_id"]}: totals differ between the bill '
                                   f'record {listing["tally"]} and the roll call {v["tally"]}')
                    continue
                rc = roll(sess, b, v, roster, people)
                if rc:
                    rolls.append(rc)
                    got += 1
        print(f'GA {sname}: {len(index)} index rows, {by_caption} cannabis by caption, {len(picked) - by_caption} more '
              f'search leads, {kept} cannabis bills (caption or official title), {with_votes} with floor votes, '
              f'{got} roll calls', flush=True)
    for x in SKIPPED:
        print('GA skipped:', x)
    return write(STATE, carry_forward(STATE, record(rolls, people, f.log), failed_bills))


def record(rolls, people, log=None):
    return build_record(
        STATE, rolls, people,
        {'name': 'Georgia General Assembly: public web services for sessions, members, legislation and votes '
                 '(webservices.legis.ga.gov)',
         'url': WSDL.format('Votes'), 'publisher': 'Georgia General Assembly',
         'note': 'Floor roll calls as the General Assembly publishes them in its Votes service (GetVote), matched to each '
                 'cannabis bill through the Legislation service. Party and district are from the Members service. '
                 'The services answer over plain http only.',
         'retrieved_on': date.today().isoformat()},
        {'bill_match': 'the caption or the official title ("A BILL to be entitled an Act ...") names cannabis, marijuana, '
                       'hemp, THC or CBD; bills are found by caption in the session list and through the Assembly\'s '
                       'own keyword search (marijuana, cannabis, hemp, THC, cannabidiol, CBD)',
         'chambers': 'House and Senate floor votes', 'skipped': SKIPPED, 'sessions_not_read': NOT_READ,
         'party': 'Democrat = D, Republican = R, Independent = I, as the Members service prints them.'},
        log)


if __name__ == '__main__':
    raise SystemExit(run())

"""South Dakota cannabis roll calls from the Legislature's own JSON API (sdlegislature.gov/api), which needs no key.
Writes data/state-votes/SD.json through pipeline.votes_common. Owner direction, December 12, 2026.
Run in GitHub Actions (.github/workflows/state-votes.yml): python -m pipeline.sd_votes

Calls, all on the Legislative Research Council's public API (robots.txt allows /api):
- /api/Sessions: every regular and special session, with its year and whether it is special.
- /api/Bills/Session/<SessionId>: every bill of a session with its title, used to pick the cannabis bills.
- /api/SessionMembers/Session/<SessionId>: the session's members, with party, district and chamber.
- /api/Bills/ActionLog/<BillId>: a bill's actions; an action that was voted on carries Vote.VoteId and the body
  (a full chamber, a standing committee or a conference committee) that voted.
- /api/Votes/<VoteId>: one roll call, with each member's vote (RollCalls[].Vote1) and the printed totals.

Committee roll calls are included. A floor vote counts as a passage vote when the full chamber voted on a motion such
as "Do Pass", "Do Pass as amended" or a concurrence (votes_common.is_passage on the action's description)."""
import json
import re
import sys
from datetime import date

from pipeline import votes_common as vc

BASE = 'https://sdlegislature.gov/api/'
BILL_PAGE = 'https://sdlegislature.gov/Session/Bill/{}'
VOTE_CODES = {'yea': 'Yea', 'aye': 'Yea', 'nay': 'Nay', 'excused': 'Excused', 'absent': 'Absent', 'present': 'Present',
              'not voting': 'Not voting', 'notvoting': 'Not voting', 'abstain': 'Abstain'}
PARTY = {'Republican': 'R', 'Democratic': 'D', 'Democrat': 'D', 'Independent': 'I', 'Libertarian': 'L'}
UNMAPPED = set()


def session_year(s):
    m = re.match(r'(\d{4})', str(s.get('Year') or s.get('YearString') or ''))
    return int(m[1]) if m else None


def session_name(s):
    year = session_year(s)
    if s.get('SpecialSession'):
        return s.get('YearString') or f'{year} Special Session'
    return f'{year} Regular Session'


def pick_sessions(sessions, today=None):
    today = (today or date.today()).isoformat()
    out = []
    for s in sessions:
        y = session_year(s)
        if y is None or y < vc.FROM_YEAR or (s.get('StartDate') or '')[:10] > today:
            continue
        out.append(s)
    return sorted(out, key=lambda s: (session_year(s), s.get('SessionId') or 0), reverse=True)


def cannabis_bills(bills):
    return [b for b in bills if vc.CANNABIS.search(b.get('Title') or '')]


def bill_number(b):
    return f"{b.get('BillType') or ''} {b.get('BillNumber') or b.get('BillNumberOnly') or ''}".strip()


def display_name(m):
    name = m.get('Name') or ''
    if ',' in name:
        last, first = name.split(',', 1)
        return f'{first.strip()} {last.strip()}'.strip()
    return name or ' '.join(x for x in (m.get('FirstName'), m.get('LastName')) if x) or None


def member_index(members):
    """SessionMemberId -> (person key, person dict). PersonId is the same person across sessions."""
    out = {}
    for m in members:
        key = f"p{m['PersonId']}" if m.get('PersonId') else f"sm{m.get('SessionMemberId')}"
        ch = m.get('MemberType')
        dist = m.get('District')
        out[m.get('SessionMemberId')] = (key, {
            'name': display_name(m), 'last_name': m.get('LastName'), 'first_name': m.get('FirstName'),
            'party': PARTY.get(m.get('PartyName'), m.get('Politics') or m.get('PartyName')), 'party_name': m.get('PartyName'),
            'district': f"{'House' if ch == 'H' else 'Senate'} District {dist}" if dist and ch in ('H', 'S') else dist,
            'role': {'H': 'Rep', 'S': 'Sen'}.get(ch, m.get('MemberTypeLong')), 'person_id': m.get('PersonId'),
            'member_id': m.get('MemberId'), 'session_member_id': m.get('SessionMemberId'), 'unique_name': m.get('UniqueName'),
            'occupation': m.get('Occupation')})
    return out


def vote_text(code):
    t = VOTE_CODES.get(re.sub(r'\s+', ' ', (code or '').strip().lower()))
    if t is None:
        UNMAPPED.add(code)
        return 'Not voting'
    return t


def voted_actions(actions):
    return [a for a in actions or [] if (a.get('Vote') or {}).get('VoteId')]


def roll_from_vote(vote, action, bill, sess, members, people, source):
    """One roll call dict for build_record from an action (ActionLog) and its vote (/api/Votes/<id>)."""
    ac = action.get('ActionCommittee') or {}
    conf = action.get('ConferenceCommittee') or {}
    full_body = bool(ac.get('FullBody')) and not conf
    committee = None if full_body else (conf.get('FullName') or conf.get('Name') or ac.get('FullName') or ac.get('Name') or 'Committee')
    body = (ac.get('Body') or conf.get('Body') or '').upper()
    chamber = body if body in ('H', 'S') else ''
    motion = action.get('Description') or action.get('StatusText') or ''
    votes = []
    for rc in vote.get('RollCalls') or []:
        smid = rc.get('SessionMemberId')
        if smid in members:
            key, person = members[smid]
        else:
            key = f'sm{smid}' if smid else f"{chamber or 'X'}-{vc.slug(rc.get('LastName'))}"
            person = {'name': ' '.join(x for x in (rc.get('FirstName'), rc.get('LastName')) if x) or None,
                      'last_name': rc.get('LastName'), 'first_name': rc.get('FirstName'), 'party': None, 'district': None,
                      'role': vc.CHAMBER_ROLE.get(chamber), 'session_member_id': smid}
        people.setdefault(key, person)
        votes.append((key, vote_text(rc.get('Vote1'))))
    result = (action.get('Result') or '').upper()
    tally = {k.lower(): vote.get(k) for k in ('Yeas', 'Nays', 'Excused', 'Absent', 'Present', 'NotVoting') if vote.get(k) is not None}
    return {
        'session_name': session_name(sess), 'year_start': session_year(sess), 'year_end': session_year(sess),
        'bill': bill_number(bill), 'title': bill.get('Title') or '', 'bill_link': BILL_PAGE.format(bill['BillId']),
        'date': (action.get('ActionDate') or '')[:10], 'chamber': chamber, 'committee': committee, 'motion': motion,
        'source': source, 'votes': votes, 'passage': full_body and vc.is_passage(motion),
        'passed': {'P': True, 'F': False}.get(result), 'result': action.get('StatusText'), 'tally': tally,
        'seq': vote.get('VoteId')}


def run():
    f = vc.Fetcher(delay=1.0)
    rolls, people = [], {}
    try:
        sessions = json.loads(f.get(BASE + 'Sessions'))
    except Exception as e:  # noqa: BLE001
        print(f'SD: session list failed: {e}')
        return vc.write('SD', vc.build_record('SD', [], {}, {}, {}, f.log))
    for sess in pick_sessions(sessions):
        sid = sess['SessionId']
        try:
            bills = json.loads(f.get(f'{BASE}Bills/Session/{sid}'))
        except Exception as e:  # noqa: BLE001
            print(f'SD session {sid}: bill list failed: {e}')
            continue
        picked = cannabis_bills(bills)
        print(f'SD {session_name(sess)}: {len(bills)} bills, {len(picked)} cannabis')
        if not picked:
            continue
        try:
            members = member_index(json.loads(f.get(f'{BASE}SessionMembers/Session/{sid}')))
        except Exception as e:  # noqa: BLE001
            print(f'SD session {sid}: members failed: {e}')
            members = {}
        for bill in picked:
            try:
                actions = json.loads(f.get(f"{BASE}Bills/ActionLog/{bill['BillId']}"))
            except Exception as e:  # noqa: BLE001
                print(f'SD {bill_number(bill)}: action log failed: {e}')
                continue
            for a in voted_actions(actions):
                url = f"{BASE}Votes/{a['Vote']['VoteId']}"
                try:
                    vote = json.loads(f.get(url))
                except Exception as e:  # noqa: BLE001
                    print(f'SD {bill_number(bill)}: vote {url} failed: {e}')
                    continue
                rc = roll_from_vote(vote, a, bill, sess, members, people, url)
                if rc['votes']:
                    rolls.append(rc)
    rec = record(rolls, people, f.log)
    return vc.write('SD', rec)


def record(rolls, people, log=None):
    rec = vc.build_record(
        'SD', rolls, people,
        {'name': 'South Dakota Legislature: Legislative Research Council public API', 'url': 'https://sdlegislature.gov/',
         'note': 'The Legislature’s own JSON API: bills and titles per session, each bill’s action log, every floor and '
                 'committee roll call with each member’s vote, and the session’s members with party and district. Each '
                 'roll call links to the API record it was read from; bills link to their page on sdlegislature.gov.'},
        {'vote_codes': 'RollCalls[].Vote1 as printed: Yea, Nay, Excused, Absent, Present; "Not Voting" becomes Not voting.'
                       + (f' Unrecognised codes recorded as Not voting: {sorted(map(str, UNMAPPED))}.' if UNMAPPED else ''),
         'passage': 'Full-chamber votes on Do Pass, Do Pass as amended, concurrence, conference reports and veto overrides '
                    '(not amendments, deferrals or reconsiderations). Committee votes are never passage votes.'},
        log)
    keep_extra(rec, 'SD', people)
    return rec


def keep_extra(rec, state, people):
    """build_record keeps the common fields; add the rest the source gave (member ids, first name...)."""
    for key, p in people.items():
        out = rec['people'].get(f'{state}-{key}')
        if out:
            for k, v in p.items():
                if v is not None and k not in out:
                    out[k] = v


if __name__ == '__main__':
    sys.exit(run())

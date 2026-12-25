"""RETIRED Dec 25, 2026: malegislature.gov robots.txt disallows /api/ (seen Dec 16, 2026), so this reader is no
longer run (the state now comes from LegiScan, pipeline/legiscan_votes.py). Kept for its tests and history.

Massachusetts cannabis roll calls from the General Court's own open API (malegislature.gov/api), with no key. Writes
data/state-votes/MA.json through pipeline.votes_common. Owner direction, December 12, 2026. Run in GitHub Actions.

Source: https://malegislature.gov/api (swagger at /api/swagger/v1/swagger.json; robots.txt allows all).
- Bill list: /api/GeneralCourts/<court>/Documents, every document of a General Court with its title. A bill is a cannabis
  bill when its title matches votes_common.CANNABIS.
- Bill: /api/GeneralCourts/<court>/Documents/<bill> gives the bill's roll calls (branch and number) and its committee
  recommendations with each committee vote (date, question, members favorable, adverse, reserving their right, no vote).
- Bill history: /api/GeneralCourts/<court>/Documents/<bill>/DocumentHistoryActions gives each action with its date; a
  Senate roll call is cited in the action text as "-see Roll Call #145 (Yeas 39 to Nays 0)".
- Roll call: /api/GeneralCourts/<court>/Branches/<branch>/RollCalls/<n> lists the members (by member code) voting yea,
  nay and absent. It carries no date, motion or bill, so a roll call is kept only when a cannabis bill's history cites it,
  which gives its date and motion; one that no history cites is logged and left out.
- Members: /api/GeneralCourts/<court>/LegislativeMembers/<code> gives name, branch, party and district.

The API serves the Senate's roll calls. It does not serve the House's (the House roll-call list returns an error), so
this record holds Senate floor votes and committee votes only."""
from urllib.parse import quote
import argparse
import json
import re
import sys
from datetime import date

from pipeline import votes_common as vc

API = 'https://malegislature.gov/api'
FIRST_COURT, FIRST_YEAR = 190, 2017  # the 190th General Court sat in 2017-2018
CITE = re.compile(r'(?i)(?:roll\s*call\s*#?\s*|yea and nay\s*(?:no\.?)?\s*#?\s*)(\d+)')
PASSES = re.compile(r'(?i)passed to be (engrossed|enacted)|\bconcur|conference (committee )?report|committee of conference|'
                    r'veto|notwithstanding|adopted? (in concurrence|the report)')
TALLY = re.compile(r'(?i)yeas?\s*(\d+)\s*(?:to|-)\s*nays?\s*(\d+)')
ROLL_VOTES = (('Yeas', 'Yea'), ('Nays', 'Nay'), ('Absent', 'Absent'))
COMMITTEE_VOTES = (('Favorable', 'Yea'), ('Adverse', 'Nay'), ('ReserveRight', 'Abstain'), ('NoVoteRecorded', 'Not voting'))
VOTE_CODES = ('Senate roll calls: the API’s Yeas = Yea, Nays = Nay, Absent = Absent. Committee votes: Favorable = Yea, '
              'Adverse = Nay, Reserve right (the member reserved the right to dissent) = Abstain, No vote recorded = Not voting.')
PASSAGE_RULE = ('A roll call counts as a passage vote when the history action that cites it records passing the bill '
                '(passed to be engrossed or enacted, concurrence, acceptance of a conference report, or a veto override); '
                'amendment and procedural votes and committee votes do not.')


def court_years(court):
    start = FIRST_YEAR + (court - FIRST_COURT) * 2
    return start, start + 1


def court_of(year):
    return FIRST_COURT + (year - FIRST_YEAR) // 2


def session_name(court):
    a, b = court_years(court)
    return f'{ordinal(court)} General Court ({a}-{b})'


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def bill_link(court, bill):
    return f'https://malegislature.gov/Bills/{court}/{bill}'


def g(d, key, default=None):
    """Case-insensitive key lookup: the API answers in PascalCase, the swagger documents camelCase."""
    if not isinstance(d, dict):
        return default
    if key in d:
        return d[key]
    low = key.lower()
    for k, v in d.items():
        if k.lower() == low:
            return v
    return default


def cannabis_documents(docs):
    """Document list -> {bill number: title} for cannabis titles (dockets without a bill number are skipped)."""
    out = {}
    for d in docs or []:
        bill, title = g(d, 'BillNumber'), ' '.join((g(d, 'Title') or '').split())
        if bill and title and not g(d, 'IsDocketBookOnly') and vc.CANNABIS.search(title):
            out[bill] = title
    return out


def citations(actions):
    """History actions -> {(branch, roll call number): {'date', 'motion', 'tally'}} for actions that cite a roll call."""
    out = {}
    for a in actions or []:
        text = ' '.join((g(a, 'Action') or '').split())
        branch = g(a, 'Branch') or ''
        day = (g(a, 'Date') or '')[:10]
        for n in CITE.findall(text):
            t = TALLY.search(text)
            out.setdefault((branch, int(n)), {'date': day, 'motion': text,
                                              'tally': {'yea': int(t[1]), 'nay': int(t[2])} if t else None})
    return out


def roll_votes(roll):
    return [(g(m, 'MemberCode'), vote) for key, vote in ROLL_VOTES for m in (g(roll, key) or []) if g(m, 'MemberCode')]


def committee_rolls(court, bill, title, doc, url, names=None):
    """Committee votes inline in a bill's detail -> votes_common roll calls. names: committee code -> name."""
    out = []
    names = names or {}
    for rec in g(doc, 'CommitteeRecommendations') or []:
        comm = g(rec, 'Committee') or {}
        code = g(comm, 'CommitteeCode') or ''
        cname = g(comm, 'FullName') or g(comm, 'Name') or names.get(code) or code or 'Committee'
        for n, v in enumerate(g(rec, 'Votes') or []):
            day = (g(v, 'Date') or '')[:10]
            votes = []
            for record in g(v, 'Vote') or []:
                for key, text in COMMITTEE_VOTES:
                    votes += [(g(m, 'MemberCode'), text) for m in (g(record, key) or []) if g(m, 'MemberCode')]
            if not day or not votes:
                continue
            chamber = {'J': 'J', 'H': 'H', 'S': 'S'}.get(code[:1].upper(), 'J')
            a, b = court_years(court)
            out.append({'session_name': session_name(court), 'year_start': a, 'year_end': b, 'bill': bill, 'title': title,
                        'bill_link': bill_link(court, bill), 'date': day, 'chamber': chamber, 'committee': cname,
                        'motion': g(v, 'Question') or g(rec, 'Action') or 'Committee vote', 'source': url, 'seq': f'{code}{n}',
                        'votes': votes})
    return out


def floor_roll(court, bill, title, branch, number, cite, roll, url):
    a, b = court_years(court)
    return {'session_name': session_name(court), 'year_start': a, 'year_end': b, 'bill': bill, 'title': title,
            'bill_link': bill_link(court, bill), 'date': cite['date'], 'chamber': 'S' if branch.lower() == 'senate' else 'H',
            'committee': None, 'motion': cite['motion'], 'source': url, 'seq': number, 'tally': cite['tally'],
            'passage': is_passage(cite['motion']), 'votes': roll_votes(roll)}


def is_passage(motion):
    return bool(PASSES.search(motion or '')) and not vc.NOT_PASSAGE.search(motion or '')


def person(member):
    branch = (g(member, 'Branch') or '').lower()
    name = ' '.join((g(member, 'Name') or '').split()) or None
    return {'name': name, 'last_name': name.split()[-1] if name else None, 'party': g(member, 'Party') or None,
            'district': g(member, 'District') or None, 'role': {'senate': 'Sen', 'house': 'Rep'}.get(branch, None),
            'member_code': g(member, 'MemberCode'), 'leadership': g(member, 'LeadershipPosition') or None}


def run(first_court, last_court, max_bills=None):
    f = vc.Fetcher(delay=0.5, timeout=300)

    def get_json(url):
        return json.loads(f.text(url))

    rolls, newest, committee_names = [], {}, {}  # newest: member code -> newest court it voted in
    for court in range(last_court, first_court - 1, -1):
        try:
            bills = cannabis_documents(get_json(f'{API}/GeneralCourts/{court}/Documents'))
        except Exception as e:  # noqa: BLE001
            print(f'MA {court}: document list failed: {e}')
            continue
        print(f'MA {court}: {len(bills)} cannabis bills')
        listed, cites, owner = {}, {}, {}
        for n, (bill, title) in enumerate(sorted(bills.items())):
            if max_bills and n >= max_bills:
                break
            url = f'{API}/GeneralCourts/{court}/Documents/{bill}'
            try:
                doc = get_json(url)
            except Exception as e:  # noqa: BLE001
                print(f'MA {court} {bill}: failed: {e}')
                continue
            for rec in g(doc, 'CommitteeRecommendations') or []:
                code = g(g(rec, 'Committee') or {}, 'CommitteeCode')
                if code and g(rec, 'Votes') and (court, code) not in committee_names:
                    try:
                        c = get_json(f'{API}/GeneralCourts/{court}/Committees/{code}')
                        committee_names[(court, code)] = g(c, 'FullName') or g(c, 'Name') or code
                    except Exception as e:  # noqa: BLE001
                        print(f'MA {court}: committee {code} failed: {e}')
                        committee_names[(court, code)] = code
            names = {code: n for (c, code), n in committee_names.items() if c == court}
            for rc in committee_rolls(court, bill, title, doc, url, names):
                rolls.append(rc)
                for key, _ in rc['votes']:
                    newest.setdefault(key, court)
            refs = [(g(r, 'Branch') or '', int(g(r, 'RollCallNumber'))) for r in g(doc, 'RollCalls') or [] if g(r, 'RollCallNumber')]
            if not refs:
                continue
            for ref in refs:
                listed.setdefault(ref, bill)
            try:
                for ref, c in citations(get_json(url + '/DocumentHistoryActions')).items():
                    if ref not in cites:
                        cites[ref], owner[ref] = c, bill
            except Exception as e:  # noqa: BLE001
                print(f'MA {court} {bill}: history failed: {e}')
        for ref, bill in sorted(listed.items(), key=lambda x: x[0][1]):
            branch, number = ref
            cite = cites.get(ref)
            if not cite or not cite['date']:
                print(f'MA {court}: {branch} roll call {number} (listed on {bill}) is cited by no cannabis bill history; left out')
                continue
            url = f'{API}/GeneralCourts/{court}/Branches/{branch}/RollCalls/{number}'
            try:
                roll = get_json(url)
            except Exception as e:  # noqa: BLE001
                print(f'MA {court}: {url} failed: {e}')
                continue
            rc = floor_roll(court, owner[ref], bills[owner[ref]], branch, number, cite, roll, url)
            if rc['votes']:
                rolls.append(rc)
                for key, _ in rc['votes']:
                    newest.setdefault(key, court)
    people = {}
    for code, court in sorted(newest.items()):
        try:
            people[code] = person(get_json(f'{API}/GeneralCourts/{court}/LegislativeMembers/{quote(code)}'))
        except Exception as e:  # noqa: BLE001
            print(f'MA member {code}: failed: {e}')
            people[code] = {'name': code, 'last_name': None, 'party': None, 'district': None, 'role': None, 'member_code': code}
    rec = vc.build_record(
        'MA', rolls, people,
        {'name': 'Massachusetts General Court: open data API', 'url': API,
         'note': 'The General Court’s own API. Senate roll calls list members by code; names, party and district come from '
                 'the API’s member records (as of the latest General Court each member voted in). A roll call’s date and '
                 'motion come from the bill-history action that cites it. House roll calls are not served by the API, so '
                 'House floor votes are not included.'},
        {'vote_codes': VOTE_CODES, 'passage': PASSAGE_RULE}, retrievals=f.log)
    return vc.write('MA', rec)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--from-court', type=int, default=court_of(vc.FROM_YEAR))
    ap.add_argument('--to-court', type=int, default=court_of(date.today().year))
    ap.add_argument('--max-bills', type=int, default=None, help='per General Court, for a quick trial run')
    a = ap.parse_args(argv)
    return run(a.from_court, a.to_court, a.max_bills)


if __name__ == '__main__':
    sys.exit(main())

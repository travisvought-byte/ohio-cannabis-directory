"""Oregon cannabis roll calls from the Oregon Legislative Information System (OLIS, olis.oregonlegislature.gov), the
Legislature's own public measure pages, which need no account or key. Writes data/state-votes/OR.json through
pipeline.votes_common. Owner direction, December 12-13, 2026: "Add votes for all states".
Run in GitHub Actions (.github/workflows/open-state-votes.yml): python -m pipeline.or_votes

Pages read (OLIS publishes no robots.txt; requests are spaced a second apart):
- /liz/sessions/: the list of sessions; regular (R) and special (S) sessions from 2017 on are read, interims are not.
- /liz/<session>/Measures/list/: the bill groups of a session, each loaded from
  /liz/<session>/Measures/MeasureGroupedListing?prefix=HB&measureGroup=30, which lists every measure with its summary.
- /liz/<session>/Measures/Overview/GetHistory/<measure>: the measure history, whose floor actions print the tally
  ("Passed. Ayes, 24; Nays, 3--Boquist, Linthicum, Robinson; Excused, 3--...") and link the member-by-member vote.
- /liz/<session>/Measures/MeasureVotes?id=<n>: each member's vote on that action, by surname as OLIS prints it.

Measures whose summary names cannabis, marijuana, hemp or THC are opened. Only floor actions with a member-by-member
vote are kept, and each is kept only when the members listed add up to the tally printed in the history.
The Oregon OData feed is not used: it asks for an account and acceptance of terms."""
import html
import re
import sys
from datetime import date

from pipeline import votes_common as vc

STATE = 'OR'
BASE = 'https://olis.oregonlegislature.gov'
SESSIONS = BASE + '/liz/sessions/'
LIST = BASE + '/liz/{s}/Measures/list/'
HISTORY = BASE + '/liz/{s}/Measures/Overview/GetHistory/{m}'
OVERVIEW = BASE + '/liz/{s}/Measures/Overview/{m}'
VOTES = BASE + '/liz/{s}/Measures/MeasureVotes?id={id}'
SESSION_KEY = re.compile(r'/liz/((\d{4})([RS])(\d))/')
GROUP = re.compile(r'data-load-action="(/liz/[^"]+/Measures/MeasureGroupedListing\?[^"]+)"')
MEASURE = re.compile(r'(?s)<li class="measure-desc row">.*?href="/liz/[^/]+/Measures/Overview/([A-Z]+)(\d+)"'
                     r'.*?<span class="col-md-8">(.*?)</span>')
ROW = re.compile(r'(?s)<tr>(.*?)</tr>')
WHEN = re.compile(r'(\d{1,2})-(\d{1,2})\s*\((H|S)\)')
VOTE_LINK = re.compile(r'MeasureVotes\?id=(\d+)')
MEMBER = re.compile(r'(?s)<li[^>]*>\s*<span[^>]*>(.*?)</span>\s*<span class="[^"]*\bvote-([\w-]+)[^"]*"[^>]*>(.*?)</span>')
TALLY = re.compile(r'(?i)\b(Ayes|Nays|Excused for Business of the House|Excused|Absent|Attending Legislative Business)'
                   r',?\s*(\d+)')  # 2017 histories write "Ayes, 22; nays, 8"
TALLY_KEY = {'Ayes': 'yea', 'Nays': 'nay', 'Excused': 'excused', 'Excused for Business of the House': 'excused_business',
             'Absent': 'absent', 'Attending Legislative Business': 'legislative_business'}
VOTE_CLASS = {'aye': 'Yea', 'yea': 'Yea', 'nay': 'Nay', 'no': 'Nay', 'excused': 'Excused', 'exc': 'Excused',
              'excused-business': 'Excused', 'absent': 'Absent', 'abs': 'Absent'}
ORDINAL = {1: '1st', 2: '2nd', 3: '3rd'}
SKIPPED, UNMAPPED = [], set()


def clean(fragment):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', fragment))).replace('\xa0', ' ').strip()


def sessions(page, today=None):
    """[(key, year, kind, n)] for regular and special sessions from vc.FROM_YEAR on, newest first."""
    year = (today or date.today()).year
    out = {(m[1], int(m[2]), m[3], int(m[4])) for m in SESSION_KEY.finditer(page)}
    return sorted((s for s in out if vc.FROM_YEAR <= s[1] <= year), key=lambda s: (s[1], s[2] == 'S', s[3]), reverse=True)


def session_name(year, kind, n):
    return f'{year} Regular Session' if kind == 'R' else f'{year} {ORDINAL.get(n, f"{n}th")} Special Session'


def groups(page):
    return [BASE + html.unescape(g) for g in GROUP.findall(page)]


def measures(page):
    """[(measure id e.g. 'HB3000', label 'HB 3000', summary)] from a grouped listing."""
    return [(f'{p}{n}', f'{p} {n}', clean(s)) for p, n, s in MEASURE.findall(page)]


def tally_of(text):
    t = {}
    for k, n in TALLY.findall(text):
        key = TALLY_KEY[next(x for x in TALLY_KEY if x.lower() == k.lower())]
        t[key] = t.get(key, 0) + int(n)
    return t


def floor_actions(page):
    """[{'month','day','chamber','text','vote_id'}] for history rows with a member-by-member vote and a printed tally."""
    out = []
    for row in ROW.findall(page):
        ids = VOTE_LINK.findall(row)
        text = clean(re.sub(r'(?s)<a [^>]*title="Expand[^>]*>.*?</a>|<div [^>]*MeasureVotes[^>]*></div>', ' ', row))
        when = WHEN.search(text)
        if not ids or not when or 'Ayes' not in text:
            continue
        action = text[when.end():].strip()
        if re.search(r'(?i)work session|recommendation:', action):
            continue  # a committee report, not a floor vote
        out.append({'month': int(when[1]), 'day': int(when[2]), 'chamber': when[3], 'text': action, 'vote_id': ids[0]})
    return out


def member_votes(page):
    out = []
    for name, cls, label in MEMBER.findall(page):
        v = VOTE_CLASS.get(cls.lower())
        if v is None:
            v = VOTE_CLASS.get(clean(label).lower().split(' ')[0])
        if v is None:
            UNMAPPED.add(f'{cls}/{clean(label)}')
            v = 'Not voting'
        out.append((clean(name), v))
    return out


def is_passage(action):
    return bool(re.search(r'(?i)\b(passed|failed|repassed|adopted)\b', action)) and not re.search(r'(?i)\bmotion\b', action)


def result_of(action):
    if re.search(r'(?i)\bfailed\b', action):
        return False
    if re.search(r'(?i)\b(passed|repassed|adopted)\b', action):
        return True
    return None


def roll_for(sess, mid, label, summary, act, votes_page, people):
    key, year, kind, n = sess
    sname = session_name(year, kind, n)
    votes = member_votes(votes_page)
    printed = tally_of(act['text'])
    where = f'{sname} {label} {act["month"]}-{act["day"]} ({act["chamber"]})'
    yeas = sum(1 for _, v in votes if v == 'Yea')
    nays = sum(1 for _, v in votes if v == 'Nay')
    if not votes or yeas != printed.get('yea', 0) or nays != printed.get('nay', 0) or len(votes) != sum(printed.values()):
        SKIPPED.append(f'{where}: members listed {len(votes)} (yeas {yeas}, nays {nays}) do not match the printed tally {printed}')
        return None
    ch = act['chamber']
    out = []
    for name, v in votes:
        pk = f'{ch}{year}-{vc.slug(name)}'
        people.setdefault(pk, {'name': name, 'last_name': name, 'party': None, 'district': None,
                               'role': 'Rep' if ch == 'H' else 'Sen'})
        out.append((pk, v))
    try:
        when = date(year, act['month'], act['day']).isoformat()
    except ValueError:
        SKIPPED.append(f'{where}: date not readable')
        return None
    return {'session_name': sname, 'year_start': year, 'year_end': year, 'bill': label, 'title': summary,
            'bill_link': OVERVIEW.format(s=key, m=mid), 'status': None, 'date': when, 'chamber': ch, 'committee': None,
            'motion': act['text'], 'source': OVERVIEW.format(s=key, m=mid), 'votes': out,
            'passage': is_passage(act['text']), 'passed': result_of(act['text']), 'tally': printed, 'seq': int(act['vote_id'])}


def run():
    f = vc.Fetcher(delay=1.0, timeout=120)
    rolls, people = [], {}
    for sess in sessions(f.text(SESSIONS)):
        key, year, kind, n = sess
        try:
            listing = f.text(LIST.format(s=key))
        except Exception as e:  # noqa: BLE001
            print(f'OR {key}: bill list failed ({e})')
            continue
        picked = []
        for g in groups(listing):
            try:
                picked += [m for m in measures(f.text(g)) if vc.CANNABIS.search(m[2])]
            except Exception as e:  # noqa: BLE001
                print(f'OR {key}: group failed {g} ({e})')
        got = 0
        for mid, label, summary in picked:
            try:
                acts = floor_actions(f.text(HISTORY.format(s=key, m=mid)))
            except Exception as e:  # noqa: BLE001
                SKIPPED.append(f'{key} {label}: history not read ({e})')
                continue
            for act in acts:
                try:
                    page = f.text(VOTES.format(s=key, id=act['vote_id']))
                except Exception as e:  # noqa: BLE001
                    SKIPPED.append(f'{key} {label}: vote {act["vote_id"]} not read ({e})')
                    continue
                r = roll_for(sess, mid, label, summary, act, page, people)
                if r:
                    rolls.append(r)
                    got += 1
        print(f'OR {key} ({session_name(year, kind, n)}): {len(picked)} cannabis measures, {got} floor roll calls')
    for s in SKIPPED:
        print('OR skipped:', s)
    return vc.write(STATE, record(rolls, people, f.log))


def record(rolls, people, log=None):
    return vc.build_record(
        STATE, rolls, people,
        {'name': 'Oregon Legislative Information System (OLIS): measure summaries, histories and floor votes',
         'url': BASE + '/liz/', 'publisher': 'Oregon State Legislature',
         'note': 'Each measure’s history on OLIS prints the floor tally and links each member’s vote. Members are named '
                 'by surname as OLIS prints them (with an initial where two share a surname). Party is not printed '
                 'there; where shown it comes from the Open States people dataset (secondary). The Legislature’s OData '
                 'feed was not used because it requires an account and acceptance of terms.',
         'retrieved_on': date.today().isoformat()},
        {'bill_match': 'OLIS measure summary names cannabis, marijuana, hemp or THC',
         'chambers': 'House and Senate floor votes (committee votes are not included)',
         'passage': 'Floor actions that pass, fail, repass or adopt the measure; motions are not passage votes.',
         'vote_codes': 'Aye -> Yea, Nay -> Nay, Excused and Excused for Business of the House -> Excused, Absent -> Absent.'
                       + (f' Unrecognised marks recorded as Not voting: {sorted(UNMAPPED)}.' if UNMAPPED else ''),
         'skipped': SKIPPED},
        log)


if __name__ == '__main__':
    sys.exit(run())

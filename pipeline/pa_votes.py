"""Pennsylvania cannabis roll calls from the General Assembly's own site (palegis.us), with no key. Writes
data/state-votes/PA.json through pipeline.votes_common. Owner direction, December 12, 2026. Run in GitHub Actions.

Source: https://www.palegis.us (robots.txt sets no rules for other robots).
- Bill list: the Bill History Data download, one zip of XML per session,
  https://www.palegis.us/data/file?documentType=BillHistoryData&session=<year>_<0 regular | 1, 2 special>.
  It holds every House and Senate bill and resolution with its short title. A bill is a cannabis bill when its short title
  matches votes_common.CANNABIS (most cannabis bills amend "the Medical Marijuana Act" or name cannabis or hemp).
- Bill page: https://www.palegis.us/legislation/bills/<year>/<hb|sb|hr|sr><number> links every floor roll call
  (/house|senate/roll-calls/summary?...&rcNum=) and the roll-call list by bill (/house|senate/roll-calls/bybill?...), and
  every committee roll call (/house|senate/committees/roll-call-votes/vote-list/vote-summary?...).
- Floor roll call page: /house/roll-calls/summary?sessYr=<year>&sessInd=<n>&rcNum=<n> (and the Senate's under /senate/)
  gives the date, bill, printer's number, action, short title and every member with a link to the member's page
  (/house/members/bio/<id>/...), party, district and vote (a badge titled Yea, Nay and so on).

Members are keyed by the General Assembly's own member id from the bio link. Party and district are as each roll call
page prints them; a member's district is the one printed on the latest roll call read."""
import argparse
import io
import re
import sys
import zipfile
from collections import Counter
from datetime import date
from html import unescape
from urllib.parse import parse_qs, urljoin, urlsplit
from xml.etree import ElementTree as ET

from pipeline import votes_common as vc

SITE = 'https://www.palegis.us'
DATA = SITE + '/data/file?documentType=BillHistoryData&session={yr}_{ind}'
VOTES = {'YEA': 'Yea', 'Y': 'Yea', 'NAY': 'Nay', 'N': 'Nay', 'NO VOTE': 'Not voting', 'NOT VOTING': 'Not voting', 'NV': 'Not voting',
         'N/V': 'Not voting', 'LEAVE': 'Excused', 'LVE': 'Excused', 'LEAVE OF ABSENCE': 'Excused', 'EXCUSED': 'Excused',
         'ABSENT': 'Absent', 'ABSTAIN': 'Abstain', 'PRESENT': 'Present'}
TONES = {'success': 'Yea', 'danger': 'Nay', 'secondary-alt': 'Not voting', 'secondary': 'Excused'}  # the page's own legend
VOTE_CODES = ('Each member’s vote is the badge the roll call page shows: Yea = Yea, Nay = Nay, No Vote = Not voting, '
              'Leave (leave of absence) = Excused.')
PASSAGE_RULE = ('Floor roll calls whose printed action is final passage, concurrence in the other chamber’s amendments, '
                'adoption of a conference report or a veto override; amendment, procedural and committee votes do not count.')
SESSION_KIND = {0: 'Regular Session', 1: 'Special Session #1', 2: 'Special Session #2'}


def session_name(yr, ind):
    return f'{yr}-{yr + 1} {SESSION_KIND.get(ind, f"Special Session #{ind}")}'


def bill_code(body, kind, num):
    return f'{body}{kind}{int(num)}'


def bill_label(body, kind, num):
    return f'{body}{kind} {int(num)}'


def bill_page(yr, body, kind, num):
    return f'{SITE}/legislation/bills/{yr}/{body.lower()}{kind.lower()}{int(num)}'


def bybill(chamber, yr, ind, body, kind, num):
    return (f'{SITE}/{chamber}/roll-calls/bybill?sessYr={yr}&sessInd={ind}&billBody={body}&billType={kind}&billNum={int(num)}')


# ---- bill list (Bill History Data XML) ----

def _local(tag):
    return tag.rsplit('}', 1)[-1].lower()


def _fields(el, depth=2):
    """Attributes and descendant leaf texts of an element (first value per local name, to the given depth)."""
    out = {k.lower(): (v or '').strip() for k, v in el.attrib.items()}
    stack = [(c, 1) for c in el]
    while stack:
        c, d = stack.pop(0)
        name = _local(c.tag)
        for k, v in c.attrib.items():
            out.setdefault(f'{name}.{k.lower()}', (v or '').strip())
        if len(c) == 0:
            if (c.text or '').strip():
                out.setdefault(name, c.text.strip())
        elif d < depth:
            stack += [(g, d + 1) for g in c]
    return out


BILL_ID = re.compile(r'\b([HS])\s*\.?\s*([BR])\s*\.?\s*0*(\d{1,5})\b', re.I)


def _bill_of(fields):
    """(body, kind, number) from a record's fields, or None."""
    num = next((v for k, v in fields.items() if k in ('billnumber', 'billnum', 'number', 'bill_number', 'billno')
                and re.fullmatch(r'0*\d{1,5}', v or '')), None)
    body = next((v for k, v in fields.items() if k in ('billbody', 'body', 'chamber', 'originatingbody', 'house')), '')
    kind = next((v for k, v in fields.items() if k in ('billtype', 'type', 'documenttype')), '')
    b = {'H': 'H', 'HOUSE': 'H', 'S': 'S', 'SENATE': 'S'}.get(body.strip().upper())
    t = {'B': 'B', 'BILL': 'B', 'R': 'R', 'RESOLUTION': 'R'}.get(kind.strip().upper())
    if num and b and t:
        return b, t, int(num)
    for k, v in fields.items():
        if 'bill' in k or k in ('id', 'name', 'label'):
            m = BILL_ID.fullmatch((v or '').strip()) or (BILL_ID.match((v or '').strip()) if len(v or '') < 12 else None)
            if m:
                return m[1].upper(), m[2].upper(), int(m[3])
    return None


def _title_of(fields):
    for key in ('shorttitle', 'short_title', 'billshorttitle', 'title', 'catchline', 'description'):
        if fields.get(key):
            return ' '.join(fields[key].split())
    for k, v in fields.items():
        if 'title' in k and v:
            return ' '.join(v.split())
    return ''


def parse_bill_history(raw):
    """Bills in a Bill History Data zip (or its XML) -> {(body, kind, num): short title}, plus a tag count for the log."""
    out, tags = {}, Counter()
    blobs = []
    if raw[:2] == b'PK':
        z = zipfile.ZipFile(io.BytesIO(raw))
        blobs = [z.read(i) for i in z.infolist() if not i.is_dir()]
    else:
        blobs = [raw]
    for blob in blobs:
        try:
            root = ET.fromstring(blob)
        except ET.ParseError:
            continue
        for el in root.iter():
            tags[_local(el.tag)] += 1
            if len(el) == 0 and not el.attrib:
                continue
            direct = {k.lower(): v for k, v in el.attrib.items()}
            direct.update({_local(c.tag): (c.text or '').strip() for c in el if len(c) == 0})
            if not _bill_of(direct):
                continue
            fields = _fields(el)
            key = _bill_of(direct)
            title = _title_of(fields)
            if key not in out or (title and not out[key]):
                out[key] = title
    return out, tags


# ---- pages ----

def links(html, pattern):
    return sorted({urljoin(SITE, unescape(h)) for h in re.findall(r'''href\s*=\s*["']([^"']*%s[^"']*)["']''' % pattern, html)})


def floor_links(html):
    return links(html, r'roll-calls/summary\?')


def bybill_links(html):
    return links(html, r'roll-calls/bybill\?')


def committee_links(html):
    return links(html, r'roll-call-votes/vote-list/vote-summary\?')


def vote_list_dates(html):
    """committeecode -> dates from the bill page's committee vote-list links (rollcalldate=MM-DD-YYYY)."""
    out = {}
    for u in links(html, r'roll-call-votes/vote-list\?'):
        q = {k.lower(): v[0] for k, v in parse_qs(urlsplit(u).query).items()}
        m = re.fullmatch(r'(\d{2})-(\d{2})-(\d{4})', q.get('rollcalldate', ''))
        if m and q.get('committeecode'):
            out.setdefault(q['committeecode'], set()).add(f'{m[3]}-{m[1]}-{m[2]}')
    return out


MEMBER = re.compile(r'''(?is)<a\s+href=['"]/(house|senate)/members/bio/(\d+)/[^'"]*['"][^>]*>\s*(.*?)\s*</a>(.*?)(?=<div class="rc-member|$)''')


def members(html):
    """Member votes on a roll call page -> list of dicts (id, chamber, name, party, district, vote code)."""
    out = []
    for block in re.split(r'<div class="rc-member[ "]', html)[1:]:
        m = MEMBER.search(block)
        if not m:
            continue
        rest = m[4]
        badge = re.search(r'''<span class="badge text-bg-([\w-]+)[^"]*"\s+title="([^"]*)"''', rest)
        party = re.search(r'bg-party-(\w+)', rest)
        dist = re.search(r'(House|Senate)\s+District(?:&nbsp;|\s)+(\d+)', rest)
        name = re.sub(r'^(Rep\.|Sen\.|Representative|Senator)\s+', '', ' '.join(vc.strip_tags(m[3]).split()))
        out.append({'id': m[2], 'chamber': 'H' if m[1].lower() == 'house' else 'S', 'name': name,
                    'party': party[1] if party else None, 'district': dist[2] if dist else None,
                    'code': badge[2] if badge else '', 'tone': badge[1] if badge else ''})
    return out


def map_vote(code, tone, unknown):
    c = ' '.join((code or '').upper().split())
    if c in VOTES:
        return VOTES[c]
    if not c and tone in TONES:
        return TONES[tone]
    unknown.add(code or f'(badge {tone or "missing"})')
    return 'Not voting'


MONTHS = {m: i for i, m in enumerate(('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'), 1)}


def block_text(html):
    """Page text with each block, cell, label or bold run on its own line, for reading 'Label: value' pairs."""
    return vc.strip_tags(re.sub(r'(?i)</(dd|dt|label|strong|b|th|td|h\d|div|p|li|tr|span)>', lambda m: m[0] + '\n', html))


def long_date(text):
    m = re.search(r'\b([A-Z][a-z]{2})[a-z]*\.?\s+(\d{1,2}),\s*(\d{4})', text or '')
    if m and m[1].lower() in MONTHS:
        return f'{m[3]}-{MONTHS[m[1].lower()]:02d}-{int(m[2]):02d}'
    m = re.search(r'(\d{1,2})/(\d{1,2})/(\d{4})', text or '')
    return f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}' if m else None


def page_date(html):
    m = re.search(r'[?&]date=(\d{4}-\d{2}-\d{2})', html)
    if m:
        return m[1]
    text = block_text(html)
    for label in ('Vote Date', 'Date'):
        day = long_date(labelled(text, label))
        if day:
            return day
    return None


def labelled(text, label):
    """The value of a label in stripped page text: 'Label: value' on one line, or the label alone with the value on the
    next line."""
    m = re.search(r'(?m)^%s(?::[ \t]*(\S[^\n]*)|:?[ \t]*\n([^\n]+))$' % re.escape(label), text)
    return (m[1] or m[2]).strip() if m else None


def printed_tally(text):
    m = re.search(r'(?ms)^Vote Summary$\n(.*?)(?:\nRelated Committee Votes|\nDetails for|\nSort By|\Z)', text)
    out = {}
    for k, n in re.findall(r'(?m)^(Yea|Nay|No Vote|Leave|Excused|Absent)\s*\n(\d+)$', m[1] if m else ''):
        out[k.lower().replace(' ', '_')] = int(n)
    return out or None


def parse_summary(html):
    """A floor or committee roll call page -> dict with date, action, bill, short title, committee, tally, members."""
    text = block_text(html)
    bill = re.search(r'(?i)(House|Senate) (Bill|Resolution) (\d+)', labelled(text, 'Bill') or '')
    title = re.search(r'(?is)<span id="shortTitle">(.*?)</span>', html)
    committee = None
    h = re.search(r'(?is)<title>(.*?)</title>', html)
    if h and 'committee' in h[1].lower():
        committee = ' '.join(vc.strip_tags(h[1]).split()).split('|')[0].strip()
    for lab in ('Committee', 'Committee Name'):
        committee = labelled(text, lab) or committee
    return {'date': page_date(html), 'action': labelled(text, 'Action') or labelled(text, 'Motion'),
            'bill': (bill[1][0].upper() + bill[2][0].upper(), int(bill[3])) if bill else None,
            'title': ' '.join(vc.strip_tags(title[1]).split()) if title else None, 'committee': committee,
            'tally': printed_tally(text), 'members': members(html)}


COMMITTEE_TOKEN = re.compile(r'''(?is)<a\s+href=['"][^'"]*/(house|senate)/members/bio/(\d+)/[^'"]*['"][^>]*>(.*?)</a>|'''
                             r'\b([A-Z])\s+(?:Majority|Minority)\s+Members\b')
VOTE_WORD = re.compile(r'\b(Yea|Nay|No Vote|Not Voting|Leave|Excused|Absent|Abstain|Present)\b', re.I)


def committee_members(html):
    """Member votes on a committee vote summary page: each member is a link to the member's page with the vote as text
    after it, grouped under 'D Majority Members' and 'R Minority Members' (the group gives the party)."""
    i = html.find('Member Votes')
    seg = html[i:] if i >= 0 else html
    tokens = list(COMMITTEE_TOKEN.finditer(seg))
    out, party = {}, None
    for n, t in enumerate(tokens):
        if t[4]:
            party = t[4]
            continue
        after = seg[t.end():tokens[n + 1].start() if n + 1 < len(tokens) else len(seg)]
        word = VOTE_WORD.search(vc.strip_tags(after))
        name = re.sub(r'^(Rep\.|Sen\.|Representative|Senator)\s+', '', ' '.join(vc.strip_tags(t[3]).split()))
        name = re.sub(r',\s*(Republican |Democratic )?(Vice )?Chair.*$', '', name).strip()
        m = out.setdefault(t[2], {'id': t[2], 'chamber': 'H' if t[1].lower() == 'house' else 'S', 'name': '', 'party': party,
                                  'district': None, 'code': '', 'tone': ''})
        m['name'] = m['name'] or name
        if word:
            m['code'] = word[1]
    return [m for m in out.values() if m['name'] and m['code']]


def parse_committee(html):
    page = parse_summary(html)
    text = block_text(html)
    page['committee'] = labelled(text, 'Committee') or page['committee']
    page['action'] = labelled(text, 'Type of Motion') or page['action']
    page['result'] = labelled(text, 'Motion')
    page['members'] = committee_members(html)
    return page


def to_roll(page, url, base, chamber, people, unknown, committee=None):
    votes = []
    for m in page['members']:
        key = m['id']
        p = people.setdefault(key, {'name': m['name'], 'last_name': last_name(m['name']), 'party': None, 'district': None,
                                    'role': vc.CHAMBER_ROLE[m['chamber']], 'member_id': m['id']})
        p['party'] = m['party'] or p['party']
        p['district'] = m['district'] or p['district']
        p['role'] = vc.CHAMBER_ROLE[m['chamber']]
        votes.append((key, map_vote(m['code'], m['tone'], unknown)))
    return {**base, 'date': page['date'], 'chamber': chamber, 'committee': committee, 'motion': page['action'] or
            ('Committee vote' if committee else 'Floor vote'), 'source': url, 'tally': page['tally'], 'votes': votes, 'result': page.get('result'),
            'title': base['title'] or page['title'] or ''}


def last_name(name):
    parts = [p for p in (name or '').replace(',', ' ').split() if p.rstrip('.').lower() not in ('jr', 'sr', 'ii', 'iii', 'iv')]
    return parts[-1] if parts else name


def rc_chamber(url):
    return 'S' if '/senate/' in url else 'H'


def bill_rolls(f, yr, ind, body, kind, num, title, people, unknown):
    base = {'session_name': session_name(yr, ind), 'year_start': yr, 'year_end': yr + 1, 'bill': bill_label(body, kind, num),
            'title': title, 'bill_link': bill_page(yr, body, kind, num) if ind == 0 else None}
    floor, comm, dates = set(), [], {}
    if ind == 0:
        html = f.text(base['bill_link'])
        floor.update(floor_links(html))
        comm = committee_links(html)
        dates = vote_list_dates(html)
        lists = bybill_links(html)
    else:  # special-session bill pages have no known address; read both chambers' roll-call lists by bill
        lists = [bybill(c, yr, ind, body, kind, num) for c in ('house', 'senate')]
    for u in lists:
        try:
            floor.update(floor_links(f.text(u)))
        except Exception as e:  # noqa: BLE001
            print(f'PA {base["bill"]} {yr}: roll-call list failed: {u}: {e}')
    out = []
    for u in sorted(floor):
        try:
            page = parse_summary(f.text(u))
        except Exception as e:  # noqa: BLE001
            print(f'PA {base["bill"]} {yr}: roll call failed: {u}: {e}')
            continue
        if page['bill'] and page['bill'] != (body + kind, int(num)):
            continue  # a link to another bill's roll call
        if not page['date'] or not page['members']:
            print(f'PA {base["bill"]} {yr}: no date or no member votes on {u}; skipped')
            continue
        out.append(to_roll(page, u, base, rc_chamber(u), people, unknown))
    for u in comm:
        try:
            html = f.text(u)
        except Exception as e:  # noqa: BLE001
            print(f'PA {base["bill"]} {yr}: committee roll call failed: {u}: {e}')
            continue
        page = parse_committee(html)
        q = {k.lower(): v[0] for k, v in parse_qs(urlsplit(u).query).items()}
        if not page['date'] and len(dates.get(q.get('committeecode'), ())) == 1:
            page['date'] = next(iter(dates[q['committeecode']]))
        if not page['date'] or not page['members']:
            print(f'PA {base["bill"]} {yr}: committee page without a date or member votes: {u}; skipped')
            continue
        name = page['committee'] or f'committee {q.get("committeecode", "")}'.strip()
        out.append(to_roll(page, u, base, rc_chamber(u), people, unknown, committee=name))
    return out


def run(first_year, last_year, max_bills=None):
    f = vc.Fetcher(delay=1.0, timeout=300)
    rolls, people, unknown = [], {}, set()
    for yr in range(last_year, first_year - 1, -2):
        for ind in (0, 1, 2):
            url = DATA.format(yr=yr, ind=ind)
            try:
                bills, tags = parse_bill_history(f.get(url))
            except Exception as e:  # noqa: BLE001
                if ind == 0:
                    print(f'PA {yr}: bill history failed: {e}')
                continue
            hits = {k: t for k, t in bills.items() if vc.CANNABIS.search(t or '')}
            print(f'PA {session_name(yr, ind)}: {len(bills)} bills in the file, {len(hits)} cannabis bills')
            if not bills:
                print(f'PA {yr}_{ind}: no bills recognised; most common XML tags: {tags.most_common(25)}')
            for n, ((body, kind, num), title) in enumerate(sorted(hits.items())):
                if max_bills and n >= max_bills:
                    break
                try:
                    rolls += bill_rolls(f, yr, ind, body, kind, num, title, people, unknown)
                except Exception as e:  # noqa: BLE001
                    print(f'PA {yr} {bill_code(body, kind, num)}: failed: {e}')
    note = VOTE_CODES + (f' Other badges found and shown as Not voting: {", ".join(sorted(map(str, unknown)))}.' if unknown else '')
    rec = vc.build_record(
        'PA', rolls, people,
        {'name': 'Pennsylvania General Assembly: bill history data, bill pages and roll call pages', 'url': SITE,
         'note': 'The General Assembly’s own House and Senate roll call pages, which list every member with party, district '
                 'and vote; every roll call links to the page it was read from. Bills are found by short title in the '
                 'Bill History Data file; a bill whose short title names no cannabis term (one that only amends the '
                 'Controlled Substance Act, for one) is not found.'},
        {'vote_codes': note, 'passage': PASSAGE_RULE}, retrievals=f.log)
    return vc.write('PA', rec)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--from-year', type=int, default=vc.FROM_YEAR - (vc.FROM_YEAR + 1) % 2)
    ap.add_argument('--to-year', type=int, default=date.today().year - (date.today().year + 1) % 2)
    ap.add_argument('--max-bills', type=int, default=None, help='per session, for a quick trial run')
    a = ap.parse_args(argv)
    return run(a.from_year, a.to_year, a.max_bills)


if __name__ == '__main__':
    sys.exit(main())

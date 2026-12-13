"""Minnesota cannabis roll calls from the Minnesota House's own recorded floor votes, with no key. Writes
data/state-votes/MN.json through pipeline.votes_common.build_record, so vote_pages.py builds the page. Owner direction,
December 12, 2026. Run in GitHub Actions (.github/workflows/open-state-votes.yml): python -m pipeline.mn_votes

Source: the House Chamber Voting System pages on www.house.mn.gov (robots.txt disallows only /Fiscal2/).
- Sessions: https://www.house.mn.gov/Votes/Summary/<key> links every session (e.g. 300 = 2023 - 2024 Regular Session).
- Bills: the page's own data call, POST https://www.house.mn.gov/Votes/GetVoteSummary {"SessionKey": <key>,
  "sortOption": "BillNumber"}, lists every bill with a recorded House floor vote, with its official short description.
  A bill counts when that description names cannabis, marijuana, hemp or THC (votes_common.CANNABIS).
- Votes: https://www.house.mn.gov/votes/Details?BillNumber=HF0100&SessionKey=300 gives each roll call: the action
  ("CALENDAR FOR THE DAY", "Amendment"), the amendment number and author, the printed yeas and nays, the House Journal
  page, the date, and the names of those who voted yes and no.

The House lists yes and no votes only; members who did not vote are not named, so the page shows yes and no. Names are
printed as the House prints them (surname, with initials where two members share it); party and district are filled
later from the Open States people dataset (pipeline/party_fill.py), labeled as a secondary source. A roll call whose
names do not add up to the printed totals is skipped and logged rather than guessed. Committee votes are not in this
system and are not read. Senate votes are published only in the Senate Journal PDFs and are not read yet."""
import html as _html
import json
import re
from datetime import date

from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, slug, write

STATE = 'MN'
BASE = 'https://www.house.mn.gov'
SUMMARY = BASE + '/Votes/Summary/{key}'
LIST = BASE + '/Votes/GetVoteSummary'
DETAILS = BASE + '/votes/Details?BillNumber={bill}&SessionKey={key}'
BILL_PAGE = 'https://www.revisor.mn.gov/bills/bill.php?b={body}&f={bill}&ssn={ssn}&y={year}'
SESSION_LINK = re.compile(r'href="/Votes/Summary/(\d+)"[^>]*>\s*([^<]+?)\s*<', re.I)
SESSION_NAME = re.compile(r'(\d{4})(?:\s*-\s*(\d{4}))?\s+(.*Session)', re.I)
BILL_NO = re.compile(r'^(HF|SF)0*(\d+)$', re.I)
SKIPPED = []


def sessions(page):
    """[(key, name, year_start, year_end)] from the Summary page's session links."""
    out, seen = [], set()
    for key, name in SESSION_LINK.findall(page):
        name = _html.unescape(name).strip()
        m = SESSION_NAME.search(name)
        if not m or key in seen:
            continue
        seen.add(key)
        y1 = int(m[1])
        out.append((int(key), f'{m[1]}{"-" + m[2] if m[2] else ""} {m[3].strip()}', y1, int(m[2] or y1)))
    return out


def cell_text(td):
    return [_html.unescape(re.sub(r'<[^>]+>', '', p)).replace('\xa0', ' ').strip()
            for p in re.split(r'(?i)<br\s*/?>', td) if re.sub(r'<[^>]+>', '', p).strip()]


def names(block):
    return [n for n in (_html.unescape(re.sub(r'<[^>]+>', '', t)).replace('\xa0', ' ').strip()
                        for t in re.findall(r'(?is)<td>(.*?)(?=<td>|</tr>|</table>)', block)) if n]


def us_date(text):
    m = re.search(r'(\d{1,2})/(\d{1,2})/(\d{4})', text or '')
    return f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}' if m else None


def details(page):
    """Roll calls on one Details page: dicts with motion, amendment, yeas/nays printed, journal page, date, yes, no."""
    out = []
    for panel in re.split(r'(?i)<div class="collapsible-panel"', page)[1:]:
        head = re.search(r'(?is)<tbody>(.*?)</tbody>', panel)
        if not head:
            continue
        tds = re.findall(r'(?is)<td[^>]*>(.*?)</td>', head[1])
        if len(tds) < 7:
            continue
        desc, amend = cell_text(tds[1]), cell_text(tds[2])
        try:
            yeas, nays = int(re.sub(r'\D', '', tds[3]) or 0), int(re.sub(r'\D', '', tds[4]) or 0)
        except ValueError:
            continue
        yes_part = re.search(r'(?is)voted in the affirmative were:(.*?)</table>', panel)
        no_part = re.search(r'(?is)voted in the negative were:(.*?)</table>', panel)
        out.append({'action': [d for d in desc if not re.match(r'(?i)^[HS]\.F\. NO\.', d)], 'amendment': amend,
                    'yeas': yeas, 'nays': nays, 'journal_page': cell_text(tds[5])[0] if cell_text(tds[5]) else None,
                    'date': us_date(tds[6]), 'yes': names(yes_part[1]) if yes_part else [],
                    'no': names(no_part[1]) if no_part else []})
    return out


def motion_of(rc):
    words = ' / '.join(a.title() if a.isupper() else a for a in rc['action']) or 'Floor vote'
    if rc['amendment']:
        words += ': amendment ' + ' by '.join(rc['amendment'][:2])
    if rc['journal_page']:
        words += f' (House Journal page {rc["journal_page"]})'
    return words


def bill_label(number):
    m = BILL_NO.match(number or '')
    return (f'{m[1].upper()} {int(m[2])}', m[1].upper()) if m else (number, None)


def rolls_for(key, sname, y1, y2, bill, info, page, people, source_url):
    label, kind = bill_label(bill)
    ssn = info.get('SessionNumber') or 0
    leg = info.get('LegislativeYear') or key
    link = BILL_PAGE.format(body='House' if kind == 'HF' else 'Senate', bill=bill.upper(), ssn=ssn, year=y1)
    out = []
    for i, rc in enumerate(details(page)):
        if len(rc['yes']) != rc['yeas'] or len(rc['no']) != rc['nays']:
            SKIPPED.append(f'{sname} {label} {rc["date"]}: printed {rc["yeas"]}-{rc["nays"]}, '
                           f'names {len(rc["yes"])}-{len(rc["no"])}')
            continue
        votes = []
        for nm, vt in [(n, 'Yea') for n in rc['yes']] + [(n, 'Nay') for n in rc['no']]:
            pk = f'H{leg}-{slug(nm)}'
            people.setdefault(pk, {'name': nm, 'last_name': nm.split(',')[0].strip(), 'party': None, 'district': None,
                                   'role': 'Rep'})
            votes.append((pk, vt))
        motion = motion_of(rc)
        last = rc['action'][-1] if rc['action'] else ''
        passage = not rc['amendment'] and bool(re.match(r'(?i)(re)?passage\b', last.strip()))
        out.append({'session_name': sname, 'year_start': y1, 'year_end': y2, 'bill': label,
                    'title': info.get('ShortDescription') or '', 'bill_link': link, 'date': rc['date'], 'chamber': 'H',
                    'committee': None, 'motion': motion, 'source': source_url, 'votes': votes, 'passage': passage,
                    'tally': {'yea': rc['yeas'], 'nay': rc['nays']}, 'seq': i})
    return out


def run(today=None):
    f = Fetcher(delay=1.5, timeout=120)
    first = SUMMARY.format(key=300)
    page = f.get(first).decode('utf-8', 'replace')
    rolls, people, motions = [], {}, set()
    for key, sname, y1, y2 in sessions(page):
        if y2 < FROM_YEAR:
            continue
        try:
            items = json.loads(f.get(LIST, data=json.dumps({'SessionKey': key, 'sortOption': 'BillNumber'}).encode(),
                                     headers={'Content-Type': 'application/json; charset=utf-8'}))
        except Exception as e:  # noqa: BLE001
            print(f'MN {sname}: bill list failed ({e})')
            continue
        picked = [it for it in items if CANNABIS.search(it.get('ShortDescription') or '')]
        got = 0
        for it in picked:
            url = DETAILS.format(bill=it['Number'], key=key)
            try:
                det = f.get(url).decode('utf-8', 'replace')
            except Exception as e:  # noqa: BLE001
                print(f'MN {sname} {it["Number"]}: vote page failed ({e})')
                continue
            new = rolls_for(key, sname, y1, y2, it['Number'], it, det, people, url)
            motions.update(r['motion'].split(' (House Journal')[0].split(': amendment')[0] for r in new)
            rolls += new
            got += len(new)
        print(f'MN {sname} (key {key}): {len(items)} bills with House floor votes, {len(picked)} cannabis bills, '
              f'{got} roll calls')
    print('MN actions seen:', sorted(motions))
    for s in SKIPPED:
        print('MN skipped (names do not match printed totals):', s)
    return write(STATE, record(rolls, people, f.log))


def record(rolls, people, log=None):
    return build_record(
        STATE, rolls, people,
        {'name': 'Minnesota House of Representatives: recorded roll call floor votes (House Chamber Voting System)',
         'url': SUMMARY.format(key=300), 'publisher': 'Minnesota House of Representatives',
         'note': 'House floor votes only. The House lists yes and no votes; members not voting are not named. The House '
                 'says the House Journal is the official record of each roll call; each vote shows its journal page. '
                 'Senate votes are printed only in the Senate Journal and are not on this page yet.',
         'retrieved_on': date.today().isoformat()},
        {'bill_match': "official short description names cannabis, marijuana, hemp or THC",
         'chambers': 'House floor votes', 'skipped': SKIPPED},
        log)


if __name__ == '__main__':
    raise SystemExit(run())

"""Wisconsin: who registered for or against the state's cannabis bills, from the Legislature's own committee records.

Read (docs.legis.wisconsin.gov, the Wisconsin Legislature's document site; no account, key or terms):
- /<year>/proposals/reg/asm/bill/ and /<year>/proposals/reg/sen/bill/ for each two-year session from 2017 on (newest
  first): every bill with its official relating clause. Bills whose relating clause matches
  pipeline.legiscan_votes.CANNABIS are kept, together with every bill in data/state-votes/WI.json.
- /<year>/proposals/reg/<asm|sen>/bill/<ab|sb>N: the bill history, read only for the links to its Records of
  Committee Proceedings (ROCPs), /<year>/related/records/<chamber>/<committee>/<id>.
- Each ROCP (HTML; the PDF beside it prints the same text, so poppler is not needed). For every public hearing it
  prints, under "Appearances For", "Appearances Against", "Appearances for Information Only", "Registrations For",
  "Registrations Against" and "Registrations for Information Only", one line per person as "Name - Organization",
  or the name alone for someone who came for themselves. Each organization becomes one position per bill, committee,
  hearing and list, with every person the record names for it (witnesses). People listed without an organization,
  legislators, and legislative staff listed for a legislator or district are left out: they are not organizations.
  The record's own heading is kept as position_as_filed; "for Information Only" is recorded as
  'On (neither for nor against)'.

robots.txt (docs.legis.wisconsin.gov, checked December 21, 2026) disallows only /frame, /scroll/, /feed/, /doc/feed/,
/breadcrumbs/, /preferences, /search and one LRB PDF, and sets no Crawl-delay. Requests go through
pipeline.votes_common.Fetcher (robots checked, one second apart): 10 bill lists, about 70 bill histories and one page
per committee record, roughly 110 requests and 3-5 minutes.

Not used, and why:
- The Wisconsin Ethics Commission's lobbying site (lobbying.wi.gov, "Eye on Lobbying"), which lists the positions
  lobbying principals report on each bill: its robots.txt reads "User-agent: * / Disallow: /" (checked December 21,
  2026), so no page of it may be read. Each run asks it once through the Fetcher, so the refusal is recorded again
  in attempts rather than worked around. ethics.wi.gov has no robots.txt (HTTP 404) and does not publish the
  per-bill positions itself.
- The site's /search (disallowed) and RSS feeds (disallowed); special and extraordinary sessions (no cannabis
  bills 2017-2025); Legislative Council hearing materials (testimony documents, not a list of who registered).
"""
import html
import json
import re
import time
from datetime import date, datetime
from pathlib import Path

from pipeline import votes_common as vc
from pipeline import wi_votes as wv
from pipeline.legiscan_votes import CANNABIS, topic_of

ROOT = Path(__file__).resolve().parent.parent
VOTES_FILE = ROOT / 'data' / 'state-votes' / 'WI.json'
BASE = wv.BASE
LOBBYING = 'https://lobbying.wi.gov/What/BillInformation/2025REG/BillKey/REGAB503'
SOURCE = 'Wisconsin Legislature, Record of Committee Proceedings'
BUDGET = 30 * 60  # seconds; the shared positions job has a 150-minute limit
RECORD_LINK = re.compile(r'href="(/(\d{4})/related/records/(assembly|senate|joint)/([a-z0-9_]+)/(\d+))"')
TITLE = re.compile(r'<title>\s*(.*?)\s*</title>', re.S | re.I)
TITLE_PARTS = re.compile(r'^(\S+) ROCP for (.+?)(?: On (\d{1,2}/\d{1,2}/\d{4}))?$')
MONTH = r'(?:January|February|March|April|May|June|July|August|September|October|November|December)'
DATE_AT = re.compile(rf'(?=\b{MONTH} \d{{1,2}}, \d{{4}} )')
HEARING = re.compile(rf'^({MONTH} \d{{1,2}}, \d{{4}}) Public Hearing Held\b')
LISTS = ('Appearances for Information Only', 'Registrations for Information Only', 'Appearances For',
         'Appearances Against', 'Registrations For', 'Registrations Against')
LIST_RE = re.compile('(' + '|'.join(re.escape(x) for x in LISTS) + ')')
POSITION = {'For': 'Support', 'Against': 'Oppose', 'for Information Only': 'On (neither for nor against)'}
LEGISLATOR = re.compile(r'^(State )?(Senator|Sen\.|Representative|Rep\.|Speaker|Assembly ?man|Assembly ?woman)\s', re.I)
NOT_ORG = re.compile(r'^(State )?(Senator|Sen\.|Representative|Rep\.|Speaker)\s|\b(Senate|Assembly) District\b|'
                     r'^(Office of|Staff (to|for)) (Senator|Sen\.|Representative|Rep\.)|^(self|myself|citizen|none\.?)$',
                     re.I)


def clean(fragment):
    fragment = re.sub(r'(?is)<(script|style)\b.*?</\1>', ' ', fragment or '')
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' ').split())


def iso(text, fmt):
    try:
        return datetime.strptime(text, fmt).date().isoformat()
    except (TypeError, ValueError):
        return ''


def record_links(page):
    """The Records of Committee Proceedings a bill history links to, in page order, without duplicates."""
    seen, out = set(), []
    for path, *_ in RECORD_LINK.findall(page):
        if path not in seen:
            seen.add(path)
            out.append(BASE + path)
    return out


def person(item):
    """'Andria Roberts - NORML' -> ('Andria Roberts', 'NORML'); 'Miranda Robinson' -> ('Miranda Robinson', '')."""
    name, sep, org = item.partition(' - ')
    return name.strip(), (org.strip() if sep else '')


def parse_record(page, url, bill):
    """Organizations listed at each public hearing of one committee record, grouped by organization and list."""
    m = TITLE.search(page)
    title = clean(m.group(1)) if m else ''
    tp = TITLE_PARTS.match(title)
    main = page.split('id="main_content"', 1)[-1]
    flat = clean(main)
    chamber = re.search(r'\b(Senate|Assembly|Joint) Record of Committee Proceedings\b', flat)
    committee = tp.group(2) if tp else ''
    chamber_name = chamber.group(1) if chamber else {'senate': 'Senate', 'assembly': 'Assembly', 'joint': 'Joint'}.get(
        url.split('/related/records/')[-1].split('/')[0], '')
    record_date = tp.group(3) if tp and tp.group(3) else ''
    out, index = [], {}
    for piece in DATE_AT.split(flat):
        h = HEARING.match(piece)
        if not h:
            continue
        body = piece.split('______', 1)[0]
        parts = LIST_RE.split(body)
        for i in range(1, len(parts) - 1, 2):
            heading, items = parts[i], parts[i + 1]
            kind, _, side = heading.partition(' ')
            for item in items.split('·'):
                item = item.strip().rstrip(';').strip()
                if not item or item.lower().rstrip('.') == 'none':
                    continue
                name, org = person(item)
                if not org or LEGISLATOR.match(name) or NOT_ORG.search(org):
                    continue  # someone who came for themselves, a legislator, or legislative staff
                key = (org.lower(), h.group(1), heading)
                if key in index:
                    if name and {'name': name} not in index[key]['witnesses']:
                        index[key]['witnesses'].append({'name': name})
                    continue
                rec = {'organization': org, 'bill': bill['bill_number'], 'bill_title': bill.get('title', ''),
                       'topic': bill.get('topic') or topic_of(bill.get('title', '')),
                       'position': POSITION[side], 'position_as_filed': heading,
                       'appearance': 'Testified' if kind == 'Appearances' else 'Registered, not testifying',
                       'position_dates': h.group(1), 'hearing_date': iso(h.group(1), '%B %d, %Y'),
                       'committee': f'{chamber_name} {committee}'.strip(), 'chamber': chamber_name,
                       'record_title': title, 'record_date': iso(record_date, '%m/%d/%Y') or record_date,
                       'witnesses': [{'name': name}] if name else [], 'session': bill.get('session_name', ''),
                       'source': {'name': SOURCE, 'url': url}, 'record_pdf': url + '.pdf'}
                if bill.get('state_link'):
                    rec['bill_link'] = bill['state_link']
                index[key] = rec
                out.append(rec)
    return out


def known_bills():
    """{(year, 'AB440'): bill} from data/state-votes/WI.json (session_name '2021 Regular Session')."""
    out = {}
    if not VOTES_FILE.exists():
        return out
    rec = json.loads(VOTES_FILE.read_text(encoding='utf-8'))
    for b in rec.get('bills', []):
        y = re.match(r'(\d{4})', b.get('session_name', ''))
        n = (b.get('bill_number') or '').replace(' ', '').upper()
        if y and re.fullmatch(r'[AS]B\d+', n):
            out[(int(y.group(1)), n)] = b
    return out


def positions(today=None, fetcher=None):
    f = fetcher or vc.Fetcher(delay=1.0, timeout=120)
    t0, out = time.monotonic(), []
    try:  # the Ethics Commission's per-bill lobbying positions: robots.txt disallows the whole site
        f.get(LOBBYING)
    except Exception:  # noqa: BLE001  (logged by the Fetcher as an attempt)
        pass
    known, read_any = known_bills(), False
    for year in wv.sessions(today):
        if time.monotonic() - t0 > BUDGET:
            f.log.append({'source': f'{wv.session_name(year)} bill lists', 'tried_on': date.today().isoformat(),
                          'result': 'not read: time budget used'})
            continue
        picked = {}
        for house, _ in wv.HOUSES:
            try:
                listed = wv.bills(f.text(wv.BILLS.format(y=year, house=house)))
                read_any = True
            except Exception:  # noqa: BLE001
                continue
            for key, b in listed.items():
                kb = known.get((year, key))
                if kb or CANNABIS.search(b['title']):
                    picked[key] = {'bill_number': b['label'], 'title': (kb or {}).get('title') or b['title'],
                                   'topic': (kb or {}).get('topic') or topic_of(b['title']),
                                   'session_name': wv.session_name(year), 'state_link': b['link'],
                                   'status': b.get('status', '')}
        for (y, key), kb in known.items():  # a bill in the votes file that the lists did not show
            if y == year and key not in picked:
                picked[key] = dict(kb, state_link=kb.get('state_link') or
                                   f"{BASE}/{year}/proposals/reg/{'asm' if key.startswith('A') else 'sen'}/bill/{key.lower()}")
        for key, bill in picked.items():
            if time.monotonic() - t0 > BUDGET:
                f.log.append({'url': bill['state_link'], 'tried_on': date.today().isoformat(),
                              'result': 'not read: time budget used'})
                continue
            try:
                links = record_links(f.text(bill['state_link']))
            except Exception:  # noqa: BLE001
                continue
            for url in links:
                try:
                    rows = parse_record(f.text(url), url, bill)
                except Exception:  # noqa: BLE001
                    continue
                out.extend(rows)
                f.log[-1]['result'] = f'{len(rows)} organization positions'
    if not read_any:
        return None, f.log
    return out, f.log

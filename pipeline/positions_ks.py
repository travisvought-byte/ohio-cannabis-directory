"""Kansas: organizations that registered a position on the state's cannabis bills, from committee testimony.

What is read (all on the Kansas Legislature's own site, www.kslegislature.gov):
- Every cannabis bill's committee testimony. Each committee lists, per hearing, the presenter, the organization, a
  "Topic" that carries the position as filed ("SB135 Opponent written only", "Proponent", "HB2173 Neutral",
  "nuetral on SB263") and a link to the testimony document and the minutes.
  - 2023 on (new site): the bill page itself, /li/<biennium>/measures/<bill>/, section "Testimony & Minutes", one
    table per committee.
  - 2017-2022 (old archive): /li_<year>/<biennium>/measures/<BILL>/testimony, one table per committee.
- Which bills: the cannabis bills in data/state-votes/KS.json (bills with roll calls), plus every bill whose title
  matches pipeline.legiscan_votes.CANNABIS in the Legislature's own bill lists, so bills heard in committee but never
  voted on are covered too: the public API's measures list (/api/v1/measures/?biennium=, no key; anonymous use is
  limited to 30 requests a minute, so API requests are spaced 2.1 seconds apart) for 2023 on, and the old archive's
  bill-list data files (as pipeline/ks_votes.py reads them) for 2017-2022. Newest biennium first, within a time budget.

Positions: Proponent -> Support, Opponent -> Oppose, Neutral (also spelled "nuetral" on some pages) -> Neutral. The
Topic text is kept as filed in position_as_filed; "written only" / "oral" is kept as appearance. A row whose Topic
states no position (bill briefs, balloon amendments, overviews) is not a position and is left out.

Organizations only: rows whose organization is a person appearing for themselves ("private citizen", "Citizen",
blank, a town such as "Inman KS", a job such as "Addictions Counselor") or a legislator ("Kansas State Senator",
"Kansas House of Representatives District 77", "Former State Senator", "Legislature") are left out, as are the
Revisor of Statutes' staff briefings. State agencies, counties, sheriffs and police departments are organizations and
are kept. One record per organization, bill, position, committee and hearing day; every presenter and document of
that group is kept.

robots.txt: www.kslegislature.gov/robots.txt answered 404 (December 21, 2026), so nothing is disallowed; requests go
through votes_common.Fetcher, which checks it anyway. Layouts checked from GitHub Actions on December 21, 2026 (probes
pos-ks r1-r8): 2025-2026 (SB 248), 2023-2024 (SB 135, HB 2168), 2021-2022 (HB 2563), 2019-2020 (HB 2173) and
2017-2018 (SB 263, HB 2566). A bill that had no hearing has no "Testimony & Minutes" section and yields nothing.
Special sessions (/li_2020s/, /li_2021s/) are not read: no cannabis bill was found there by the votes pull. Not used: third-party aggregators; the testimony PDFs
themselves (the table already states the organization and position).
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import time
from pathlib import Path
from urllib.parse import urlencode, urljoin

from pipeline import votes_common as vc
from pipeline.legiscan_votes import CANNABIS, topic_of

ROOT = Path(__file__).resolve().parent.parent
VOTES = ROOT / 'data/state-votes/KS.json'
BASE = 'https://www.kslegislature.gov'
API = BASE + '/api/v1/'
NEW_FROM = 2023
OLD_BIENNIA = (('li_2022', 'b2021_22', 2021, 2022), ('li_2020', 'b2019_20', 2019, 2020), ('li_2018', 'b2017_18', 2017, 2018))
SOURCE = 'Kansas Legislature, committee testimony'

POS = re.compile(r'\b(proponents?|opponents?|neutral|nuetral)\b', re.I)
POS_WORD = {'proponent': 'Support', 'opponent': 'Oppose', 'neutral': 'Neutral', 'nuetral': 'Neutral'}
SELF = re.compile(r"""^(?:
      [\s\-\u2013\u2014.]* | n/?a | none | self | myself | individual | personal | private | private\s+citizen
    | (?:concerned\s+|kansas\s+|private\s+)?citizen | resident | constituent | retired(?:\b.*)?
    | (?:former\s+)?(?:kansas\s+)?(?:state\s+)?(?:senator|representative|legislator)(?:\b.*)?
    | former\b.* | (?:kansas\s+)?legislature | kansas\s+senate(?:\b.*)? | kansas\s+house(?:\b.*)?
    | (?:the\s+)?(?:office\s+of\s+)?(?:the\s+)?revisor(?:\s+of\s+statutes)?
    )$""", re.I | re.X)
PLACE = re.compile(r"^(?:[A-Z][a-z.'\-]+\s){1,3}[A-Z]{2}$")  # "Inman KS", "Reno County KS", "St Pete Beach FL"
JOB = re.compile(r'^(?:[A-Za-z]+\s){0,2}(?:counselor|nurse|physician|doctor|parent|mother|father|patient|veteran|'
                 r'student|teacher|pastor|grandparent|caregiver|farmer)s?$', re.I)


def clean(s):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', s or '')).split())


def is_organization(name):
    name = clean(name)
    return bool(name) and not (SELF.match(name) or PLACE.match(name) or JOB.match(name))


def bill_label(raw):
    m = re.match(r'\s*([A-Za-z]+)\s*0*(\d+)\s*$', raw or '')
    return f'{m[1].upper()} {m[2]}' if m else (raw or '').strip().upper()


def iso_date(text):
    t = re.sub(r'^[A-Za-z]{3,9},\s*', '', clean(text))
    for fmt in ('%b %d, %Y', '%B %d, %Y', '%m/%d/%Y'):
        try:
            return dt.datetime.strptime(t, fmt).date().isoformat()
        except ValueError:
            pass
    return ''


def testimony_url(bill):
    """The page that lists a bill's committee testimony: the bill page (2023 on) or its /testimony page (2017-2022)."""
    link = bill.get('state_link') or bill.get('url') or ''
    if re.search(r'/li_\d{4}s?/', link):
        return re.sub(r'/measures/([a-z]+\d+)/?$', lambda m: f'/measures/{m[1].upper()}/testimony', link, flags=re.I)
    return link


# ---------------------------------------------------------------- parsing

def _rows_new(page):
    """2023 on: <details class="testimony-committee"> blocks, cells marked with data-label."""
    for block in re.findall(r'(?s)<details class="testimony-committee">(.*?)</details>', page):
        link = re.search(r'(?s)<a href="([^"]+)"[^>]*class="testimony-committee-link"[^>]*>(.*?)</a>', block)
        committee, curl = (clean(link[2]).replace(' \u00b7 ', ' '), urljoin(BASE, link[1])) if link else ('', '')
        for row in re.findall(r'(?s)<tr>(.*?)</tr>', block):
            cells = {k: v for k, v in re.findall(r'(?s)<td[^>]*data-label="([^"]+)"[^>]*>(.*?)</td>', row)}
            if not cells:
                continue
            minutes = re.search(r'href="([^"]+)"', cells.get('Minutes', ''))
            pdf = re.search(r'href="([^"]+)"', cells.get('PDF', ''))
            yield {'committee': committee, 'committee_url': curl, 'date': clean(cells.get('Hearing Date')),
                   'presenter': clean(cells.get('Presenter')), 'organization': clean(cells.get('Organization')),
                   'topic': clean(cells.get('Topic')), 'minutes_url': urljoin(BASE, html.unescape(minutes[1])) if minutes else '',
                   'document_url': urljoin(BASE, html.unescape(pdf[1])) if pdf else ''}


def _rows_old(page):
    """2017-2022: an <h3 class="bill_history_header"> committee heading, then a table with a header row."""
    parts = re.split(r'(?s)<h3 class="bill_history_header">\s*<a href="([^"]+)">(.*?)</a>\s*</h3>', page)
    for i in range(1, len(parts) - 2, 3):
        curl, committee, body = urljoin(BASE, parts[i]), clean(parts[i + 1]), parts[i + 2]
        head = [clean(h) for h in re.findall(r'(?s)<th[^>]*>(.*?)</th>', body)]
        for row in re.findall(r'(?s)<tr>(.*?)</tr>', body):
            raw = re.findall(r'(?s)<td[^>]*>(.*?)</td>', row)
            if not raw or len(raw) != len(head):
                continue
            cells = dict(zip(head, raw))
            minutes = re.search(r'href="([^"]+)"', cells.get('Minutes', ''))
            doc = re.search(r'href="([^"]+)"', cells.get('Testimony', ''))
            yield {'committee': committee, 'committee_url': curl, 'date': clean(cells.get('Hearing Date')),
                   'presenter': clean(cells.get('Presenter')), 'organization': clean(cells.get('Organization')),
                   'topic': clean(cells.get('Topic')), 'minutes_url': urljoin(BASE, html.unescape(minutes[1])) if minutes else '',
                   'document_url': urljoin(BASE, html.unescape(doc[1])) if doc else ''}


def parse(page, url, bill):
    """Organizations' positions on one bill's testimony page. Returns (positions, rows seen, rows left out)."""
    rows = list(_rows_new(page)) if 'testimony-committee' in page else list(_rows_old(page))
    groups, left_out = {}, 0
    for r in rows:
        m = POS.search(r['topic'])
        if not m or not is_organization(r['organization']):
            left_out += 1
            continue
        position = POS_WORD[m[1].lower().rstrip('s')]
        written = re.search(r'written', r['topic'], re.I)
        oral = re.search(r'\boral\b', r['topic'], re.I)
        appearance = 'Written only' if written and not oral else 'Oral' if oral and not written else ''
        key = (' '.join(r['organization'].lower().split()), position, r['committee'], r['date'])
        g = groups.get(key)
        if not g:
            chamber = re.match(r'(House|Senate)\b', r['committee'])
            g = groups[key] = {
                'organization': r['organization'], 'bill': bill['bill_number'], 'bill_title': bill.get('title', ''),
                'topic': bill.get('topic') or topic_of(bill.get('title', '')), 'position': position,
                'position_as_filed': r['topic'], 'appearance': appearance, 'position_dates': r['date'],
                'hearing_date': iso_date(r['date']), 'chamber': chamber[1] if chamber else '',
                'committee': r['committee'], 'committee_url': r['committee_url'], 'witnesses': [], 'documents': [],
                'minutes_url': r['minutes_url'], 'session': bill.get('session_name', ''),
                'source': {'name': SOURCE, 'url': url}}
        elif r['topic'] not in g['position_as_filed'].split('; '):
            g['position_as_filed'] += '; ' + r['topic']
            if appearance != g['appearance']:
                g['appearance'] = ''
        if r['presenter'] and {'name': r['presenter']} not in g['witnesses']:
            g['witnesses'].append({'name': r['presenter']})
        if r['document_url']:
            g['documents'].append({'url': r['document_url'], 'topic': r['topic'], 'presenter': r['presenter']})
        if not g['minutes_url']:
            g['minutes_url'] = r['minutes_url']
    return list(groups.values()), len(rows), left_out


# ---------------------------------------------------------------- which bills

def _parse_measure_list(text):
    from pipeline.ks_votes import parse_measure_list  # same reader as the votes pull
    return parse_measure_list(text, BASE)


def _data_scripts(text):
    from pipeline.ks_votes import data_scripts
    return data_scripts(text)


def new_bienniums(today):
    last = today.year if today.year % 2 else today.year - 1
    return [(f'b{y}_{str(y + 1)[2:]}', y, y + 1) for y in range(last, NEW_FROM - 1, -2)]


class Run:
    def __init__(self, html_fetcher=None, api_fetcher=None, budget_minutes=40, today=None):
        self.html = html_fetcher or vc.Fetcher(delay=1.0)
        self.api = api_fetcher or vc.Fetcher(delay=2.1)
        self.deadline = time.time() + budget_minutes * 60
        self.today = today or dt.date.today()
        self.notes = []

    def late(self, what):
        if time.time() > self.deadline:
            self.notes.append({'url': what, 'tried_on': self.today.isoformat(), 'result': 'skipped: time budget used up'})
            return True
        return False

    def api_measures(self, bcode):
        url = API + 'measures/?' + urlencode({'biennium': bcode, 'limit': 1000})
        rows = []
        while url and url.startswith(BASE) and not self.late(url):
            data = json.loads(self.api.text(url, headers={'Accept': 'application/json'}))
            rows += data.get('results', []) if isinstance(data, dict) else list(data)
            url = data.get('next') if isinstance(data, dict) else None
        return rows

    def listed_bills(self):
        """Cannabis bills by title from the Legislature's own bill lists, newest biennium first."""
        out = []
        for bcode, y0, y1 in new_bienniums(self.today):
            sname = f'{y0}-{y1} Regular Sessions'
            try:
                measures = self.api_measures(bcode)
            except Exception:  # noqa: BLE001  (logged by the Fetcher)
                continue
            for m in measures:
                if m.get('biennium') not in (None, bcode) or not m.get('bill_no'):
                    continue
                short, long_ = m.get('short_title') or '', m.get('long_title') or ''
                if CANNABIS.search(f'{short} {long_}'):
                    out.append({'bill_number': bill_label(m['bill_no']), 'title': short or long_, 'session_name': sname,
                                'state_link': f"{BASE}/li/{bcode}/measures/{m['bill_no'].lower()}/"})
        for li, bcode, y0, y1 in OLD_BIENNIA:
            root = f'{BASE}/{li}/{bcode}/measures/bills/'
            if self.late(root):
                break
            try:
                page = self.html.text(root)
            except Exception:  # noqa: BLE001
                continue
            listed = _parse_measure_list(page)
            for src in _data_scripts(page):
                try:
                    listed.update(_parse_measure_list(self.html.text(urljoin(root, src))))
                except Exception:  # noqa: BLE001
                    pass
            for b in listed.values():
                if CANNABIS.search(b['title']):
                    out.append({'bill_number': b['bill'], 'title': b['title'], 'session_name': f'{y0}-{y1} Regular Sessions',
                                'state_link': b['url']})
        return out


def _year(bill):
    m = re.match(r'(\d{4})', bill.get('session_name') or '')
    return int(m[1]) if m else 0


def positions(html_fetcher=None, api_fetcher=None, budget_minutes=40, today=None, votes_path=VOTES):
    run = Run(html_fetcher, api_fetcher, budget_minutes, today)
    bills = []
    if Path(votes_path).exists():
        bills = json.loads(Path(votes_path).read_text(encoding='utf-8')).get('bills', [])
    bills = bills + run.listed_bills()
    seen, todo = set(), []
    for b in sorted(bills, key=_year, reverse=True):
        key = (b.get('session_name'), bill_label(b.get('bill_number')))
        if key in seen or not testimony_url(b):
            continue
        seen.add(key)
        todo.append(dict(b, bill_number=bill_label(b.get('bill_number'))))
    out, attempts = [], []
    for bill in todo:
        url = testimony_url(bill)
        if run.late(url):
            break
        try:
            page = run.html.text(url)
        except Exception as e:  # noqa: BLE001
            attempts.append({'url': url, 'tried_on': run.today.isoformat(), 'result': f'failed: {e}'})
            continue
        rows, seen_rows, left_out = parse(page, url, bill)
        out.extend(rows)
        attempts.append({'url': url, 'read_on': run.today.isoformat(),
                         'result': f'{len(rows)} organization positions from {seen_rows} testimony rows '
                                   f'({left_out} left out: no position stated, people for themselves, legislators)'})
    attempts = run.api.log + [a for a in run.html.log if a['url'] not in {x['url'] for x in attempts}] + attempts + run.notes
    if not any(a.get('read_on') and ('/testimony' in a['url'] or '/li/b' in a['url']) for a in attempts):
        return None, attempts
    return out, attempts

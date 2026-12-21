"""Maryland: organizations that took a position on cannabis bills, from the General Assembly's own committee witness
lists (mgaleg.maryland.gov). Owner direction, December 12 and 21, 2026. Called by pipeline/bill_positions.py.

What is read
- The cannabis bills in data/state-votes/MD.json (written by pipeline/md_votes.py from the General Assembly's bill master
  lists). For each bill, its witness list page, the one the bill page links as "Committee Testimony - Witness List":
  https://mgaleg.maryland.gov/mgawebsite/Legislation/WitnessSignup/HB0556?ys=2023RS
- That page names the bill and title (<h4>), each committee hearing with its date and time (<h5>Economic Matters
  2/17/2023 1:00:00 PM</h5>), the time the list was printed ("As of: ..."), and one table (id legislationTestimony):
  Name, Organization, Position, Testimony, Committee. Position is the code the witness filed: FAV (favorable), UNF
  (unfavorable), FWA (favorable with amendments) or INFO (informational only). Testimony gives how the witness
  appeared (In Person - Oral Testimony, Virtual - Oral Testimony, No Testimony) and links each written testimony PDF
  the witness filed (/cmte_testimony/<year>/<committee>/...pdf); a row with only a PDF is written testimony and is kept with
  an empty testimony field, as printed. Committee is the committee's code (ECM, JPR, FIN ...).
- FAV -> Support, UNF -> Oppose, FWA -> Amend, INFO -> 'On (neither for nor against)'. The filed code is kept in
  position_as_filed.

Robots and limits
- mgaleg.maryland.gov answers 404 for robots.txt (checked December 21, 2026), which means no rules; Fetcher still checks
  it on every run and honours any Crawl-delay. One page per bill, newest sessions first, inside a time budget.
- Witness list pages exist from the 2020 session; the 2019 and 2018 pages answer HTTP 500 (checked December 21,
  2026). When a session's first page answers 500, the rest of that session is logged as not requested.

What is not used, and why
- People who appeared for themselves (no organization, or "N/A", "None", "Self", "Parent", "Independent" or their own
  name as the organization)
  are left out: the record is of organizations. So are the bill sponsors and other members of the General Assembly
  testifying as legislators, and the "Testimony, All" row (the committee's combined testimony file, which takes no
  position).
- The testimony PDFs themselves are not downloaded: the list gives each one's address and title, which are kept.
- No third-party source is used.
"""
from __future__ import annotations

import html
import json
import re
import time
import urllib.error
from datetime import date
from pathlib import Path

from pipeline.legiscan_votes import topic_of
from pipeline.votes_common import Fetcher

ROOT = Path(__file__).resolve().parent.parent
VOTES = ROOT / 'data/state-votes/MD.json'
BASE = 'https://mgaleg.maryland.gov'
WITNESS = BASE + '/mgawebsite/Legislation/WitnessSignup/{bill}?ys={code}'
SOURCE = 'Maryland General Assembly, committee witness list'
FIRST_SESSION = 2020  # earlier witness list pages answer HTTP 500

POSITIONS = {'FAV': 'Support', 'UNF': 'Oppose', 'FWA': 'Amend', 'INFO': 'On (neither for nor against)'}
NOT_AN_ORG = {'', 'na', 'n a', 'none', 'no', 'self', 'myself', 'me', 'individual', 'personal', 'citizen',
              'private citizen', 'concerned citizen', 'constituent', 'resident', 'retired', 'n', 'independent', 'parent',
              'concerned parent', 'mother', 'father', 'student', 'patient', 'veteran', 'voter', 'taxpayer',
              'individual taxpayer', 'maryland resident', 'retired judge', 'year', 'amendment'}
LEGISLATURE = re.compile(r'(?i)^(the )?(maryland )?(general assembly|house of delegates|state senate|senate of maryland)'
                         r'( of maryland)?$')
LEGISLATOR = re.compile(r'(?i)(^|,\s*)(delegate|senator|del\.|sen\.)(?=\s|$)')
ORG_WORD = re.compile(r'(?i)\b(llc|l\.l\.c|inc|corp|corporation|co|company|associates|association|group|firm|law|'
                      r'partners|consulting|services|foundation|holdings|pllc|llp|ltd)\b|&')


def clean(fragment):
    text = re.sub(r'(?is)<br\s*/?>', '\n', fragment or '')
    text = html.unescape(re.sub(r'<[^>]+>', ' ', text))
    return '\n'.join(' '.join(line.split()) for line in text.splitlines() if line.strip())


def flat(fragment):
    return ' '.join(clean(fragment).split())


def mdy_iso(text):
    m = re.fullmatch(r'(\d{1,2})/(\d{1,2})/(\d{4})', text or '')
    return f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}' if m else ''


def code_of(link):
    """('HB0556', '2023RS') from a bill's state_link."""
    m = re.search(r'Details/([a-z]+\d+)\?ys=(\w+)', link or '', re.I)
    return (m[1].upper(), m[2].upper()) if m else (None, None)


def hearings(page):
    """[(committee name, 'M/D/YYYY', 'h:mm:ss PM')] in page order."""
    return [(' '.join(n.split()), d, t) for n, d, t in
            re.findall(r'<h5>\s*([^<]*?)\s+(\d{1,2}/\d{1,2}/\d{4})\s+(\d{1,2}:\d{2}(?::\d{2})?\s*[AP]M)\s*</h5>', page)]


def committee_names(codes, heard):
    """Committee code -> name. The hearings are printed in the same order as the codes first appear in the table, so
    the two lists are paired in order, and only when they are the same length and each name starts with its code's
    letter (ECM - Economic Matters, JPR - Judicial Proceedings, FIN - Finance). Otherwise no name is given."""
    names = []
    for n, _, _ in heard:
        if n not in names:
            names.append(n)
    if len(names) != len(codes) or any(c[:1].upper() != n[:1].upper() for c, n in zip(codes, names)):
        return {}
    return dict(zip(codes, names))


def is_person(name, org):
    """True when the row is a person appearing for themselves or a legislator, not an organization."""
    o = ' '.join(re.sub(r'[^a-z0-9 ]+', ' ', org.lower()).split())
    if o in NOT_AN_ORG or LEGISLATURE.match(org.strip()) or LEGISLATOR.search(name):
        return True
    last = re.sub(r'[^a-z ]+', ' ', name.split(',')[0].lower()).split()
    words = o.split()
    # "Chris Alleva" filed by "Alleva, Christopher": the witness's own name, not a firm named for them
    return bool(last) and len(words) <= 4 and last[-1] in words and not ORG_WORD.search(org)


def parse(page, url, bill):
    """Organizations on one witness list page. One record per organization, committee and filed position, with every
    witness who signed up for it."""
    t = re.search(r'(?is)<table[^>]+id="legislationTestimony"[^>]*>(.*?)</table>', page)
    if not t:
        return None
    head = re.search(r'(?is)<h4[^>]*>(.*?)</h4>', page)
    title = re.sub(r'^\s*[A-Z]+\d+\s*-\s*', '', flat(head[1])) if head else ''
    as_of = re.search(r'As of:\s*([\d/]+ [\d:]+ [AP]M)', page)
    heard = hearings(page)
    rows = []
    for tr in re.findall(r'(?is)<tr[^>]*>(.*?)</tr>', t[1]):
        tds = re.findall(r'(?is)<td[^>]*>(.*?)</td>', tr)
        if len(tds) != 5:
            continue
        name, org, code, testimony, committee = tds
        docs = [{'title': flat(x), 'url': BASE + h if h.startswith('/') else h}
                for h, x in re.findall(r'''(?is)<a[^>]+href=["']([^"']+)["'][^>]*>(.*?)</a>''', testimony)]
        mode = clean(re.sub(r'(?is)<a\b.*?</a>', ' ', testimony))
        rows.append({'name': flat(name), 'organization': flat(org), 'code': flat(code).upper(), 'committee': flat(committee),
                     'testimony': mode.replace('\n', '; '), 'documents': docs})
    codes = []
    for r in rows:
        if r['committee'] and r['committee'] not in codes:
            codes.append(r['committee'])
    names = committee_names(codes, heard)
    groups = {}
    for r in rows:
        if is_person(r['name'], r['organization']):
            continue
        key = (r['organization'].lower(), r['committee'], r['code'])
        cname = names.get(r['committee'], '')
        held = [(d, tm) for n, d, tm in heard if n == cname]
        rec = groups.get(key)
        if rec is None:
            rec = groups[key] = {
                'organization': r['organization'], 'bill': bill['bill_number'], 'bill_title': bill.get('title') or title,
                'title_on_list': title, 'topic': bill.get('topic') or topic_of(bill.get('title') or title),
                'position': POSITIONS.get(r['code'], 'Not stated'), 'position_as_filed': r['code'],
                'position_dates': ', '.join(d for d, _ in held), 'hearing_dates': [mdy_iso(d) for d, _ in held],
                'hearing_times': [tm for _, tm in held], 'committee': cname or r['committee'],
                'committee_code': r['committee'], 'witnesses': [], 'session': bill.get('session_name', ''),
                'list_as_of': as_of[1] if as_of else '', 'source': {'name': SOURCE, 'url': url}}
        rec['witnesses'].append({'name': r['name'], 'testimony': r['testimony'], 'documents': r['documents']})
    return list(groups.values())


def positions(budget_minutes=30, delay=1.0, votes_path=VOTES):
    today = date.today().isoformat()
    if not Path(votes_path).exists():
        return None, [{'source': SOURCE, 'tried_on': today, 'result': 'waiting: needs data/state-votes/MD.json'}]
    bills = json.loads(Path(votes_path).read_text(encoding='utf-8')).get('bills', [])
    todo, attempts = [], []
    for b in bills:
        number, code = code_of(b.get('state_link'))
        if not (number and code):
            continue
        if int(code[:4]) >= FIRST_SESSION:
            todo.append((code, number, b))
        else:
            attempts.append({'url': WITNESS.format(bill=number, code=code), 'tried_on': today,
                             'result': f'not requested: witness list pages begin with the {FIRST_SESSION} session '
                                       '(2018 and 2019 pages answered HTTP 500 on December 21, 2026)'})
    todo.sort(key=lambda x: (x[0][:4], x[0][4:] == 'RS', x[1]), reverse=True)
    f, out, dead = Fetcher(delay=delay), [], set()
    end = time.time() + budget_minutes * 60
    closed = None
    for code, number, bill in todo:
        url = WITNESS.format(bill=number, code=code)
        if closed or code in dead or time.time() > end:
            why = closed or ('session pages answered HTTP 500' if code in dead else 'run time budget used up')
            attempts.append({'url': url, 'tried_on': today, 'result': f'not requested: {why}'})
            continue
        try:
            page = f.text(url)
        except PermissionError:
            closed = 'robots.txt disallows the witness list pages'
            attempts.append({'url': url, 'tried_on': today, 'result': f'skipped: {closed}'})
            continue
        except urllib.error.HTTPError as e:
            attempts.append({'url': url, 'tried_on': today, 'result': f'failed: HTTP {e.code}'})
            if e.code == 500:
                dead.add(code)
            elif e.code in (401, 403, 429):
                closed = f'the site refused a request (HTTP {e.code})'
            continue
        except Exception as e:  # noqa: BLE001
            attempts.append({'url': url, 'tried_on': today, 'result': f'failed: {e}'})
            continue
        rows = parse(page, url, bill)
        if rows is None:
            attempts.append({'url': url, 'tried_on': today, 'result': 'failed: no witness table on the page '
                             '(login, bot check or changed page); not a review'})
            continue
        out.extend(rows)
        attempts.append({'url': url, 'read_on': today, 'result': f'{len(rows)} organization positions'})
    if not any(a.get('read_on') for a in attempts):
        return None, attempts or [{'source': SOURCE, 'tried_on': today, 'result': 'no cannabis bills from 2020 on'}]
    return out, attempts

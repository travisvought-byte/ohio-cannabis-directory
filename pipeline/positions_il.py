"""Illinois: organizations that filed committee witness slips on the cannabis bills in data/state-votes/IL.json.

Source (official, no account, key or terms): the Illinois General Assembly's own website, www.ilga.gov. Each bill's
status page links "Witness Slips", which lists the bill and each amendment as its own document, and each document has
a "Save Text File" export of every slip filed for its committee hearings:
- /Legislation/BillStatus/WitnessSlips?GAID=..&DocNum=..&DocTypeID=..&LegId=..&SessionID=..  the page: the documents
  (bill and amendments, each with its LegDocId) and the Proponents / Opponents / No Position counts of the first one.
- /Legislation/BillStatus/ExportWitnessSlips?legdocid=..&legislationname=..  pipe-separated text, one line per slip:
  Legislation|Name|Firm|Representation|Position|Committee|ScheduledDateTime  (probe, GitHub Actions, Dec 21, 2026).
So a bill costs one page plus one export per document. The export of a bill's first document is checked against the
page's own counts.

Positions: Proponent -> Support, Opponent -> Oppose, No Position On Merits -> 'On (neither for nor against)'; the
source's own word is kept as position_as_filed. A slip counts for the organization named under "Representation" (whom
the filer represents); the filer's name and "Firm, Business or Agency" are kept with it. Slips filed for the filer
themselves (Representation blank, Self, Myself, None, NA, Citizen, Patient, the filer's own name and the like) are
left out, names included, as the Texas witness lists are. Slips for one organization at one hearing on one document
with one position are one entry with every filer listed.

robots.txt (www.ilga.gov and my.ilga.gov, read December 21, 2026): disallows /account, /admin, /search and /api, and
asks "Crawl-delay: 10" in a second "User-agent: *" group that urllib.robotparser does not read, so the ten-second
delay is set here directly; the pages used are not disallowed. my.ilga.gov is not used (the same pages are on
www.ilga.gov). The file repository ftp.ilga.gov, which robots.txt points automated systems to, holds bill status,
text and committee files but no witness slips, so the slips are read from the website.

TLS: www.ilga.gov sends its certificate without the issuing intermediate; pipeline.il_votes.install_tls() adds the
committed public intermediate (pipeline/certs/) to the normal system store, with full verification.
Older General Assemblies: the site shows a past GA's pages only with the cookies its own GA selector sets
(il_votes.ga_cookie); without them the page names no bill (probe, December 21, 2026), which is recorded as a failed
read, never as an empty list.

Not used: the per-tab WitnessSlipsStream fragments (the export gives the same slips in one request; the stream adds
the chamber in its hearing heading, which the export does not print, so chamber is not recorded); third-party copies.
Expected size: 18 bills, about 70 requests at ten seconds (12 minutes); newest General Assembly first, with a time
budget. A bill not read this run keeps its previous entries from data/bill-positions/IL.json.
"""
from __future__ import annotations

import html
import json
import re
import time
import urllib.parse
from datetime import date
from pathlib import Path

from pipeline import votes_common as vc
from pipeline.legiscan_votes import topic_of

ROOT = Path(__file__).resolve().parent.parent
VOTES_FILE = ROOT / 'data' / 'state-votes' / 'IL.json'
OLD_FILE = ROOT / 'data' / 'bill-positions' / 'IL.json'
BASE = 'https://www.ilga.gov'
PAGE = BASE + '/Legislation/BillStatus/WitnessSlips?GAID={GAID}&DocNum={DocNum}&DocTypeID={DocTypeID}&LegId={LegId}&SessionID={SessionID}'
EXPORT = BASE + '/Legislation/BillStatus/ExportWitnessSlips?legdocid={doc}&legislationname={name}'
CRAWL_DELAY = 10.0
BUDGET = 35 * 60  # seconds of requests; the positions job is shared by every state
SOURCE_NAME = 'Illinois General Assembly, committee witness slips'

POSITION = {'proponent': 'Support', 'opponent': 'Oppose', 'no position on merits': 'On (neither for nor against)',
            'no position': 'On (neither for nor against)'}
TITLE = re.compile(r'<title>[^<]*Witness Slips for ([A-Z]+)0*(\d+)\s*</title>')
DOC_LINK = re.compile(r'<a href="/Legislation/BillStatus/WitnessSlips\?LegDocId=(\d+)&amp;[^"]*">\s*([^<]+?)\s*</a>')
EXPORT_LINK = re.compile(r'ExportWitnessSlips\?legdocid=(\d+)&(?:amp;)?legislationname=([A-Za-z0-9]+)')
TAB = re.compile(r'id="tab-\d"[^>]*tabname=(prop|opp|nopos)"[^>]*>\s*[^<:]*:\s*(\d+)\s*<')
TAB_WORD = {'prop': 'Proponent', 'opp': 'Opponent', 'nopos': 'No Position'}
GA_NAME = re.compile(r'(\d+)(?:st|nd|rd|th) General Assembly \((\d{4})-(\d{4})\)')

PERSON_WORDS = (r'citizens?|residents?|individuals?|patients?|parents?|mothers?|fathers?|moms?|dads?|voters?|taxpayers?|'
                r'constituents?|caregivers?|students?|retirees?|retired|consumers?|persons?|homeowners?|myself|self|me|'
                r'grandparents?')
SELF = re.compile(rf'(?:(?:on behalf of|representing|for|just|a|an|my|concerned|private|individual|illinois|il|us|local|'
                  rf'registered|medical|cannabis|legal|disabled|proud)\s+)*(?:{PERSON_WORDS})'
                  rf'(?:\s+(?:and|&)\s+(?:my\s+)?(?:{PERSON_WORDS}))*(?:\s+(?:of|in|from)\s+.+)?')
NOBODY = re.compile(r'(?:my )?family|none|no one|nobody|nothing|no|na|n a|not applicable|personal|private|me|i|self|myself|n|x|unaffiliated|'
                    r'independent|no organization|no affiliation|not affiliated|not representing anyone|nobody but myself')


def norm(text):
    return ' '.join(re.sub(r'[^a-z0-9& ]+', ' ', (text or '').lower()).split())


def is_self(representation, name):
    """True when a slip is filed for the filer themselves rather than for an organization."""
    r = norm(representation)
    if not r or NOBODY.fullmatch(r) or SELF.fullmatch(r):
        return True
    if re.search(r'\b(my ?self|self)\b', r):
        return True
    n = norm(name)
    return bool(n) and (r == n or n in r)


def ga_of(session_name):
    m = GA_NAME.search(session_name or '')
    return (int(m[1]), int(m[2]), int(m[3])) if m else None


def bill_ids(state_link):
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(state_link or '').query))
    need = ('GAID', 'DocNum', 'DocTypeID', 'LegId', 'SessionID')
    return {k: q[k] for k in need} if all(q.get(k) for k in need) else None


def ga_cookie(gaid, gnum, y1, y2):
    from pipeline.il_votes import ga_cookie as cookie
    return cookie(gaid, gnum, y1, y2)


def read_page(page, kind, number):
    """{'documents': [(legdocid, label)], 'export': (legdocid, legislationname) or None, 'counts': {...}}, or None when
    the page does not name this bill (an older GA read without its cookies shows an empty page)."""
    t = TITLE.search(page)
    if not t or t[1] != kind or int(t[2]) != int(number):
        return None
    docs, seen = [], set()
    for doc, label in DOC_LINK.findall(page):
        if doc not in seen:
            seen.add(doc)
            docs.append((doc, re.sub(r'\s+', ' ', html.unescape(label)).strip()))
    ex = EXPORT_LINK.search(page)
    counts = {TAB_WORD[k]: int(n) for k, n in TAB.findall(page)}
    if not docs and ex:
        docs = [(ex[1], ex[2])]
    return {'documents': docs, 'export': (ex[1], ex[2]) if ex else None, 'counts': counts,
            'legislation': ex[2] if ex else f'{kind}{int(number)}'}


def parse_export(text):
    """(rows, bad_lines): rows are dicts keyed by the export's own header."""
    lines = [ln for ln in text.replace('\r\n', '\n').replace('\r', '\n').split('\n') if ln.strip()]
    if not lines or not lines[0].lstrip('\ufeff').startswith('Legislation|'):
        raise ValueError('not a witness slip export (no Legislation|Name|... header)')
    head = [h.strip() for h in lines[0].lstrip('\ufeff').split('|')]
    rows, bad = [], []
    for ln in lines[1:]:
        cells = ln.split('|')
        if len(cells) != len(head):
            bad.append(ln[:200])
            continue
        rows.append({h: ' '.join(c.split()) for h, c in zip(head, cells)})
    return rows, bad


def position_word(text):
    t = norm(text)
    if t in POSITION:
        return POSITION[t]
    return next((v for k, v in POSITION.items() if t.startswith(k)), text or 'Not stated')


def build(rows, bill, document, legdocid, url, page_url):
    """Groups a document's slips into one entry per organization, hearing and position. Returns (positions, left_out)."""
    groups, left_out = {}, 0
    title = bill.get('title', '')
    for r in rows:
        rep, name = r.get('Representation', ''), r.get('Name', '')
        if is_self(rep, name):
            left_out += 1
            continue
        when = r.get('ScheduledDateTime', '')
        key = (norm(rep), r.get('Position', ''), r.get('Committee', ''), when)
        g = groups.get(key)
        if not g:
            g = groups[key] = {
                'organization': rep, 'bill': bill['bill_number'], 'bill_title': title,
                'topic': bill.get('topic') or topic_of(title), 'position': position_word(r.get('Position', '')),
                'position_as_filed': r.get('Position', ''), 'position_dates': when[:10], 'hearing': when,
                'committee': r.get('Committee', ''), 'document': document, 'legislation': r.get('Legislation', ''),
                'leg_doc_id': legdocid, 'representation_as_filed': [], 'witnesses': [],
                'session': bill.get('session_name', ''), 'bill_link': bill.get('state_link', ''),
                'witness_slips_page': page_url, 'source': {'name': SOURCE_NAME, 'url': url}}
        if rep not in g['representation_as_filed']:
            g['representation_as_filed'].append(rep)
        w = {'name': name, 'firm': r.get('Firm', '')}
        if w not in g['witnesses']:
            g['witnesses'].append(w)
    out = sorted(groups.values(), key=lambda p: (p['hearing'], p['organization'].lower(), p['position']))
    return out, left_out


def count_check(rows, counts):
    """Compares an export with the page's Proponents / Opponents / No Position counts; '' when they agree."""
    if not counts:
        return 'page printed no counts'
    got = {'Proponent': 0, 'Opponent': 0, 'No Position': 0}
    for r in rows:
        p = norm(r.get('Position'))
        k = 'Proponent' if p.startswith('proponent') else 'Opponent' if p.startswith('opponent') else 'No Position'
        got[k] += 1
    diff = {k: (got.get(k, 0), counts[k]) for k in counts if got.get(k, 0) != counts[k]}
    return '' if not diff else 'export rows differ from the page counts ' + ', '.join(
        f'{k}: {a} in export, {b} on page' for k, (a, b) in diff.items())


def cannabis_bills(path=VOTES_FILE):
    if not path.exists():
        return []
    bills = json.loads(path.read_text(encoding='utf-8')).get('bills', [])
    return sorted(bills, key=lambda b: ((ga_of(b.get('session_name')) or (0,))[0], b.get('bill_number', '')), reverse=True)


def previous(path=OLD_FILE):
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text(encoding='utf-8')).get('positions', [])
    except (ValueError, OSError):
        return []


def positions(fetcher=None, bills=None, old=None, budget=BUDGET, clock=time.monotonic):
    today = date.today().isoformat()
    if bills is None:
        from pipeline.il_votes import install_tls
        install_tls()
        bills = cannabis_bills()
    if not bills:
        return None, [{'source': SOURCE_NAME, 'tried_on': today,
                       'result': 'waiting: no Illinois cannabis bills in data/state-votes/IL.json'}]
    f = fetcher or vc.Fetcher(delay=CRAWL_DELAY, timeout=120)
    old = previous() if old is None else old
    t0, out, attempts, unread, read_any = clock(), [], [], set(), False

    def get(url, hdr):
        try:
            body = f.text(url, headers=hdr)
            return body, None
        except Exception as e:  # noqa: BLE001  (refused, failed, robots): recorded, never retried another way
            return None, str(e) or e.__class__.__name__

    for bill in bills:
        key = (bill.get('session_name', ''), bill.get('bill_number', ''))
        ids, ga = bill_ids(bill.get('state_link')), ga_of(bill.get('session_name'))
        if not ids or not ga:
            attempts.append({'source': f'{key[0]} {key[1]}', 'tried_on': today, 'result': 'skipped: no bill link in the votes file'})
            unread.add(key)
            continue
        page_url = PAGE.format(**ids)
        if clock() - t0 > budget:
            attempts.append({'url': page_url, 'tried_on': today, 'result': 'not read this run (time budget); previous entries kept'})
            unread.add(key)
            continue
        hdr = {'Cookie': ga_cookie(ids['GAID'], *ga)}
        page, err = get(page_url, hdr)
        if page is None:
            attempts.append({'url': page_url, 'tried_on': today, 'result': f'failed: {err}'})
            unread.add(key)
            continue
        info = read_page(page, ids['DocTypeID'], ids['DocNum'])
        if not info:
            attempts.append({'url': page_url, 'tried_on': today,
                             'result': 'failed: the page did not show this bill (General Assembly not switched)'})
            unread.add(key)
            continue
        attempts.append({'url': page_url, 'read_on': today, 'result': f'{len(info["documents"])} documents'})
        read_any = True
        bill_rows, bill_ok = [], True
        for doc, label in info['documents']:
            url = EXPORT.format(doc=doc, name=info['legislation'])
            if clock() - t0 > budget:
                attempts.append({'url': url, 'tried_on': today, 'result': 'not read this run (time budget)'})
                bill_ok = False
                continue
            text, err = get(url, hdr)
            if text is None:
                attempts.append({'url': url, 'tried_on': today, 'result': f'failed: {err}'})
                bill_ok = False
                continue
            try:
                rows, bad = parse_export(text)
            except ValueError as e:
                attempts.append({'url': url, 'tried_on': today, 'result': f'failed: {e}'})
                bill_ok = False
                continue
            got, left = build(rows, bill, label, doc, url, page_url)
            note = count_check(rows, info['counts']) if info['export'] and info['export'][0] == doc else ''
            result = f'{label}: {len(rows)} slips; {len(got)} organization entries; {left} filed for the filer themselves, left out'
            if bad:
                result += f'; {len(bad)} lines not read (field count)'
            if note:
                result += f'; note: {note}'
            attempts.append({'url': url, 'read_on': today, 'result': result})
            bill_rows.extend(got)
        if bill_ok:
            out.extend(bill_rows)
        else:
            unread.add(key)  # a document missing: the bill keeps its previous entries rather than a partial list
    if not read_any:
        return None, attempts
    kept = [p for p in old if (p.get('session', ''), p.get('bill', '')) in unread]
    if kept:
        attempts.append({'source': SOURCE_NAME, 'result': f'{len(kept)} entries kept from the previous run for bills not read in full'})
    return out + kept, attempts

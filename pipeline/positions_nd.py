"""North Dakota: organizations that submitted testimony on cannabis bills, from the Legislative Assembly's own data files.

What is read (ndlegis.gov, the North Dakota Legislative Branch; no key, no login):
- https://ndlegis.gov/api/assembly/<NN-YYYY>/data/testimony.json: every piece of public testimony submitted on a bill in
  that biennium, with the testifier's name, the organization they represent, their role there, city and state, the
  position they marked ("In Favor", "In Opposition" or "Neutral"), the hearing (date, type, committee), the format
  (written, in person, online) and the testimony document. The Legislature's API documentation says testimony is
  available "since the 2021-2022 biennium"; the 65th (2017) and 66th (2019) assemblies answer 404 (probed December 21, 2026).
- https://ndlegis.gov/api/assembly/<NN-YYYY>/data/bills.json: every bill with its title, session and pages, used to pick
  the cannabis bills (the bills in data/state-votes/ND.json, plus any bill whose title matches
  pipeline.legiscan_votes.CANNABIS, since bills that died in committee have testimony but no floor roll call).
Two files per biennium, newest first; about 25 MB in all.

robots.txt (ndlegis.gov, read December 21, 2026) disallows only Drupal paths (/core/, /profiles/, /admin/, /search/,
/user/..., /survey/ and similar); /api/ and /assembly/ are allowed and no Crawl-delay is set. Requests go through
pipeline.votes_common.Fetcher, which checks robots.txt and waits between requests.

Mapping: "In Favor" -> Support, "In Opposition" -> Oppose, "Neutral" -> Neutral; the Legislature's own word is kept in
position_as_filed. Testimony from the same person for the same organization, bill, hearing and position (several
documents, or a document the Legislature marks duplicate_of another) is one position with every document listed.

Left out, and why:
- People who gave no organization, or wrote a placeholder for themselves (Self, Citizen, None, Private Landowner and the
  like): organizations only.
- Legislators testifying as members ("Legislative Assembly", "ND Legislature", "ND State Senate", a committee of either
  chamber): they are lawmakers, not organizations registering a position; their votes are on the vote pages.
- The 67th Assembly (2021-22): its testimony entries carry no organization in the data file (organization is null) or
  on the bill testimony pages (the Organization column is empty); the organization appears only inside the PDF
  documents, so nothing from 2021-22 is published rather than guessing an organization from a role or a document.
- The bill testimony HTML pages (bill-testimony/bt<NNNN>.html) show the same rows as testimony.json and are not read.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pipeline import votes_common as vc  # noqa: E402
from pipeline.legiscan_votes import CANNABIS, topic_of  # noqa: E402

VOTES = ROOT / 'data/state-votes/ND.json'
BASE = 'https://ndlegis.gov/api/assembly/{}/data/{}.json'
FIRST_ASSEMBLY, FIRST_YEAR = 67, 2021  # testimony files start with the 2021-2022 biennium
SOURCE = 'North Dakota Legislative Assembly, bill testimony (ndlegis.gov data file)'
POSITION = {'in favor': 'Support', 'in opposition': 'Oppose', 'neutral': 'Neutral'}
SELF = re.compile(
    r'^(self|myself|me|i|none|no|n ?a|na|not applicable|nothing|citizen|private citizen|concerned citizen|us citizen|'
    r'nd citizen|north dakota citizen|resident|nd resident|north dakota resident|constituent|voter|taxpayer|individual|'
    r'private|private individual|personal|independent|retired|parent|grandparent|mother|father|mom|dad|family|patient|'
    r'student|veteran|landowner|private landowner|homeowner|farmer|rancher|myself and family|self and family|'
    r'self employed|self-employed|unaffiliated|not affiliated|no affiliation|n/a)$', re.I)
LEGISLATOR = re.compile(
    r'^(the )?(north dakota |nd |n\.?d\.? )?(state )?(legislative assembly|legislature|legislator|state senate|senate|'
    r'house of representatives|house|representative|senator)( (district|dist\.?) ?\d+| member)?$|'
    r'^(house|senate) [a-z ,&]+ committee$|^district \d+$|^legislative assembly\b', re.I)


def assemblies(today=None):
    """['69-2025', '68-2023', '67-2021'] up to the biennium that includes this year, newest first."""
    year = (today or dt.date.today()).year
    out, n, y = [], FIRST_ASSEMBLY, FIRST_YEAR
    while y <= year:
        out.append(f'{n}-{y}')
        n, y = n + 1, y + 2
    return out[::-1]


def clean(text):
    return ' '.join(str(text or '').split())


def is_organization(org, name=''):
    """True when the organization field names an organization (not blank, not a placeholder, not the person, not a
    legislator's own chamber)."""
    org = clean(org)
    bare = re.sub(r'[^a-z0-9/ -]+', '', org.lower()).strip(' -/')
    if not bare or SELF.match(bare) or bare.startswith('self ') or bare.startswith('self/'):
        return False
    if name and re.sub(r'[^a-z]', '', org.lower()) == re.sub(r'[^a-z]', '', clean(name).lower()):
        return False
    return not LEGISLATOR.search(org)


def cannabis_bills(bills_file, vote_bills):
    """(session_id, bill name) -> bill info, for the bills in the votes file plus bills whose title names cannabis."""
    items = (bills_file or {}).get('bills') or {}
    items = items.values() if isinstance(items, dict) else items
    by_session_name = {(b.get('session_name'), b.get('bill_number')): b for b in vote_bills}
    out = {}
    for b in items:
        title = b.get('title') or ''
        voted = by_session_name.get((b.get('session_name'), b.get('name')))
        if voted or CANNABIS.search(title):
            out[(b.get('session_id'), b.get('name'))] = {
                'bill_number': b.get('name'), 'title': title or (voted or {}).get('title', ''),
                'topic': (voted or {}).get('topic') or topic_of(title), 'session_name': b.get('session_name') or '',
                'session_id': b.get('session_id'), 'url': b.get('url'), 'testimony_url': b.get('testimony_url'),
                'status': b.get('current_status'), 'matched_on': 'votes file' if voted else 'title'}
    return out


def vote_bill_fallback(vote_bills, asm):
    """When bills.json can't be read: the votes file's bills for this assembly, matched on the bill name and the
    session_id the testimony file gives (the session year comes from the session name)."""
    out = {}
    for b in vote_bills:
        link = b.get('state_link') or ''
        if f'/assembly/{asm}/' not in link:
            continue
        year = (b.get('session_name') or '')[:4]
        kind = '01' if 'Regular' in (b.get('session_name') or '') else None
        if not (year.isdigit() and kind):
            continue
        out[(year + kind, b['bill_number'])] = {
            'bill_number': b['bill_number'], 'title': b.get('title', ''), 'topic': b.get('topic') or topic_of(b.get('title', '')),
            'session_name': b.get('session_name', ''), 'session_id': year + kind, 'url': link,
            'testimony_url': link.replace('/bill-overview/bo', '/bill-testimony/bt'), 'status': b.get('status'),
            'matched_on': 'votes file'}
    return out


def parse(testimony_file, picked, url):
    """Positions from one biennium's testimony file, for the picked bills. Organizations only."""
    groups, skipped = {}, {'no organization': 0, 'legislator': 0, 'not a cannabis bill': 0}
    for t in (testimony_file or {}).get('testimony') or []:
        bill = picked.get((t.get('session_id'), t.get('bill')))
        if not bill:
            skipped['not a cannabis bill'] += 1
            continue
        org, name = clean(t.get('organization')), clean(t.get('name'))
        if not is_organization(org, name):
            skipped['legislator' if org and LEGISLATOR.search(org) else 'no organization'] += 1
            continue
        hearing = t.get('hearing') or {}
        committee = (hearing.get('committee') or {}).get('name') or ''
        filed = clean(t.get('position'))
        key = (t.get('session_id'), t.get('bill'), hearing.get('id'), org.lower(), filed.lower(), name.lower())
        doc = {'testimony_id': t.get('id'), 'submitted': t.get('submitted'), 'format': t.get('format'),
               'document_url': t.get('document_url'), 'duplicate_of': t.get('duplicate_of')}
        if key in groups:
            groups[key]['documents'].append(doc)
            continue
        groups[key] = {
            'organization': org, 'bill': bill['bill_number'], 'bill_title': bill['title'], 'topic': bill['topic'],
            'position': POSITION.get(filed.lower()) or filed or 'Not stated', 'position_as_filed': filed,
            'position_dates': (hearing.get('date') or '')[:10], 'session': bill['session_name'],
            'session_id': t.get('session_id'), 'committee': committee,
            'hearing': {'id': hearing.get('id'), 'type': hearing.get('type'), 'date': hearing.get('date'),
                        'committee_id': (hearing.get('committee') or {}).get('id'), 'committee': committee},
            'witnesses': [{'name': name, 'role': clean(t.get('organization_role')), 'city': clean(t.get('city_state'))}],
            'documents': [doc], 'bill_url': bill.get('url'), 'testimony_page': bill.get('testimony_url'),
            'bill_status': bill.get('status'), 'bill_matched_on': bill.get('matched_on'),
            'source': {'name': SOURCE, 'url': url}}
    return list(groups.values()), skipped


def positions(fetcher=None, today=None):
    f = fetcher or vc.Fetcher(delay=2.0, timeout=300)
    today_s = (today or dt.date.today()).isoformat()
    vote_bills = json.loads(VOTES.read_text(encoding='utf-8')).get('bills', []) if VOTES.exists() else []
    out, attempts, read_any = [], [], False
    for asm in assemblies(today):
        b_url, t_url = BASE.format(asm, 'bills'), BASE.format(asm, 'testimony')
        try:
            bills_file = json.loads(f.get(b_url))
            picked = {**vote_bill_fallback(vote_bills, asm), **cannabis_bills(bills_file, vote_bills)}
            attempts.append({'url': b_url, 'read_on': today_s, 'result': f'{len(picked)} cannabis bills'})
        except Exception as e:  # noqa: BLE001  (fall back to the votes file's bill list for this biennium)
            picked = vote_bill_fallback(vote_bills, asm)
            attempts.append({'url': b_url, 'tried_on': today_s,
                             'result': f'failed: {e}; used {len(picked)} bills from data/state-votes/ND.json'})
        try:
            testimony = json.loads(f.get(t_url))
        except Exception as e:  # noqa: BLE001
            attempts.append({'url': t_url, 'tried_on': today_s, 'result': f'failed: {e}'})
            continue
        read_any = True
        rows, skipped = parse(testimony, picked, t_url)
        out.extend(rows)
        note = '; '.join(f'{v} {k}' for k, v in skipped.items() if v and k != 'not a cannabis bill')
        attempts.append({'url': t_url, 'read_on': today_s,
                         'result': f'{len(testimony.get("testimony") or [])} testimony entries, {len(rows)} organization '
                                   f'positions on cannabis bills' + (f' (left out: {note})' if note else ''),
                         'last_updated': testimony.get('last_updated')})
    if not read_any:
        return None, attempts
    return out, attempts


if __name__ == '__main__':
    ps, att = positions()
    print(json.dumps(att, indent=1))
    print(len(ps or []), 'positions;', len({p['organization'] for p in ps or []}), 'organizations')

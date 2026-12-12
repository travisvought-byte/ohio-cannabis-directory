"""Who took a position on each state's cannabis bills, and who runs those organizations.

Owner direction, December 12, 2026: a permanent record, for every state, of the companies and organizations
that registered a position on cannabis legislation, with their officers and directors.

Sources (each primary, each recorded with the address read and the date):
- Colorado: Secretary of State lobbyist disclosure file "Client positions - subjects and bills"
  (prof_bills_5_years.txt and prof_bills_current_fiscal_year.txt), tab-separated.
- Iowa: Iowa Legislature lobbyist declarations, one page per bill (legis.iowa.gov/lobbyist/reports/declarations),
  for the cannabis bills found in data/state-votes/IA.json.
- Officers and directors: the organization's latest e-filed IRS Form 990, 990-EZ or 990-PF (Part VII or the
  officer list), read from ProPublica Nonprofit Explorer's copy of the IRS XML. An organization is matched only
  when its name matches the IRS name exactly (after dropping Inc., LLC and punctuation) in the same state.

Every registered position is kept: support, oppose, amend and monitor. The record states what was filed and judges
none of it (AGENTS.md: present the record factually; visitors decide).

Runs in GitHub Actions (.github/workflows/bill-positions.yml); the sandbox that writes this code cannot reach
these hosts. A source that fails is logged as an attempt and its previous data is kept; it never gets a new date.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import io
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data/bill-positions'
VOTES = ROOT / 'data/state-votes'
UA = 'the-reefer.com public-record directory (corrections: travis@vethomeguard.org)'
TODAY = dt.date.today().isoformat()

sys.path.insert(0, str(ROOT))
from pipeline.legiscan_votes import CANNABIS, topic_of  # noqa: E402  same bill test and topics as the vote pages

CO_FILES = ('https://www.coloradosos.gov/pubs/lobby/downloadFiles/prof_bills_5_years.txt',
            'https://www.coloradosos.gov/pubs/lobby/downloadFiles/prof_bills_current_fiscal_year.txt')
IA_PAGE = 'https://www.legis.iowa.gov/lobbyist/reports/declarations?ba={bill}&ga={ga}'
PP_SEARCH = 'https://projects.propublica.org/nonprofits/api/v2/search.json?q={q}&state%5Bid%5D={st}'
PP_ORG = 'https://projects.propublica.org/nonprofits/organizations/{ein}'
PP_XML = 'https://projects.propublica.org/nonprofits/download-xml?object_id={oid}'
POSITION_WORD = {'support': 'Support', 'supporting': 'Support', 'for': 'Support', 'oppose': 'Oppose', 'opposing': 'Oppose',
                 'against': 'Oppose', 'amend': 'Amend', 'amending': 'Amend', 'monitor': 'Monitor', 'monitoring': 'Monitor',
                 'undecided': 'Undecided', 'neutral': 'Neutral'}


def fetch(url, tries=3, pause=1.0):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': '*/*'})
            with urllib.request.urlopen(req, timeout=90) as r:
                body = r.read()
            time.sleep(pause)
            return body
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:  # noqa: PERF203
            last = e
            if isinstance(e, urllib.error.HTTPError) and e.code in (403, 404, 410):
                break
            time.sleep(5 * (i + 1))
    raise RuntimeError(f'{url}: {last}')


def position_of(text):
    """'Opposing 01/15/2025 to 05/07/2025' -> ('Oppose', '01/15/2025 to 05/07/2025')."""
    text = (text or '').strip()
    word, _, rest = text.partition(' ')
    return POSITION_WORD.get(word.lower(), word or 'Not stated'), rest.strip()


def norm_name(name):
    name = html.unescape(name or '').lower().replace('&', ' and ')
    name = re.sub(r'[^a-z0-9 ]+', ' ', name)
    name = re.sub(r'\b(the|inc|incorporated|llc|l l c|corp|corporation|co|company|ltd|pllc|pc|lp|llp)\b', ' ', name)
    return ' '.join(name.split())


# ---------------------------------------------------------------- Colorado

def colorado_rows(text):
    rows = []
    for row in csv.DictReader(io.StringIO(text), delimiter='\t'):
        row = {(k or '').strip(): (v or '').strip() for k, v in row.items() if k}
        info = row.get('billInformation', '')
        if not CANNABIS.search(info):
            continue
        rows.append(row)
    return rows


def colorado_record(texts):
    """Groups the monthly disclosure rows into one entry per client, bill and position."""
    groups = {}
    for text, url in texts:
        for row in colorado_rows(text):
            pos, dates = position_of(row.get('position'))
            key = (norm_name(row.get('clientName')), row.get('billNumber', ''), pos, dates)
            g = groups.setdefault(key, {
                'organization': row.get('clientName', ''), 'organization_zip': row.get('clientZip', ''),
                'bill': row.get('billNumber', ''), 'bill_title': row.get('billInformation', ''),
                'topic': topic_of(row.get('billInformation', '')), 'position': pos, 'position_dates': dates,
                'position_as_filed': row.get('position', ''), 'lobbyists': [], 'report_months': [], 'fiscal_years': [],
                'source': {'name': 'Colorado Secretary of State, lobbyist disclosure: client positions on bills', 'url': url}})
            who = row.get('lobbyistFirmName') or row.get('lobbyistName') or ''
            lob = {'name': row.get('lobbyistName', ''), 'firm': row.get('lobbyistFirmName', ''),
                   'zip': row.get('lobbyistZip', ''), 'primary_lobbyist_id': row.get('primaryLobbyistID', ''),
                   'registration_id': row.get('annualLobbyistRegistrationID', '')}
            if who and lob not in g['lobbyists']:
                g['lobbyists'].append(lob)
            month = ' '.join(x for x in (row.get('reportMonth'), row.get('fiscalYear')) if x)
            if month and month not in g['report_months']:
                g['report_months'].append(month)
            if row.get('fiscalYear') and row['fiscalYear'] not in g['fiscal_years']:
                g['fiscal_years'].append(row['fiscalYear'])
    return sorted(groups.values(), key=lambda p: (p['bill'], p['organization'].lower(), p['position']))


def colorado():
    texts, attempts = [], []
    for url in CO_FILES:
        try:
            texts.append((fetch(url).decode('utf-8', 'replace'), url))
            attempts.append({'url': url, 'read_on': TODAY, 'result': 'read'})
        except RuntimeError as e:
            attempts.append({'url': url, 'tried_on': TODAY, 'result': f'failed: {e}'})
    if not texts:
        return None, attempts
    return colorado_record(texts), attempts


# ---------------------------------------------------------------- Iowa

class TableParser(HTMLParser):
    """Collects every table row's cell texts and the first link in each cell."""
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell, self.link, self.depth = [], None, None, None, 0

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif tag in ('td', 'th') and self.row is not None:
            self.cell, self.link = [], None
        elif tag == 'a' and self.cell is not None and self.link is None:
            self.link = dict(attrs).get('href')

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.row is not None and self.cell is not None:
            self.row.append((' '.join(''.join(self.cell).split()), self.link))
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            if self.row:
                self.rows.append(self.row)
            self.row = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)


def iowa_parse(page, url, bill):
    p = TableParser()
    p.feed(page)
    head, out = None, []
    for row in p.rows:
        cells = [c[0] for c in row]
        if 'Declaration' in cells and 'Client' in cells:
            head = cells
            continue
        if not head or len(cells) != len(head):
            continue
        r = dict(zip(head, cells))
        pos, _ = position_of(r.get('Declaration'))
        out.append({'organization': r.get('Client', ''), 'bill': r.get('Bill', '') or bill['bill_number'],
                    'bill_title': bill.get('title', ''), 'topic': bill.get('topic') or topic_of(bill.get('title', '')),
                    'position': pos, 'position_as_filed': r.get('Declaration', ''), 'position_dates': r.get('Date', ''),
                    'lsb_number': r.get('LSB Number', ''), 'comments': r.get('Comments', ''),
                    'lobbyists': [{'name': r.get('Lobbyist', '')}], 'session': bill.get('session_name', ''),
                    'source': {'name': 'Iowa Legislature, lobbyist declarations', 'url': url}})
    return out


def iowa():
    path = VOTES / 'IA.json'
    if not path.exists():
        return None, [{'source': 'Iowa lobbyist declarations', 'tried_on': TODAY,
                       'result': 'waiting: needs the Iowa cannabis bill list from the votes pull (LegiScan key)'}]
    rec = json.loads(path.read_text(encoding='utf-8'))
    out, attempts = [], []
    for bill in rec.get('bills', []):
        ga = re.search(r'(\d+)', bill.get('session_name', ''))
        if not ga:
            continue
        url = IA_PAGE.format(bill=urllib.parse.quote(bill['bill_number'].replace(' ', '')), ga=ga.group(1))
        try:
            rows = iowa_parse(fetch(url, pause=1.5).decode('utf-8', 'replace'), url, bill)
            out.extend(rows)
            attempts.append({'url': url, 'read_on': TODAY, 'result': f'{len(rows)} declarations'})
        except RuntimeError as e:
            attempts.append({'url': url, 'tried_on': TODAY, 'result': f'failed: {e}'})
    if not any(a.get('read_on') for a in attempts):
        return None, attempts
    return out, attempts


# ---------------------------------------------------------------- officers and directors (IRS Form 990)

def strip_ns(tree):
    for el in tree.iter():
        if isinstance(el.tag, str) and '}' in el.tag:
            el.tag = el.tag.split('}', 1)[1]
    return tree


def officers_from_990(xml_bytes):
    root = strip_ns(ET.fromstring(xml_bytes))
    form = root.findtext('.//ReturnHeader/ReturnTypeCd') or ''
    year = root.findtext('.//ReturnHeader/TaxYr') or ''
    people = []
    for grp in ('Form990PartVIISectionAGrp', 'OfficerDirectorTrusteeEmplGrp', 'OfficerDirTrstKeyEmplGrp'):
        for el in root.iter(grp):
            name = el.findtext('PersonNm') or ' '.join(filter(None, (el.findtext('BusinessName/BusinessNameLine1Txt'),
                                                                    el.findtext('BusinessName/BusinessNameLine2Txt'))))
            title = el.findtext('TitleTxt') or ''
            flags = [label for tag, label in (('IndividualTrusteeOrDirectorInd', 'director or trustee'),
                                              ('InstitutionalTrusteeInd', 'institutional trustee'), ('OfficerInd', 'officer'),
                                              ('KeyEmployeeInd', 'key employee'), ('HighestCompensatedEmployeeInd', 'highest paid employee'),
                                              ('FormerOfcrDirectorTrusteeInd', 'former officer, director or trustee'))
                     if el.find(tag) is not None]
            if name:
                people.append({'name': ' '.join(name.split()), 'title': ' '.join(title.split()), 'roles': flags})
    return {'form': form, 'tax_year': year, 'people': people}


def find_nonprofit(name, state):
    want = norm_name(name)
    if not want:
        return None
    for q in (f'"{name}"', name):
        data = json.loads(fetch(PP_SEARCH.format(q=urllib.parse.quote(q), st=state)))
        for org in data.get('organizations', []):
            if norm_name(org.get('name')) == want and (org.get('state') or '').upper() == state:
                return org
    return None


def officers_for(name, state, cache):
    key = f'{state}|{norm_name(name)}'
    if key in cache:
        return cache[key]
    entry = {'searched': name, 'state': state, 'tried_on': TODAY}
    try:
        org = find_nonprofit(name, state)
        if not org:
            entry['result'] = 'no exact name match among IRS-registered nonprofits in this state'
        else:
            ein = str(org['ein']).zfill(9)
            page_url = PP_ORG.format(ein=ein)
            page = fetch(page_url).decode('utf-8', 'replace')
            oids = re.findall(r'download-xml\?object_id=(\d+)', page)
            entry.update({'ein': ein, 'irs_name': org.get('name'), 'city': org.get('city'), 'profile': page_url})
            if not oids:
                entry['result'] = 'nonprofit found; no e-filed return to read officers from'
            else:
                xml_url = PP_XML.format(oid=oids[0])
                got = officers_from_990(fetch(xml_url))
                entry.update(got, source=xml_url, read_on=TODAY, result=f"{len(got['people'])} people listed")
                entry.pop('tried_on', None)
    except (RuntimeError, ValueError, ET.ParseError) as e:
        entry['result'] = f'failed: {e}'
    cache[key] = entry
    return entry


# ---------------------------------------------------------------- run

ADAPTERS = {'CO': colorado, 'IA': iowa}


def run(codes, officer_limit=600):
    OUT.mkdir(parents=True, exist_ok=True)
    log = {'run_on': TODAY, 'states': {}}
    for code in codes:
        path = OUT / f'{code}.json'
        old = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        try:
            positions, attempts = ADAPTERS[code]()
        except Exception as e:  # one state's failure never stops the rest
            positions, attempts = None, [{'tried_on': TODAY, 'result': f'failed: {e}'}]
        if positions is None:
            if old:
                old['last_attempts'] = attempts
                path.write_text(json.dumps(old, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
            log['states'][code] = {'result': 'kept previous data' if old else 'no data', 'attempts': attempts}
            continue
        cache = {o['state'] + '|' + norm_name(o['searched']): o for o in old.get('organizations', {}).values()
                 if o.get('read_on') and o['read_on'] > (dt.date.today() - dt.timedelta(days=90)).isoformat()}
        orgs, done = {}, 0
        for p in positions:
            k = norm_name(p['organization'])
            if not k or k in orgs:
                continue
            if p['position'] in ('Support', 'Oppose', 'Amend') and done < officer_limit:
                orgs[k] = officers_for(p['organization'], code, cache)
                done += 1
        rec = {'schema_version': 1, 'state': code, 'checked_on': TODAY, 'positions': positions, 'organizations': orgs,
               'sources_read': attempts,
               'rules': 'Every position an organization registered on a cannabis bill, as filed. Officers and directors come '
                        'from the organization\'s latest e-filed IRS Form 990 where an exact name match exists.'}
        path.write_text(json.dumps(rec, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
        tally = {}
        for o in orgs.values():
            r = re.sub(r'\d+ people listed', 'people listed', o.get('result', ''))[:160]
            tally[r] = tally.get(r, 0) + 1
        log['states'][code] = {'positions': len(positions), 'organizations_looked_up': len(orgs),
                               'with_officers': sum(1 for o in orgs.values() if o.get('people')), 'lookup_results': tally}
    (OUT / '_run-log.json').write_text(json.dumps(log, indent=1), encoding='utf-8')
    print(json.dumps(log, indent=1)[:4000])
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', nargs='*', default=None)
    a = ap.parse_args(argv)
    return run([c.upper() for c in (a.only or ADAPTERS)])


if __name__ == '__main__':
    sys.exit(main())

"""Who took a position on each state's cannabis bills, and who runs those organizations.

Owner direction, December 12, 2026: a permanent record, for every state, of the companies and organizations
that registered a position on cannabis legislation, with their officers and directors.

Sources (each primary, each recorded with the address read and the date):
- Colorado: Secretary of State lobbyist disclosure file "Client positions - subjects and bills"
  (prof_bills_5_years.txt and prof_bills_current_fiscal_year.txt), tab-separated.
- Texas: Texas Legislature committee witness lists, one per bill and chamber (capitol.texas.gov/tlodocs/<session>/
  witlistbill/html/), for the cannabis bills in data/state-votes/TX.json. Organizations only; people who appeared
  for themselves are left out.
- Iowa: Iowa Legislature lobbyist declarations, one page per bill (legis.iowa.gov/lobbyist/reports/declarations),
  for the cannabis bills found in data/state-votes/IA.json.
- Officers and directors: the organization's latest e-filed IRS Form 990, 990-EZ or 990-PF (Part VII or the
  officer list), read from the IRS's own Form 990 Series Downloads (apps.irs.gov). The EIN comes from ProPublica
  Nonprofit Explorer's search API, and an organization is matched only when its name matches the IRS name exactly
  (after dropping Inc., LLC and punctuation) in the same state. ProPublica refuses automated XML downloads
  (HTTP 403, December 12, 2026), so its copies are not used.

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
import http.client
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data/bill-positions'
VOTES = ROOT / 'data/state-votes'
UA = 'the-reefer.com public-record directory'
TODAY = dt.date.today().isoformat()

sys.path.insert(0, str(ROOT))
from pipeline.legiscan_votes import CANNABIS, topic_of  # noqa: E402  same bill test and topics as the vote pages
from pipeline import (positions_ca, positions_il, positions_ks, positions_md, positions_mo,  # noqa: E402
                      positions_nd, positions_ne, positions_wi)

CO_FILES = ('https://www.coloradosos.gov/pubs/lobby/downloadFiles/prof_bills_5_years.txt',
            'https://www.coloradosos.gov/pubs/lobby/downloadFiles/prof_bills_current_fiscal_year.txt')
IA_PAGE = 'https://www.legis.iowa.gov/lobbyist/reports/declarations?ba={bill}&ga={ga}'
PP_SEARCH = 'https://projects.propublica.org/nonprofits/api/v2/search.json?q={q}&state%5Bid%5D={st}'
PP_ORG = 'https://projects.propublica.org/nonprofits/organizations/{ein}'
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
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.IncompleteRead) as e:  # noqa: PERF203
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
            # one filing can list a change of position: 'Amend 01/25/2023 to 02/23/2023, Opposing 02/23/2023 to 06/07/2023'
            for part in re.split(r',\s*(?=[A-Za-z])', row.get('position') or '') or ['']:
                add_colorado(groups, row, part, url)
    return sorted(groups.values(), key=lambda p: (p['bill'], p['organization'].lower(), p['position']))


def add_colorado(groups, row, part, url):
    pos, dates = position_of(part)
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


# ---------------------------------------------------------------- Texas

TX_PAGE = 'https://capitol.texas.gov/tlodocs/{sess}/witlistbill/html/{kind}{num:05d}{chamber}.htm'
TX_LABELS = re.compile(r'(Registering, but not testifying:|Providing written testimony:|FOR:|AGAINST:|ON:)')
TX_WITNESS = re.compile(r"([A-Z][A-Za-z'’.\- ]{0,40}),\s+([^()]{0,160}?)\(((?:[^()]|\([^()]*\)){1,200})\)\s*,\s*"
                        r"([A-Za-z .'’-]{2,40}),\s*([A-Z]{2})\b")
TX_POS = {'FOR:': 'Support', 'AGAINST:': 'Oppose', 'ON:': 'On (neither for nor against)'}


def tx_session(name):
    """'89th Legislature Regular Session' -> '89R'; '89th Legislature 2nd Special Session' -> '892'."""
    m = re.search(r'(\d+)(?:st|nd|rd|th)? Legislature(?: (\d)\w* (?:Called|Special))?', name or '')
    if m:
        return m.group(1) + (m.group(2) or 'R')
    # the Legislature's own journal sessions (pipeline/tx_votes.py): '2025 Regular Session', '2025 2nd Called Session';
    # the 89th Legislature met in 2025, and a Legislature sits every odd year
    m = re.match(r'(\d{4}) (?:Regular|(\d)\w* Called) Session', name or '')
    if not m or int(m.group(1)) % 2 == 0:
        return None
    return str(89 + (int(m.group(1)) - 2025) // 2) + (m.group(2) or 'R')


def html_text(page):
    page = re.sub(r'(?is)<(script|style)\b.*?</\1>', ' ', page)
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', page)).split())


def texas_parse(page, url, bill):
    """Organizations on one Texas committee witness list. Witnesses who appeared for themselves are left out."""
    text = html_text(page)
    date = re.search(r'([A-Z][a-z]+ \d{1,2}, \d{4})(?: - [\d:]+ [AP]M)?', text)
    committee = re.search(r'(House|Senate) Committee Report (.+?) (?:[A-Z][a-z]+ \d{1,2}, \d{4})', text)
    out, mode, pos = [], 'Testifying', None
    parts = TX_LABELS.split(text)
    for part in parts:
        if part in ('Registering, but not testifying:', 'Providing written testimony:'):
            mode = 'Registering, not testifying' if part.startswith('Registering') else 'Written testimony'
            continue
        if part in TX_POS:
            pos = part
            continue
        if not pos:
            continue
        for m in TX_WITNESS.finditer(part):
            org = ' '.join(m.group(3).split())
            if org.lower() in ('self', 'self and others'):
                continue
            first_title = ' '.join(m.group(2).split())
            out.append({'organization': org, 'bill': bill['bill_number'], 'bill_title': bill.get('title', ''),
                        'topic': bill.get('topic') or topic_of(bill.get('title', '')), 'position': TX_POS[pos],
                        'position_as_filed': pos.rstrip(':'), 'appearance': mode,
                        'position_dates': date.group(1) if date else '',
                        'committee': ' '.join(committee.groups()) if committee else '',
                        'witnesses': [{'name': f"{first_title} {m.group(1).strip()}".strip(), 'city': f'{m.group(4).strip()}, {m.group(5)}'}],
                        'session': bill.get('session_name', ''),
                        'source': {'name': 'Texas Legislature, committee witness list', 'url': url}})
    return out


def texas():
    path = VOTES / 'TX.json'
    if not path.exists():
        return None, [{'source': 'Texas committee witness lists', 'tried_on': TODAY,
                       'result': 'waiting: needs the Texas cannabis bill list from the votes pull (LegiScan key)'}]
    rec = json.loads(path.read_text(encoding='utf-8'))
    out, attempts = [], []
    for bill in rec.get('bills', []):
        sess = tx_session(bill.get('session_name', ''))
        m = re.match(r'([A-Z]+)\s*0*(\d+)$', (bill.get('bill_number') or '').replace(' ', ''))
        if not sess or not m:
            continue
        for chamber in ('H', 'S'):
            url = TX_PAGE.format(sess=sess, kind=m.group(1), num=int(m.group(2)), chamber=chamber)
            try:
                rows = texas_parse(fetch(url, tries=1, pause=1.0).decode('cp1252', 'replace'), url, bill)
                out.extend(rows)
                attempts.append({'url': url, 'read_on': TODAY, 'result': f'{len(rows)} organizations'})
            except RuntimeError as e:
                if 'HTTP Error 404' not in str(e):  # no hearing in that chamber: no witness list, nothing to record
                    attempts.append({'url': url, 'tried_on': TODAY, 'result': f'failed: {e}'})
    if not any(a.get('read_on') for a in attempts):
        return None, attempts or [{'source': 'Texas committee witness lists', 'tried_on': TODAY, 'result': 'no witness lists found'}]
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


class RangeFile:
    """A remote file read by HTTP range requests (read ahead 1 MB), so zipfile can pull one return out of a large IRS batch."""
    AHEAD = 1 << 20

    def __init__(self, url):
        self.url, self.pos, self.buf_start, self.buf = url, 0, 0, b''
        req = urllib.request.Request(url, method='HEAD', headers={'User-Agent': UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            self.size = int(r.headers['Content-Length'])
            if r.headers.get('Accept-Ranges', '').lower() != 'bytes':
                raise RuntimeError(f'{url}: no byte ranges')

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos

    def _get(self, start, end):
        for i in range(4):
            try:
                req = urllib.request.Request(self.url, headers={'User-Agent': UA, 'Range': f'bytes={start}-{end}'})
                with urllib.request.urlopen(req, timeout=120) as r:
                    return r.read()
            except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.IncompleteRead):  # cut-off read: ask again
                if i == 3:
                    raise
                time.sleep(5 * (i + 1))
        return b''

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.size - self.pos
        n = min(n, self.size - self.pos)
        if n <= 0:
            return b''
        if not (self.buf_start <= self.pos and self.pos + n <= self.buf_start + len(self.buf)):
            end = min(self.size, self.pos + max(n, self.AHEAD)) - 1
            self.buf_start, self.buf = self.pos, self._get(self.pos, end)
        off = self.pos - self.buf_start
        data = self.buf[off:off + n]
        self.pos += len(data)
        return data


class IrsEfile:
    """The IRS's own Form 990 e-file releases (Form 990 Series Downloads): a yearly index, and zip batches of XML returns."""
    BASE = 'https://apps.irs.gov/pub/epostcard/990/xml/{year}/'

    def __init__(self):
        self._index = None
        self._zips = {}

    def index(self):
        if self._index is None:
            self._index = {}
            this = dt.date.today().year
            for year in (this - 2, this - 1, this):  # later years overwrite earlier ones
                url = self.BASE.format(year=year) + f'index_{year}.csv'
                try:
                    text = fetch(url, tries=2).decode('utf-8', 'replace')
                except RuntimeError:
                    continue
                for row in csv.DictReader(io.StringIO(text)):
                    row = {k.strip(): (v or '').strip() for k, v in row.items() if k}
                    if row.get('EIN') and row.get('OBJECT_ID') and row.get('RETURN_TYPE', '').startswith('990'):
                        row['_year'] = str(year)
                        old = self._index.get(row['EIN'].zfill(9))
                        if not old or (row.get('TAX_PERIOD', ''), row['_year']) >= (old.get('TAX_PERIOD', ''), old['_year']):
                            self._index[row['EIN'].zfill(9)] = row
        return self._index

    def latest(self, ein):
        return self.index().get(str(ein).zfill(9))

    def zip_url(self, filing):
        return self.BASE.format(year=filing['_year']) + f"{filing['XML_BATCH_ID']}.zip"

    def batches(self, filing):
        """The batch the index names, then its neighbours (05A -> 05B, 05C), since the index sometimes names the wrong one."""
        first = self.zip_url(filing)
        yield first
        m = re.match(r'(.*_)(\d\d)([A-Z])$', filing['XML_BATCH_ID'])
        if m:
            for k in range(1, 4):
                yield self.BASE.format(year=filing['_year']) + f'{m.group(1)}{m.group(2)}{chr(ord(m.group(3)) + k)}.zip'

    def xml(self, filing):
        import zipfile
        want = f"{filing['OBJECT_ID']}_public.xml"
        tried = []
        for url in self.batches(filing):
            try:
                if url not in self._zips:
                    self._zips[url] = zipfile.ZipFile(RangeFile(url))
            except Exception as e:  # a neighbour batch that doesn't exist ends the search
                if tried:
                    break
                raise
            tried.append(url)
            zf = self._zips[url]
            for info in zf.infolist():
                if info.filename.endswith(want):
                    filing['_zip'] = url
                    if info.compress_type == 9:  # Deflate64, which zipfile can't read; some IRS batches use it
                        return self.deflate64(url, info)
                    return zf.read(info)
        raise RuntimeError(f'{want} not in {", ".join(tried)}')


    @staticmethod
    def deflate64(url, info):
        import struct
        try:
            import inflate64
        except ImportError:
            raise RuntimeError('return is Deflate64-compressed; install inflate64 to read it')
        f = RangeFile(url)
        f.seek(info.header_offset)
        head = f.read(30)
        name_len, extra_len = struct.unpack('<HH', head[26:30])
        f.seek(info.header_offset + 30 + name_len + extra_len)
        return inflate64.Inflater().inflate(f.read(info.compress_size))


IRS = IrsEfile()


ABBREV = {'colo': 'colorado', 'assn': 'association', 'assoc': 'association', 'asscociation': 'association',
          'natl': 'national', 'intl': 'international', 'dept': 'department', 'ctr': 'center', 'svcs': 'services'}


def match_name(name):
    """A name as compared with the IRS's: no bracketed acronym, the legal name before any dba, common abbreviations spelled out."""
    name = re.sub(r'\([^)]*\)', ' ', html.unescape(name or ''))
    name = re.split(r'\b(?:dba|d/b/a|c/o)\b', name, flags=re.I)[0]
    return ' '.join(ABBREV.get(w, w) for w in norm_name(name).split())


def find_nonprofit(name, state):
    want = match_name(name)
    if not want:
        return None
    clean = re.sub(r'\s+', ' ', re.split(r'\b(?:dba|d/b/a|c/o)\b', re.sub(r'\([^)]*\)', ' ', name), flags=re.I)[0]).strip()
    for q in dict.fromkeys((f'"{clean}"', clean, want)):
        try:
            data = json.loads(fetch(PP_SEARCH.format(q=urllib.parse.quote(q), st=state)))
        except RuntimeError as e:
            if 'HTTP Error 404' in str(e):  # the search answers 404 when nothing matches
                continue
            raise
        for org in data.get('organizations', []):
            if match_name(org.get('name')) == want and (org.get('state') or '').upper() == state:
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
            entry.update({'ein': ein, 'irs_name': org.get('name'), 'city': org.get('city'), 'profile': PP_ORG.format(ein=ein)})
            filing = IRS.latest(ein)
            if not filing:
                entry['result'] = 'nonprofit found; no e-filed return in the IRS files for the last three years'
            else:
                got = officers_from_990(IRS.xml(filing))
                entry.update(got, source=filing.get('_zip') or IRS.zip_url(filing), object_id=filing['OBJECT_ID'], tax_period=filing.get('TAX_PERIOD', ''),
                             read_on=TODAY, result=f"{len(got['people'])} people listed")
                entry.pop('tried_on', None)
    except Exception as e:  # noqa: BLE001  one organization's lookup (a bad zip, a timeout) never stops the run
        entry['result'] = f'failed: {type(e).__name__}: {e}'[:300]
    cache[key] = entry
    return entry


# ---------------------------------------------------------------- run

ADAPTERS = {'CO': colorado, 'IA': iowa, 'TX': texas, 'CA': positions_ca.positions, 'IL': positions_il.positions,
            'KS': positions_ks.positions, 'MD': positions_md.positions, 'MO': positions_mo.positions,
            'ND': positions_nd.positions, 'NE': positions_ne.positions, 'WI': positions_wi.positions}


def run(codes, officer_limit=600):
    OUT.mkdir(parents=True, exist_ok=True)
    log = {'run_on': TODAY, 'states': {}}
    try:  # a run for some states keeps the others' last entries
        log['states'] = json.loads((OUT / '_run-log.json').read_text(encoding='utf-8')).get('states', {})
    except (OSError, ValueError):
        pass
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
            log['states'][code] = {'run_on': TODAY, 'result': 'kept previous data' if old else 'no data', 'attempts': attempts}
            print(code, log['states'][code]['result'], json.dumps(attempts[-3:])[:600], flush=True)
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
        log['states'][code] = {'run_on': TODAY, 'positions': len(positions), 'organizations_looked_up': len(orgs),
                               'with_officers': sum(1 for o in orgs.values() if o.get('people')), 'lookup_results': tally}
        print(code, json.dumps(log['states'][code]), flush=True)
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

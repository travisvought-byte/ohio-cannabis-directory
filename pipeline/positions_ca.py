"""California: who registered support for or opposition to the state's cannabis bills, from the Legislature's own bill
analyses. Owner direction, December 12, 2026 (who took positions, every state); December 21, 2026 ("Yes, add them").

What is read
- The Legislature's pubinfo database archives (downloads.leginfo.legislature.ca.gov/pubinfo_<year>.zip, one per
  two-year session), the same archives pipeline/ca_votes.py reads for the roll calls. Each archive holds
  BILL_ANALYSIS_TBL.dat (one row per committee or floor analysis: bill, house, committee, analysis date, the date of the
  bill version analysed, ...) and one BILL_ANALYSIS_TBL_<n>.lob file per row with the analysis document itself
  (pubinfo_Readme.pdf, read December 21, 2026). Only the rows for the cannabis bills in data/state-votes/CA.json and
  their documents are read, by HTTP range requests through pipeline.votes_common.Fetcher, so the 1 GB archives are
  never downloaded whole. The table's column order is taken from the Legislature's own load scripts
  (pubinfo_load.zip) when they give it.
- From each analysis: every organization under its support and opposition headings, as the analysis prints them:
  "REGISTERED SUPPORT:" / "REGISTERED OPPOSITION:" (Assembly committees), "REGISTERED SUPPORT / OPPOSITION:" with
  "Support", "Opposition", "Support If Amended", "Oppose Unless Amended" (older Assembly analyses), "SUPPORT:" /
  "OPPOSITION:" with "(Verified <date>)" (Senate floor and committees), "Source:" / "Support:" / "Opposition:" lists
  separated by semicolons (Senate Public Safety). "(unless amended)" or "(if amended)" after a name, or a heading that
  says so, is recorded as Amend with the analysis's own wording in position_as_filed. A sponsor ("Source:",
  "(Sponsor)", "(co-sponsor)", "(source)") is recorded as Support, with sponsor: true and the wording as printed.
  Lines counting individuals ("One Individual", "2 individuals", "Numerous individuals") are people writing for
  themselves and are left out; "None on file" / "None received" adds nothing.
- The document format inside the archive could not be seen from outside (the members are compressed); the
  Legislature's analyses circulate as PDF (committee sites carry them under leginfo's own file names), so a PDF
  document goes through pdftotext (poppler-utils), and an HTML or plain-text one is read directly. With PDF documents
  and no pdftotext the run stops and says so, keeping the previous data.

Robots and routes
- downloads.leginfo.legislature.ca.gov has no robots.txt (HTTP 404, December 21, 2026): allowed.
- leginfo.legislature.ca.gov answers robots.txt with "User-agent: *  Disallow: /" (December 21, 2026), so its bill
  analysis pages (billAnalysisClient.xhtml) are not read. Each record links that page for visitors only.
- Committee websites (abp.assembly.ca.gov, spsf.senate.ca.gov, ...) post some analyses as PDFs and were used only to
  check the document layout (tests/fixtures/positions/ca); they are not a complete record, so they are not read.

Sessions are read newest first within a time budget; a session that cannot be read this run keeps its positions from
the previous file, marked with the date they were last read (a failed retrieval is not a review).
"""
from __future__ import annotations

import csv
import html
import io
import json
import re
import shutil
import struct
import subprocess
import tempfile
import time
import zipfile
from datetime import date
from pathlib import Path

from pipeline.legiscan_votes import topic_of
from pipeline.votes_common import Fetcher

ROOT = Path(__file__).resolve().parent.parent
VOTES = ROOT / 'data' / 'state-votes' / 'CA.json'
PREVIOUS = ROOT / 'data' / 'bill-positions' / 'CA.json'
BASE = 'https://downloads.leginfo.legislature.ca.gov/'
LOAD_ZIP = BASE + 'pubinfo_load.zip'
ANALYSIS_PAGE = 'https://leginfo.legislature.ca.gov/faces/billAnalysisClient.xhtml?bill_id={}'
SOURCE_NAME = 'California Legislature, bill analyses (pubinfo database, BILL_ANALYSIS_TBL)'
TABLE = 'BILL_ANALYSIS_TBL'
# capublic bill_analysis_tbl, used when pubinfo_load.zip does not give the order
DEFAULT_COLUMNS = ['analysis_id', 'bill_id', 'house', 'analysis_type', 'committee_code', 'committee_name', 'amendment_author', 'analysis_date', 'amendment_date', 'page_num', 'source_doc', 'released_floor', 'active_flg', 'trans_uid', 'trans_update']
BUDGET_SECONDS = 40 * 60
HOUSE = {'A': 'Assembly', 'S': 'Senate'}
csv.field_size_limit(1 << 24)


def today():
    return date.today().isoformat()


# ---------------------------------------------------------------- reading the archive by range requests

def archive_size(tail):
    """Total size of a zip archive from its last bytes (end-of-central-directory records), since Fetcher returns
    bodies only. The central directory ends where the Zip64 end record (or the plain end record) begins."""
    i = tail.rfind(b'PK\x05\x06')
    if i < 0 or len(tail) < i + 22:
        raise RuntimeError('no zip end record in the last bytes')
    cd_size, cd_off = struct.unpack('<II', tail[i + 12:i + 20])
    after_cd = i
    j = tail.rfind(b'PK\x06\x07', 0, i)
    if j >= 0 and i - j == 20:
        k = tail.rfind(b'PK\x06\x06', 0, j)
        if k >= 0:
            cd_size, cd_off = struct.unpack('<QQ', tail[k + 40:k + 56])
            after_cd = k
    return cd_off + cd_size + (len(tail) - after_cd)


class FetchRange:
    """A remote file for zipfile, read by HTTP range requests made through Fetcher (robots.txt and delay per host)."""
    TAIL = 1 << 17

    def __init__(self, fetcher, url, ahead=1 << 20):
        self.f, self.url, self.ahead, self.pos, self.requests = fetcher, url, ahead, 0, 0
        tail = self._get(f'bytes=-{self.TAIL}')
        self.size = archive_size(tail)
        self.buf_start, self.buf = self.size - len(tail), tail

    def _get(self, rng, expect=None):
        body = self.f.get(self.url, headers={'Range': rng}, quiet=True)
        self.requests += 1
        if expect is not None and len(body) != expect:
            raise RuntimeError(f'{self.url}: asked for {expect} bytes ({rng}), got {len(body)}; byte ranges not honoured')
        if expect is None and len(body) > self.TAIL:
            raise RuntimeError(f'{self.url}: byte ranges not honoured')
        return body

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.size - self.pos
        n = min(n, self.size - self.pos)
        if n <= 0:
            return b''
        if not (self.buf_start <= self.pos and self.pos + n <= self.buf_start + len(self.buf)):
            end = min(self.size, self.pos + max(n, self.ahead)) - 1
            self.buf_start, self.buf = self.pos, self._get(f'bytes={self.pos}-{end}', expect=end - self.pos + 1)
        off = self.pos - self.buf_start
        data = self.buf[off:off + n]
        self.pos += len(data)
        return data


def columns_from_load(blob):
    """Column order of bill_analysis_tbl from the Legislature's load scripts (pubinfo_load.zip), or None."""
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for info in z.infolist():
            if not info.filename.lower().endswith('.sql'):
                continue
            sql = z.read(info).decode('utf-8', 'replace')
            m = re.search(r'(?is)create\s+table\s+[`"]?(?:\w+\.)?bill_analysis_tbl[`"]?\s*\((.*?)\)\s*(?:engine|;)', sql)
            if m:
                cols = []
                for line in m.group(1).split('\n'):
                    w = re.match(r'\s*[`"]?([a-z_0-9]+)[`"]?\s+\w', line, re.IGNORECASE)
                    if w and w.group(1).lower() not in ('primary', 'key', 'unique', 'index', 'constraint', 'foreign'):
                        cols.append(w.group(1).lower())
                if 'bill_id' in cols and 'source_doc' in cols:
                    return cols
            m = re.search(r'(?is)into\s+table\s+[`"]?bill_analysis_tbl[`"]?.*?\(([^()]*)\)', sql)
            if m:
                cols = [c.strip().lstrip('@').strip('`"').lower() for c in m.group(1).split(',') if c.strip()]
                if 'bill_id' in cols:
                    return ['source_doc' if c.startswith('var') and 'source_doc' not in cols else c for c in cols]
    return None


def table_rows(zf, member, columns, keep):
    with zf.open(member) as raw:
        for rec in csv.reader(io.TextIOWrapper(raw, encoding='utf-8', errors='replace', newline=''), delimiter='\t', quotechar='`'):
            row = {k: (None if v == 'NULL' else v) for k, v in zip(columns, rec)}
            if not row.get('bill_id') or not re.match(r'^\d{9}[A-Z]', row['bill_id'] or ''):  # columns not as expected
                row['bill_id'] = next((v for v in rec if re.match(r'^\d{9}[A-Z]+\d+$', v or '')), row.get('bill_id'))
            if not (row.get('source_doc') or '').lower().endswith('.lob'):
                row['source_doc'] = next((v for v in rec if (v or '').lower().endswith('.lob')), row.get('source_doc'))
            if keep(row):
                yield row


# ---------------------------------------------------------------- analysis documents

def doc_text(data):
    """Plain text of one analysis document: Word (.docx) read directly, PDF through pdftotext -layout, HTML stripped,
    text as is."""
    head = data[:1024].lstrip()
    if head.startswith(b'PK\x03\x04'):  # Word (.docx): the form the analyses take in the pubinfo archives
        return docx_text(data)
    if head.startswith(b'%PDF'):
        exe = shutil.which('pdftotext')
        if not exe:
            raise FileNotFoundError('pdftotext (poppler-utils) is not installed')
        with tempfile.NamedTemporaryFile(suffix='.pdf') as t:
            t.write(data)
            t.flush()
            return subprocess.run([exe, '-layout', t.name, '-'], capture_output=True, check=True, timeout=120).stdout.decode('utf-8', 'replace')
    text = data.decode('utf-8') if _utf8(data) else data.decode('cp1252', 'replace')
    if head[:1] == b'<':
        text = re.sub(r'(?is)<(script|style)\b.*?</\1>', ' ', text)
        text = re.sub(r'(?i)<br\s*/?>|</(p|div|tr|li|h\d|pre|table|td)>', '\n', text)
        text = html.unescape(re.sub(r'<[^>]+>', ' ', text))
    return text


_W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def docx_text(data):
    """Plain text of a Word (.docx) document: one line per paragraph and table row (cells joined by two spaces),
    tabs and line breaks kept. Reads word/document.xml with the standard library only."""
    from xml.etree import ElementTree as ET
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        root = ET.fromstring(z.read('word/document.xml'))

    def para(p):
        out = []
        for el in p.iter():
            if el.tag == _W + 't':
                out.append(el.text or '')
            elif el.tag == _W + 'tab':
                out.append('\t')
            elif el.tag in (_W + 'br', _W + 'cr'):
                out.append('\n')
        return ''.join(out)

    lines = []
    body = root.find(_W + 'body')
    for block in (body if body is not None else root):
        if block.tag == _W + 'p':
            lines.append(para(block))
        elif block.tag == _W + 'tbl':
            for row in block.iter(_W + 'tr'):
                cells = []
                for cell in row.iter(_W + 'tc'):
                    cells.append(' '.join(para(p) for p in cell.iter(_W + 'p')).strip())
                lines.append('  '.join(c for c in cells if c))
        else:  # content controls and the like: their paragraphs in order
            lines.extend(para(p) for p in block.iter(_W + 'p'))
    return '\n'.join(lines)


def _utf8(data):
    try:
        data.decode('utf-8')
        return True
    except UnicodeDecodeError:
        return False


LABEL = (r'(support,?\s+if\s+amended|oppose,?\s+unless\s+amended|opposition,?\s+unless\s+amended|support|opposition|oppose|'
         r'sources?|co-?sponsors?|sponsors?)')
VERIFIED = r'\((?:verified|as of)[^)]*\)'
HEADING = re.compile(r'^(registered\s+)?' + LABEL + r'\s*(' + VERIFIED + r')?\s*(:)?\s*(' + VERIFIED + r')?\s*(.*)$', re.IGNORECASE)
CONTAINER = re.compile(r'^(?:registered\s+)?support\s*(?:/|and)\s*opposition\s*(' + VERIFIED + r')?\s*:?\s*(' + VERIFIED + r')?\s*$', re.IGNORECASE)
END = re.compile(r'^(analysis prepared by|prepared by\b|-+\s*end\s*-+|arguments?\s+in\s+(support|opposition)|'
                 r'(assembly|senate) floor votes?|(assembly|senate) votes?\s*:|floor votes?\s*:|purpose\s*:?\s*$|fiscal effect|'
                 r'fiscal\s*:|comments\s*:?\s*$|digest\s*:?\s*$|ayes\s*[:\d]|noes\s*[:\d]|votes?\s*:|prior legislation|'
                 r'related legislation|date of hearing|hearing date|staff comments|background\s*:?\s*$|this bill\s*:|'
                 r'summary\s*:|existing law\s*:?|double referral|policy issues?\s*:?\s*$|need for (the|this) bill|'
                 r'amendments?\s*:|author\s*:|consultant\s*:|subject\s*:)', re.IGNORECASE)
OTHER_LABEL = re.compile(r'^[A-Z][A-Za-z /&()\'.-]{1,45}:(\s{2,}|\s*$)')
BILL_LINE = re.compile(r'^(?:A|S)(?:B|CR|JR|CA|R)X?\d*\s+\d+(?:\s*\([^)]*\))?(?:\s+Page\s+\d+(?:\s+of\s+\d+)?)?$', re.IGNORECASE)
PAGE_LINE = re.compile(r'^Page\s+\d+(?:\s+of\s+\d+)?$', re.IGNORECASE)
NONE = re.compile(r'^(none|none\s+(on file|received|known|registered|submitted|on record)|unknown|n/?a)\s*[.;,]?$', re.IGNORECASE)
PEOPLE = re.compile(r'^(?:(?:\d[\d,]*|an?|one|two|three|four|five|six|seven|eight|nine|ten|numerous|several|many|various|'
                    r'multiple|other)\s+)?(?:private\s+|concerned\s+)?(?:individuals?|citizens?|residents?|people|persons?|'
                    r'constituents?|letters? from individuals)\s*(?:\(.*\))?\s*[.;,]?$', re.IGNORECASE)
ANNOTATION = re.compile(r'\s*\(([^()]*(?:sponsor|source|amend|version|prior|previous|concern|neutral|in concept|letter)[^()]*)\)\s*[.;,]?$', re.IGNORECASE)
VERSION = re.compile(r'[–—-]\s*(As (?:Amended|Introduced|Proposed to be Amended)[^\n]*?\d{4})|\bVersion:\s*([A-Z][a-z]+ \d{1,2}, \d{4}|\d{1,2}/\d{1,2}/\d{2,4})'
                     r'|\bAmended:\s*(\d{1,2}/\d{1,2}/\d{2,4})')
HEARING = re.compile(r'(?:Date of Hearing|Hearing Date):\s*([A-Z][a-z]+ \d{1,2}, \d{4}|\d{1,2}/\d{1,2}/\d{2,4})')


def heading(line, in_block):
    """('Support'|'Oppose'|'Amend', label as printed, verified, inline text, sponsor?) when the line opens a list."""
    m = HEADING.match(line)
    if not m:
        return None
    reg, label, v1, colon, v2, rest = m.groups()
    if not colon and (rest or not (in_block or line.isupper())):
        return None
    low = ' '.join(label.lower().replace(',', '').split())
    pos = 'Amend' if 'amended' in low else 'Oppose' if low.startswith('oppos') else 'Support'
    as_printed = ' '.join(((reg or '') + label).split())
    return pos, as_printed, ' '.join(((v1 or v2) or '').strip('()').split()), rest.strip(), low.startswith(('source', 'sponsor', 'co'))


def clean_item(item):
    """Organization name and the annotations printed after it ('Sponsor', 'unless amended', ...)."""
    item = ' '.join(item.replace('\u00a0', ' ').split()).strip(' ,;')
    notes = []
    while True:
        m = ANNOTATION.search(item)
        if not m:
            break
        notes.insert(0, ' '.join(m.group(1).split()))
        item = item[:m.start()].strip(' ,;')
    return item, notes


def is_prose(item):
    return len(item) > 200 or (len(item.split()) > 14 and item.endswith('.'))


# Analyses print local governments in sorted form with a semicolon: "San Mateo; County of", "Los Angeles; City of".
TRAILING_KIND = re.compile(r'^\s*((?:city and county|county|city|town|port|board of supervisors) of)\s*[.,]?\s*$', re.IGNORECASE)


def split_list(text):
    """Split a list on semicolons, keeping "San Mateo; County of" as one name ("San Mateo, County of")."""
    out = []
    for chunk in text.split(';'):
        m = TRAILING_KIND.match(chunk)
        if m and out and out[-1].strip():
            out[-1] = out[-1].rstrip(' ,') + ', ' + m.group(1)
        else:
            out.append(chunk)
    return out


def parse_analysis(text):
    """Every organization an analysis lists under its support and opposition headings, with its meta lines."""
    lines = [' '.join(ln.replace('\u00a0', ' ').split()) for ln in text.replace('\r', '').replace('\f', '\n').split('\n')]
    lines = [ln for ln in lines if not (BILL_LINE.match(ln) or PAGE_LINE.match(ln))]
    entries, current, in_block, inline, pending, count = [], None, False, False, [], 0

    def flush():
        nonlocal pending
        if current and pending:
            for chunk in split_list(' '.join(pending)) if inline else [p for ln in pending for p in split_list(ln)]:
                entries.append((current, chunk))
        pending = []

    for ln in lines:
        if CONTAINER.match(ln):
            flush()
            current, in_block, inline = None, True, False
            continue
        h = heading(ln, in_block)
        if h:
            flush()
            current, inline, count = h, bool(h[3]), 0
            if h[3]:
                pending.append(h[3])
            continue
        if current is None:
            continue
        if not ln:
            if inline:
                flush()
                current = None
            continue
        if END.match(ln) or OTHER_LABEL.match(ln):
            flush()
            current, in_block = None, False
            continue
        if is_prose(ln) and not inline:
            flush()
            current, in_block = None, False
            continue
        pending.append(ln)
        count += 1
        if count > 600:
            flush()
            current = None
    flush()
    out, seen = [], {}
    for (pos, as_printed, verified, _rest, sponsor), raw in entries:
        name, notes = clean_item(raw)
        if not name or NONE.match(name) or PEOPLE.match(name) or is_prose(name) or not re.search(r'[A-Za-z]', name):
            continue
        p = pos
        low = ' '.join(notes).lower()
        if 'unless amended' in low or 'if amended' in low:
            p = 'Amend'
        is_sponsor = sponsor or bool(re.search(r'\b(co-?)?(sponsor|source)\b', low))
        filed = as_printed + (f" ({'; '.join(notes)})" if notes else '')
        key = (name.lower(), p)
        if key in seen:
            prev = seen[key]
            if filed not in prev['position_as_filed'].split('; '):
                prev['position_as_filed'] += '; ' + filed
            prev['sponsor'] = prev['sponsor'] or is_sponsor
            continue
        rec = {'organization': name, 'position': p, 'position_as_filed': filed, 'heading': as_printed, 'notes': notes,
               'verified': verified, 'sponsor': is_sponsor}
        seen[key] = rec
        out.append(rec)
    version = VERSION.search(text)
    hearing = HEARING.search(text)
    return {'entries': out,
            'bill_version': next((g for g in version.groups() if g), '') if version else '',
            'hearing_date': hearing.group(1) if hearing else ''}


# ---------------------------------------------------------------- one session

def analysis_records(row, parsed, bill, url):
    meta = {k: v for k, v in row.items() if k not in ('trans_uid',)}
    adate = (row.get('analysis_date') or '')[:10]
    out = []
    for e in parsed['entries']:
        rec = {'organization': e['organization'], 'bill': bill['bill_number'], 'bill_title': bill.get('title', ''),
               'topic': bill.get('topic') or topic_of(bill.get('title', '')), 'position': e['position'],
               'position_as_filed': e['position_as_filed'], 'position_dates': adate,
               'committee': row.get('committee_name') or '', 'house': HOUSE.get(row.get('house') or '', row.get('house') or ''),
               'analysis_type': row.get('analysis_type') or '', 'analysis_date': adate,
               'bill_version': parsed['bill_version'], 'amendment_date': (row.get('amendment_date') or '')[:10],
               'hearing_date': parsed['hearing_date'], 'verified': e['verified'], 'sponsor': e['sponsor'],
               'notes': e['notes'], 'heading': e['heading'], 'analysis': meta, 'bill_id': bill['bill_id'],
               'session': bill.get('session_name', ''),
               'source': {'name': SOURCE_NAME, 'url': url, 'member': row.get('source_doc') or '',
                          'analysis_page': ANALYSIS_PAGE.format(bill['bill_id'])}}
        out.append(rec)
    return out


def read_session(fetcher, url, columns, bills, deadline):
    rf = FetchRange(fetcher, url)
    zf = zipfile.ZipFile(rf)
    members = {i.filename.replace('\\', '/').rsplit('/', 1)[-1].upper(): i for i in zf.infolist()}
    dat = members.get(TABLE + '.DAT')
    if dat is None:
        raise RuntimeError(f'no {TABLE}.dat in the archive')
    rows = list(table_rows(zf, dat, columns, lambda r: r.get('bill_id') in bills))
    rf.ahead = 1 << 18  # documents: one request each, usually
    todo = []
    for r in rows:
        info = members.get((r.get('source_doc') or '').replace('\\', '/').rsplit('/', 1)[-1].upper())
        todo.append((info.header_offset if info else -1, r, info))
    todo.sort(key=lambda t: t[0])
    out, info_out = [], {'analysis_rows': len(rows), 'analyses_read': 0, 'with_positions': 0, 'members_missing': [],
                         'members_failed': [], 'not_read_time_budget': 0}
    for _off, r, info in todo:
        if info is None:
            info_out['members_missing'].append(r.get('source_doc') or f"analysis {r.get('analysis_id')}")
            continue
        if time.time() > deadline:
            info_out['not_read_time_budget'] += 1
            continue
        try:
            parsed = parse_analysis(doc_text(zf.read(info)))
        except FileNotFoundError:
            raise
        except Exception as e:  # noqa: BLE001  one unreadable document does not stop the session
            info_out['members_failed'].append(f'{info.filename}: {e}'[:200])
            continue
        info_out['analyses_read'] += 1
        recs = analysis_records(r, parsed, bills[r['bill_id']], url)
        info_out['with_positions'] += bool(recs)
        out.extend(recs)
    info_out['positions'] = len(out)
    info_out['range_requests'] = rf.requests
    return out, info_out


def positions(fetcher=None, votes_path=VOTES, previous_path=PREVIOUS, budget=BUDGET_SECONDS):
    f = fetcher or Fetcher(delay=1.0)
    attempts = []
    if not Path(votes_path).exists():
        return None, [{'source': SOURCE_NAME, 'tried_on': today(), 'result': 'waiting: needs data/state-votes/CA.json (pipeline/ca_votes.py)'}]
    rec = json.loads(Path(votes_path).read_text(encoding='utf-8'))
    bills = {b['bill_id']: b for b in rec.get('bills', []) if b.get('bill_id')}
    by_session = {}
    for b in bills.values():
        by_session.setdefault(b.get('session_name'), {})[b['bill_id']] = b
    sessions = sorted((s for s in rec.get('sessions', []) if by_session.get(s.get('session_name')) and s.get('archive')),
                      key=lambda s: s.get('year_start') or 0, reverse=True)
    columns, how = DEFAULT_COLUMNS, 'capublic layout (pubinfo_load.zip gave none)'
    try:
        got = columns_from_load(f.get(LOAD_ZIP, quiet=True))
        attempts.append({'url': LOAD_ZIP, 'read_on': today(), 'result': 'column order read' if got else 'no bill_analysis_tbl layout found'})
        if got:
            columns, how = got, 'pubinfo_load.zip'
    except Exception as e:  # noqa: BLE001
        attempts.append({'url': LOAD_ZIP, 'tried_on': today(), 'result': f'failed: {e}'})
    deadline = time.time() + budget
    out, read_sessions = [], set()
    for s in sessions:
        url, name = s['archive'], s['session_name']
        if time.time() > deadline:
            attempts.append({'url': url, 'tried_on': today(), 'session': name, 'result': 'not read: time budget used (newest sessions first)'})
            continue
        try:
            got, info = read_session(f, url, columns, by_session[name], deadline)
        except FileNotFoundError as e:  # PDF documents and no pdftotext: nothing can be read this run
            attempts.append({'url': url, 'tried_on': today(), 'session': name, 'result': f'failed: {e}'})
            break
        except Exception as e:  # noqa: BLE001
            attempts.append({'url': url, 'tried_on': today(), 'session': name, 'result': f'failed: {e}'[:300]})
            continue
        out.extend(got)
        read_sessions.add(name)
        attempts.append({'url': url, 'read_on': today(), 'session': name, 'columns_from': how,
                         'cannabis_bills': len(by_session[name]), **info,
                         'result': f"{info['positions']} positions from {info['analyses_read']} analyses"})
    if not read_sessions:
        return None, attempts
    kept = carry_forward(previous_path, {s['session_name'] for s in sessions} - read_sessions)
    if kept:
        attempts.append({'source': str(Path(previous_path).name), 'result': f'{len(kept)} positions kept from the previous file '
                         'for sessions not read this run'})
    return out + kept, attempts


def carry_forward(path, sessions):
    path = Path(path)
    if not sessions or not path.exists():
        return []
    old = json.loads(path.read_text(encoding='utf-8'))
    return [dict(p, carried_forward_from=p.get('carried_forward_from') or old.get('checked_on'))
            for p in old.get('positions', []) if p.get('session') in sessions]


if __name__ == '__main__':
    import sys
    pos, att = positions()
    print(json.dumps(att, indent=1)[:6000])
    print('positions:', None if pos is None else len(pos))
    sys.exit(0 if pos is not None else 1)

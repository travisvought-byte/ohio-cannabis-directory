"""Nebraska: who took a position on the state's cannabis bills, from the Nebraska Legislature's own records
(nebraskalegislature.gov). Owner direction, December 12 and 21, 2026. Run in GitHub Actions.

What is read, for each cannabis bill in data/state-votes/NE.json (newest session first):
- The bill page (/bills/view_bill.php?DocumentID=N), only for its Committee Info links.
- The committee statement (/FloorDocs/<legislature>/PDF/CS/<bill>.pdf), turned into text with pdftotext -layout
  (poppler-utils). It lists everyone who testified at the public hearing under Proponents, Opponents and Neutral, each
  with whom they represented; statements from 2021 and before also list submitted written testimony the same way.
  A name marked * is ADA-accommodation written testimony. Proponent -> Support, Opponent -> Oppose, Neutral -> Neutral.
- The online comment list (/bills/view_online_comments.php?DocumentID=N), on bills from 2023 on: every online
  public-record comment, filed as Proponent, Opponent or Neutral, with whom the commenter represented. The page gives
  no comment dates, so position_dates is left blank for comments.
Organizations only: rows representing "self", the introducing senator ("Introducer", "Opening Presenter") and the
committee presenting its own bill are left out. A row naming more than one organization with ";" or " / " is split
into one record per organization; the text as filed is kept in representing_as_filed. Rows for the same organization,
bill, position and kind of appearance are kept as one record listing every person.

robots.txt (read December 21, 2026) disallows only /trans/search.php, /bills/search_by_date.php and
/bills/search_by_introducer.php and asks for Crawl-delay: 3, which the Fetcher honours.

Not used: the "Non Testifiers" PDFs (/FloorDocs/<n>/PDF/NT/<bill>.pdf) are scanned images with no text layer
(LB677's returned 625,954 bytes and no text from pdftotext), so they cannot be read without OCR; they are recorded
as attempts, not read. Hearing transcripts are not used: the committee statement is the Legislature's own record
of who appeared and for whom.
"""
import re
import shutil
import subprocess
import time
from datetime import date, datetime
from html import unescape
from pathlib import Path
from urllib.parse import urljoin

from pipeline import votes_common as vc
from pipeline.legiscan_votes import topic_of

ROOT = Path(__file__).resolve().parent.parent
VOTES = ROOT / 'data/state-votes/NE.json'
BASE = 'https://nebraskalegislature.gov'
TODAY = date.today().isoformat()
POSITION = {'proponent': 'Support', 'opponent': 'Oppose', 'neutral': 'Neutral'}
NOT_ORG = re.compile(r'^(self|myself|introducer|opening presenter|none|n/?a|)$', re.I)
SECTION = re.compile(r'^\s*(Proponents|Opponents|Neutral)\s*:\s*(Representing:)?\s*$')
STOP = re.compile(r'^\s*(Summary of purpose|\* ADA Accommodation|Explanation of amendment|Section[- ]by[- ]section)', re.I)
FOOTER = re.compile(r'Committee Statement:\s*[A-Z]+\d+|^\s*[0-9a-f]{20,}\s+Page \d+\s*$|^\s*Page \d+\s*$')


def _clean(s):
    return ' '.join(unescape(s or '').split())


def legislature_number(session_name):
    m = re.search(r'(\d+)(?:st|nd|rd|th)\s+Legislature', session_name or '')
    return m.group(1) if m else None


def bill_links(page, page_url):
    """Committee statement, online comment list and non-testifier links from a bill page."""
    out = {}
    for href, label in re.findall(r'''<a href=['"]([^'"]+)['"]>\s*(Committee Statement|Online Comment List|Non Testifiers)\s*</a>''', page):
        out.setdefault(label, urljoin(page_url, unescape(href)))
    return out


def pdf_text(raw):
    """pdftotext -layout on PDF bytes; None when poppler is not installed."""
    if not shutil.which('pdftotext'):
        return None
    r = subprocess.run(['pdftotext', '-layout', '-', '-'], input=raw, capture_output=True, timeout=120)
    return r.stdout.decode('utf-8', 'replace')


def split_orgs(rep):
    """'Generation V; Grateful Green' -> two; 'NE Nebraska / self' -> one; ', and self' dropped."""
    rep = re.sub(r',?\s+and\s+self\s*$', '', rep, flags=re.I)
    parts = [p.strip(' ,') for p in re.split(r';|\s/\s', rep)]
    return [p for p in parts if p and not NOT_ORG.match(p)]


def statement_header(text):
    def field(label):
        m = re.search(rf'^\s*{label}:\s+(.+(?:\n\s{{10,}}\S.*)*)', text, re.M)
        return _clean(m.group(1)) if m else ''
    head = re.search(r'^\s*(ONE HUNDRED .*?LEGISLATURE\s*-\s*.*?SESSION\s*-\s*\d{4})', text, re.M)
    hearing = field('Hearing Date')
    iso = ''
    m = re.search(r'([A-Z][a-z]+ \d{1,2}, \d{4})', hearing)
    if m:
        try:
            iso = datetime.strptime(m.group(1), '%B %d, %Y').date().isoformat()
        except ValueError:
            iso = ''
    action = re.search(r'Final Committee Action:\s*\n\s*(.+)', text)
    return {'statement_session': _clean(head.group(1)) if head else '', 'hearing_date': hearing, 'hearing_date_iso': iso,
            'committee': field('Committee On'), 'introducer': field('Introducer'), 'one_liner': field('One Liner'),
            'committee_action': _clean(action.group(1)) if action else ''}


def statement_rows(text):
    """(position word, appearance, name, representing, ada) for every row of the testimony lists."""
    rows, sec, mode, skip_next = [], None, 'Testified at hearing', False
    started = False
    for line in text.splitlines():
        if skip_next:  # the committee-name line under a page footer
            skip_next = False
            continue
        if FOOTER.search(line):
            skip_next = 'Committee Statement:' in line
            continue
        if re.search(r'^\s*(Oral\s+)?Testimony:\s*$', line):
            started, mode, sec = True, 'Testified at hearing', None
            continue
        if re.search(r'Written Testimony:\s*$', line):
            started, mode, sec = True, 'Written testimony', None
            continue
        if not started:
            continue
        if STOP.search(line):
            break
        m = SECTION.match(line)
        if m:
            sec = m.group(1)
            continue
        if not line.strip() or not sec:
            continue
        lead = len(line) - len(line.lstrip())
        cells = re.split(r'\s{2,}', line.strip(), maxsplit=1)
        if lead >= 30 and len(cells) == 1 and rows:  # an organization name wrapped onto the next line
            rows[-1][3] = (rows[-1][3] + ' ' + cells[0]).strip()
            continue
        name, rep = cells[0], (cells[1] if len(cells) > 1 else '')
        ada = name.endswith('*')
        rows.append([sec, mode, name.rstrip('*').strip(), _clean(rep), ada])
    return [tuple(r) for r in rows]


def comment_rows(page):
    """(position word, name, representing) for every online comment on a comment-list page."""
    out = []
    parts = re.split(r'card-header leg-header">\s*(Proponent|Opponent|Neutral)\s*-\s*\d+\s*Comments Submitted', page)
    for i in range(1, len(parts) - 1, 2):
        cells = re.findall(r'<div class="col-6 border">(.*?)</div>', parts[i + 1], re.S)
        for j in range(0, len(cells) - 1, 2):
            name = _clean(re.sub(r'<[^>]+>', ' ', cells[j]))
            for rep in re.split(r'<br\s*/?>', cells[j + 1]):
                rep = _clean(re.sub(r'<[^>]+>', ' ', rep))
                if name and rep:
                    out.append((parts[i], name, rep))
    return out


def _record(bill, word, appearance, org, rep, url, src_name, extra):
    return {'organization': org, 'bill': bill['bill_number'], 'bill_title': bill.get('title', ''),
            'topic': bill.get('topic') or topic_of(bill.get('title', '')), 'position': POSITION[word.lower().rstrip('s')],
            'position_as_filed': word, 'appearance': appearance, 'representing_as_filed': rep,
            'session': bill.get('session_name', ''), 'bill_page': bill.get('state_link', ''),
            'source': {'name': src_name, 'url': url}, **extra}


def statement_positions(text, url, bill):
    head = statement_header(text)
    hearing_committee = head['committee'].lower()
    groups = {}
    for word, mode, name, rep, ada in statement_rows(text):
        if name.lower().startswith('senator '):
            continue
        for org in split_orgs(rep):
            if hearing_committee and org.lower() in (hearing_committee + ' committee', hearing_committee):
                continue  # committee staff presenting the committee's own bill
            appearance = 'ADA accommodation written testimony' if ada else mode
            key = (org.lower(), word, appearance)
            if key not in groups:
                groups[key] = _record(bill, word, appearance, org, rep, url,
                                      'Nebraska Legislature, committee statement', {
                                          'position_dates': head['hearing_date'], 'hearing_date': head['hearing_date_iso'],
                                          'committee': head['committee'], 'introducer': head['introducer'],
                                          'one_liner': head['one_liner'], 'committee_action': head['committee_action'],
                                          'statement_session': head['statement_session'], 'witnesses': []})
            groups[key]['witnesses'].append({'name': name, 'representing': rep})
    return list(groups.values())


def comment_positions(page, url, bill):
    groups = {}
    for word, name, rep in comment_rows(page):
        for org in split_orgs(rep):
            key = (org.lower(), word)
            if key not in groups:
                groups[key] = _record(bill, word, 'Online public record comment', org, rep, url,
                                      'Nebraska Legislature, online public record comments',
                                      {'position_dates': '', 'commenters': []})
            groups[key]['commenters'].append({'name': name, 'representing': rep})
    return list(groups.values())


def positions(budget_minutes=40, fetcher=None):
    import json
    if not VOTES.exists():
        return None, [{'source': 'Nebraska Legislature committee statements', 'tried_on': TODAY,
                       'result': 'waiting: needs data/state-votes/NE.json from the votes pull'}]
    bills = json.loads(VOTES.read_text(encoding='utf-8')).get('bills', [])
    bills.sort(key=lambda b: (legislature_number(b.get('session_name')) or '0').zfill(4), reverse=True)  # newest first
    f = fetcher or vc.Fetcher(delay=3.0)
    deadline = time.time() + budget_minutes * 60
    out, notes = [], []
    for bill in bills:
        url = bill.get('state_link')
        if not url or '/bills/view_bill.php' not in url:
            continue
        if time.time() > deadline:
            notes.append({'url': url, 'tried_on': TODAY, 'result': 'skipped: time budget used up'})
            continue
        try:
            links = bill_links(f.text(url), url)
        except Exception:  # noqa: BLE001  (the Fetcher logged it)
            continue
        if not links:
            notes.append({'url': url, 'read_on': TODAY, 'result': 'no committee statement or comment list linked'})
        cs = links.get('Committee Statement')
        if cs:
            try:
                raw = f.get(cs)
                text = pdf_text(raw)
                if text is None:
                    notes.append({'url': cs, 'tried_on': TODAY, 'result': 'not parsed: pdftotext (poppler-utils) is not installed'})
                else:
                    rows = statement_positions(text, cs, bill)
                    out.extend(rows)
                    notes.append({'url': cs, 'parsed_on': TODAY, 'result': f'{len(rows)} organization records'})
            except Exception:  # noqa: BLE001
                pass
        cl = links.get('Online Comment List')
        if cl:
            try:
                rows = comment_positions(f.text(cl), cl, bill)
                out.extend(rows)
                notes.append({'url': cl, 'parsed_on': TODAY, 'result': f'{len(rows)} organization records'})
            except Exception:  # noqa: BLE001
                pass
        if links.get('Non Testifiers'):
            notes.append({'url': links['Non Testifiers'], 'tried_on': TODAY,
                          'result': 'not read: scanned image PDF with no text layer'})
    attempts = f.log + notes
    if not any(a.get('read_on') for a in f.log):
        return None, attempts
    return out, attempts


if __name__ == '__main__':
    import json
    p, a = positions()
    print(json.dumps({'positions': len(p or []), 'organizations': len({x['organization'] for x in p or []}),
                      'attempts': a}, indent=1)[:4000])

"""Iowa cannabis roll calls from the Iowa Legislature's own floor-vote pages, with no key. Writes
data/state-votes/IA.json through pipeline.votes_common.build_record, so vote_pages.py builds the page.
Owner direction, December 12, 2026. Run in GitHub Actions (.github/workflows/state-votes.yml):
python -m pipeline.ia_votes

Source: the Legislative Services Agency's "Floor Votes on Bills" page on www.legis.iowa.gov (robots.txt disallows
only /chambers/).
- Sessions: /legislation/findLegislation/floorVotes lists every General Assembly session it holds (the <li data-ga
  data-session data-year> picker). It reaches back to the 88th General Assembly (2019); the 87th (2017-2018) is not
  offered, and asking for it returns the current session, which is detected and skipped.
- Bills: /legislation/findLegislation/floorVotes?ga=<GA>&session=<1|2>&chamberID=H lists every floor vote on a bill in
  that session, House and Senate, with the bill's official title, the date, the chamber, the printed totals and a
  link to the vote record (?action=result&calendarItemID=<id>&useFile=true&chamberID=<H|S>). A bill counts when its
  title names cannabis, marijuana, hemp or THC (votes_common.CANNABIS).
- Votes: each vote record lists the members under AYES/YEAS, NAYS, ABSENT OR NOT VOTING, and in the House RULE 76, in
  the Senate PRESENT and EXCUSED. House records put the party letter before each surname ("(R) Holt"); Senate
  records give surnames only.

Amendment votes sit behind a script on the page and are not read; committee votes are not on this page. A roll call
whose names do not add up to the printed count for every section is skipped and logged rather than guessed."""
import argparse
import html as _html
import re
import shutil
import subprocess
import sys
import time
from datetime import date, datetime, timezone
from urllib.parse import quote, urljoin

from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, slug, strip_tags, write

STATE = 'IA'
SITE = 'https://www.legis.iowa.gov'
BASE = SITE + '/legislation/findLegislation/floorVotes'
LIST_URL = BASE + '?ga={ga}&session={session}&chamberID={chamber}'
VOTE_CODES = {'AYES': 'Yea', 'YEAS': 'Yea', 'NAYS': 'Nay', 'ABSENT OR NOT VOTING': 'Not voting', 'PRESENT': 'Present',
              'EXCUSED': 'Excused', 'RULE 76': 'Abstain'}
TALLY_KEY = {'AYES': 'yea', 'YEAS': 'yea', 'NAYS': 'nay', 'ABSENT OR NOT VOTING': 'absent_or_not_voting',
             'PRESENT': 'present', 'EXCUSED': 'excused', 'RULE 76': 'rule_76'}
HEADING = re.compile(r'^\s*(AYES|YEAS|NAYS|ABSENT OR NOT VOTING|PRESENT|EXCUSED|RULE 76|PRESIDING|SPEAKER|PRESIDENT'
                     r'(?: PRO TEM(?:PORE)?)?)\s*[-–—:]\s*(.*?)\s*$')
HOUSE_NAME = re.compile(r'\(([A-Z])\)\s*([^()]*?)\s*(?=\([A-Z]\)|$)')
RESULT = re.compile(r'^(PASSED|FAILED|LOST|ADOPTED|DEFEATED|CONCURRED|NOT PASSED)\b', re.I)


class Deadline:
    def __init__(self, minutes):
        self.end = time.time() + minutes * 60

    def over(self):
        return time.time() > self.end


# ---- sessions and the floor-vote list -----------------------------------------------------------------------------

def sessions_of(page):
    """[(ga, session, year)] from the session picker, newest first."""
    out = set()
    for m in re.finditer(r'<li[^>]*\bdata-ga="(\d+)"[^>]*\bdata-session="(\d+)"[^>]*\bdata-year="(\d{4})"', page):
        out.add((int(m[1]), int(m[2]), int(m[3])))
    return sorted(out, key=lambda x: (x[2], x[0], x[1]), reverse=True)


def selected_session(page):
    """(ga, session) the page actually shows (the picker's selected entry), or None."""
    m = re.search(r'<li[^>]*class="selected[^"]*"[^>]*\bdata-ga="(\d+)"[^>]*\bdata-session="(\d+)"', page)
    return (int(m[1]), int(m[2])) if m else None


def is_list_page(page):
    return 'selectionList' in page and 'replaceDiv' in page


def _clean(text):
    return re.sub(r'\s+', ' ', strip_tags(_html.unescape(text or '')).replace('\n', ' ')).strip()


def floor_list(page, page_url):
    """Every vote row of a floor-vote list page: dicts with bill, title, chamber, date, item id, vote record URL,
    bill page URL and the printed totals."""
    out = []
    parts = re.split(r'(?=<div class="section bill sortable")', page)
    for sec in parts[1:]:
        # the title attribute holds markup ('(Formerly <a ...>)'), so the opening tag runs to data-billname='...'>
        head = re.match(r'<div class="section bill sortable"(.*?data-billname=\'[^\']*\')\s*>', sec, re.S)
        if not head:
            continue
        attrs = head[1]
        bill = re.search(r"data-billname='([^']*)'", attrs)
        title = re.search(r"data-contenttitle\s*=\s*'(.*?)'\s+data-billname", attrs, re.S)
        chamber = re.search(r'data-chamber="([HS])"', attrs)
        item = re.search(r'data-id="(\d+)"', attrs)
        stamp = re.search(r"data-datestamp='(\d+)'", attrs)
        link = re.search(r'href="(\?action=result[^"]*)"', sec)
        if not (bill and chamber and link):
            continue
        day = re.search(r'<div class="srow">(\d{2})/(\d{2})/(\d{4})</div>', sec)
        if day:
            when = f'{day[3]}-{day[1]}-{day[2]}'
        elif stamp:  # midnight Central time, in milliseconds; noon UTC of the same day is safe either way
            when = datetime.fromtimestamp(int(stamp[1]) / 1000 + 6 * 3600, timezone.utc).date().isoformat()
        else:
            when = None
        bill_href = re.search(r'href="(/legislation/BillBook\?[^"]*)"', sec)
        tally = {}
        for label, n in re.findall(r'<div class="srow">\s*(AYES|NAYS|ABSENT OR NOT VOTING)\s*:\s*(\d+)\s*</div>', sec):
            tally[TALLY_KEY[label]] = int(n)
        out.append({'bill': re.sub(r'\s+', ' ', bill[1]).strip(), 'title': _clean(title[1]) if title else '',
                    'chamber': chamber[1], 'date': when, 'item': item[1] if item else None,
                    'vote_url': urljoin(page_url, _html.unescape(link[1])),
                    'bill_link': urljoin(SITE, quote(_html.unescape(bill_href[1]), safe='/?&=')) if bill_href else None,
                    'list_tally': tally})
    return out


# ---- the vote record ----------------------------------------------------------------------------------------------

def record_text(raw):
    """Text of a vote record: layout text from pdftotext for a PDF, plain text for an HTML page."""
    if raw[:5] == b'%PDF-':
        exe = shutil.which('pdftotext')
        if not exe:
            raise RuntimeError('pdftotext is not installed')
        return subprocess.run([exe, '-layout', '-enc', 'UTF-8', '-', '-'], input=raw, capture_output=True, check=True,
                              timeout=120).stdout.decode('utf-8', 'replace')
    return strip_tags(raw.decode('utf-8', 'replace'))


def parse_date(text):
    m = re.search(r'DATE:\s*(\d{1,2})/(\d{1,2})/(\d{4})', text)
    if m:
        return f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}'
    m = re.search(r'DATE:\s*([A-Z][a-z]+)\.?\s+(\d{1,2}),\s*(\d{4})', text)
    if m:
        for fmt in ('%B %d %Y', '%b %d %Y'):
            try:
                return datetime.strptime(f'{m[1]} {m[2]} {m[3]}', fmt).date().isoformat()
            except ValueError:
                continue
    return None


def senate_names(lines):
    """Surnames from Senate name lines. Columns are separated by two or more spaces in layout text; with single
    spaces only, a token after one ending in a comma is its initial ('Taylor, J.')."""
    wide = [c.strip() for ln in lines for c in re.split(r'\s{2,}', ln.strip()) if c.strip()]
    narrow = []
    for ln in lines:
        for tok in ln.split():
            if narrow and narrow[-1].endswith(','):
                narrow[-1] += ' ' + tok
            else:
                narrow.append(tok)
    return wide, narrow


def parse_record(text, chamber):
    """One roll call from a vote record's text. Returns (roll, problem); roll is None when the record cannot be read
    with certainty."""
    lines = [ln.rstrip() for ln in text.replace('\f', '\n').splitlines()]
    seq = re.search(r'SEQUENCE NO\.?\s*(\d+)', text)
    day = parse_date(text)
    heads = []
    for i, ln in enumerate(lines):
        m = HEADING.match(ln)
        if m:
            heads.append((i, m[1], m[2]))
    if not heads:
        return None, 'no vote headings'
    first = heads[0][0]
    start = next((i for i, ln in enumerate(lines) if 'SEQUENCE NO' in ln), -1)
    motion_lines, result = [], None
    for ln in lines[start + 1:first]:
        t = re.sub(r'\s*TIME:\s*\S+(\s*[AP]\.?M\.?)?\s*$', '', ln.strip(), flags=re.I).strip()
        if not t:
            continue
        r = RESULT.match(t)
        if r and t.upper() == t:
            result = t
        motion_lines.append(re.sub(r'\s{2,}', ' ', t))
    votes, tally, people = [], {}, {}
    for n, (i, label, rest) in enumerate(heads):
        if label not in VOTE_CODES:
            continue
        if not re.fullmatch(r'\d+', rest):
            return None, f'{label}: no printed count'
        count = int(rest)
        end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        body = [ln for ln in lines[i + 1:end] if ln.strip()]
        if chamber == 'H':
            names = []
            for ln in body:
                for party, name in HOUSE_NAME.findall(ln):
                    if name.strip():  # a party letter with no name after it (seen under "RULE 76 - 0") is not a vote
                        names.append((name.strip(), party))
            if len(names) != count:
                return None, f'{label}: printed {count}, read {len(names)}'
        else:
            wide, narrow = senate_names(body)
            pick = wide if len(wide) == count else narrow if len(narrow) == count else None
            if pick is None:
                return None, f'{label}: printed {count}, read {len(wide)}'
            names = [(nm, None) for nm in pick]
        tally[TALLY_KEY[label]] = count
        for name, party in names:
            key = f'{chamber}-{slug(name)}'
            people.setdefault(key, {'name': name, 'last_name': name.split(',')[0].strip(), 'party': party,
                                    'district': None, 'role': 'Rep' if chamber == 'H' else 'Sen'})
            votes.append((key, VOTE_CODES[label]))
    if not votes:
        return None, 'no names'
    return {'seq': seq[1] if seq else None, 'date': day, 'motion': ' — '.join(motion_lines), 'result': result,
            'votes': votes, 'tally': tally, 'people': people}, None


def to_roll(row, parsed, ga, session, year):
    passed = None
    if parsed['result']:
        passed = parsed['result'].upper().startswith(('PASSED', 'ADOPTED', 'CONCURRED'))
    motion = parsed['motion'] or 'Vote on the bill'
    return {'session_name': f'{year} Session (General Assembly {ga}, Session {session})', 'year_start': year,
            'year_end': year, 'bill': row['bill'], 'title': row['title'], 'bill_link': row['bill_link'],
            'date': parsed['date'] or row['date'], 'chamber': row['chamber'], 'committee': None, 'motion': motion,
            'source': row['vote_url'], 'seq': parsed['seq'] or row['item'], 'votes': parsed['votes'],
            'tally': parsed['tally'] or row['list_tally'], 'passed': passed, 'result': parsed['result'],
            # the page lists votes on bills; amendment votes are kept apart behind "Amendment Votes"
            'passage': not re.search(r'reconsider', motion, re.I)}


# ---- run ----------------------------------------------------------------------------------------------------------

def list_page(f, url):
    """A floor-vote list page; a short page served with HTTP 200 is fetched once more."""
    for attempt in range(2):
        page = f.text(url)
        if is_list_page(page):
            return page
        f.log.append({'url': url, 'tried_on': date.today().isoformat(), 'result': f'not a vote list ({len(page)} bytes)'})
        time.sleep(10)
    raise RuntimeError('not a vote list page')


def run(budget_minutes=40, delay=1.0):
    f, deadline, today = Fetcher(delay=delay), Deadline(budget_minutes), date.today().isoformat()
    try:
        first = list_page(f, BASE)
    except Exception as e:  # noqa: BLE001
        print(f'IA: session list failed: {e}')
        return build_record(STATE, [], {}, SOURCE, RULES, f.log)
    sessions = [s for s in sessions_of(first) if s[2] >= FROM_YEAR]
    print(f'IA: sessions {sessions}')
    rolls, people, skipped = [], {}, []
    for ga, session, year in sessions:
        if deadline.over():
            f.log.append({'url': LIST_URL.format(ga=ga, session=session, chamber='H'), 'tried_on': today,
                          'result': 'skipped: run time budget used up'})
            continue
        rows = []
        for ch in ('H', 'S'):
            url = LIST_URL.format(ga=ga, session=session, chamber=ch)
            try:
                page = list_page(f, url)
            except Exception as e:  # noqa: BLE001
                print(f'IA {ga}/{session}: list failed {url}: {e}')
                continue
            if selected_session(page) not in (None, (ga, session)):
                f.log.append({'url': url, 'tried_on': today, 'result': f'skipped: the page showed {selected_session(page)}'})
                continue
            got = floor_list(page, url)
            rows += got
            if any(r['chamber'] == 'S' for r in got) and any(r['chamber'] == 'H' for r in got):
                break  # the list holds both chambers whatever chamberID says
        seen, hits = set(), []
        for r in rows:
            if r['vote_url'] not in seen and CANNABIS.search(r['title']):
                seen.add(r['vote_url'])
                hits.append(r)
        print(f'IA {ga}/{session} ({year}): {len(rows)} floor votes, {len(hits)} on cannabis bills')
        for row in hits:
            if deadline.over():
                f.log.append({'url': row['vote_url'], 'tried_on': today, 'result': 'skipped: run time budget used up'})
                continue
            try:
                parsed, problem = parse_record(record_text(f.get(row['vote_url'])), row['chamber'])
            except Exception as e:  # noqa: BLE001
                print(f"IA {ga}/{session} {row['bill']}: failed: {e}")
                continue
            if not parsed:
                skipped.append({'url': row['vote_url'], 'reason': problem})
                f.log.append({'url': row['vote_url'], 'tried_on': today, 'result': f'roll call skipped: {problem}'})
                continue
            for k, v in parsed['people'].items():
                people.setdefault(k, v)
            rolls.append(to_roll(row, parsed, ga, session, year))
    if skipped:
        print(f'IA: {len(skipped)} roll calls skipped as unreadable: {skipped[:20]}')
    return build_record(STATE, rolls, people, SOURCE, RULES, f.log)


SOURCE = {'name': 'Iowa Legislature: Floor Votes on Bills (Legislative Services Agency)', 'url': BASE,
          'note': 'Each roll call links to the Legislature’s own vote record. House records give each member’s party '
                  'letter and surname; Senate records give surnames only, so Senate party is blank. No record gives '
                  'districts. The page reaches back to 2019 (88th General Assembly); 2017–2018 are not on it. '
                  'Amendment votes and committee votes are not read.'}
RULES = {'vote_codes': 'AYES/YEAS → Yea, NAYS → Nay, ABSENT OR NOT VOTING → Not voting (the record does not split absent '
                       'from not voting), PRESENT → Present, EXCUSED → Excused, RULE 76 → Abstain (House records list '
                       'members under RULE 76 apart from those absent or not voting).',
         'passage': 'Every vote on the Floor Votes on Bills list is a vote on the bill itself (passage, concurrence or '
                    'conference report); amendment votes are listed apart and not read. A reconsideration is not passage.',
         'unreadable': 'A roll call whose names do not add up to the printed count in every section is skipped and logged.'}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--budget-minutes', type=float, default=40)
    ap.add_argument('--delay', type=float, default=1.0)
    a = ap.parse_args(argv)
    return write(STATE, run(a.budget_minutes, a.delay))


if __name__ == '__main__':
    sys.exit(main())

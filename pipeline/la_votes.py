"""Louisiana cannabis roll calls from the Legislature's own site, with no key. Writes data/state-votes/LA.json through
pipeline.votes_common.build_record, so vote_pages.py builds the page. Owner direction, December 13, 2026.
Run in GitHub Actions (python -m pipeline.la_votes).

Source: legis.la.gov (no robots.txt; the site answers 404 for it, which means no rules).
- Sessions: codes of the form 19RS (2019 Regular Session) and 181ES (2018 First Extraordinary Session); the
  extraordinary sessions of a year are numbered in order, so they are tried until one has no bills.
- Bills: /legis/BillSearchListQ.aspx?s=<code>&r=HB1* lists a session's House bills (likewise SB, HCR, SCR, HR, SR),
  100 a page, each with its subject line ("DRUGS/CONTROLLED: Provides relative to marijuana for therapeutic use") and a
  link to /legis/BillInfo.aspx?i=<id>. Later pages come from the page's own " > " link, an ASP.NET postback that sends
  the page's form back. A bill counts when its short title on the bill page names cannabis, marijuana, hemp or THC
  (votes_common.CANNABIS).
- Votes: the bill page lists each floor roll call as "House Vote on HB 358 FINAL PASSAGE (#289)", a link to
  /legis/ViewDocument.aspx?d=<id>, a PDF with the date, then YEAS, NAYS and ABSENT, each a list of names and
  "Total -- 74". Past 20 roll calls the list moves to /legis/BillDocs.aspx?i=<id>&t=votes, which is read instead.

The vote PDFs give surnames only (with an initial or first name where two members share a surname: "Brown, C.",
"Morris, Jay"), so party and district are left blank. The presiding officers are printed as "Mr. Speaker" and
"Mr. President", so each gets one entry per session. Committee votes are not published by member with the bill and
are not read. Quorum calls are attendance, not votes on the bill, and are skipped. A roll call whose names do not add
up to the printed totals is skipped and logged rather than guessed."""
import html as _html
import re
import shutil
import subprocess
import sys
import time
from datetime import date
from urllib.parse import urlencode, urljoin

from pipeline.fl_votes import finish, previous, previous_complete
from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, slug, write

STATE = 'LA'
SITE = 'https://legis.la.gov/legis/'
LIST_URL = SITE + 'BillSearchListQ.aspx?s={code}&r={typ}1*'
BILL_LINK = SITE + 'BillInfo.aspx?s={code}&b={bill}'
TYPES = ('HB', 'SB', 'HCR', 'SCR', 'HR', 'SR')
ORDINAL = ('First', 'Second', 'Third', 'Fourth', 'Fifth', 'Sixth')
VOTE_LINK = re.compile(r'^(House|Senate) Vote on\s+(.*?)\s*(?:\(#\s*(\d+)\))?$')
HEADING = re.compile(r'^\s*(YEAS|NAYS|ABSENT|PRESENT|NOT VOTING|EXCUSED|ABSTAIN(?:ING)?)\s*$')
TOTAL = re.compile(r'Total\s*-+\s*(\d+)')
CODES = {'YEAS': 'Yea', 'NAYS': 'Nay', 'ABSENT': 'Absent', 'PRESENT': 'Present', 'NOT VOTING': 'Not voting',
         'EXCUSED': 'Excused', 'ABSTAIN': 'Abstain', 'ABSTAINING': 'Abstain'}
PASSAGE_MOTION = re.compile(r'^FINAL PASSAGE|^CONCUR|CONFERENCE (COMMITTEE )?REPORT|VETO|OVERRIDE|^(FINAL )?ADOPT', re.I)
NOT_PASSAGE_MOTION = re.compile(r'AMENDMENT\s*#|RECONSIDER|\bTABLE\b|QUORUM|\bREJECT', re.I)


def clean(text):
    return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', text or '')).replace('\xa0', ' ')).strip()


def session_name(code):
    m = re.fullmatch(r'(\d\d)(RS|(\d)ES)', code)
    if not m:
        return code
    year = 2000 + int(m[1])
    return f'{year} Regular Session' if m[2] == 'RS' else f'{year} {ORDINAL[int(m[3]) - 1]} Extraordinary Session'


def session_year(code):
    return 2000 + int(code[:2])


def pdf_text(raw, layout=True):
    exe = shutil.which('pdftotext')
    if not exe:
        raise RuntimeError('pdftotext is not installed')
    args = [exe, '-enc', 'UTF-8'] + (['-layout'] if layout else []) + ['-', '-']
    return subprocess.run(args, input=raw, capture_output=True, check=True, timeout=120).stdout.decode('utf-8', 'replace')


# ---- bill lists -----------------------------------------------------------------------------------------------------

def parse_list(html):
    """[(instrument id, printed number, row text)] from a bill list page: each row is the text between one bill's
    BillInfo link and the next bill's."""
    links = list(re.finditer(r'(?is)<a[^>]*href="[^"]*BillInfo\.aspx\?i=(\d+)[^"]*"[^>]*>(.*?)</a>', html))
    out, order = {}, []
    for k, m in enumerate(links):
        bid = m[1]
        end = next((x.start() for x in links[k + 1:] if x[1] != bid), len(html))
        if bid not in out:
            order.append(bid)
            out[bid] = [clean(m[2]), '']
        if not re.fullmatch(r'[HS][A-Z]{0,3}\d+', out[bid][0]) and re.fullmatch(r'[HS][A-Z]{0,3}\d+', clean(m[2])):
            out[bid][0] = clean(m[2])
        out[bid][1] += ' ' + clean(html[m.end():end])
    return [(b, out[b][0], out[b][1].strip()) for b in order]


def next_postback(html):
    """The event target of the page's ' > ' link, or None on the last page."""
    for m in re.finditer(r'(?is)<a([^>]*)>\s*(?:&gt;|>)\s*</a>', html):
        attrs = _html.unescape(m[1])
        if 'disabled' in attrs.lower():
            continue
        t = re.search(r"__doPostBack\(\s*'([^']+)'", attrs)
        if t:
            return t[1]
    return None


def form_fields(html, target):
    """The fields an ASP.NET postback sends back: the form's inputs (hidden and text, checked boxes), with the event
    target set."""
    form = re.search(r'(?is)<form[^>]*id="aspnetForm"[^>]*>(.*?)</form>', html) or re.search(r'(?is)<form[^>]*>(.*?)</form>', html)
    fields = {}
    for tag in re.findall(r'(?is)<input\b[^>]*>', form[1] if form else html):
        name = re.search(r'(?i)\bname="([^"]*)"', tag)
        if not name:
            continue
        typ = (re.search(r'(?i)\btype="([^"]*)"', tag) or [None, 'text'])[1].lower()
        if typ in ('submit', 'button', 'image', 'reset', 'file') or (typ in ('checkbox', 'radio') and 'checked' not in tag.lower()):
            continue
        val = re.search(r'(?is)\bvalue="([^"]*)"', tag)
        fields[_html.unescape(name[1])] = _html.unescape(val[1]) if val else ''
    fields['__EVENTTARGET'] = target
    fields['__EVENTARGUMENT'] = ''
    return fields


def form_action(html, page_url):
    m = re.search(r'(?is)<form[^>]*id="aspnetForm"[^>]*action="([^"]*)"', html) or re.search(r'(?is)<form[^>]*action="([^"]*)"', html)
    return urljoin(page_url, _html.unescape(m[1])) if m else page_url


# ---- bill page ------------------------------------------------------------------------------------------------------

def label(html, name):
    m = re.search(rf'(?is)<span[^>]*id="ctl00_PageBody_{name}"[^>]*>(.*?)</span>', html)
    return clean(m[1]) if m else None


def parse_bill_page(html, page_url):
    bill_id = label(html, 'LabelBillID')
    title = label(html, 'LabelShortTitle')
    status = label(html, 'LabelCurrentStatus')
    status = re.sub(r'^Current Status:\s*', '', status or '') or None
    votes = vote_links(html, page_url)
    more = None
    m = re.search(r'(?is)href="([^"]*BillDocs\.aspx\?[^"]*t=votes[^"]*)"', html)
    if m:
        more = urljoin(page_url, _html.unescape(m[1]))
    bill = re.sub(r'^([A-Z]+)\s*(\d+)$', r'\1 \2', bill_id) if bill_id else None
    return {'bill_id': bill_id, 'bill': bill, 'title': title, 'status': status, 'session': label(html, 'LabelSession'),
            'votes': votes, 'votes_page': more}


def vote_links(html, page_url):
    """[(chamber, motion, sequence, url)] for each floor roll call link."""
    out, seen = [], set()
    for href, text in re.findall(r'(?is)<a[^>]*href="([^"]*ViewDocument\.aspx\?d=\d+[^"]*)"[^>]*>(.*?)</a>', html):
        t = clean(text)
        m = VOTE_LINK.match(t)
        if not m:
            continue
        url = urljoin(page_url, _html.unescape(href))
        if url in seen:
            continue
        seen.add(url)
        motion = re.sub(r'^[HS][A-Z]{0,3}\s*\d+\s+', '', m[2]).strip()
        out.append(('H' if m[1] == 'House' else 'S', motion, m[3], url))
    return out


def is_passage(motion):
    return bool(PASSAGE_MOTION.search(motion or '')) and not NOT_PASSAGE_MOTION.search(motion or '')


# ---- vote PDFs ------------------------------------------------------------------------------------------------------

def parse_vote(text):
    """(roll, problem): the date and each section's names, checked against the section's printed total."""
    m = re.search(r'Date:\s*(\d{1,2})/(\d{1,2})/(\d{4})', text)
    if not m:
        return None, 'no date'
    day = f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}'
    section, names, votes, tally = None, [], [], {}
    text = re.sub(r'Total\s*-+\s*(\d+)', r'Total -- \1', text.replace('\f', '\n'))  # plain text breaks it over lines
    for ln in text.splitlines():
        h = HEADING.match(ln)
        if h:
            if section is not None:
                return None, f'{section}: no total before {h[1]}'
            section, names = h[1], []
            continue
        if section is None:
            continue
        t = TOTAL.search(ln)
        body = TOTAL.sub(' ', ln) if t else ln
        names += [n.strip() for n in re.split(r'\s{2,}', body.strip()) if n.strip()]
        if t:
            if len(names) != int(t[1]):
                return None, f'{section}: printed {t[1]}, read {len(names)}'
            key = CODES[section].lower().replace(' ', '_')
            if key in tally:
                return None, f'{section}: section appears twice'
            tally[key] = int(t[1])
            votes += [(n, CODES[section]) for n in names]
            section, names = None, []
    if section is not None:
        return None, f'{section}: no printed total'
    if not tally or 'yea' not in tally:
        return None, 'no vote sections'
    return {'date': day, 'votes': votes, 'tally': tally}, None


def read_vote(raw):
    """Layout text first (names side by side in columns); plain text (one name to a line) when that does not add up."""
    rc, problem = parse_vote(pdf_text(raw, layout=True))
    if rc:
        return rc, None
    rc, problem2 = parse_vote(pdf_text(raw, layout=False))
    return (rc, None) if rc else (None, f'{problem}; plain text: {problem2}')


def person(chamber, name, sname):
    role = 'Rep' if chamber == 'H' else 'Sen'
    if re.fullmatch(r'(?i)(mr\.?|madam) (speaker|president)', name):
        return f'{chamber}-presiding-officer-{slug(sname)}', {'name': f'{name} ({sname})', 'last_name': None, 'party': None,
                                                             'district': None, 'role': role}
    return f'{chamber}-{slug(name)}', {'name': name, 'last_name': name.split(',')[0].strip(), 'party': None,
                                       'district': None, 'role': role}


# ---- run ------------------------------------------------------------------------------------------------------------

def run(budget_minutes=40, delay=1.0, today=None):
    today = today or date.today()
    end = time.time() + budget_minutes * 60
    f = Fetcher(delay=delay)
    rolls, people, skipped = [], {}, []
    complete_before = set(previous_complete(STATE))

    def late():
        return time.time() > end

    def note(url, why):
        skipped.append({'url': url, 'reason': why})
        f.log.append({'url': url, 'tried_on': today.isoformat(), 'result': f'skipped: {why}'})

    def list_type(code, typ):
        """Candidate bills of one instrument type: [(BillInfo url, printed number)], whether every page was read, and
        how many bills the list had."""
        url = LIST_URL.format(code=code, typ=typ)
        html = f.text(url)
        if 'LabelBillID' in html:  # a session with one instrument of this type opens its bill page instead
            return [(url, label(html, 'LabelBillID') or typ)], True, 1
        html0 = html
        found, pages, firsts, ok, nrows = [], 0, set(), True, 0
        while True:
            rows = parse_list(html)
            if not rows or rows[0][0] in firsts:
                break
            firsts.add(rows[0][0])
            nrows += len(rows)
            for bid, num, text in rows:
                if CANNABIS.search(text):
                    found.append((urljoin(url, f'BillInfo.aspx?i={bid}'), num))
            pages += 1
            target = next_postback(html)
            if not target or pages >= 40:
                break
            if late():
                note(url, 'run time budget used up (later list pages)')
                ok = False
                break
            try:
                action = form_action(html, url)
                html = f.text(action, data=urlencode(form_fields(html, target)).encode(),
                              headers={'Content-Type': 'application/x-www-form-urlencoded'})
            except Exception as e:  # noqa: BLE001
                print(f'LA {code} {typ}: list page {pages + 1} failed: {e}')
                ok = False
                break
        total = re.search(r'There (?:are|is)\s+(\d[\d,]*)\s+Instruments?', html0)
        if total and nrows < int(total[1].replace(',', '')):
            note(url, f'list read {nrows} of the {total[1]} bills it counts')
            ok = False
        return found, ok, nrows

    codes = []
    for year in range(today.year, FROM_YEAR - 1, -1):
        codes.append(f'{year % 100:02d}RS')
        codes += [f'{year % 100:02d}{n}ES' for n in range(1, 7)]
    closed = {c for c in codes if session_year(c) < today.year and session_name(c) in complete_before}
    todo = sorted((c for c in codes if c not in closed), key=lambda c: (session_name(c) in complete_before, -session_year(c)))
    print(f'LA: {len(closed)} sessions kept from the earlier run, up to {len(todo)} to read')
    done, unfinished, missing_es = set(), set(), set()
    for code in todo:
        year = session_year(code)
        n = int(code[2]) if code.endswith('ES') else 0
        if n and any(f'{year % 100:02d}{k}ES' in missing_es for k in range(1, n)):
            continue  # an earlier-numbered extraordinary session of this year does not exist
        if late():
            note(LIST_URL.format(code=code, typ='HB'), 'run time budget used up')
            continue
        sname = session_name(code)
        cands, complete, listed = {}, True, 0
        for typ in TYPES:
            if n and typ not in ('HB', 'SB') and not listed:
                break  # no House or Senate bills: the extraordinary session does not exist
            if late():
                complete = False
                note(LIST_URL.format(code=code, typ=typ), 'run time budget used up')
                break
            try:
                found, ok, nrows = list_type(code, typ)
            except Exception as e:  # noqa: BLE001
                print(f'LA {sname} {typ}: list not read: {e}')
                if not (n and typ in ('HB', 'SB')):
                    complete = False
                continue
            listed += nrows
            complete = complete and ok
            for url, num in found:
                cands.setdefault(url, num)
        if n and not listed:
            missing_es.add(code)
            continue
        print(f'LA {sname}: {len(cands)} bills whose list row names cannabis')
        for bill_url, num in cands.items():
            if late():
                complete = False
                note(bill_url, 'run time budget used up')
                continue
            try:
                page = parse_bill_page(f.text(bill_url), bill_url)
            except Exception as e:  # noqa: BLE001
                print(f'LA {sname} {num}: bill page failed: {e}')
                complete = False
                continue
            if not page['bill'] or not CANNABIS.search(page['title'] or ''):
                continue
            links = page['votes']
            if page['votes_page'] and len(links) >= 20:
                try:
                    links = vote_links(f.text(page['votes_page']), page['votes_page']) or links
                except Exception as e:  # noqa: BLE001
                    print(f'LA {sname} {page["bill"]}: votes page failed: {e}')
            base = {'session_name': sname, 'year_start': year, 'year_end': year, 'bill': page['bill'], 'title': page['title'],
                    'bill_link': BILL_LINK.format(code=code, bill=page['bill_id']), 'status': page['status']}
            for ch, motion, seq, url in links:
                if re.search(r'(?i)quorum call', motion):
                    note(url, 'quorum call (attendance, not a vote on the bill)')
                    continue
                if late():
                    complete = False
                    note(url, 'run time budget used up')
                    break
                try:
                    raw = f.get(url)
                    if not raw.startswith(b'%PDF'):
                        raw = f.get(url)
                    if not raw.startswith(b'%PDF'):
                        note(url, 'not a PDF')
                        continue
                    rc, problem = read_vote(raw)
                except Exception as e:  # noqa: BLE001
                    print(f'LA {sname} {page["bill"]}: vote file failed {url}: {e}')
                    complete = False
                    continue
                if not rc:
                    note(url, problem)
                    continue
                vs = []
                for name, vote in rc['votes']:
                    key, p = person(ch, name, sname)
                    people.setdefault(key, p)
                    vs.append((key, vote))
                rolls.append(dict(base, date=rc['date'], chamber=ch, committee=None, motion=motion, source=url,
                                  seq=seq or url.rsplit('=', 1)[-1], votes=vs, tally=rc['tally'], passage=is_passage(motion)))
        (done if complete else unfinished).add(sname)
    carried_rolls, carried_people, carried_log, info = previous(STATE, skip=done)
    read_sources = {r['source'] for r in rolls}
    extra = [r for r in carried_rolls if r['source'] not in read_sources]
    for k, p in carried_people.items():
        people.setdefault(k, p)
    rolls += extra
    complete = done | (set(info.get('complete', [])) - unfinished)
    if skipped:
        print(f'LA: {len(skipped)} roll calls or pages skipped: {skipped[:20]}')
    print(f'LA: {len(rolls) - len(extra)} roll calls read this run, {len(extra)} kept from the earlier run')
    return finish(STATE, rolls, people, source={
        'name': 'Louisiana State Legislature: bill pages and floor vote records',
        'url': SITE + 'BillSearch.aspx',
        'note': 'Each cannabis bill’s page on legis.la.gov and the floor roll call PDFs it lists; every roll call links to '
                'the PDF it came from. The vote records list surnames only (with an initial or first name where two '
                'members share a surname) and the presiding officers by title, so party and district are not given. '
                'Committee votes are not published by member with the bill and are not read.'},
        rules={'vote_codes': 'YEAS → Yea, NAYS → Nay, ABSENT → Absent (the House and Senate records list every member '
                             'who did not vote under ABSENT). A record with any other section is read only if the section '
                             'is PRESENT, NOT VOTING, EXCUSED or ABSTAIN, mapped to the same words.',
               'passage': 'Roll calls the bill page names FINAL PASSAGE, CONCUR IN … AMENDMENTS, a conference report, a '
                          'veto override or ADOPTION are passage votes; amendment votes (AMENDMENT # …), motions to '
                          'reconsider, table or reject, and quorum calls are not.',
               'bills': 'A bill counts when its short title (subject line) names cannabis, marijuana, hemp or THC. House and '
                        'Senate bills, concurrent resolutions and resolutions are listed.',
               'unreadable': 'A roll call whose names do not add up to a section’s printed total is skipped and logged.',
               'incremental': 'Sessions read in full by an earlier run and closed before this year are kept from that run.'},
        log=f.log + carried_log, complete=complete,
        carried_dates={s: d for s, d in info.get('dataset_dates', {}).items() if s not in done})


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--budget-minutes', type=float, default=40)
    ap.add_argument('--delay', type=float, default=1.0)
    a = ap.parse_args(argv)
    return write(STATE, run(a.budget_minutes, a.delay))


if __name__ == '__main__':
    sys.exit(main())

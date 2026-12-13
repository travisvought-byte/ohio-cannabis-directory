"""Mississippi cannabis roll calls from the Legislature's own bill status files, with no key. Writes
data/state-votes/MS.json through pipeline.votes_common.build_record, so vote_pages.py builds the page.
Owner direction, December 12, 2026. Run in GitHub Actions (.github/workflows/state-votes.yml).

Source: billstatus.ls.state.ms.us (no robots.txt; the site answers 404 for it, which means no rules). Each session
has its own folder: /<year>/ for the regular session and /<year><n>E/ for the nth extraordinary session (/20251E/).
- Bills: /<folder>/pdf/all_measures/allmsrs.xml lists every measure with its short title and a link to its history.
  A measure counts when its short title names cannabis, marijuana, hemp or THC (votes_common.CANNABIS).
- History: /<folder>/pdf/history/SB/SB2095.xml gives each action (ACT_DESC, dated MM/DD with the chamber) and, where a
  roll call was taken, its PDF (ACT_VOTE); House and Senate amendments carry their own roll call PDFs (HAM_VOTE,
  SAM_VOTE) with the amendment's name and fate but no date.
- Votes: /<folder>/pdf/votes/house/0160003.pdf is a paragraph: "S. B. No. 2095 passed by the following vote:
  Yeas--Aguirre, Anderson (110th), ... Total--105. Nays--... Total--14. Absent or those not voting--... Total--3."

The vote files give surnames only, with the district where two members share a surname ("Anderson (110th)"), so
party is left blank and district is kept only where printed. The Speaker and the Senate's presiding officer are
printed as "Mr. Speaker" and "Mr. President". Amendment roll calls carry no date in the record, so their date is left
blank. A roll call whose names do not add up to the printed totals is skipped and logged rather than guessed."""
import html as _html
import re
import shutil
import subprocess
import sys
from datetime import date
from urllib.parse import urljoin

from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, slug, write

SITE = 'https://billstatus.ls.state.ms.us/'
SECTION = re.compile(r'(Yeas|Nays|Absent or those not voting|Absent and those not voting|Those not voting|Absent|Those voting present|Voting present|Present|Excused)'
                     r'\s*--(.*?)Total\s*--\s*(\d+)\s*\.', re.I | re.S)
CODES = {'yeas': 'Yea', 'nays': 'Nay', 'absent or those not voting': 'Not voting', 'absent and those not voting': 'Not voting', 'voting present': 'Present', 'those not voting': 'Not voting',
         'absent': 'Absent', 'present': 'Present', 'those voting present': 'Present', 'excused': 'Excused'}
TALLY = {'yeas': 'yea', 'nays': 'nay', 'absent or those not voting': 'absent_or_not_voting', 'absent and those not voting': 'absent_or_not_voting', 'voting present': 'present', 'those not voting': 'not_voting',
         'absent': 'absent', 'present': 'present', 'those voting present': 'present', 'excused': 'excused'}
PASSAGE_ACT = re.compile(r'\bpass|conference report adopted|\bconcurred\b|overrid|\bfailed\b', re.I)
NOT_PASSAGE_ACT = re.compile(r'reconsider|\btable|recommit|suspend|\bamendment\b', re.I)
ORDINAL = ('First', 'Second', 'Third', 'Fourth', 'Fifth', 'Sixth', 'Seventh', 'Eighth', 'Ninth')


def tag(block, name):
    m = re.search(rf'(?s)<{name}>(.*?)</{name}>', block)
    return _html.unescape(m[1]).strip() if m else None


def tags(block, name):
    return [_html.unescape(x).strip() for x in re.findall(rf'(?s)<{name}>(.*?)</{name}>', block)]


def folder_name(year, n):
    return str(year) if n == 0 else f'{year}{n}E'


def default_session_name(year, n):
    return f'{year} Regular Session' if n == 0 else f'{year} {ORDINAL[n - 1] if n <= len(ORDINAL) else str(n) + "th"} Extraordinary Session'


# ---- the session's measure list and a bill's history ----------------------------------------------------------------

def measures(xml, list_url):
    """(session name or None, [(bill, short title, history url, last action)]) from allmsrs.xml."""
    out = []
    for g in re.findall(r'(?s)<MSRGROUP>(.*?)</MSRGROUP>', xml):
        bill = re.sub(r'^([A-Z]+)\s*0*(\d+)$', r'\1 \2', re.sub(r'\s+', ' ', tag(g, 'MEASURE') or '').strip())
        link = tag(g, 'ACTIONLINK')
        if bill and link:
            out.append((bill, tag(g, 'SHORTTITLE') or '', urljoin(list_url, link), tag(g, 'ACTION')))
    return tag(xml, 'FORMATSESSION'), out


def mmdd(text, year):
    m = re.match(r'\s*(\d{1,2})/(\d{1,2})\b', text or '')
    return f'{year}-{int(m[1]):02d}-{int(m[2]):02d}' if m else ''


def history_votes(xml, hist_url, year):
    """Roll calls named in a history file: [(chamber, pdf url, motion, date, passage)], plus the long title."""
    out, seen = [], set()
    for a in re.findall(r'(?s)<ACTION>(.*?)</ACTION>', xml):
        vote = tag(a, 'ACT_VOTE')
        if not vote:
            continue
        desc = tag(a, 'ACT_DESC') or ''
        ch = re.search(r'\((H|S)\)', desc)
        url = urljoin(hist_url, vote)
        if url in seen:
            continue
        seen.add(url)
        motion = re.sub(r'^\s*\d{1,2}/\d{1,2}\s*(\((H|S)\)\s*)?', '', desc).strip()
        chamber = ch[1] if ch else ('H' if '/votes/house/' in url.lower() else 'S' if '/votes/senate/' in url.lower() else '')
        out.append((chamber, url, motion, mmdd(desc, year),
                    bool(PASSAGE_ACT.search(motion)) and not NOT_PASSAGE_ACT.search(motion)))
    for side, ch, word in (('HAM', 'H', 'House'), ('SAM', 'S', 'Senate')):
        for a in re.findall(rf'(?s)<{side}>(.*?)</{side}>', xml):
            vote = tag(a, f'{side}_VOTE')
            if not vote:
                continue
            url = urljoin(hist_url, vote)
            if url in seen:
                continue
            seen.add(url)
            motion = f"{word} {tag(a, f'{side}_DESC') or 'amendment'}" + (f" ({tag(a, f'{side}_DISP')})" if tag(a, f'{side}_DISP') else '')
            out.append((ch, url, motion, '', False))
    return out, tag(xml, 'LONGTITLE')


# ---- vote PDFs ----------------------------------------------------------------------------------------------------

def pdf_text(raw):
    """Text of a PDF with poppler's pdftotext (installed by the workflow)."""
    exe = shutil.which('pdftotext')
    if not exe:
        raise RuntimeError('pdftotext is not installed')
    return subprocess.run([exe, '-enc', 'UTF-8', '-', '-'], input=raw, capture_output=True, check=True,
                          timeout=120).stdout.decode('utf-8', 'replace')


def parse_vote(text):
    """(roll, problem) from a vote file's text: each section's names, checked against its printed total."""
    body = text.split('DISCLAIMER')[0]
    body = re.sub(r'(?<=[A-Za-z])-[ \t]*\n\s*(?=[A-Za-z])', '-', body.replace('\f', '\n'))  # a name broken at its hyphen
    body = re.sub(r'\s*\n\s*', ' ', body)
    body = re.sub(r'--+\s*None\s*\.(?!\s*Total)', '--None. Total--0.', body)  # 'Absent and those not voting----None.'
    head = re.search(r'(.*?) by the following vote:', body)
    votes, tally = [], {}
    for label, names, total in SECTION.findall(body):
        key = re.sub(r'\s+', ' ', label.lower())
        names = names.strip().rstrip('.').strip()
        got = [] if names.lower() in ('', 'none') else [n.strip() for n in names.split(',') if n.strip()]
        if len(got) != int(total):
            return None, f'{label}: printed {total}, read {len(got)}'
        if TALLY[key] in tally:
            return None, f'{label}: section appears twice'
        tally[TALLY[key]] = int(total)
        votes += [(n, CODES[key]) for n in got]
    if not tally:
        return None, 'no vote sections'
    leftover = SECTION.sub('', body.split('by the following vote:', 1)[-1])
    leftover = re.sub(r'(?i)Necessary for [A-Za-z ]+--\s*\d+', '', leftover)
    vac = re.search(r'(?i)Vacanc(?:y|ies)\s*--\s*(\d+)', leftover)
    leftover = re.sub(r'(?i)Vacanc(?:y|ies)\s*--\s*\d+\s*\.?', '', leftover)
    if '--' in leftover:
        return None, 'a vote section that is not recognised'
    result = re.search(r'(\w+)\s*$', head[1]) if head else None
    return {'heading': head[1].strip() if head else None, 'result': result[1].title() if result else None,
            'votes': votes, 'tally': tally, 'vacancies': int(vac[1]) if vac else None}, None


def person(chamber, name, sname):
    """Key and record for a printed name: 'Anderson (110th)' keeps district 110; 'Mr. Speaker' and 'Mr. President'
    (unnamed in the record) get one entry per session."""
    if re.fullmatch(r'(?i)mr\.? (speaker|president)', name):
        return f'{chamber}-presiding-officer-{slug(sname)}', {'name': f'{name} ({sname})', 'last_name': None, 'party': None,
                                                             'district': None, 'role': 'Rep' if chamber == 'H' else 'Sen'}
    m = re.fullmatch(r'(.*?)\s*\((\d+)(?:st|nd|rd|th)\)', name)
    last, district = (m[1].strip(), m[2]) if m else (name, None)
    return f'{chamber}-{slug(name)}', {'name': name, 'last_name': last, 'party': None, 'district': district,
                                       'role': 'Rep' if chamber == 'H' else 'Sen'}


# ---- run ----------------------------------------------------------------------------------------------------------

def run(last_year=None):
    last_year = last_year or date.today().year
    f = Fetcher(delay=1.0)
    rolls, people, skipped = [], {}, []
    for year in range(last_year, FROM_YEAR - 1, -1):
        for n in range(0, 10):
            folder = folder_name(year, n)
            list_url = f'{SITE}{folder}/pdf/all_measures/allmsrs.xml'
            try:
                sname, items = measures(f.get(list_url).decode('iso-8859-1'), list_url)
            except Exception as e:  # noqa: BLE001
                print(f'MS {folder}: measure list not read: {e}')
                if n > 0:
                    break  # extraordinary sessions are numbered in order
                continue
            sname = sname or default_session_name(year, n)
            hits = [m for m in items if CANNABIS.search(m[1])]
            print(f'MS {sname}: {len(items)} measures, {len(hits)} cannabis')
            for bill, title, hist_url, last_action in hits:
                try:
                    votes, _long = history_votes(f.get(hist_url).decode('iso-8859-1'), hist_url, year)
                except Exception as e:  # noqa: BLE001
                    print(f'MS {sname} {bill}: history failed: {e}')
                    continue
                for ch, pdf_url, motion, day, passage in votes:
                    try:
                        rc, problem = parse_vote(pdf_text(f.get(pdf_url)))
                    except Exception as e:  # noqa: BLE001
                        print(f'MS {sname} {bill}: vote file failed {pdf_url}: {e}')
                        continue
                    if not rc:
                        skipped.append({'url': pdf_url, 'reason': problem})
                        f.log.append({'url': pdf_url, 'tried_on': date.today().isoformat(), 'result': f'skipped: {problem}'})
                        continue
                    vs = []
                    for name, vote in rc['votes']:
                        key, p = person(ch, name, sname)
                        people.setdefault(key, p)
                        vs.append((key, vote))
                    rolls.append({'session_name': sname, 'year_start': year, 'year_end': year, 'bill': bill, 'title': title,
                                  'bill_link': hist_url, 'status': last_action, 'date': day, 'chamber': ch, 'committee': None,
                                  'motion': motion, 'source': pdf_url, 'seq': pdf_url.rsplit('/', 1)[-1], 'votes': vs,
                                  'tally': rc['tally'], 'passage': passage, 'result': rc['result']})
    if skipped:
        print(f'MS: {len(skipped)} roll calls skipped as unreadable: {skipped[:20]}')
    rec = build_record('MS', rolls, people, source={
        'name': 'Mississippi Legislature: bill status files',
        'url': SITE,
        'note': 'Each cannabis bill’s history file and the roll call files it links; every roll call links to the file it '
                'came from. The vote files list surnames only, with the district where two members share a surname, so '
                'party is not given and district only where printed. Amendment roll calls are not dated in the record. '
                'Committee votes are not recorded by member.'},
        rules={'vote_codes': 'Yeas → Yea, Nays → Nay, “Absent or those not voting” → Not voting (the record does not '
                             'separate the two), Present → Present. A file with any other section is skipped.',
               'passage': 'Roll calls attached to a bill action that passes, concurs, adopts a conference report, overrides '
                          'a veto or fails passage (“Passed As Amended”, “Conference Report Adopted”); amendment roll calls '
                          'and motions to reconsider are not passage votes.',
               'unreadable': 'A roll call whose names do not add up to the printed totals is skipped and logged.'},
        retrievals=f.log)
    return write('MS', rec)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--to-year', type=int, default=date.today().year)
    a = ap.parse_args(argv)
    return run(a.to_year)


if __name__ == '__main__':
    sys.exit(main())

"""Utah cannabis roll calls from the Utah Legislature's own website (le.utah.gov), which needs no account, key or terms.
Writes data/state-votes/UT.json through pipeline.votes_common. Owner direction, December 12-13, 2026: "Add votes for
all states". Run in GitHub Actions (.github/workflows/open-state-votes.yml): python -m pipeline.ut_votes

robots.txt (https://le.utah.gov/robots.txt, read December 21, 2026) sets "Crawl-delay: 10" for every user agent and
disallows /DynaBill/svotes.jsp (the per-vote pages), /av/floorArchive.jsp, /av/committeeArchive.jsp, /av/redirect.jsp,
/templates/, /includes/ and a few /lfa/ paths. votes_common.Fetcher reads it and waits 10 seconds between requests.
None of the disallowed pages is requested: the per-vote pages (svotes.jsp) are closed, so member names come from the
House and Senate Journals instead, which robots.txt leaves open.

Pages read:
- /asp/schedule/journal.asp: its session list (2017 General Session on: general, special and extraordinary sessions).
- /billlist.jsp?session=2024GS: every bill and resolution of a session with its official short title. A bill counts
  when that title names cannabis, marijuana, hemp, THC or the like (votes_common.CANNABIS). A few special-session
  lists print no titles; for those the bill's own page is read for its title.
- /~2024/bills/static/SB0233.html: the bill's page, with its title and its status table. Each floor action that was
  a roll call prints its date and the tally ("Senate/ passed 3rd reading ... 21 2 6": yeas, nays, absent or not
  voting). The tally links to svotes.jsp, which is not followed.
- /asp/schedule/journal.asp?session=2024GS: the session's daily House and Senate Journals, each with its date.
- /~2024/journal/s0037.txt (the text copy of the daily journal; the PDF, read with pdftotext -layout, where a day has
  no text copy): the journal prints each roll call in full ("1st Sub. S.B. 1002 passed on the following roll call:
  Yeas, 66; Nays, 0; Absent or not voting, 9." followed by the members voting in the affirmative, in the negative and
  absent or not voting).

A roll call is kept only when the journal of that chamber and day prints a roll call on the same bill with the same
yeas, nays and absent count as the bill's status table, and the members the journal names add up to every total the
journal prints. Anything else is skipped and logged (SKIPPED). Committee votes are not printed member by member in the
journals and are not included. Members are named as the journals print them (surname, with an initial where the
journal adds one); party is not printed there and is filled later from the Open States people dataset (secondary).
About 300-400 requests at one per 10 seconds (50-70 minutes): newest sessions are read first, and sessions left when
the time budget runs out are listed as not read."""
import html as _html
import re
import shutil
import subprocess
import sys
import time
from datetime import date, datetime

from pipeline import votes_common as vc

STATE = 'UT'
BASE = 'https://le.utah.gov'
JOURNAL_INDEX = BASE + '/asp/schedule/journal.asp'
JOURNALS = BASE + '/asp/schedule/journal.asp?session={s}'
BILL_LIST = BASE + '/billlist.jsp?session={s}'
ROBOTS = BASE + '/robots.txt'
BUDGET = 100 * 60  # seconds; the pull job stops at 120 minutes and the site asks for 10 seconds between requests
SKIPPED, NOT_READ = [], []

OPTION = re.compile(r'(?i)<Option value\s*=\s*"?(\d{4}[A-Z]{1,2}\d?)"?\s*>([^<]+)</Option>')
BILL_LI = re.compile(r'(?is)<A HREF="([^"]+/bills/static/([A-Z]+)(\d+)\.html)"\s+class="billlink">([^<]*)</A>\s*--\s*'
                     r'<B>([^<]*)</B>\s*(?:<I>\(([^)]*)\)</I>)?')
TITLE = re.compile(r'(?is)<h3 class="heading">(.*?)</h3>')
ROW = re.compile(r'(?is)<TR[^>]*>(.*?)</TR>')
CELL = re.compile(r'(?is)<TD[^>]*>(.*?)</TD>')
FLOOR = re.compile(r'^(House|Senate)/\s*(.*)$')
STATUS_TALLY = re.compile(r'^(\d+)\s+(\d+)\s+(\d+)$')
DAY_LINK = re.compile(r'(?is)<a href="(/~[^"]+/journal/([hs])(\d+)\.pdf)">\s*Day\s+(\d+)\s*\(<i>\s*\w+,\s*([A-Za-z]+ \d{1,2}, \d{4})'
                      r'\s*</i>\)[^<]*</a>\s*(?:<A HREF="(/~[^"]+/journal/[hs]\d+\.txt)")?')
YEAS = re.compile(r'^\s*Yeas,\s*\d+\s*;\s*Nays,\s*\d+')
TALLY_PART = re.compile(r'([A-Za-z][A-Za-z ]*?),\s*(\d+)')
TALLY_KEY = {'yeas': 'yea', 'nays': 'nay', 'absent or not voting': 'absent_or_not_voting', 'absent': 'absent',
             'excused': 'excused', 'not voting': 'not_voting'}
SECTION = re.compile(r'^\s*(Voting in the affirmative|Voting in the negative|Absent or not voting|Absent|Excused|Not voting)'
                     r'\s+(?:were|was)\s*:\s*(.*)$', re.I)
SECTION_VOTE = {'voting in the affirmative': ('Yea', 'yea'), 'voting in the negative': ('Nay', 'nay'),
                'absent or not voting': ('Not voting', 'absent_or_not_voting'), 'absent': ('Absent', 'absent'),
                'excused': ('Excused', 'excused'), 'not voting': ('Not voting', 'not_voting')}
CHAMBER_WORD = re.compile(r'^\s*(Representatives?|Senators?)\b\s*')
PAGE_HEAD = re.compile(r'^\f?\s*(Day \d+\s{2,}\S.*\d{4}\s+\d+|\d+\s{2,}(HOUSE|SENATE) JOURNAL\s{2,}Day \d+)\s*$')
SEPARATOR = re.compile(r'^\s*(\* \* \*|\*\*\*|~~~)\s*$')
BILL_REF = re.compile(r'\b([HS])\.\s?(B|J\.\s?R|C\.\s?R|R)\.\s*(\d+)\b')


def clean(fragment):
    t = _html.unescape(re.sub(r'<[^>]+>', ' ', fragment or '')).replace('\xa0', ' ')
    return re.sub(r'\s+', ' ', t).strip()


def norm(text):
    """Journal text with the PDF's typographic dashes and quotes made plain."""
    return (text or '').replace('\u2212', '-').replace('\u2013', '-').replace('\u2019', "'").replace('\r', '')


def decode(raw):
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        return raw.decode('cp1252', 'replace')


def pdf_text(raw):
    exe = shutil.which('pdftotext')
    if not exe:
        raise RuntimeError('pdftotext is not installed')
    return subprocess.run([exe, '-layout', '-enc', 'UTF-8', '-', '-'], input=raw, capture_output=True, check=True,
                          timeout=180).stdout.decode('utf-8', 'replace')


# ---- sessions and bills ------------------------------------------------------------------------------------------

def sessions(page, today=None):
    """[(key as the site writes it, session name, year)] from the journal page's session list, newest first."""
    year = (today or date.today()).year
    out, seen = [], set()
    for key, name in OPTION.findall(page):
        y = int(key[:4])
        if vc.FROM_YEAR <= y <= year and key.upper() not in seen:
            seen.add(key.upper())
            out.append((key, clean(name), y))
    return out


def bill_label(kind, number):
    """'SB', '233' -> 'S.B. 233' (as the site writes it)."""
    return '.'.join(kind) + '. ' + str(int(number))


def bill_list(page):
    """[{'url','kind','number','label','version','title','sponsor'}] from a session's bill list."""
    out, seen = [], set()
    for url, kind, num, label, title, sponsor in BILL_LI.findall(page):
        if url in seen:
            continue
        seen.add(url)
        lab = clean(label)
        version = clean(lab[len(bill_label(kind, num)):]) if lab.startswith(bill_label(kind, num)) else ''
        out.append({'url': _html.unescape(url), 'kind': kind, 'number': int(num), 'label': bill_label(kind, num),
                    'version': version or None, 'title': clean(title), 'sponsor': clean(sponsor) or None})
    return out


def page_title(page, label):
    m = TITLE.search(page)
    if not m:
        return ''
    t = clean(m[1])
    return clean(t[len(label):]) if t.startswith(label) else t


def status_rows(page):
    """Floor actions with a printed tally: [{'date','time','chamber','action','location','tally':(y, n, absent)}].
    Committee actions ("House Comm - ...") and voice votes are left out."""
    out = []
    for row in ROW.findall(page):
        cells = [clean(c) for c in CELL.findall(row)]
        if len(cells) != 4:
            continue
        when, action, location, vote = cells
        d = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})\s*(?:\(([^)]*)\))?', when)
        f, t = FLOOR.match(action), STATUS_TALLY.match(vote)
        if not d or not f or not t:
            continue
        out.append({'date': date(int(d[3]), int(d[1]), int(d[2])).isoformat(), 'time': d[4],
                    'chamber': 'H' if f[1] == 'House' else 'S', 'action': action, 'location': location,
                    'tally': tuple(int(x) for x in t.groups())})
    return out


def is_passage(action):
    a = action.lower()
    if 'refuse' in a:
        return False
    return bool(re.search(r'(passed|failed)[^/]*\b3rd reading|2nd & 3rd readings|\bconcurs?\b|override|final passage', a))


def result_of(action):
    a = action.lower()
    if re.search(r'\bfail|refuse', a):
        return False
    if re.search(r'\bpassed|\bconcurs?\b|\badopted\b', a):
        return True
    return None


# ---- journals ----------------------------------------------------------------------------------------------------

def journal_days(page):
    """{(chamber, 'YYYY-MM-DD'): {'day': n, 'pdf': url, 'txt': url or None}} from a session's journal page."""
    out = {}
    for pdf, ch, num, day, when, txt in DAY_LINK.findall(page):
        try:
            d = datetime.strptime(re.sub(r'\s+', ' ', when), '%B %d, %Y').date().isoformat()
        except ValueError:
            continue
        out[(ch.upper(), d)] = {'day': int(num), 'pdf': BASE + pdf, 'txt': BASE + txt if txt else None}
    return out


def journal_date_ok(text, when):
    """True when the journal text names that date near its top (the text copy prints "February 16, 2024"; the PDF's
    page headers print "Day 32   Friday, February 16, 2024")."""
    d = date.fromisoformat(when)
    words = f'{d:%B} {d.day}, {d.year}'
    return words in re.sub(r'\s+', ' ', text[:4000])


def names_in(lines, kind):
    if kind == 'txt':
        joined = ' '.join(lines)
        parts = joined.split('\t')
    else:
        parts = []
        for ln in lines:
            for chunk in re.split(r'\t|\s{2,}', ln.strip()):
                # pdftotext can run two columns together with one space ("Christofferson K. Clancy T.")
                pieces = re.findall(r"\S.*?\s[A-Z]\.(?=\s|$)", chunk)
                if len(pieces) > 1 and ''.join(p.strip() for p in pieces).replace(' ', '') == chunk.replace(' ', ''):
                    parts.extend(pieces)
                else:
                    parts.append(chunk)
    return [n for n in (re.sub(r'\s+', ' ', p).strip() for p in parts) if n]


def is_name_line(line):
    t = line.strip()
    if not t or YEAS.match(t) or SEPARATOR.match(t) or re.search(r'[\d:]', t):
        return False
    words = t.split()
    if any(w[0].islower() for w in words):
        return False
    letters = re.sub(r'[^A-Za-z]', '', t)
    if len(letters) > 3 and letters.isupper():  # a heading such as "THIRD READING CALENDAR"
        return False
    return True


NOT_A_BILL_VOTE = re.compile(r'(?i)\bconsent|\bconfirm|\bappoint|\bnominat')


def last_bill(text):
    """The last bill named before a roll call, or None when the words after it show the vote is on something else
    (the Senate's votes to consent to appointments follow the morning's bill introductions)."""
    refs = list(BILL_REF.finditer(text))
    if not refs:
        return None
    m = refs[-1]
    if NOT_A_BILL_VOTE.search(text[m.end():]):
        return None
    return m.groups()


def journal_rolls(text, kind):
    """Every roll call a daily journal prints: [{'bill': ('SB', 233) or None, 'bill_near': bool, 'tally': {...},
    'sections': {vote: [names]}, 'counts': {tally key: names counted}, 'line': n}]."""
    lines = norm(text).split('\n')
    out, last_end, mark = [], 0, 0
    i = 0
    while i < len(lines):
        ln = lines[i]
        if SEPARATOR.match(ln) or ln.strip().startswith('[... trimmed'):
            mark = i
        if not YEAS.match(ln):
            i += 1
            continue
        tally = {}
        for label, n in TALLY_PART.findall(ln):
            key = TALLY_KEY.get(label.strip().lower())
            if key:
                tally[key] = tally.get(key, 0) + int(n)
        near = ' '.join(lines[max(last_end, mark):i])
        far = ' '.join(lines[max(0, i - 400):i])
        ref, bill_near = last_bill(near), True
        if ref is None:
            ref, bill_near = last_bill(far), False
        bill = (ref[0] + re.sub(r'[.\s]', '', ref[1]), int(ref[2])) if ref else None
        sections, cur, buf, j = {}, None, [], i + 1
        order = []

        def close():
            if cur is not None:
                sections.setdefault(cur, []).extend(names_in(buf, kind))

        while j < len(lines):
            s = lines[j]
            if YEAS.match(s) or SEPARATOR.match(s):
                break
            m = SECTION.match(s)
            if m:
                close()
                cur, buf = m[1].lower(), []
                order.append(cur)
                rest = CHAMBER_WORD.sub('', m[2])
                if rest.strip():
                    buf.append(rest)
                j += 1
                continue
            if PAGE_HEAD.match(s) or not s.strip():
                j += 1
                continue
            if cur is not None and re.match(r'^\s*(Representatives?|Senators?)\s*$', s):
                j += 1
                continue
            if cur is not None and is_name_line(s):
                buf.append(s)
                j += 1
                continue
            break
        close()
        counts = {}
        for sec, names in sections.items():
            key = SECTION_VOTE[sec][1]
            counts[key] = counts.get(key, 0) + len(names)
        out.append({'bill': bill, 'bill_near': bill_near and bill is not None, 'tally': tally, 'sections': sections, 'counts': counts,
                    'line': i})
        last_end = j
        i = j
    return out


def roll_ok(roll):
    """The members named add up to every total the journal prints, and no name is printed twice."""
    t, c = roll['tally'], roll['counts']
    if not t or 'yea' not in t or 'nay' not in t:
        return False, f'tally not read ({t})'
    for key, n in t.items():
        if c.get(key, 0) != n:
            return False, f'members named {c} do not add up to the printed tally {t}'
    if any(k not in t and v for k, v in c.items()):
        return False, f'members named {c} do not add up to the printed tally {t}'
    names = [n for v in roll['sections'].values() for n in v]
    if len(set(names)) != len(names):
        return False, 'a name is printed twice, so the members cannot be told apart'
    return True, ''


def status_key(t):
    return (t.get('yea', 0), t.get('nay', 0), sum(v for k, v in t.items() if k not in ('yea', 'nay')))


def match(rows, rolls):
    """Pairs each status row (one bill, one chamber, one day) with the journal roll call on that bill with the same
    printed tally. When several share a tally, they are paired in the order both print them, and only when the counts
    are equal. Returns [(row, roll or None, reason)]."""
    out, groups = [], {}
    for r in rows:
        groups.setdefault(r['tally'], []).append(r)
    for tally, rs in groups.items():
        cands = [x for x in rolls if status_key(x['tally']) == tally]
        near = [x for x in cands if x['bill_near']]
        if len(cands) != len(rs) and len(near) == len(rs):
            cands = near
        if len(cands) == len(rs):
            out += [(r, x, '') for r, x in zip(rs, cands)]
        elif not cands:
            out += [(r, None, 'no roll call on this bill with this tally in the journal for that day') for r in rs]
        else:
            out += [(r, None, f'{len(cands)} roll calls on this bill with this tally that day for {len(rs)} actions; '
                              'not paired') for r in rs]
    return out


# ---- run ---------------------------------------------------------------------------------------------------------

def roll_record(sess, bill, row, roll, source, people):
    key, sname, year = sess
    ch = row['chamber']
    votes = []
    for sec, names in roll['sections'].items():
        vote = SECTION_VOTE[sec][0]
        for name in names:
            pk = f'{ch}{year}-{vc.slug(name)}'
            people.setdefault(pk, {'name': name, 'last_name': re.sub(r'\s+[A-Z]\.?$', '', name), 'party': None,
                                   'district': None, 'role': 'Rep' if ch == 'H' else 'Sen'})
            votes.append((pk, vote))
    return {'session_name': sname, 'year_start': year, 'year_end': year, 'bill': bill['label'], 'title': bill['title'],
            'bill_link': bill['url'], 'status': bill.get('status'), 'date': row['date'], 'chamber': ch,
            'committee': None, 'motion': row['action'], 'source': source, 'votes': votes,
            'passage': is_passage(row['action']), 'passed': result_of(row['action']), 'tally': roll['tally'],
            'seq': row.get('time') or ''}


class Journals:
    """Reads and caches each session's journal list and each daily journal."""

    def __init__(self, fetcher):
        self.f, self.lists, self.days, self.failed = fetcher, {}, {}, set()

    def listing(self, key):
        if key not in self.lists:
            try:
                self.lists[key] = journal_days(self.f.text(JOURNALS.format(s=key)))
            except Exception as e:  # noqa: BLE001
                print(f'UT {key}: journal list not read ({e})')
                self.lists[key] = None
        return self.lists[key]

    def day(self, key, ch, when):
        """(text, kind, url) of the chamber's journal for that day, or (None, None, reason)."""
        if (key, ch, when) in self.days:
            return self.days[(key, ch, when)]
        days = self.listing(key)
        tries = []
        if days is None:
            res = (None, None, 'journal list not read')
        else:
            e = days.get((ch, when))
            if e:
                tries = [(u, k) for u, k in ((e['txt'], 'txt'), (e['pdf'], 'pdf')) if u]
                if not e['txt']:
                    tries.insert(0, (e['pdf'][:-4] + '.txt', 'txt'))
            else:  # the list lacks this chamber's journal for the day: try the same day number as the other chamber's
                other = days.get(('S' if ch == 'H' else 'H', when))
                if other:
                    stem = other['pdf'][:-4].rsplit('/', 1)
                    stem = stem[0] + '/' + ch.lower() + stem[1][1:]
                    tries = [(stem + '.txt', 'txt'), (stem + '.pdf', 'pdf')]
            res = (None, None, 'no journal for that chamber and day on the site')
            for url, kind in tries:
                if url in self.failed:
                    continue
                try:
                    raw = self.f.get(url)
                    text = decode(raw) if kind == 'txt' else pdf_text(raw)
                except Exception as e:  # noqa: BLE001
                    self.failed.add(url)
                    gone = getattr(e, 'code', None) in (404, 410)
                    res = (None, None, f'{url} is not on the site ({e})' if gone else f'journal not read ({e})')
                    continue
                if not journal_date_ok(text, when):
                    res = (None, None, f'{url} does not print {when}')
                    continue
                res = (text, kind, url)
                break
        self.days[(key, ch, when)] = res
        return res


def run(today=None):
    f = vc.Fetcher(delay=1.0, timeout=120)
    t0 = time.monotonic()
    rolls, people, failed_bills = [], {}, set()
    journals = Journals(f)
    for sess in sessions(f.text(JOURNAL_INDEX), today):
        key, sname, year = sess
        if time.monotonic() - t0 > BUDGET:
            NOT_READ.append(sname)
            continue
        try:
            listed = bill_list(f.text(BILL_LIST.format(s=key)))
        except Exception as e:  # noqa: BLE001
            print(f'UT {key}: bill list not read ({e})')
            NOT_READ.append(f'{sname} (bill list not read)')
            continue
        picked, pages = [], {}
        for b in listed:
            if not b['title']:  # a few special-session lists print no titles: the bill's own page has it
                try:
                    pages[b['url']] = f.text(b['url'])
                    b['title'] = page_title(pages[b['url']], b['label'])
                except Exception as e:  # noqa: BLE001
                    SKIPPED.append(f'{sname} {b["label"]}: bill page not read for its title ({e})')
                    continue
            if vc.CANNABIS.search(b['title']):
                picked.append(b)
        got = 0
        for b in picked:
            if time.monotonic() - t0 > BUDGET + 10 * 60:
                NOT_READ.append(f'{sname} ({b["label"]} and later bills)')
                break
            bid = f'{STATE}|{sname}|{b["label"]}'
            try:
                page = pages.get(b['url']) or f.text(b['url'])
            except Exception as e:  # noqa: BLE001
                SKIPPED.append(f'{sname} {b["label"]}: bill page not read ({e})')
                if getattr(e, 'code', None) not in (404, 410):
                    failed_bills.add(bid)  # unreachable today: keep last run's roll calls for it
                continue
            b['title'] = page_title(page, b['label']) or b['title']
            m = re.search(r'(?is)<B>Last Action:\s*</B>(.*?)</li>', page)
            b['status'] = clean(m[1]) if m else None
            rows = status_rows(page)
            by_day = {}
            for r in rows:
                by_day.setdefault((r['chamber'], r['date']), []).append(r)
            for (ch, when), rs in sorted(by_day.items(), key=lambda kv: kv[0][1]):
                text, kind, src = journals.day(key, ch, when)
                where = f'{sname} {b["label"]} {when} ({ch})'
                if text is None:
                    SKIPPED.append(f'{where}: {src}')
                    if src and src.startswith('journal not read'):
                        failed_bills.add(bid)
                    continue
                mine = [x for x in journal_rolls(text, kind) if x['bill'] == (b['kind'], b['number'])]
                for row, roll, why in match(rs, mine):
                    if roll is None:
                        SKIPPED.append(f'{where} "{row["action"]}" {row["tally"]}: {why}')
                        continue
                    ok, why = roll_ok(roll)
                    if not ok:
                        SKIPPED.append(f'{where} "{row["action"]}" {row["tally"]}: {why}')
                        continue
                    rolls.append(roll_record(sess, b, row, roll, src, people))
                    got += 1
        print(f'UT {key} ({sname}): {len(listed)} bills listed, {len(picked)} cannabis bills, {got} floor roll calls')
    for s in SKIPPED:
        print('UT skipped:', s)
    for s in NOT_READ:
        print('UT not read (time budget):', s)
    rec = vc.carry_forward(STATE, record(rolls, people, f.log), failed_bills=failed_bills)
    return vc.write(STATE, rec)


def record(rolls, people, log=None):
    return vc.build_record(
        STATE, rolls, people,
        {'name': 'Utah State Legislature: bill lists, bill status pages and the daily House and Senate Journals',
         'url': BASE + '/', 'publisher': 'Utah State Legislature',
         'note': 'Each bill’s status page on le.utah.gov prints the date and tally of every floor roll call; the House '
                 'or Senate Journal of that day prints how each member voted. Members are named as the journals print '
                 'them. Party is not printed there; where shown it comes from the Open States people dataset '
                 '(secondary). The per-vote pages (/DynaBill/svotes.jsp) are not read because the site’s robots.txt '
                 'disallows them.',
         'retrieved_on': date.today().isoformat(), 'robots': ROBOTS},
        {'bill_match': 'Official short title on the session’s bill list names cannabis, marijuana, hemp, THC or the like',
         'chambers': 'House and Senate floor votes (committee votes are not printed member by member and are not included)',
         'match': 'A roll call is kept only when the journal of that chamber and day prints a roll call on the same bill '
                  'with the same yeas, nays and absent count as the bill’s status table, and the members named add up '
                  'to every total the journal prints.',
         'passage': 'Third reading, second-and-third reading under suspension, concurrence and veto override votes; '
                    'second readings, substitutions and amendments are not passage votes.',
         'vote_codes': 'Voting in the affirmative -> Yea, Voting in the negative -> Nay, Absent or not voting -> '
                       'Not voting, Absent -> Absent (the journals’ own headings).',
         'skipped': SKIPPED, 'sessions_not_read': NOT_READ},
        log)


if __name__ == '__main__':
    sys.exit(run())

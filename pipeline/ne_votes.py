"""Nebraska cannabis roll calls from the Nebraska Legislature's own site (nebraskalegislature.gov), with no key. Writes
data/state-votes/NE.json through pipeline.votes_common. Owner direction, December 12, 2026. Run in GitHub Actions.

Nebraska has a one-house, officially nonpartisan Legislature, so every roll call is chamber 'L' and no party is
recorded for anyone. The site's pages used (robots.txt allows them; it asks for 3 seconds between requests):
- Introduced legislation for each day (/calendar/legislation.php?day=YYYY-MM-DD): every bill and resolution
  introduced that day with its one-line title and its bill page. Bills may be introduced only in the first ten days of
  a session, so the puller reads the January weekdays of each year until the page says Day 10, plus the days of the
  known special sessions.
- Each cannabis bill's page (/bills/view_bill.php?DocumentID=N), whose history links every recorded vote.
- Each recorded vote (/bills/view_votes.php?KeyID=N): stage, date, motion or amendment, totals and every senator's
  vote. Votes list senators by surname (with an initial when two share one), so people are keyed by that printed name;
  districts are not on these pages and are left blank.
/bills/search_by_date.php and /bills/search_by_introducer.php are disallowed by robots.txt and are not used."""
import argparse
import re
import sys
import time
from datetime import date, timedelta
from html import unescape
from urllib.parse import urljoin

from pipeline import votes_common as vc

BASE = 'https://nebraskalegislature.gov'
DAY_PAGE = BASE + '/calendar/legislation.php?day={}'
SPECIAL_DAYS = ((date(2024, 7, 25), date(2024, 8, 2)),)  # the 108th Legislature's First Special Session began July 25, 2024
VOTE = {'yes': 'Yea', 'no': 'Nay', 'present not voting': 'Present', 'absent not voting': 'Absent',
        'excused not voting': 'Excused'}
NOT_PASSAGE = re.compile(r'\b(AM|FA|MO)\s*\d|amend|bracket|reconsider|return|postpone|\bIPP\b|cloture|recommit|refer', re.I)
SESSION = re.compile(r'(\d+)(?:st|nd|rd|th)\s+Legislature,\s*(\d+)(?:st|nd|rd|th)\s+(Regular|Special)\s+Session(?:\s*-\s*Day\s+(\d+))?', re.I)


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def legislature_years(n):
    """The 105th Legislature sat in 2017 and 2018; each one is two years."""
    start = 2017 + 2 * (n - 105)
    return start, start + 1


def session_of(heading, year):
    """('109th Legislature (2025-2026)', 2025, 2026) for a regular session; specials keep their own name."""
    m = SESSION.search(heading or '')
    if not m:
        return None
    n = int(m[1])
    y0, y1 = legislature_years(n)
    if m[3].lower() == 'special':
        return f'{ordinal(n)} Legislature, {ordinal(int(m[2]))} Special Session ({year})', year, year
    return f'{ordinal(n)} Legislature ({y0}-{y1})', y0, y1


def parse_day_page(html, page_url):
    """Heading ('108th Legislature, 1st Regular Session - Day 10') and rows (bill, title, bill page)."""
    text = vc.strip_tags(html)
    m = SESSION.search(text)
    heading = m[0] if m else None
    day = int(m[4]) if m and m[4] else None
    rows = []
    for tr in re.findall(r'(?is)<tr[^>]*>(.*?)</tr>', html):
        link = re.search(r'''href=["']([^"']*view_bill\.php\?DocumentID=(\d+))["'][^>]*>\s*([^<]+?)\s*</a>''', tr)
        cells = re.findall(r'(?is)<td[^>]*>(.*?)</td>', tr)
        if not link or len(cells) < 2:
            continue
        title = re.sub(r'\s+', ' ', vc.strip_tags(cells[-1])).strip()
        rows.append({'bill': re.sub(r'\s+', '', unescape(link[3])).upper(), 'title': title,
                     'url': urljoin(page_url, unescape(link[1])), 'doc_id': link[2]})
    return heading, day, rows


def parse_bill_page(html, page_url):
    """Title from the page heading and the recorded votes linked from the history table."""
    head = re.search(r'<h2>\s*([A-Z]+\d+[A-Z]*)\s*-\s*(.*?)\s*</h2>', html, re.S)
    votes = []
    for tr in re.findall(r'(?is)<tr[^>]*>(.*?)</tr>', html):
        link = re.search(r'''href=["']([^"']*view_votes\.php\?KeyID=(\d+)[^"']*)["']''', tr)
        if not link:
            continue
        cells = [re.sub(r'\s+', ' ', vc.strip_tags(c)).strip() for c in re.findall(r'(?is)<td[^>]*>(.*?)</td>', tr)]
        votes.append({'url': urljoin(page_url, unescape(link[1]).split('&')[0]), 'key': link[2],
                      'date': cells[0] if cells else None, 'action': cells[1] if len(cells) > 1 else None})
    seen, out = set(), []
    for v in votes:
        if v['key'] not in seen:
            seen.add(v['key'])
            out.append(v)
    return (head[1] if head else None), (re.sub(r'\s+', ' ', unescape(head[2])).strip() if head else None), out


def _field(html, label):
    m = re.search(rf'<b>\s*{label}:?\s*</b>\s*</span>\s*<span[^>]*>\s*(.*?)\s*</span>', html, re.S)
    return re.sub(r'\s+', ' ', unescape(vc.strip_tags(m[1]))).strip() if m else ''


def parse_vote_page(html):
    """A recorded-vote page: bill, title, stage, date, motion, printed totals and member votes (by vote view)."""
    out = {'bill': None, 'title': None, 'stage': _field(html, 'Stage'), 'motion': _field(html, 'Motion/Amendment'),
           'date': None, 'tally': {}, 'votes': []}
    head = re.search(r'card-header leg-header">\s*([A-Z]+\d+[A-Z]*)\s*-\s*(.*?)\s*</div>', html, re.S)
    if head:
        out['bill'], out['title'] = head[1], re.sub(r'\s+', ' ', unescape(head[2])).strip()
    d = _field(html, 'Date of Vote')
    try:
        from datetime import datetime
        out['date'] = datetime.strptime(d, '%B %d, %Y').date().isoformat()
    except ValueError:
        out['date'] = d or None
    for label, n in re.findall(r'<b>\s*(Yes|No|Present Not Voting|Absent Not Voting|Excused Not Voting):\s*</b>\s*(\d+)', html):
        out['tally'][label.lower()] = int(n)
    start = html.find('by_vote_viewport')
    end = html.find('alpha_viewport', start)
    block = html[start:end if end > 0 else None] if start >= 0 else ''
    parts = re.split(r'card-header leg-header">\s*([A-Za-z ]+?)\s*:\s*(\d+)\s*</div>', block)
    for i in range(1, len(parts) - 2, 3):
        vote = VOTE.get(parts[i].strip().lower())
        if not vote:
            continue
        for name in re.findall(r'<div class="col py-1[^"]*">\s*([^<]*?)\s*</div>', parts[i + 2]):
            name = unescape(name).strip()
            if name:
                out['votes'].append((name, vote))
    return out


def is_passage(stage, motion):
    if re.search(r'overrid', motion or '', re.I):
        return True
    return bool(re.search(r'final reading', stage or '', re.I)) and not NOT_PASSAGE.search(motion or '')


def person_key(name):
    return 'L-' + vc.slug(name)


def days_to_read(year, today):
    d = date(year, 1, 2)
    while d <= min(date(year, 1, 31), today):
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--budget-minutes', type=float, default=40)
    ap.add_argument('--to-year', type=int, default=date.today().year)
    a = ap.parse_args(argv)
    f = vc.Fetcher(delay=3.0)
    deadline = time.time() + a.budget_minutes * 60
    notes, bills = [], {}

    def late(what):
        if time.time() > deadline:
            notes.append({'skipped': what, 'reason': 'time budget used up'})
            return True
        return False

    def read_day(d):
        url = DAY_PAGE.format(d.isoformat())
        try:
            heading, day, rows = parse_day_page(f.text(url), url)
        except Exception as e:  # noqa: BLE001
            print(f'NE {d}: failed: {e}')
            return None
        sess = session_of(heading, d.year)
        for r in rows:
            if sess and vc.CANNABIS.search(r['title']):
                bills.setdefault(r['url'], {**r, 'session': sess})
        return day

    today = date.today()
    for year in range(a.to_year, vc.FROM_YEAR - 1, -1):  # newest first
        for d in days_to_read(year, today):
            if late(DAY_PAGE.format(d)):
                break
            day = read_day(d)
            if day and day >= 10:
                break
    for first, last in SPECIAL_DAYS:
        d = first
        while d <= last and d.year <= a.to_year and not late(DAY_PAGE.format(d)):
            if d.weekday() < 5:
                read_day(d)
            d += timedelta(days=1)
    print(f'NE: {len(bills)} cannabis bills by title')

    rolls, people = [], {}
    for b in bills.values():
        if late(b['url']):
            break
        try:
            _, title, links = parse_bill_page(f.text(b['url']), b['url'])
        except Exception as e:  # noqa: BLE001
            print(f"NE {b['bill']}: bill page failed: {e}")
            continue
        sname, y0, y1 = b['session']
        for link in links:
            if late(link['url']):
                break
            try:
                v = parse_vote_page(f.text(link['url']))
            except Exception as e:  # noqa: BLE001
                print(f"NE {b['bill']}: vote page failed: {e}")
                continue
            if not v['votes']:
                continue
            motion = ' - '.join(p for p in (v['stage'], v['motion']) if p)
            votes = []
            for name, vote in v['votes']:
                key = person_key(name)
                people.setdefault(key, {'name': name, 'last_name': name.split(',')[0].strip(), 'party': None,
                                        'district': None, 'role': 'Sen'})
                votes.append((key, vote))
            rolls.append({'session_name': sname, 'year_start': y0, 'year_end': y1, 'bill': b['bill'],
                          'title': title or b['title'], 'bill_link': b['url'], 'date': v['date'], 'chamber': 'L',
                          'committee': None, 'motion': motion, 'source': link['url'], 'votes': votes, 'seq': link['key'],
                          'passage': is_passage(v['stage'], v['motion']), 'tally': v['tally']})
    source = {'name': 'Nebraska Legislature (nebraskalegislature.gov)', 'url': BASE + '/',
              'note': 'Recorded votes from the Legislature’s own vote pages, found through each day’s introduced-'
                      'legislation list and each bill’s history. Nebraska’s Legislature is one house and officially '
                      'nonpartisan, so no party is recorded; vote pages list senators by surname only, and districts are left blank.'}
    rules = {'vote_codes': 'Yes = Yea, No = Nay, Present Not Voting = Present, Absent Not Voting = Absent, '
                           'Excused Not Voting = Excused.',
             'passage': 'Final Reading votes on the bill itself (not amendments or motions) and veto override motions; '
                        'General File and Select File votes advance a bill and are not passage votes.',
             'chamber': 'L: the one-house Legislature.'}
    rec = vc.build_record('NE', rolls, people, source, rules, f.log + notes)
    return vc.write('NE', rec)


if __name__ == '__main__':
    sys.exit(main())

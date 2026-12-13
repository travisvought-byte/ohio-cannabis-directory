"""Rhode Island cannabis roll calls from the General Assembly's own floor-vote site votes.rilegislature.gov, with no
key. Writes data/state-votes/RI.json through pipeline.votes_common.build_record, so vote_pages.py builds the page.
Owner direction, December 12, 2026. Run in GitHub Actions: python -m pipeline.ri_votes

Pages read (no robots.txt rules are published for this host; the Fetcher waits a second between requests):
- A chamber's session days for a year: https://votes.rilegislature.gov/Votes/<Senate|House>/<year>
- One session day, with every floor roll call of that day as a card: calendar item, bill number (2022-S 2430 SUB A),
  the bill's caption (RELATING TO FOOD AND DRUGS -- THE RHODE ISLAND CANNABIS ACT), the motion (Passage, Passage as
  Amended, Approval of Amendment ...), the printed totals and a link to the vote report:
  https://votes.rilegislature.gov/Votes/<Senate|House>/Session/<YYYYMMDD>
- One vote report with each member's vote as a code and surname ("Y Acosta", "NV Coyne"):
  https://votes.rilegislature.gov/Votes/<Senate|House>/Report/<n>
The bill's page is its text on webserver.rilegislature.gov (BillText<yy>/<Senate|House>Text<yy>/<S|H><number>.pdf).

A roll call counts when its caption names cannabis, marijuana, hemp or THC (the pattern shared by every puller).
Reports name members by surname only, with no party or district, and the presiding officer as "Mr. President" or
"Madam Speaker"; party and district are left blank. The site's reports say they are not the official record, which is
the Journal of each chamber. Only floor votes are published here; committee votes are not listed by member.

Reading every session day takes many requests, so the run keeps what earlier runs read: roll calls already in
data/state-votes/RI.json are reused by their report address, and a chamber-year whose every day page was read after the
year ended is marked complete in the file and not read again."""
import argparse
import json
import re
import sys
import time
from datetime import date
from html import unescape

from pipeline import votes_common as vc

BASE = 'https://votes.rilegislature.gov'
YEAR_PAGE = BASE + '/Votes/{chamber}/{year}'
CHAMBERS = {'S': 'Senate', 'H': 'House'}
FIRST_YEAR = 2017
VOTE_CODES = {'Y': 'Yea', 'N': 'Nay', 'NV': 'Not voting', 'R': 'Abstain', 'REC': 'Abstain'}
PRESIDING = re.compile(r'^(mr\.?|madam|madame)\s+(president|speaker)$', re.I)
PASSAGE = re.compile(r'\bpassage\b|\bconcurrence\b|override', re.I)
NOT_PASSAGE = re.compile(r'\bamendment\b|reconsider|\btable\b|recommit|postpone|\bnot\b', re.I)


def bill_link(year, ch, number):
    yy = f'{year % 100:02d}'
    return f'https://webserver.rilegislature.gov/BillText/BillText{yy}/{CHAMBERS[ch]}Text{yy}/{ch}{number}.pdf'


def text_of(html):
    return re.sub(r'\s+', ' ', unescape(re.sub(r'<[^>]+>', ' ', html or '')).replace('\xa0', ' ')).strip()


def lines_of(html):
    return [t for t in (text_of(part) for part in re.split(r'<br\s*/?>', html or '', flags=re.I)) if t]


def day_links(html, chamber):
    """Session days on a chamber's year page, as (YYYYMMDD, absolute URL), in date order."""
    days = set(re.findall(r'href="(?:https://votes\.rilegislature\.gov)?/Votes/' + CHAMBERS[chamber] + r'/Session/(\d{8})"', html))
    return [(d, f'{BASE}/Votes/{CHAMBERS[chamber]}/Session/{d}') for d in sorted(days)]


def split_caption(lines):
    """Caption lines are capitals (the bill's title); the motion lines that follow are in mixed case."""
    title, motion = [], []
    for ln in lines:
        (motion if re.search(r'[a-z]', ln) else title).append(ln)
    return ' '.join(title).strip(), ' / '.join(motion).strip()


def parse_day(html):
    """Roll-call cards on a session day: item, bill, version, caption, motion, committee, report URL and printed totals."""
    out = []
    for card in re.split(r'<div[^>]*class="card text-center', html)[1:]:
        head = re.search(r'class="card-header[^"]*"[^>]*>(.*?)</div>', card, re.S)
        report = re.search(r'href="(?:https://votes\.rilegislature\.gov)?(/Votes/(?:Senate|House)/Report/(\d+))"', card)
        if not head or not report:
            continue
        titles = re.findall(r'class="card-title"[^>]*>(.*?)</div>', card, re.S)
        header = text_of(head[1])
        bill = re.search(r'(\d{4})-([HS])\s*(\d+)\s*(.*)$', header)
        if not bill:  # resolutions are headed like "SEN GALLO S-2983", with no year
            r = re.search(r'\b([HS])-(\d{3,5})\b', header)
            bill = (None, None, r[1], r[2], '') if r else None
        title, motion = split_caption(lines_of(titles[0])) if titles else ('', '')
        extra = lines_of(titles[1]) if len(titles) > 1 else []
        committee = next((ln for ln in extra if 'committee on' in ln.lower()), None)
        sponsor = next((re.sub(r'^Sponsor:\s*', '', ln) for ln in extra if ln.lower().startswith('sponsor')), None)
        tally = {k.lower().replace(' ', '_'): int(v) for k, v in re.findall(r'(YEAS|NAYS|NOT VOTING|RECUSED)\s*-\s*(\d+)', text_of(card))}
        out.append({'header': header, 'bill_year': int(bill[1]) if bill and bill[1] else None, 'chamber_of_bill': bill[2] if bill else None,
                    'number': bill[3] if bill else None, 'version': (bill[4].strip() or None) if bill else None,
                    'title': title, 'motion': motion, 'committee_of_reference': committee, 'sponsor': sponsor,
                    'report_url': BASE + report[1], 'report_no': int(report[2]), 'tally': tally})
    return out


def parse_report(html):
    """Sequence number, time and (code, printed name) for every member on a vote report."""
    seq = re.search(r'SEQUENCE NO\.\s*(\d+)', html)
    when = re.search(r'(\d{1,2}:\d{2}:\d{2}\s*[AP]M)', html)
    votes = [(code.strip(), text_of(name)) for code, name in
             re.findall(r'<span style="width:\s*40px;\s*display:\s*inline-block;">\s*([A-Za-z]{1,3})\s*</span>\s*<span>(.*?)</span>', html, re.S)]
    return {'sequence': int(seq[1]) if seq else None, 'time': when[1] if when else None, 'votes': votes}


def passage_of(motion):
    m = motion or ''
    return bool(PASSAGE.search(m)) and not NOT_PASSAGE.search(m)


def person_key(ch, name, year):
    """Chamber + surname as printed. The presiding officer is printed by title, so that key is kept per year."""
    if PRESIDING.match(name):
        return f'{ch}-{vc.slug(name)}-{year}'
    return f'{ch}-{vc.slug(name)}'


def roll_from(ch, day, card, report, unknown):
    year = int(day[:4])
    votes, people = [], {}
    for code, name in report['votes']:
        vote = VOTE_CODES.get(code.upper())
        if not vote:
            unknown.append({'report': card['report_url'], 'code': code, 'name': name})
            continue
        key = person_key(ch, name, year)
        votes.append((key, vote))
        presiding = bool(PRESIDING.match(name))
        people[key] = {'name': name, 'last_name': None if presiding else name, 'party': None, 'district': None,
                       'role': vc.CHAMBER_ROLE[ch], 'printed_name': name,
                       'note': f'presiding officer in {year}; the report prints the title, not the name' if presiding else None}
    session_year = card['bill_year'] or year
    rc = {'session_name': f'{session_year} January Session', 'year_start': session_year, 'year_end': session_year,
          'bill': f"{card['chamber_of_bill']} {card['number']}", 'title': card['title'],
          'bill_link': bill_link(session_year, card['chamber_of_bill'], card['number']), 'status': None,
          'date': f'{day[:4]}-{day[4:6]}-{day[6:]}', 'chamber': ch, 'committee': None,
          'motion': card['motion'] + (f" ({card['version']})" if card['version'] else ''), 'source': card['report_url'],
          'votes': votes, 'passage': passage_of(card['motion']), 'tally': card['tally'] or None,
          'seq': report.get('sequence') or card['report_no']}
    return rc, people


def previous(path):
    """Roll calls and people of an earlier run, rebuilt into build_record's input; and the chamber-years marked complete."""
    try:
        rec = json.loads(path.read_text(encoding='utf-8'))
    except Exception:  # noqa: BLE001  (first run)
        return {}, {}, {}
    pre = f"{rec.get('state', 'RI')}-"
    bills = {b['bill_id']: b for b in rec.get('bills', [])}
    years = {s['session_name']: (s.get('year_start'), s.get('year_end')) for s in rec.get('sessions', [])}
    rolls = {}
    for r in rec.get('roll_calls', []):
        b = bills.get(r['bill_id'], {})
        ys, ye = years.get(r['session_name'], (None, None))
        motion = r.get('desc', '').split(': ', 1)[-1]
        rolls[r['source_file']] = {
            'session_name': r['session_name'], 'year_start': ys, 'year_end': ye, 'bill': r['bill_number'], 'title': b.get('title'),
            'bill_link': b.get('state_link'), 'status': b.get('status'), 'date': r['date'], 'chamber': r['chamber'],
            'committee': None, 'motion': motion, 'source': r['source_file'], 'passage': r.get('is_passage', False),
            'passed': r.get('passed'), 'result': r.get('vote_result'), 'tally': r.get('printed_tally'),
            'seq': r['roll_call_id'].rsplit('|', 1)[-1],
            'votes': [(v['people_id'][len(pre):], v['vote_text']) for v in r.get('votes', [])]}
    people = {pid[len(pre):]: {k: v for k, v in p.items() if k not in ('people_id', 'source_session')}
              for pid, p in rec.get('people', {}).items()}
    return rolls, people, rec.get('complete', {})


def run(minutes, first_year=FIRST_YEAR, old=None):
    old_rolls, old_people, complete = old if old is not None else previous(vc.OUT / 'RI.json')
    complete = {ch: set(complete.get(ch, [])) for ch in CHAMBERS}
    f = vc.Fetcher(delay=1.0)
    deadline = time.time() + minutes * 60
    today = date.today()
    rolls, people, unknown, summary = {}, {}, [], []
    for url, rc in old_rolls.items():  # chamber-years already complete are not read again
        if rc['chamber'] in CHAMBERS and int(rc['date'][:4]) in complete[rc['chamber']]:
            rolls[url] = rc
    stopped = False
    for year in range(today.year, first_year - 1, -1):
        for ch, chamber in CHAMBERS.items():
            if year in complete[ch]:
                continue
            if time.time() > deadline:
                stopped = True
                break
            year_url = YEAR_PAGE.format(chamber=chamber, year=year)
            try:
                days = day_links(f.text(year_url), ch)
            except Exception as e:  # noqa: BLE001
                print(f'RI {chamber} {year}: session days not read ({e})')
                continue
            read, failed = 0, 0
            for day, day_url in days:
                if time.time() > deadline:
                    stopped = True
                    break
                try:
                    cards = parse_day(f.text(day_url, quiet=True))
                    read += 1
                except Exception as e:  # noqa: BLE001  (the Fetcher logs the failed attempt)
                    print(f'RI {chamber} {day}: day page not read ({e})')
                    failed += 1
                    continue
                for card in cards:
                    if not card['number'] or not vc.CANNABIS.search(card['title']):
                        continue
                    if card['report_url'] in old_rolls:
                        rolls[card['report_url']] = old_rolls[card['report_url']]
                        continue
                    try:
                        report = parse_report(f.text(card['report_url']))
                    except Exception as e:  # noqa: BLE001
                        print(f"RI {chamber} {day}: report {card['report_url']} not read ({e})")
                        failed += 1
                        continue
                    if not report['votes']:
                        print(f"RI {chamber} {day}: no member votes on {card['report_url']}")
                        continue
                    rc, ppl = roll_from(ch, day, card, report, unknown)
                    rolls[card['report_url']] = rc
                    for k, p in ppl.items():
                        people.setdefault(k, p)
            summary.append({'url': year_url, 'read_on': today.isoformat(), 'day_pages_read': read, 'day_pages_failed': failed,
                            'day_pages_listed': len(days)})
            if days and read == len(days) and not failed and year < today.year:
                complete[ch].add(year)
        if stopped:
            print('RI: time budget reached; the remaining years are read on the next run')
            break
    for rc in rolls.values():
        for key, _ in rc['votes']:
            if key not in people and key in old_people:
                people[key] = old_people[key]
    if unknown:
        print(f'RI: vote codes not in the mapping, left out: {unknown[:20]}')
    return list(rolls.values()), people, {ch: sorted(v) for ch, v in complete.items()}, summary + f.log


def record(rolls, people, complete, log):
    rec = vc.build_record('RI', rolls, people, SOURCE, RULES, retrievals=log)
    for pid, p in rec['people'].items():
        extra = people.get(pid[len('RI-'):]) or {}
        for k in ('printed_name', 'note'):
            if extra.get(k):
                p[k] = extra[k]
    rec['complete'] = complete
    return rec


SOURCE = {'name': 'Rhode Island General Assembly: floor votes on votes.rilegislature.gov',
          'url': BASE + '/Votes/Senate',
          'note': 'The General Assembly’s own floor-vote pages; every roll call links to its vote report. Reports name members by '
                  'surname only and give no party or district, so those are blank. The site says its reports are not the '
                  'official record, which is each chamber’s Journal. Bills are matched on the caption shown with the vote, so '
                  'a cannabis bill whose caption does not name cannabis, marijuana, hemp or THC is not listed, and neither is '
                  'one passed as part of a consent calendar. Committee votes are not published by member.'}
RULES = {'vote_codes': 'Report codes: Y = Yea, N = Nay, NV = Not voting, R (recused) = Abstain. Other codes are left out and logged.',
         'passage': 'floor votes whose motion is Passage, Passage as Amended or Passage in Concurrence; votes on amendments '
                    '("Approval of Amendment") and procedural motions are listed as other votes',
         'people': 'members are keyed by chamber and surname as printed; the presiding officer, printed by title, is keyed by year'}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--minutes', type=float, default=45, help='stop fetching after this many minutes and write what was read')
    ap.add_argument('--from-year', type=int, default=FIRST_YEAR)
    a = ap.parse_args(argv)
    rolls, people, complete, log = run(a.minutes, a.from_year)
    return vc.write('RI', record(rolls, people, complete, log))


if __name__ == '__main__':
    sys.exit(main())

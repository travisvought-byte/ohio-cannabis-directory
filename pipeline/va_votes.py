"""Virginia cannabis roll calls from the General Assembly's own Legislative Information System (LIS), with no key.
Writes data/state-votes/VA.json through pipeline.votes_common.build_record, so vote_pages.py builds the page. Owner
direction, December 12, 2026. Run in GitHub Actions: python -m pipeline.va_votes

Sessions 2017 to 2024: legacylis.virginia.gov (robots.txt allows all), cgi-bin/legp604.exe.
- Bill list: ?ses=<code>&typ=lst&val=ALL, 80 measures a page with each caption; "More..." continues at
  ?ses=<code>&typ=lst&val=ALL+<last bill>.
- Bill page: ?ses=<code>&typ=bil&val=<bill>, the caption and the history; every recorded vote in the history links
  its vote page (committee, subcommittee and floor).
- Vote page: ?ses=<code>&typ=vot&val=<vote id>, the motion and the YEAS, NAYS, ABSTENTIONS (RULE 36 in the Senate)
  and NOT VOTING lists, by surname as LIS prints them ("Adams, D.M.").
- Members, while the run time allows: the committee pages the cannabis bills went through
  (?ses=<code>&typ=com&val=<committee>) link each surname to its member page (?ses=<code>&typ=mbr&val=<id>), whose
  heading gives the full name, party and district ("Senator Adam P. Ebbin (D) - Senate District 30").

Sessions from 2025: the LIS data files at lis.blob.core.windows.net/lisfiles/<code>/ (BILLS.CSV, HISTORY.CSV, VOTE.CSV,
Members.csv; no registration). VOTE.CSV gives every member's vote by member number; Members.csv the full name. The
files carry no party or district. LIS asks that the raw files not be redistributed; only the derived per-member votes
are published here, each linked to the file it came from.

A bill counts as a cannabis bill when its caption names cannabis, marijuana, hemp or THC (votes_common.CANNABIS)."""
import argparse
import csv
import html as htmllib
import io
import re
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
from datetime import date
from urllib.parse import urlsplit

from pipeline import votes_common
from pipeline.votes_common import CANNABIS, FROM_YEAR, Fetcher, build_record, slug, strip_tags, write

STATE = 'VA'
LEG = 'https://legacylis.virginia.gov/cgi-bin/legp604.exe'
BLOB = 'https://lis.blob.core.windows.net/lisfiles/{code}/{name}'
NEW_BILL = 'https://lis.virginia.gov/bill-details/{code}/{bill}'
LEGACY = [('241', '2024 Regular Session', 2024), ('242', '2024 Special Session I', 2024),
          ('231', '2023 Regular Session', 2023), ('232', '2023 Special Session I', 2023),
          ('221', '2022 Regular Session', 2022), ('222', '2022 Special Session I', 2022),
          ('211', '2021 Regular Session', 2021), ('212', '2021 Special Session I', 2021), ('213', '2021 Special Session II', 2021),
          ('201', '2020 Regular Session', 2020), ('202', '2020 Special Session I', 2020),
          ('191', '2019 Regular Session', 2019), ('192', '2019 Special Session I', 2019),
          ('181', '2018 Regular Session', 2018), ('182', '2018 Special Session I', 2018), ('183', '2018 Special Session II', 2018),
          ('171', '2017 Regular Session', 2017)]
LEGACY_VOTE = {'YEAS': 'Yea', 'NAYS': 'Nay', 'ABSTENTIONS': 'Abstain', 'RULE 36': 'Abstain', 'NOT VOTING': 'Not voting'}
CSV_VOTE = {'Y': 'Yea', 'N': 'Nay', 'A': 'Abstain', 'X': 'Not voting'}
ROMAN = {1: 'I', 2: 'II', 3: 'III'}


class Deadline:
    def __init__(self, minutes):
        self.end = time.time() + minutes * 60

    def passed(self):
        return time.time() > self.end


class VAFetcher(Fetcher):
    """votes_common.Fetcher, except that a robots.txt answered with a 4xx client error other than 401 or 403 (the
    Azure blob host answers 400 or 404 for /robots.txt) counts as no robots.txt, as crawlers conventionally treat it.
    401, 403 and 5xx answers still count as disallow-all, as in votes_common."""

    def text(self, url, encoding='utf-8'):
        """Legacy LIS sometimes answers a busy moment with a short "could not be processed" page instead of an error
        code; wait and ask again (up to three more times) before treating the page as read."""
        page = super().text(url, encoding=encoding)
        if 'legacylis.virginia.gov' not in url:
            return page
        for wait in (30, 90, 180):
            if len(page) > 2000 and 'could not be processed' not in page.lower():
                break
            print(f'VA: short or error page for {url}; asking again in {wait} s')
            time.sleep(wait)
            page = super().text(url, encoding=encoding)
        return page

    def allowed(self, url):
        p = urlsplit(url)
        base = f'{p.scheme}://{p.netloc}'
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            crawl = None
            try:
                with urllib.request.urlopen(urllib.request.Request(base + '/robots.txt', headers={'User-Agent': votes_common.UA}), timeout=30) as r:
                    rp.parse(r.read().decode('utf-8', 'replace').splitlines())
                crawl = rp.crawl_delay(votes_common.UA)
            except urllib.error.HTTPError as e:
                rp.parse([] if 400 <= e.code < 500 and e.code not in (401, 403) else ['User-agent: *', 'Disallow: /'])
            except Exception:  # noqa: BLE001
                rp.parse([])
            self._robots[base] = (rp, float(crawl) if crawl else None)
        return self._robots[base][0].can_fetch(votes_common.UA, url)


def clean(text):
    return re.sub(r'\s+', ' ', htmllib.unescape(text or '').replace('\xa0', ' ')).strip()


def bill_id(text):
    m = re.match(r'^\s*([A-Z]{2})\s*0*(\d+)\s*$', (text or '').upper())
    return f'{m[1]}{m[2]}' if m else (text or '').strip().upper()


# ---------- legacy LIS (2017-2024) ----------

def parse_list(html):
    """([(bill, caption)], next 'More...' value or None) from a typ=lst page. The caption is the anchor text after the
    bill number, or else the text that follows the anchor (same list item or table row)."""
    out = []
    hits = list(re.finditer(r'<a href="[^"]*?(?:\+sum\+|typ=sum&(?:amp;)?val=)([A-Z]{2}\d+)[^"]*"[^>]*>(.*?)</a>', html, re.S | re.I))
    for i, m in enumerate(hits):
        anchor = clean(strip_tags(m[2]))
        if re.fullmatch(r'[A-Z]{2}\s*\d+', anchor):
            seg = html[m.end(): hits[i + 1].start() if i + 1 < len(hits) else m.end() + 1000]
            seg = re.split(r'(?i)</li>|</tr>|<a\s', seg, 1)[0]
            caption = clean(strip_tags(seg))
        else:
            caption = re.sub(r'^[A-Z]{2}\s*\d+\s*', '', anchor)
        b = bill_id(m[1])
        if b not in [x for x, _ in out]:
            out.append((b, caption))
    more = re.search(r'\+lst\+ALL\+([A-Z]{2}\d+)"[^>]*>\s*More', html, re.I) or re.search(r'\+lst\+ALL\+([A-Z]{2}\d+)', html)
    return out, (more[1] if more else None)


VOTE_LINK = re.compile(r'<a href="[^"]*legp604\.exe\?(\d+)\+vot\+([A-Z0-9]+)(?:\+([A-Z0-9]+))?\s*"\s*>\s*(\d\d/\d\d/\d\d)\s*(?:&nbsp;|\s)*'
                       r'(House|Senate):\s*(.*?)</a>', re.S | re.I)


def parse_bill_page(html):
    """Caption, the committee codes in the history and the vote links: [{'code', 'date', 'chamber', 'motion'}]."""
    h3 = re.search(r'(?s)<h3 class="topLine">(.*?)(?:</h3>|<br|<p)', html)
    caption = re.sub(r'^[A-Z]{2}\s*\d+\s*', '', clean(strip_tags(h3[1]))) if h3 else ''
    votes = []
    for m in VOTE_LINK.finditer(html):
        mm, dd, yy = m[4].split('/')
        votes.append({'code': m[2], 'date': f'20{yy}-{mm}-{dd}', 'chamber': 'H' if m[5] == 'House' else 'S',
                      'motion': clean(strip_tags(m[6]))})
    committees = sorted(set(re.findall(r'\+com\+([HS]\d\d)\b', html)))
    return caption, votes, committees


def split_names(text):
    """'Adams, D.M., Aird, Askew, Cole, J.G., Madam Speaker' -> ['Adams, D.M.', 'Aird', 'Askew', 'Cole, J.G.', 'Madam Speaker']."""
    out = []
    for tok in [t.strip() for t in re.split(r',\s*', clean(text)) if t.strip()]:
        if out and re.fullmatch(r'(?:[A-Z][a-z]?\.){1,3}|Jr\.|Sr\.|II|III|IV', tok):
            out[-1] = f'{out[-1]}, {tok}'
        else:
            out.append(tok)
    return out


def parse_vote_page(html):
    """{'motion', 'tally', 'members': [(name as printed, vote)]} from a typ=vot page."""
    text = ' '.join(strip_tags(html).splitlines())
    groups = list(re.finditer(r'\b(YEAS|NAYS|ABSTENTIONS|RULE 36|NOT VOTING)--', text))
    if not groups:
        return None
    members, tally = [], {}
    for i, g in enumerate(groups):
        part = text[g.end(): groups[i + 1].start() if i + 1 < len(groups) else len(text)]
        m = re.match(r'(.*?)--(\d+)\.|\s*(\d+)\.', part, re.S)
        if not m:
            continue
        count = int(m[2] or m[3])
        tally[g[1].lower()] = count
        if m[1] and count:
            members += [(n, LEGACY_VOTE[g[1]]) for n in split_names(m[1])]
    head = re.search(r'(?:floor|committee|subcommittee|sub-committee)?:?\s*(\d\d/\d\d/\d\d)\s+(House|Senate):\s*(.*?)(?=\s+YEAS--)', text)
    return {'motion': clean(head[3]) if head else '', 'tally': tally, 'members': members}


def committee_of(motion, code):
    m = re.search(r'\b(?:Reported from|reported from|in|from|by)\s+([A-Z][A-Za-z,&\' ]+?)(?:\s+with|\s+by|\s+\(|\s*$)', motion or '')
    if 'ubcommittee' in (motion or '') and not m:
        return 'Subcommittee'
    return m[1].strip() if m else f'Committee {code[:3]}'


def parse_committee_members(html):
    """{name as printed: member id} from a typ=com page."""
    out = {}
    for m in re.finditer(r'<a href="[^"]*?(?:\+mbr\+|typ=mbr&(?:amp;)?val=)([HS]\d+)\s*"[^>]*>([^<]+)</a>', html, re.I):
        name = clean(m[2])
        if name and not re.search(r'patron|budget', name, re.I):
            out[name] = m[1]
    return out


def parse_member_page(html):
    text = clean(' '.join(strip_tags(html).splitlines()))
    m = re.search(r'\b(Delegate|Senator)\s+(.+?)\s+\(([A-Z])\)\s*-\s*((?:House|Senate) District \d+)', text)
    if not m:
        return {}
    return {'name': m[2], 'party': m[3], 'district': m[4], 'title': m[1]}


def norm_id(mid):
    m = re.fullmatch(r'([HS])0*(\d+)', (mid or '').strip())
    return f'{m[1]}{int(m[2]):04d}' if m else None


def legacy_key(chamber, name, ses, ids):
    mid = norm_id(ids.get((ses, chamber, name)))
    if mid:
        return mid
    if re.search(r'Speaker|President', name):
        return f'{chamber}-{slug(name)}-{ses}'
    return f'{chamber}-{slug(name)}'


def legacy_session(f, ses, sname, year, deadline):
    """Roll calls (votes keyed by (ses, chamber, printed name)) and the committee codes seen."""
    rolls, committees, seen, val, pages = [], set(), set(), 'ALL', 0
    bills = []
    while val and pages < 120 and not deadline.passed():
        try:
            rows, more = parse_list(f.text(f'{LEG}?ses={ses}&typ=lst&val={val}', encoding='cp1252'))
        except Exception as e:  # noqa: BLE001
            print(f'VA {ses}: list page {val} failed: {e}')
            break
        pages += 1
        new = [(b, c) for b, c in rows if b not in seen]
        if not new:
            break
        seen.update(b for b, _ in new)
        bills += [(b, c) for b, c in new if CANNABIS.search(c)]
        val = f'ALL+{more}' if more and more not in (val.split('+')[-1],) else None
    print(f'VA {ses}: {len(seen)} measures, {len(bills)} cannabis')
    for bill, caption in bills:
        if deadline.passed():
            break
        link = f'{LEG}?ses={ses}&typ=bil&val={bill.lower()}'
        try:
            title, votes, comms = parse_bill_page(f.text(link, encoding='cp1252'))
        except Exception as e:  # noqa: BLE001
            print(f'VA {ses} {bill}: bill page failed: {e}')
            continue
        committees.update(comms)
        for v in votes:
            url = f'{LEG}?ses={ses}&typ=vot&val={v["code"]}'
            try:
                page = parse_vote_page(f.text(url, encoding='cp1252'))
            except Exception as e:  # noqa: BLE001
                print(f'VA {ses} {bill}: vote {v["code"]} failed: {e}')
                continue
            if not page or not page['members']:
                continue
            floor = bool(re.match(r'[HS]V', v['code']))
            rolls.append({
                'session_name': sname, 'year_start': year, 'year_end': year, 'bill': bill, 'title': title or caption,
                'bill_link': link, 'date': v['date'], 'chamber': v['chamber'],
                'committee': None if floor else committee_of(v['motion'], v['code']), 'motion': v['motion'] or page['motion'],
                'source': url, 'votes': [((ses, v['chamber'], n), vote) for n, vote in page['members']],
                'tally': page['tally'], 'seq': v['code']})
    return rolls, committees


def legacy_members(f, todo, deadline):
    """todo: [(ses, committees)] newest first. Returns ids {(ses, chamber, name): member id} and info {member id: dict}."""
    ids, info = {}, {}
    for ses, committees in todo:
        for com in sorted(committees):
            if deadline.passed():
                return ids, info
            try:
                members = parse_committee_members(f.text(f'{LEG}?ses={ses}&typ=com&val={com}', encoding='cp1252'))
            except Exception as e:  # noqa: BLE001
                print(f'VA {ses}: committee {com} failed: {e}')
                continue
            for name, mid in members.items():
                ids.setdefault((ses, mid[0], name), mid)
    for (ses, ch, name), mid in sorted(ids.items(), key=lambda kv: kv[0][0], reverse=True):
        key = norm_id(mid)
        if key in info or deadline.passed():
            continue
        try:
            info[key] = parse_member_page(f.text(f'{LEG}?ses={ses}&typ=mbr&val={mid}', encoding='cp1252')) or {}
        except Exception as e:  # noqa: BLE001
            print(f'VA {ses}: member {mid} failed: {e}')
    return ids, info


# ---------- LIS data files (2025 on) ----------

def read_csv(text, header=True):
    rows = list(csv.reader(io.StringIO(text.lstrip('﻿'))))
    if not header:
        return rows
    head = [h.strip() for h in rows[0]] if rows else []
    return [{h: (v or '').strip() for h, v in zip(head, r)} for r in rows[1:]]


def csv_votes(text):
    """{refid: [(member id, code)]} from VOTE.CSV (refid, then member id and vote pairs)."""
    out = {}
    for r in read_csv(text, header=False):
        if not r or not r[0].strip() or r[0].strip().lower() in ('history_refid', 'vote_refid', 'refid'):
            continue
        pairs = [(r[i].strip(), r[i + 1].strip().upper()) for i in range(1, len(r) - 1, 2) if r[i].strip()]
        out[r[0].strip()] = [(m, v) for m, v in pairs if m and m != 'H0000']
    return out


def csv_session(f, code, sname, year):
    get = {name: BLOB.format(code=code, name=name) for name in ('BILLS.CSV', 'HISTORY.CSV', 'VOTE.CSV', 'Members.csv')}
    bills = {bill_id(r.get('Bill_id')): r for r in read_csv(f.text(get['BILLS.CSV'], encoding='utf-8-sig'))}
    picked = {b: r for b, r in bills.items() if CANNABIS.search(r.get('Bill_description') or '')}
    if not picked:
        return [], {}
    history = [r for r in read_csv(f.text(get['HISTORY.CSV'], encoding='utf-8-sig')) if bill_id(r.get('Bill_id')) in picked]
    votes = csv_votes(f.text(get['VOTE.CSV'], encoding='utf-8-sig'))
    members = {}
    try:
        for r in read_csv(f.text(get['Members.csv'], encoding='utf-8-sig')):
            members[r.get('MBR_MBRNO', '').strip()] = {'chamber': r.get('MBR_HOU', '').strip(), 'name': clean(r.get('MBR_NAME'))}
    except Exception as e:  # noqa: BLE001
        print(f'VA {code}: Members.csv failed: {e}')
    rolls, seen = [], set()
    for h in history:
        ref = (h.get('History_refid') or '').strip()
        if not ref or ref not in votes or (bill_id(h.get('Bill_id')), ref) in seen:
            continue
        seen.add((bill_id(h.get('Bill_id')), ref))
        desc = clean(h.get('History_description'))
        chamber = desc[:1] if desc[:2] in ('H ', 'S ') else ref[:1]
        motion = re.sub(r'^[HS]\s+', '', desc)
        floor = bool(re.match(r'[HS]V', ref))
        m = re.search(r'(\d{1,2})/(\d{1,2})/(\d{4})', h.get('History_date') or '')
        b = bill_id(h.get('Bill_id'))
        rolls.append({
            'session_name': sname, 'year_start': year, 'year_end': year, 'bill': b,
            'title': clean(picked[b].get('Bill_description')), 'bill_link': NEW_BILL.format(code=code, bill=b),
            'date': f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}' if m else '', 'chamber': chamber,
            'committee': None if floor else committee_of(motion, ref), 'motion': motion, 'source': get['VOTE.CSV'],
            'votes': [(norm_id(mid) or mid, CSV_VOTE[v]) for mid, v in votes[ref] if v in CSV_VOTE], 'seq': ref})
        odd = sorted({v for _, v in votes[ref] if v not in CSV_VOTE})
        if odd:
            print(f'VA {code} {b} {ref}: vote codes not mapped and left out: {odd}')
    return rolls, members


def csv_sessions(today=None):
    year = (today or date.today()).year
    out = []
    for y in range(year, 2024, -1):
        out.append((f'{y}1', f'{y} Regular Session', y))
        out += [(f'{y}{n + 1}', f'{y} Special Session {ROMAN[n]}', y) for n in (1, 2)]
    return out


def run(budget_minutes=40, delay=0.5, today=None):
    f = VAFetcher(delay=delay)
    deadline = Deadline(budget_minutes)
    rolls, people = [], {}
    for code, sname, year in csv_sessions(today):
        try:
            rs, members = csv_session(f, code, sname, year)
        except Exception as e:  # noqa: BLE001
            print(f'VA {code}: data files not read ({e})')
            continue
        for mid, m in members.items():
            key = norm_id(mid) or mid
            people.setdefault(key, {'name': m['name'], 'last_name': m['name'].split()[-1] if m['name'] else None, 'party': None,
                                    'district': None, 'member_id': mid, 'role': {'H': 'Del', 'S': 'Sen'}.get(m['chamber'], '')})
        rolls += rs
        print(f'VA {code}: {len(rs)} roll calls from the data files')
    legacy, todo = [], []
    for ses, sname, year in LEGACY:
        if year < FROM_YEAR:
            continue
        if deadline.passed():
            f.log.append({'url': f'{LEG}?ses={ses}&typ=lst&val=ALL', 'tried_on': date.today().isoformat(), 'result': 'skipped: run time budget used up'})
            continue
        rs, comms = legacy_session(f, ses, sname, year, deadline)
        legacy += rs
        if rs:
            todo.append((ses, comms))
    ids, info = legacy_members(f, todo, Deadline(max(1.0, (deadline.end - time.time()) / 60 + 5)))
    for rc in legacy:
        votes = []
        for (ses, ch, name), vote in rc['votes']:
            key = legacy_key(ch, name, ses, ids)
            if key not in people:
                i = info.get(key) or {}
                people[key] = {'name': i.get('name') or name, 'last_name': name.split(',')[0].strip(), 'legislator_name': name,
                               'party': i.get('party'), 'district': i.get('district'), 'member_id': key if norm_id(key) else None,
                               'role': {'H': 'Del', 'S': 'Sen'}.get(ch, '')}
            elif info.get(key) and not people[key].get('party'):
                people[key].update(party=info[key].get('party'), district=people[key].get('district') or info[key].get('district'))
            votes.append((key, vote))
        rc['votes'] = votes
    return record(rolls + legacy, people, f.log)


def record(rolls, people, log=None):
    source = {'name': 'Virginia General Assembly: Legislative Information System (LIS)', 'url': 'https://lis.virginia.gov/',
              'note': 'Sessions 2017 to 2024 come from LIS bill and vote pages (legacylis.virginia.gov), which list votes by surname; '
                      'full name, party and district come from LIS member pages where the committee pages tie a surname to a member, '
                      'otherwise they are left blank. Sessions from 2025 come from the LIS data files (VOTE.CSV with members by number, '
                      'Members.csv for names), which give no party or district. LIS asks that its raw data files not be redistributed; '
                      'only the derived votes are published here, each linked to its source.'}
    rules = {'vote_codes': 'Vote pages: YEAS = Yea, NAYS = Nay, ABSTENTIONS and Senate RULE 36 = Abstain, NOT VOTING = Not voting. '
                           'VOTE.CSV: Y = Yea, N = Nay, A = Abstain, X = Not voting.',
             'passage': 'floor votes (vote ids starting HV or SV) whose motion is a passage, third reading, concurrence, conference '
                        'report or override vote, worked out with votes_common.is_passage; committee and subcommittee votes never count'}
    rec = build_record(STATE, rolls, people, source, rules, retrievals=log)
    for key, p in people.items():  # build_record keeps name, party, district and role; keep the rest the source gave
        out = rec['people'].get(f'{STATE}-{key}')
        if out is not None:
            for k, v in p.items():
                if v is not None:
                    out.setdefault(k, v)
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--budget-minutes', type=float, default=50)
    ap.add_argument('--delay', type=float, default=2.0)
    a = ap.parse_args(argv)
    return write(STATE, run(a.budget_minutes, a.delay))


if __name__ == '__main__':
    sys.exit(main())

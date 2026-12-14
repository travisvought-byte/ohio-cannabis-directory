"""Fills a lawmaker's party (and district, when blank) on a state votes file from the Open States people dataset.

Many legislatures print roll calls with surnames only, so the vote pullers leave party blank. Open States keeps a
public-domain (CC0) record of every current and past legislator by state, compiled from the legislatures' own member
rosters: github.com/openstates/people, files data/<state>/legislature/*.yml and data/<state>/retired/*.yml. It is a
secondary source, and the page says so.

A lawmaker gets a party only when exactly one Open States person in that state:
  - held a seat in the same chamber during the years the lawmaker cast the votes on file,
  - has the same surname (accents, spaces, hyphens and apostrophes ignored), and
  - agrees with every other detail the roll call gives: district, first name or initials.
When no one matches only because the dataset's role dates stop short (its dates for former members are often
incomplete: a member it shows leaving at the end of 2016 who voted in 2017), the years are widened by two on each side,
and the lawmaker gets a party only if exactly one person of that surname held a seat in that chamber in the wider
window and agrees with every detail above. When the dataset shows no one of that surname in that chamber at all but
exactly one in the other chamber in that window (it sometimes files a member who moved between chambers under one
chamber only), that one person counts. Those matches are marked on the lawmaker (party_source.match).
Anyone with no match or more than one is left blank. Nothing is guessed.

Usage: python -m pipeline.party_fill --people <path to openstates people 'data' folder> data/state-votes/XX.json ...
"""
import argparse
import json
import re
import unicodedata
from datetime import date
from pathlib import Path

import yaml

SOURCE = {'name': 'Open States people dataset (secondary source, compiled from the legislatures’ own member rosters)',
          'url': 'https://github.com/openstates/people', 'license': 'CC0 1.0',
          'license_url': 'https://creativecommons.org/publicdomain/zero/1.0/'}
PARTY = {'democratic': 'D', 'democrat': 'D', 'democratic-farmer-labor': 'DFL', 'dfl': 'DFL', 'republican': 'R', 'independent': 'I', 'green': 'G', 'libertarian': 'L',
         'nonpartisan': 'N'}
UPPER = {'sen', 'senator', 'senate'}
LOWER = {'rep', 'representative', 'del', 'delegate', 'assembly member', 'assemblymember', 'house', 'assembly'}
SKIP_STATES = {'NE'}  # one nonpartisan chamber


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', (text or '').lower()).strip('-')


def norm(text):
    t = unicodedata.normalize('NFKD', text or '').encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z]', '', t)


def year(d):
    m = re.match(r'(\d{4})', str(d or ''))
    return int(m[1]) if m else None


def chamber(role):
    r = (role or '').strip().lower().rstrip('.')
    return 'upper' if r in UPPER else 'lower' if r in LOWER else None


def load_people(folder, state):
    """Open States people of one state: [{'name', 'family', 'given', 'others', 'roles', 'party', 'id'}]."""
    out = []
    base = Path(folder) / state.lower()
    for sub in ('legislature', 'retired'):
        for f in sorted((base / sub).glob('*.yml')):
            try:
                y = yaml.safe_load(f.read_text(encoding='utf-8')) or {}
            except Exception:  # noqa: BLE001
                continue
            out.append({'id': y.get('id'), 'name': y.get('name') or '', 'family': y.get('family_name') or '',
                        'given': y.get('given_name') or '',
                        'others': [o.get('name', '') for o in y.get('other_names') or [] if isinstance(o, dict)],
                        'roles': [r for r in y.get('roles') or [] if isinstance(r, dict)],
                        'party': [p for p in y.get('party') or [] if isinstance(p, dict)]})
    return out


def surnames(p):
    names = {norm(p['family'])} if p['family'] else set()
    for full in [p['name']] + p['others']:
        parts = full.replace(',', ' ').split()
        # a surname may be one word or the last two or three ("Ortiz y Pino", "Van Schoiack")
        for k in (1, 2, 3):
            if len(parts) > k:
                names.add(norm(' '.join(parts[-k:])))
    return {n for n in names if n}


def held(p, ch, lo, hi):
    """Districts of the person's roles in that chamber that overlap the years lo..hi (None when no overlap)."""
    hits = []
    for r in p['roles']:
        if r.get('type') != ch:
            continue
        start, end = year(r.get('start_date')) or 0, year(r.get('end_date')) or 9999
        if start <= hi and end >= lo:
            hits.append(str(r.get('district') or '').lstrip('0'))
    return hits or None


def party_at(p, lo, hi):
    best = None
    for e in p['party']:
        start, end = year(e.get('start_date')) or 0, year(e.get('end_date')) or 9999
        if start <= hi and end >= lo:
            best = e  # the last listed overlapping entry is the latest
    e = best or (p['party'][-1] if p['party'] else None)
    return PARTY.get((e or {}).get('name', '').lower()) if e else None


def hints(person, pid):
    """(surname, first-name or initial hint, district) the roll call gives for one of our lawmakers."""
    name = person.get('name') or ''
    last = person.get('last_name')
    first = None
    m = re.match(r'^\s*([^,]+),\s*([A-Za-z])', name)  # 'Adams, D.M.'
    if m:
        last, first = m[1], m[2]
    elif not last:
        parts = re.sub(r'\(.*?\)', ' ', name).split()
        if len(parts) >= 2:
            last, first = parts[-1], parts[0][0]
        elif parts:
            last = parts[0]
    last = re.sub(r'\(.*?\)', ' ', last or '').strip()
    m = re.match(r'^(.+?),?\s+([A-Z]{1,3})\.?$', last)  # 'Brown E', 'Giglio JA': surname and initials (New York)
    if m and not first:
        last, first = m[1], m[2][0]
    m = re.search(r'-([a-z]{1,2})$', pid)  # 'CO-H-stewart-k': the puller kept the initial in the key only
    if m and not first and pid.endswith(f'-{slug(last)}-{m[1]}'):
        first = m[1][0]
    district = str(person.get('district') or '').lstrip('0') or None
    if not district:
        m = re.search(r'\((\d+)(?:st|nd|rd|th)?\)', name) or re.search(r'-(\d+)$', pid)
        district = m[1].lstrip('0') if m else None
    return last, (first or '').lower() or None, district


def candidates(pool, ch, lo, hi, district, first):
    """{id: (person, seats)} for the people in pool who held a seat in chamber ch in lo..hi and agree with the hints."""
    found = []
    for p in pool:
        seats = held(p, ch, lo, hi) if ch != 'either' else (held(p, 'upper', lo, hi) or held(p, 'lower', lo, hi))
        if seats is None:
            continue
        if district and any(seats) and district not in seats:
            continue
        if first and p['given'] and norm(p['given'])[:1] != first:
            continue
        found.append((p, seats))
    uniq = {id(p): (p, s) for p, s in found}
    if len(uniq) > 1:  # the dataset sometimes holds one legislator twice; same full name and party is one person
        kinds = {(norm(p['name']), party_at(p, lo, hi)) for p, _ in uniq.values()}
        if len(kinds) == 1 and None not in next(iter(kinds)):
            uniq = dict([next(iter(uniq.items()))])
    return uniq


def vote_years(rec):
    years = {}
    for rc in rec['roll_calls']:
        y = year(rc.get('date'))
        if not y:
            continue
        for v in rc.get('votes') or []:
            years.setdefault(v.get('people_id'), set()).add(y)
    return years


def fill(rec, people, explain=False):
    """Fills party (and a blank district) in place; returns (filled, still blank, ambiguous)."""
    years = vote_years(rec)
    index = {}
    for p in people:
        for s in surnames(p):
            index.setdefault(s, []).append(p)
    filled = blank = ambiguous = 0
    for pid, person in rec['people'].items():
        if person.get('party'):
            continue
        joint = re.match(r'^[A-Z]{2}-J-', pid) or (person.get('role') or '').lower() == 'legislator'
        ch = 'either' if joint else chamber(person.get('role'))  # conference-committee members sit in either chamber
        ys = years.get(pid) or ({year(person.get('source_session'))} - {None})
        last, first, district = hints(person, pid)
        if not ch or not ys or not last:
            blank += 1
            if explain:
                print(f'  {pid}: no chamber, years or surname ({ch}, {ys}, {last})')
            continue
        lo, hi = min(ys), max(ys)
        pool = index.get(norm(last), [])
        if not pool and len(norm(last)) >= 12:  # a name cut short by the source ('Chandler-Waterm')
            pool = [p for k, ps in index.items() if k.startswith(norm(last)) for p in ps]
        uniq = candidates(pool, ch, lo, hi, district, first)
        widened = False
        if not uniq:  # the dataset's role dates may stop short; widen by two years, but only a lone candidate counts
            near = candidates(pool, ch, lo - 2, hi + 2, None, None)
            wide = candidates(pool, ch, lo - 2, hi + 2, district, first)
            if len(near) == 1 and len(wide) == 1:
                uniq, widened = wide, 'years'
            elif not near and ch != 'either':  # the dataset may file the member under the other chamber
                near = candidates(pool, 'either', lo - 2, hi + 2, None, None)
                wide = candidates(pool, 'either', lo - 2, hi + 2, None, first)
                if len(near) == 1 and len(wide) == 1:
                    uniq, widened = wide, 'chamber'
        if explain and len(uniq) != 1:
            near = [(p['name'], [(r.get('type'), r.get('start_date'), r.get('end_date'), r.get('district'))
                                 for r in p['roles']]) for p in index.get(norm(last), [])]
            print(f'  {pid}: {len(uniq)} matches for {last!r} {first} d{district} {ch} {lo}-{hi}; same surname: {near}')
        if len(uniq) > 1:  # two or more members share the surname; if they all sat for one party, the party is known
            parties = {party_at(p, lo, hi) for p, _ in uniq.values()}
            if len(parties) == 1 and None not in parties:
                person['party'] = parties.pop()
                person['party_source'] = {
                    'dataset': 'openstates/people', 'people': sorted(p['id'] for p, _ in uniq.values()),
                    'match': f'the roll call does not say which of {len(uniq)} members of that surname in that chamber '
                             'voted; all of them belonged to the same party then'}
                filled += 1
                continue
        if len(uniq) != 1:
            ambiguous += len(uniq) > 1
            blank += 1
            continue
        p, seats = next(iter(uniq.values()))
        party = party_at(p, lo, hi)
        if not party:
            blank += 1
            continue
        person['party'] = party
        if ch == 'either':  # a conference-committee member: the chamber comes from the seat held then
            up, low = held(p, 'upper', lo, hi), held(p, 'lower', lo, hi)
            person['role'] = 'Sen' if up and not low else 'Rep' if low and not up else 'Legislator'
        person['party_source'] = {'dataset': 'openstates/people', 'person': p['id']}
        if widened == 'years':
            person['party_source']['match'] = ('the only member of that surname in that chamber within two years of '
                                               'the votes; the dataset\'s role dates stop short of the votes')
        elif widened == 'chamber':
            person['party_source']['match'] = ('the only member of that surname in either chamber within two years of '
                                               'the votes; the dataset lists this member under the other chamber')
        if not person.get('district') and len(set(seats)) == 1 and seats[0]:
            person['district'] = seats[0]
        filled += 1
    return filled, blank, ambiguous


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--people', required=True, help='the openstates/people data folder')
    ap.add_argument('--explain', action='store_true', help='print why each blank stayed blank')
    ap.add_argument('--dry', action='store_true', help='write nothing')
    ap.add_argument('files', nargs='+')
    a = ap.parse_args(argv)
    for f in a.files:
        path = Path(f)
        rec = json.loads(path.read_text(encoding='utf-8'))
        st = (rec.get('state') or path.stem).upper()
        if st in SKIP_STATES:
            continue
        missing = sum(1 for p in rec['people'].values() if not p.get('party'))
        if not missing:
            continue
        people = load_people(a.people, st)
        if not people:
            print(f'{st}: no Open States people found')
            continue
        filled, blank, ambiguous = fill(rec, people, a.explain)
        if filled and not a.dry:
            rec['party_source'] = dict(SOURCE, read_on=date.today().isoformat(), filled=filled, still_blank=blank,
                                       note='Party, and district where the roll call gave none, come from this dataset '
                                            'only when exactly one legislator of that state held a seat in the same '
                                            'chamber in the years of the votes, with the same surname and no conflicting '
                                            'district or first initial. Where the dataset\'s role dates stop short, '
                                            'the years are widened by two and only a lone member of that surname '
                                            '(in that chamber, or failing that in either chamber) counts; those '
                                            'lawmakers are marked. Where two or more members of that surname sat in '
                                            'that chamber then and all belonged to one party, that party is given '
                                            'and marked, with no district. Anyone else is left '
                                            'blank.')
            path.write_text(json.dumps(rec, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
        print(f'{st}: party filled for {filled} of {missing}; {blank} still blank ({ambiguous} with more than one match)')


if __name__ == '__main__':
    main()

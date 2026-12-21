"""Missouri: which organizations testified for, against or on the state's cannabis bills, from the Missouri House's
own records. Owner direction, December 12, 2026 (and "Yes, add them", December 21, 2026).

Read (documents.house.mo.gov, the House's document and XML export host; robots.txt, checked December 21, 2026, is
"User-agent: * / Crawl-delay: 20", which pipeline.votes_common.Fetcher keeps, so requests go one every 20 seconds):
- https://documents.house.mo.gov/XMLPastExports.html links one zip per session (e.g. xml/261.zip = 2026 Regular
  Session), the same files pipeline/mo_votes.py reads. Regular sessions from 2017 on, newest first. Each bill's
  BillInformation XML gives its number, ShortTitle/LongTitle, its Hearings (committee, notice date, location), a
  BillSummary for each version (SummaryTextLink, DocumentName, VersionTypeCode, LRNumber) and, where the House has
  them, Witness links to the PDF of that hearing's witness appearance forms. A bill counts when its title matches
  pipeline.legiscan_votes.CANNABIS or it is in data/state-votes/MO.json.
- The committee version's bill summary (sumpdf/<bill>C.pdf, written by House Research): under PROPONENTS,
  OPPONENTS and OTHERS it prints "Testifying [in person] for / against / on the bill were ...", a list of the people
  and organizations who testified, separated by semicolons ("Nathan Simpson, Canna Corner" is a person and the
  organization they spoke for). For -> Support, Against -> Oppose, On -> 'On (neither for nor against)'. Only the
  committee version carries this section; later versions (perfected, truly agreed) do not repeat it.
- The witness appearance forms PDF for that bill (billtracking/bills<id>/witnesses/...). Each form gives the bill,
  date, committee, whether the witness came as an INDIVIDUAL, a BUSINESS/ORGANIZATION or a REGISTERED LOBBYIST, the
  witness's name, phone, organization (or whom a lobbyist represents), title, address, city, state, ZIP, email,
  (phone, email, street address and ZIP are read but not kept: personal contact details of witnesses are not published)
  attendance (In-Person, Written, Online) and submit date. The forms are used to tell people from organizations and
  to add every field they give to the matching organization. The box marking the position ("IN SUPPORT OF / IN
  OPPOSITION TO / FOR INFORMATIONAL PURPOSES") is a drawn check mark that the PDF text does not carry, so the forms
  give no position: an organization named only on a form (written or online testimony, which the summary does not
  list) is counted in attempts but not recorded as a position. pdftotext (poppler-utils) is needed.

Organizations only: legislators ("Representative Hinman"), people who testified for themselves (forms marked
INDIVIDUAL, or a bare name that reads as a person's name), are left out. Where there is no form to say, an entry is
an organization when it names one after a comma ("Name, Organization"), or carries a word such as Association,
Alliance, League, Department, LLC or Missouri, or is a single word or acronym (MoCannTrade); a bare two-to-four-word
personal name with none of these is taken as a person and left out.

Not used, and why:
- house.mo.gov (bill pages and their Testimony tab): its robots.txt answers HTTP 403 (December 21, 2026), which the
  Fetcher reads as "Disallow: /". Each run asks once through the Fetcher, so the refusal is recorded in attempts.
- The Missouri Senate (www.senate.mo.gov; robots.txt disallows only /Trade/ and /DistrictWebApps/): witnesses register
  through the Senate Witness System, which is behind a login (/Committees/WitnessRegistration/Account/Login/); the
  Senate publishes no witness list for its hearings. Not requested.
- The current session (2027): the House posts a session's zip once the session is over; per-bill XML for a current
  session has no title in its bill list, so finding its cannabis bills would take one request per bill.
"""
import io
import json
import re
import time
import xml.etree.ElementTree as ET
import zipfile
from datetime import date
from pathlib import Path

from pipeline import mo_votes as mv
from pipeline.legiscan_votes import CANNABIS, FROM_YEAR, topic_of
from pipeline.votes_common import Fetcher

ROOT = Path(__file__).resolve().parent.parent
VOTES_FILE = ROOT / 'data' / 'state-votes' / 'MO.json'
BUDGET = 38 * 60  # seconds; the shared positions job has a 150-minute limit and the House asks for 20 s between requests
HOUSE_BILL_PAGE = 'https://house.mo.gov/Bill.aspx?bill={bill}&year={year}&code=R'
SENATE_LOGIN = 'https://www.senate.mo.gov/Committees/WitnessRegistration/Account/Login/'
SUMMARY_SOURCE = 'Missouri House of Representatives, bill summary (committee version)'
POSITION = {'for': 'Support', 'against': 'Oppose', 'on': 'On (neither for nor against)'}
TESTIFYING = re.compile(r'(?:Also\s+)?[Tt]estifying\s+((?:in\s+person|online|virtually|remotely)\s+)?(for|against|on)\s+the\s+'
                        r'bill\s+(?:were|was)\s+(.*?)(?=\n[ \t]*\n|\n\s*(?:[A-Z][A-Z ]{3,}:|Testifying|Also testifying|'
                        r'Written testimony|Others testifying)|\Z)', re.S)
LEGISLATOR = re.compile(r'^(?:State\s+)?(?:Representative|Rep\.|Senator|Sen\.|Speaker|Lieutenant Governor)\s', re.I)
ORG_WORDS = set('''association assn assn. assoc assoc. alliance union league partnership coalition department dept office
council foundation society inc inc. llc l.l.c. llp pllc ltd corp corporation company co co. strategy strategies group
institute center centre church network project trade chamber federation committee board county city police sheriff
sheriffs bureau agency services service commission hospital hospitals health pharma pharmacy pharmacies botanicals
wholesalers missouri mo america american national state states university college school schools district organization
organizations club caucus conference fund trust bank farm farms farmers cannabis hemp marijuana dispensary dispensaries
wellness law legal attorneys lawyers prosecuting defenders aclu naacp vfw legion veterans partners consulting solutions
industries holdings enterprises collective cooperative labs laboratories care clinic medical ministries action advocates
advocacy initiative team works brewing distributors distributing beverage beverages petroleum convenience retailers
grocers municipal metro authority administration public council citizens families parents kids children society
products brands supply cultivation growers'''.split())
NAME_TOKEN = re.compile(r"^(?:[A-Z][a-z'’\-]+(?:-[A-Z][a-z'’]+)?|Mc[A-Z][a-z]+|Mac[A-Z][a-z]+|O'[A-Z][a-z]+|[A-Z]\.?|"
                        r"(?:Jr|Sr|II|III|IV)\.?)$")
US_STATES = {'missouri', 'kansas', 'illinois', 'arkansas', 'iowa', 'oklahoma', 'kentucky', 'tennessee', 'nebraska',
             'mo', 'ks', 'il', 'ar', 'ia', 'ok', 'ky', 'tn', 'ne'}


def today():
    return date.today().isoformat()


def iso(text):
    """'1/13/2026' -> '2026-01-13'; anything else unchanged."""
    return mv.parse_date(text) or (text or '')


class Deadline:
    def __init__(self, seconds):
        self.end = time.time() + seconds

    def over(self):
        return time.time() > self.end


# ---- names ----------------------------------------------------------------------------------------------------------

def norm(name):
    """Lower-case name for matching: '&' -> 'and', Assn./Assoc. -> association, no punctuation, parenthesised
    acronyms and company suffixes dropped."""
    s = (name or '').lower().replace('&', ' and ')
    s = re.sub(r'\([^)]*\)', ' ', s)
    s = re.sub(r'\bassn\b\.?|\bassoc\b\.?', 'association', s)
    s = re.sub(r'[^a-z0-9 ]+', ' ', s)
    s = re.sub(r'\b(the|inc|incorporated|llc|l l c|corp|corporation|co|company|ltd|pllc|pc|lp|llp)\b', ' ', s)
    return ' '.join(s.split())


def same_org(a, b):
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return False
    if na == nb or na.replace(' ', '') == nb.replace(' ', ''):
        return True
    short, long_ = sorted((na, nb), key=len)
    return len(short) >= 8 and re.search(rf'\b{re.escape(short)}\b', long_) is not None


def person_key(name):
    toks = [t for t in re.sub(r'[^a-z ]+', ' ', (name or '').lower()).split() if t not in ('jr', 'sr', 'ii', 'iii', 'iv')]
    return (toks[0], toks[-1]) if len(toks) >= 2 else tuple(toks)


def looks_like_person(text):
    toks = text.replace(',', ' ').split()
    if not 2 <= len(toks) <= 5:
        return False
    if any(t.lower().strip('.') in ORG_WORDS or t.lower() in ORG_WORDS for t in toks):
        return False
    return all(NAME_TOKEN.match(t) for t in toks)


# ---- the bill summary's testimony lists -----------------------------------------------------------------------------

def committee_of(summary):
    m = re.search(r'COMMITTEE ACTION:.*?by\s+the\s+(?:Standing\s+|Special\s+|Select\s+|Interim\s+)?Committee\s+on\s+(.+?)'
                  r'(?:\s+by\s+a\s+vote|\.\s)', ' '.join(summary.split()), re.S)
    return m.group(1).strip() if m else ''


def testimony_lists(summary):
    """[(position word, appearance, [entries])] from a bill summary's text."""
    text = summary.replace('\f', '\n')
    out = []
    for m in TESTIFYING.finditer(text):
        body = ' '.join(m.group(3).split())
        body = re.sub(r'(\w)- (\w)', r'\1-\2', body).strip().rstrip('.').strip()
        entries = []
        for part in body.split(';'):
            p = re.sub(r'^(?:and\s+)?(?:the\s+)?', '', part.strip(), flags=re.I).strip().rstrip('.').strip()
            if p:
                entries.append(p)
        appearance = ' '.join((m.group(1) or '').split()).capitalize() or 'Testified (manner not stated)'
        out.append((m.group(2).lower(), appearance, entries, m.group(0).split(' were ')[0].split(' was ')[0].strip()))
    return out


# ---- witness appearance forms ---------------------------------------------------------------------------------------

FORM_SPLIT = re.compile(r'(?=^[ \t]*MISSOURI HOUSE OF REPRESENTATIVES[ \t]*\n[ \t]*WITNESS APPEARANCE FORM)', re.M)
KINDS = {'INDIVIDUAL:': 'Individual', 'BUSINESS/ORGANIZATION:': 'Business/organization',
         'REGISTERED LOBBYIST:': 'Registered lobbyist'}
LABELS = ('BILL NUMBER:', 'DATE:', 'COMMITTEE:', 'WITNESS NAME:', 'PHONE NUMBER:', 'BUSINESS/ORGANIZATION NAME:',
          'REPRESENTING:', 'TITLE:', 'ADDRESS:', 'CITY:', 'STATE:', 'ZIP:', 'EMAIL:', 'ATTENDANCE:', 'SUBMIT DATE:')
FIELD = {'BILL NUMBER:': 'bill', 'DATE:': 'date', 'COMMITTEE:': 'committee', 'WITNESS NAME:': 'name',
         'PHONE NUMBER:': 'phone', 'BUSINESS/ORGANIZATION NAME:': 'organization', 'REPRESENTING:': 'organization',
         'TITLE:': 'title', 'ADDRESS:': 'address', 'CITY:': 'city', 'STATE:': 'state', 'ZIP:': 'zip', 'EMAIL:': 'email',
         'ATTENDANCE:': 'attendance', 'SUBMIT DATE:': 'submit_date'}
LABEL_RE = re.compile('|'.join(re.escape(x) for x in sorted(LABELS, key=len, reverse=True)))


def _label_line(line):
    found = [(m.start(), m.group(0)) for m in LABEL_RE.finditer(line)]
    rest = LABEL_RE.sub('', line).strip()
    return found if found and not rest else None


def _values(labels, line):
    """Split a value line under its label line: each run of text (cut at two or more spaces) goes to the label whose
    column it starts nearest to the right of."""
    out = {}
    for m in re.finditer(r'\S+(?: \S+)*', line):
        start = m.start()
        lab = [x for x in labels if x[0] <= start + 3]
        key = (lab[-1] if lab else labels[0])[1]
        out[key] = (out.get(key, '') + ' ' + m.group(0)).strip()
    return out


def parse_forms(text):
    """Every witness appearance form in a forms PDF's layout text."""
    forms = []
    for chunk in FORM_SPLIT.split(text.replace('\f', '\n')):
        if 'WITNESS APPEARANCE FORM' not in chunk:
            continue
        lines = chunk.split('\n')
        rec, kind = {}, None
        end = next((i for i, ln in enumerate(lines) if 'PUBLIC RECORD UNDER' in ln), len(lines))
        for i, ln in enumerate(lines[:end]):
            s = ln.strip()
            if s in KINDS:
                kind = KINDS[s]
                continue
            labels = _label_line(ln)
            if not labels:
                continue
            nxt = lines[i + 1] if i + 1 < end else ''
            if _label_line(nxt) or nxt.strip() in KINDS or 'PUBLIC RECORD UNDER' in nxt:
                nxt = ''
            vals = _values(labels, nxt) if nxt.strip() else {}
            for _, lab in labels:
                key = FIELD[lab]
                if vals.get(lab):
                    rec[key] = vals[lab]
                elif key not in rec:
                    rec[key] = ''
        if not rec.get('name') and not rec.get('organization'):
            continue
        rec['witness_type'] = kind or ''
        forms.append(rec)
    return forms


def form_for(entry_org, entry_person, forms):
    """The forms that match a summary entry: by organization, else by the witness's name."""
    hits = [f for f in forms if f.get('organization') and same_org(entry_org, f['organization'])] if entry_org else []
    if not hits and entry_person:
        k = person_key(entry_person)
        hits = [f for f in forms if f.get('name') and person_key(f['name']) == k]
    return hits


# ---- one bill -------------------------------------------------------------------------------------------------------

def classify(entry, forms):
    """(organization or None, witness name or None, matching forms) for one summary entry."""
    if LEGISLATOR.match(entry):
        return None, None, []
    left, sep, right = entry.partition(', ')
    if sep and right.lower().strip('. ') not in US_STATES:
        right = re.sub(r'^and\s+', '', right).strip()
        named = form_for(None, left, forms)
        if looks_like_person(left) or any(f.get('witness_type') != 'Individual' for f in named):
            by_org = form_for(right, None, forms)
            both = [x for x in by_org if person_key(x.get('name')) == person_key(left)]
            return right, left, both or by_org
        return entry, None, form_for(left, None, forms) + form_for(right, None, forms)
    by_org = form_for(entry, None, forms)
    if by_org:
        return entry, None, by_org
    by_name = form_for(None, entry, forms)
    if by_name:
        if all(f.get('witness_type') == 'Individual' or not f.get('organization') for f in by_name):
            return None, entry, []  # the form says this person came for themselves
        return by_name[0]['organization'], entry, by_name
    if looks_like_person(entry):
        return None, entry, []
    return entry, None, []


def bill_records(bill, summary_text, summary, forms, form_urls, session):
    """Position records for one bill from its committee summary text and its witness forms."""
    committee = committee_of(summary_text)
    hearings = [h for h in bill.get('hearings', []) if committee and same_org(h.get('committee'), committee)]
    dates = sorted({h['date'] for h in hearings if h.get('date')})
    out, by_key = [], {}
    for word, appearance, entries, said in testimony_lists(summary_text):
        for entry in entries:
            org, person, matched = classify(entry, forms)
            if not org:
                continue
            key = (norm(org), word)
            rec = by_key.get(key)
            if not rec:
                rec = {'organization': org, 'bill': bill['bill'], 'bill_title': bill.get('title', ''),
                       'short_title': bill.get('short_title', ''),
                       'topic': bill.get('topic') or topic_of(bill.get('title', '')), 'position': POSITION[word],
                       'position_as_filed': said, 'appearance': appearance,
                       'position_dates': ', '.join(sorted({iso(f['date']) for f in matched if f.get('date')})) or ', '.join(dates),
                       'committee': committee, 'hearings': hearings, 'listed_in_summary_as': entry,
                       'summary_version': summary.get('name', ''), 'summary_lr_number': summary.get('lr', ''),
                       'organization_on_form': '', 'witnesses': [], 'session': session,
                       'source': {'name': SUMMARY_SOURCE, 'url': summary['url']},
                       'witness_forms': form_urls, 'bill_xml': bill.get('zip', '')}
                by_key[key] = rec
                out.append(rec)
            if matched and not rec['organization_on_form']:
                rec['organization_on_form'] = next((f['organization'] for f in matched if f.get('organization')), '')
            seen = {(w.get('name') or '').upper() for w in rec['witnesses']}
            for f in matched:
                if (f.get('name') or '').upper() not in seen:
                    rec['witnesses'].append({k: f.get(k, '') for k in ('name', 'title', 'witness_type',
                                                                      'city', 'state', 'attendance',
                                                                      'submit_date', 'date', 'committee')})
                    seen.add((f.get('name') or '').upper())
            if person and person.upper() not in seen and not matched:
                rec['witnesses'].append({'name': person})
    return out


def forms_without_position(forms, positions):
    """Organizations on the forms that the summary does not list (written or online testimony)."""
    named = [p.get('organization_on_form') or p['organization'] for p in positions]
    return sorted({f['organization'] for f in forms if f.get('organization') and f.get('witness_type') != 'Individual'
                   and not any(same_org(f['organization'], n) for n in named)})


# ---- the session zips -----------------------------------------------------------------------------------------------

def read_bill_xml(el):
    long_t = mv._text(el, 'Title', 'LongTitle') or ''
    short_t = mv._text(el, 'Title', 'ShortTitle') or ''
    bill = mv.bill_number(mv._text(el, 'BillNumber'), mv._text(el, 'CurrentBillString'))
    if not bill:
        return None
    summaries = [{'url': mv._text(s, 'SummaryTextLink'), 'name': mv._text(s, 'DocumentName') or '',
                  'code': mv._text(s, 'VersionTypeCode') or '', 'lr': mv._text(s, 'LRNumber') or ''}
                 for s in el if mv._local(s.tag) == 'BillSummary' and mv._text(s, 'SummaryTextLink')]
    witness = [{'url': mv._text(w, 'WitnessFormsLink'),
                'description': mv._text(w, 'WitnessFormLinkDescription') or mv._text(w, 'WitnessFormsLinkDescription') or ''}
               for w in el if mv._local(w.tag) == 'Witness' and mv._text(w, 'WitnessFormsLink')]
    hearings = [{'committee': mv._text(h, 'CommitteeName') or mv._text(h, 'CommName') or '',
                 'date': mv.parse_date(mv._text(h, 'NoticeDate')) or '', 'location': mv._text(h, 'Location') or '',
                 'time': mv._text(h, 'AltTime') or '', 'comments': mv._text(h, 'Comments') or ''}
                for h in el if mv._local(h.tag) == 'Hearings']
    return {'bill': bill, 'title': long_t or short_t, 'short_title': short_t, 'summaries': summaries,
            'witness': witness, 'hearings': hearings}


def zip_bills(raw, wanted=()):
    """Cannabis bills (or bills in wanted) from one session zip."""
    out = {}
    z = zipfile.ZipFile(io.BytesIO(raw))
    for info in z.infolist():
        if not info.filename.lower().endswith('.xml'):
            continue
        try:
            root = ET.fromstring(z.read(info))
        except ET.ParseError:
            continue
        for el in ([root] if mv._local(root.tag) == 'BillInformation' else
                   [e for e in root.iter() if mv._local(e.tag) == 'BillInformation']):
            b = read_bill_xml(el)
            if b and (CANNABIS.search(f"{b['title']} {b['short_title']}") or b['bill'] in wanted) and b['bill'] not in out:
                out[b['bill']] = b
    return list(out.values())


def committee_summaries(bill):
    """The summaries of the committee version: the only one that prints who testified."""
    return [s for s in bill['summaries'] if s['code'] in ('HC', 'C', 'HCS') or 'committee' in s['name'].lower()
            or re.search(r'C\.pdf$', s['url'] or '')]


def _bill_key(b):
    m = re.match(r'([A-Z]+)\s*(\d+)', b['bill'])
    return (m.group(1), int(m.group(2))) if m else (b['bill'], 0)


def positions(fetcher=None, budget=BUDGET):
    f = fetcher or Fetcher(delay=2)
    deadline = Deadline(budget)
    notes = [{'source': 'Missouri Senate witness registrations', 'url': SENATE_LOGIN, 'checked_on': '2026-12-21',
              'result': 'not used: the Senate Witness System is behind a login and the Senate publishes no witness '
                        'list for its hearings'}]
    known = {}
    if VOTES_FILE.exists():
        for b in json.loads(VOTES_FILE.read_text(encoding='utf-8')).get('bills', []):
            known.setdefault(b.get('session_name', ''), {})[b.get('bill_number')] = b
    try:  # the bill pages on house.mo.gov: asked once so the robots.txt refusal is on record
        f.get(HOUSE_BILL_PAGE.format(bill='HB2641', year=2026))
    except Exception:  # noqa: BLE001  logged by the Fetcher
        pass
    try:
        sessions = mv.past_sessions(f.get(mv.PAST).decode('utf-8', 'replace'), from_year=FROM_YEAR)
    except Exception as e:  # noqa: BLE001
        return None, f.log + notes + [{'url': mv.PAST, 'tried_on': today(), 'result': f'failed: {e}'}]
    sessions = [s for s in sessions if 'regular' in s[0].lower()]
    out, extra, zips_read = [], [], 0
    for label, _year, zurl in sessions:
        if deadline.over():
            extra.append({'url': zurl, 'tried_on': today(), 'result': 'not read: time budget used up'})
            continue
        try:
            bills = zip_bills(f.get(zurl), wanted=set(known.get(label, {})))
        except Exception as e:  # noqa: BLE001
            extra.append({'url': zurl, 'tried_on': today(), 'result': f'failed: {e}'})
            continue
        zips_read += 1
        for bill in sorted(bills, key=_bill_key):
            bill['zip'] = zurl
            vb = known.get(label, {}).get(bill['bill'])
            if vb and vb.get('topic'):
                bill['topic'] = vb['topic']
            for summary in committee_summaries(bill):
                if deadline.over():
                    extra.append({'url': summary['url'], 'tried_on': today(), 'result': 'not read: time budget used up'})
                    continue
                try:
                    text = mv.pdf_text(f.get(summary['url']))
                except Exception as e:  # noqa: BLE001
                    extra.append({'url': summary['url'], 'tried_on': today(), 'result': f'failed: {e}'})
                    continue
                if not testimony_lists(text):
                    extra.append({'url': summary['url'], 'read_on': today(), 'result': 'no testimony list printed'})
                    continue
                forms = []
                for w in bill['witness']:
                    if deadline.over():
                        extra.append({'url': w['url'], 'tried_on': today(), 'result': 'not read: time budget used up'})
                        continue
                    try:
                        forms += parse_forms(mv.pdf_text(f.get(w['url'])))
                    except Exception as e:  # noqa: BLE001
                        extra.append({'url': w['url'], 'tried_on': today(), 'result': f'failed: {e}'})
                rows = bill_records(bill, text, summary, forms, [w['url'] for w in bill['witness']], label)
                out.extend(rows)
                missing = forms_without_position(forms, rows)
                extra.append({'url': summary['url'], 'read_on': today(),
                              'result': f'{bill["bill"]}: {len(rows)} organizations; {len(forms)} witness forms'
                                        + (f'; {len(missing)} organizations on forms only (no position printed): '
                                           + '; '.join(missing) if missing else '')})
    attempts = f.log + notes + extra
    if not zips_read:  # no session's bills could be read: the runner keeps the previous data
        return None, attempts
    return out, attempts


if __name__ == '__main__':
    rows, log = positions()
    print(json.dumps({'positions': rows, 'attempts': log}, indent=1)[:20000])

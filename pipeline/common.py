"""Shared paths, the normalized row shape and text helpers for the source pipeline."""
import json
import re
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / 'pipeline/registry.json'
CACHE = ROOT / '.pipeline-cache'          # raw downloads; never committed
RAW = CACHE / 'raw'
FETCH_LOG = ROOT / 'data/sources/pipeline/_fetch-log.json'  # committed: status only, no row data
SNAPSHOTS = ROOT / 'data/sources/pipeline'  # normalized, business-only snapshots; committed
OUTPUT = ROOT / 'data/state-retail-locations.json'
COVERAGE_JSON = ROOT / 'data/pipeline-coverage.json'
COVERAGE_MD = ROOT / 'architecture/PIPELINE_COVERAGE.md'
SOURCES_DIR = ROOT / 'pipeline/sources'    # one file per state: {"state": "CO", "sources": [...]}
NORMALIZED = CACHE / 'normalized'           # this run's licensee rows; never committed
PRIVATE = CACHE / 'private'                 # owner and contact details for the private CRM; never committed
LEDGERS = ROOT / 'data/licensees'           # one file per state; records are never deleted
GEOCACHE = ROOT / 'data/sources/geocode-cache.json'
LICENSEE_COVERAGE_JSON = ROOT / 'data/licensee-coverage.json'
LICENSEE_COVERAGE_MD = ROOT / 'architecture/LICENSEE_COVERAGE.md'

# The only fields a normalized row may carry. Anything a source publishes beyond these
# (owner and contact names, equity categories, internal notes) is dropped on purpose.
FIELDS = ('name', 'licensee', 'address', 'street', 'city', 'state', 'zip', 'county', 'phone', 'website',
          'license_number', 'license_type', 'status', 'lat', 'lon', 'opened')

EVIDENCE_LEVELS = {
    'regulator-list': "Listed by the state or national regulator's own published list on the date retrieved.",
    'regulator-open-data': "Listed in the regulator's own open-data export on the date retrieved.",
    'official-portal': "Listed on the government's official open-data portal, attributed to the regulator.",
    'business-own-page': "Stated on the business's own website; not a license verification.",
    'trade-show': 'Exhibited or sponsored at a cannabis trade show (owner rule: counts as cannabis-adjacent).',
    'local-semi-legitimate': 'A local source with limited standing (for example a souvenir-seed booth or appointment-only wholesaler), listed with this label.',
}


def load_json(path, default=None):
    path = Path(path)
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding='utf-8'))


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')


def registry():
    """registry.json plus every per-state file in pipeline/sources/ (so mining one state never
    touches another state's sources)."""
    reg = load_json(REGISTRY)
    if SOURCES_DIR.exists():
        for path in sorted(SOURCES_DIR.glob('*.json')):
            reg['sources'].extend(load_json(path)['sources'])
    return reg


# --- Licensee lists (every license type, active and inactive) -------------------------------
# A licensee row may carry these fields plus "extra": every other column the regulator publishes
# about the business. Columns about individual people (owner and contact names, personal email,
# cell numbers) are listed per source under "private" and go only to .pipeline-cache/private/,
# which the private CRM reads; they never reach a committed file or the public site.
LICENSEE_FIELDS = ('name', 'licensee', 'dba', 'address', 'street', 'street2', 'city', 'state', 'zip', 'county',
                   'phone', 'website', 'license_number', 'license_type', 'status', 'status_date', 'issued',
                   'expires', 'ein', 'business_structure', 'lat', 'lon', 'opened')
PRIVATE_FIELDS = ('owners', 'contact', 'email', 'cell')
# The directory's categories. Licensees fall in the first five or the last two; the rest come from
# other official registries (bar, courts, IRS exempt organizations, trade-show exhibitor lists).
CATEGORIES = {
    'dispensary': 'Dispensaries', 'cultivator': 'Cultivators', 'processor': 'Processors and manufacturers',
    'testing-lab': 'Testing labs', 'delivery': 'Delivery', 'medical-doctor': 'Medical card doctors',
    'lawyer': 'Cannabis lawyers', 'expungement': 'Expungement help', 'advocacy': 'Advocacy groups and nonprofits',
    'trade-association': 'Trade associations', 'ancillary': 'Ancillary businesses', 'events-media': 'Events and media',
    'distribution': 'Transport and distribution', 'other-license': 'Other license types',
}
# Default license type -> category, first match wins; a source may give its own "category_rules".
CATEGORY_RULES = [
    (r'test|laborator|\blab\b|analytic|sampl', 'testing-lab'),
    (r'deliver|courier', 'delivery'),
    (r'transport|distribut|wholesal|logistic|warehouse|storage', 'distribution'),
    (r'dispens|retail|store|treatment cent|compassion cent|pharmacy|outlet|sales location|medical cannabis cent', 'dispensary'),
    (r'cultivat|grow|producer|nursery|farm|canopy|plant|harvest|tier [0-9ivx]+|craft|mother', 'cultivator'),
    (r'process|manufactur|product|extract|infus|kitchen|edible|concentrat|packag', 'processor'),
    (r'event|festival', 'events-media'),
]
INACTIVE_STATUS = (r'expir|revok|surrender|clos|inactiv|cancel|suspend|denied|deni|withdr|void|terminat|lapse|'
                   r'not renew|retired|abandon|forfeit|rescind|non-?operational|out of business|deceased')
ACTIVE_STATUS = r'^(active|approved|issued|licensed|operational|open|current|good standing|valid|renew|in effect|conditional|provisional|final|annual|permitted|certified)'
PERSONAL_COLUMN = re.compile(r'owner(?!ship type)|contact|manager|agent|first.?name|last.?name|e-?mail|cell|mobile|'
                             r'principal|officer|member|director|person|applicant name|signator|home|dob|birth|ssn', re.I)


def categories_of(text, rules=None):
    """Every category the text matches, in rule order (the first is the primary one)."""
    out = []
    for pattern, cat in (rules or CATEGORY_RULES):
        if cat not in out and re.search(pattern, text or '', re.I):
            out.append(cat)
    return out or ['other-license']


def category_of(license_type, rules=None):
    return categories_of(license_type, rules)[0]


def is_active(status, active_only_list=False, active_pattern=None, inactive_pattern=None):
    """True, False, or None when the list does not say."""
    text = (status or '').strip().lower()
    if text and re.search(inactive_pattern or INACTIVE_STATUS, text, re.I):
        return False
    if text and re.search(active_pattern or ACTIVE_STATUS, text, re.I):
        return True
    return True if active_only_list else None


def licensee_id(state, license_number=None, name=None, street=None, zipcode=None):
    """Stable public ID. From the license number when there is one, otherwise from name + address."""
    import hashlib
    st = state.lower()
    if license_number:
        key = re.sub(r'[^a-z0-9]+', '-', license_number.lower()).strip('-')
        if key:
            return f'us-{st}-{key}'[:80]
    digest = hashlib.sha1(f'{norm_key(name)}|{norm_key(street)}|{zipcode or ""}'.encode()).hexdigest()[:10]
    return f'us-{st}-x{digest}'


def today():
    return date.today().isoformat()


def plus_days(iso, days):
    return (date.fromisoformat(iso) + timedelta(days=days)).isoformat()


def clean(value):
    """Collapse whitespace; treat blanks, NaN and placeholder dashes as missing."""
    if value is None:
        return None
    if isinstance(value, dict):  # Socrata url objects: {"url": ...}
        value = value.get('url') or value.get('description')
        if value is None:
            return None
    if isinstance(value, float):
        if value != value:  # NaN
            return None
        if value.is_integer():
            value = int(value)
    text = ' '.join(str(value).split())
    if text.lower() in ('', 'nan', 'none', 'null', 'n/a', 'na', '-', '--'):
        return None
    return text


def title_if_shouting(text):
    """Regulators often publish in capitals. Keep mixed case as published; soften all-caps."""
    if not text or not text.isupper() or len(text) < 4:
        return text
    small = {'and', 'of', 'the', 'at', 'in', 'on', 'for', 'llc', 'inc', 'ltd', 'co', 'dba'}
    words = []
    parts = text.lower().split(' ')
    for i, w in enumerate(parts):
        nxt = parts[i + 1] if i + 1 < len(parts) else ''
        if w in ('us', 'sr', 'cr') and (nxt[:1].isdigit() or nxt in ('route', 'rte', 'rt', 'hwy', 'highway')):
            words.append(w.upper())  # US Route 60, SR 7, CR 12
        elif w in ('llc', 'inc', 'ltd', 'lp', 'llp', 'pllc'):
            words.append(w.upper() if w != 'inc' else 'Inc')
        elif re.fullmatch(r'(n|s|e|w|ne|nw|se|sw|ii|iii|iv|vi|vii|viii)', w):
            words.append(w.upper())
        elif re.fullmatch(r'[a-z]{2}-\d+[a-z]?', w):  # route numbers: US-46, NJ-66
            words.append(w.upper())
        elif re.fullmatch(r'\d+(st|nd|rd|th)', w):
            words.append(w)
        elif i and w in small:
            words.append(w)
        else:
            words.append(w[:1].upper() + w[1:])
    return ' '.join(words)


def norm_key(text):
    """A loose comparison key: lower case, letters and digits only, common words folded."""
    if not text:
        return ''
    t = text.lower()
    t = re.sub(r'\b(street)\b', 'st', t)
    t = re.sub(r'\b(avenue)\b', 'ave', t)
    t = re.sub(r'\b(road)\b', 'rd', t)
    t = re.sub(r'\b(boulevard)\b', 'blvd', t)
    t = re.sub(r'\b(drive)\b', 'dr', t)
    t = re.sub(r'\b(highway)\b', 'hwy', t)
    t = re.sub(r'\b(suite|ste|unit|#)\b.*$', '', t)
    t = re.sub(r'\b(llc|inc|ltd|co|corp|company|dba|the)\b', '', t)
    return re.sub(r'[^a-z0-9]', '', t)


def phone(text):
    text = clean(text)
    if not text:
        return None
    digits = re.sub(r'\D', '', text)
    if len(digits) == 11 and digits.startswith('1'):
        digits = digits[1:]
    if len(digits) == 10:
        return f'({digits[:3]}) {digits[3:6]}-{digits[6:]}'
    return text


def website(text):
    text = clean(text)
    if not text or ' ' in text or '.' not in text or '@' in text:
        return None
    if not re.match(r'https?://', text, re.I):
        text = 'https://' + text.lstrip('/')
    return text


def zip5(text):
    text = clean(text)
    if not text:
        return None
    m = re.match(r'(\d{5})', text.zfill(5) if text.isdigit() and len(text) < 5 else text)
    return m.group(1) if m else text

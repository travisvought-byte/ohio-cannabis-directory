"""Read the free-text store hours on a state's dispensary map into a weekly schedule.

The Ohio Division of Cannabis Control's map gives each store's hours as typed text
("M-Sat: 10AM-7PM Sun: Closed"). The dispensary finder shows that text as it is and,
where every day reads cleanly, also says whether the store is open now. Nothing here
adds an hour the source did not give: a day whose text is unclear (for example
"Drive-Thru ONLY" or "Online & Pick-up only") stays unknown, and a schedule with any
unknown day is still published, but the finder only says "open now" for days it could read.

week() returns seven entries indexed like JavaScript's Date.getDay() (0 = Sunday):
None for a day the text does not settle, [] for closed, or [[open, close], ...] in
minutes after midnight, local store time.
"""
import re

# Longest names first so "SUN" is not read as "S" and "THU" not as "TH" plus "U".
_DAYS = [('TUEE', 1), ('TUES', 1), ('TUE', 1), ('TU', 1), ('MON', 0), ('WED', 2), ('THUR', 3), ('THU', 3), ('TH', 3),
         ('FRI', 4), ('SAT', 5), ('SUN', 6), ('M', 0), ('W', 2), ('F', 4), ('S', 5)]
_DAY = '(' + '|'.join(name for name, _ in _DAYS) + r')(?![A-Z])'
_SPEC = re.compile(r'(?<![A-Z])' + _DAY + r'(?:\s*-\s*' + _DAY + r')?\s*:?')
_TIME = r'(\d{1,2})(?::(\d{2}))?\s*(AM|PM)?'
_RANGE = re.compile(_TIME + r'\s*-?\s*' + _TIME)
_INDEX = dict(_DAYS)


def _minutes(hour, minute, meridiem, default):
    hour, minute = int(hour), int(minute or 0)
    if hour > 12 or minute > 59:
        return None
    meridiem = meridiem or default
    if meridiem == 'AM':
        hour = 0 if hour == 12 else hour
    else:
        hour = 12 if hour == 12 else hour + 12
    return hour * 60 + minute


def _value(text):
    """One day group's hours: [] closed, [[open, close]] or None when unclear."""
    if 'ONLY' in text:
        return None
    if 'CLOSED' in text:
        return []
    m = _RANGE.search(text)
    if not m:
        return None
    h1, m1, ap1, h2, m2, ap2 = m.groups()
    if not ap2:
        return None
    close = _minutes(h2, m2, ap2, ap2)
    # "10-5PM": an opening hour typed without AM or PM is morning from 7 to 11 and afternoon otherwise.
    start = _minutes(h1, m1, ap1, 'AM' if 7 <= int(h1) <= 11 else 'PM')
    if start is None or close is None or close <= start:
        return None
    return [[start, close]]


def week(text):
    """Seven days, Sunday first, or None when the text names no day the parser can read."""
    if not text or not str(text).strip():
        return None
    s = str(text).upper().replace('\u2013', '-').replace('\u2014', '-')
    specs = list(_SPEC.finditer(s))
    if not specs:
        return None
    days = [None] * 7  # Monday first while parsing
    seen = False
    for i, spec in enumerate(specs):
        end = specs[i + 1].start() if i + 1 < len(specs) else len(s)
        value = _value(s[spec.end():end])
        first = _INDEX[spec.group(1)]
        last = _INDEX[spec.group(2)] if spec.group(2) else first
        # A lone "S" after a weekday range is Saturday; "S" never stands for Sunday in these strings.
        span = [(first + k) % 7 for k in range(((last - first) % 7) + 1)]
        for d in span:
            days[d] = value
        seen = True
    if not seen:
        return None
    # Sunday first, like Date.getDay().
    return [days[6]] + days[:6]


def complete(schedule):
    """True when every day of the week was read."""
    return bool(schedule) and all(d is not None for d in schedule)

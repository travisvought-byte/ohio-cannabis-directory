#!/usr/bin/env python3
"""Desk tool for the license marketplace.

  python3 scripts/license_market.py check MN MICRO-L24-000001     what our copy of the state's list says, and the rule that touches it
  python3 scripts/license_market.py check MN "loonatixz"          the same, by name
  python3 scripts/license_market.py review                        every listing: list status now, days left, anything wrong
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import license_market as lm  # noqa: E402


def check(code, text):
    data, rules = lm.check_data(), lm.load_rules()
    code = code.upper()
    if code in rules:
        print(f'{code}: {rules[code]["headline"]}\n')
    if code not in data:
        print('No copy of this state’s list. Check with', rules[code]['regulator']['url'] if code in rules else 'the regulator')
        return 1
    d, want = data[code], lm.norm(text)
    rows = [r for r in d['rows'] if r[0] and lm.norm(r[0]) == want] or [r for r in d['rows'] if all(w in f'{r[1]} {r[2]}'.lower() for w in text.lower().split())]
    for r in rows[:20]:
        o = dict(zip(d['fields'], r))
        src = d['sources'][o['source']]
        print('\n'.join(f'  {k}: {v}' for k, v in o.items() if v not in ('', [], None) and k != 'source'))
        print(f'  list: {src["title"]}, copied {src["on"]}\n  {src["url"]}')
        print(''.join(f'  ! {lm.FLAGS[f]}\n' for f in o['flags']))
    print(f'{len(rows)} match(es)')
    return 0 if rows else 1


def review():
    data, checks = lm.load_market(), lm.check_data()
    for x in data['listings']:
        left = (date.fromisoformat(x['until']) - date.today()).days
        print(f'{x["id"]}: {x["status"]}, state list {lm.list_now(x, checks) or "check by hand"}, {left} days left' + ('  <- ask the holder to confirm again' if x['status'] == 'live' and left < 10 else ''))
    print(f'{len(data["listings"])} listing(s), {len(data["brokers"])} broker(s)')
    return 0


if __name__ == '__main__':
    a = sys.argv[1:]
    sys.exit(check(a[1], ' '.join(a[2:])) if a[:1] == ['check'] and len(a) > 2 else review() if a[:1] == ['review'] else print(__doc__))

"""Print each downloaded source's column names, row count and the values in its license
type and status columns, to write or fix a registry mapping. Prints no row contents beyond
those category counts, because Actions logs are public and some lists name people.

Run: python -m pipeline.probe [--only ID_OR_STATE ...]
"""
import argparse
from collections import Counter

from pipeline.common import FETCH_LOG, RAW, clean, load_json, registry
from pipeline.normalize import column, read_raw

CATEGORY_HINTS = ('type', 'status', 'class', 'category', 'activity', 'purpose', 'designation', 'kind', 'endorsement')


def workbook_sheets(source):
    """An Excel download's sheet names and row counts (a regulator may publish more lists in one
    workbook than the sheet the source reads). Names and counts only, no cell contents."""
    spec = source['fetch']
    if (spec['then'] if spec['method'] == 'page-link' else spec['method']) != 'xlsx':
        return
    import pandas as pd
    try:
        book = pd.read_excel(RAW / f'{source["id"]}.xlsx', sheet_name=None, header=None, dtype=object)
    except Exception as err:  # noqa: BLE001
        print(f'   sheets: cannot list ({err})')
        return
    print(f'   sheets: {[(name, len(frame)) for name, frame in book.items()]}')


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', nargs='*')
    args = ap.parse_args(argv)
    log = load_json(FETCH_LOG, {})
    wanted = {o.upper() for o in (args.only or [])}
    for s in registry()['sources']:
        if wanted and s['id'].upper() not in wanted and s['jurisdiction'].upper() not in wanted:
            continue
        if s['fetch']['method'] == 'manual' or s['id'] not in log:
            continue
        try:
            rows = read_raw(s)
        except Exception as err:  # noqa: BLE001
            print(f'== {s["id"]}: cannot read ({err})')
            continue
        cols = list(rows[0]) if rows else []
        print(f'== {s["id"]}: {len(rows)} rows; columns: {cols}')
        workbook_sheets(s)
        for c in cols:
            if any(h in str(c).lower() for h in CATEGORY_HINTS):
                print(f'   {c}: {dict(Counter(clean(column(r, c)) or "(blank)" for r in rows).most_common(15))}')


if __name__ == '__main__':
    main()

"""Officers, directors and trustees of the Ohio groups on the record (data/on-the-record.json), from each group's
latest Form 990 in the IRS's own e-file releases. Writes data/on-the-record-boards.json; build_on_the_record.py
shows the lists. Owner direction, December 12, 2026. Run in GitHub Actions (.github/workflows/bill-positions.yml).

A return that can't be read is recorded as an attempt, and the last good list is kept with its own date."""
import json
import sys
from pathlib import Path

from pipeline.bill_positions import IRS, TODAY, officers_from_990

ROOT = Path(__file__).resolve().parent.parent
RECORD = ROOT / 'data' / 'on-the-record.json'
OUT = ROOT / 'data' / 'on-the-record-boards.json'


def run():
    record = json.loads(RECORD.read_text(encoding='utf-8'))
    old = json.loads(OUT.read_text(encoding='utf-8')) if OUT.exists() else {'boards': {}}
    boards, tally = {}, {}
    for org in record['nonprofit_filings']:
        ein = org['ein'].replace('-', '')
        prev = old['boards'].get(ein)
        entry = {'label': org['label'], 'ein': org['ein'], 'tried_on': TODAY}
        try:
            filing = IRS.latest(ein)
            if not filing:
                raise RuntimeError('no e-filed return in the IRS files for the last three years')
            got = officers_from_990(IRS.xml(filing))
            if not got['people']:
                raise RuntimeError('return lists no officers, directors or trustees')
            entry.update(got, object_id=filing['OBJECT_ID'], tax_period=filing.get('TAX_PERIOD', ''),
                         source=filing.get('_zip') or IRS.zip_url(filing), read_on=TODAY)
            result = 'people listed'
        except Exception as e:  # keep the last good list; record the attempt
            result = f'failed: {e}'
            if prev and prev.get('people'):
                entry = dict(prev, last_attempt={'tried_on': TODAY, 'result': result})
            else:
                entry['result'] = result
        boards[ein] = entry
        tally[result] = tally.get(result, 0) + 1
    OUT.write_text(json.dumps({'schema_version': 1, 'checked_on': TODAY,
                               'source': 'IRS Form 990 Series Downloads (apps.irs.gov/pub/epostcard/990/xml/), Part VII Section A '
                                         'or the officer list of Form 990-EZ or 990-PF, latest return on file',
                               'boards': boards}, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps(tally))
    return 0


if __name__ == '__main__':
    sys.exit(run())

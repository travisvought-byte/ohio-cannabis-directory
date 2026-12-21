"""Temporary: run the new Word reader on real California analyses of cannabis bills (newest session only)."""
import sys, json, time, importlib.util, collections
sys.path.insert(0, 'main')
import pipeline  # noqa
spec = importlib.util.spec_from_file_location('pipeline.positions_ca', 'tools/positions_ca_new.py')
ca = importlib.util.module_from_spec(spec); sys.modules['pipeline.positions_ca'] = ca; spec.loader.exec_module(ca)
from pipeline.votes_common import Fetcher
rec = json.load(open('main/data/state-votes/CA.json'))
bills = {b['bill_id']: b for b in rec['bills'] if b.get('bill_id')}
names = {b.get('session_name') for b in bills.values()}
s = sorted((s for s in rec['sessions'] if s.get('archive') and s.get('session_name') in names), key=lambda s: s.get('year_start') or 0)[-1]
sb = {k: b for k, b in bills.items() if b.get('session_name') == s['session_name']}
print(s['session_name'], s['archive'], len(sb))
out, info = ca.read_session(Fetcher(delay=1.0), s['archive'], ca.DEFAULT_COLUMNS, sb, time.time() + 900)
print(json.dumps(info)[:1500])
print('positions', len(out), collections.Counter(r['position'] for r in out))
for r in out[:12]:
    print(json.dumps(r)[:400])

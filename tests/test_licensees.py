"""Licensee ledgers (pipeline/ledger.py): stable IDs, dedupe, never delete, people fields kept private."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline import check_licensees, geocode, ledger, normalize  # noqa: E402

SOURCE = {
    'id': 'us-co-test', 'jurisdiction': 'CO', 'topic': 'licensees',
    'map': {'name': 'DBA', 'licensee': 'Licensee', 'street': 'Street', 'city': 'City', 'zip': 'ZIP',
            'license_number': 'License #', 'license_type': 'Type', 'status': 'Status'},
    'private': {'owners': ['Owner Name'], 'email': ['Contact Email']},
}


def row(lic, name='Green Leaf', street='12 Main St', status='Active', kind='Retail Store'):
    return {'DBA': name, 'Licensee': f'{name} LLC', 'Street': street, 'City': 'Denver', 'ZIP': '80202',
            'License #': lic, 'Type': kind, 'Status': status, 'Owner Name': 'Jo Smith', 'Contact Email': 'jo@example.com',
            'Canopy': '5,000 sq ft'}


def pull(rows, on):
    return {'source_id': 'us-co-test', 'retrieved_on': on}, [normalize.normalize_licensee(r, SOURCE)[0] for r in rows]


class Normalize(unittest.TestCase):
    def test_people_go_private_and_business_columns_stay(self):
        out, private = normalize.normalize_licensee(row('R-1'), SOURCE)
        self.assertEqual(out['category'], 'dispensary')
        self.assertIs(out['active'], True)
        self.assertEqual(out['extra'], {'Canopy': '5,000 sq ft'})
        self.assertNotIn('Jo Smith', json.dumps(out))
        self.assertNotIn('jo@example.com', json.dumps(out))
        self.assertEqual(private['owners'], ['Jo Smith'])
        self.assertEqual(private['id'], 'us-co-r-1')

    def test_unlisted_people_columns_are_dropped(self):
        r = row('R-1')
        r['Manager Name'] = 'Pat Doe'
        out, _ = normalize.normalize_licensee(r, SOURCE)
        self.assertNotIn('Pat Doe', json.dumps(out))

    def test_status_words(self):
        for status, want in (('Expired', False), ('REVOKED', False), ('Surrendered', False), ('Active', True), ('', None)):
            out, _ = normalize.normalize_licensee(row('R-1', status=status), SOURCE)
            self.assertIs(out['active'], want, status)


class Ledger(unittest.TestCase):
    def fresh(self):
        return {'state': 'CO', 'sources': [], 'records': []}

    def test_add_update_then_inactivate_never_delete(self):
        led = self.fresh()
        snap, rows = pull([row('R-1'), row('R-2', 'Blue Sky', '9 Elm St')], '2026-01-01')
        self.assertEqual(ledger.fold(led, snap, rows)['added'], 2)
        led['sources'] = [{'id': 'us-co-test', 'retrieved_on': '2026-01-01'}]
        snap, rows = pull([row('R-1', name='Green Leaf Too')], '2026-02-01')
        counts = ledger.fold(led, snap, rows)
        self.assertEqual(counts.get('updated'), 1)
        self.assertEqual(counts.get('inactivated'), 1)
        self.assertEqual(len(led['records']), 2)
        gone = next(r for r in led['records'] if r['id'] == 'us-co-r-2')
        self.assertIs(gone['active'], False)
        self.assertIs(gone['on_list'], False)
        self.assertIn('last listed 2026-01-01', gone['status_note'])
        kept = next(r for r in led['records'] if r['id'] == 'us-co-r-1')
        self.assertEqual((kept['first_seen'], kept['last_seen'], kept['name']), ('2026-01-01', '2026-02-01', 'Green Leaf Too'))

    def test_expired_status_marks_inactive(self):
        led = self.fresh()
        snap, rows = pull([row('R-1', status='Expired')], '2026-01-01')
        ledger.fold(led, snap, rows)
        self.assertIs(led['records'][0]['active'], False)

    def test_one_license_at_two_addresses_is_two_records(self):
        led = self.fresh()
        snap, rows = pull([row('RO-1'), row('RO-1', street='50 Oak Ave')], '2026-01-01')
        ledger.fold(led, snap, rows)
        self.assertEqual(len(led['records']), 2)
        self.assertEqual(len({r['id'] for r in led['records']}), 2)
        # The same two rows next week keep their IDs.
        ids = {r['id'] for r in led['records']}
        snap, rows = pull([row('RO-1', street='50 Oak Ave'), row('RO-1')], '2026-01-08')
        ledger.fold(led, snap, rows)
        self.assertEqual({r['id'] for r in led['records']}, ids)

    def test_the_same_pull_twice_changes_nothing_in_any_order(self):
        import random
        base = [row('M-1', street=''), row('M-1', street='4 Oak Ave'), row('M-1', street=''), row('M-1', street='8 Elm St'),
                row('R-9'), row('', name='No Number', street='70 Pine St'), row('', name='No Number', street='70 Pine St')]
        led = self.fresh()
        snap, rows = pull(base, '2026-01-01')
        ledger.fold(led, snap, rows)
        led['sources'] = [{'id': 'us-co-test', 'retrieved_on': '2026-01-01'}]
        first = {r['id']: dict(r) for r in led['records']}
        self.assertEqual(len(first), 4)
        for seed in range(5):
            shuffled = base[:]
            random.Random(seed).shuffle(shuffled)
            snap, rows = pull(shuffled, '2026-01-01')
            counts = ledger.fold(led, snap, rows)
            self.assertNotIn('added', counts, seed)
            self.assertNotIn('updated', counts, seed)
            self.assertEqual({r['id']: r for r in led['records']}, first)

    def test_no_license_number_matches_by_address_and_name(self):
        led = self.fresh()
        snap, rows = pull([row('')], '2026-01-01')
        ledger.fold(led, snap, rows)
        snap, rows = pull([row('', name='Green Leaf Dispensary')], '2026-01-08')
        ledger.fold(led, snap, rows)
        self.assertEqual(len(led['records']), 1)
        self.assertTrue(led['records'][0]['id'].startswith('us-co-x'))

    def test_a_pull_that_suddenly_shrinks_is_held_back(self):
        led = self.fresh()
        snap, rows = pull([row(f'R-{i}', name=f'Shop {i}', street=f'{i} Main St') for i in range(40)], '2026-01-01')
        ledger.fold(led, snap, rows)
        before = copy.deepcopy(led)
        snap, rows = pull([row('R-1', name='Shop 1', street='1 Main St')], '2026-01-08')
        with self.assertRaises(ledger.SuspiciousDrop):
            ledger.fold(led, snap, rows)
        self.assertEqual([r['active'] for r in led['records']], [r['active'] for r in before['records']])


class Geocode(unittest.TestCase):
    def test_only_real_street_addresses_get_pins(self):
        self.assertTrue(geocode.geocodable({'street': '12 Main St', 'zip': '80202', 'state': 'CO'}))
        for street in ('PO Box 12', 'Main St', '', 'P.O. Box 9'):
            self.assertFalse(geocode.geocodable({'street': street, 'zip': '80202', 'state': 'CO'}), street)

    def test_shared_regulator_points_are_treated_as_city_centers(self):
        recs = [{'street': f'{i} Main St', 'city': 'X', 'state': 'CO', 'zip': '80202', 'lat': 39.7, 'lon': -105.0, 'geo': 'regulator'}
                for i in range(1, 4)]
        counts = geocode.apply(recs, {'entries': {}}, online=False)
        self.assertEqual(counts['regulator_centroid_dropped'], 3)
        self.assertTrue(all('lat' not in r for r in recs))


class Committed(unittest.TestCase):
    def test_committed_ledgers_pass_the_checker(self):
        self.assertEqual(check_licensees.main([]), 0)


if __name__ == '__main__':
    unittest.main()

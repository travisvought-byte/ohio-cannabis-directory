"""Licensee ledgers (pipeline/ledger.py): stable IDs, dedupe, never delete, people fields kept private."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline import check_licensees, common, geocode, ledger, normalize  # noqa: E402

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


    def test_dates_states_and_suffixes_as_published_elsewhere(self):
        self.assertEqual(normalize.iso_date('11-23-2026'), '2026-11-23')
        self.assertEqual(normalize.iso_date('1/5/2026'), '2026-01-05')
        self.assertEqual(normalize.iso_date('4/20/24'), '2024-04-20')
        self.assertEqual(common.title_if_shouting('1200 US ROUTE 60'), '1200 US Route 60')
        r = row('R-1')
        r['State'] = 'Illinois'
        out, _ = normalize.normalize_licensee(r, dict(SOURCE, map=dict(SOURCE['map'], state='State')))
        self.assertEqual(out['state'], 'IL')  # an out-of-state registrant keeps its own state
        from pipeline.common import title_if_shouting
        self.assertEqual(title_if_shouting('PETER VASALLO III'), 'Peter Vasallo III')
        self.assertEqual(title_if_shouting('1200 US-46 W'), '1200 US-46 W')

    def test_a_name_that_starts_with_a_number_is_not_a_street(self):
        out, _ = normalize.normalize_licensee(row('R-1', name='295 Dispensary'), SOURCE)
        self.assertEqual((out['name'], out['licensee']), ('295 Dispensary', '295 Dispensary LLC'))
        r = row('R-2', name='1525 Nelson Rd')
        r['Licensee'] = 'Nelson Farms LLC'
        out, _ = normalize.normalize_licensee(r, SOURCE)
        self.assertEqual(out['name'], 'Nelson Farms LLC')

    def test_squarespace_captcha_settings_is_not_a_bot_check(self):
        from pipeline.fetch import bot_check
        self.assertFalse(bot_check('{"captchasettings":{"enabledfordonations":false}}'))
        self.assertFalse(bot_check('<script src="https://www.google.com/recaptcha/api.js"></script><h1>laboratories</h1>'))
        self.assertTrue(bot_check('please complete the captcha to continue'))
        self.assertTrue(bot_check('<script src="/cdn-cgi/challenge-platform/h/b/orchestrate"></script>'))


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

    def test_a_license_listed_twice_keeps_its_current_term(self):
        old, new = row('R-7', status='Expired'), row('R-7', status='Active')
        old['Expires'], new['Expires'] = '2025-06-30', '2027-06-30'
        src = dict(SOURCE, map=dict(SOURCE['map'], expires='Expires'))
        for order in ([old, new], [new, old]):
            led = self.fresh()
            ledger.fold(led, {'source_id': 'us-co-test', 'retrieved_on': '2026-01-01'},
                        [normalize.normalize_licensee(r, src)[0] for r in order])
            self.assertEqual(len(led['records']), 1)
            self.assertEqual((led['records'][0]['status'], led['records'][0]['expires']), ('Active', '2027-06-30'))
            self.assertIs(led['records'][0]['active'], True)

    def test_a_second_list_adds_fields_without_erasing_the_first(self):
        led = self.fresh()
        ledger.fold(led, {'source_id': 'us-co-test', 'retrieved_on': '2026-01-01'},
                    [normalize.normalize_licensee(row('R-3'), SOURCE)[0]])
        other = dict(SOURCE, id='us-co-other', map={'name': 'DBA', 'license_number': 'License #', 'phone': 'Phone'})
        r = {'DBA': 'Green Leaf', 'License #': 'R-3', 'Phone': '303-555-0100', 'Delivery': 'Yes'}
        for _ in range(2):
            ledger.fold(led, {'source_id': 'us-co-other', 'retrieved_on': '2026-01-01'}, [normalize.normalize_licensee(r, other)[0]])
        rec = led['records'][0]
        self.assertEqual((len(led['records']), rec['street'], rec['status'], rec['phone']), (1, '12 Main St', 'Active', '(303) 555-0100'))
        self.assertEqual(rec['extra'], {'Canopy': '5,000 sq ft', 'Delivery': 'Yes'})
        self.assertIs(rec['active'], True)

    def test_a_list_without_coordinates_keeps_another_lists_regulator_pin(self):
        led = self.fresh()
        geo = dict(SOURCE, id='us-co-geo', map=dict(SOURCE['map'], lat='Lat', lon='Lon'))
        r = dict(row('R-9'), Lat='39.7392', Lon='-104.9903')
        ledger.fold(led, {'source_id': 'us-co-geo', 'retrieved_on': '2026-01-01'}, [normalize.normalize_licensee(r, geo)[0]])
        names_only = dict(SOURCE, id='us-co-names', map={'name': 'DBA', 'license_number': 'License #', 'status': 'Status'})
        ledger.fold(led, {'source_id': 'us-co-names', 'retrieved_on': '2026-01-02'},
                    [normalize.normalize_licensee({'DBA': 'Green Leaf', 'License #': 'R-9', 'Status': 'Active'}, names_only)[0]])
        rec = led['records'][0]
        self.assertEqual((rec.get('lat'), rec.get('lon'), rec.get('geo')), (39.7392, -104.9903, 'regulator'))
        moved = dict(r, Street='99 Elm St')
        moved.pop('Lat'), moved.pop('Lon')
        ledger.fold(led, {'source_id': 'us-co-geo', 'retrieved_on': '2026-01-03'}, [normalize.normalize_licensee(moved, geo)[0]])
        self.assertNotIn('lat', led['records'][0], 'a moved address drops the old pin')

    def test_no_license_number_matches_by_address_and_name(self):
        led = self.fresh()
        snap, rows = pull([row('')], '2026-01-01')
        ledger.fold(led, snap, rows)
        snap, rows = pull([row('', name='Green Leaf Dispensary')], '2026-01-08')
        ledger.fold(led, snap, rows)
        self.assertEqual(len(led['records']), 1)
        self.assertTrue(led['records'][0]['id'].startswith('us-co-x'))

    def test_names_sharing_a_town_keep_their_own_records(self):
        # Montana lists only the town, so "Bloom" and "Bloom West" share an address; a loose name
        # match must not let one take the other's record on a rerun.
        led = self.fresh()
        snap, rows = pull([row('', name='Bloom West')], '2026-01-01')
        ledger.fold(led, snap, rows)
        both = [row('', name='Bloom'), row('', name='Bloom West')]
        snap, rows = pull(both, '2026-01-08')
        self.assertEqual(ledger.fold(led, snap, rows), {'added': 1, 'unchanged': 1})
        names = {r['id']: r['name'] for r in led['records']}
        snap, rows = pull(both, '2026-01-15')
        self.assertEqual(ledger.fold(led, snap, rows), {'unchanged': 2})
        self.assertEqual({r['id']: r['name'] for r in led['records']}, names)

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

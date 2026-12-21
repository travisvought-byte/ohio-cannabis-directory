"""Oklahoma votes (pipeline/ok_votes.py): the House's own floor roll call text files. The fixtures are real files from
https://former.okhouse.gov/<NN>LEG/OKH<rcs>.TXT, read December 21, 2026 (line endings normalised): 56LEG RCS 1 (a
motion with no measure), 56LEG RCS 1600 (fourth reading, a vacancy), 57LEG RCS 67 (HB 2612, 2019, medical marijuana),
59LEG RCS 362 (HB 2095, 2023, medical marijuana; action printed on two lines), 59LEG RCS 1501 (suspend rules, no
measure) and 60LEG RCS 1971 (a veto override). No network."""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.ok_votes as ok  # noqa: E402
import vote_pages  # noqa: E402
from pipeline.votes_common import VOTE_TEXTS  # noqa: E402

FIX = ROOT / 'tests' / 'fixtures' / 'ok'


def fx(name):
    return (FIX / name).read_text(encoding='utf-8')


class NotFound(Exception):
    code = 404


class Broken(Exception):
    pass


class FakeFetcher:
    """Serves fixture files at chosen RCS numbers; every other number is 'not found'."""

    def __init__(self, files, broken=()):
        self.files, self.broken, self.asked, self.log = files, set(broken), [], []

    def get(self, url, quiet=False, **kw):
        self.asked.append(url)
        if url in self.broken:
            raise Broken('timed out')
        if url in self.files:
            return self.files[url].encode('utf-8')
        raise NotFound(url)


def url(leg, n):
    return ok.FILE.format(leg=leg, n=n)


class TestParse(unittest.TestCase):
    def setUp(self):
        ok.SKIPPED.clear()
        ok.NOT_READ.clear()
        ok.READ.clear()
        ok.DOWN.clear()

    def test_marijuana_bill(self):
        v = ok.parse_vote(fx('57LEG_OKH00067.txt'))
        self.assertEqual((v['legislature'], v['session'], v['bill'], v['author']), (57, 'First Regular Session', 'HB 2612', 'Echols'))
        self.assertTrue(v['title'].startswith('Medical marijuana; creating the Oklahoma Medical Marijuana and Patient'))
        self.assertEqual((v['action'], v['result'], v['rcs'], v['date'], v['time']),
                         ('THIRD READING', 'PASSED', 67, '2019-02-28', '10:32 AM'))
        self.assertEqual(v['tally'], {'yea': 93, 'nay': 5, 'excused': 3, 'constitutional_privilege': 0})
        self.assertEqual(len(v['names']['yea']), 93)
        self.assertEqual(v['names']['nay'], ['Fincher', 'Phillips', 'Worthen', 'Hardin (T)', 'Stone'])
        self.assertIn('Mr. Speaker', v['names']['yea'])
        self.assertIn('Caldwell (C)', v['names']['yea'])

    def test_two_line_action_and_numbered_legislature(self):
        v = ok.parse_vote(fx('59LEG_OKH00362.txt'))
        self.assertEqual((v['legislature'], v['bill'], v['action'], v['date']), (59, 'HB 2095', 'THIRD READING', '2023-03-20'))
        self.assertIn('Crosswhite Hader', v['names']['yea'])
        self.assertEqual(v['names'].get('nay'), [])
        v = ok.parse_vote(fx('60LEG_OKH01971.txt'))
        self.assertEqual((v['bill'], v['action'], v['title']),
                         ('SB 1589', 'VETO OVERRIDE WITHOUT EMER.',
                          'Crimes and punishments; modifying scope of certain offense related to gambling. Effective date.'))
        self.assertEqual(v['counts']['vacant'], 2)

    def test_files_with_no_measure(self):
        for name in ('56LEG_OKH00001.txt', '59LEG_OKH01501.txt'):
            v = ok.parse_vote(fx(name))
            self.assertIsNone(v['bill'], name)
        self.assertEqual(ok.parse_vote(fx('59LEG_OKH01501.txt'))['action'], 'SUSPEND HOUSE RULES')
        self.assertEqual(ok.parse_vote(fx('56LEG_OKH00001.txt'))['tally']['vacant'], 1)
        self.assertIsNone(ok.parse_vote('<html>The resource cannot be found.</html>'))

    def test_bill_labels(self):
        self.assertEqual(ok.bill_label('HOUSE BILL 2612'), 'HB 2612')
        self.assertEqual(ok.bill_label('SENATE JOINT RESOLUTION 4'), 'SJR 4')
        self.assertEqual(ok.bill_label('SB44XX'), 'SB 44XX')
        self.assertEqual(ok.bill_label('HJR1011'), 'HJR 1011')
        self.assertIsNone(ok.bill_label('*'))

    def test_roll_and_sessions(self):
        people = {}
        r = ok.roll_for(ok.parse_vote(fx('57LEG_OKH00067.txt')), 57, url(57, 67), people)
        self.assertEqual((r['session_name'], r['year_start'], r['year_end'], r['bill'], r['date'], r['chamber']),
                         ('2019-2020 Regular Session', 2019, 2020, 'HB 2612', '2019-02-28', 'H'))
        self.assertEqual((r['passage'], r['passed'], r['source']), (True, True, 'https://former.okhouse.gov/57LEG/OKH00067.TXT'))
        self.assertEqual(r['motion'], 'Third Reading (House RCS 67, 10:32 AM)')
        self.assertEqual(len(r['votes']), 101)
        self.assertIn(('H57-fincher', 'Nay'), r['votes'])
        self.assertIn(('H57-bush', 'Excused'), r['votes'])
        self.assertEqual(people['H57-caldwell-c']['last_name'], 'Caldwell')
        self.assertTrue(all(v in VOTE_TEXTS for _, v in r['votes']))
        r = ok.roll_for(ok.parse_vote(fx('56LEG_OKH01600.txt')), 56, url(56, 1600), people)
        self.assertEqual((r['session_name'], r['passage'], len(r['votes'])), ('2017-2018 Regular Session', True, 100))
        self.assertEqual(ok.session_of({'session_kind': 'Extraordinary', 'session_ordinal': 'Second', 'date': '2022-05-27'}, 58),
                         ('2022 Second Extraordinary Session', 2022, 2022))
        self.assertTrue(ok.is_passage('VETO OVERRIDE WITHOUT EMER.'))
        self.assertFalse(ok.is_passage('EMERGENCY'))
        self.assertFalse(ok.is_passage('Table Motion'))
        self.assertEqual(ok.ordinal(61), '61st')
        self.assertEqual(ok.current_leg(date(2026, 12, 21)), 60)
        self.assertEqual(ok.current_leg(date(2027, 1, 5)), 61)
        self.assertEqual(ok.legislature_years(60), (2025, 2026))

    def test_names_must_add_up(self):
        text = fx('57LEG_OKH00067.txt').replace('    Fincher            Phillips', '    Phillips          ')
        r = ok.roll_for(ok.parse_vote(text), 57, url(57, 67), {})
        self.assertIsNone(r)
        self.assertIn('nay printed 5, names listed 4', ok.SKIPPED[-1])


class TestScan(unittest.TestCase):
    def setUp(self):
        ok.SKIPPED.clear()
        ok.NOT_READ.clear()
        ok.READ.clear()
        ok.DOWN.clear()
        self.gap, ok.GAP = ok.GAP, 3

    def tearDown(self):
        ok.GAP = self.gap

    def files(self):
        # 57th Legislature: RCS 1 a motion, 2 HB 2612 (marijuana), 3 missing, 4 a non-cannabis bill, then the end.
        other = fx('56LEG_OKH01600.txt').replace('Fifty-Sixth Legislature', 'Fifty-Seventh Legislature')
        return {url(57, 1): fx('56LEG_OKH00001.txt').replace('Fifty-Sixth', 'Fifty-Seventh'),
                url(57, 2): fx('57LEG_OKH00067.txt'), url(57, 4): other}

    def test_first_and_next_run(self):
        f = FakeFetcher(self.files())
        rolls, st = ok.scan_legislature(f, 57, {}, date(2026, 12, 21), ok.time.monotonic(), {}, set())
        self.assertEqual([r['bill'] for r in rolls], ['HB 2612'])
        self.assertEqual(st, {'read_to': 4, 'complete': True, 'cannabis_rcs': [2], 'cannabis_bills': ['HB 2612'], 'retry': []})
        self.assertEqual(len(f.asked), 7)  # 1..4, then 5, 6, 7 missing
        self.assertEqual([e['url'] for e in ok.READ], [url(57, 2)])
        # A later run reads only the cannabis file again.
        f2 = FakeFetcher(self.files())
        rolls, st2 = ok.scan_legislature(f2, 57, st, date(2026, 12, 21), ok.time.monotonic(), {}, set())
        self.assertEqual((f2.asked, len(rolls), st2), ([url(57, 2)], 1, st))

    def test_current_legislature_is_never_complete(self):
        f = FakeFetcher(self.files())
        _, st = ok.scan_legislature(f, 57, {}, date(2019, 6, 1), ok.time.monotonic(), {}, set())
        self.assertFalse(st['complete'])
        f2 = FakeFetcher(self.files())
        ok.scan_legislature(f2, 57, st, date(2019, 6, 1), ok.time.monotonic(), {}, set())
        self.assertEqual(f2.asked, [url(57, n) for n in (2, 5, 6, 7)])

    def test_failures_and_budget(self):
        f = FakeFetcher(self.files(), broken={url(57, 1)})
        failed = set()
        _, st = ok.scan_legislature(f, 57, {}, date(2026, 12, 21), ok.time.monotonic(), {}, failed)
        self.assertEqual(st['retry'], [1])
        # The cannabis file fails on the next run: it stays listed and its old roll call is carried forward.
        f2 = FakeFetcher(self.files(), broken={url(57, 2)})
        rolls, st2 = ok.scan_legislature(f2, 57, st, date(2026, 12, 21), ok.time.monotonic(), {}, failed)
        self.assertEqual((rolls, st2['cannabis_rcs'], failed), ([], [2], {url(57, 2)}))
        # Out of time: nothing new is read and the run says where it stopped.
        rolls, st3 = ok.scan_legislature(FakeFetcher(self.files()), 58, {}, date(2026, 12, 21), ok.time.monotonic() - 10 ** 6,
                                         {}, set())
        self.assertEqual((rolls, st3['read_to'], st3['complete']), ([], 0, False))
        self.assertEqual(ok.NOT_READ[-1], '58th Legislature from RCS 1')
        # A past Legislature where no file was found at all is not marked complete.
        _, st4 = ok.scan_legislature(FakeFetcher({}), 58, {}, date(2026, 12, 21), ok.time.monotonic(), {}, set())
        self.assertEqual((st4['read_to'], st4['complete']), (0, False))

    def test_site_down_stops_the_run(self):
        files = self.files()
        broken = {url(57, n) for n in range(1, 10)}
        _, st = ok.scan_legislature(FakeFetcher(files, broken), 57, {}, date(2026, 12, 21), ok.time.monotonic(), {}, set())
        self.assertEqual((st['read_to'], st['complete'], st['retry'], ok.DOWN), (0, False, [], [57]))
        f = FakeFetcher(files)
        ok.scan_legislature(f, 56, {}, date(2026, 12, 21), ok.time.monotonic(), {}, set())
        self.assertEqual(f.asked, [])

    def test_record_and_page(self):
        f = FakeFetcher(self.files())
        people = {}
        rolls, st = ok.scan_legislature(f, 57, {}, date(2026, 12, 21), ok.time.monotonic(), people, set())
        rec = ok.record(rolls, people, [], {'57': st})
        self.assertEqual(rec['state'], 'OK')
        self.assertEqual(rec['rules']['scan']['57']['cannabis_rcs'], [2])
        self.assertEqual(rec['sessions'][0]['session_name'], '2019-2020 Regular Session')
        self.assertEqual(rec['roll_calls'][0]['printed_tally'], {'yea': 93, 'nay': 5, 'excused': 3, 'constitutional_privilege': 0})
        html = vote_pages.state_body('OK', 'Oklahoma', rec)
        self.assertIn('HB 2612', html)


if __name__ == '__main__':
    unittest.main()

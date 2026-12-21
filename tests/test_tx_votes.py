"""Texas votes (pipeline/tx_votes.py): the journal service's lists, the bill histories and the daily journals.
Every fixture is a trimmed copy of a real file read on Dec 21, 2026 (no network here):
- journals-86-H.json: journals-for-legislature/86/H, cut to four dates (two with a supplement file);
- index-86-H.json, index-86-S.json: index-data/86/H and /86/S as served;
- house-histories-86R.txt: pdftotext -layout text of /HJRNL/86R/PDF/86RHISTORIES&AUTHORS.PDF (HB 62 to HB 64 with a
  page header, and one line of the by-author list);
- senate-histories-86R.txt: the same for /SJRNL/86R/PDF/86RSJHISTORIES.PDF (SB 116, SB 117, HB 1325, HB 1326);
- house-86RDAY54FINAL-excerpt.htm: /HJRNL/86R/HTML/86RDAY54FINAL.HTM around CSHB 63's record vote 780;
- senate-86RSJ05-15-F-excerpt.htm: /SJRNL/86R/HTML/86RSJ05-15-F.HTM from CSHB 1325 on third reading to SB 1978;
- senate-86RSJ05-20-F-excerpt.htm: /SJRNL/86R/HTML/86RSJ05-20-F.HTM, HB 2504 ("Same as previous roll call")."""
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.tx_votes as tx  # noqa: E402
import vote_pages  # noqa: E402
from pipeline.votes_common import VOTE_TEXTS  # noqa: E402

FX = ROOT / 'tests' / 'fixtures' / 'tx'


def read(name):
    return (FX / name).read_text(encoding='utf-8')


class SessionsTest(unittest.TestCase):
    def test_list(self):
        s = tx.sessions_of(json.loads(read('journals-86-H.json')))
        self.assertEqual(len(s), 1)
        self.assertEqual((s[0]['name'], s[0]['code'], s[0]['year'], s[0]['leg']), ('2019 Regular Session', '86R', 2019, '86'))
        d54 = [d for d in s[0]['days'] if d['file'] == '86RDAY54FINAL'][0]
        self.assertEqual((d54['date'], d54['lo'], d54['hi'], d54['path']),
                         ('2019-04-29', 2361, 2430, '/HJRNL/86R/HTML/86RDAY54FINAL.HTM'))
        sup = [d for d in s[0]['days'] if d['file'] == '86RDAY54SUPPLEMENT'][0]
        self.assertTrue(sup['extra'])
        self.assertEqual([d['file'] for d in tx.days_for_page(s[0]['days'], 2404)], ['86RDAY54FINAL'])
        self.assertEqual([d['file'] for d in tx.days_for_page(s[0]['days'], 5)], ['86RDAY01FINAL'])  # not the supplement's
        self.assertEqual([d['file'] for d in tx.days_for_page(s[0]['days'], 27)], ['86RDAY02FINAL'])

    def test_called_session_name(self):
        data = [{'legislature': '87', 'session': '2', 'legislativeDates': [
            {'legislativeDate': '2021-08-07', 'legislativeDays': [{'fileName': '87S208-07-F', 'legislativeDay': '1st',
                                                                   'pageRange': '1-20', 'htmlPath': '/x.HTM'}]}]}]
        s = tx.sessions_of(data)[0]
        self.assertEqual((s['name'], s['code']), ('2021 2nd Called Session', '872'))

    def test_histories_path(self):
        self.assertEqual(tx.histories_path(json.loads(read('index-86-H.json')), 'R'),
                         '/HJRNL/86R/PDF/86RHISTORIES&AUTHORS.PDF')
        self.assertEqual(tx.histories_path(json.loads(read('index-86-S.json')), 'R'), '/SJRNL/86R/PDF/86RSJHISTORIES.PDF')
        self.assertIsNone(tx.histories_path(json.loads(read('index-86-S.json')), '1'))

    def test_legislatures(self):
        from datetime import date
        self.assertEqual(tx.legislatures(date(2026, 12, 21)), [85, 86, 87, 88, 89, 90])


class HistoriesTest(unittest.TestCase):
    def test_house(self):
        h = tx.histories(read('house-histories-86R.txt'))
        self.assertEqual(set(h), {'HB 62', 'HB 63'})  # HB 64 has no actions here; HB 1325 is a by-author line
        self.assertEqual(h['HB 63']['title'], 'Relating to the criminal and licensing consequences of certain marihuana '
                                              'possession and drug paraphernalia possession offenses; imposing a fee.')
        self.assertEqual(h['HB 63']['votes'], [(780, 2404), (801, 2449)])
        self.assertTrue(tx.CANNABIS.search(h['HB 63']['title']))
        self.assertFalse(tx.CANNABIS.search(h['HB 62']['title']))

    def test_senate(self):
        h = tx.histories(read('senate-histories-86R.txt'))
        self.assertEqual(h['HB 1325']['votes'], [(None, 1959), (None, 1959)])  # the page header line is dropped
        self.assertTrue(h['HB 1325']['title'].startswith('Relating to the production and regulation of hemp;'))
        self.assertTrue(h['HB 1325']['title'].endswith('providing civil and administrative penalties.'))
        self.assertEqual(h['SB 116']['votes'], [])
        self.assertEqual(len(h['SB 117']['votes']), 4)


class HouseJournalTest(unittest.TestCase):
    def setUp(self):
        self.out = tx.day_rolls(read('house-86RDAY54FINAL-excerpt.htm'), 'H', {'HB 63'})

    def test_roll(self):
        self.assertEqual(len(self.out), 1)
        r = self.out[0]
        self.assertEqual(r['bill'], 'HB 63')
        self.assertEqual(r['record'], 780)
        self.assertEqual(r['tally'], {'yea': 98, 'nay': 43, 'present_not_voting': 3})
        self.assertEqual(r['motion'], 'CSHB 63, as amended, was passed to engrossment (Record 780)')
        self.assertIsNone(tx.check(r))
        self.assertEqual(r['lists']['Present'], ['Mr. Speaker', 'Goldman', 'Klick'])  # "(C)" dropped
        self.assertEqual(r['lists']['Excused'], ['Farrar', 'Johnson, E.', 'Lambert', 'Lopez', 'Toth'])
        self.assertEqual(r['lists']['Absent'], ['Dean'])
        self.assertIn('Johnson, J.D.', r['lists']['Yea'])
        self.assertEqual(r['lists']['Yea'][-1], 'Zwiener')
        self.assertEqual(r['lists']['Nay'][-1], 'VanDeaver')
        self.assertFalse(tx.is_passage('H', r['motion']))  # second reading

    def test_other_bills_left_out(self):
        self.assertEqual(tx.day_rolls(read('house-86RDAY54FINAL-excerpt.htm'), 'H', {'HB 1'}), [])
        both = tx.day_rolls(read('house-86RDAY54FINAL-excerpt.htm'), 'H', {'HB 63', 'HB 1543'})
        self.assertEqual([r['bill'] for r in both], ['HB 63'])  # HB 1543's vote is not in this excerpt

    def test_count_mismatch(self):
        r = dict(self.out[0], lists=dict(self.out[0]['lists'], Yea=self.out[0]['lists']['Yea'][:-1]))
        self.assertEqual(tx.check(r), 'Yea printed 98, names 97')

    def test_scan_by_caption(self):
        caps = {}
        self.assertEqual(tx.day_rolls(read('house-86RDAY54FINAL-excerpt.htm'), 'H', None, caps), [])
        self.assertTrue(caps['HB 1543'].startswith('Relating to methods to enhance the enforcement'))


class SenateJournalTest(unittest.TestCase):
    def test_unanimous_without_names(self):
        out = tx.day_rolls(read('senate-86RSJ05-15-F-excerpt.htm'), 'S', {'HB 1325'})
        self.assertEqual(len(out), 2)
        self.assertTrue(out[0]['motion'].startswith('Senator Perry moved that Senate Rule 7.18'))
        self.assertTrue(out[0]['motion'].endswith('The motion prevailed'))
        self.assertEqual(out[1]['motion'], 'The bill was read third time and was passed')
        self.assertTrue(tx.is_passage('S', out[1]['motion']))
        self.assertFalse(tx.is_passage('S', out[0]['motion']))
        for r in out:
            self.assertEqual(r['tally'], {'yea': 31, 'nay': 0})
            self.assertEqual(tx.check(r), 'no member names printed')

    def test_minority_only_is_skipped(self):
        out = tx.day_rolls(read('senate-86RSJ05-15-F-excerpt.htm'), 'S', {'HB 929'})
        self.assertEqual([r['lists'] for r in out], [{'Nay': ['Creighton']}, {'Nay': ['Creighton']}])
        self.assertEqual(tx.check(out[0]), 'Yea printed 30, names 0')

    def test_full_roll_and_same_as_previous(self):
        out = tx.day_rolls(read('senate-86RSJ05-20-F-excerpt.htm'), 'S', {'HB 2504'})
        self.assertEqual(len(out), 2)
        for r in out:
            self.assertIsNone(tx.check(r))
            self.assertEqual(len(r['lists']['Yea']), 19)
            self.assertEqual(len(r['lists']['Nay']), 12)
        self.assertIn('Menéndez', out[0]['lists']['Nay'])
        self.assertEqual(out[1]['lists'], out[0]['lists'])
        self.assertTrue(tx.is_passage('S', out[1]['motion']))

    def test_full_roll_senate_bill(self):
        out = tx.day_rolls(read('senate-86RSJ05-15-F-excerpt.htm'), 'S', {'SB 1978'})
        self.assertEqual(len(out), 1)
        self.assertIsNone(tx.check(out[0]))
        self.assertFalse(tx.is_passage('S', out[0]['motion']))  # suspension of the regular order

    def test_names(self):
        self.assertEqual(tx.split_names('Hall, Hinojosa, A., Hinojosa, J., Zaffirini.', 'S'),
                         ['Hall', 'Hinojosa, A.', 'Hinojosa, J.', 'Zaffirini'])
        self.assertEqual(tx.split_names('Hall, Hinojosa, J.', 'S'), ['Hall', 'Hinojosa, J.'])
        self.assertEqual(tx.split_names('Allen; Turner, C.', 'H'), ['Allen', 'Turner, C.'])
        self.assertEqual(tx.split_names('Mr. Speaker; Goldman(C); Klick.', 'H'), ['Mr. Speaker', 'Goldman', 'Klick'])


class PassageTest(unittest.TestCase):
    def test_motions(self):
        yes = ['HB 63 was passed (Record 801)', 'The bill was read third time and was passed',
               'The motion to concur in the senate amendments to HB 1325 prevailed (Record 1500)',
               'The conference committee report on SB 3 was adopted (Record 1700)']
        no = ['CSHB 63, as amended, was passed to engrossment (Record 780)',
              'The bill was read second time and was passed to third reading',
              'Amendment No. 1 was adopted (Record 778)', 'The motion to table Amendment No. 2 prevailed (Record 779)',
              'Senator Perry moved that the Senate not concur in the House amendments: The motion prevailed']
        for m in yes:
            self.assertTrue(tx.is_passage('H', m), m)
        for m in no:
            self.assertFalse(tx.is_passage('H', m), m)


class BuildTest(unittest.TestCase):
    def test_build_and_render(self):
        tx.SKIPPED.clear()
        s = tx.sessions_of(json.loads(read('journals-86-H.json')))[0]
        hist = tx.histories(read('house-histories-86R.txt'))
        day = tx.days_for_page(s['days'], 2404)[0]
        people = {}
        found = tx.day_rolls(read('house-86RDAY54FINAL-excerpt.htm'), 'H', {'HB 63'})
        src = tx.HOST['H'] + day['path']
        rolls = tx.to_rolls(found, s, 'H', day, src, {b: e['title'] for b, e in hist.items()}, people)
        sen = tx.sessions_of([{'legislature': '86', 'session': 'R', 'legislativeDates': [
            {'legislativeDate': '2019-05-15', 'legislativeDays': [{'fileName': '86RSJ05-15-F', 'legislativeDay': '62nd',
                                                                   'pageRange': '1927-1972',
                                                                   'htmlPath': '/SJRNL/86R/HTML/86RSJ05-15-F.HTM'}]}]}])[0]
        sday = sen['days'][0]
        rolls += tx.to_rolls(tx.day_rolls(read('senate-86RSJ05-15-F-excerpt.htm'), 'S', {'HB 1325'}), sen, 'S', sday,
                             tx.HOST['S'] + sday['path'], {}, people)
        self.assertEqual(len(rolls), 1)  # the Senate's two 31-0 votes name no one
        self.assertEqual(len(tx.SKIPPED), 2)
        self.assertIn('no member names printed', tx.SKIPPED[0])
        r = rolls[0]
        self.assertEqual((r['date'], r['chamber'], r['bill'], r['session_name']), ('2019-04-29', 'H', 'HB 63',
                                                                                    '2019 Regular Session'))
        self.assertEqual(r['source'], 'https://journals.house.texas.gov/HJRNL/86R/HTML/86RDAY54FINAL.HTM')
        self.assertEqual(r['bill_link'], 'https://capitol.texas.gov/BillLookup/History.aspx?LegSess=86R&Bill=HB63')
        self.assertIn('pages 2361-2430', r['motion'])
        self.assertEqual(Counter(v for _k, v in r['votes']), Counter(Yea=98, Nay=43, Present=3, Excused=5, Absent=1))
        self.assertTrue(all(v in VOTE_TEXTS for _k, v in r['votes']))
        self.assertIn('H86-mr-speaker', people)
        self.assertEqual(people['H86-johnson-j-d']['last_name'], 'Johnson')
        rec = tx.record(rolls, people)
        self.assertEqual(rec['state'], 'TX')
        self.assertEqual(rec['bills'][0]['title'], 'Relating to the criminal and licensing consequences of certain '
                                                   'marihuana possession and drug paraphernalia possession offenses; '
                                                   'imposing a fee.')
        self.assertEqual(rec['roll_calls'][0]['yea'], 98)
        self.assertFalse(rec['roll_calls'][0]['is_passage'])
        html = vote_pages.state_body('TX', 'Texas', rec)
        self.assertIn('HB 63', html)


if __name__ == '__main__':
    unittest.main()

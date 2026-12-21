"""Maine votes (pipeline/me_votes.py): the House roll call index, the House roll call sheets and Journal and Legislative
Record, the Senate roll call pages, sheets and Senate Record, all on legislature.maine.gov. Fixtures in tests/fixtures/me
are real pages read on Dec 21, 2026, trimmed: index rows kept as served (house_index_128.html, house_index_132.html,
senate_index_128/131/132.html); the pdftotext -layout text of the House sheets 131/RollCalls/001.001.131R1.pdf,
132/RollCalls/006.607.132R2.pdf and 132/RollCalls/028.423.132S1.pdf (LD 1920); three pages of the House record of
May 2, 2018 (roll calls 645V, 652V and 653V, LD 1719's veto override, which runs over a page break); the Senate sheets
roll-call-1-ld-1.pdf (131st) and roll-call-357-ld-544.pdf (132nd); two pages of the Senate Record of January 26, 2017
(roll calls #4 and #5 on LD 88). The small list pages below are short copies of the real link lines. No network."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.me_votes as me  # noqa: E402
import vote_pages  # noqa: E402
from pipeline.votes_common import VOTE_TEXTS, build_record  # noqa: E402

FIX = ROOT / 'tests' / 'fixtures' / 'me'


def fx(name):
    return (FIX / name).read_text(encoding='utf-8')


PDF_LIST_132 = """<a href="/house/Repository/Documents/132/RollCalls/001.001.133R1.pdf">001.133R1.pdf</a>
<a href="/house/Repository/Documents/132/RollCalls/006.607.132R2.pdf">607.132R2.pdf</a>
<a href="/house/Repository/Documents/132/RollCalls/028.423.132S1.pdf">423.132S1.pdf</a>"""
RECORD_LIST_128 = """<a href="/house/Repository/Documents/128/LegislativeRecords/0286da9f-17ad-4b1d-acc7-25a696d6842c_20180502.pdf">x</a>
<a href="/house/Repository/Documents/128/LegislativeRecords/037cb011-5efc-44a5-945c-7ce2985ba598_20170620.pdf">y</a>"""
SENATE_ROLLS = """<div id="content"><h1>Roll Calls</h1>
<p><a href="/133rd-roll-calls" target="_blank">133rd Roll Calls</a> (2026-2028)&nbsp;</p>
<p><a href="/132nd-roll-calls" target="_blank">132nd Roll Calls</a>&nbsp;(2024-2026)</p>
<p><a href="/131st-roll-calls" target="_blank">131st Roll Calls</a>&nbsp;(2022-2024)</p>
<p><a href="/records/128th-roll-calls" target="_blank">128th Roll Calls</a>&nbsp;(2016-2018)</p></div>"""
SENATE_RECORDS = """<p><a href="/132nd-senate-records" target="_blank">132nd Senate Records</a>&nbsp;(2024-2026)</p>
<p><a href="/senate-record/129th-senate-records">129th Senate Records</a>&nbsp;(2018-2020)</p>
<p><a href="/128th-senate-records">128th Senate Records</a>&nbsp;(2016-2018)</p>"""
SENATE_RECORDS_128 = """<p><a href="/uploads/visual_edit/03-01-05-2017r2.pdf">Wednesday, January 4 (Pg. 14-20)</a>&nbsp;</p>
<p><a href="/uploads/visual_edit/03-01-05-2017r2.pdf">Thursday, January 5 (Pg. 21-23)</a>&nbsp;</p>
<p><a href="/uploads/visual_edit/09-01-26-2017r2.pdf">Thursday, January 26 (Pg. 58-73)</a></p>
<p><a href="/uploads/visual_edit/03-01-14-25r2-3.pdf">Tuesday, January 14 (Pg. 33-57)</a></p>"""


class TestHouse(unittest.TestCase):
    def test_index(self):
        rows = me.parse_index(fx('house_index_128.html'))
        self.assertEqual([r['rc'] for r in rows], [1, 2, 3, 8, 585, 653])
        r = rows[-1]
        self.assertEqual((r['date'], r['paper'], r['motion']), ('2018-05-02', 'LD 1719', 'Reconsideration - Veto'))
        self.assertEqual(r['title'], 'An Act To Implement a Regulatory Structure for Adult Use Marijuana')
        self.assertFalse(me.CANNABIS.search(rows[0]['title']))
        self.assertEqual(me.bill_link('LD 1719', 128), 'https://legislature.maine.gov/legis/bills/display_ps.asp?LD=1719&snum=128')
        self.assertIsNone(me.bill_link('HP 96', 128))
        self.assertEqual(me.session_of(128), ('128th Legislature (2017-2018)', 2017, 2018))
        self.assertEqual(me.session_of(132)[0], '132nd Legislature (2025-2026)')
        rows = me.parse_index(fx('house_index_132.html'))
        self.assertEqual([(r['rc'], r['paper']) for r in rows], [(278, 'LD 544'), (423, 'LD 1920'), (572, 'LD 1960'),
                                                                 (732, 'LD 1365')])

    def test_sheet_links(self):
        links = me.sheet_links(PDF_LIST_132, 132)
        self.assertEqual(sorted(links), [423, 607])  # the 133rd's first sheet on the 132nd's page is left out
        self.assertEqual(links[423], 'https://legislature.maine.gov/house/Repository/Documents/132/RollCalls/028.423.132S1.pdf')

    def test_sheets(self):
        rc, problem = me.parse_sheet(fx('house_rollcall_132_423.txt'))
        self.assertIsNone(problem)
        self.assertEqual((rc['rc'], rc['date'], rc['paper'], rc['motion'], rc['result']),
                         (423, '2025-06-10', 'LD 1920', 'Enactment - Emer', 'PREVAILS'))
        self.assertEqual(rc['tally']['yes'], 143)
        votes = dict(rc['votes'])
        self.assertEqual(len(votes), 151)
        self.assertEqual(votes['Eaton, H.R.'], 'Excused')
        self.assertEqual(votes['Lanigan, L.J.'], 'Not voting')
        self.assertIn('Schmersal-Burgess, T.L.', votes)  # the sheet wraps this name onto the next line
        rc, problem = me.parse_sheet(fx('house_rollcall_132_607.txt'))
        self.assertIsNone(problem)
        votes = dict(rc['votes'])
        self.assertEqual((votes['Mr. Speaker'], votes['Griffin, A.W.'], votes['Collins, A. C']), ('Nay', 'Excused', 'Nay'))
        self.assertEqual(sum(v == 'Yea' for v in votes.values()), 66)
        rc, problem = me.parse_sheet(fx('house_rollcall_131_001.txt'))
        self.assertIsNone(problem)
        self.assertEqual((rc['paper'], rc['session'], len(rc['votes'])), ('HO 1', 'First Regular Session', 151))
        bad, why = me.parse_sheet(fx('house_rollcall_132_423.txt').replace('YES: 143', 'YES: 142'))
        self.assertIsNone(bad)
        self.assertIn('YES', why)
        bad, why = me.parse_sheet(fx('house_rollcall_132_423.txt').replace('EXC VOTE: 0', 'EXC VOTE: 1'))
        self.assertIsNone(bad)
        key, p = me.sheet_person('Abdi, M.H.', 132)
        self.assertEqual((key, p['last_name']), ('H-abdi-m-h', 'Abdi'))
        self.assertEqual(me.sheet_person('Mr. Speaker', 132)[0], 'H132-speaker')

    def test_record(self):
        rolls = me.record_rolls(me.record_text(fx('house_record_128_20180502.txt')))
        self.assertEqual(sorted(rolls), [645, 652, 653])
        rc, problem = rolls[653]
        self.assertIsNone(problem)
        self.assertEqual(rc['tally'], {'yes': 109, 'no': 39, 'absent': 3, 'excused': 0})
        self.assertEqual(rc['suffix'], 'V')
        votes = dict(rc['votes'])
        self.assertEqual(len(votes), 151)
        self.assertEqual((votes['Austin B'], votes['Madam Speaker']), ('Yea', 'Yea'))
        self.assertEqual(sum(v == 'Nay' for v in votes.values()), 39)
        rc, problem = rolls[645]  # "NAY - NONE."
        self.assertIsNone(problem)
        self.assertEqual(sum(v == 'Nay' for _, v in rc['votes']), 0)
        broken = fx('house_record_128_20180502.txt').replace('Yes, 109; No, 39', 'Yes, 108; No, 39')
        self.assertIsNone(me.record_rolls(me.record_text(broken))[653][0])
        key, p = me.record_person('Austin B', 128)
        self.assertEqual((key, p['last_name']), ('H128-austin-b', 'Austin'))
        links = me.record_links(RECORD_LIST_128, 128)
        self.assertEqual(sorted(links), ['2017-06-20', '2018-05-02'])
        self.assertTrue(links['2018-05-02'][0].endswith('_20180502.pdf'))

    def test_passage(self):
        for m in ('Enactment - Emer', 'Reconsideration - Veto', 'RECEDE AND CONCUR', 'Passage', 'ENACT-EMER 2/3 ELECT',
                  'READ A SECOND TIME PASSED TO BE ENGROSSED AS AMENDED'):
            self.assertTrue(me.is_me_passage(m), m)
        for m in ('ACC MAJ OTP AS AMENDED REP', 'INSIST', 'ADOPT HAH-3 TO CAH-1', 'INDEF PP SAS-582 to CAS-557',
                  'RECONSIDER PASSAGE TO BE ENGROSSED FAILED', 'TABLE UNTIL LATER'):
            self.assertFalse(me.is_me_passage(m), m)


class TestSenate(unittest.TestCase):
    def test_pages(self):
        self.assertEqual(me.senate_pages(SENATE_ROLLS), {
            133: 'https://legislature.maine.gov/133rd-roll-calls', 132: 'https://legislature.maine.gov/132nd-roll-calls',
            131: 'https://legislature.maine.gov/131st-roll-calls', 128: 'https://legislature.maine.gov/records/128th-roll-calls'})
        self.assertEqual(me.senate_record_pages(SENATE_RECORDS)[129],
                         'https://legislature.maine.gov/senate-record/129th-senate-records')
        links = me.senate_record_links(SENATE_RECORDS_128)
        self.assertEqual(links['2017-01-04'], links['2017-01-05'])  # one file holds both days
        self.assertEqual(links['2017-01-26'], ['https://legislature.maine.gov/uploads/visual_edit/09-01-26-2017r2.pdf'])
        self.assertIn('2025-01-14', links)

    def test_index(self):
        rows = me.parse_senate_index(fx('senate_index_128.html'))
        self.assertEqual([r['rc'] for r in rows], [1, 2, 3, 4, 5])
        self.assertEqual((rows[3]['paper'], rows[3]['date'], rows[3]['url']), ('LD 88', '2017-01-26', None))
        self.assertTrue(me.CANNABIS.search(rows[3]['title']))
        rows = me.parse_senate_index(fx('senate_index_132.html'))
        self.assertEqual([(r['rc'], r['paper'], bool(me.CANNABIS.search(r['title']))) for r in rows],
                         [(338, 'LD 544', False), (357, 'LD 544', True)])  # the page gives #338 another bill's title
        self.assertEqual(rows[1]['url'], 'https://legislature.maine.gov/uploads/visual_edit/roll-call-357-ld-544.pdf')
        self.assertEqual(rows[1]['motion'], 'INSIST')
        rows = me.parse_senate_index(fx('senate_index_131.html'))
        self.assertEqual((rows[0]['date'], rows[1]['motion']), ('2022-12-07', 'ENACT-EMER 2/3 ELECT'))

    def test_sheets(self):
        rc, problem = me.parse_senate_sheet(fx('senate_rollcall_132_357.txt'))
        self.assertIsNone(problem)
        self.assertEqual((rc['rc'], rc['date'], rc['paper'], rc['result']), (357, '2025-06-04', 'LD 544', 'PREVAILS'))
        votes = dict(rc['votes'])
        self.assertEqual(len(votes), 35)
        self.assertEqual((votes['Black'], votes['Libby'], votes['Talbot Ross'], votes['Daughtry']),
                         ('Excused', 'Nay', 'Yea', 'Yea'))
        self.assertEqual(sum(v == 'Nay' for v in votes.values()), 7)
        rc, problem = me.parse_senate_sheet(fx('senate_rollcall_131_001.txt'))
        self.assertIsNone(problem)
        votes = dict(rc['votes'])
        self.assertEqual((votes['Keim'], votes['Bailey'], votes['Lyford'], votes['Jackson']), ('Yea', 'Nay', 'Excused', 'Nay'))
        self.assertEqual(rc['moved_by'], 'Senator Bennett of Oxford')
        bad, why = me.parse_senate_sheet(fx('senate_rollcall_132_357.txt').replace('NAY: 7 ', 'NAY: 8 '))
        self.assertIsNone(bad)
        bad, why = me.parse_senate_sheet(fx('senate_rollcall_132_357.txt').replace('Senator Black, Senator Farrin',
                                                                                   'Senator Black, Senator Guerin'))
        self.assertIsNone(bad)
        self.assertIn('excused', why)

    def test_record(self):
        rolls = me.senate_record_rolls(me.record_text(fx('senate_record_128_20170126.txt')))
        self.assertEqual(sorted(rolls), [4, 5])
        rc, problem = rolls[5]
        self.assertIsNone(problem)
        self.assertEqual(rc['tally'], {'yeas': 7, 'nays': 27, 'absent': 0, 'excused': 1})
        rc, problem = rolls[4]
        self.assertIsNone(problem)
        self.assertEqual(rc['tally'], {'yeas': 33, 'nays': 0, 'absent': 0, 'excused': 2})
        self.assertEqual(len(rc['votes']), 35)
        key, p = me.senate_person('PRESIDENT THIBODEAU', 128)
        self.assertEqual((key, p['name']), ('S128-thibodeau', 'THIBODEAU'))


class FakeFetcher:
    def __init__(self, pages):
        self.pages, self.log, self.asked = pages, [], []

    def get(self, url, **kw):
        self.asked.append(url)
        if url not in self.pages:
            raise OSError(f'not in fixtures: {url}')
        return self.pages[url].encode('utf-8')

    def text(self, url, **kw):
        return self.get(url).decode('utf-8')


class TestRun(unittest.TestCase):
    def test_run(self):
        s = me.SITE
        pages = {
            me.INDEX.format(leg=132): fx('house_index_132.html'), me.PDF_LIST.format(leg=132): PDF_LIST_132,
            s + '/house/Repository/Documents/132/RollCalls/028.423.132S1.pdf': fx('house_rollcall_132_423.txt'),
            me.INDEX.format(leg=128): fx('house_index_128.html'), me.RECORD_LIST.format(leg=128): RECORD_LIST_128,
            s + '/house/Repository/Documents/128/LegislativeRecords/0286da9f-17ad-4b1d-acc7-25a696d6842c_20180502.pdf':
                fx('house_record_128_20180502.txt'),
            s + '/132nd-roll-calls': fx('senate_index_132.html'),
            s + '/uploads/visual_edit/roll-call-357-ld-544.pdf': fx('senate_rollcall_132_357.txt'),
            s + '/records/128th-roll-calls': fx('senate_index_128.html'), s + '/128th-senate-records': SENATE_RECORDS_128,
            s + '/uploads/visual_edit/09-01-26-2017r2.pdf': fx('senate_record_128_20170126.txt'),
        }
        real = me.pdf_text
        me.pdf_text = lambda raw: raw.decode('utf-8')
        me.SKIPPED.clear()
        try:
            r = me.Run(FakeFetcher(pages))
            for leg in (132, 128):
                r.house(leg)
            r.senate(132, s + '/132nd-roll-calls', s + '/132nd-senate-records')
            r.senate(128, s + '/records/128th-roll-calls', s + '/128th-senate-records')
        finally:
            me.pdf_text = real
        got = sorted((x['chamber'], x['bill'], x['date'], x['seq']) for x in r.rolls)
        self.assertEqual(got, [('H', 'LD 1719', '2018-05-02', 'rc653'), ('H', 'LD 1920', '2025-06-10', 'rc423'),
                               ('S', 'LD 544', '2025-06-04', 'rc357'), ('S', 'LD 88', '2017-01-26', 'rc4'),
                               ('S', 'LD 88', '2017-01-26', 'rc5')])
        # rows whose sheet or record was not given are skipped and listed, not guessed
        self.assertTrue(any('RC 278 LD 544' in x for x in me.SKIPPED))
        self.assertTrue(any('RC 585 LD 1719' in x for x in me.SKIPPED))
        self.assertFalse(any('RC 1 ' in x for x in me.SKIPPED))  # Dec 2016 and non-cannabis rows are not looked up
        rec = build_record('ME', r.rolls, r.people, me.SOURCE, me.RULES)
        self.assertEqual(len(rec['bills']), 4)
        rc = next(x for x in rec['roll_calls'] if x['bill_number'] == 'LD 1719')
        self.assertEqual((rc['yea'], rc['nay'], rc['absent'], rc['is_passage']), (109, 39, 3, True))
        self.assertEqual(rc['state_link'], s + '/house/Repository/Documents/128/LegislativeRecords/'
                                               '0286da9f-17ad-4b1d-acc7-25a696d6842c_20180502.pdf')
        sen = [x for x in rec['roll_calls'] if x['chamber'] == 'S' and x['bill_number'] == 'LD 88']
        self.assertEqual(sorted(x['is_passage'] for x in sen), [False, True])
        self.assertTrue(all(v['vote_text'] in VOTE_TEXTS for x in rec['roll_calls'] for v in x['votes']))
        b = next(x for x in rec['bills'] if x['bill_number'] == 'LD 1920')
        self.assertEqual(b['state_link'], s + '/legis/bills/display_ps.asp?LD=1920&snum=132')
        html = vote_pages.state_body('ME', 'Maine', rec)
        self.assertIn('LD 1719', html)

    def test_lost_list_keeps_old_votes(self):
        import json
        import tempfile
        r = me.Run(FakeFetcher({}))
        r.house(130)  # the index cannot be read: nothing is guessed, the session is marked for carrying forward
        self.assertEqual(r.rolls, [])
        self.assertIn(('130th Legislature (2021-2022)', 'H'), r.lost)
        old = {'roll_calls': [{'bill_id': 'ME|130th Legislature (2021-2022)|LD 830', 'session_name': '130th Legislature (2021-2022)',
                               'chamber': 'H'},
                              {'bill_id': 'ME|130th Legislature (2021-2022)|LD 1', 'session_name': '130th Legislature (2021-2022)',
                               'chamber': 'S'}]}
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'ME.json'
            path.write_text(json.dumps(old), encoding='utf-8')
            self.assertEqual(r.lost_bills(path), {'ME|130th Legislature (2021-2022)|LD 830'})


class TestRecordExcusedUnlisted(unittest.TestCase):
    """The House Record of June 7, 2017 (roll call 261) prints "Yes, 147; No, 0; Absent, 3; Excused, 1." with no
    EXCUSED list. Column text shortened to three yeas here; the vote is kept, the excused member counted, not named."""

    def test_kept_with_excused_counted(self):
        text = ('ROLL CALL NO. 261\n    YEA - Ackley, Alley, Madam Speaker.\n    NAY - NONE.\n'
                '    ABSENT - Bates, Grignon, McLean.\n    Yes, 3; No, 0; Absent, 3; Excused, 1.\n')
        roll, problem = me.record_rolls(text)[261]
        self.assertIsNone(problem)
        self.assertEqual(roll['tally'], {'yes': 3, 'no': 0, 'absent': 3, 'excused': 1})
        self.assertEqual(len(roll['votes']), 6)

    def test_listed_excused_must_still_match(self):
        text = ('ROLL CALL NO. 262\n    YEA - Ackley, Alley.\n    NAY - NONE.\n    ABSENT - Bates.\n'
                '    EXCUSED - NONE.\n    Yes, 2; No, 0; Absent, 1; Excused, 1.\n')
        self.assertIsNotNone(me.record_rolls(text)[262][1])


if __name__ == '__main__':
    unittest.main()

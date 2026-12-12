"""Ohio votes from the General Assembly's own API and ohiohouse.gov vote pages (pipeline/oh_votes.py), on made-up replies."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.oh_votes as oh  # noqa: E402
import vote_pages  # noqa: E402


def name_cell(name, href=None):
    inner = f'<a href="{href}" target="_blank">{name}</a>' if href else f'<span>{name}</span>'
    return f'<td><div>{inner}</div></td>'


def row(date, chamber, result, yeas, nays):
    groups = ''
    for heading, names in (('Yeas', yeas), ('Nays', nays)):
        if names:
            cells = ''.join(name_cell(n, h) for n, h in names)
            groups += f'<h4>{heading}</h4><table class="vote-breakdown-table"><p class="screen-reader">{heading}, click the name</p><tbody><tr>{cells}</tr></tbody></table>'
    return (f'<tr><th class="date-cell" scope="row">{date}</th><td class="chamber-cell">{chamber}</td><td class="result-cell">{result}</td>'
            f'<td class="vote-cell"><span class="vote-count-column">Yeas: {len(yeas)}</span><span class="vote-count-column">Nays: {len(nays)}</span>'
            f'<span aria-hidden="true">[</span><button class="vote-breakdown-button">Breakdown</button><span aria-hidden="true">]</span>'
            f'<div id="vote-breakdown-1" class="vote-breakdown">{groups}</div></td></tr>')


PAGE = ('<html><body><table class="data-grid legislation-votes-table"><thead><tr><th scope="col">Date</th></tr></thead><tbody>'
        + row('12/9/2025', 'Senate', 'Passed', [('Louis W. Blessing, III', 'https://ohiosenate.gov/members/louis-w-blessing-iii'), ('Nathan H. Manning', None)],
              [('Nickie J. Antonio', 'https://ohiosenate.gov/members/nickie-j-antonio')])
        + row('10/22/2025', 'House', 'Favorable Passage', [('Brian Stewart', 'https://ohiohouse.gov/members/brian-stewart'), ('Ty D. Mathews', 'https://ohiohouse.gov/members/ty-d-mathews')], [])
        + '</tbody></table><footer><a href="/about">About</a><a href="/support">Support</a></footer></body></html>')
BILLS = [2, {'number': 'sb56', 'name': 'S. B. No. 56', 'short_title': 'Revise medical and adult-use marijuana laws', 'version': 'As Enrolled',
             'sponsors': [1, {'full_name': 'Stephen A. Huffman', 'party': 'R', 'district': '5', 'chamber': 'Senate'}], 'subjects': [0]},
         {'number': 'hb1', 'name': 'H. B. No. 1', 'short_title': 'Property taxes', 'subjects': [1, {'primary': 'Taxation', 'secondary': ''}]}]
LEGISLATORS = [3, {'firstname': 'Louis', 'lastname': 'Blessing', 'district': '8', 'party': 'party_republican_1', 'chamber': 'Senate', 'member_id': '1'},
               {'firstname': 'Nickie', 'lastname': 'Antonio', 'district': '23', 'party': 'party_democrat_1', 'chamber': 'Senate', 'member_id': '2'},
               {'firstname': 'Brian', 'lastname': 'Stewart', 'district': '78', 'party': 'party_republican_1', 'chamber': 'House', 'member_id': '3'},
               {'firstname': 'Ty', 'lastname': 'Mathews', 'district': '83', 'party': 'party_republican_1', 'chamber': 'House', 'member_id': '4'},
               {'firstname': 'Adam', 'lastname': 'Mathews', 'district': '56', 'party': 'party_republican_1', 'chamber': 'House', 'member_id': '5'}]


class OhioVotes(unittest.TestCase):
    def record(self):
        picked = oh.pick_bills(oh.items(BILLS))
        self.assertEqual(list(picked), ['sb56'])
        votes = {'sb56': oh.parse_votes(PAGE)}
        return oh.state_record([(136, picked, votes, oh.member_index(oh.items(LEGISLATORS)))])

    def test_parse(self):
        rows = oh.parse_votes(PAGE)
        self.assertEqual([(r['date'], r['chamber'], r['result'], r['yeas'], r['nays']) for r in rows],
                         [('2025-12-09', 'Senate', 'Passed', 2, 1), ('2025-10-22', 'House', 'Favorable Passage', 2, 0)])
        self.assertEqual([n for n, _ in rows[0]['groups']['Yeas']], ['Louis W. Blessing, III', 'Nathan H. Manning'])
        self.assertEqual(oh.ga_years(136), (2025, 2026))
        self.assertEqual(oh.ga_years(132), (2017, 2018))

    def test_record(self):
        rec = self.record()
        floor, cmte = rec['roll_calls']
        self.assertTrue(floor['is_passage'])
        self.assertFalse(cmte['is_passage'])
        p = rec['people']['OH-S-louis-w-blessing-iii']
        self.assertEqual((p['party'], p['district'], p['role']), ('R', 'Senate District 8', 'Sen'))
        self.assertIsNone(rec['people']['OH-S-nathan-h-manning']['party'])
        self.assertEqual(rec['bills'][0]['sponsors'][0]['name'], 'Stephen A. Huffman')
        self.assertEqual(rec['people']['OH-H-ty-d-mathews']['district'], 'House District 83')
        self.assertNotIn('OH-H-about', rec['people'])
        self.assertEqual(len(rec['people']), 5)

    def test_page(self):
        html = vote_pages.state_body('OH', 'Ohio', self.record())
        self.assertIn('Louis W. Blessing, III', html)
        self.assertIn('ohiohouse.gov/legislation/136/sb56/votes', html)


if __name__ == '__main__':
    unittest.main()

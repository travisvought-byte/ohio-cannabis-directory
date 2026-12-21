"""Cannabis bill matching for LegiScan states (pipeline/legiscan_votes.matched_on). No network."""
import unittest

from pipeline import legiscan_votes as lv


class TestMatch(unittest.TestCase):
    def test_budget_and_procedure_not_matched_by_subject(self):
        for title in ('Approp: Operating Budget; Cap; Supp', 'Suspend Uniform Rules For Sb 45'):
            self.assertIsNone(lv.matched_on({'title': title, 'subjects': [{'subject_name': 'Marijuana'}]}))

    def test_generic_title_matched_by_subject(self):
        bill = {'title': 'Relating To Health.', 'subjects': [{'subject_name': 'Medical Marijuana'}]}
        self.assertEqual(lv.matched_on(bill), 'subject')

    def test_title_wins(self):
        self.assertEqual(lv.matched_on({'title': 'Marijuana tax and budget', 'subjects': []}), 'title')


if __name__ == '__main__':
    unittest.main()

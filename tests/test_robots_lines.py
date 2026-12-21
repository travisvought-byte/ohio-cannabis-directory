"""robots.txt reading (pipeline/votes_common.robots_lines): a blank line after "User-agent: *" must not drop that group's
rules. Fixture: the Oklahoma Legislature's robots.txt as served Dec 21, 2026 (www.oklegislature.gov and
webserver1.lsb.state.ok.us serve the same file). No network."""
import unittest
import urllib.robotparser
from pathlib import Path

from pipeline import votes_common as vc

FIX = Path(__file__).resolve().parent / 'fixtures' / 'robots'


def parser(text):
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(vc.robots_lines(text))
    return rp


class TestRobotsLines(unittest.TestCase):
    def test_blank_line_after_user_agent(self):
        rp = parser('User-agent: *\n\nDisallow: /\n')
        self.assertFalse(rp.can_fetch(vc.UA, 'https://example.org/page'))

    def test_oklahoma_file_closes_everything(self):
        rp = parser((FIX / 'oklegislature.txt').read_text(encoding='utf-8'))
        for url in ('http://webserver1.lsb.state.ok.us/cf_pdf/2025-26/votes.pdf',
                    'https://www.oklegislature.gov/BillInfo.aspx?Bill=HB2612'):
            self.assertFalse(rp.can_fetch(vc.UA, url))

    def test_later_groups_still_separate(self):
        rp = parser('User-agent: GPTBot\nDisallow: /\n\nUser-agent: *\nDisallow: /private\n')
        self.assertTrue(rp.can_fetch(vc.UA, 'https://example.org/page'))
        self.assertFalse(rp.can_fetch(vc.UA, 'https://example.org/private/x'))


if __name__ == '__main__':
    unittest.main()

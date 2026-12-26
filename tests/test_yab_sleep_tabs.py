import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/yab-sleep-tabs/scripts/sleep_tabs.py'
spec = importlib.util.spec_from_file_location('sleep_tabs', SCRIPT)
sleep_tabs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sleep_tabs)

HOME = 'https://example.com/board'


def verdict(idle=90, line=f'aaaaaaaa [user] Board, {HOME}', home=HOME, awake=(), **tab):
    base = dict(url='https://example.com', kept=True, pinned=False, active=False, agentTab=False, splitPartnerId='')
    return sleep_tabs.why_not({**base, **tab}, line, home, idle, 60, 600, awake)


class WhyNot(unittest.TestCase):
    def test_idle_kept_tab_on_its_saved_page_is_a_candidate(self):
        self.assertIsNone(verdict())

    def test_everything_that_could_lose_work_is_left_alone(self):
        for case in (
            dict(kept=False), dict(active=True), dict(agentTab=True), dict(splitPartnerId='x'), dict(idle=5),
            dict(idle=700), dict(awake=('example.com',)), dict(home=None), dict(line=None),
            dict(line=f'aaaaaaaa [user] Board, {HOME}/card/7'),
            dict(url='http://localhost:3333'), dict(url='https://mail.google.com'), dict(url='https://app.notion.com'),
            dict(url='https://we4water-studio.vercel.app'), dict(url='https://www.sanity.io'),
        ):
            with self.subTest(case):
                self.assertIsNotNone(verdict(**case))


class Unsaved(unittest.TestCase):
    def test_empty_form_is_safe(self):
        self.assertIsNone(sleep_tabs.unsaved(
            'e1 textbox "Name" value="" focused\ne2 textbox "Password" password empty\ne3 checkbox "Not checked yet"\ne4 button "Go"'))

    def test_filled_ticked_or_unreadable_pages_are_not(self):
        for controls in (None, 'e1 textbox "Name" value="Ido"', 'f1e2 textbox "Card" value="4"', 'e1 textbox "Draft"',
                         'e7 checkbox "Bacon" checked', 'e1 textbox "Password" password'):
            with self.subTest(controls):
                self.assertIsNotNone(sleep_tabs.unsaved(controls))


if __name__ == '__main__':
    unittest.main()

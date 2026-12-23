import unittest
from unittest.mock import patch
from wecom.workbench_leads import wait_ready


class WaitTests(unittest.TestCase):
    def test_shallow_lookup_does_not_walk_deep_history_before_header(self):
        from wecom.workbench_leads import find_shallow
        def children(node):
            if node == 'window':
                return ('history', 'header')
            if node == 'history':
                return ('message',)
            self.fail('walked below the shallow header')

        self.assertEqual(find_shallow('window', children, lambda node: node == 'header'), 'header')

    def test_transition_retries_only_if_original_dialog_is_still_open(self):
        from wecom.workbench_leads import wait_chat_transition
        for still_open in (True, False):
            with self.subTest(still_open=still_open):
                retries = []
                with patch('wecom.workbench_leads.wait_ready', side_effect=[TimeoutError, True]):
                    self.assertTrue(wait_chat_transition(lambda: True, lambda: still_open, lambda: retries.append(True)))
                self.assertEqual(retries, [True] if still_open else [])

    def test_control_wait_rereads_after_unposted_click_and_stops_on_success(self):
        from wecom.workbench_leads import click_when_ready
        states = iter((None, 'stale', 'fresh'))
        clicks = []
        sleeps = []

        def click(target):
            clicks.append(target)
            return target == 'fresh'

        self.assertTrue(click_when_ready(lambda: next(states), click, sleep=sleeps.append))
        self.assertEqual(clicks, ['stale', 'fresh'])
        self.assertEqual(len(sleeps), 2)

    def test_workbench_mount_uses_longer_wait_than_navigation(self):
        from wecom.workbench_leads import wait_pending_mount
        check = lambda: True
        with patch('wecom.workbench_leads.wait_ready', return_value=True) as wait:
            self.assertTrue(wait_pending_mount(check))
        wait.assert_called_once_with(check, timeout=20, interval=.5)

    def test_ready_does_not_sleep(self):
        self.assertEqual(wait_ready(lambda: 'ready', sleep=lambda _: self.fail('slept')), 'ready')

    def test_polls_only_until_ready(self):
        states = iter((None, None, 'ready'))
        sleeps = []
        self.assertEqual(wait_ready(lambda: next(states), sleep=sleeps.append), 'ready')
        self.assertEqual(len(sleeps), 2)

    def test_timeout(self):
        with self.assertRaises(TimeoutError):
            wait_ready(lambda: None, timeout=0)

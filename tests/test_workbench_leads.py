from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from wecom.workbench_leads import process_pending


class Queue:
    def __init__(self):
        self.rows = {'生日祝福': ['b1', 'b2'], '出行提醒': ['t1']}
        self.events = []
        self.advance = True
        self.confirmed = True

    def select(self, kind):
        self.kind = kind
        self.events.append(('filter', kind))

    def head(self):
        return next(iter(self.rows[self.kind]), None)

    def send(self, kind, lead):
        self.events.append(('send', kind, lead))
        if self.confirmed and self.advance:
            self.rows[kind].pop(0)
        return self.confirmed

    def back(self):
        self.events.append(('back',))


class WorkbenchQueueTests(unittest.TestCase):
    def test_exhausted_rows_end_kind_without_error(self):
        from wecom.workbench_leads import NO_NEW_ROWS
        q = Queue()
        q.rows['生日祝福'] = ['b1']
        q.rows['出行提醒'] = []
        def next_row(excluded):
            return next((row for row in q.rows[q.kind] if row not in excluded), NO_NEW_ROWS)
        self.assertEqual(process_pending(q.select, q.head, q.send, q.back, next_row=next_row,
                                         checkpoint={'b1': 'sent'}), 1)
        self.assertEqual(q.events, [('filter', '生日祝福'), ('filter', '出行提醒')])

    def test_unavailable_filter_skips_kind(self):
        q = Queue()
        def select(kind):
            q.kind = kind
            return kind != '生日祝福'
        with self.assertRaisesRegex(RuntimeError, '生日祝福.*累计核实发送 1'):
            process_pending(select, q.head, q.send, q.back)
        self.assertEqual(q.rows['出行提醒'], [])

    def test_return_failure_leaves_disk_checkpoint_after_verified_send(self):
        from storage.workbench_checkpoint import load_checkpoint, save_checkpoint
        q = Queue()
        lead = 'a' * 64
        q.rows['生日祝福'] = [lead]
        def back():
            raise TimeoutError('未返回列表')
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'checkpoint.json'
            with self.assertRaises(TimeoutError):
                process_pending(q.select, q.head, q.send, back,
                                save=lambda state: save_checkpoint(path, state))
            self.assertEqual(load_checkpoint(path), {lead: 'sent'})

    def test_resume_does_not_send_checkpointed_items(self):
        q = Queue()
        state = {'b1': 'sent', 'b2': 'skipped'}
        def next_row(excluded):
            return next((row for row in q.rows[q.kind] if row not in excluded), None)
        self.assertEqual(process_pending(q.select, q.head, q.send, q.back,
                                         next_row=next_row, checkpoint=state), 2)
        self.assertEqual(state, {'b1': 'sent', 'b2': 'skipped', 't1': 'sent'})

    def test_unknown_previous_send_is_skipped_without_resend(self):
        q = Queue()
        state = {'b1': 'pending'}
        def send(kind, lead):
            q.events.append(('send', kind, lead))
            q.rows[kind].remove(lead)
            return True
        def next_row(excluded):
            return next((row for row in q.rows[q.kind] if row not in excluded), None)
        self.assertEqual(process_pending(q.select, q.head, send, q.back,
                                         next_row=next_row, checkpoint=state), 2)
        self.assertEqual(state['b1'], 'pending')
        self.assertEqual(state['b2'], 'sent')
        self.assertEqual(state['t1'], 'sent')
        self.assertFalse(any(event[0] == 'send' and event[2] == 'b1' for event in q.events))

    def test_navigation_retry_does_not_replay_send(self):
        from wecom.workbench_leads import recover_navigation
        q = Queue()
        attempts = iter((False, True, True, True))
        def back():
            if not next(attempts):
                raise TimeoutError()
            q.back()
        result = process_pending(q.select, q.head, q.send,
                                 lambda: recover_navigation(back, lambda: None))
        self.assertEqual(result, 3)
        self.assertEqual(sum(event[0] == 'send' for event in q.events), 3)

    def test_pre_send_skip_returns_and_continues(self):
        from wecom.workbench_leads import SKIP_BEFORE_SEND
        q = Queue()
        def send(kind, lead):
            if lead == 'b1':
                return SKIP_BEFORE_SEND
            q.rows[kind].remove(lead)
            return True
        def next_row(skipped):
            return next((row for row in q.rows[q.kind] if row not in skipped), None)
        self.assertEqual(process_pending(q.select, q.head, send, q.back, next_row=next_row), 2)
        self.assertEqual(q.rows['生日祝福'], ['b1'])
        self.assertEqual(q.events.count(('back',)), 3)

    def test_birthday_first_and_only_current_head(self):
        q = Queue()
        self.assertEqual(process_pending(q.select, q.head, q.send, q.back), 3)
        self.assertEqual(q.events, [('filter', '生日祝福'), ('send', '生日祝福', 'b1'), ('back',),
                                   ('send', '生日祝福', 'b2'), ('back',),
                                   ('filter', '出行提醒'), ('send', '出行提醒', 't1'), ('back',)])

    def test_unchanged_head_stops_without_retry(self):
        q = Queue()
        q.advance = False
        with self.assertRaisesRegex(RuntimeError, '首条未变化'):
            process_pending(q.select, q.head, q.send, q.back)

    def test_limit_stops_after_requested_verified_sends_and_returns(self):
        q = Queue()
        self.assertEqual(process_pending(q.select, q.head, q.send, q.back, limit=1), 1)
        self.assertEqual(q.events, [('filter', '生日祝福'), ('send', '生日祝福', 'b1'), ('back',)])

    def test_limit_counts_skipped_attempts(self):
        from wecom.workbench_leads import SKIP_BEFORE_SEND
        q = Queue()
        def send(kind, lead):
            q.events.append(('send', kind, lead))
            return SKIP_BEFORE_SEND
        def next_row(excluded):
            return next((row for row in q.rows[q.kind] if row not in excluded), None)
        self.assertEqual(process_pending(q.select, q.head, send, q.back, next_row=next_row, limit=1), 0)
        self.assertEqual(q.events, [('filter', '生日祝福'), ('send', '生日祝福', 'b1'), ('back',)])
        self.assertEqual(len(q.events), 3)

    def test_unconfirmed_send_stops_before_next_action(self):
        q = Queue()
        q.confirmed = False
        with self.assertRaisesRegex(RuntimeError, '未确认'):
            process_pending(q.select, q.head, q.send, q.back)
        self.assertEqual(len(q.events), 2)

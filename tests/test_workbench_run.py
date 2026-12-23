import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

# Load the native bridge outside patch.dict(sys.modules), which restores
# the module cache and would otherwise force an unsupported PyObjC reload.
from wecom.workbench_desktop import ax_click


class WorkbenchRunTests(unittest.TestCase):
    def test_back_does_not_rescan_a_verified_pending_page(self):
        runner = _load_runner('_workbench_back_verified')
        with patch.object(runner, 'run', return_value='verified_pending') as run:
            runner.back_once()
        run.assert_called_once_with('workbench_nav.py', 'back')

    def test_child_failure_reports_captured_traceback(self):
        path = Path(__file__).resolve().parents[1] / 'wecom/workbench_desktop/workbench_run.py'
        spec = importlib.util.spec_from_file_location('_workbench_run_test', path)
        assert spec is not None and spec.loader is not None
        runner = importlib.util.module_from_spec(spec)
        probe = SimpleNamespace(app=None, attr=None, walk=None)
        with patch.dict(sys.modules, {'wecom.workbench_desktop.workbench_head_probe': probe}):
            spec.loader.exec_module(runner)
        error = subprocess.CalledProcessError(
            1, ['child'], output='customer text\n未发送：剪贴板话术无法识别\nTraceback (most recent call last):\nTimeoutError: 企微界面未就绪\n'
        )
        log = io.StringIO()
        with patch.object(runner.subprocess, 'check_output', side_effect=error):
            with contextlib.redirect_stderr(log), self.assertRaises(subprocess.CalledProcessError):
                runner.run('chen_send.py')
        self.assertIn('chen_send.py', log.getvalue())
        self.assertIn('TimeoutError: 企微界面未就绪', log.getvalue())
        self.assertIn('未发送：剪贴板话术无法识别', log.getvalue())
        self.assertNotIn('customer text', log.getvalue())

    def test_verified_send_receives_lead_hash(self):
        path = Path(__file__).resolve().parents[1] / 'wecom/workbench_desktop/workbench_run.py'
        spec = importlib.util.spec_from_file_location('_workbench_run_hash', path)
        assert spec is not None and spec.loader is not None
        runner = importlib.util.module_from_spec(spec)
        probe = SimpleNamespace(app=None, attr=None, walk=None)
        with patch.dict(sys.modules, {'wecom.workbench_desktop.workbench_head_probe': probe}):
            spec.loader.exec_module(runner)
        calls = []
        def fake(command, env=None, **kwargs):
            calls.append((command[2], env))
            return 'clicked head\ncomposer_cleared True\nmessage_readback True\n'
        runner.kind = '出行提醒'
        with patch.object(runner.subprocess, 'check_output', side_effect=fake):
            self.assertTrue(runner.send('出行提醒', 'a' * 64))
        send_env = [env for module, env in calls if module.endswith('chen_send')]
        self.assertEqual(send_env[0]['LEAD_HASH'], 'a' * 64)
        self.assertEqual(send_env[0]['LEAD_KIND'], '出行提醒')


def _load_runner(name):
    path = Path(__file__).resolve().parents[1] / 'wecom/workbench_desktop/workbench_run.py'
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    runner = importlib.util.module_from_spec(spec)
    probe = SimpleNamespace(app=None, attr=None, walk=None)
    with patch.dict(sys.modules, {'wecom.workbench_desktop.workbench_head_probe': probe}):
        spec.loader.exec_module(runner)
    return runner


class PreSendFailureTests(unittest.TestCase):
    def test_foreground_timeout_retries_head_before_opening_template(self):
        runner = _load_runner('_workbench_run_foreground')
        head_attempts = []

        def fake(command, **kwargs):
            if command[2].endswith('workbench_nav'):
                head_attempts.append(command)
                if len(head_attempts) == 1:
                    raise subprocess.CalledProcessError(runner.FOREGROUND_TIMEOUT_EXIT, command)
                return 'clicked head\n'
            return 'composer_cleared True\nmessage_readback True\n'

        with patch.object(runner.subprocess, 'check_output', side_effect=fake), patch.object(runner.subprocess, 'run') as activate:
            self.assertIs(runner.send('出行提醒', 'a' * 64), True)
        self.assertEqual(len(head_attempts), 2)
        activate.assert_called_once()

    def test_stage_failure_skips_lead(self):
        runner = _load_runner('_workbench_run_skip_stage')
        runner.kind = '出行提醒'
        error = subprocess.CalledProcessError(1, ['weather_pick'])
        with patch.object(runner.subprocess, 'check_output', side_effect=error):
            self.assertIs(runner.send('出行提醒', 'b' * 64), runner.SKIP_BEFORE_SEND)

    def test_pre_enter_exit_skips_lead(self):
        runner = _load_runner('_workbench_run_skip_enter')
        runner.kind = '出行提醒'
        def fake(command, env=None, **kwargs):
            if command[2].endswith('chen_send'):
                raise subprocess.CalledProcessError(runner.PRE_ENTER_EXIT, command)
            return 'clicked head\n'
        with patch.object(runner.subprocess, 'check_output', side_effect=fake):
            self.assertIs(runner.send('出行提醒', 'c' * 64), runner.SKIP_BEFORE_SEND)

    def test_ambiguous_send_result_stops_batch(self):
        runner = _load_runner('_workbench_run_ambiguous')
        runner.kind = '出行提醒'
        def fake(command, env=None, **kwargs):
            if command[2].endswith('chen_send'):
                raise subprocess.CalledProcessError(1, command)
            return 'clicked head\n'
        with patch.object(runner.subprocess, 'check_output', side_effect=fake):
            with self.assertRaises(subprocess.CalledProcessError):
                runner.send('出行提醒', 'd' * 64)

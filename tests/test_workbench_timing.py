import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from wecom.workbench_desktop import timing


def _load_runner(name):
    path = Path(__file__).resolve().parents[1] / 'wecom/workbench_desktop/workbench_run.py'
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    runner = importlib.util.module_from_spec(spec)
    probe = SimpleNamespace(app=None, attr=None, walk=None)
    with patch.dict(sys.modules, {'wecom.workbench_desktop.workbench_head_probe': probe}):
        spec.loader.exec_module(runner)
    return runner


class WorkbenchTimingTests(unittest.TestCase):
    def test_parse_timing_lines_extracts_steps_and_details(self):
        sample = (
            'normal line\n'
            '耗时 nav_back.启动导入 0.42s\n'
            '耗时 nav_back.等工作台出现 12.34s（8 次轮询）\n'
            '耗时 bad_line nope\n'
        )
        entries = timing.parse_timing_lines(sample)
        self.assertEqual(entries, [
            {'step': 'nav_back.启动导入', 'seconds': 0.42, 'detail': ''},
            {'step': 'nav_back.等工作台出现', 'seconds': 12.34, 'detail': '8 次轮询'},
        ])

    def test_measure_and_append_record(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            with timing.measure('nav_back', '测试阶段') as info:
                info['detail'] = '2 次'
        parsed = timing.parse_timing_lines(buf.getvalue())
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]['step'], 'nav_back.测试阶段')
        self.assertEqual(parsed[0]['detail'], '2 次')

        with TemporaryDirectory() as tmp:
            log_path = Path(tmp) / 'workbench-timing.jsonl'
            timing.append_record(log_path, {'step': 'nav_back', 'seconds': 1.23})
            lines = log_path.read_text(encoding='utf-8').splitlines()
            self.assertEqual(len(lines), 1)
            row = json.loads(lines[0])
            self.assertEqual(row['step'], 'nav_back')
            self.assertEqual(row['seconds'], 1.23)
            self.assertIn('ts', row)

    def test_run_passes_spawn_time_and_forwards_timing_lines(self):
        runner = _load_runner('_workbench_run_timing')
        captured_env = {}

        def fake(command, env=None, **kwargs):
            captured_env.update(env or {})
            return 'customer secret\n耗时 nav_back.首次扫描窗口 1.50s（300 节点）\nverified_pending\n'

        out = io.StringIO()
        with patch.object(runner.subprocess, 'check_output', side_effect=fake):
            with contextlib.redirect_stdout(out):
                runner.run('workbench_nav.py', 'back')

        self.assertIn(timing.SPAWN_AT_ENV, captured_env)
        self.assertIn('耗时 nav_back.首次扫描窗口 1.50s（300 节点）', out.getvalue())
        self.assertNotIn('customer secret', out.getvalue())
        self.assertEqual(runner._batch_steps[-1]['step'], 'workbench_nav back')
        self.assertEqual(runner._batch_steps[-1]['substeps'][0]['step'], 'nav_back.首次扫描窗口')


if __name__ == '__main__':
    unittest.main()

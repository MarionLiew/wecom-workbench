from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import workbench_leads


class WorkbenchCliTests(unittest.TestCase):
    def test_default_is_read_only_preflight(self):
        with patch.object(workbench_leads, 'preflight') as check:
            workbench_leads.main([])
        check.assert_called_once_with()

    def test_send_requires_config_before_preflight(self):
        with TemporaryDirectory() as directory, self.assertRaises(SystemExit) as error:
            workbench_leads.main(['--send', '--config', str(Path(directory) / 'missing.toml')])
        self.assertEqual(error.exception.code, 2)

    def test_send_uses_configured_template_without_template_argument(self):
        from wecom.workbench_desktop import workbench_run

        with TemporaryDirectory() as directory:
            config = Path(directory) / 'workbench.toml'
            config.write_text('travel_template = "同事的出行话术"\n', encoding='utf-8')
            with patch.object(workbench_leads, 'preflight'), patch.object(workbench_run, 'run_batch') as run:
                workbench_leads.main(['--send', '--config', str(config)])
        run.assert_called_once_with('同事的出行话术', crowds=(), today=False, urgency=(), limit=None, kinds=(), rail_index=None)

    def test_filter_arguments_reach_batch(self):
        from wecom.workbench_desktop import workbench_run

        with patch.object(workbench_leads, 'load_travel_template', return_value='测试话术'), \
             patch.object(workbench_leads, 'preflight'), patch.object(workbench_run, 'run_batch') as run:
            workbench_leads.main(['--send', '--crowd', 'A', 'C', '-today', '--urgency', '紧急', '特急'])
        run.assert_called_once_with('测试话术', crowds=('A', 'C'), today=True, urgency=('紧急', '特急'), limit=None, kinds=(), rail_index=None)

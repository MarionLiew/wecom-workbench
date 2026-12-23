import unittest

from wecom.workbench_desktop import workbench_filter


class WorkbenchFilterDefaultsTests(unittest.TestCase):
    def test_both_lead_types_require_added_wecom_contact(self):
        for kind in ('生日祝福', '出行提醒'):
            with self.subTest(kind=kind):
                self.assertIn(('企业微信', ('未添加', '已添加'), ('已添加',)), workbench_filter.required_chips(kind))

    def test_flight_restrictions_are_only_for_travel(self):
        self.assertEqual(len(workbench_filter.required_chips('生日祝福')), 1)
        self.assertIn(('是否发生航班变动', ('是', '否'), ('否',)), workbench_filter.required_chips('出行提醒'))
        self.assertIn(('是否代码共享航班', ('是', '否'), ('否',)), workbench_filter.required_chips('出行提醒'))

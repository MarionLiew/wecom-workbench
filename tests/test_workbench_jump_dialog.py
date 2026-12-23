import unittest

from wecom.workbench_desktop import jump_dialog


class JumpDialogTests(unittest.TestCase):
    def test_visible_confirm_is_not_ready_while_dialog_is_loading(self):
        button = {'AXEnabled': True}
        spinner = {'AXDOMClassList': ['van-loading']}
        dialog = {'AXDOMClassList': ['van-dialog'], 'children': [spinner, button]}
        button['AXParent'] = dialog

        def walk(node):
            yield node
            for child in node.get('children', []):
                yield from walk(child)

        self.assertFalse(jump_dialog.confirm_ready(button, dict.get, walk))
        dialog['children'].remove(spinner)
        self.assertTrue(jump_dialog.confirm_ready(button, dict.get, walk))
        button['AXEnabled'] = False
        self.assertFalse(jump_dialog.confirm_ready(button, dict.get, walk))

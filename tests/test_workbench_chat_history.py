import unittest

from wecom.workbench_desktop.chat_history import history_table


class ChatHistoryTests(unittest.TestCase):
    def test_uses_sibling_message_table_not_other_window_tables(self):
        composer = {'role': 'AXTextArea'}
        composer_scroll = {'role': 'AXScrollArea', 'children': [composer]}
        other_table = {'role': 'AXTable'}
        message_table = {'role': 'AXTable'}
        history_scroll = {'role': 'AXScrollArea', 'children': [message_table]}
        split = {'role': 'AXSplitGroup', 'children': [history_scroll, composer_scroll]}
        parent = {'role': 'AXWindow', 'children': [other_table, split]}
        composer['parent'] = composer_scroll
        composer_scroll['parent'] = split
        split['parent'] = parent
        self.assertIs(history_table(composer, self.attr, self.same), message_table)
        split['children'].append({'role': 'AXScrollArea', 'children': [other_table]})
        self.assertIsNone(history_table(composer, self.attr, self.same))

    @staticmethod
    def attr(node, key, default=None):
        return node.get(key.removeprefix('AX').lower(), default)

    @staticmethod
    def same(first, second):
        return first is second

"""Locate the message table beside the active single-chat composer."""


def history_table(composer, attr, same):
    if attr(composer, 'AXRole') != 'AXTextArea':
        return None
    scroll = attr(composer, 'AXParent')
    if scroll is None or attr(scroll, 'AXRole') != 'AXScrollArea':
        return None
    split = attr(scroll, 'AXParent')
    if split is None or attr(split, 'AXRole') != 'AXSplitGroup':
        return None
    tables = [table for sibling in attr(split, 'AXChildren', [])
              if attr(sibling, 'AXRole') == 'AXScrollArea' and not same(sibling, scroll)
              for table in attr(sibling, 'AXChildren', [])
              if attr(table, 'AXRole') == 'AXTable']
    return tables[0] if len(tables) == 1 else None

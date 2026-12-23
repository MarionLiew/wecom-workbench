"""Accessibility readiness check for the copy-and-jump dialog."""

DIALOG_CLASSES = {'van-dialog', 'van-popup'}
LOADING_CLASSES = {'van-loading', 'van-loading__spinner', 'van-button--loading', 'van-skeleton', 'is-loading'}


def confirm_ready(button, attr, walk):
    if not attr(button, 'AXEnabled', False):
        return False
    dialog = attr(button, 'AXParent')
    fallback = dialog or button
    for _ in range(8):
        if dialog is None or attr(dialog, 'AXRole') in ('AXWebArea', 'AXWindow'):
            break
        if DIALOG_CLASSES.intersection(attr(dialog, 'AXDOMClassList', []) or []):
            fallback = dialog
            break
        dialog = attr(dialog, 'AXParent')
    for node in walk(fallback):
        if (attr(node, 'AXElementBusy', False) or attr(node, 'AXRole') in ('AXBusyIndicator', 'AXProgressIndicator')
                or LOADING_CLASSES.intersection(attr(node, 'AXDOMClassList', []) or [])):
            return False
    return True

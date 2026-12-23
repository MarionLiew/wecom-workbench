"""桌面点击：先确认 AX 命中目标控件，再投递鼠标事件。

页面重绘会让同一控件的实时边界移动，一次命中失败不代表点不到，
因此每次尝试都重新读取实时边界；命中校验不通过就不点击。

命中判定：点位命中的元素是目标本身、目标的子孙，或目标的近祖先
（例如卡片容器）都算命中；这样既不会因为网页把文本包在容器里而误判，
也不会接受落到相邻卡片或整页的点位。
"""
import time

import ApplicationServices as AX
import Quartz as Q
from CoreFoundation import CFEqual

ANCESTOR_HOPS = 10


def _chain(node, hops):
    for _ in range(hops):
        if node is None:
            return
        yield node
        err, node = AX.AXUIElementCopyAttributeValue(node, 'AXParent', None)
        if err:
            return


def _hit_matches(hit, target):
    if hit is None:
        return False
    if any(CFEqual(node, target) for node in _chain(hit, 10)):
        return True
    return any(CFEqual(node, hit) for node in _chain(target, ANCESTOR_HOPS))


def _role(node):
    if node is None:
        return None
    err, val = AX.AXUIElementCopyAttributeValue(node, 'AXRole', None)
    if err == 0 and val is not None:
        return val
    return getattr(node, 'AXRole', None)


def _point(element, point):
    if point is not None:
        return point
    x, y = element.AXPosition
    w, h = element.AXSize
    if w <= 0 or h <= 0:
        return None
    return x + w / 2, y + h / 2


def click(element, pid, point=None, attempts=3, pause=.3):
    """投递一次已验证命中的点击，返回是否已投递。"""
    ax = AX.AXUIElementCreateApplication(pid)
    for _ in range(attempts):
        position = _point(element, point)
        if position is not None:
            err, hit = AX.AXUIElementCopyElementAtPosition(ax, *position, None)
            if not err and _hit_matches(hit, element.ref):
                for event_type in (Q.kCGEventMouseMoved, Q.kCGEventLeftMouseDown, Q.kCGEventLeftMouseUp):
                    event = Q.CGEventCreateMouseEvent(None, event_type, position, Q.kCGMouseButtonLeft)
                    Q.CGEventSetIntegerValueField(event, Q.kCGMouseEventClickState, 1)
                    Q.CGEventPost(Q.kCGHIDEventTap, event)
                    time.sleep(.12)
                return True
            # 只打印角色，避免把客户名称写进日志。
            print('点击未命中：点位角色', _role(hit), '目标角色', _role(element), flush=True)
        time.sleep(pause)
    return False

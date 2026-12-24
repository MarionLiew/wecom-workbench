"""Read-only checks for the manually launched macOS batch."""
import fcntl
from pathlib import Path

import ApplicationServices as AX
from AppKit import NSRunningApplication
from atomacos import getAppRefByBundleId

from storage.workbench_checkpoint import load_checkpoint


def state_dir():
    return Path.home() / 'Library' / 'Caches' / 'wechat-autoreply'


def find_wecom_app():
    apps = NSRunningApplication.runningApplicationsWithBundleIdentifier_('com.tencent.WeWorkMac')
    if len(apps) > 1:
        def main_windows(a):
            err, wins = AX.AXUIElementCopyAttributeValue(AX.AXUIElementCreateApplication(a.processIdentifier()), 'AXWindows', None)
            if err or not wins:
                return 0
            return sum(1 for w in wins if AX.AXUIElementCopyAttributeValue(w, 'AXTitle', None)[1] == '企业微信')
        titled = [a for a in apps if main_windows(a) > 0]
        if titled:
            apps = titled
        else:
            apps = [a for a in apps if not (res := AX.AXUIElementCopyAttributeValue(AX.AXUIElementCreateApplication(a.processIdentifier()), 'AXWindows', None))[0] and res[1]]
    if len(apps) != 1:
        detail = '、'.join(f'{a.processIdentifier()}:{a.localizedName()}' for a in apps) or '无'
        raise RuntimeError(f'请打开并登录一个企业微信客户端（当前识别到 {len(apps)} 个：{detail}）。')
    return apps[0]


def check():
    if not AX.AXIsProcessTrusted():
        raise RuntimeError('请在系统设置 → 隐私与安全性 → 辅助功能中允许当前终端。')
    target = find_wecom_app()
    app = AX.AXUIElementCreateApplication(target.processIdentifier())
    AX.AXUIElementSetMessagingTimeout(app, 3)
    error, windows = AX.AXUIElementCopyAttributeValue(app, 'AXWindows', None)
    if error or not windows:
        raise RuntimeError(f'无法读取企微窗口（AX {error}），请打开企微主窗口。')
    if getAppRefByBundleId('com.tencent.WeWorkMac') is None:
        raise RuntimeError('桌面驱动未能识别企微客户端。')

    state = state_dir()
    try:
        lock = (state / 'workbench-run.lock').open('r')
    except FileNotFoundError:
        lock = None
    if lock is not None:
        with lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError('已有工作台批次在运行。') from exc
            check_checkpoint(state)
    else:
        check_checkpoint(state)


def check_checkpoint(state):
    pending = sum(1 for status in load_checkpoint(state / 'workbench-checkpoint.json').values() if status == 'pending')
    if pending:
        print(f'提示：检测到 {pending} 条历史未确认发送（pending），将自动跳过且不重发，需人工核对。', flush=True)

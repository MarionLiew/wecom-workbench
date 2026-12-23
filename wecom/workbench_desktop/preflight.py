"""Read-only checks for the manually launched macOS batch."""
import fcntl
from pathlib import Path

import ApplicationServices as AX
from AppKit import NSRunningApplication
from atomacos import getAppRefByBundleId

from storage.workbench_checkpoint import load_checkpoint


def state_dir():
    return Path.home() / 'Library' / 'Caches' / 'wechat-autoreply'


def check():
    if not AX.AXIsProcessTrusted():
        raise RuntimeError('请在系统设置 → 隐私与安全性 → 辅助功能中允许当前终端。')
    apps = NSRunningApplication.runningApplicationsWithBundleIdentifier_('com.tencent.WeWorkMac')
    if len(apps) != 1:
        raise RuntimeError('请打开并登录一个企业微信客户端。')
    app = AX.AXUIElementCreateApplication(apps[0].processIdentifier())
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

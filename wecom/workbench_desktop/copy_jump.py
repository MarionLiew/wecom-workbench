import sys
from time import monotonic
from AppKit import NSPasteboard, NSRunningApplication, NSWorkspace
from wecom.workbench_desktop import ax_click
from wecom.workbench_desktop.jump_dialog import confirm_ready
from wecom.workbench_desktop.workbench_head_probe import app,attr,walk
from wecom.workbench_leads import click_when_ready, wait_ready
native, = NSRunningApplication.runningApplicationsWithBundleIdentifier_('com.tencent.WeWorkMac')
pid = native.processIdentifier()

def click_visible(button):
 if NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier() != pid:
  return False
 return ax_click.click(button,pid,attempts=1,pause=0)

def press(s):
 first_ready_at = None
 waiting_logged = False
 def button():
  nonlocal first_ready_at, waiting_logged
  if NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier() != pid:
   first_ready_at = None
   return None
  matches = [e for w in app.AXWindows for e in walk(w) if attr(e,'AXRole')=='AXButton' and attr(e,'AXTitle')==s]
  if len(matches)!=1:
   first_ready_at = None
   return None
  if s=='确认跳转':
   if not confirm_ready(matches[0],attr,walk):
    first_ready_at = None
    if not waiting_logged:
     print('跳转等待：确认按钮已出现，仍在加载或不可用',flush=True)
     waiting_logged = True
    return None
   if first_ready_at is None:
    first_ready_at = monotonic()
    return None
   if monotonic()-first_ready_at < .15:
    return None
  return matches[0]
 try:
  click_when_ready(button, click_visible)
 except TimeoutError as exc:
  raise RuntimeError(f'控件未就绪或无法点击：{s}') from exc
 print(s,flush=True)
confirm_only = '--confirm-only' in sys.argv
if not confirm_only:
 pasteboard = NSPasteboard.generalPasteboard()
 change_count = pasteboard.changeCount()
 started = monotonic()
 press('复制话术并跳转至单聊窗口')
press('确认跳转')
if not confirm_only:
 wait_ready(lambda: pasteboard.changeCount() != change_count, timeout=5)
 print(f'剪贴板更新耗时 {monotonic()-started:.2f}s',flush=True)

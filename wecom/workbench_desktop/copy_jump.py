import sys
from time import monotonic
import ApplicationServices as AX
from AppKit import NSPasteboard, NSRunningApplication, NSWorkspace
from wecom.workbench_desktop import ax_click, timing
from wecom.workbench_desktop.jump_dialog import confirm_ready
from wecom.workbench_desktop.workbench_head_probe import app,attr,walk
from wecom.workbench_leads import click_when_ready, wait_ready
timing.log_startup('copy_jump')
native, = NSRunningApplication.runningApplicationsWithBundleIdentifier_('com.tencent.WeWorkMac')
pid = native.processIdentifier()

def click_visible(button):
 if NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier() != pid:
  return False
 if AX.AXUIElementPerformAction(button.ref, 'AXPress') == 0:
  return True
 return ax_click.click(button,pid,attempts=1,pause=0)

def press(s):
 first_ready_at = None
 waiting_logged = False
 polls = 0
 busy_polls = 0
 def button():
  nonlocal first_ready_at, waiting_logged, polls, busy_polls
  polls += 1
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
    busy_polls += 1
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
 with timing.measure('copy_jump', f'点击_{s}', lambda _: f'轮询 {polls} 次' + (f'，加载等待 {busy_polls} 次' if busy_polls else '')):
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
 with timing.measure('copy_jump', '等剪贴板更新'):
  wait_ready(lambda: pasteboard.changeCount() != change_count, timeout=5)
 print(f'剪贴板更新耗时 {monotonic()-started:.2f}s',flush=True)

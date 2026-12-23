from wecom.workbench_desktop.workbench_head_probe import app,attr,walk
from wecom.workbench_desktop import ax_click
from AppKit import NSRunningApplication, NSWorkspace
import ApplicationServices as AX
import sys
from wecom.workbench_leads import click_when_ready
native,=NSRunningApplication.runningApplicationsWithBundleIdentifier_('com.tencent.WeWorkMac'); native.activateWithOptions_(2)
pid=native.processIdentifier()
def scan(): return [e for w in app.AXWindows for e in walk(w)]
def text(e): return ' '.join(str(attr(e,k,'')) for k in ('AXTitle','AXValue','AXDescription','AXHelp')).strip()
def loaded():
 if NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()!=pid:
  return None
 a=scan()
 buttons=[b for b in a if attr(b,'AXRole')=='AXButton' and text(b)=='去发送']
 if buttons and (any('生日祝福' in text(e) for e in a) if sys.argv[1]=='--birthday-first' else any(text(e)==sys.argv[1] for e in a)):
  return a,buttons
def pick(a,buttons):
 if sys.argv[1]=='--birthday-first':
  assert any('生日祝福' in text(e) for e in a if attr(e,'AXRole')=='AXStaticText')
  b=min(buttons,key=lambda e:e.AXPosition.y)
  assert sum(c.AXPosition.y==b.AXPosition.y for c in buttons)==1
  return b
 e,=[e for e in a if attr(e,'AXRole')=='AXStaticText' and text(e)==sys.argv[1]]
 x,y=e.AXPosition
 b,=[b for b in buttons if b.AXPosition.x>x and 0<=b.AXPosition.y-y<90]
 return b
def target():
 state=loaded()
 if state:
  return pick(*state)

def try_click(button):
 if NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()!=pid:
  return False
 if ax_click.click(button,pid,attempts=1,pause=0):
  return True
 AX.AXUIElementPerformAction(button.ref,'AXScrollToVisible')
 return False

click_when_ready(target,try_click,timeout=12)

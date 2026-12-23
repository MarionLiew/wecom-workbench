from wecom.workbench_desktop.workbench_head_probe import app,attr,walk
from wecom.workbench_desktop import ax_click, timing
from AppKit import NSRunningApplication, NSWorkspace
import ApplicationServices as AX
import os, sys, time
from wecom.workbench_leads import click_when_ready
timing.log_startup('weather_pick')
native,=NSRunningApplication.runningApplicationsWithBundleIdentifier_('com.tencent.WeWorkMac'); native.activateWithOptions_(2)
pid=native.processIdentifier()
scan_count = 0
scan_seconds = 0.0
click_attempts = 0
scroll_count = 0
hit_miss_logged = False
def scan():
 global scan_count, scan_seconds
 t0 = time.monotonic()
 try:
  return [e for w in app.AXWindows for e in walk(w)]
 finally:
  scan_count += 1
  scan_seconds += time.monotonic() - t0
def text(e): return ' '.join(str(attr(e,k,'')) for k in ('AXTitle','AXValue','AXDescription','AXHelp')).strip()
ALLOW_FIRST_FALLBACK = os.environ.get('LEAD_FILTER') == '全部'
FALLBACK_TRAVEL = '出行提醒'
fallback_logged = False
def loaded():
 if NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()!=pid:
  return None
 a=scan()
 buttons=[b for b in a if attr(b,'AXRole')=='AXButton' and text(b)=='去发送']
 if not buttons:
  return None
 if sys.argv[1]=='--birthday-first':
  if any('生日祝福' in text(e) for e in a):
   return a,buttons
  return None
 if ALLOW_FIRST_FALLBACK or any(text(e)==sys.argv[1] for e in a) or any(text(e)==FALLBACK_TRAVEL for e in a):
  return a,buttons
def pick(a,buttons):
 global fallback_logged
 if sys.argv[1]=='--birthday-first':
  assert any('生日祝福' in text(e) for e in a if attr(e,'AXRole')=='AXStaticText')
  b=min(buttons,key=lambda e:e.AXPosition.y)
  assert sum(c.AXPosition.y==b.AXPosition.y for c in buttons)==1
  return b
 exact=[e for e in a if attr(e,'AXRole')=='AXStaticText' and text(e)==sys.argv[1]]
 if exact:
  e,=exact
 else:
  fallback=[e for e in a if attr(e,'AXRole')=='AXStaticText' and text(e)==FALLBACK_TRAVEL]
  if not fallback and ALLOW_FIRST_FALLBACK:
   b=min(buttons,key=lambda e:e.AXPosition.y)
   if not fallback_logged:
    fallback_logged=True
    timing.log('weather_pick','未找到指定话术改用备选',0.0,'第一条')
   return b
  e,=fallback
  if not fallback_logged:
   fallback_logged=True
   timing.log('weather_pick','未找到指定话术改用备选',0.0,FALLBACK_TRAVEL)
 x,y=e.AXPosition
 b,=[b for b in buttons if b.AXPosition.x>x and 0<=b.AXPosition.y-y<90]
 return b
def target():
 state=loaded()
 if state:
  return pick(*state)

def try_click(button):
 global click_attempts, scroll_count, hit_miss_logged
 if NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()!=pid:
  return False
 click_attempts += 1
 press_err = AX.AXUIElementPerformAction(button.ref, 'AXPress')
 if press_err == 0:
  return True
 if not hit_miss_logged:
  hit_miss_logged = True
  timing.log('weather_pick', 'AXPress未生效改用坐标点击', 0.0, f'press_err={press_err}')
 if ax_click.click(button,pid,attempts=1,pause=0):
  return True
 scroll_count += 1
 AX.AXUIElementPerformAction(button.ref,'AXScrollToVisible')
 return False

with timing.measure('weather_pick', '选话术并点去发送', lambda _: f'扫描 {scan_count} 次/{scan_seconds:.2f}s，点击 {click_attempts} 次，滚动 {scroll_count} 次'):
 click_when_ready(target,try_click,timeout=6)

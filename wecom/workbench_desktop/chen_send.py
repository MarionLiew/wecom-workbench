import os,re,sys,subprocess,time
import Quartz as Q
from AppKit import NSRunningApplication,NSWorkspace
from CoreFoundation import CFEqual
from wecom.workbench_desktop import timing
from wecom.workbench_desktop.chat_history import history_table
from wecom.workbench_desktop.workbench_head_probe import app,attr,walk
from wecom.workbench_leads import PRE_ENTER_EXIT, PRE_SEND_TIMEOUT_EXIT, find_shallow, wait_chat_transition, wait_ready
timing.log_startup('chen_send')
started = time.monotonic()
header_seconds = 0.0
header_checks = 0
ready_checks = 0
front_false = 0
focus_not_textarea = 0
focus_nonempty = 0
dialog_check_seconds = 0.0
retry_confirm_seconds = 0.0
def stop_before_enter(reason):
 # 回车之前失败 = 消息没发出去，父进程可以跳过这条线索继续下一条
 print('未发送：'+reason,flush=True)
 raise SystemExit(PRE_ENTER_EXIT)
with timing.measure('chen_send', '激活与读剪贴板'):
 native,=NSRunningApplication.runningApplicationsWithBundleIdentifier_('com.tencent.WeWorkMac')
 if NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()!=native.processIdentifier():
  native.activateWithOptions_(2)
 p=subprocess.check_output(['pbpaste']).decode()
 if not p.strip(): stop_before_enter('剪贴板为空')
 m=(re.match(r'(.{2,5})(?:女士|先生)您好',p)
    or re.match(r'(?:尊敬的|亲爱的)?\s*([\u4e00-\u9fff]{1,5})(?:女士|先生)',p))
 name=m.group(1) if m else ''
def front():
 if NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()!=native.processIdentifier(): stop_before_enter('企微不在前台')
def find_header():
 if not name:
  return True
 w=app.AXWindows[0]; x,y=w.AXPosition
 def matches(e):
  return (attr(e,'AXRole')=='AXStaticText' and any(str(attr(e,k,'')).startswith(name) for k in ('AXValue','AXTitle'))
          and (q:=attr(e,'AXPosition')) and x+290<q.x<x+470 and y<q.y<y+55)
 return find_shallow(w,lambda e: attr(e,'AXChildren',[]),matches) is not None
def header():
 global header_seconds,header_checks
 check_started=time.monotonic()
 try:
  return find_header()
 finally:
  header_seconds+=time.monotonic()-check_started
  header_checks+=1
def key(code,flags=0):
 for down in (True,False):
  ev=Q.CGEventCreateKeyboardEvent(None,code,down); Q.CGEventSetFlags(ev,flags); Q.CGEventPost(Q.kCGHIDEventTap,ev)
def focus(): return attr(app,'AXFocusedUIElement')
norm=lambda s:' '.join(str(s).split())
normalized_message=norm(p)
def ready():
 global ready_checks, focus_not_textarea, focus_nonempty
 ready_checks += 1
 f=focus()
 if attr(f,'AXRole')!='AXTextArea':
  focus_not_textarea += 1
  return False
 if attr(f,'AXValue') and not ('--resume-draft' in __import__('sys').argv and norm(attr(f,'AXValue'))==norm(p)):
  focus_nonempty += 1
  return False
 return header()
# The copied template can be ready before the native single-chat composer mounts.
def original_dialog_open():
 global dialog_check_seconds
 t0 = time.monotonic()
 try:
  if NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()!=native.processIdentifier():
   return False
  nodes=[e for w in app.AXWindows for e in walk(w)]
  return (any(attr(e,'AXRole')=='AXWebArea' and attr(e,'AXDescription')=='经营线索详情' for e in nodes)
          and sum(attr(e,'AXRole')=='AXButton' and attr(e,'AXTitle')=='确认跳转' for e in nodes)==1)
 finally:
  dialog_check_seconds += time.monotonic() - t0
def retry_confirm():
 global retry_confirm_seconds
 t0 = time.monotonic()
 command=[sys.executable,'-m','wecom.workbench_desktop.copy_jump','--confirm-only']
 try:
  subprocess.run(command,check=True,timeout=12,capture_output=True)
 except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
  stop_before_enter('确认跳转重试未完成')
 finally:
  retry_confirm_seconds += time.monotonic() - t0
 print('原确认对话框仍在，已重试跳转一次',flush=True)
def check_front_and_ready():
 global front_false
 if NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()!=native.processIdentifier():
  front_false += 1
  return False
 return ready()
ready_started=time.monotonic()
try:
 wait_chat_transition(check_front_and_ready,
                      original_dialog_open,retry_confirm)
except TimeoutError as exc:
 foreground=NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()==native.processIdentifier()
 f=focus()
 if foreground and any(attr(e,'AXDescription')=='经营线索详情' for w in app.AXWindows for e in walk(w)):
  raise SystemExit(PRE_SEND_TIMEOUT_EXIT) from exc
 stop_before_enter(f'未进入目标单聊窗口：企微前台={foreground}，目标标题匹配={header()}，输入框聚焦={attr(f,"AXRole")=="AXTextArea"}，聚焦元素为空={not attr(f,"AXValue")}')
finally:
 ready_done=time.monotonic()
 ready_detail = f'轮询 {ready_checks} 次，查标题 {header_seconds:.2f}s/{header_checks} 次，非输入框 {focus_not_textarea} 次，非空 {focus_nonempty} 次，非前台 {front_false} 次'
 if dialog_check_seconds > 0:
  ready_detail += f'，查原弹窗 {dialog_check_seconds:.2f}s'
 if retry_confirm_seconds > 0:
  ready_detail += f'，重试确认 {retry_confirm_seconds:.2f}s'
 timing.log('chen_send', '等目标聊天和空输入框', ready_done-ready_started, ready_detail)
 print(f'单聊耗时 等目标聊天和空输入框 {ready_done-ready_started:.2f}s（其中查标题 {header_seconds:.2f}s / {header_checks} 次）',flush=True)
front()
if '--probe' in __import__('sys').argv:
 print('目标会话及空输入框已就绪，未粘贴或发送',flush=True)
 raise SystemExit
composer=focus()
same=lambda a,b: CFEqual(a.ref,b.ref)
def has_message(roots):
 return any(attr(e,'AXRole') in ('AXStaticText','AXTextArea') and normalized_message==norm(attr(e,'AXValue','')) and not same(e,composer) for root in roots for e in walk(root))
def in_history():
 table=history_table(composer,attr,same)
 return has_message((table,) if table is not None else (app.AXWindows[0],))
history_started=time.monotonic()
table=history_table(composer,attr,same)
duplicate=has_message((table,) if table is not None else (app.AXWindows[0],))
scope='当前聊天消息表' if table is not None else '当前窗口回退'
history_elapsed = time.monotonic()-history_started
timing.log('chen_send', '粘贴前查历史去重', history_elapsed, scope)
print(f'单聊耗时 粘贴前查历史去重 {history_elapsed:.2f}s（{scope}）',flush=True)
if duplicate: stop_before_enter('相同话术已在当前会话')
if not attr(composer,'AXValue'):
 clipboard_started=time.monotonic()
 if p!=subprocess.check_output(['pbpaste']).decode(): stop_before_enter('剪贴板内容已变化')
 clipboard_elapsed = time.monotonic()-clipboard_started
 timing.log('chen_send', '粘贴前复核剪贴板', clipboard_elapsed)
 print(f'单聊耗时 粘贴前复核剪贴板 {clipboard_elapsed:.2f}s',flush=True)
 key(9,Q.kCGEventFlagMaskCommand)
pasted=time.monotonic()
try:
 wait_ready(lambda: norm(attr(focus(),'AXValue',''))==norm(p))
except TimeoutError as exc:
 if not attr(composer,'AXValue') and header(): raise SystemExit(PRE_SEND_TIMEOUT_EXIT) from exc
 stop_before_enter('粘贴未生效或输入框内容不符')
paste_seen=time.monotonic()
timing.log('chen_send', '等输入框读回粘贴内容', paste_seen-pasted)
print(f'单聊耗时 等输入框读回粘贴内容 {paste_seen-pasted:.2f}s',flush=True)
if not header(): stop_before_enter('目标会话标题不匹配')
header_recheck = time.monotonic()-paste_seen
timing.log('chen_send', '回车前复核聊天标题', header_recheck)
print(f'单聊耗时 回车前复核聊天标题 {header_recheck:.2f}s',flush=True)
front()
if norm(attr(focus(),'AXValue',''))!=norm(p): stop_before_enter('输入框内容与话术不一致')
key(36)
entered=time.monotonic()
# 回车之后结果不明，不自动重发，交给人工核对。
confirm_polls = 0
def confirmed():
 global confirm_polls
 confirm_polls += 1
 return not attr(focus(),'AXValue') and in_history()
wait_ready(confirmed)
confirm_elapsed = time.monotonic()-entered
timing.log('chen_send', '回车至确认', confirm_elapsed, f'轮询 {confirm_polls} 次')
print(f'单聊耗时 跳转后至粘贴 {pasted-started:.2f}s / 粘贴至回车 {entered-pasted:.2f}s / 回车至确认 {confirm_elapsed:.2f}s',flush=True)
print('composer_cleared True',flush=True)
print('message_readback True',flush=True)
if os.environ.get('LEAD_HASH'):
 from storage import leads_log
 leads_log.record_lead_sent(name,os.environ['LEAD_HASH'])

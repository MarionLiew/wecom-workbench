import hashlib, json, os, subprocess, sys, time
from pathlib import Path
from wecom.workbench_desktop.workbench_head_probe import app, attr, walk
from wecom.workbench_desktop import ax_click, timing
from storage.workbench_checkpoint import load_checkpoint, save_checkpoint
from wecom.workbench_leads import FOREGROUND_TIMEOUT_EXIT, LEAD_TYPES, NO_NEW_ROWS, PRE_ENTER_EXIT, PRE_SEND_TIMEOUT_EXIT, SKIP_BEFORE_SEND, IncompleteBatchError, process_pending, recover_navigation

kind=''
_timing_log_path = None
_batch_id = ''
_batch_steps = []

def _record_step(step_name, seconds, substeps=None, **meta):
    entry = {'batch_id': _batch_id, 'kind': kind, 'step': step_name, 'seconds': round(seconds, 3), **meta}
    if substeps:
        entry['substeps'] = substeps
    _batch_steps.append(entry)
    if _timing_log_path is not None:
        timing.append_record(_timing_log_path, entry)

def run(script,*args,**extra):
    started = time.monotonic()
    label = Path(script).stem + (f' {args[0]}' if args and args[0] in ('back', 'filter', 'head') else '')
    output = ''
    meta = {}
    try:
        output = subprocess.check_output(
            [sys.executable,'-m',f'wecom.workbench_desktop.{Path(script).stem}',*args],
            env={**os.environ,'LEAD_FILTER':kind,timing.SPAWN_AT_ENV:f'{started:.6f}',**extra},
            text=True,stderr=subprocess.STDOUT,timeout=90,
        )
        for line in output.splitlines():
            if line.startswith(timing.TIMING_PREFIX):
                print(line, flush=True)
        return output
    except subprocess.CalledProcessError as exc:
        output = exc.output or ''
        marker = 'Traceback (most recent call last):'
        _, found, trace = output.partition(marker)
        print(f'{script} 失败（退出码 {exc.returncode}）', file=sys.stderr, flush=True)
        for line in output.splitlines():
            if line.startswith((timing.TIMING_PREFIX,'未发送：','筛选步骤耗时 ','筛选读回 ','筛选字段快照','剪贴板更新耗时 ','跳转等待：','单聊耗时 ')):
                print(line,file=sys.stderr,flush=True)
        if found:
            print(found + trace, file=sys.stderr, flush=True)
        meta['returncode'] = exc.returncode
        if found and trace.strip():
            meta['error'] = trace.strip().splitlines()[-1][:200]
        raise
    finally:
        elapsed = time.monotonic() - started
        print(f'步骤耗时 {Path(script).stem} {elapsed:.2f}s', flush=True)
        _record_step(label, elapsed, substeps=timing.parse_timing_lines(output), **meta)
def text(e):
    return ' '.join(str(attr(e,k,'')) for k in ('AXValue','AXTitle','AXDescription','AXHelp')).strip()
def pages():
    return [e for w in app.AXWindows for e in walk(w) if attr(e,'AXRole')=='AXWebArea']
def back_once():
    start=time.monotonic()
    out=run('workbench_nav.py','back')
    if 'verified_pending' not in out: raise RuntimeError('未回到待处理列表')
    print(f'返回待处理 {time.monotonic()-start:.2f}s',flush=True)
def back():
    def attempt():
        try:
            back_once()
        except subprocess.CalledProcessError as exc:
            if exc.returncode != FOREGROUND_TIMEOUT_EXIT:
                raise
            raise TimeoutError('返回待处理前，企微未切到前台') from exc
    def reactivate():
        print('返回列表前台超时，重新激活企微后重试',flush=True)
        subprocess.run(['open','-b','com.tencent.WeWorkMac'],check=True,timeout=10)
    recover_navigation(attempt,reactivate)
def select(value,*,crowds=(),today=False,urgency=()):
    global kind
    kind=value
    # 筛选失败不该中断整轮：重试几次，仍失败就跳过这一类，继续处理另一类。
    failure='筛选未确认'
    for attempt in range(3):
        try:
            settings=json.dumps(dict(crowds=crowds,today=today,urgency=urgency),ensure_ascii=False)
            outcome=run('workbench_nav.py','filter',WORKBENCH_FILTERS=settings)
            for line in outcome.splitlines():
                if line.startswith(('筛选步骤耗时 ', '筛选读回 ')):
                    print(line,flush=True)
            if 'applied '+value in outcome:
                print('筛选',value,flush=True)
                return True
            failure='筛选未确认'
        except subprocess.CalledProcessError as exc:
            failure=f'筛选子步骤失败（退出码 {exc.returncode}）'
        if attempt<2:
            print(failure+'，等待后重试',flush=True)
            time.sleep(3)
    print(failure+'，本轮跳过该类型',value,flush=True)
    return False
def candidates(page, value):
    rows=[(e,text(e),q.y) for e in walk(page) if attr(e,'AXRole')=='AXStaticText' and (q:=attr(e,'AXPosition'))]
    result=[]; previous=float('-inf')
    seen_counts = {}
    for button,_,y in sorted((row for row in rows if row[1]=='去处理'),key=lambda row:row[2]):
        card=[s for _,s,t in rows if max(previous,y-270)<t<y and s]
        previous=y
        # 卡片可能包含多个"待处理"（主状态+子状态），只要至少有一个即可
        if card.count('待处理') < 1 or (value != '全部' and not any(value in s for s in card)):
            raise RuntimeError('线索类型或状态未验证')
        raw_card = repr(card)
        count = seen_counts.get(raw_card, 0)
        seen_counts[raw_card] = count + 1
        identity = raw_card if count == 0 else f'{raw_card}#{count}'
        result.append((hashlib.sha256(identity.encode()).hexdigest(),button))
    return result, [s for _,s,_ in rows]

def scroll_pending_list(page, last_button):
    import ApplicationServices as AX
    import Quartz as Q
    AX.AXUIElementPerformAction(last_button.ref, 'AXScrollToVisible')
    pos = attr(page, 'AXPosition')
    size = attr(page, 'AXSize')
    if pos is not None and size is not None:
        point = Q.CGPoint(pos.x + size.width / 2, pos.y + size.height * 0.7)
        for _ in range(3):
            ev = Q.CGEventCreateScrollWheelEvent(None, Q.kCGScrollEventUnitPixel, 1, -600)
            Q.CGEventSetLocation(ev, point)
            Q.CGEventPost(Q.kCGHIDEventTap, ev)
            time.sleep(.15)
    time.sleep(.8)

def head(skipped=()):
    started = time.monotonic()
    polls = 0
    scrolls = 0
    seen_keys = set()
    last_error = None
    for attempt in range(8):
        polls += 1
        p,=[e for e in pages() if attr(e,'AXDescription')=='经营线索']
        try:
            rows,labels=candidates(p,kind)
            last_error = None
        except RuntimeError as exc:
            last_error = exc
            if attempt < 7:
                time.sleep(.5)
                continue
            raise
        if rows:
            # 先打印候选卡片摘要，便于排查「线索类型或状态未验证」
            print('candidates count',len(rows),flush=True)
            remaining=next((key for key,_ in rows if key not in skipped),None)
            if remaining is not None:
                elapsed = time.monotonic() - started
                timing.log('head_scan', '读取待处理列表', elapsed, f'轮询 {polls} 次，滚动 {scrolls} 次，候选 {len(rows)} 条')
                _record_step('head_scan', elapsed, polls=polls, scrolls=scrolls, candidates=len(rows))
                return remaining
            current_keys = {key for key, _ in rows}
            if scrolls < 3 and (scrolls == 0 or current_keys != seen_keys):
                seen_keys = current_keys
                scrolls += 1
                print(f'当前屏均为已处理条目，向下滚动加载更多（第 {scrolls} 次）', flush=True)
                scroll_pending_list(p, rows[-1][1])
                continue
            elapsed = time.monotonic() - started
            timing.log('head_scan', '读取待处理列表', elapsed, f'轮询 {polls} 次，滚动 {scrolls} 次，候选 {len(rows)} 条')
            _record_step('head_scan', elapsed, polls=polls, scrolls=scrolls, candidates=len(rows))
            print('本类线索只剩已跳过/已发送的条目，本轮不再处理',flush=True)
            return NO_NEW_ROWS
        if any('没有' in s for s in labels) and not any('加载中' in s for s in labels):
            elapsed = time.monotonic() - started
            timing.log('head_scan', '读取待处理列表', elapsed, f'轮询 {polls} 次，空列表')
            _record_step('head_scan', elapsed, polls=polls, candidates=0)
            return None
        time.sleep(.5)
    raise RuntimeError('未确认列表为空')
def dismiss_overlay():
    # 跳过时可能残留话术弹窗，先关掉，否则回列表会失败。
    try:
        buttons=[e for w in app.AXWindows for e in walk(w) if attr(e,'AXRole')=='AXButton' and attr(e,'AXTitle')=='取消']
        if len(buttons)==1:
            from AppKit import NSRunningApplication
            pid=NSRunningApplication.runningApplicationsWithBundleIdentifier_('com.tencent.WeWorkMac')[0].processIdentifier()
            if ax_click.click(buttons[0],pid): print('已关闭残留弹窗',flush=True)
    except Exception as exc:
        print('关闭残留弹窗失败：',exc,flush=True)
def skip(reason,value,lead):
    print(f'已跳过（{reason}），未发送',value,lead[:12],flush=True)
    dismiss_overlay()
    return SKIP_BEFORE_SEND
def open_head(lead):
    try:
        return run('workbench_nav.py','head',lead)
    except subprocess.CalledProcessError as exc:
        if exc.returncode != FOREGROUND_TIMEOUT_EXIT:
            raise
        print('打开线索前企微未切到前台，重新激活后重试一次',flush=True)
        subprocess.run(['open','-b','com.tencent.WeWorkMac'],check=True,timeout=10)
        return run('workbench_nav.py','head',lead)

def send(value,lead,*,travel_template=''):
    # 回车之前的任何失败都说明消息没发出去，跳过这条继续下一条。
    try:
        if 'clicked head' not in open_head(lead): raise RuntimeError('未打开首条')
        print('已打开首条',value,lead[:12],flush=True)
        run('weather_pick.py','--birthday-first' if value=='生日祝福' else travel_template)
        print('已选话术并点击去发送',flush=True)
        copied=run('copy_jump.py')
        for line in copied.splitlines():
            if line.startswith(('剪贴板更新耗时 ', '跳转等待：')):
                print(line,flush=True)
        print('已点击复制话术并跳转',flush=True)
    except (subprocess.CalledProcessError,RuntimeError):
        return skip('打开线索或选择话术失败',value,lead)
    try:
        out=run('chen_send.py',LEAD_HASH=lead,LEAD_KIND=value)
    except subprocess.CalledProcessError as exc:
        if exc.returncode not in (PRE_SEND_TIMEOUT_EXIT,PRE_ENTER_EXIT):
            raise
        return skip('发送前检查未通过',value,lead)
    ok='composer_cleared True' in out and 'message_readback True' in out
    for line in out.splitlines():
        if line.startswith('单聊耗时 '):
            print(line,flush=True)
    if ok: print('已核实发送',value,lead[:12],flush=True)
    return ok
def run_batch(travel_template,*,crowds=(),today=False,urgency=(),limit=None,kinds=(),rail_index=None):
    global _timing_log_path, _batch_id, _batch_steps
    import fcntl
    from wecom.workbench_desktop.preflight import state_dir
    if rail_index is not None:
        os.environ['WORKBENCH_RAIL_INDEX'] = str(rail_index)
    state = state_dir()
    state.mkdir(parents=True, exist_ok=True)
    with (state/'workbench-run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        path = state/'workbench-checkpoint.json'
        checkpoint = load_checkpoint(path)
        pending_count = sum(1 for status in checkpoint.values() if status == 'pending')
        if pending_count:
            print(f'跳过 {pending_count} 条历史未确认发送（pending），不重发且不计入成功', flush=True)
        _timing_log_path = state/'workbench-timing.jsonl'
        _batch_id = time.strftime('%Y%m%d-%H%M%S')
        _batch_steps = []
        batch_started = time.monotonic()
        try:
            back()
            try:
                def send_lead(value,lead):
                    lead_started = time.monotonic()
                    res = send(value,lead,travel_template=travel_template)
                    elapsed = time.monotonic() - lead_started
                    outcome = 'sent' if res is True else ('skipped' if res is SKIP_BEFORE_SEND else 'unconfirmed')
                    timing.log('lead', '单条总耗时', elapsed, f'{value} {lead[:12]} {outcome}')
                    _record_step('lead_total', elapsed, lead=lead[:12], outcome=outcome)
                    return res
                def select_leads(value):
                    return select(value,crowds=crowds,today=today,urgency=urgency)
                resolved_kinds = tuple('全部' if k == 'all' else k for k in kinds) if kinds else LEAD_TYPES
                total = process_pending(select_leads,head,send_lead,back,next_row=head,checkpoint=checkpoint,
                                        save=lambda value: save_checkpoint(path,value),limit=limit,lead_types=resolved_kinds)
            except IncompleteBatchError:
                path.unlink(missing_ok=True)
                raise
            path.unlink(missing_ok=True)
            print('本轮完成，批次累计核实发送',total,flush=True)
        except Exception as exc:
            _record_step('batch_error', 0.0, error=f'{type(exc).__name__}: {exc}'[:200])
            raise
        finally:
            batch_elapsed = time.monotonic() - batch_started
            timing.log('batch', '批次总耗时', batch_elapsed, f'记录 {len(_batch_steps)} 步，日志 {_timing_log_path}')
            _record_step('batch_total', batch_elapsed, steps=len(_batch_steps))
            _timing_log_path = None

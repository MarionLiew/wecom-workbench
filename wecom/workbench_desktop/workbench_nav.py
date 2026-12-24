import atomacos, Quartz as Q, time
import sys
from wecom.workbench_desktop import ax_click, timing
from wecom.workbench_leads import FOREGROUND_TIMEOUT_EXIT, find_shallow, wait_pending_mount, wait_ready
import ApplicationServices as AX
from CoreFoundation import CFEqual
from AppKit import NSRunningApplication, NSWorkspace
from wecom.workbench_desktop.workbench_head_probe import attr, walk

stage = {'back': 'nav_back', 'head': 'nav_head', 'filter': 'nav_filter'}.get(sys.argv[1] if len(sys.argv) > 1 else '', 'nav')
timing.log_startup(stage)

app = atomacos.getAppRefByBundleId('com.tencent.WeWorkMac')
from wecom.workbench_desktop.preflight import find_wecom_app
native = find_wecom_app()
pid = native.processIdentifier()
def nodes():
    return list(walk(app.AXWindows[0]))
def box(e):
    x,y=e.AXPosition; w,h=e.AXSize
    return x,y,w,h
def label(e,s):
    return any(str(attr(e,k,'')).strip()==s for k in ('AXTitle','AXValue','AXDescription','AXHelp'))
def click(e, point=None):
    assert NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()==pid
    if point is None and AX.AXUIElementPerformAction(e.ref, 'AXPress') == 0:
        return
    assert ax_click.click(e,pid,point), 'AX hit did not match target'
def page(items):
    for e in items:
        if attr(e,'AXRole')=='AXWebArea' and attr(e,'AXDescription')=='经营线索':
            if any(label(n,'待处理') for n in walk(e)):
                print('verified_pending',flush=True)
                return True
    return False
def detail(items):
    return any(attr(e,'AXRole')=='AXWebArea' and attr(e,'AXDescription')=='经营线索详情' for e in items)
def back_from_detail(items):
    wx,wy,_,_=box(app.AXWindows[0]); toolbar=sorted([e for e in items if attr(e,'AXRole')=='AXButton' and (q:=attr(e,'AXPosition')) and 60<q.x-wx<190 and 32<q.y-wy<60], key=lambda e:box(e)[0]); assert len(toolbar)==3
    with timing.measure(stage, '点击详情返回按钮'):
        click(toolbar[0])
    polls = 0
    def check_page():
        nonlocal polls
        polls += 1
        return page(walk(app.AXWindows[0]))
    with timing.measure(stage, '等详情返回待处理', lambda _: f'{polls} 次轮询'):
        wait_ready(check_page)
with timing.measure(stage, '激活前台'):
    native.activateWithOptions_(2)
    try:
        wait_ready(lambda: NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()==pid)
    except TimeoutError:
        raise SystemExit(FOREGROUND_TIMEOUT_EXIT)
returning = sys.argv[1:]==['back']
if sys.argv[1:2]==['head']:
    import os
    from wecom.workbench_desktop.workbench_run import candidates
    with timing.measure(stage, '扫描窗口') as info:
        all_nodes = nodes()
        info['detail'] = f'{len(all_nodes)} 节点'
    p,=[e for e in all_nodes if attr(e,'AXRole')=='AXWebArea' and attr(e,'AXDescription')=='经营线索']
    with timing.measure(stage, '解析候选卡片') as info:
        rows,_=candidates(p,os.environ['LEAD_FILTER'])
        info['detail'] = f'{len(rows)} 条'
    matches=[button for key,button in rows if key==sys.argv[2]]
    if len(matches)!=1:
        print(f'未发送：未找到目标线索卡片（匹配 {len(matches)} 条，列表可能已刷新）',flush=True)
        raise SystemExit(1)
    button=matches[0]
    print('head click target',attr(button,'AXRole'),attr(button,'AXTitle'),flush=True)
    with timing.measure(stage, '滚动到可见'):
        AX.AXUIElementPerformAction(button.ref,'AXScrollToVisible'); time.sleep(.4)
    with timing.measure(stage, '点击去处理'):
        click(button)
    print('clicked head',flush=True)
    raise SystemExit
if sys.argv[1:]==['filter']:
    from wecom.workbench_desktop.workbench_filter import run
    run(nodes, label, click, attr, walk)
    raise SystemExit
def find_left_rail(root):
    def role(n, r): return attr(n, 'AXRole') == r
    def children(n): return attr(n, 'AXChildren', [])
    def rail_cells(t):
        if not role(t, 'AXTable'):
            return None
        rr = [r for r in children(t) if role(r, 'AXRow')]
        cells = [c for r in rr for c in children(r) if role(c, 'AXCell') and {'AXButton', 'AXImage'} <= {attr(q, 'AXRole') for q in children(c)}]
        return cells if len(cells) >= 6 else None
    table = find_shallow(root, children, lambda n: rail_cells(n) is not None)
    return rail_cells(table) if table is not None else None

def find_workbench_cell(rail):
    labels_summary = []
    for idx, cell in enumerate(rail):
        texts = []
        for n in walk(cell):
            for k in ('AXTitle', 'AXValue', 'AXDescription', 'AXHelp'):
                v = str(attr(n, k, '')).strip()
                if v and v not in texts:
                    texts.append(v)
        labels_summary.append(f'{idx}:{"/".join(texts) or "-"}')
        if any('工作台' in t for t in texts):
            timing.log(stage, '命中工作台图标', 0.0, f'idx={idx}')
            return cell
    import os
    fallback_idx = int(os.environ.get('WORKBENCH_RAIL_INDEX', '7'))
    timing.log(stage, '侧边栏未见工作台文字', 0.0, f'使用下标={fallback_idx}；' + ', '.join(labels_summary))
    return rail[fallback_idx] if 0 <= fallback_idx < len(rail) else rail[-1]

def switch_to_workbench():
    with timing.measure(stage, '查找左侧导航栏'):
        rail = find_left_rail(app.AXWindows[0])
        if rail is None:
            raise RuntimeError('未找到左侧导航栏')
        target_cell = find_workbench_cell(rail)
        print('nav geometry', [tuple(round(v) for v in box(c)) for c in rail], flush=True)
    with timing.measure(stage, '点击工作台图标'):
        click(target_cell)
    wb_polls = 0
    def workbench():
        nonlocal wb_polls
        wb_polls += 1
        a = nodes()
        return a if any(label(e, '工作台') or (attr(e, 'AXRole') == 'AXWebArea' and attr(e, 'AXDescription') in ('经营线索', '经营线索详情')) for e in a) else None
    with timing.measure(stage, '等工作台出现', lambda _: f'{wb_polls} 次轮询'):
        a = wait_ready(workbench)
    if detail(a):
        if returning:
            back_from_detail(a)
        else:
            print('restored_detail', flush=True)
        return
    with timing.measure(stage, '检查工作台已在待处理') as info:
        wb_pending = page(a)
        info['detail'] = '命中' if wb_pending else '未命中'
    if not wb_pending:
        tabs = [(t, u) for t in a if attr(t, 'AXRole') == 'AXStaticText' and label(t, '工作台') for u in a if attr(u, 'AXRole') == 'AXStaticText' and label(u, '经营线索') and abs(box(t)[1] - box(u)[1]) < 3 and box(u)[0] > box(t)[0]]
        if len(tabs) == 1:
            with timing.measure(stage, '点击经营线索标签'):
                click(tabs[0][1])
        elif not tabs:
            cards = [e for e in a if attr(e, 'AXRole') == 'AXGroup' and any(label(n, '经营线索') for n in attr(e, 'AXChildren', [])) and any(label(n, '客户经营线索推送工具') for n in attr(e, 'AXChildren', []))]
            print('cards', len(cards), flush=True)
            if not cards:
                raise RuntimeError('未找到经营线索卡片')
            card = min(cards, key=lambda e: box(e)[2] * box(e)[3])
            with timing.measure(stage, '点击经营线索卡片'):
                click(card)
        mount_polls = 0
        def check_mount():
            nonlocal mount_polls
            mount_polls += 1
            return page(walk(app.AXWindows[0]))
        with timing.measure(stage, '等经营线索挂载', lambda _: f'{mount_polls} 次轮询'):
            wait_pending_mount(check_mount)

if returning:
    switch_to_workbench()
    raise SystemExit
with timing.measure(stage, '首次扫描窗口') as info:
    a=nodes()
    info['detail'] = f'{len(a)} 节点'
with timing.measure(stage, '检查已在待处理') as info:
    already_pending = page(a)
    info['detail'] = '命中' if already_pending else '未命中'
if not already_pending:
    switch_to_workbench()

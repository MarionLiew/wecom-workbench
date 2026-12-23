import atomacos, Quartz as Q, time
import sys
from wecom.workbench_desktop import ax_click
from wecom.workbench_leads import FOREGROUND_TIMEOUT_EXIT, wait_pending_mount, wait_ready
import ApplicationServices as AX
from CoreFoundation import CFEqual
from AppKit import NSRunningApplication, NSWorkspace
from wecom.workbench_desktop.workbench_head_probe import attr, walk

app = atomacos.getAppRefByBundleId('com.tencent.WeWorkMac')
native, = NSRunningApplication.runningApplicationsWithBundleIdentifier_('com.tencent.WeWorkMac')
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
    click(toolbar[0]); wait_ready(lambda: page(walk(app.AXWindows[0])))
native.activateWithOptions_(2)
try:
    wait_ready(lambda: NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()==pid)
except TimeoutError:
    raise SystemExit(FOREGROUND_TIMEOUT_EXIT)
returning = sys.argv[1:]==['back']
if sys.argv[1:2]==['head']:
    import os
    from wecom.workbench_desktop.workbench_run import candidates
    p,=[e for e in nodes() if attr(e,'AXRole')=='AXWebArea' and attr(e,'AXDescription')=='经营线索']
    rows,_=candidates(p,os.environ['LEAD_FILTER'])
    button,=[button for key,button in rows if key==sys.argv[2]]
    print('head click target',attr(button,'AXRole'),attr(button,'AXTitle'),flush=True)
    AX.AXUIElementPerformAction(button.ref,'AXScrollToVisible'); time.sleep(.4)
    click(button); print('clicked head',flush=True)
    raise SystemExit
if sys.argv[1:]==['filter']:
    from wecom.workbench_desktop.workbench_filter import run
    run(nodes, label, click, attr, walk)
    raise SystemExit
a=nodes()
if not page(a):
    if returning and detail(a):
        back_from_detail(a); raise SystemExit
    def role(n,r): return attr(n,'AXRole')==r
    def children(n): return attr(n,'AXChildren',[])
    rails=[]
    for t in a:
        if not role(t,'AXTable'): continue
        rr=[r for r in children(t) if role(r,'AXRow')]
        cells=[c for r in rr for c in children(r) if role(c,'AXCell') and {'AXButton','AXImage'} <= {attr(q,'AXRole') for q in children(c)}]
        if len(cells)==12: rails.append(cells)
    print('matching_rails',len(rails),flush=True)
    rail,=rails
    print('nav geometry', [tuple(round(v) for v in box(c)) for c in rail],flush=True)
    click(rail[7])
    def workbench():
        a=nodes()
        return a if any(label(e,'工作台') or (attr(e,'AXRole')=='AXWebArea' and attr(e,'AXDescription') in ('经营线索','经营线索详情')) for e in a) else None
    a=wait_ready(workbench)
    if detail(a):
        if returning:
            back_from_detail(a)
        else:
            print('restored_detail',flush=True)
        raise SystemExit
    if not page(a):
        tabs=[(t,u) for t in a if role(t,'AXStaticText') and label(t,'工作台') for u in a if role(u,'AXStaticText') and label(u,'经营线索') and abs(box(t)[1]-box(u)[1])<3 and box(u)[0]>box(t)[0]]
        if len(tabs)==1:
            click(tabs[0][1])
        elif not tabs:
            cards=[e for e in a if role(e,'AXGroup') and any(label(n,'经营线索') for n in children(e)) and any(label(n,'客户经营线索推送工具') for n in children(e))]
            print('cards',len(cards),flush=True)
            card,=cards
            click(card)
        wait_pending_mount(lambda: page(walk(app.AXWindows[0])))

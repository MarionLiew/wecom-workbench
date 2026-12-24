"""Set Workbench filters and verify each selection before applying."""
import json
import os
from datetime import date
from time import monotonic

from wecom.workbench_leads import LEAD_TYPES, wait_ready


def required_chips(kind):
    contact = (('企业微信', ('未添加', '已添加'), ('已添加',)),)
    if kind == '出行提醒':
        return contact + (('是否发生航班变动', ('是', '否'), ('否',)),
                          ('是否代码共享航班', ('是', '否'), ('否',)))
    return contact


def run(nodes, label, click, attr, walk):
    target = os.environ['LEAD_FILTER']
    if target not in (*LEAD_TYPES, '全部'):
        raise ValueError('只允许生日祝福、出行提醒或全部')
    settings = json.loads(os.environ.get('WORKBENCH_FILTERS', '{}'))

    def classes(e):
        return attr(e, 'AXDOMClassList', [])

    def by_class(items, token):
        return [e for e in items if token in classes(e)]

    def read():
        pages = [e for e in nodes() if attr(e, 'AXRole') == 'AXWebArea' and attr(e, 'AXDescription') == '经营线索']
        return list(walk(pages[0])) if len(pages) == 1 else []

    def one(items):
        return items[0] if len(items) == 1 else None

    def wait(check, phase):
        start = monotonic()
        try:
            return wait_ready(check)
        except TimeoutError as exc:
            raise RuntimeError(f'筛选未核实：{phase}') from exc
        finally:
            print(f'筛选步骤耗时 {phase} {monotonic()-start:.2f}s', flush=True)

    def field(items, name):
        titles = [i for i,e in enumerate(items) if 'title' in classes(attr(e, 'AXParent'))]
        for j,i in enumerate(titles):
            if label(items[i], name):
                return items[i+1:titles[j+1] if j+1 < len(titles) else len(items)]
        return []

    def buttons(items, name):
        return [e for e in field(items,name) if attr(e,'AXRole')=='AXButton'
                and 'van-picker-column__item' not in classes(e)]

    def type_button(items):
        return one([e for e in buttons(items,'线索名称') if any(label(e,t) for t in ('全部', *LEAD_TYPES,'航班延误'))])

    a = wait(lambda: read(), '读取线索页')
    if not by_class(a,'filter-form-submit'):
        toggle = wait(lambda: one([e for e in read() if label(e,'筛选')]), '等待筛选入口')
        click(toggle)
    wait(lambda: type_button(read()), '等待筛选字段')
    a = read()
    stale_picker = one(by_class(a,'van-picker__cancel'))
    if stale_picker is not None:
        stale_picker.Press()
        wait(lambda: not by_class(read(),'van-picker__cancel'), '关闭未完成的旧选择')

    def picker_columns():
        return by_class(read(),'van-picker-column__wrapper')

    def picker_set(index, value, count, phase):
        def column():
            cols = picker_columns()
            return list(walk(cols[index])) if len(cols) == count else []
        def selected():
            return one(by_class(column(),'van-picker-column__item--selected'))
        selected_item = wait(selected, phase+'加载')
        if not label(selected_item,value):
            option = wait(lambda: one([e for e in by_class(column(),'van-picker-column__item') if label(e,value)]), phase+'定位')
            option.Press()
            wait(lambda: (e:=selected()) is not None and label(e,value), phase+'读回')

    def confirm_picker(phase):
        wait(lambda: one(by_class(read(),'van-picker__confirm')), phase).Press()
        wait(lambda: not picker_columns(), phase+'关闭')

    current = wait(lambda: type_button(read()), '读线索名称')
    if not label(current,target):
        current.Press()
        picker_set(0,target,1,'线索名称')
        confirm_picker('确认线索名称')
        wait(lambda: (e:=type_button(read())) is not None and label(e,target), '读回线索名称')

    def set_chips(name, choices, wanted, *, required=True):
        def chip(value):
            return one([e for e in by_class(field(read(),name),'btn-item') if any(label(n,value) for n in walk(e))])
        a = read()
        if not by_class(field(a,name),'btn-item') and not required:
            return
        for value in choices:
            try:
                e = wait(lambda: chip(value), name+' '+value+'加载')
            except RuntimeError:
                a_now = read()
                items = [f"{attr(n,'AXRole','')}:{(attr(n,'AXValue','') or attr(n,'AXTitle','') or '')!r}:{classes(n)}"
                         for n in field(a_now, name)][:15]
                print(f'筛选字段快照：{name} -> {items}', flush=True)
                raise
            active = value in wanted
            if ('active' in classes(e)) != active:
                e.Press()
                wait(lambda: (e:=chip(value)) is not None and ('active' in classes(e)) == active, name+' '+value+'读回')
        print(f'筛选读回 {name}={"、".join(wanted) or "不限"}',flush=True)

    for name, choices, wanted in required_chips(target):
        set_chips(name, choices, wanted)
    if target == '出行提醒':
        trip_btn = wait(lambda: one(buttons(read(), '航程性质')), '读航程性质')
        if not label(trip_btn, '国内'):
            trip_btn.Press()
            def trip_option():
                items = read()
                direct = [e for e in items if attr(e, 'AXRole') == 'AXButton' and 'van-cell' in classes(e)
                          and str(attr(e, 'AXTitle', '') or attr(e, 'AXValue', '')).strip().startswith('国内')]
                return direct[0] if direct else None
            try:
                opt = wait(trip_option, '航程性质选项加载')
            except RuntimeError:
                a_now = read()
                hits = [f"{attr(n,'AXRole','')}:{(attr(n,'AXValue','') or attr(n,'AXTitle','') or '')!r}:{classes(n)}"
                        for n in a_now if any(k in str(attr(n,'AXValue','') or attr(n,'AXTitle','')) for k in ('国内','国际','地区','确定','取消'))][:20]
                print(f'筛选字段快照：航程性质弹层 -> {hits}', flush=True)
                raise
            opt.Press()
            def trip_confirm():
                items = read()
                btns = [e for e in items if attr(e, 'AXRole') in ('AXButton', 'AXStaticText') and label(e, '确认')
                        and 'filter-form-submit' not in classes(e)]
                return btns[0] if btns else None
            try:
                confirm_btn = wait(trip_confirm, '确认航程性质')
            except RuntimeError:
                a_now = read()
                hits = [f"{attr(n,'AXRole','')}:{(attr(n,'AXValue','') or attr(n,'AXTitle','') or '')!r}:{classes(n)}"
                        for n in a_now if any(k in str(attr(n,'AXValue','') or attr(n,'AXTitle','')) for k in ('确认','确定','完成','取消'))][:20]
                print(f'筛选字段快照：航程性质确认 -> {hits}', flush=True)
                raise
            click(confirm_btn)
            try:
                wait(lambda: (e:=one(buttons(read(), '航程性质'))) is not None and label(e, '国内'), '读回航程性质')
            except RuntimeError:
                a_now = read()
                hits = [f"{attr(n,'AXRole','')}:{(attr(n,'AXValue','') or attr(n,'AXTitle','') or '')!r}:{classes(n)}"
                        for n in a_now if any(k in str(attr(n,'AXValue','') or attr(n,'AXTitle','')) for k in ('国内','国际','请选择','确定','取消'))][:20]
                print(f'筛选字段快照：航程性质读回 -> {hits}', flush=True)
                raise
        print('筛选读回 航程性质=国内', flush=True)
    if target == '生日祝福':
        crowds = ()
        urgency = ()
    else:
        crowds = tuple(f'{c}类人群' for c in settings.get('crowds',()))
        urgency = tuple(settings.get('urgency',()))
    set_chips('人群类别',tuple(f'{c}类人群' for c in 'ABCDE'),crowds,required=bool(crowds))
    set_chips('紧急程度',('常规','紧急','特急'),urgency,required=bool(urgency))

    if settings.get('today') and target != '生日祝福':
        def date_fields():
            return sorted(by_class(field(read(),'线索生成时间'),'date-button'),key=lambda e:attr(e,'AXPosition').x)
        pair = wait(lambda: (p if len(p:=date_fields())==2 else None), '加载生成时间左右框')
        today = date.today()
        requested = today.isoformat()+' 00:00:00'
        end_title = attr(pair[1],'AXTitle')
        if not label(pair[0],requested):
            pair[0].Press()
            for index,value in enumerate((str(today.year),f'{today.month:02}',f'{today.day:02}','00','00')):
                picker_set(index,value,5,f'生成时间列 {index+1}')
            confirm_picker('确认生成时间')
        wait(lambda: len(p:=date_fields())==2 and label(p[0],requested) and attr(p[1],'AXTitle')==end_title, '读回生成时间，仅改左框')
        print('筛选读回 线索生成时间起点='+requested+'，截止未改',flush=True)

    submit = wait(lambda: one(by_class(read(),'filter-form-submit')), '加载面板确定')
    submit.Press()
    wait(lambda: bool(a:=read()) and not by_class(a,'filter-form-submit'), '等待筛选面板关闭')
    print('applied '+target,flush=True)

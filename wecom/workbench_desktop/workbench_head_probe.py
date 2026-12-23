import atomacos

def attr(e, name, default=None):
    try:
        return getattr(e, name) or default
    except Exception:
        return default

def walk(root):
    yield root
    for child in attr(root, 'AXChildren', []):
        yield from walk(child)

app = atomacos.getAppRefByBundleId('com.tencent.WeWorkMac')
if __name__ == '__main__':
    for window in app.AXWindows:
        pages = [e for e in walk(window) if attr(e,'AXRole') == 'AXWebArea' and attr(e,'AXDescription') == '经营线索']
        print('lead_pages', len(pages), flush=True)
        for page in pages:
            nodes = list(walk(page))
            print('pending', any('待处理' == attr(e,k) for e in nodes for k in ('AXTitle','AXValue','AXDescription')))
            links = [e for e in nodes if attr(e,'AXRole') == 'AXLink' and attr(e,'AXTitle') == '线索详情>>']
            print('detail_links', len(links))
            print('process_controls', sum(attr(e,k) == '去处理' for e in nodes for k in ('AXTitle','AXValue')))

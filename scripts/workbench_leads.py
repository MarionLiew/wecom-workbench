"""Manual entry point for Workbench lead sending."""

import argparse
from pathlib import Path
import sys
import tomllib

DEFAULT_CONFIG = Path(__file__).resolve().parent / 'workbench.toml'


def load_travel_template(path):
    with path.open('rb') as stream:
        title = tomllib.load(stream).get('travel_template')
    if not isinstance(title, str) or not title.strip() or title == '--birthday-first':
        raise ValueError('travel_template 必须填写真正的出行提醒话术完整标题')
    return title


def preflight():
    if sys.platform != 'darwin':
        raise SystemExit('此脚本只支持 macOS 版企业微信。')
    try:
        from wecom.workbench_desktop.preflight import check
    except ImportError as exc:
        raise SystemExit('缺少工作台依赖，请按使用说明安装 scripts/requirements-workbench.txt。') from exc
    try:
        check()
    except (OSError, ValueError, RuntimeError) as exc:
        raise SystemExit(f'预检未通过：{exc}') from exc
    print('预检通过：企微窗口可读、无活动批次、无待核对的发送断点。未点击、未发送。')


def main(argv=None):
    parser = argparse.ArgumentParser(description='处理企微工作台待处理线索：先生日，再出行')
    parser.add_argument('--send', action='store_true', help='实际发送客户消息')
    parser.add_argument('--config', type=Path, default=DEFAULT_CONFIG, help='话术配置文件，默认 scripts/workbench.toml')
    parser.add_argument('--crowd', nargs='+', choices=tuple('ABCDE'), default=(), help='人群类别，可多选；省略时不限制')
    parser.add_argument('-today', '--today', action='store_true', help='生成时间起点设为今天 00:00，不改截止时间')
    parser.add_argument('--urgency', nargs='+', choices=('常规', '紧急', '特急'), default=(), help='紧急程度，可多选；省略时不限制')
    parser.add_argument('--limit', type=int, default=None, help='本轮最多处理几条线索（含跳过），达到后返回列表并结束')
    parser.add_argument('--kind', nargs='+', choices=('生日祝福', '出行提醒', 'all'), default=(), help='指定线索类型，可多选（all 表示全部）；省略时先生日祝福再出行提醒')
    parser.add_argument('--rail-index', type=int, default=None, help='左侧导航栏「工作台」图标下标（从 0 开始，默认 7）')
    parser.add_argument('--template', default=None, help='出行提醒话术完整标题；省略时优先读配置文件，否则默认选第一条')
    args = parser.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        parser.error('--limit 必须是大于等于 1 的整数')
    travel_template = ''
    if args.send:
        if args.template:
            travel_template = args.template
        elif args.config.exists():
            try:
                travel_template = load_travel_template(args.config)
            except (OSError, ValueError) as exc:
                parser.error(f'无法使用话术配置 {args.config}：{exc}')
    preflight()
    if not args.send:
        return
    from wecom.workbench_desktop.workbench_run import run_batch

    run_batch(travel_template, crowds=tuple(args.crowd), today=args.today, urgency=tuple(args.urgency), limit=args.limit, kinds=tuple(args.kind), rail_index=args.rail_index)


if __name__ == '__main__':
    main()

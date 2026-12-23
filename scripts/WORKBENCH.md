# macOS 企微工作台线索批次

在图形桌面会话中打开企业微信、登录有「经营线索」权限的账号。给启动脚本用的终端授予「系统设置 → 隐私与安全性 → 辅助功能」权限。运行时保持桌面解锁，不要切换前台窗口或操作企微。

在克隆后的目录中安装工作台依赖（Python 3.12）：

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r scripts/requirements-workbench.txt
```

只读预检（不导航、不点击、不发送）：

```sh
.venv/bin/python -m scripts.workbench_leads
```

预检只检查窗口是否可读、是否已有批次，以及是否存在历史未确认发送（`pending`）；不能替代企微账号的工作台权限和话术验收。

首次使用前请参考 `scripts/workbench.example.toml` 创建本机 `scripts/workbench.toml`（该文件不随 Git 提交），填好 `travel_template`（与该企微账号里的出行提醒话术完整标题一致）。生日祝福默认使用第一条话术，建议提前核对该账号里的第一条是否正确。

## 常用发送命令

```sh
# 默认：先生日祝福，再出行提醒
.venv/bin/python -m scripts.workbench_leads --send

# 仅操作 1 条（含跳过），适合首次联调和计时采样
.venv/bin/python -m scripts.workbench_leads --send --limit 1

# 只跑指定类型（也支持 --kind all 选择线索名称「全部」）
.venv/bin/python -m scripts.workbench_leads --send --kind 生日祝福
.venv/bin/python -m scripts.workbench_leads --send --kind 出行提醒
.venv/bin/python -m scripts.workbench_leads --send --kind all --limit 1

# 组合筛选：今日生成（仅改左框为今天 00:00）、B 类人群、紧急
.venv/bin/python -m scripts.workbench_leads --send --today --crowd B --urgency 紧急
```

## 行为与安全说明

- **话术备选**：出行提醒先精确匹配 `travel_template`，找不到时改选标题为「出行提醒」的话术；`--kind all` 下若以上都没有，则兜底选第一条「去发送」。
- **点击与防误触**：列表「去处理」、详情返回、「去发送」、「复制话术并跳转至单聊窗口」及「确认跳转」均优先使用 `AXPress`（不受滚动条或底部 macOS Dock 影响），失败时再回退到坐标点击。
- **自动滚动**：当前屏所有候选均已在断点记录中时，会自动向下滚动最多 3 次加载更多线索；没有新条目出现才结束本轮。
- **去重与断点**：发送前只检查当前聊天消息表是否已有相同话术。历史 `pending`（发送结果不明）记录在预检和启动时会自动跳过、不重发且不计入成功，方便人工核对。
- **不要并发**：同账号不要在多台 Mac 并行处理（锁只在本机生效）。发送记录保存在本地 `storage/leads_sent.jsonl`，请勿提交或分发。
- **耗时与报错日志**：终端会输出 `耗时 <阶段>.<子步骤>`；结构化日志保存在 `~/Library/Caches/wechat-autoreply/workbench-timing.jsonl`（含子步骤耗时、轮询次数与异常摘要，不含客户姓名或消息正文）。

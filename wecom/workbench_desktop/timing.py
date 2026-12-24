"""Lightweight stage timing helpers for Workbench desktop scripts.

Timing output and JSONL records only contain stage names, durations, counts,
lead type, and truncated lead hashes—never customer names or message content.
"""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time

TIMING_PREFIX = '耗时 '
SPAWN_AT_ENV = 'WORKBENCH_SPAWN_AT'


def log(stage, name, seconds, detail=''):
    suffix = f'（{detail}）' if detail else ''
    print(f'{TIMING_PREFIX}{stage}.{name} {seconds:.2f}s{suffix}', flush=True)


def log_startup(stage):
    raw = os.environ.get(SPAWN_AT_ENV)
    if not raw:
        return None
    try:
        elapsed = max(0.0, time.monotonic() - float(raw))
    except ValueError:
        return None
    log(stage, '启动导入', elapsed)
    return elapsed


@contextmanager
def measure(stage, name, detail=None):
    started = time.monotonic()
    info = {}
    try:
        yield info
    finally:
        elapsed = time.monotonic() - started
        text = detail(info) if callable(detail) else (detail or info.get('detail', ''))
        log(stage, name, elapsed, text)


def parse_timing_lines(output):
    """Extract structured timing entries from subprocess stdout."""
    entries = []
    for line in (output or '').splitlines():
        if not line.startswith(TIMING_PREFIX):
            continue
        body = line[len(TIMING_PREFIX):].strip()
        head, _, detail = body.partition('（')
        detail = detail.rstrip('）') if detail else ''
        parts = head.split()
        if len(parts) < 2 or not parts[1].endswith('s'):
            continue
        try:
            seconds = float(parts[1][:-1])
        except ValueError:
            continue
        entries.append({'step': parts[0], 'seconds': seconds, 'detail': detail})
    return entries


MAX_LOG_BYTES = 5 * 1024 * 1024


def append_record(path, record, *, max_bytes=MAX_LOG_BYTES):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if max_bytes and path.exists() and path.stat().st_size >= max_bytes:
        backup = path.with_name(path.name + '.1')
        path.replace(backup)
    payload = {'ts': datetime.now(timezone.utc).isoformat(), **record}
    with path.open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(payload, ensure_ascii=False) + '\n')

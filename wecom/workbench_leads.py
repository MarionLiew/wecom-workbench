"""Orchestrate the pending list independently of desktop control."""

LEAD_TYPES = ('生日祝福', '出行提醒')
SKIP_BEFORE_SEND = object()
NO_NEW_ROWS = object()
PRE_SEND_TIMEOUT_EXIT = 42
PRE_ENTER_EXIT = 44
FOREGROUND_TIMEOUT_EXIT = 43


class IncompleteBatchError(RuntimeError):
    """No ambiguous sends, but at least one lead type could not be filtered."""


def wait_ready(check, *, timeout=8, interval=.15, sleep=None):
    """Check immediately, then poll read-only until the transition is visible."""
    import time

    sleep = sleep or time.sleep
    deadline = time.monotonic() + timeout
    while True:
        value = check()
        if value:
            return value
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('企微界面未就绪')
        sleep(min(interval, remaining))


def find_shallow(root, children, matches):
    """Prefer controls in the window chrome over deep message descendants."""
    level = [root]
    while level:
        for node in level:
            if matches(node):
                return node
        level = [child for node in level for child in children(node)]
    return None


def click_when_ready(find, click, *, timeout=8, interval=.15, sleep=None):
    """Re-read the target until one click is posted; never replay a posted click."""
    def attempt():
        target = find()
        return target is not None and click(target)
    return wait_ready(attempt, timeout=timeout, interval=interval, sleep=sleep)


def wait_chat_transition(ready, original_dialog_open, retry_confirm):
    """Retry confirmation once only while the original dialog is still open."""
    try:
        return wait_ready(ready, timeout=4)
    except TimeoutError:
        if original_dialog_open():
            retry_confirm()
            return wait_ready(ready, timeout=8)
        return wait_ready(ready, timeout=8)


def wait_pending_mount(check):
    """The embedded lead page can mount after the native tab opens."""
    return wait_ready(check, timeout=20, interval=.5)


def recover_navigation(back, reactivate):
    for attempt in range(3):
        try:
            return back()
        except TimeoutError:
            if attempt == 2:
                raise
            reactivate()


def process_pending(select, head, send, back, *, next_row=None, checkpoint=None, save=None, limit=None, lead_types=LEAD_TYPES):
    """Drain verified heads. None means a verified empty filtered list.

    The caller must provide stable lead identities, verify the recipient and
    message on send, and verify navigation/filter state on select and back.
    Unexpected or unreadable UI must raise, not masquerade as an empty list.
    """
    if limit is not None and limit < 1:
        raise ValueError('limit 必须是大于等于 1 的整数')
    state = {} if checkpoint is None else checkpoint
    def record(lead, status):
        state[lead] = status
        if save is not None:
            save(state)
    sent = {lead for lead,status in state.items() if status == 'sent'}
    attempts = 0
    excluded = set(state)
    unfiltered = []
    for kind in lead_types:
        skipped = set()
        if select(kind) is False:
            unfiltered.append(kind)
            continue
        lead = next_row(excluded) if excluded and next_row is not None else head()
        while lead is not None and lead is not NO_NEW_ROWS:
            if not lead or lead in sent or lead in excluded:
                raise RuntimeError('首条未变化或重复出现')
            record(lead, 'pending')
            attempts += 1
            result = send(kind, lead)
            if result is SKIP_BEFORE_SEND and next_row is not None:
                if lead in skipped:
                    raise RuntimeError('已跳过线索重复出现')
                skipped.add(lead)
                excluded.add(lead)
                record(lead, 'skipped')
                back()
                if limit is not None and attempts >= limit:
                    return len(sent)
                lead = next_row(excluded)
                continue
            if result is not True:
                raise RuntimeError('发送结果未确认')
            sent.add(lead)
            excluded.add(lead)
            record(lead, 'sent')
            back()
            if limit is not None and attempts >= limit:
                return len(sent)
            lead = next_row(excluded) if excluded and next_row is not None else head()
    if unfiltered:
        raise IncompleteBatchError(f'本轮未完成：筛选失败：{"、".join(unfiltered)}；累计核实发送 {len(sent)}')
    return len(sent)

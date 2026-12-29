# -*- coding: utf-8 -*-
"""数据库可用性熔断器：无 PostGIS 时避免每个接口都等待连接超时。

- 连接失败 -> 后续 30 秒直接跳过数据库，接口走真实本地数据/空数据兜底；
- 30 秒后自动重试一次；成功则恢复数据库优先；
- 仅影响数据库访问，不改变任何统计/兜底口径。
"""
import threading
import time

_LOCK = threading.Lock()
_DOWN_UNTIL = 0.0
FAIL_TTL = 30.0


def available() -> bool:
    return time.monotonic() >= _DOWN_UNTIL


def mark_down(seconds: float = FAIL_TTL) -> None:
    global _DOWN_UNTIL
    with _LOCK:
        _DOWN_UNTIL = time.monotonic() + seconds


def mark_up() -> None:
    global _DOWN_UNTIL
    with _LOCK:
        _DOWN_UNTIL = 0.0

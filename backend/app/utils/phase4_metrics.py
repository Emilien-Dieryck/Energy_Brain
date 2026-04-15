"""Lightweight Phase 4 metrics registry.

This keeps counters in-process and exposes a JSON snapshot for a simple
operational dashboard while remaining dependency-free.
"""

from __future__ import annotations

import logging
from collections import Counter
from datetime import datetime, timezone
from threading import Lock
from typing import Any, Dict

logger = logging.getLogger(__name__)

_lock = Lock()
_counters = Counter()
_gauges: Dict[str, float] = {}
_histograms: Dict[str, list[float]] = {}


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def increment(metric_name: str, amount: int = 1) -> None:
    with _lock:
        _counters[metric_name] += amount


def set_gauge(metric_name: str, value: float) -> None:
    with _lock:
        _gauges[metric_name] = value


def observe(metric_name: str, value: float) -> None:
    with _lock:
        _histograms.setdefault(metric_name, []).append(value)


def snapshot() -> Dict[str, Any]:
    with _lock:
        histograms = {}
        for name, values in _histograms.items():
            if not values:
                histograms[name] = {"count": 0, "avg": 0.0, "max": 0.0}
            else:
                histograms[name] = {
                    "count": len(values),
                    "avg": sum(values) / len(values),
                    "max": max(values),
                }

        return {
            "timestamp": _utcnow(),
            "counters": dict(_counters),
            "gauges": dict(_gauges),
            "histograms": histograms,
        }


def record_failure(reason: str, **fields: Any) -> None:
    increment("reliable_messages.failed")
    logger.warning("Phase 4 failure recorded", extra={"reason": reason, **fields})


def record_retry(backoff_seconds: int, **fields: Any) -> None:
    increment("reliable_messages.retried")
    observe("reliable_messages.retry_backoff_seconds", float(backoff_seconds))
    logger.info("Phase 4 retry recorded", extra={"backoff_seconds": backoff_seconds, **fields})


def record_latency(latency_ms: int, **fields: Any) -> None:
    observe("reliable_messages.latency_ms", float(latency_ms))
    logger.info("Phase 4 latency recorded", extra={"latency_ms": latency_ms, **fields})


def record_queue_depth(depth: int, **fields: Any) -> None:
    set_gauge("command_queue.depth", float(depth))
    if depth >= 1000:
        logger.error("Phase 4 queue backlog alert", extra={"queue_depth": depth, **fields})
    elif depth >= 100:
        logger.warning("Phase 4 queue backlog warning", extra={"queue_depth": depth, **fields})
    logger.info("Phase 4 queue depth updated", extra={"queue_depth": depth, **fields})

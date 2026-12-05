"""Small shared helpers (time formatting, percentages, safe JSON)."""

from __future__ import annotations

import json
import math
import time
from datetime import datetime, timezone
from typing import Any


def now_ts() -> int:
    return int(time.time())


def parse_iso(value: str | None) -> int | None:
    if not value:
        return None
    try:
        text = str(value).strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp())
    except (ValueError, TypeError):
        return None


def fmt_utc(ts: float | int | None, with_seconds: bool = True) -> str:
    if ts is None:
        return "—"
    try:
        fmt = "%Y-%m-%d %H:%M:%S UTC" if with_seconds else "%Y-%m-%d %H:%M UTC"
        return datetime.fromtimestamp(float(ts), tz=timezone.utc).strftime(fmt)
    except (ValueError, OSError):
        return "—"


def fmt_local(ts: float | int | None, with_seconds: bool = True) -> str:
    if ts is None:
        return "—"
    try:
        fmt = "%Y-%m-%d %H:%M:%S" if with_seconds else "%Y-%m-%d %H:%M"
        return datetime.fromtimestamp(float(ts)).strftime(fmt)
    except (ValueError, OSError):
        return "—"


def fmt_countdown(seconds: float | int | None) -> str:
    if seconds is None:
        return "—"
    seconds = int(seconds)
    sign = "-" if seconds < 0 else ""
    seconds = abs(seconds)
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    if days:
        return f"{sign}{days}d {hours:02d}h {minutes:02d}m"
    if hours:
        return f"{sign}{hours:02d}h {minutes:02d}m {secs:02d}s"
    return f"{sign}{minutes:02d}m {secs:02d}s"


def percent(value: float | int, total: float | int) -> float:
    if not total:
        return 0.0
    return round(float(value) * 100.0 / float(total), 1)


def safe_json(data: Any, indent: int | None = None) -> str:
    return json.dumps(data, ensure_ascii=False, indent=indent, default=str)


def short_id(value: Any, length: int = 8) -> str:
    text = str(value or "")
    if len(text) <= length:
        return text
    return text[:length] + "…"


def clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, int(value)))


def json_safe(value: Any) -> Any:
    """Recursively make a value JSON-serialisable for logs/export."""
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_safe(v) for v in value]
    if isinstance(value, float):
        if math.isfinite(value):
            return value
        return None
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    return str(value)

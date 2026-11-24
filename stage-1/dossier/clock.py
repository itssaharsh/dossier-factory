"""Service clock helpers (spec §3.4, §3.5): RFC 3339 parse/format."""
from __future__ import annotations

import re
from datetime import datetime, timezone

_RFC3339 = re.compile(
    r"\d{4}-\d{2}-\d{2}[Tt ]\d{2}:\d{2}:\d{2}(\.\d{1,9})?([Zz]|[+-]\d{2}:\d{2})",
    re.ASCII,
)


def parse_rfc3339(value: str) -> datetime | None:
    """Parse an RFC 3339 timestamp with an explicit offset; None if invalid."""
    if not isinstance(value, str) or not _RFC3339.fullmatch(value):
        return None
    v = value
    if v[-1] in "Zz":
        v = v[:-1] + "+00:00"
    v = v[:10] + "T" + v[11:]
    m = re.search(r"\.(\d+)", v)
    if m and len(m.group(1)) > 6:  # Python handles at most microseconds
        v = v[: m.start(1)] + m.group(1)[:6] + v[m.end(1):]
    try:
        dt = datetime.fromisoformat(v)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None
    return dt


def fmt(dt: datetime) -> str:
    """Format an aware datetime as RFC 3339 with explicit offset."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def system_now() -> datetime:
    return datetime.now(timezone.utc)

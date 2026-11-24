"""Research engine for the dossier service (stage 1).

Public API: run_build(domain, *, budget, deadline_s, cancelled) -> BuildResult
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

FIELD_NAMES = (
    "legal_name",
    "hq_city",
    "ceo",
    "founded_year",
    "headcount_range",
    "funding_total",
)


@dataclass
class BuildResult:
    ok: bool = False  # False = no provider call succeeded
    spent_units: int = 0
    # {name: {"value": ..|None, "citations": [{url, excerpt, provider}],
    #         "candidates": [{value, url, excerpt, provider, kind, published_at}]}}  (selected first)
    fields: dict[str, dict[str, Any]] = field(
        default_factory=lambda: {n: {"value": None, "citations": [], "candidates": []} for n in FIELD_NAMES}
    )
    # raw call records: provider, kind, query/urls, depth, units, status, raw response text, timestamps
    calls: list[dict[str, Any]] = field(default_factory=list)
    # [{url, provider, title, text}]
    pages: list[dict[str, Any]] = field(default_factory=list)


def run_build(
    domain: str,
    *,
    budget: int = 80,
    deadline_s: float = 280.0,
    cancelled: Callable[[], bool] = lambda: False,
    **testing: Any,
) -> BuildResult:
    """Research `domain` (already normalised) within `budget` units and `deadline_s` seconds.

    Never raises. `testing` takes `router`, `clock`, `sleep`, `live` for unit tests."""
    from .engine import run_build as _run

    return _run(domain, budget=budget, deadline_s=deadline_s, cancelled=cancelled, **testing)

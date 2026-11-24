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
FIELD_NAMES7 = FIELD_NAMES + ("executives",)


@dataclass
class BuildResult:
    ok: bool = False  # False = no provider call succeeded
    spent_units: int = 0
    # {name: {"value": ..|None, "citations": [{url, excerpt, provider}],
    #         "candidates": [{value, url, excerpt, provider, kind, published_at}]}}  (selected first)
    # stage 3: seven fields (executives last); each also carries "true_from"; a candidate carries
    # "true_from" and, for executives, "title"; executives' value is [{"title","name"}] or None
    fields: dict[str, dict[str, Any]] = field(
        default_factory=lambda: {n: {"value": None, "true_from": None, "citations": [], "candidates": []}
                                 for n in FIELD_NAMES7}
    )
    # stage 3: what this build gathered from each URL: [{url, true_from, candidates:[{field, value, url,
    # excerpt, provider, kind, published_at, true_from, [title]}]}] (pages without candidates included)
    page_versions: list[dict[str, Any]] = field(default_factory=list)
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

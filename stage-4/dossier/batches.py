"""Batches (stage 4): POST /batches and GET /batches/{id}.

A batch belongs to the user who created it. Each of its domains with no dossier gets one and a
first build that spends from the batch's shared budget; a domain that already has a dossier is
not researched and costs nothing. A batch's spent_units is the total its builds were charged
(from their durable call ledgers, see builds.py), and it never exceeds budget_units.
"""
from __future__ import annotations

from . import clock as clk
from . import errors, idem

MAX_DOMAINS = 50
MAX_BUDGET = 100000


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def canonical_body(obj: dict) -> str:
    known = {k: obj[k] for k in ("domains", "budget_units") if k in obj}
    return idem.canonical(known)


def validate(obj: dict, normalise_domain) -> tuple[list[str], int]:
    """(normalised domains in the given order, budget_units); raises 400/422 per the spec."""
    if "domains" not in obj or obj["domains"] is None:
        raise errors.invalid("domains is required")
    doms = obj["domains"]
    if not isinstance(doms, list):
        raise errors.malformed("domains must be an array")
    if not doms or len(doms) > MAX_DOMAINS:
        raise errors.invalid(f"domains must hold 1 to {MAX_DOMAINS} entries")
    if any(not isinstance(d, str) for d in doms):
        raise errors.malformed("each domain must be a string")
    out = [normalise_domain(d) for d in doms]
    if len(set(out)) != len(out):
        raise errors.invalid("two domains are the same after normalisation")
    b = obj.get("budget_units")
    # any non-integer budget_units, whatever its JSON type, is 422 (takes precedence over 400)
    if not _is_int(b) or b < 1 or b > MAX_BUDGET:
        raise errors.invalid(f"budget_units must be an integer from 1 to {MAX_BUDGET}")
    return out, b


def batch_spent(st: dict, batch: dict) -> int:
    from .builds import ledger_spent
    total = 0
    for bid in (batch.get("builds") or {}).values():
        b = st["builds"].get(bid) if bid else None
        if b:
            total += ledger_spent(b)
    return total


def batch_state(st: dict, batch: dict) -> str:
    for dom, bid in (batch.get("builds") or {}).items():
        d = st["dossiers"].get(dom)
        if bid and d is not None and d.get("building") == bid:
            return "running"
    return "done"


def view(st: dict, batch: dict, dossier_state) -> dict:
    dossiers = []
    for dom in batch["domains"]:
        d = st["dossiers"].get(dom)
        dossiers.append({"domain": dom, "state": dossier_state(d) if d else "failed"})
    return {"batch_id": batch["batch_id"], "state": batch_state(st, batch),
            "budget_units": batch["budget_units"],
            "spent_units": min(batch_spent(st, batch), batch["budget_units"]),
            "dossiers": dossiers}


def new_batch(batch_id: str, user_id: str, domains: list, budget_units: int, at) -> dict:
    return {"batch_id": batch_id, "user_id": user_id, "domains": list(domains),
            "budget_units": budget_units, "builds": {}, "created_at": clk.fmt(at) if not isinstance(at, str) else at}

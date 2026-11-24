"""Idempotency (spec §7).

A stored record is keyed by (user, key, method, path): the same key on a different path is a
different request. Within that, a different canonical body is 409. Only successful (2xx)
responses are stored, so a key whose request failed with 4xx stays reusable.
"""
from __future__ import annotations

import json

from . import errors

MAX_KEY = 255


def header_key(value: str | None) -> str:
    """Validate the Idempotency-Key header; raises 400/422."""
    if value is None or value == "":
        raise errors.missing_idem()
    if len(value) > MAX_KEY:
        raise errors.invalid("Idempotency-Key must be 1 to 255 characters")
    return value


def record_id(user_id: str, key: str, method: str, path: str) -> str:
    return json.dumps([user_id, key, method, path], separators=(",", ":"))


def canonical(body: dict | None) -> str:
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def lookup(state: dict, rid: str, body_canon: str):
    """Return the stored (status, response) for a replay, None for first use; 409 on reuse."""
    rec = state["idem"].get(rid)
    if rec is None:
        return None
    if rec["body"] != body_canon:
        raise errors.idem_reuse()
    return rec["response"]


def make_record(user_id: str, key: str, method: str, path: str, body_canon: str,
                status: int, response: dict, at: str) -> dict:
    return {"user_id": user_id, "key": key, "method": method, "path": path,
            "body": body_canon, "status": status, "response": response, "created_at": at}

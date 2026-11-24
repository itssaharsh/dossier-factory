#!/usr/bin/env python3
"""Structured handoff / verdict / finding / ruling cards for seats in a chat room.

A card carries the whole task or finding, never a pointer to an earlier message,
so a seat that sees only what is addressed to it can act on the card alone.

  card.py new handoff|verdict|finding|ruling --out card.json
  card.py validate card.json        exit 0 valid, 1 problems (listed on stderr)
  card.py render card.json          compact text for the chat; splits into
                                    [1/N] parts when over 4,500 characters

Exit codes: 0 ok, 1 invalid card, 2 usage / unreadable file.
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone

MAX_CHARS = 4500
MIN_TASK_CHARS = 40
SHA = re.compile(r"[0-9a-f]{40}")
POINTER = re.compile(
    r"\b(see|read|check|refer to)\s+(the\s+|my\s+|our\s+)?"
    r"(message|msg|room|thread|chat|above|(earlier|previous|last)\s+(message|handoff|task))\b"
    r"|\b(message|msg)[ _-]?(id|#)?\s*\d+\b", re.I)

TEMPLATES = {
    "handoff": {
        "card": "handoff", "from": "", "to": "", "work_item": "",
        "task": "<paste the complete task text here, not a pointer>",
        "revision_in": "<40-hex sha the work started from>",
        "revision_out": "<40-hex sha of the delivered commit>",
        "commands": [{"cmd": "<command you ran>", "exit_code": 0}],
        "claim": "<what you claim is now true>", "requirements": ["R1"], "at": "",
    },
    "verdict": {
        "card": "verdict", "from": "", "work_item": "",
        "revision": "<40-hex sha that was checked>", "decision": "ACCEPT",
        "checks": [{"name": "", "result": "pass", "evidence": ""}],
        "failed_requirements": [],
        "cost_metric": {"name": "", "value": 0, "baseline": 0}, "at": "",
    },
    "finding": {
        "card": "finding", "id": "F1", "from": "", "work_item": "", "requirement": "",
        "expected": "", "observed": "", "reproduce": ["step 1", "step 2"], "at": "",
    },
    "ruling": {
        "card": "ruling", "from": "", "question": "", "decision": "", "reason": "",
        "spec_ref": "", "at": "",
    },
}
REQUIRED = {
    "handoff": ["from", "to", "work_item", "task", "revision_in", "revision_out",
                "commands", "claim", "requirements"],
    "verdict": ["from", "work_item", "revision", "decision", "checks"],
    "finding": ["id", "from", "requirement", "expected", "observed", "reproduce"],
    "ruling": ["from", "question", "decision", "reason", "spec_ref"],
}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _blank(v) -> bool:
    return v in ("", None, [], {})


def _items(card: dict, field: str, keys: tuple[str, ...], out: list[str]) -> None:
    items = card.get(field)
    if not isinstance(items, list):
        out.append(f"{field} must be a list")
        return
    for n, it in enumerate(items):
        if not isinstance(it, dict):
            out.append(f"{field}[{n}] must be an object")
            continue
        out += [f"{field}[{n}] lacks {k}" for k in keys if k not in it or it[k] in ("", None)]


def validate(card) -> list[str]:
    """Every problem with the card. Empty list means valid."""
    if not isinstance(card, dict):
        return ["a card is a JSON object"]
    kind = card.get("card")
    if kind not in REQUIRED:
        return [f"card must be one of {sorted(REQUIRED)}, not {kind!r}"]
    out = [f"{kind} card lacks {f}" for f in REQUIRED[kind] if _blank(card.get(f))]
    if kind == "handoff":
        task = str(card.get("task") or "").strip()
        if task and (len(task) < MIN_TASK_CHARS or POINTER.search(task)):
            out.append("task must be the complete pasted text, not a pointer to a message or the room")
        for f in ("revision_in", "revision_out"):
            if card.get(f) and not SHA.fullmatch(str(card[f])):
                out.append(f"{f} must be a full 40-hex git sha")
        if "commands" in card:
            _items(card, "commands", ("cmd", "exit_code"), out)
            for c in card["commands"] if isinstance(card["commands"], list) else []:
                if isinstance(c, dict) and "exit_code" in c and (
                        isinstance(c["exit_code"], bool) or not isinstance(c["exit_code"], int)):
                    out.append("commands[].exit_code must be an integer")
        if "requirements" in card and not isinstance(card["requirements"], list):
            out.append("requirements must be a list of ids")
    elif kind == "verdict":
        if card.get("revision") and not SHA.fullmatch(str(card["revision"])):
            out.append("revision must be a full 40-hex git sha")
        if card.get("decision") not in ("ACCEPT", "REJECT"):
            out.append("decision must be ACCEPT or REJECT")
        if "checks" in card:
            _items(card, "checks", ("name", "result", "evidence"), out)
        fr = card.get("failed_requirements", [])
        _items({"failed_requirements": fr}, "failed_requirements",
               ("id", "expected", "observed", "how_to_reproduce"), out)
        if card.get("decision") == "REJECT" and not fr:
            out.append("a REJECT needs at least one failed_requirements entry")
        if card.get("decision") == "ACCEPT" and fr:
            out.append("an ACCEPT cannot list failed_requirements")
        cm = card.get("cost_metric")
        if cm is not None and (not isinstance(cm, dict) or "name" not in cm or "value" not in cm):
            out.append("cost_metric, when present, needs name and value (baseline optional)")
    elif kind == "finding" and "reproduce" in card and not isinstance(card["reproduce"], (list, str)):
        out.append("reproduce must be a list of steps or a string")
    return out


def _one(v) -> str:
    return " ".join(str(v).split())


def render_lines(card: dict) -> list[str]:
    """Fixed-format lines, one logical item per line."""
    kind = card["card"]
    g = lambda k: _one(card.get(k, ""))
    if kind == "handoff":
        head = [f"HANDOFF {g('work_item')}  {g('from')} -> {g('to')}  at {g('at')}",
                f"revision: {g('revision_in')[:12]} -> {g('revision_out')}",
                f"claim: {g('claim')}",
                "requirements: " + ", ".join(map(str, card.get("requirements", []))),
                "commands:"]
        head += [f"  [{_one(c.get('exit_code'))}] {_one(c.get('cmd'))}" for c in card.get("commands", [])]
        return head + ["task:"] + ["  " + ln for ln in str(card.get("task", "")).splitlines()]
    if kind == "verdict":
        out = [f"VERDICT {g('decision')} {g('work_item')}  by {g('from')}  at {g('at')}",
               f"revision: {g('revision')}", "checks:"]
        out += [f"  {_one(c.get('result'))}: {_one(c.get('name'))} - {_one(c.get('evidence'))}"
                for c in card.get("checks", [])]
        for f in card.get("failed_requirements", []):
            out += [f"FAILED {_one(f.get('id'))}", f"  expected: {_one(f.get('expected'))}",
                    f"  observed: {_one(f.get('observed'))}",
                    f"  reproduce: {_one(f.get('how_to_reproduce'))}"]
        cm = card.get("cost_metric")
        if cm:
            out.append(f"cost: {_one(cm.get('name'))} = {_one(cm.get('value'))}"
                       + (f" (baseline {_one(cm['baseline'])})" if "baseline" in cm else ""))
        return out
    if kind == "finding":
        steps = card.get("reproduce", [])
        steps = [steps] if isinstance(steps, str) else steps
        return ([f"FINDING {g('id')} {g('requirement')}  by {g('from')}  at {g('at')}",
                 f"expected: {g('expected')}", f"observed: {g('observed')}", "reproduce:"]
                + [f"  {i}. {_one(s)}" for i, s in enumerate(steps, 1)])
    return [f"RULING by {g('from')}  at {g('at')}", f"question: {g('question')}",
            f"decision: {g('decision')}", f"reason: {g('reason')}", f"spec_ref: {g('spec_ref')}"]


def render(card: dict, limit: int = MAX_CHARS) -> list[str]:
    """Chat messages for the card; one if it fits, else numbered [i/n] parts."""
    lines = render_lines(card)
    whole = "\n".join(lines)
    if len(whole) <= limit:
        return [whole]
    budget = limit - 12  # room for the "[i/n] " prefix, with margin
    chunks, cur = [], ""
    for ln in lines:
        while len(ln) > budget:  # a single very long line
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.append(ln[:budget])
            ln = ln[budget:]
        if cur and len(cur) + 1 + len(ln) > budget:
            chunks.append(cur)
            cur = ln
        else:
            cur = f"{cur}\n{ln}" if cur else ln
    if cur:
        chunks.append(cur)
    return [f"[{i}/{len(chunks)}] {c}" for i, c in enumerate(chunks, 1)]


def _load(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"card.py: cannot read {path}: {exc}", file=sys.stderr)
        sys.exit(2)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new", help="write a template card")
    n.add_argument("kind", choices=sorted(TEMPLATES))
    n.add_argument("--out", required=True)
    sub.add_parser("validate", help="exit 0 if valid").add_argument("card")
    sub.add_parser("render", help="print chat text").add_argument("card")
    a = ap.parse_args(argv)
    if a.cmd == "new":
        t = dict(TEMPLATES[a.kind], at=_now())
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(t, fh, indent=2)
            fh.write("\n")
        print(f"wrote {a.kind} template to {a.out}")
        return 0
    card = _load(a.card)
    problems = validate(card)
    if problems:
        print("\n".join(f"invalid: {p}" for p in problems), file=sys.stderr)
        return 1
    if a.cmd == "render":
        # A card's time is the moment it is rendered for posting, never a time a seat typed.
        print("\n\n".join(render(dict(card, at=_now()))))
    return 0


if __name__ == "__main__":
    sys.exit(main())

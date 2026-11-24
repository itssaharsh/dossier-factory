#!/usr/bin/env python3
"""Measure a factory run from evidence: chat room export, git history, cost logs.

  metrics.py --room room.json [--repo DIR] [--costs DIR] [--rev HEAD]
             [--json-out metrics.json] [--md-out metrics.md]

--room   Band "Download full session" export (keys exportedAt, filters, messages, room, scope).
         Agent messages are seats; `@[[participant-id]]` in text content is a mention.
--repo   git repository; commit author name is taken as the seat name (case-insensitive).
--costs  directory of *.jsonl files, one JSON object per line:
         {seat, at, model, input_tokens, output_tokens, cache_read_tokens,
          cache_write_tokens, cost_usd, duration_s, backend}
Every input except --room is optional; missing parts are skipped and listed under "notes".

Definitions (all from evidence, nothing estimated):
  delivery time      first to last Agent message (any message type)
  handoff            an Agent text message that mentions another Agent seat
  reciprocal pair    two seats that handed off to each other at least once each
  verdict            text containing `VERDICT ACCEPT|REJECT` or `decision: ACCEPT|REJECT`
  rejection changed  a REJECT followed by a later commit from a seat other than the rejecter
  stage              any message or commit subject mentioning `stage-N`; duration is first to
                     last such mention, so it is an approximation
  silence gap        longest time between two consecutive messages of any kind

Output: Markdown to stdout (or --md-out) and JSON to --json-out.
Exit codes: 0 ok, 2 unreadable input. Standard library only.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

MENTION = re.compile(r"@\[\[([^\]]+)\]\]")
VERDICT = re.compile(r"\bVERDICT\s*[:\-]?\s*(ACCEPT|REJECT)\b|\"?\bdecision\"?\s*[:=]\s*\"?(ACCEPT|REJECT)\b")
STAGE = re.compile(r"\bstage-(\d+)\b", re.I)


def parse_time(s) -> datetime | None:
    if not isinstance(s, str) or not s:
        return None
    try:
        d = datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def iso(d: datetime | None) -> str | None:
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if d else None


def norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def fmt_dur(sec: float | None) -> str:
    if sec is None:
        return "n/a"
    sec = int(round(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h{m:02d}m{s:02d}s" if h else f"{m}m{s:02d}s"


def load_room(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    msgs = data.get("messages") if isinstance(data, dict) else data
    if not isinstance(msgs, list):
        raise ValueError("room export has no `messages` list")
    out = []
    for m in msgs:
        if not isinstance(m, dict):
            continue
        t = parse_time(m.get("insertedAt"))
        if t is None:
            continue
        out.append({"t": t, "content": m.get("content") if isinstance(m.get("content"), str) else "",
                    "type": m.get("messageType") or "", "sender_id": m.get("senderId"),
                    "sender": m.get("senderName") or str(m.get("senderId") or "unknown"),
                    "agent": str(m.get("senderType", "")).lower() == "agent", "id": m.get("id")})
    out.sort(key=lambda x: x["t"])
    return out


def load_commits(repo: str, rev: str) -> list[dict]:
    p = subprocess.run(["git", "-C", repo, "log", rev, "--numstat", "--format=@@%H%x1f%an%x1f%aI%x1f%s"],
                       capture_output=True, text=True, check=True)
    commits, cur = [], None
    for line in p.stdout.splitlines():
        if line.startswith("@@"):
            sha, author, at, subj = (line[2:].split("\x1f") + ["", "", "", ""])[:4]
            cur = {"sha": sha, "author": author, "t": parse_time(at), "subject": subj, "added": 0, "deleted": 0}
            commits.append(cur)
        elif line.strip() and cur is not None:
            a, d, *_ = line.split("\t") + ["", ""]
            cur["added"] += int(a) if a.isdigit() else 0
            cur["deleted"] += int(d) if d.isdigit() else 0
    return [c for c in commits if c["t"]]


def load_costs(folder: str) -> list[dict]:
    rows = []
    for path in sorted(glob.glob(os.path.join(folder, "**", "*.jsonl"), recursive=True)):
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if isinstance(r, dict):
                    rows.append(r)
    return rows


def _num(v) -> float:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0


def compute(room: list[dict], commits: list[dict] | None, costs: list[dict] | None) -> dict:
    notes = []
    agents = [m for m in room if m["agent"]]
    humans = [m for m in room if not m["agent"]]
    id_name = {m["sender_id"]: m["sender"] for m in agents if m["sender_id"]}
    seat_names = sorted(set(id_name.values()) | {m["sender"] for m in agents})
    by_norm = {norm(n): n for n in seat_names}
    out: dict = {"notes": notes, "seats": seat_names}

    if agents:
        span = (agents[-1]["t"] - agents[0]["t"]).total_seconds()
        out["delivery"] = {"first": iso(agents[0]["t"]), "last": iso(agents[-1]["t"]), "seconds": span}
    else:
        out["delivery"] = {"first": None, "last": None, "seconds": None}
        notes.append("no Agent messages in room")
    out["human"] = {"count": len(humans), "timestamps": [iso(m["t"]) for m in humans]}

    texts = [m for m in agents if m["type"] == "text"]
    counts = Counter(m["sender"] for m in texts)
    total = sum(counts.values())
    out["messages"] = {"agent_text_total": total, "agent_other_total": len(agents) - total,
                       "per_seat": {s: {"text": counts.get(s, 0),
                                        "share": round(counts.get(s, 0) / total, 4) if total else 0.0}
                                    for s in seat_names}}

    pairs = Counter()
    for m in texts:
        for pid in set(MENTION.findall(m["content"])):
            target = id_name.get(pid)
            if target and target != m["sender"]:
                pairs[(m["sender"], target)] += 1
    handoff_ids = {(m["id"], m["t"]) for m in texts
                   if any(id_name.get(p) not in (None, m["sender"]) for p in set(MENTION.findall(m["content"])))}
    out["handoffs"] = {"count": len(handoff_ids),
                       "directed": {f"{a}->{b}": n for (a, b), n in sorted(pairs.items())},
                       "reciprocal_pairs": sorted({tuple(sorted((a, b))) for (a, b) in pairs if (b, a) in pairs})}
    out["handoffs"]["reciprocal_pairs"] = [list(p) for p in out["handoffs"]["reciprocal_pairs"]]

    verdicts = []
    for m in texts:
        v = VERDICT.search(re.sub(r"^(?:\s*@\[\[[^\]]+\]\]\s*)+", "", m["content"]).lstrip().split("\n", 1)[0])  # a card opens with its verdict; quoting one is not a verdict
        if v:
            verdicts.append({"seat": m["sender"], "t": m["t"], "decision": v.group(1) or v.group(2)})
    out["verdicts"] = {"accept": sum(v["decision"] == "ACCEPT" for v in verdicts),
                       "reject": sum(v["decision"] == "REJECT" for v in verdicts)}

    # commits
    if commits is None:
        out["commits"] = None
    else:
        per = defaultdict(lambda: {"commits": 0, "added": 0, "deleted": 0, "lines_changed": 0})
        for c in commits:
            name = by_norm.get(norm(c["author"]), c["author"])
            p = per[name]
            p["commits"] += 1
            p["added"] += c["added"]
            p["deleted"] += c["deleted"]
            p["lines_changed"] += c["added"] + c["deleted"]
        for s in seat_names:
            per[s]  # ensure seats with zero commits appear
        out["commits"] = {"total": len(commits), "per_author": dict(sorted(per.items())),
                          "non_seat_authors": sorted(a for a in per if a not in seat_names)}

    rejections = []
    for v in verdicts:
        if v["decision"] != "REJECT":
            continue
        entry = {"seat": v["seat"], "at": iso(v["t"]), "changed_work": None, "commit": None, "delay_s": None}
        if commits is not None:
            later = [c for c in commits if c["t"] > v["t"] and by_norm.get(norm(c["author"]), c["author"]) != v["seat"]]
            first = min(later, key=lambda c: c["t"]) if later else None
            entry.update(changed_work=bool(first), commit=first["sha"][:12] if first else None,
                         delay_s=(first["t"] - v["t"]).total_seconds() if first else None)
        rejections.append(entry)
    out["rejections"] = {"count": len(rejections), "changed_work": sum(bool(r["changed_work"]) for r in rejections)
                         if commits is not None else None, "items": rejections}

    # cost
    if costs is None:
        out["cost"] = None
    else:
        keys = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens", "cost_usd", "duration_s")
        per = defaultdict(lambda: dict.fromkeys(keys, 0.0) | {"calls": 0})
        for r in costs:
            seat = by_norm.get(norm(r.get("seat", "")), str(r.get("seat") or "unknown"))
            for k in keys:
                per[seat][k] += _num(r.get(k))
            per[seat]["calls"] += 1
        total_c = {k: sum(p[k] for p in per.values()) for k in keys} | {"calls": len(costs)}
        out["cost"] = {"total": total_c, "per_seat": dict(sorted(per.items()))}

    # silence
    gap = None
    for a, b in zip(room, room[1:]):
        d = (b["t"] - a["t"]).total_seconds()
        if gap is None or d > gap["seconds"]:
            gap = {"seconds": d, "from": iso(a["t"]), "to": iso(b["t"])}
    out["longest_silence"] = gap

    # stages
    marks = defaultdict(list)
    for m in room:
        for n in set(STAGE.findall(m["content"])):
            marks[int(n)].append(m["t"])
    for c in commits or []:
        for n in set(STAGE.findall(c["subject"])):
            marks[int(n)].append(c["t"])
    out["stages"] = {str(n): {"first": iso(min(ts)), "last": iso(max(ts)),
                              "seconds": (max(ts) - min(ts)).total_seconds(), "mentions": len(ts)}
                     for n, ts in sorted(marks.items())}

    # compact event list for timeline.py (no message text)
    ev = []
    verdict_at = {(v["seat"], v["t"]): v["decision"] for v in verdicts}
    for m in agents:
        if m["type"] != "text":
            continue
        d = verdict_at.get((m["sender"], m["t"]))
        kind = ("verdict-" + d.lower()) if d else ("handoff" if (m["id"], m["t"]) in handoff_ids else "other")
        ev.append({"seat": m["sender"], "t": iso(m["t"]), "kind": kind})
    out["events"] = ev
    out["commit_events"] = [{"seat": by_norm.get(norm(c["author"]), c["author"]), "t": iso(c["t"]),
                             "sha": c["sha"][:12], "lines": c["added"] + c["deleted"]} for c in commits or []]
    if commits is None:
        notes.append("no --repo: commit metrics skipped")
    if costs is None:
        notes.append("no --costs: spend metrics skipped")
    return out


def collect(room_path: str, repo: str | None = None, costs_dir: str | None = None, rev: str = "HEAD") -> dict:
    """Load inputs (tolerating missing optional ones) and compute metrics."""
    room = load_room(room_path)
    commits = None
    extra = []
    if repo:
        try:
            commits = load_commits(repo, rev)
        except (OSError, subprocess.CalledProcessError) as exc:
            extra.append(f"git log failed: {str(getattr(exc, 'stderr', exc)).strip()[:120]}")
    costs = None
    if costs_dir:
        if os.path.isdir(costs_dir):
            costs = load_costs(costs_dir)
        else:
            extra.append(f"costs dir not found: {costs_dir}")
    res = compute(room, commits, costs)
    res["notes"] += extra
    return res


def render_md(m: dict) -> str:
    L = ["# Factory run metrics", "", "| Metric | Value |", "|---|---|"]
    d = m["delivery"]
    L.append(f"| Delivery time (first to last agent message) | {fmt_dur(d['seconds'])} |")
    L.append(f"| Human messages | {m['human']['count']} |")
    if m["human"]["timestamps"]:
        L.append(f"| Human message times | {', '.join(m['human']['timestamps'])} |")
    L.append(f"| Handoffs | {m['handoffs']['count']} |")
    L.append("| Reciprocal pairs | " + (", ".join(" <-> ".join(p) for p in m["handoffs"]["reciprocal_pairs"]) or "none") + " |")
    r = m["rejections"]
    L.append(f"| REJECT verdicts | {r['count']} |")
    L.append(f"| Rejections that changed work | {r['changed_work'] if r['changed_work'] is not None else 'n/a'} |")
    if m["cost"]:
        t = m["cost"]["total"]
        L.append(f"| Total spend | ${t['cost_usd']:.2f} |")
        L.append(f"| Tokens in / out / cache read / cache write | {int(t['input_tokens'])} / {int(t['output_tokens'])} / "
                 f"{int(t['cache_read_tokens'])} / {int(t['cache_write_tokens'])} |")
    g = m["longest_silence"]
    L.append(f"| Longest silence | {fmt_dur(g['seconds']) if g else 'n/a'}" + (f" ({g['from']} to {g['to']})" if g else "") + " |")
    L += ["", "## Per seat", "", "| Seat | Text msgs | Share | Commits | Lines changed | Spend |", "|---|---|---|---|---|---|"]
    names = list(m["seats"]) + (m["commits"]["non_seat_authors"] if m["commits"] else [])
    for s in names:
        msg = m["messages"]["per_seat"].get(s, {"text": 0, "share": 0})
        c = m["commits"]["per_author"].get(s) if m["commits"] else None
        sp = m["cost"]["per_seat"].get(s) if m["cost"] else None
        L.append(f"| {s} | {msg['text']} | {msg['share'] * 100:.0f}% | {c['commits'] if c else ('n/a' if m['commits'] is None else 0)} | "
                 f"{c['lines_changed'] if c else ('n/a' if m['commits'] is None else 0)} | "
                 f"{'$%.2f' % sp['cost_usd'] if sp else ('n/a' if m['cost'] is None else '$0.00')} |")
    if m["stages"]:
        L += ["", "## Stages (first to last mention of `stage-N`)", "", "| Stage | Duration | Mentions |", "|---|---|---|"]
        L += [f"| {k} | {fmt_dur(v['seconds'])} | {v['mentions']} |" for k, v in m["stages"].items()]
    if m["notes"]:
        L += ["", "Notes: " + "; ".join(m["notes"])]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--room", required=True)
    ap.add_argument("--repo")
    ap.add_argument("--costs")
    ap.add_argument("--rev", default="HEAD", help="git revision/range to count (default HEAD; use --all-style 'main' etc.)")
    ap.add_argument("--json-out")
    ap.add_argument("--md-out")
    a = ap.parse_args(argv)
    try:
        m = collect(a.room, a.repo, a.costs, a.rev)
    except (OSError, ValueError) as exc:
        print(f"metrics: cannot read room: {exc}", file=sys.stderr)
        return 2
    if a.json_out:
        with open(a.json_out, "w", encoding="utf-8") as fh:
            json.dump(m, fh, indent=2)
    md = render_md(m)
    if a.md_out:
        with open(a.md_out, "w", encoding="utf-8") as fh:
            fh.write(md)
    else:
        print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())

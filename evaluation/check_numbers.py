"""Recompute the numbers quoted in README.md and FACTORY.md from room.json, the git history and evaluation/.

Run from the repository root:  python3 evaluation/check_numbers.py
Standard library only. Prints each number with what it was computed from; changes nothing.
"""
import collections
import datetime as dt
import glob
import itertools
import json
import re
import subprocess

ROOM = json.load(open("room.json", encoding="utf-8"))["messages"]
GATE = "quality-gate"


def at(m):
    return dt.datetime.fromisoformat(m["insertedAt"].replace("Z", "+00:00"))


def clock(m):
    return at(m).strftime("%H:%M:%S")


seat_text = [m for m in ROOM if m["senderType"] == "Agent" and m["messageType"] == "text"]
human_text = [m for m in ROOM if m["senderType"] == "User" and m["messageType"] == "text"]
ids = {m["senderId"]: m["senderName"] for m in ROOM if m["senderType"] == "Agent"}

print("== room.json")
print(f"human messages: {len(human_text)} (at {', '.join(clock(m) for m in human_text)} UTC)")
final = next(m for m in seat_text if m["content"].startswith("FINAL REPORT"))
print(f"first seat message {clock(seat_text[0])}, final report {clock(final)}, last seat message {clock(seat_text[-1])}: "
      f"delivery {at(seat_text[-1]) - at(seat_text[0])} (first to last message a seat sent)")
events = [m for m in ROOM if m["senderType"] == "Agent" and m["messageType"] != "participant"]
print(f"counting tool and thinking events too: {at(events[-1]) - at(events[0])}")

prev = at(human_text[0])
for n in (1, 2, 3, 4):
    frozen = next(m for m in seat_text if f"STAGE {n} FROZEN" in m["content"] and m is not final)
    print(f"stage {n}: frozen {clock(frozen)}, {round((at(frozen) - prev).total_seconds() / 60)} min after the previous point")
    prev = at(frozen)

print("messages per seat:", dict(collections.Counter(m["senderName"] for m in seat_text).most_common()))
pairs, mentions, to_lead = set(), 0, 0
for m in seat_text:
    for other in set(re.findall(r"@\[\[([0-9a-f-]{36})\]\]", m["content"])):
        if other in ids and other != m["senderId"]:
            mentions += 1
            to_lead += ids[other] == "team-lead"
            pairs.add((m["senderName"], ids[other]))
both = sum(1 for a, b in itertools.combinations(sorted(set(ids.values())), 2) if (a, b) in pairs and (b, a) in pairs)
print(f"seat-to-seat mentions: {mentions}, to the lead: {to_lead}, pairs with work in both directions: {both} of 15")

verdicts, listing = set(), []
for m in seat_text:
    hit = re.search(r"VERDICT (ACCEPT|REJECT)\s+(\S+(?: \+ \S+)*).*?revision:\s*([0-9a-f]{7,40})", m["content"], re.S)
    if hit and m["senderName"] == GATE and (hit.group(1), hit.group(3)) not in verdicts:
        verdicts.add((hit.group(1), hit.group(3)))
        listing.append(f"  {clock(m)} {hit.group(1):6} {hit.group(2):18} revision {hit.group(3)[:12]}")
print("gate verdicts on distinct revisions:", dict(sorted(collections.Counter(d for d, _ in verdicts).items())))
print("\n".join(listing))
seen = set()
for m in seat_text:
    hit = re.search(r"STAGE ACCEPT (stage-\d).{0,45}?([0-9a-f]{40})", m["content"], re.S)
    if hit and m["senderName"] == GATE and hit.groups() not in seen:
        seen.add(hit.groups())
        print(f"  {clock(m)} STAGE ACCEPT {hit.group(1)}        revision {hit.group(2)[:12]}")
print("tool calls by seats other than the gate:",
      sum(1 for m in ROOM if m["messageType"] == "tool_call" and m["senderName"] != GATE))
print("event types:", dict(collections.Counter(m["messageType"] for m in ROOM)),
      "| permission prompts:", sum("Permission needed" in m["content"] for m in ROOM if m["messageType"] != "tool_result"))

print("\n== evaluation/costs (Band's estimate at list prices)")
rows = [json.loads(line) for f in sorted(glob.glob("evaluation/costs/*.jsonl")) for line in open(f) if line.strip()]
for r in sorted(rows, key=lambda r: -r["cost_usd"]):
    print(f"  {r['seat']:15} ${r['cost_usd']:6.2f}  {r['requests']} requests")
total = sum(r["cost_usd"] for r in rows)
print(f"  all six seats ${total:.2f}, {sum(r['requests'] for r in rows)} requests; "
      f"without {GATE} ${total - sum(r['cost_usd'] for r in rows if r['seat'] == GATE):.2f} (Band's room header)")

print("\n== evaluation/faultline-c5-stage{1..4}.json (10 planted faults per stage)")
tot = collections.Counter()
for n in (1, 2, 3, 4):
    s = json.load(open(f"evaluation/faultline-c5-stage{n}.json"))["summary"]
    row = dict(probes=s["caught_by"]["probes"], shipped=s["caught_by"]["shipped"], probes_only=s["caught_only_by"]["probes"],
               shipped_only=s["caught_only_by"]["shipped"], survived=s["survived_all"], faults=s["counted"])
    tot.update(row)
    print(f"  stage {n}: {row}")
print(f"  all: {dict(tot)}")
runs = [line.split("\t") for line in open("evaluation/pristine-repeats.tsv") if line.strip()]
print(f"  probes on unmodified code: {len(runs)} runs, {sum(r[2] != '0' for r in runs)} failed")

print("\n== git: commits under stage-*/ by author")
log = subprocess.run(["git", "log", "--format=%an", "--", "stage-*"], capture_output=True, text=True).stdout.split("\n")
for name, n in collections.Counter(x for x in log if x).most_common():
    print(f"  {n:3} {name}")
print("\nLive accuracy: python3 evaluation/live/grade.py")

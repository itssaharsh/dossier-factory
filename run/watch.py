#!/usr/bin/env python3
"""Watch a running factory room from the outside and print one line per notable event.

usage: watch.py <room id> [--every 60] [--silence 900] [--pattern REGEX] [--logs <run dir>/logs]

Prints new text messages whose content matches the pattern (stage freezes, verdicts, final reports,
failures), a warning when the room has been silent longer than --silence seconds, and seat-log lines
that show a crash, a usage limit or a failed turn. It only reads: it never posts to the room, so it
is not an input to the run.
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import os
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import room as roomlib  # noqa: E402

DEFAULT = r"FROZEN|STAGE ACCEPT|VERDICT|FINAL REPORT|BLOCKED|claimed stage"
LOG_ALERT = re.compile(r"Traceback|turn failed|Failed to authenticate|[Uu]sage limit|weekly limit|watchdog|timed out|Agent stopped|Agent started|"
                       r"[Oo]verloaded|HTTP/1\.1 (?:401|403|429)| ERROR ")


def as_dt(value) -> dt.datetime:
    return value if isinstance(value, dt.datetime) else dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("room")
    ap.add_argument("--every", type=int, default=60)
    ap.add_argument("--silence", type=int, default=900)
    ap.add_argument("--pattern", default=DEFAULT)
    ap.add_argument("--logs", default=None)
    args = ap.parse_args()
    pat = re.compile(args.pattern, re.I)
    client = roomlib.AsyncRestClient(api_key=roomlib.human_key(),
                                     base_url=os.environ.get("BAND_REST_URL", "https://app.band.ai"))
    seen: set[str] = set()
    log_pos: dict[str, int] = {}
    warned_at = None
    first = True
    logs_first = True
    while True:
        try:
            got = await client.human_api_messages.list_my_chat_messages(args.room, limit=50, message_type="text")
            rows = sorted(got.data or [], key=lambda m: str(m.inserted_at))
            for m in rows:
                if m.id in seen:
                    continue
                seen.add(m.id)
                body = (m.content or "").replace("\n", " ")
                if not first and pat.search(body):
                    print(f"[{as_dt(m.inserted_at):%H:%M}] {m.sender_name}: {body[:220]}", flush=True)
            first = False
            allrows = (await client.human_api_messages.list_my_chat_messages(args.room, limit=1)).data or []
            if allrows:
                age = (dt.datetime.now(dt.timezone.utc) - as_dt(allrows[0].inserted_at)).total_seconds()
                if age > args.silence and (warned_at is None or warned_at != allrows[0].id):
                    print(f"[silence] no room activity for {int(age // 60)} min (last: {allrows[0].sender_name})",
                          flush=True)
                    warned_at = allrows[0].id
        except Exception as exc:  # keep watching through transient errors
            print(f"[watch] read failed: {type(exc).__name__}", flush=True)
        if args.logs:
            for log in sorted(pathlib.Path(args.logs).glob("*.log")):
                size = log.stat().st_size
                start = log_pos.get(log.name, size if logs_first else 0)
                if size > start:
                    with log.open("r", errors="replace") as f:
                        f.seek(start)
                        for line in f:
                            if LOG_ALERT.search(line) and not any(k in line for k in ("Tool call:", "Tool result", "no reply this turn")):
                                print(f"[{log.stem}] {line.strip()[:200]}", flush=True)
                log_pos[log.name] = size
            logs_first = False
        await asyncio.sleep(args.every)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

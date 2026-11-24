#!/usr/bin/env python3
"""The human's side of a factory run: make a room, seat the agents, send the one dispatch, and read
what was said. A message sent here is a human message in the room.

usage: room.py seats                                   list the seats (names and ids only)
       room.py create "<title>"                        prints the id of the new room
       room.py add <room id> <seat> [<seat> ...]
       room.py remove <room id> <seat> [<seat> ...]    take seats out of a finished room
       room.py send <room id> <file or text> --to <seat>[,<seat>...]
       room.py read <room id> [--limit N]              newest first, text messages
       room.py dump <room id> <out.jsonl> [--type text|all]
       room.py last <room id>                          seconds since the newest message (for watchdogs)

The human's Band key is read from $FACTORY_HOME/secrets/band.env (BAND_USER_API_KEY).
Seats are Band Desktop agents created by seats.sh; their ids are in $FACTORY_HOME/desktop_seats.yaml.
Neither file is in a repository.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import os
import pathlib
import sys

import yaml
from band_rest.client import AsyncRestClient
from band_rest.human_api_chats.types.create_my_chat_room_request_chat import CreateMyChatRoomRequestChat
from band_rest.types.chat_message_request import ChatMessageRequest
from band_rest.types.chat_message_request_mentions_item import ChatMessageRequestMentionsItem
from band_rest.types.participant_request import ParticipantRequest

HOME = pathlib.Path(os.environ.get("FACTORY_HOME", "/work"))
SEATS_FILE = HOME / "desktop_seats.yaml"
KEY_NAME = "BAND_USER_API_" + "KEY"


def human_key() -> str:
    for line in (HOME / "secrets" / "band.env").read_text().splitlines():
        if line.startswith(KEY_NAME):
            return line.partition("=")[2].strip()
    sys.exit(f"no {KEY_NAME} line in {HOME / 'secrets' / 'band.env'}")


def seats() -> dict:
    return yaml.safe_load(SEATS_FILE.read_text()) or {} if SEATS_FILE.exists() else {}


def arg_after(flag: str, default=None):
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else default


async def main() -> int:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    client = AsyncRestClient(api_key=human_key(), base_url=os.environ.get("BAND_REST_URL", "https://app.band.ai"))
    word = sys.argv[1]
    if word == "seats":
        for name, v in seats().items():
            print(name, v["agent_id"])
    elif word == "create":
        got = await client.human_api_chats.create_my_chat_room(chat=CreateMyChatRoomRequestChat(title=sys.argv[2]))
        print(got.data.id)
    elif word == "add":
        known = seats()
        for seat in sys.argv[3:]:
            await client.human_api_participants.add_my_chat_participant(
                sys.argv[2], participant=ParticipantRequest(participant_id=known[seat]["agent_id"], role="member"))
            print("added", seat)
    elif word == "remove":
        known = seats()
        for seat in sys.argv[3:]:
            try:
                await client.human_api_participants.remove_my_chat_participant(sys.argv[2], known[seat]["agent_id"])
                print("removed", seat)
            except Exception as exc:
                print("could not remove", seat, type(exc).__name__)
    elif word == "send":
        source = sys.argv[3]
        path = pathlib.Path(source)
        text = path.read_text() if ("\n" not in source and len(source) < 255 and path.is_file()) else source
        known, mentions = seats(), []
        for seat in (arg_after("--to", "") or "").split(","):
            if seat:
                mentions.append(ChatMessageRequestMentionsItem(
                    id=known[seat]["agent_id"], handle=seat, name=seat, kind="mention"))
        if not mentions:
            sys.exit("every message needs at least one --to seat")
        got = await client.human_api_messages.send_my_chat_message(
            sys.argv[2], message=ChatMessageRequest(content=text, mentions=mentions))
        print("sent", getattr(got.data, "id", ""), f"({len(text)} chars)")
    elif word in ("read", "last"):
        limit = int(arg_after("--limit", 20)) if word == "read" else 1
        got = await client.human_api_messages.list_my_chat_messages(sys.argv[2], limit=min(limit, 100))
        rows = got.data or []
        if word == "last":
            if not rows:
                print("-1")
            else:
                at = rows[0].inserted_at
                at = at if isinstance(at, dt.datetime) else dt.datetime.fromisoformat(str(at).replace("Z", "+00:00"))
                print(int((dt.datetime.now(dt.timezone.utc) - at).total_seconds()))
            return 0
        for m in rows:
            body = (m.content or "").strip().replace("\n", " ")
            print(f"{m.inserted_at} [{m.message_type}] {m.sender_name or m.sender_id}: {body[:400]}")
    elif word == "dump":
        out = pathlib.Path(sys.argv[3])
        kind = arg_after("--type", "text")
        rows, page = [], 1
        while True:
            got = await client.human_api_messages.list_my_chat_messages(
                sys.argv[2], page=page, page_size=100, message_type=None if kind == "all" else kind)
            batch = got.data or []
            rows += batch
            if len(batch) < 100:
                break
            page += 1
        rows.sort(key=lambda m: str(m.inserted_at or ""))
        with out.open("w", encoding="utf-8") as f:
            for m in rows:
                f.write(m.model_dump_json() + "\n")
        print(f"{len(rows)} message(s) written to {out}")
    else:
        sys.exit(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

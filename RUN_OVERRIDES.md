# Run overrides: the exact commands for each stage

Use this table, not the folder names inside `stage-2/RUN.md` and `stage-4/RUN.md`.

| Stage | Build (from the repository root) | Start (serves `GET /health` on port 8080) |
|---|---|---|
| 1 | `docker build -t dossier-stage-1 stage-1` | `docker run --rm -p 8080:8080 -e PORT=8080 -e NIMBLE_API_KEY -e NIMBLE_BASE_URL -e TAVILY_API_KEY -e TAVILY_BASE_URL dossier-stage-1` |
| 2 | `docker build -t dossier-stage-2 stage-2` | `docker run --rm -p 8080:8080 -e PORT=8080 -e NIMBLE_API_KEY -e NIMBLE_BASE_URL -e TAVILY_API_KEY -e TAVILY_BASE_URL dossier-stage-2` |
| 3 | `docker build -t dossier-stage-3 stage-3` | `docker run --rm -p 8080:8080 -e PORT=8080 -e NIMBLE_API_KEY -e NIMBLE_BASE_URL -e TAVILY_API_KEY -e TAVILY_BASE_URL dossier-stage-3` |
| 4 | `docker build -t dossier-stage-4 stage-4` | `docker run --rm -p 8080:8080 -e PORT=8080 -e NIMBLE_API_KEY -e NIMBLE_BASE_URL -e TAVILY_API_KEY -e TAVILY_BASE_URL dossier-stage-4` |

## Why this file exists

`stage-2/RUN.md` is byte-for-byte `stage-1/RUN.md`, and `stage-4/RUN.md` is byte-for-byte `stage-3/RUN.md`. When a
builder seat copied each frozen folder forward (commits `179e0d8` and `96c5a91`), the file kept the previous stage's
title, folder and image name, and no seat changed it. Followed literally, `stage-2/RUN.md` builds stage 1 and
`stage-4/RUN.md` builds stage 3. `stage-1/RUN.md` and `stage-3/RUN.md` are correct as written.

The frozen stage folders were intentionally left untouched after acceptance. Stage code and its files are only
ever written by the factory's seats, and a folder is frozen at the gate's STAGE ACCEPT, so the fix is here,
outside the folders, and not in them. The gate's own check built each folder from its `Dockerfile` and did not catch
the stale name (`FACTORY.md` §3, "Missed by the gate").

## What still applies from each stage's RUN.md

Everything except the folder and image name: the port, the provider variables, the mock-web steps, the unit-test
command and the notes on where state is kept. With the names corrected:

```sh
# against the organisers' mock web (N = 1, 2, 3 or 4; <kit> = a checkout of band-ai/sf-buildathon-2026)
docker build -t dossier-web <kit>/challenges/dossier/web
docker network create dossier
docker run --rm -d --name web --network dossier -e MOCK_ADMIN_TOKEN=local-admin \
  -v "<kit>/challenges/dossier/web/corpus/sample:/data/corpus:ro" -p 8081:8080 dossier-web
docker run --rm --network dossier -p 8080:8080 -e PORT=8080 \
  -e NIMBLE_API_KEY=local -e NIMBLE_BASE_URL=http://web:8080/nimble \
  -e TAVILY_API_KEY=local -e TAVILY_BASE_URL=http://web:8080/tavily \
  dossier-stage-N

# unit tests, no Docker
cd stage-N && python3 -m unittest discover -s tests -t .
```

The organisers' harness builds each folder from its own `Dockerfile` and does not read `RUN.md`:
`python -m harness run --track dossier --repo <clone> --all --mode isolated`.

## Checked

The record of following the table above, literally, on a fresh signed-out clone is `evaluation/run-by-hand.txt`.

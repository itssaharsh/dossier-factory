# Dossier service — stage 1

Run every command from the repository root.

## Build and start

```sh
docker build -t dossier-stage-1 stage-1
docker run --rm -p 8080:8080 -e PORT=8080 \
  -e NIMBLE_API_KEY -e NIMBLE_BASE_URL -e TAVILY_API_KEY -e TAVILY_BASE_URL \
  dossier-stage-1
```

The service listens on `0.0.0.0:$PORT` (default `8080`). `GET /health` answers
`200 {"status": "ok"}` once it can serve requests (a few seconds after start).
Leave a `*_BASE_URL` variable unset to use the provider's real endpoint; never set it empty.

## Against the mock web

```sh
docker build -t dossier-web <kit>/challenges/dossier/web
docker network create dossier
docker run --rm -d --name web --network dossier -e MOCK_ADMIN_TOKEN=local-admin \
  -v "<kit>/challenges/dossier/web/corpus/sample:/data/corpus:ro" -p 8081:8080 dossier-web
docker run --rm --network dossier -p 8080:8080 -e PORT=8080 \
  -e NIMBLE_API_KEY=local -e NIMBLE_BASE_URL=http://web:8080/nimble \
  -e TAVILY_API_KEY=local -e TAVILY_BASE_URL=http://web:8080/tavily \
  dossier-stage-1
```

## Unit tests (no Docker)

```sh
cd stage-1 && python3 -m unittest discover -s tests -t .
```

## Notes

- State is held in memory and journaled to `$DOSSIER_DATA_DIR/journal.jsonl` (the image sets
  `/data`) before each write is acknowledged; a restarted process replays it.
- `/_test/reset`, `/_test/clock`, `/_test/export` and `/_test/import` are enabled and need no
  authentication.

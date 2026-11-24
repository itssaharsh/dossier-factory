# Dossier service — stage 3

Run every command from the repository root.

## Build and start

```sh
docker build -t dossier-stage-3 stage-3
docker run --rm -p 8080:8080 -e PORT=8080 \
  -e NIMBLE_API_KEY -e NIMBLE_BASE_URL -e TAVILY_API_KEY -e TAVILY_BASE_URL \
  dossier-stage-3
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
  dossier-stage-3
```

## Unit tests (no Docker)

```sh
cd stage-3 && python3 -m unittest discover -s tests -t .
```

## Notes

- State is held in memory and journaled to `$DOSSIER_DATA_DIR/journal.jsonl` (default and image
  setting `/var/lib/dossier`, on the container filesystem). Every write is appended and fsync'd
  before it is acknowledged; on start the journal is replayed and compacted into one snapshot, so
  the same container restarted after `docker kill` answers as before (a build interrupted by the
  stop is dropped and its dossier answers as before that build).
- `/_test/reset`, `/_test/clock`, `/_test/export` and `/_test/import` are enabled and need no
  authentication.

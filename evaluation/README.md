# Evaluation

Everything here was measured after the run, on copies of the frozen folders. Nothing here was shown to
a seat.

| File | What it holds |
|---|---|
| `harness-c5-summary.json` | `python -m harness run --track dossier --all --mode isolated` on a fresh clone. The harness sets `"preview": true` on this track because the shipped checks are only part of the judges' suite |
| `faultline-c5-stage{1..4}.json` | 10 planted faults per stage (seed 7), each run against the factory's probes and the shipped checks |
| `probe_check.sh`, `shipped_check.sh` | how a planted-fault copy is run against each suite |
| `pristine-repeats.tsv` | the probes on unmodified code, three runs per stage: stage, run, exit code, seconds |
| `costs/<seat>.jsonl` | one line per seat: model, requests, tokens, and Band's estimated cost at list prices |
| `toy-harness-summary.json` | the same six mandates on the practice track, in isolated mode |
| `path_audit.py` | lists every tool call by a non-gate seat that names the second kickoff copy, the harness, the checks, the answer key or another run's folder, or searches `/work` broadly (`FACTORY.md` §3): `python3 evaluation/path_audit.py room.json` |
| `ui/` | the stage-2 screens at 1280 and 375 pixels, from the frozen folder on the sample corpus |
| `live/` | `stage-4/` against live Nimble for stripe.com, databricks.com and figma.com (runway.com is `dossier-runway.com.json` at the root), each saved unedited, and `reference-<domain>.txt`: the reference used to grade them, made on 21 Nov by Gemini 2.5 Flash with Google Search (see `FACTORY.md` §10) |

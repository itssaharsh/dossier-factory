# Evaluation

Everything here was measured after the run, on copies of the frozen folders. Nothing here was shown to
a seat.

## Reproduce each number

Every command runs from the root of a fresh clone. "Kit" is a checkout of the organisers' kickoff package
(`band-ai/sf-buildathon-2026`) with its own `.venv`.

| Claim in `README.md` / `FACTORY.md` | Command | Needs |
|---|---|---|
| 1 human message; 3 h 04 min delivery; minutes per stage; messages, mentions and reciprocal pairs; 5 accepts and 2 rejects; 948 tool calls; $94.60 and $78.55; 26 and 11 of 40 faults; commits per seat | `python3 evaluation/check_numbers.py` | Python 3 only |
| Stages 1–4 pass the public kit's checks | from the kit: `python -m harness run --track dossier --repo <clone> --all --mode isolated` (about 5 min) | Docker, kit |
| Gates 1, 2 and the mandate part of gate 4 | from the kit: `python -m harness check <clone> --track dossier` | kit |
| Mandates name no track term | `python3 tools/mandate_lint.py --mandates mandates --vocabulary <kit>/challenges/dossier/vocabulary.json --seats team-lead,spec-analyst,builder-one,builder-two,quality-gate,cost-economist` | kit |
| Planted faults: probes 26 of 40, public checks 11 of 40, probes clean 12 of 12 | `KIT=<kit> PROBE_PYTHON=<python with playwright> evaluation/faultline.sh <out dir>` (about 3 h 45 min; same seed, same 40 faults) | Docker, kit, Playwright Chromium |
| Research economy: 7.77 against 39.0 units per correct field | start the mock web and the stage-4 service (as in `demo.sh`), then `python3 -I evaluation/economy_benchmark.py --service <service URL> --mock <mock URL> --admin-token <token> --corpus <kit>/challenges/dossier/web/corpus/sample` (about 15 s) | Docker, kit |
| Every wrong, unknown and contested live field, with its citation and root cause | `python3 evaluation/live/misses.py` writes `evaluation/live/MISSES.md` | Python 3 only |
| Live accuracy tables (`FACTORY.md` §10): the twelve companies, the five held out, the second six | `python3 evaluation/live/grade.py` regrades the saved responses | Python 3 only |
| The sealed examiner's 94 of 96 (`examiner/RESULTS.md`) | `sha256sum -c SHA256SUMS` in `evaluation/examiner/`, then its `README.md`: one stage's service and the mock web running, `python3 -m unittest test_stage_<n> -v` with `DOSSIER_DOMAINS` set to the twelve sample company names | Docker, the kickoff package |
| A new live response | `GEMINI_API_KEY=… python3 evaluation/live/reference.py <domain>` first, then `NIMBLE_API_KEY=… evaluation/live/run_live.sh <domain>` | Docker, both keys |
| No seat opened the checks, harness, answer key or another run | `python3 evaluation/path_audit.py room.json` | Python 3 only |
| Run any stage by hand | the four-row table in `README.md` and `RUN_OVERRIDES.md`; the record of doing it is `run-by-hand.txt` | Docker |

Not reproducible from this repository, and said so where it is quoted: the seats' Claude Code session logs (kept on the
run machine; `costs/` holds their totals), the practice-track run's room and spend, and the Playwright script that
captured `ui/` (the same screens can be audited with `tools/uiaudit.py`).

## Files

| File | What it holds |
|---|---|
| `harness-c5-summary.json` | `python -m harness run --track dossier --all --mode isolated` on a fresh clone. The harness sets `"preview": true` on this track because the shipped checks are only part of the judges' suite |
| `faultline-c5-stage{1..4}.json` | 10 planted faults per stage (seed 7), each run against the factory's probes and the shipped checks |
| `probe_check.sh`, `shipped_check.sh` | how a planted-fault copy is run against each suite |
| `pristine-repeats.tsv` | the probes on unmodified code, three runs per stage: stage, run, exit code, seconds |
| `costs/<seat>.jsonl` | one line per seat: model, requests, tokens, and Band's estimated cost at list prices |
| `toy-harness-summary.json` | the same six mandates on the practice track, in isolated mode |
| `check_numbers.py` | recomputes the numbers quoted in `README.md` and `FACTORY.md` from `room.json`, the git history and this folder |
| `faultline.sh` | the planted-fault run end to end: plan, both check suites on every faulty copy, three clean probe runs per stage |
| `economy_benchmark.py`, `economy-benchmark.json` | the matched benchmark: the submitted stage 4 and a research-only baseline on 12 companies x 2 epochs, same oracle, unknown never correct |
| `economy-baseline.json` | the economist's own baseline (every available operation once per company) on the 12 sample companies: `python3 -I stage-4/acceptance/measure.py --mock <mock web URL> --admin-token <token> --corpus <kit>/challenges/dossier/web/corpus/sample --baseline` |
| `path_audit.py` | lists every tool call by a non-gate seat that names the second kickoff copy, the harness, the checks, the answer key or another run's folder, or searches `/work` broadly (`FACTORY.md` §3): `python3 evaluation/path_audit.py room.json` |
| `examiner/` | added after the run: 96 acceptance tests written from the specifications alone by an agent with no sight of the code, sealed by hash before any run (`SEALED.md`), and every result (`RESULTS.md`, `logs/`) |
| `ui/` | the stage-2 screens at 1280 and 375 pixels, from the frozen folder on the sample corpus |
| `live/` | `stage-4/` against live Nimble, one saved response per company, unedited (`dossier-<domain>.json`; runway.com is `dossier-runway.com.json` at the root), the reference each is graded against (`reference-<domain>.txt`, Gemini 2.5 Flash with Google Search, made before the live run), and the scripts: `reference.py`, `run_live.sh`, `grade.py` (see `FACTORY.md` §10) |

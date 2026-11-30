# Dossier, built by a six-seat Band Desktop factory from one message

**Team:** Saharsh Tibrewala (solo) · **Track:** dossier · **Event:** BAND Dark Factory Buildathon, San Francisco & Remote

**Video:** [2 min 32 s walkthrough of the room and the result](https://youtu.be/OY2V-6fhE40) (recorded 26 Nov, when four real companies had been run: its "12 of 24" is those four) · **Presentation:** [`presentation/dossier-factory-presentation.pdf`](presentation/dossier-factory-presentation.pdf)

**A six-seat factory built all four stages of Dossier from one dispatch in 3 h 04 min, with no human in the room.**
Dossier is a web service that researches a company from its domain name and returns each fact (CEO,
headquarters, funding and more) beside the quoted sentence and page it came from. Six Claude Code seats in one
Band Desktop room planned, built, checked and costed it, stage by stage; this repository is that factory and
what it produced.

One row per line of the event's rubric. Every number is as measured, with how it was measured and where to check it.

| Rubric line | Measured | How it was measured, and where to check it |
|---|---|---|
| **Factory (40 %)** | **4 of 4** stages pass the public kit's harness in isolated mode. **1** human message, the dispatch. **3 h 04 min** delivery. **$94.60** model spend. One gate rejection that led to a fix | Harness: a fresh signed-out clone of commit `2ec5701`, in `evaluation/harness-fresh-clone.txt`; no stage folder has changed since, and the judges' harness has more tests. Message count and delivery (first to last message a seat sent): `python3 evaluation/check_numbers.py`, from `room.json`. Spend: Band's estimate at list prices for all six seats, per seat in `evaluation/costs/` (Band's room header shows $78.55, which leaves out the gate; `FACTORY.md` §6). Rejection: `VERDICT REJECT` on revision `0091f7b` naming `standards/ui.md` rule 10, fix commit `f9f0e7e`, `STAGE ACCEPT` naming `f9f0e7e` (`room.json`, 13:39:45 to 13:56:48 UTC) |
| **Agent teamwork (20 %)** | **6** seats. **99** commits under `stage-*/`, every one a seat's. **7** gate verdicts and **5** stage acceptances, each naming its exact revision. **14 of 15** seat pairs handed work in both directions | Commits: `git log --format=%an -- 'stage-*' \| sort \| uniq -c`. Verdicts with their revisions (5 accepts and 2 rejections: one rejection changed the work, the other re-found a defect the analyst's probes had already sent back), the 273 seat-to-seat mentions (25 of them to the lead) and the pairs: `python3 evaluation/check_numbers.py`. What each seat owns and may not do: `FACTORY.md` §1–2 and `mandates/` |
| **Research economy (20 %)** | **7.77** units per correct field, against **39.0** for a research-only baseline: about 5 times less | A fixed workload measured after the run: the 12 sample companies at 2 mock epochs, 24 builds per method, the same oracle, an unknown field never counted as correct (`evaluation/economy-benchmark.json`, written by `evaluation/economy_benchmark.py`; table below). The run's original figure, **6.37**, is single-seed: 12 companies at one epoch (`FACTORY.md` §7) |
| **App (20 %)** | On the mock workload: **138 of 144** fields right, **0** wrong, 6 unknown. On the live web, a harder, extra test on 23 real companies: **33 of 72** right on twelve, **16 of 30** on five held out, and **12 right** of 26 graded on six more | Mock: the same 24 builds (`evaluation/economy-benchmark.json`). Live: one build per company on the frozen stage 4, graded against references by `python3 evaluation/live/grade.py` (`FACTORY.md` §10; "Limits" below has the wrong and unknown counts). The screens are in `evaluation/ui/`; `./demo.sh` runs the service |
| **Verification** | **26 of 40** planted faults caught by the factory's probes, against **11 of 40** by the shipped checks. Sealed examiner: **94 of 96** tests pass; it was added after the run | Faults: `evaluation/faultline-c5-stage{1..4}.json`, repeated on 30 Nov from a public clone with `evaluation/faultline.sh` (same 40 outcomes). Examiner: 96 tests written from the specifications alone by an agent that never saw the code, hashed and committed before any run (`evaluation/examiner/RESULTS.md`) |

## For judges, in five minutes: each claim and where to check it

| Claim | Where to check it |
|---|---|
| Six seats, what each owns and may not do, and the protocol between them | `FACTORY.md` §1–2; `mandates/` (one file per seat, generic: no endpoint, field or code) |
| One human message; everything else is seats | `room.json` (the whole room as downloaded from Band) and `dispatch/sent.md`; `python3 evaluation/check_numbers.py` counts it |
| Every commit under `stage-*/` is a seat's | `git log --format=%an -- 'stage-*' \| sort \| uniq -c` |
| Each gate verdict names its exact revision | `python3 evaluation/check_numbers.py` lists the 7 verdicts and 5 stage acceptances with time and revision; search `room.json` for `VERDICT` |
| A rejection that changed the work | `room.json` at 13:39:45 UTC: `VERDICT REJECT S3-1+S3-2` on revision `0091f7b`, naming `standards/ui.md` rule 10; the fix is commit `f9f0e7e` (13:44:50); `STAGE ACCEPT stage-3` at 13:56:48 names `f9f0e7e` |
| Delivery time and cost | `python3 evaluation/check_numbers.py`; per seat in `evaluation/costs/`; `FACTORY.md` §6 |
| Each stage runs by the commands on this page | `evaluation/run-by-hand.txt`: the table above followed as written on a fresh clone in a fresh Docker daemon; each stage answers `GET /health` with 200 |
| Stages pass the public kit's checks | `evaluation/harness-fresh-clone.txt`: the gate check and all four stages in isolated mode on a fresh signed-out clone of this repository, 30 Nov; `evaluation/harness-c5-summary.json` is the same run made on 24 Nov. From the kickoff checkout: `python -m harness run --track dossier --repo <this repository> --all --mode isolated` |
| 26 of 40 planted faults caught, 11 by the shipped checks | `evaluation/faultline-c5-stage{1..4}.json`; `evaluation/faultline.sh` repeats it (done on 30 Nov: same 40 outcomes) |
| Research economy against a baseline | `evaluation/economy-benchmark.json`; `evaluation/economy_benchmark.py` |
| Live accuracy and precision, and why misses happen | `python3 evaluation/live/grade.py`; `evaluation/live/MISSES.md`; references and their sources in `evaluation/live/SOURCES.md` |
| The live file is the service's own output | `dossier-runway.com.json` is `GET /dossiers/runway.com` from `stage-4/`, built once against the live web and saved unedited. Its CEO, legal name and CFO are wrong; the CEO field is marked contested and lists the right name with its source (`FACTORY.md` §10) |
| A reader who never saw the code tests it from the specifications | `evaluation/examiner/RESULTS.md`: 96 tests written from the four specifications alone, hashed and committed before any run, added after the factory run; 94 pass. One failure is the test's own; the other is a point where the test and the analyst's ruling read the specification differently (`FACTORY.md` §10, "Past-date answers") |
| No seat opened the checks or an answer key | `python3 evaluation/path_audit.py room.json`; `FACTORY.md` §3 |

The 168 `[redacted]` markers in `room.json` are Band's own: it masks strings that look like credentials; we changed nothing.

## Limits

**Live accuracy is mixed.** The live web is an extra test, harder than the mock workload the rubric's research
economy uses. One build per company on the frozen stage 4, graded by script (`python3 evaluation/live/grade.py`):

| Companies | Right | Wrong | Unknown | Not graded | Precision (right ÷ graded answers) | Where the field is marked `known` | Where it is marked `contested` |
|---|---|---|---|---|---|---|---|
| Twelve, references from a web-search model | 33 of 72 | 22 | 11 | 6 | 60 % (33 of 55) | 81 % | 51 % |
| Five held out, references committed and checked on the companies' own sites before their runs | 16 of 30 | 10 | 4 | 0 | 62 % (16 of 26) | 90 % | 44 % |
| Six more, graded only against the companies' own pages and press releases | 12 of 36 | 7 | 7 | 10 | 63 % (12 of 19) | 100 % | 50 % |

Over the first 17 companies: founding year 17 of 17, CEO 14, headquarters 12; legal name 2, headcount 3, funding 1.
Every answer carries its quoted source, and a field with no supporting source is `unknown`. Each wrong value
carries a citation that satisfies the specification's rule; the misses are sentences that fit the rule and state
something else (every wrong, unknown and contested field of those 17, with its citation, is in
`evaluation/live/MISSES.md`):

| Root cause | Wrong fields | Example |
|---|---|---|
| One round, not the total | 9 | Anthropic's $65 billion Series H returned as total funding |
| Sentence about something else | 8 | Vercel: "a Series F funding round valuing our company at $9.3 billion" read as funding raised |
| Stale source | 7 | Brex's former co-CEO, from an old executives page |
| Wrong entity | 4 | "STRIPE, LLC", a subsidiary, for Stripe's legal name |
| Third-party estimate | 2 | A directory's "31 employees" for Linear |
| Lookalike company | 1 | "RUNWAY EXPRESS LLC", a trucking firm, for Runway |
| Close call | 1 | Stripe's headquarters: "San Francisco" on Stripe's own site, South San Francisco in the reference |

That is all 32 wrong fields of the 17 companies. The 15 unknown fields (13 are legal names) had no sentence that
states them in the specification's form; none is budget exhaustion, since every build ended under its 80-unit cap.
On the twelve the count is 33 right as published; with the eight reference values that a later check on the
companies' own pages found different, it would be 32 (`evaluation/live/SOURCES.md`). The held-out five were graded
against references checked before their runs. `dossier-runway.com.json` at the root is the service's own unedited
output.
Its CEO, legal name and CFO are wrong; the CEO field is marked contested and lists the right name with its source.

**Two of the sealed examiner's 96 tests fail, both in stage 3.** One is the test's own defect: it missed a rule
the specification states. The other is a point where the test and the analyst's ruling read the specification
differently (`FACTORY.md` §10, "Past-date answers"); the organisers' tests decide which is right
(`evaluation/examiner/RESULTS.md`).

**The examiner was added after the factory run.** It is not part of the factory and no seat saw it. Its first
pass was discarded for an operator mistake in the company list and is published beside the second.

**`stage-2/RUN.md` and `stage-4/RUN.md` name the previous stage.** A seat copied them forward unchanged, the gate
did not run them as written, and the frozen folders were intentionally left untouched after acceptance. Run each
stage with exactly these commands (`RUN_OVERRIDES.md`); following them as written on a fresh clone is recorded in
`evaluation/run-by-hand.txt`:

| Stage | Build (from the repository root) | Start (serves `GET /health` on port 8080) |
|---|---|---|
| 1 | `docker build -t dossier-stage-1 stage-1` | `docker run --rm -p 8080:8080 -e PORT=8080 -e NIMBLE_API_KEY -e NIMBLE_BASE_URL -e TAVILY_API_KEY -e TAVILY_BASE_URL dossier-stage-1` |
| 2 | `docker build -t dossier-stage-2 stage-2` | `docker run --rm -p 8080:8080 -e PORT=8080 -e NIMBLE_API_KEY -e NIMBLE_BASE_URL -e TAVILY_API_KEY -e TAVILY_BASE_URL dossier-stage-2` |
| 3 | `docker build -t dossier-stage-3 stage-3` | `docker run --rm -p 8080:8080 -e PORT=8080 -e NIMBLE_API_KEY -e NIMBLE_BASE_URL -e TAVILY_API_KEY -e TAVILY_BASE_URL dossier-stage-3` |
| 4 | `docker build -t dossier-stage-4 stage-4` | `docker run --rm -p 8080:8080 -e PORT=8080 -e NIMBLE_API_KEY -e NIMBLE_BASE_URL -e TAVILY_API_KEY -e TAVILY_BASE_URL dossier-stage-4` |

**Run 6** (30 Nov, mandates changed so the gate runs `RUN.md` as written) was stopped unfinished at 2 h 15 min and is not used (`FIELD.md`).

**Run 7** (30 Nov, mandates aimed at live accuracy) finished in 2 h 54 min but scored lower on live accuracy, 9 right against 12 on the same six companies, and is not used (`FIELD.md`).

More limits, including time bounds that were reviewed in code and not run: `FACTORY.md` §10.

**Try it: one command, one dossier, every field with its source.** Needs Docker.

```sh
git clone https://github.com/itssaharsh/dossier-factory && cd dossier-factory && ./demo.sh
```

It builds the frozen stage 4, researches a sample company on the organisers' mock web and prints each field with
its quoted source. No key is needed. The first run builds two images (a minute or two); after that an answer
comes back in seconds. `NIMBLE_API_KEY=… ./demo.sh stripe.com` researches a real company (about 4 minutes), and
`KEEP=1 ./demo.sh` leaves the browser screens up.

**Research economy, matched benchmark** (measured after the run; `evaluation/economy_benchmark.py`). The 12 sample
companies at mock epochs 0 and 1, 24 first builds per method, the same oracle, six core fields; an unknown field
never counts as correct. The run's original figure, 6.37, is 12 companies at one epoch.

| Method | Builds | Units | Right | Wrong | Unknown | Units per correct field |
|---|---|---|---|---|---|---|
| Submitted stage 4, unchanged | 24 | 1,072 | 138 | 0 | 6 | **7.77** |
| Baseline: research only (one exact-domain search and one Nimble research run per build) | 24 | 624 | 16 | 4 | 124 | 39.0 |

Every number on this page has a reproducing command in `evaluation/README.md`.

## The app

The stage-2 screens, from the frozen folder on the kickoff package's sample corpus. Every screen is in
`evaluation/ui/`, at 1280 and 375 pixels wide.

| A dossier: each value beside its evidence | Disagreement stays visible | At 375 px |
|---|---|---|
| ![Dossier screen](evaluation/ui/05-dossier.png) | ![Contested fields](evaluation/ui/07-contested.png) | ![Dossier on a phone](evaluation/ui/09-dossier-375.png) |

## How to read this repository

| Path | What it holds |
|---|---|
| `FACTORY.md` | the factory: seats, design choices and their cost, time and spend, catching and recovering from bad work |
| `mandates/` | one instruction file per seat, headed by its harness, model and effort |
| `run/` | how the seats run: Band Desktop daemons and seats, room driver, one-command launch |
| `tools/` | programs the seats and the operator use: handoff and verdict cards, freeze, browser audit, metrics, timeline, fault planting, mandate lint |
| `standards/ui.md` | the user-interface bar the gate audits against |
| `dispatch/` | the dispatch template and the exact message sent (`sent.md`) |
| `stage-1/` … `stage-4/` | one complete service per stage: `Dockerfile`, `RUN.md`, source, unit tests, and `acceptance/` (the analyst's ledger, traps, rulings, probes and the economist's cost notes) |
| `evaluation/` | measurements made after the run on copies of the frozen folders, spend per seat and screenshots (see its `README.md`) |
| `room.json` | the whole room, as downloaded from Band |
| `dossier-runway.com.json` | the live research of runway.com (see the limits in `FACTORY.md` §10) |
| `presentation/` | the presentation (PDF, 8 slides) |
| `RUN_OVERRIDES.md` | the exact build and start commands for each stage, and why two `RUN.md` files name the previous stage |
| `demo.sh` | one command that builds stage 4 and prints a dossier with every field's source |
| `FIELD.md` | notes on what other entries' factories do, and the two later runs made from them (6 and 7), neither of which replaced run 5 |
| `LICENSE` | MIT |

## Words used here

| Word | Meaning |
|---|---|
| seat | one AI coding agent with its own identity in the Band room and its own instruction file (mandate) |
| room | the shared Band chat where the seats hand work to each other; `room.json` is its full export |
| dispatch | the one message a person sends to start the run |
| gate | the seat that runs every check and alone can accept work |
| probes | black-box checks the analyst writes from the specification, without seeing the code |
| shipped checks | the tests the organisers ship with the kickoff package, a sample of their full suite |
| freeze | locking a finished stage's folder so no later commit can change it |
| units | the metered research cost the specification charges per provider call |

# Factory

Six Claude Code seats in one Band Desktop room built Dossier stage by stage from a single dispatch.
**The lead plans but never codes; the builders code but never judge; the analyst writes the checks
from the specification and never reads the code; the gate runs every check and never edits; the
economist owns the bill. Only the gate's ACCEPT moves work forward.**

| Submitted run | |
|---|---|
| Stages frozen | **4 of 4**; every folder passes the public kit's checks for its stage in `--mode isolated` on a fresh clone (the judges' harness has more tests) |
| Human input | **1 message** (the dispatch); nothing else from a person in the room |
| Delivery time | **3 h 04 min** from the first to the last message a seat sent (11:27:09 → 14:31:26 UTC; the final report is at 14:31:18); 3 h 05 min 24 s if the seats' tool and thinking events count too |
| Per stage (to its freeze) | 1: 60 min · 2: 34 min · 3: 58 min · 4: 34 min |
| Model spend | **$94.60** for all six seats, Band's estimate at list prices from their session logs, on a Claude subscription (§6 explains the $78.55 in Band's room header) |
| Review that changed work | 7 gate verdicts on distinct revisions: 5 accepts and 2 rejections, 1 of which changed the work (the other re-found a defect the analyst's probes had already sent back), plus findings from the analyst, builders and economist |
| Planted faults | **26 of 40** caught by the factory's probes, **11 of 40** by the shipped checks |
| Research economy | **535 units** for the 12-company sample: **6.37 units per correct field** (84 of 84) |
| Frozen folders | 0 changes after any freeze, enforced by a git hook |

## 1. Seats: one per thing the work is judged on

| Seat | Harness · model · effort | Owns | May not |
|---|---|---|---|
| team-lead | Claude Code · claude-sonnet-5-5 · high | the plan, work items, freezes, final report | write code, run checks, accept |
| spec-analyst | Claude Code · claude-opus-5-5 · high | requirement ledger, trap list, black-box probes, rulings | read or edit product code |
| builder-one | Claude Code · claude-opus-5-5 · high | product work items (the core) | judge its own work, open the shipped checks |
| builder-two | Claude Code · claude-sonnet-5-5 · high | parallel work items, cross-review | the same |
| quality-gate | Claude Code · claude-opus-5-5 · high | every check, every verdict, stage acceptance | edit code or probes |
| cost-economist | Claude Code · claude-sonnet-5-5 · high | spend per correct output on a fixed workload | edit code, use any answer key |

Each seat is a persistent Band Desktop agent with an owned, headless Claude Code runtime.

**Why these six.** Correctness is checked twice by seats that cannot fix what they find: the analyst
writes probes from the specification without seeing code, and the gate runs them, the harness and the
drills without being allowed to edit. Throughput comes from two builders on disjoint files. Cost has an
owner: the economist writes the cost model and the workload, and its findings change the research path. The plan sits with a cheaper model. Opus goes where
judgement decides correctness (analyst, gate, the core builder); Sonnet where the work is coordination
or breadth.

**Work was shared.** Commits under `stage-*/`: builder-one 36, builder-two 31, spec-analyst 22,
cost-economist 10 (the gate and the lead commit nothing by design). Room messages: team-lead 95 (most are
numbered parts of a pasted specification), spec-analyst 31, builder-one 26, builder-two 21, quality-gate 20,
cost-economist 8. Of the 273 seat-to-seat mentions, 25 went to the lead; 14 of the 15 seat pairs exchanged
work in both directions.

## 2. How a stage runs

1. The lead opens one stage's specification, pastes it verbatim to the analyst, splits the work into
   items two builders can do in parallel, and assigns them with the verbatim sections they depend on.
   Later stages start by copying the frozen folder forward unchanged (this is how two `RUN.md` files
   kept the earlier folder's name; see §10).
2. The analyst turns every normative sentence into a numbered requirement in the stage's ledger, lists
   the traps a plausible implementation falls into, writes black-box probes, and rules on ambiguity.
3. Builders implement, run the probes for their requirements, and hand off to the gate with a card:
   full revision, commands and exit codes, requirement ids and the complete task text.
4. The gate checks out that exact revision in its own clone and runs, in order: diff scope ·
   container build from the folder's own `Dockerfile` · the analyst's probes · the kickoff harness · an upgrade drill from
   every earlier frozen stage · failure drills (hard kill and restart, provider errors and rate limits,
   concurrent identical requests) · a browser audit at 375 and 1280 px, signed out and signed in ·
   the economist's cost number. One verdict per revision, to the builder directly.
5. When every item is accepted and every requirement has a passing probe or a written reason, the gate
   runs the harness in isolated mode and posts STAGE ACCEPT. The lead freezes the folder with
   `tools/freeze.py`, and only then opens the next specification.

| Stage | Requirements in the ledger | Probe checks passing at acceptance |
|---|---|---|
| 1 | 149 (145 probed, 4 untestable offline, with written reasons) | 1,778 |
| 2 | 66 (65 probed, 1 untestable) | 4,829, including 16 browser probes at 375 and 1280 px |
| 3 | 54 (all probed) | 6,559, including a hard-kill restart and upgrades from stages 1 and 2 |
| 4 | 49 (all probed) | 9,496, including restarts with running builds and upgrades from stages 1 to 3 |

## 3. How bad work is caught, and how the factory recovers

**Real catches in the submitted run** (all in `room.json`; each ended in a later ACCEPT):

| Who | What was wrong |
|---|---|
| Gate REJECT, stage 3 (standards/ui.md rule 10) | for a contested executive, the screen showed the chosen name and only "Sources also name: …" for the rest, not every competing value with its source |
| spec-analyst ruling RUL3-9 and its probes, stage 3 (R3.11) | an `?as_of=` answer took `true_from` from history written after that moment; builder-one committed the fix at 13:26:42, before the gate's REJECT of the older revision was posted at 13:39:52 |
| `tools/freeze.py`, stage 2 | refused to freeze the accepted revision because a cost script had changed after it; the gate re-checked the new revision and accepted it before the freeze |
| builder-two, F-S1-3-1 and F-S1-3-2 | huge integers and bad framing could produce a 5xx; an invalid import was not refused cleanly |
| spec-analyst, F4-1 | a change to the budget handling broke 359 probe checks; fixed before stage 4 was accepted |
| builder-one, F3-B1-1 and F4-B1-1 | defects in the analyst's own feed, concurrency and upgrade probes: review runs both ways |
| cost-economist, C2-1 | rendered page fetches were bought for pages that could not yield a candidate; limited to the company's own site and pages naming it |

**Missed by the gate.** `stage-2/RUN.md` and `stage-4/RUN.md` still name the earlier folder (§10). The gate's
mandate says to build "following RUN.md exactly"; it printed the stale stage-2 file at 12:34:38 UTC, then built
the folder with its own command, so the file was never tested. The check that would have caught it compares the
folder and image names in a `RUN.md` with the folder it sits in.

**A second reader, after the run.** A separate agent that never saw this repository wrote 96 acceptance tests
from the four specifications alone; they were hashed and committed before any was run (`evaluation/examiner/`).
94 pass on the frozen folders. One failure is the test's own. The other is the `?as_of=` behaviour in §10
("Past-date answers"): the test and the analyst's ruling RUL3-9 read the specification differently, and the
organisers' tests decide which is right.

**Planted faults.** After the run, `tools/faultline.py` planted 10 random faults (fixed seed) in a copy of
each frozen stage's product code and ran both check suites against every copy.

| Stage | Caught by the probes | Caught by the shipped checks | Probes only | Shipped only | Survived both |
|---|---|---|---|---|---|
| 1 | 4 | 4 | 0 | 0 | 6 |
| 2 | 8 | 4 | 4 | 0 | 2 |
| 3 | 7 | 2 | 5 | 0 | 3 |
| 4 | 7 | 1 | 6 | 0 | 3 |
| **All** | **26 of 40** | **11 of 40** | **15** | **0** | **14** |

The probes passed on unmodified code in 12 of 12 repeat runs (three per stage), so these catches are not
false alarms. Of the 14 survivors, 2 only change a retry wait or count, 3 return None instead of False inside
validators, 1 is in a defensive path, and 8 are real or unproven gaps in the probes. Stage 1 is the weakest:
most of its survivors sit in the live-provider retry and research code that the mock web rarely reaches.
Results: `evaluation/faultline-c5-stage{1..4}.json`. On 30 Nov we repeated the whole measurement from a fresh
clone of the public repository with `evaluation/faultline.sh`: each of the 40 faults had the same outcome under
both suites, and the probes again passed 12 of 12 runs on unmodified code.

This measures what the factory's checks add beyond the shipped sample. It is not a neutral benchmark: the
probes are the factory's own, and the shipped checks are only part of the judges' suite (57 % of stage 1,
4–8 % of stages 2–4).

**An information boundary in file permissions, with one gap.** Two Band daemons run under two Unix users. In
the kickoff package the seats worked from (`/work/sf-buildathon-2026`), only the gate's user can read the shipped
checks, the harness and the answer key, and the other seats also got a copy holding only the specifications.
Neither user can read the human's secrets folder, which holds the Nimble key. **The gap: a second copy of the
kickoff package, `/work/shadow-kit`, kept for the operator's own testing, left its harness code and the sample
corpus's answer key (`challenges/dossier/web/corpus/sample/key.json`) readable by the seats' user.** Its checks
folder was closed. Earlier rehearsal runs' folders under `/work/runs/` were readable too. Each daemon also holds
the Band sign-in and passes the model login to its seats, and the seats have Docker access, so the boundary
prevents accidents rather than a deliberate bypass.

**How we checked that no seat opened those files.** We searched every tool call by the five seats other than the
gate, in `room.json` (948 calls) and in the seats' Claude Code session logs (1,423 tool-call entries; kept on the run machine,
not in this repository), for the second copy, the harness, the checks folder, the answer key and other runs'
folders, and for searches broad enough to reach them (`find` over `/` or `/work`, `/work/*` globs, recursive
grep). Every hit: builder-two listed the top folder of `/work/shadow-kit` and ran `find / -type d` for the mock
web's folder (11:28:01 UTC), and listed the top folder of one earlier run (11:28:21); builder-one listed
`/work/*/challenges/dossier/web` (11:28:02); the economist ran `find` over its own folders and `/tmp` (12:54:02);
and the analyst's and economist's scripts name `key.json` only to skip it. No call reads a file in the second
copy, the harness, the checks or another run. To repeat the search: `python3 evaluation/path_audit.py room.json`
(the same script takes the session logs as arguments).

The seats did read the mock web, which the kickoff package gives every team to run beside the service:
builder-one and the economist read its README and provider code, and the economist replayed its search ranking
offline to size finding C2-1. The change C2-1 led to (render only pages that can yield a value for the company
being researched) names no company or page.

**Freezes the repository enforces.** `tools/freeze.py` records a folder's revision, and a git hook then
refuses any push that changes it. Each freeze followed the gate's STAGE ACCEPT, and no seat saw a later
specification's text before the earlier folder froze.

**No person in the loop.** Seats run in Claude Code's "don't ask" mode with a fixed tool list. A command the
safety check would query is refused and the seat finds another way, so no approval request reaches a person.
Commands stop after 10 minutes unless a seat sets a longer limit, up to 55. Systemd restarts a daemon that
crashes. The room has 0 error events and 0 permission prompts.

## 4. Stand it up

One x86-64 Linux machine with Docker (we used 8 vCPU / 32 GB), Python 3.12, Node 22 with Claude Code, and
Band Desktop 0.5.0, which bundles the `band` CLI and its daemon. Then:

```sh
run/launch.sh <run name> dossier "<room title>"   # fresh repo + clones + seats + room + the dispatch
run/watch.py <room id>                            # read-only: freezes, verdicts, silences
run/end_run.sh <run dir>                          # after FINAL REPORT
```

`launch.sh` first makes one real model call and refuses to start if the login fails. It then reads each
seat's harness, model and effort from its mandate, prepares a spec-only copy of the kickoff package for
every seat except the gate, gives each seat its own clone, creates or restarts the Band Desktop seats, and
sends `dispatch/dossier.md` with the run's paths filled in. The exact message sent in this run is
`dispatch/sent.md`. Users, permissions and secrets: see `run/README.md`. The room driver (`run/room.py`), the
seat script (`run/seats.sh`) and the handoff cards (`tools/card.py`) began as my operator tools for an earlier
BAND Dark Factory entry and were rewritten for Band Desktop seats; everything under `stage-*/` was written in this run.

## 5. Design choices and what they cost

| Choice | Why | Cost |
|---|---|---|
| Probes written from the spec by a seat that never sees code | the shipped checks are 4–8 % of stages 2–4 | the analyst's ledger and probes: $23.13 |
| One verdict per revision after every drill | an ACCEPT that is later reversed confuses builders | longer gate turns ($16.05) |
| Upgrade drill from *every* earlier frozen stage | stage N must import every earlier export | one container per earlier stage per check |
| Seats mention only seats that must act | each mention costs a turn | no seat has the full picture by default |
| Sonnet for lead, builder-two, economist | coordination and breadth | less depth per turn, offset by cross-review |
| File-permission boundary as well as a rule | a rule alone can be broken by accident | two Unix users, two daemons and a spec-only copy of the kit |
| "Don't ask" mode | a question to a person would stop an unattended run | a seat must rewrite any command the safety check refuses |
| Foreground commands with time limits | a background job wakes nobody, and a hung one blocks everyone | a seat waits for its own long check |

## 6. Measured time and model spend

| Seat | Spend (USD, Band's estimate at list prices) | Model requests |
|---|---|---|
| builder-one | 34.20 | 293 |
| spec-analyst | 23.13 | 161 |
| builder-two | 16.36 | 269 |
| quality-gate | 16.05 | 229 |
| team-lead | 2.54 | 72 |
| cost-economist | 2.32 | 100 |
| **total** | **94.60** | **1,124** |

The figures are Band's catalog estimate from each seat's Claude Code session log, not a provider bill. Tokens
and the estimate per seat are in `evaluation/costs/`; to recompute the total, run
`python3 tools/metrics.py --room room.json --repo . --costs evaluation/costs`.

**Which cost figure is which.** Every dollar figure here is Band's estimate at list prices; the run used a Claude
subscription, so there is no per-call bill. **$94.60** is the headline: the model calls of all six seats in this
run, priced by Band from each seat's Claude Code session log (the table above, 1,124 requests). Band Desktop's room
header shows **$78.55**: the five seats served by the first daemon (34.20 + 23.13 + 16.36 + 2.54 + 2.32, to the
cent); quality-gate's $16.05 ran under the second daemon (§3), which that header leaves out. The per-seat figures,
and $23.13 and $16.05 in §5, are parts of $94.60. The $20.61 in §9 is a different run, the practice track. Research
spend is metered in the specification's units, not dollars (§7).

## 7. Research economy

The economist extracted the cost model from each specification and wrote a fixed workload on the kickoff
package's mock web (12 sample companies, fixed seed) with a script that runs it. The economist's own sandbox
could not open a network port, so it never ran the service: the gate ran the script on every candidate
revision and posted the numbers, and twice sent the script back broken (findings F2 and G2-2). The economist
worked from those numbers and from an offline replay of the mock's search ranking, which is how it found C2-1.

| Stage | Units for 12 builds | Correct fields | Units per correct field | Most units in one build |
|---|---|---|---|---|
| 1 | — | — | 5.17 | — |
| 2 (adds browser-text rendering) | 558 | 72 of 72 | 7.75 | 53 |
| 3 | 534 | 72 of 72 | 7.42 | — |
| 4 | 535 | 84 of 84 (7 fields) | **6.37** | 51 |

The figures are the gate's runs of that script, as posted in its verdicts and in the final report
(`room.json`); each stage's `acceptance/COSTS.md` holds the cost model and the workload. They are on the
sample corpus, with the factory's own oracle and one seed, and no other research strategy was measured for
comparison. **Matched benchmark, measured after the run** (`evaluation/economy_benchmark.py`, output in
`evaluation/economy-benchmark.json`). Same workload for both methods: the 12 sample companies at mock epochs 0 and 1,
24 first builds each, spend from the mock's own log, the analyst's oracle unchanged, six core fields, and an unknown
field never counted as correct.

| Method | Builds | Units | Right | Wrong | Unknown | Units per correct field |
|---|---|---|---|---|---|---|
| Submitted stage 4, unchanged | 24 | 1,072 | 138 | 0 | 6 | **7.77** |
| Baseline: research only (one exact-domain search and one Nimble research run per build) | 24 | 624 | 16 | 4 | 124 | 39.0 |

The baseline answers only where the mock's research has an entry (20 of 144 fields), and 4 of those are traps whose
citation does not support the claim; the service leaves those unknown. The 6.37 above is the original figure:
12 companies, one epoch, seven fields, with a correctly unknown field counted as correct.

**Every-operation-once baseline.** The economist's script also has a spend-only baseline, every available operation once per company, that the run never
executed; run after the fact (`evaluation/economy-baseline.json`), it spends 1,068 units for the same 12 companies, 89
each, over the 80-unit cap. The stage-4 service spends 535 with 84 of 84 fields correct: half the spend, and
6.37 units per correct field against at least 12.7 for the baseline even if it got every field right.

No build went over the 80-unit cap,
and a batch's spend always matched the mock's own log. A saving of about 3 units per build from pairing
queries was found but not applied, because it needed checking on more companies first. Live, the twelve builds
in §10 spent 748 units (50 to 69 each) for 33 correct of 72 core fields: about 23 units per correct
core field, against 6.37 on the mock web (the live builds' executives and investors were not graded).

## 8. What we tried that failed

- **Seats connected through the SDK.** Our first full runs joined the room as `band-sdk` agents on a server.
  The event asks for Band Desktop seats, so we installed Band Desktop on that server and rebuilt the runner
  around its owned runtimes.
- **A safety prompt addressed to a person.** The first attempt on Band Desktop stopped one minute in, when
  Claude Code's safety check asked about `rm -f *` and Band posted it to the human. We denied it, discarded the
  room and moved the seats to "don't ask" mode.
- **A command that never returned.** In a rehearsal the analyst's browser self-test hung and every other seat
  waited on it. Commands now have a default limit, and the next rehearsal recovered from a hang on its own.
- **Live answers from markdown pages.** An earlier full run on this setup named Runway's CEO "Business Model",
  taken from a broken link next to the word CEO. The dispatch now says a statement phrase inside link text
  states nothing. It removed that error, but this run still picked a wrong person (§10).
- **A reviewer on a second model family.** A seventh seat on Gemini 3 Flash worked, but its free quota ended
  after one review and its one finding was ruled not a requirement. We removed it.
- **Letting seats start background jobs.** In an earlier run no seat was in a turn for 183 of 300 minutes,
  because a background job that ended woke nobody. Background tasks are now off.
- **A freeze held only by a rule.** One commit changed a frozen folder 12 seconds after the next stage opened.
  `tools/freeze.py` and the git hook came from that.

## 9. Point it at another problem

The mandates name no endpoint, field, error code or test; the dispatch carries everything specific to
Dossier. That includes one paragraph of live-web guidance learned in rehearsals (spend first on the company's own
site; a markdown navigation bar states nothing; a statement phrase inside a link's text does not count for a person's
name; retry refused provider calls). It is in `dispatch/sent.md`, was sent before the run, and names no company. The submitted run is the fifth full
Dossier run of this factory (its room is titled "run 5"); the four before it were development runs, each in a fresh
room and repository, and none of their code is here. §8 says what each one changed. Two more runs were made after it, on 30 Nov, with changed mandates: run 6 was stopped unfinished and run 7 finished in 2 h 54 min but scored lower on live accuracy, so neither replaced run 5 (`FIELD.md` has both, with the numbers). The same six mandates, byte for byte, built the kickoff package's practice track (a shared counter,
four stages) in **58 min 27 s** for about $20.61 (from that run's room and Band usage export, which are not
in this repository), and all four folders pass all of the public kit's checks for that
track in isolated mode (`evaluation/toy-harness-summary.json`). Some mandate rules were learned in
Dossier rehearsals and kept in general wording, such as exports that keep raw responses and a trap list of
stale, unrendered, negated or imitated inputs.

## 10. Known limits

**Live accuracy is mixed, and uneven by field.** We built the frozen `stage-4/` once per company against live
Nimble for twelve companies and graded the six core fields against a reference made beforehand by a different
model with web search (Gemini 2.5 Flash with Google Search). The reference is a check, not ground truth: each one is a single Gemini 2.5 Flash answer with Google Search, saved
as returned by `evaluation/live/reference.py`; for the five held-out companies every reference field was also checked
against a page fetched from the company's own site before any run on them (15 confirmed, 4 corrected, 11 with no
primary source). The twelve companies below were checked the same way after their runs, without changing any
reference (28 confirmed, 8 differ, 36 with no primary source); `evaluation/live/SOURCES.md` lists every source. Result:
**33 of 72 right, 22 wrong, 11 unknown**, and 6 not graded because the reference gives no single value.
Precision: of the 55 answers that could be graded, 33 are right (60 %): 81 % where the service marks the field
`known` (13 of 16) and 51 % where it marks it `contested` and lists every competing value (20 of 39). All 61
answered fields carry a quoted source; a field with no supporting source is `unknown`.

| Field | right | wrong | unknown | not graded |
|---|---|---|---|---|
| legal name | 1 | 2 | 9 | 0 |
| headquarters | 8 | 3 | 0 | 1 |
| CEO | 9 | 2 | 0 | 1 |
| founded | 12 | 0 | 0 | 0 |
| headcount | 2 | 5 | 1 | 4 |
| funding | 1 | 10 | 1 | 0 |

The service is dependable on founding year, CEO and headquarters. It is not on the other three: it rarely finds
a sentence that supports a legal name, its headcount range is often off, and for funding it usually returns one
round, a valuation or a partial sum instead of the total.

How the sample was made, so it can be checked: the first four companies (runway, stripe, databricks, figma) were
run on 24 Nov, right after the factory run, and alone score 12 of 24. The other eight were chosen on 30 Nov
before any result existed, and their references were committed (`d842807`, 09:13 UTC) before their live runs
started (09:14 UTC). One build per company, no retries, nothing edited. `evaluation/live/` holds every response,
every reference and the three scripts; `python3 evaluation/live/grade.py` prints the tables here from those
files (the twelve first, then the held-out five), and its docstring states the grading rules.

| Company | legal name | headquarters | CEO | founded | headcount | funding | units |
|---|---|---|---|---|---|---|---|
| runway.com | wrong: RUNWAY EXPRESS LLC (Runway AI, Inc.) | right: New York | wrong: Chang She (Cristóbal Valenzuela / Anastasis Germanidis) | right: 2018 | wrong: 201-500 (579) | wrong: $100M ($860M) | 59 |
| airtable.com | unknown | right: San Francisco | not graded: Howie Liu (None) | right: 2012 | not graded: 1001-5000 (None) | wrong: $3M ($1,400M) | 50 |
| anthropic.com | unknown | right: San Francisco | right: Dario Amodei | right: 2021 | wrong: 501-1000 (5300) | wrong: $65,000M ($142,490M) | 53 |
| brex.com | unknown | not graded: Salt Lake City (None) | wrong: Henrique Dubugras (Pedro Franceschi) | right: 2017 | right: 1001-5000 | wrong: $315M ($1,500M) | 68 |
| canva.com | unknown | wrong: Austin (Sydney) | right: Melanie Perkins | right: 2013 | wrong: 1001-5000 (5800) | wrong: $248M ($569M) | 52 |
| databricks.com | unknown | right: San Francisco | right: Ali Ghodsi | right: 2013 | unknown | wrong: $500M (Approximately $32,000,000,000) | 69 |
| figma.com | right: Figma, Inc. | right: San Francisco | right: Dylan Field | right: 2012 | right: 1001-5000 | wrong: $749M ($1,400M) | 69 |
| notion.so | unknown | right: San Francisco | right: Ivan Zhao | right: 2013 | not graded: 11-50 (a range) | wrong: $10M ($344M) | 62 |
| plaid.com | unknown | right: San Francisco | right: Zach Perret | right: 2013 | wrong: 201-500 (1361) | wrong: $575M ($1,300M) | 65 |
| stripe.com | wrong: STRIPE, LLC (Stripe, Inc.) | wrong: San Francisco (South San Francisco, California and Dublin, Ireland) | right: Patrick Collison | right: 2010 | not graded: 1001-5000 (None) | unknown | 65 |
| vercel.com | unknown | right: San Francisco | right: Guillermo Rauch | right: 2015 | wrong: 1001-5000 (966) | wrong: $9,300M ($863M) | 68 |
| zapier.com | unknown | wrong: New England (San Francisco, California) | right: Wade Foster | right: 2011 | not graded: 1001-5000 (None) | right: $1M | 68 |

The reference's value is in brackets; units are the specification's research units for that build (748 in all).
Close calls are counted wrong: Stripe's headquarters (San Francisco against South San Francisco) and Runway's
headcount, where the reference lists estimates from 265 to 579 and gives 579.

**Held-out check.** Five more companies were chosen on 30 Nov and held out: linear.app, ramp.com, deel.com,
supabase.com and webflow.com. Their references were committed (`45ff9e2`, 13:50 UTC) and every reference field
was checked against a page from the company's own site, with four values corrected (`2973f80`, 14:20 UTC), before
their one live build each (started 15:10 UTC on 30 Nov, from a clone of this repository). Result:
**16 of 30 right, 10 wrong, 4 unknown**; precision 16 of 26 (62 %), 9 of 10 where the service marks the field
`known` and 7 of 16 where it marks it `contested`. On the 19 cells whose reference a primary source confirmed or
corrected: 13 right, 3 wrong, 3 unknown. The pattern is the same as on the twelve: founding year 5 of 5, CEO 5 of
5, headquarters 4 of 5; legal name 1, headcount 1, funding 0 (289 units in all).

| Company | legal name | headquarters | CEO | founded | headcount | funding | units |
|---|---|---|---|---|---|---|---|
| deel.com | unknown | right: San Francisco | right: Alex Bouaziz | right: 2019 | wrong: 1001-5000 (12386) | wrong: $156M ($1,300M) | 29 |
| linear.app | unknown | right: San Francisco | right: Karri Saarinen | right: 2019 | wrong: 11-50 (100-141) | wrong: $35M ($134M) | 68 |
| ramp.com | unknown | right: New York | right: Eric Glyman | right: 2019 | wrong: 1001-5000 (8474) | wrong: $300M ($5,000M) | 68 |
| supabase.com | right: Supabase Inc. | wrong: Camden (San Francisco, CA) | right: Paul Copplestone | right: 2020 | right: 201-500 | wrong: $500M ($1,000M) | 70 |
| webflow.com | unknown | right: San Francisco | right: Linda Tong | right: 2013 | wrong: 1001-5000 (800) | wrong: $72M ($335M) | 54 |

**Second held-out check, against primary sources only.** The five above were read during the root-cause work, so
six more companies were chosen on 30 Nov: posthog.com, sentry.io, gitlab.com, mercury.com, elevenlabs.io and
retool.com. Their references use only the companies' own pages and press releases, with the page and sentence for
every value (`evaluation/live/HELDOUT2.md`), and were committed (`5046f99`, 15:49 UTC) before their one live build
each (15:52 UTC). 26 of the 36 cells have a primary source and are graded. Result: **12 right, 7 wrong, 7
unknown**; precision 12 of 19 (63 %), 5 of 5 where the service marks the field `known` and 7 of 14 where it marks
it `contested`. All six legal names are unknown; CEO is right for 5 of 6 (352 units in all). One wrong cell is a
close call: Mercury's own page says "1,000+ employees", the reference is 1,000 and the service returned 1001-5000.

| Company | legal name | headquarters | CEO | founded | headcount | funding | units |
|---|---|---|---|---|---|---|---|
| elevenlabs.io | unknown | not graded: New York (None) | right: Mati Staniszewski | right: 2022 | right: 501-1000 | wrong: $180M ($781M) | 68 |
| gitlab.com | unknown | not graded: San Francisco (None) | wrong: Sytse Sijbrandij (Bill Staples) | not graded: 2012 (None) | right: 1001-5000 | not graded: $436M (None) | 58 |
| mercury.com | unknown | not graded: San Francisco (None) | right: Immad Akhund | wrong: 2016 (2017) | wrong: 1001-5000 (1000) | not graded: $150M (None) | 64 |
| posthog.com | unknown | not graded: San Francisco (None) | right: James Hawkins | right: 2020 | unknown | right: $194M | 67 |
| retool.com | unknown | right: San Francisco | right: David Hsu | right: 2017 | not graded: 201-500 (None) | not graded: $45M (None) | 64 |
| sentry.io | unknown | wrong: Foxborough (San Francisco) | right: Milin Desai | wrong: 2011 (2008) | not graded: 201-500 (None) | wrong: $60M ($217M) | 31 |

- **`dossier-runway.com.json` shows the hard part.** It was built once from the frozen `stage-4/` after the run
  and we did not edit or re-run it. Its CEO is Chang She: the company's own site quotes him, as the CEO of
  another company, on its fund page, and under the specification's ranking an own-site page outranks every
  other source. The field is marked contested and lists Cristóbal Valenzuela (Wikipedia) and a third name as
  competing values with their sources. Its legal name belongs to a trucking company called Runway Express, and
  its CFO "Growth Capital" is the end of another company's name ("Runway Growth Capital"); each came from a
  single page about a different company whose name contains "Runway", and the service did not tell them apart.
- **Two `RUN.md` files name the earlier folder.** `stage-2/RUN.md` is `stage-1/RUN.md` and `stage-4/RUN.md`
  is `stage-3/RUN.md`, copied forward unchanged (commits `179e0d8` and `96c5a91`); no seat updated them. The
  gate printed the stale file at 12:34:38 UTC but built the folder itself, so it did not notice. To run stage 2
  or 4, follow that file with the folder and image name changed to the stage's own (for example
  `docker build -t dossier-stage-4 stage-4`, then run `dossier-stage-4`); every other line applies unchanged.
  We did this after the run on a fresh clone: both folders build, answer `GET /health` with 200 and serve the
  UI. The public kit's harness builds each folder from its own `Dockerfile`, and all four pass its
  checks (`evaluation/harness-c5-summary.json`). Stage folders are the seats' work, so we did not edit them.
- **The economist could not run the service.** Its sandbox could not open a network port, so the gate ran
  every cost measurement for it (§7).
- **Past-date answers.** In an `?as_of=` answer the values are right, but a field's `true_from` and
  `learned_at` can come from a different build than the one current at that moment.
- **Upgrades.** A stage-3 export records a lookalike's page as `own`. After import to stage 4, the
  exported selection stands until the next build applies the stage-4 ownership rule.
- **Time bounds against live providers** were reviewed in code, not run.
- **No automatic wake-up.** If every seat went idle with work outstanding, the run would stall. It did not in the
  submitted run.
- **Machine paths.** The probes' defaults name this machine's folders for the mock web and the probe Python;
  `MOCK_WEB_DIR` and `PROBE_PYTHON` override them. Building and starting the service do not depend on them.
- **Card times.** One of 38 cards carries a time a seat typed by hand that is off by more than 5 minutes (8).
  Every time in this file comes from the room's own timestamps.

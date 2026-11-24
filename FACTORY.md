# Factory

Six Claude Code seats in one Band Desktop room built Dossier stage by stage from a single dispatch.
**The lead plans but never codes; the builders code but never judge; the analyst writes the checks
from the specification and never reads the code; the gate runs every check and never edits; the
economist owns the bill. Only the gate's ACCEPT moves work forward.**

| Submitted run | |
|---|---|
| Stages frozen | **4 of 4**; every folder claims its stage in `--mode isolated` on a fresh clone |
| Human input | **1 message** (the dispatch); nothing else from a person in the room |
| Delivery time | **3 h 04 min** (first seat text 11:27:09 UTC → final report 14:31:26 UTC); 3 h 05 min 33 s from the first to the last seat event, including join events |
| Per stage (to its freeze) | 1: 60 min · 2: 34 min · 3: 57 min · 4: 34 min |
| Model spend | **$94.60**, Band's usage estimate at list prices, on a Claude subscription |
| Review that changed work | 2 gate rejections among 7 verdicts on distinct revisions, plus findings from the analyst, builders and economist |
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
owner whose only output is a number and a veto. The plan sits with a cheaper model. Opus goes where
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
   Later stages start by copying the frozen folder forward unchanged.
2. The analyst turns every normative sentence into a numbered requirement in the stage's ledger, lists
   the traps a plausible implementation falls into, writes black-box probes, and rules on ambiguity.
3. Builders implement, run the probes for their requirements, and hand off to the gate with a card:
   full revision, commands and exit codes, requirement ids and the complete task text.
4. The gate checks out that exact revision in its own clone and runs, in order: diff scope ·
   container build per `RUN.md` · the analyst's probes · the kickoff harness · an upgrade drill from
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
| Gate REJECT, stage 3 (R3.11) | an `?as_of=` answer took `true_from` from history written after that moment |
| `tools/freeze.py`, stage 2 | refused to freeze the accepted revision because a cost script had changed after it; the gate re-checked the new revision and accepted it before the freeze |
| builder-two, F-S1-3-1 and F-S1-3-2 | huge integers and bad framing could produce a 5xx; an invalid import was not refused cleanly |
| spec-analyst, F4-1 | a change to the budget handling broke 359 probe checks; fixed before stage 4 was accepted |
| builder-one, F3-B1-1 and F4-B1-1 | defects in the analyst's own feed, concurrency and upgrade probes: review runs both ways |
| cost-economist, C2-1 | rendered page fetches were bought for pages that could not yield a candidate; limited to the company's own site and pages naming it |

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
Results: `evaluation/faultline-c5-stage{1..4}.json`.

This measures what the factory's checks add beyond the shipped sample. It is not a neutral benchmark: the
probes are the factory's own, and the shipped checks are only part of the judges' suite (57 % of stage 1,
4–8 % of stages 2–4).

**An information boundary in file permissions.** Two Band daemons run under two Unix users. The gate's
user alone can read the kickoff package's shipped checks, harness and answer key. Neither user can read the
human's secrets folder, which holds the Nimble key. Each daemon does hold the Band sign-in and passes the
model login to its seats, and the seats have Docker access, so this prevents accidents rather than a
deliberate bypass. We therefore audited the room: none of the 948 tool calls made by non-gate seats names
those check paths.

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
`dispatch/sent.md`. Users, permissions and secrets: see `run/README.md`.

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

## 7. Research economy

The economist extracted the cost model from each specification, built a fixed workload on the kickoff
package's mock web (12 sample companies, fixed seed), and measured the service after accepted changes to the
research path.

| Stage | Units for 12 builds | Correct fields | Units per correct field | Most units in one build |
|---|---|---|---|---|
| 1 | — | — | 5.17 | — |
| 2 (adds browser-text rendering) | 558 | 72 of 72 | 7.75 | 53 |
| 3 | 534 | 72 of 72 | 7.42 | — |
| 4 | 535 | 84 of 84 (7 fields) | **6.37** | 51 |

These numbers are on the sample corpus with the economist's own oracle; no build went over the 80-unit cap,
and a batch's spend always matched the mock's own log. A saving of about 3 units per build from pairing
queries was found but not applied, because it needed checking on more companies first.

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
Dossier. The same six mandates, byte for byte, built the kickoff package's practice track (a shared counter,
four stages) in **58 min 27 s** for about $20.61, and all four folders claim their stage at 100 % of that
track's suite in isolated mode (`evaluation/toy-harness-summary.json`). Some mandate rules were learned in
Dossier rehearsals and kept in general wording, such as exports that keep raw responses and a trap list of
stale, unrendered, negated or imitated inputs.

## 10. Known limits

- **Live accuracy is mixed.** We ran `stage-4/` once on live Nimble for runway.com, stripe.com, databricks.com
  and figma.com and scored the six core fields by hand against an independent search: **14 of 24 right, 7
  wrong, 3 unknown**. Headquarters and founding year were right 4 of 4, CEO 3 of 4, headcount 2 of 4, legal
  name 1 of 4, funding 0 of 4. figma.com was right on 5 of 6.
- **`dossier-runway.com.json` shows the hard part.** It was built once from the frozen `stage-4/` after the run
  and we did not edit or re-run it. Its CEO is Chang She: the company's own site quotes him, as the CEO of
  another company, on its fund page, and an own-site page outranks every other source. Its legal name belongs
  to a trucking company called Runway Express, and its CFO "Growth Capital" is the end of another company's
  name. The specification's support rule accepts each of them, and every competing value is listed with its
  source.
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

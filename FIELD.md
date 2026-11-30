# Field notes: what other factories do that this one does not

Written on 30 Nov 2026 from public repositories, the participant guide and the previous event's public entries.
One hour, inspiration only: no code was copied. Every figure about another entry is that entry's own claim, read
from its README or FACTORY.md on that date. Each figure was read a second time in that entry's own files later the
same day and is there as quoted; none was measured here. The live-file facts were read from each
entry's committed `dossier-runway.com.json`.

## What the guide scores, and what it does not

- `dossier-runway.com.json` "is not scored"; the organisers may re-run the highest stage on real companies "as
  evidence for App". Live accuracy is a credibility signal, not a rubric line.
- Research economy is spend "per correct field on a fixed stage-4 workload, compared with a fixed strategy
  benchmark", on the kit's mock web.
- Seat count and chat volume are not scored; a rejection counts only when it changed the work; ties go to the
  faster delivery, first to last seat message.

## The field (dossier track, 12 public entries read)

| Entry | Seats | Delivery | Human input | What stands out |
|---|---|---|---|---|
| zeyusuntt/lights-out | 5 + a script; a Codex second reader | 419 min | 1 message | acceptance suite sealed before code; a program closes a stage only when every verifying seat passed the same commit; 675 numbered spec sentences with evidence; 31 planted faults; a solo-agent baseline (23 min, $6.04, fails 22 sealed tests); watchdog with a restart cap and a usage-limit guard |
| jacedeno/dossier-dark-factory | 3 | 324 min incl. a 90 min usage-limit pause | 1 per stage, 4 rooms | pre-commit hook limits each seat to its own paths; economy on a fixed 12-company workload with a per-stage trend (13.18 → 11.29 → 9.78, 6.45 with browser sessions) and each strategy choice logged as a measured experiment |
| Rebell-Leader/double-blind-factory | 5, one on Gemini | 7 h 22 min | 1 message + 1 operator restart | an examiner publishes sealed spec-only suites after each freeze, with known failures listed; a table of failed development runs |
| Ryugi62/band-dossier-factory | 4 | 5 h 32 min | 1 per stage | a cost-auditor seat rejects a rise above 10 %; economy quoted against a named baseline (8.21 against 30.0 for one research run per company) |
| 1iyiwei/…-workspace-final | 5 | one room per stage, a day apart | 1 per stage | analyst writes black-box tests without reading code; a UX reviewer seat |
| manaspros/band-dark-factory-dossier | 5 | 9 h 17 min | 1 message + 1 operator restart | verifier on a different model family; says economy was not measured |
| others (6) | 3–5 | 28 min per stage to 23 h | 1–4 | mixed-family seats (Codex, OpenCode, Gemini), a "retro" seat that turns rejections into lessons, a shared-allowance budget seat |

This entry for comparison: 6 Claude Code seats, 184 min, 1 message, no operator action.

Live `runway.com` across those entries: the CEO is right in 6 of 12; one entry has a near-correct legal name, from
a state-registry aggregator page, and two have the wrong legal entity from an LEI listing; nobody has the funding
total (seven return the $2M seed round from one Wikipedia sentence); headcounts range from `51-200` to `10001+`.
Nobody fetches the company's own legal page, sums rounds or checks that a value's type fits its field. The reason
is in the specification: a value counts when one sentence has a statement phrase and a value in the field's
format, and the choice between candidates is fixed by source authority and recency, so a round is as valid as a
total. This entry's 33 of 72 on twelve companies is inside the field's range.

Previous event (other tracks; six winners): winners led with planted faults (36 of 36; 75 of 81 against 8 for
the shipped checks), an independent verifier, and a per-stage list of what the shipped checks never asked. Their
reported runs took 89 min to 5 h for $41 to $203.

## Gaps in this entry, ranked by rubric weight

| # | Rubric line | What others show that this entry does not |
|---|---|---|
| 1 | Factory (40) | a gate that provably ran what a reader will run: here the gate accepted two `RUN.md` files that build the previous folder |
| 2 | Factory (40) | a second model family on a checking seat |
| 3 | Factory (40) | a solo-agent baseline, so the factory's added value has a number |
| 4 | Research economy (20) | a named baseline for units per correct field, and the cost seat running its own measurement: here the economist never ran it, because its shell could not open a port and it did not try a container |
| 5 | Factory (40) | recovery machinery: a watchdog and a usage-limit guard (this entry had no stall, but would not recover from one) |
| 6 | Factory (40) | the acceptance suite sealed and hashed before code exists |
| 7 | App (20), credibility | live legal name, headcount and funding: unsolved by everyone, bounded by the specification |

Already here: probes written without code access, a freeze enforced by a git hook, planted faults (26 of 40
against 11), an information boundary by Unix user, one message, the fastest clean delivery found.

## The two fixes attempted (branch `improve`, run 6)

Both are factory changes, so both need a fresh run: stage code is only ever written by the seats.

1. **Factory (40): run instructions are tested as written.** Generic mandate changes: the gate builds and starts
   each folder by the commands in its `RUN.md`, copied from the file, and rejects a file that builds or names
   another folder; a builder updates every file that names the earlier folder right after copying it forward.
   Verified by following every stage's `RUN.md` literally on a clean clone.
2. **Research economy (20): the cost seat measures, against a baseline.** One sentence of machine fact in the
   dispatch: a seat's shell may not listen on a port, so anything that listens runs in a container. The
   economist's mandate already asks for a simple-strategy baseline; in run 5 it never ran anything. Verified by
   the economist's own measurements and a baseline figure in the room and in `acceptance/COSTS.md`.

Not attempted, and why: a second model family and a watchdog (no time to rehearse them, and an unrehearsed seat
is how runs stall); a live-accuracy fix for legal name, headcount and funding (the current stage 4 already
searches with each field's statement phrases, and the selection between candidates is the specification's, which
the hidden tests grade). Live accuracy is still measured, on the same twelve companies and on held-out ones,
because the merge rule requires it.

**Held-out set: five companies**, linear.app, ramp.com, deel.com, supabase.com and webflow.com. Their references
were committed in `45ff9e2` (13:50 UTC, 30 Nov) before any run on them. Six were chosen; the sixth, gusto.com, was
dropped before any held-out run started, because the reference model's daily quota ran out and no reference for
it could be committed. The rule: a company's reference is committed before its live run starts, and no
replacement is added once a run has started. (The message of `45ff9e2` says six; it holds five.)

**References checked.** Before any held-out run, each of the 30 held-out reference fields was checked against a
page fetched from the company's own site: 15 confirmed, 4 corrected (Linear's legal name; Supabase's headcount and
funding; Webflow's headcount, which the reference lacked), 11 with no primary source. Corrections are in
`evaluation/live/corrections.json`, sources in `evaluation/live/SOURCES.md`. The twelve earlier companies keep their
references unchanged: a reference is never corrected after its company's run.

**Comparison metric, fixed before any held-out run:** right cells out of the 30 held-out cells (five companies, six
fields), graded by `grade.py` with the corrections applied, one run per company for run 5 and for run 6. The count
over the 19 checked cells alone is reported beside it.

Also changed on the run machine, not a mandate: earlier runs' folders and the second kickoff copy are closed to
the seats (the gap FACTORY.md §3 reports for run 5).

## Outcome of run 6: stopped unfinished, not used

Run 6 was dispatched at 13:31 UTC on 30 Nov and stopped by the operator at 15:46 UTC, 2 h 15 min in, with stage 1
frozen (at 47 min) and stage 2 still open after two gate rejections. Run 5 had frozen stage 2 at 94 min and
delivered all four stages in 3 h 04 min, so run 6 could no longer be at least as good on delivery time, and nothing
from it is in this repository. No human message was sent after its dispatch. Both changes were seen working
before the stop: `stage-2/RUN.md` named its own folder and the gate ran its commands as written, and the economist
ran its own measurements in containers and posted a baseline.

The held-out five were then run once on run 5's stage 4, the one in this repository: 16 of 30 right
(`FACTORY.md` §10). The evidence added on this branch (run table and its record, matched benchmark, misses and root
causes, sealed examiner, held-out five) describes run 5 and changes no stage folder, `room.json`, mandate or dispatch.

## Run 7: one more run, aimed at live accuracy. Not used

**Rules, fixed before its dispatch** (public branch `run7`: references `5046f99`, mandates `96d17cb`, these rules
`e0318b0`, all before the dispatch at 15:50:35 UTC on 30 Nov). Changes were to the mandates only and generic, from
the root causes of the live misses: settle which real subject the given identifier names and use only sources about
it; return a value only when its quoted evidence contains the value, otherwise "not known"; where the
specification leaves the choice open, prefer the most recently dated source; give every requested item a share of
the budget. All four were bounded by "inside the specification's own rules, never against them". Run 7 would
replace run 5 only if four stages passed the isolated harness, there was one dispatch and no other human message,
delivery was within 4 hours, and right fields and precision on six new companies clearly beat run 5's. "Clearly"
was fixed before any run-7 result: at least 15 right of the 26 graded cells and at least 73 % precision.

**What happened.** Same six seats, one message, no operator action.

| | Run 5 (this repository) | Run 7 |
|---|---|---|
| Human messages | 1 | 1 |
| Stages accepted, and passing the kit's checks in isolated mode | 4 | 4 |
| Delivery, first to last seat message | 3 h 04 min | 2 h 54 min |
| Gate rejections | 2 | 2, each followed by an accepted fix |
| Model spend, Band's estimate at list prices | $94.60 | $124.38 |
| `RUN.md` files that name their own folder | 2 of 4 | 4 of 4 |
| Six new companies, 26 graded cells: right / wrong / unknown | 12 / 7 / 7 | 9 / 10 / 7 |
| Precision on those | 63 % (12 of 19) | 47 % (9 of 19) |
| Research units for those six builds | 352 | 456 |
| Sealed examiner, 96 tests | 94 pass | 92 pass |
| Matched benchmark, units per correct field | 7.77 | 12.67 |

Run 7 was faster and its run instructions were right, so run 6's change to the gate works. It did not improve
live accuracy: it lost three right answers, twice returned something that is not a person as the chief executive,
and spent the full share on every build. The live misses are bounded by what the specification counts as support
(`FACTORY.md` §10), and wording in a mandate did not move them. By the rule above run 5 stays, and nothing of run
7 is in this repository except its six saved responses (`evaluation/live/run7/`;
`python3 evaluation/live/grade.py --from run7`) and the references both runs were graded against
(`evaluation/live/HELDOUT2.md`). Its mandates are on the branch `run7`.

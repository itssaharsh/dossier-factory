# Sealed examiner: every result

**Added after the factory run.** The tests and their hashes were committed in `d176d3c` (30 Nov 2026, 15:08 UTC)
before any of them had been run against anything (`SEALED.md`). They were then run on the frozen stage folders
of this repository, each stage's service in a container next to the kickoff package's mock web with its sample
corpus. No test file changed after the seal: `sha256sum -c SHA256SUMS` passes on the commit that was tested
(`logs/run-2/commit`).

| Stage | Tests | Pass | Fail | Error | Skipped |
|---|---|---|---|---|---|
| 1 | 28 | 28 | 0 | 0 | 0 |
| 2 | 20 | 20 | 0 | 0 | 0 |
| 3 | 24 | 22 | 2 | 0 | 0 |
| 4 | 24 | 24 | 0 | 0 | 0 |
| **All** | **96** | **94** | **2** | **0** | **0** |

Full output: `logs/run-2/stage-1.txt` … `stage-4.txt`.

## The two failures, both in stage 3

| Test | What it found | Whose defect |
|---|---|---|
| `test_20_as_of_returns_the_dossier_as_it_stood` | For a snapshot at the time of the latest build, `GET /dossiers/{domain}?as_of=` returns a field's `true_from` as null where the plain `GET` returns `2026-03-14`. The value was selected by the first build from a page with no date; the page was redated before the second build and the value stayed the same. Seen on two fields of the sample corpus | **Two readings of the specification; not settled here.** The test reads "a selected value's `true_from` is that of its selected candidate" and expects the snapshot to equal the plain response. The service does what the analyst ruled during the run (`stage-3/acceptance/RULINGS.md`, RUL3-9): in an `as_of` response the field's two times come from the field's history, and a build that keeps the same value adds no history entry. The ruling rests on the specification's Upgrades paragraph: "an `as_of` response takes each field's `learned_at` and `true_from` from that history". The examiner did not weigh that sentence. `FACTORY.md` §10 already lists this behaviour as a known limit ("Past-date answers"). The organisers' tests decide which reading is right |
| `test_18_feed_matches_history_and_numbering` | The feed holds one entry the test did not expect: a `change` from null to "Cork" for a field that was unknown after the first build | **The test.** It expects a feed entry only between two history entries. The specification says a field that is unknown after the first build "gets its first entry when it first gets a value, and that entry is a `change`"; the service does that |

`logs/run-2/stage-3-diagnostic.txt` is those two tests run once more with the full difference printed (the same
files, started with `unittest.TestCase.maxDiff = None`); it is how the two rows above were read.

## The first pass, discarded for an operator mistake

The first pass (`logs/run-1-operator-error/`) is published because every result is. The operator's script built the
optional company list from every file name in the sample corpus folder, which includes two files that are not
companies (`key.json`, `traits.json`). The service correctly answered `422` to those two names, and the tests'
shared set-up stopped there: 5 failures and 4 set-up errors, each carrying
`"domain is not a valid host name"`. The list was corrected to the twelve company names and the same sealed files
were run again; that second pass is the result above.

## What these tests do not cover

The examiner's own list: imports from an earlier stage's export, restarts, browser screens, the full evidence
grammar, and origin chains. A pass here is not a pass on the organisers' full suite.

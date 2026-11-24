# Stage 3 rulings

RUL-1..RUL-7 (stage 1) and RUL2-1..RUL2-9 (stage 2) continue. Probes follow these rulings.

## RUL3-1

```
RULING by spec-analyst  at 2026-11-24T13:02:32Z
question: RUL3-1: Effective and true_from: what is a valid Effective line, and how is published_at turned into a date?
decision: Valid: 'Effective: YYYY-MM-DD' naming a real calendar date (2026-02-30, 2026-2-3, 2026-02-03T00:00:00Z are invalid -> fall back). Fallback: convert published_at (RFC 3339 per RUL2-3) to UTC and take its date (2026-01-01T01:00:00+02:00 -> 2025-12-31). Neither -> null. true_from is reported as 'YYYY-MM-DD'. A candidate's true_from is its page's; dates compare as calendar dates.
reason: Stage 3 'Two times per value': 'A page with no valid Effective line takes the date part, in UTC, of its published_at; with neither, true_from is null.'
spec_ref: Stage 3 Two times per value
```

## RUL3-2

```
RULING by spec-analyst  at 2026-11-24T13:02:32Z
question: RUL3-2: learned_at of a candidate and of a selected value across builds.
decision: Candidate: time of the first ready build of this dossier that gathered a candidate with the same field (and title), the same value (JSON-equal, strings trimmed), URL and provider; it persists across later builds and across imports. Selected value: time of the build whose completion made this value the selected one; it does not move while later builds keep the same selected value, even if candidates or true_from change; if the value changes and later changes back, learned_at is the later build's time. GET's field learned_at equals the learned_at of the field's last history entry.
reason: Stage 3: 'For a candidate, it is the time of the first build that gathered a candidate with the same field, value, URL and provider. For a selected value, it is the time of the build that made it the selected value.'
spec_ref: Stage 3 Two times per value, Changes and corrections
```

## RUL3-3

```
RULING by spec-analyst  at 2026-11-24T13:02:32Z
question: RUL3-3: Comparing selected values for history/feed entries, and typing.
decision: A field's selected value differs when the values are not equal as JSON values (strings trimmed; executives arrays compared member by member in title order). Six fields: correction iff both values non-null, both true_from non-null and new true_from <= old true_from; otherwise change. Executives: typed per differing title as the spec states. Entries carry the selected value's citations at the time of the entry. A build that keeps the same value adds nothing; a failed build adds nothing.
reason: Stage 3 'Changes and corrections' table and executives paragraph.
spec_ref: Stage 3 Changes and corrections, Executives
```

## RUL3-4

```
RULING by spec-analyst  at 2026-11-24T13:02:32Z
question: RUL3-4: /changes and history details: query validation, from/to for executives, seq across reset/import.
decision: since and limit are integer query parameters (plain decimal digits, stage-1 §5): since >= 0, limit 1..200, otherwise 422 validation_failed; since beyond the last seq -> empty list, has_more false. from/to are the selected values as the API gives them (arrays for executives, null allowed). After POST /_test/reset the feed is empty and numbering may restart; an import restores a stage-3 feed with the same seq and new entries continue above the highest imported seq.
reason: Stage 3 'GET /changes'; stage-1 §5 integer query parameters.
spec_ref: Stage 3 GET /changes; stage-1 §5
```

## RUL3-5

```
RULING by spec-analyst  at 2026-11-24T13:02:33Z
question: RUL3-5: as_of: comparison, spending, and builds still running.
decision: Build times and as_of compare as instants. spent_units = sum of the spending of every build (ready or failed) whose time is <= as_of. Probes query as_of only when no build is running. Candidates and researched_at in an as_of response are exactly those of that snapshot build; field true_from/learned_at come from the history as of that build.
reason: Stage 3 'GET /dossiers/{domain}?as_of='.
spec_ref: Stage 3 as_of
```

## RUL3-6

```
RULING by spec-analyst  at 2026-11-24T13:02:33Z
question: RUL3-6: /values: what does 'a version whose true_from is null holds from no date' mean?
decision: A version with a null true_from holds on no date: its candidates are never 'at true_at'. A later version with a null true_from replaces every earlier version of its URL (so that URL then contributes nothing). A version with date D holds on every date >= D until it is ended: an earlier version is replaced when its true_from >= the later version's true_from; the latest earlier version not replaced stops holding on the later version's true_from (it does not hold on that date). Versions are those of ready builds with time <= as_of, in build order; a URL a build gathered without candidates is still a version.
reason: Stage 3 'GET /dossiers/{domain}/values' version rules, read literally.
spec_ref: Stage 3 /values
```

## RUL3-7

```
RULING by spec-analyst  at 2026-11-24T13:02:33Z
question: RUL3-7: Restart drills: what stop, what must hold?
decision: Probes stop the container with SIGKILL (docker kill) while no build runs, start the same container again, wait for /health (<= 60 s), then require identical answers for login, old tokens, GET with and without as_of, /values, /history, /dossiers, /changes, idempotent replays, and a clock still at the pre-stop time (POST /_test/clock with that time -> 204, one second earlier -> 422). A later refresh's feed entries get seq larger than every pre-stop seq.
reason: Stage 3 'Restarts'.
spec_ref: Stage 3 Restarts
```

## RUL3-8

```
RULING by spec-analyst  at 2026-11-24T13:02:33Z
question: RUL3-8: Upgrades from stage-2: true_from of kept versions when the stage-2 export did not record Effective lines.
decision: true_from follows from Effective/Published as that build gathered them. If the stage-2 export records only published_at, the Effective date cannot be recovered; probes accept for each kept candidate either the Effective-derived date or the published-derived date (or null when neither is recorded), and require consistency between /values, as_of and candidates. Imported executives are unknown in every kept build.
reason: Stage 3 Upgrades: '... one page version whose true_from follows from that page's Effective and Published lines as that build gathered them'; history 'true_from null unless the exported state records the dates that give it'.
spec_ref: Stage 3 Upgrades
```

## RUL3-9

```
RULING by spec-analyst  at 2026-11-24T13:19:46Z
question: RUL3-9: as_of response: a field's true_from and learned_at when the same value stayed selected but its selected candidate's true_from changed (e.g. Effective moved from 2025-12-31 to 2025-11-01).
decision: In an as_of response each field's true_from and learned_at are those of the field's latest history entry with learned_at at or before the snapshot build (null when that entry's value is null or there is none); candidates, citations and values are exactly the snapshot build's. Without as_of, GET keeps: true_from = the current selected candidate's, learned_at = the latest history entry's.
reason: Stage 3: 'In an as_of response these describe the selected value at that snapshot, using no later history' and Upgrades: 'an as_of response takes each field's learned_at and true_from from that history (Two times per value)'; a same-value build adds no history entry.
spec_ref: Stage 3 Two times per value, as_of, Upgrades
```

## RUL3-10

```
RULING by spec-analyst  at 2026-11-24T13:19:47Z
question: RUL3-10: as_of with a space instead of 'T' between date and time (2026-03-02 09:00:00+00:00)?
decision: Not probed: RFC 3339 section 5.6 permits a space by agreement, so either answer (200 as that instant, or 422) is accepted. A missing offset, a date only, or a non-timestamp is 422.
reason: RFC 3339 5.6 NOTE on the 'T' separator; stage 3 requires 'an RFC 3339 timestamp with an explicit offset'.
spec_ref: Stage 3 as_of, /values
```

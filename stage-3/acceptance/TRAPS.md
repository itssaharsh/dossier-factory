# Stage 3 trap list

Stage-1 traps T1–T59 and stage-2 traps S1–S41 still apply. Each trap names its probe.

| # | Trap | Probe |
|---|---|---|
| H1 | true_from from published_at in local offset instead of UTC (`2026-01-01T01:00:00+02:00` -> 2025-12-31). | P3_TRUE_FROM |
| H2 | Invalid Effective (`2026-02-30`) accepted, or valid Effective ignored in favour of Published. | P3_TRUE_FROM |
| H3 | Candidate learned_at reset on every refresh (should keep the first build's time), or keyed without provider/URL. | P3_CAND_TIMES |
| H4 | Field learned_at moved by a refresh that keeps the same value. | P3_FIELD_TIMES |
| H5 | History entry added when only candidates/citations/true_from changed. | P3_HISTORY |
| H6 | `initial` entries emitted to the feed, or initial given to a field first valued by a later build (must be `change`). | P3_HISTORY, P3_FEED |
| H7 | correction/change typing: equal true_from is a correction; null true_from on either side is a change; a value disappearing is a change. | P3_HISTORY |
| H8 | Executives typed as a whole instead of per title (one title corrected + one title added = change). | P3_HISTORY_EXEC |
| H9 | Executives field true_from = earliest member's, or not null when a member's is null. | P3_EXEC |
| H10 | Executives candidates from research claims; `CEO` phrase counted for `cfo`. | P3_EXEC |
| H11 | Feed seq per dossier instead of global; one build's entries not in field order; feed duplicates under concurrent refreshes. | P3_FEED, P3_CONC_FEED |
| H12 | `since`/`limit` parsed loosely (`+1`, `1.0`), has_more off by one. | P3_FEED_PAGING |
| H13 | as_of chosen by true_from instead of build time; string-compared timestamps; ties returning the first instead of the last build. | P3_AS_OF, P3_AS_OF_TIES |
| H14 | as_of spent_units = current total instead of builds up to as_of; failed builds' spending omitted. | P3_AS_OF |
| H15 | as_of field true_from/learned_at taken from current history (leaking later entries). | P3_AS_OF |
| H16 | /values: a newer version with an earlier true_from not replacing later-dated versions; earlier version not ended at the newer true_from (off by one day); null true_from versions treated as always holding. | P3_VALUES |
| H17 | /values ignoring pages that a build gathered without candidates (they still end earlier versions). | P3_VALUES |
| H18 | Restart loses in-memory state (tokens, idempotency store, feed counter, clock, builds for as_of). | P3_RESTART |
| H19 | Feed seq restarting at 1 after restart or import. | P3_RESTART, P3_EXPORT_ROUNDTRIP |
| H20 | Clock after restart following system time. | P3_RESTART |
| H21 | Stage-1/2 import: feed entries invented for imported values; executives guessed; as_of before researched_at answering instead of 404. | P3_UPGRADE_S1, P3_UPGRADE_S2 |
| H22 | Stage-2 import flattening builds into one (as_of at an older stage-2 build time returns newest fields). | P3_UPGRADE_S2 |
| H23 | Stage-3 export dropping builds/versions/history (as_of or /values differ after round trip). | P3_EXPORT_ROUNDTRIP |

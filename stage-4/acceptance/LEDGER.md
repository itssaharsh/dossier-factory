# Stage 3 requirement ledger

Source: stage-3 specification (Dossier — Stage 3: change over time). Stage-1 (R1.x, frozen
43177be) and stage-2 (R2.x, frozen f4d6775) requirements continue except where a row marked
**CHANGES** replaces them. Rulings RUL-1..7 and RUL2-1..9 continue; stage-3 rulings are RUL3-n
(`RULINGS.md`). One command: `stage-3/acceptance/run_probes.sh`.

## Changes to earlier stages

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R3.1 | Executives | **CHANGES R1.5/R2.16**: every response listing a dossier's fields holds a seventh field `executives`, after the six. | P3_SHAPE (every build), carried-over probes |
| R3.2 | Restarts | **CHANGES stage-1 §2 Disk / §10**: state survives an abrupt container stop and restart. | P3_RESTART |
| R3.3 | Executives | Research runs still ask for the six fields only (output_schema properties ⊆ six). | P_RESEARCH_REQ (every build) |
| R3.4 | Executives | UI testids name only the six fields; `/contested` empty-state ignores executives. | U_* (carried over), U3_CONTESTED_EXEC |

## Two times per value

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R3.5 | true_from | Page `Effective: YYYY-MM-DD` gives true_from; invalid/missing Effective -> UTC date of published_at; neither -> null. | P3_TRUE_FROM (corpus probe-iota: valid, invalid, offset-crossing midnight) |
| R3.6 | true_from | Candidates carry `true_from` of their page; selected value's true_from = selected candidate's. | P3_TRUE_FROM, P3_CAND_TIMES |
| R3.7 | learned_at | Candidate learned_at = time of the first build that gathered (field[,title], value, URL, provider). | P3_CAND_TIMES (refresh at later clock keeps earlier learned_at; new page -> new time) |
| R3.8 | learned_at | Selected value's learned_at = time of the build that made it selected (unchanged while it stays selected). | P3_FIELD_TIMES |
| R3.9 | times | retrieved_at stays the time of the build that gathered the candidate in the current set. | P3_CAND_TIMES |
| R3.10 | times | Each field of GET carries true_from and learned_at; both null when unknown. | P3_SHAPE |
| R3.11 | times | In an as_of response they come from the history as of that snapshot (RUL3-9), no later history. | P3_AS_OF (history_times) |
| R3.12 | selection | Selection rule unchanged. | carried-over P2 checks |

## Executives

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R3.13 | value | Array of `{title, name}` for each title (cfo, coo, cto order) with a selected person; null + unknown when none. | P3_EXEC |
| R3.14 | App. A | Each title is an App. A field with the ceo format/normalisation and its own phrases (cfo: chief financial officer, CFO; coo: chief operating officer, COO; cto: chief technology officer, CTO). | P3_EXEC (oracle) |
| R3.15 | candidates | Candidate carries `title` and `value` (name); research claims never executives candidates. | P3_EXEC |
| R3.16 | selection | Selection rule per title; `selected` true on each title's top candidate. | P3_EXEC |
| R3.17 | order | candidates by title (cfo, coo, cto) then rank order. | P3_EXEC |
| R3.18 | citations | For each member in order: every candidate with that title+name, rank order. | P3_EXEC |
| R3.19 | status | unknown when null; contested when some title has 2+ names; else known. | P3_EXEC |
| R3.20 | times | member true_from = title's selected candidate's; field true_from = latest member true_from, null if any null; candidate learned_at keyed by title, name, URL, provider. | P3_EXEC, P3_CAND_TIMES |
| R3.21 | /values | Executives chosen per title from candidates at true_at. | P3_VALUES |
| R3.22 | history | Executives entry typed by title: correction iff every differing title has members in both values with non-null true_from and new <= old; else change. | P3_HISTORY_EXEC |

## Changes, corrections, history, feed

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R3.23 | history | First ready build: one `initial` entry per field with a value; no feed entry. | P3_HISTORY |
| R3.24 | history | Field unknown after the first build gets a `change` when it first gets a value. | P3_HISTORY |
| R3.25 | history | Ready build: each field whose selected value differs gets one history + one feed entry. | P3_HISTORY, P3_FEED |
| R3.26 | typing | correction iff both non-null and new true_from <= old true_from (both non-null); else change (appear, disappear, null true_from). | P3_HISTORY (epoch scenarios: change, correction, disappear, null true_from) |
| R3.27 | history | Same selected value adds nothing even if candidates/citations/true_from differ; failed build adds nothing. | P3_HISTORY |
| R3.28 | history | GET /history: all seven fields, entries oldest first; value/true_from/learned_at/citations of the recorded selected value; null value -> null true_from + []. 404 unknown dossier. | P3_HISTORY |
| R3.29 | feed | GET /changes: every change/correction entry of every dossier, `seq` positive unique increasing; one build's entries in field order then executives. | P3_FEED |
| R3.30 | feed | Entry keys seq, domain, field, type, from, to, true_from (new value's), learned_at (build time). | P3_FEED |
| R3.31 | feed | since default 0, integer >= 0, entries seq > since ascending; limit default 50, 1..200; has_more. Invalid -> 422. | P3_FEED_PAGING |
| R3.32 | feed | Concurrent refreshes of one dossier run one build and add each entry once; no change twice, none missing. | P3_CONC_FEED |

## as_of and values

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R3.33 | as_of | GET ?as_of= returns fields, candidates, researched_at of the latest ready build with time <= as_of (by build time, never true_from); state ready; spent_units = total of builds with time <= as_of. | P3_AS_OF |
| R3.34 | as_of | Same-time ready builds: the last in build order; equivalent offsets are the same instant. | P3_AS_OF_TIES |
| R3.35 | as_of | Not RFC 3339 with offset -> 422; none <= as_of -> 404; no dossier -> 404. | P3_AS_OF_ERRORS |
| R3.36 | values | /values?true_at=&as_of= (as_of default now): per field value held on true_at by evidence known at as_of; page-version replacement/ending rules; selection rule; true_from of chosen; citations of candidates at true_at with chosen value. | P3_VALUES |
| R3.37 | values | Null-true_from versions hold on no date and replace every earlier version of their URL (RUL3-6). | P3_VALUES (probe-kappa) |
| R3.38 | values | A gathered version with no candidates still replaces/ends earlier versions. | P3_VALUES |
| R3.39 | values | Errors: true_at missing/not YYYY-MM-DD, as_of bad -> 422; no dossier or no ready build <= as_of -> 404. | P3_VALUES_ERRORS |
| R3.40 | values | Response keys domain, true_at, as_of, fields{value,true_from,citations} for all seven fields. | P3_VALUES |

## Upgrades

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R3.41 | upgrade | Accept stage-1 and stage-2 exports of this team's frozen services. | P3_UPGRADE_S1, P3_UPGRADE_S2 |
| R3.42 | upgrade | Each imported field with a value: one `initial` entry, learned_at = researched_at, true_from null unless recorded. Feed empty. | P3_UPGRADE_S1, P3_UPGRADE_S2 |
| R3.43 | upgrade | First build after import compares with imported values (change/correction entries). | P3_UPGRADE_S1 |
| R3.44 | upgrade | Tokens, dossiers, idempotent responses survive. | P3_UPGRADE_S1, P3_UPGRADE_S2 |
| R3.45 | upgrade | Stage-1 import = one ready build at researched_at; candidates learned_at = retrieved_at; as_of before -> 404; null researched_at -> 404 until a build. | P3_UPGRADE_S1 |
| R3.46 | upgrade | Stage-2 import keeps builds (time, outcome, spending), candidates, page versions; as_of/values/learned_at as if made here; history still initial-only. | P3_UPGRADE_S2 |
| R3.47 | upgrade | Imported executives unknown, no history; first ready build with a value adds change (or initial on first ready build). | P3_UPGRADE_S1, P3_UPGRADE_S2 |
| R3.48 | upgrade | Stage-3 export -> stage-3 import: history, feed, builds, as_of, values unchanged. | P3_EXPORT_ROUNDTRIP |

## Concurrency and restarts

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R3.49 | concurrency | Concurrent refreshes and reads serializable; feed complete and duplicate-free. | P3_CONC_FEED, P_MODEL_RANDOM |
| R3.50 | restarts | After kill -9 + start (no build running): logins and tokens valid; GET with/without as_of, values, history, list identical. | P3_RESTART |
| R3.51 | restarts | Feed same entries/seq; new entries after restart have larger seq. | P3_RESTART |
| R3.52 | restarts | Completed idempotent request replays as §7. | P3_RESTART |
| R3.53 | restarts | Clock reads the pre-stop time until reset/clock moves it. | P3_RESTART |
| R3.54 | restarts | Health within 60 s after restart. | P3_RESTART |

## Coverage

54 stage-3 requirements, all probed. Earlier ledgers continue (stage 1: 145 probed; stage 2: 65 probed).

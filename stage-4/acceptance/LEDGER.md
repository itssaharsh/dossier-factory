# Stage 4 requirement ledger

Source: stage-4 specification (Dossier — Stage 4: independent sources, batches and provider
failure). Stage-1 (R1.x, 43177be), stage-2 (R2.x, f4d6775) and stage-3 (R3.x, f9f0e7e)
requirements continue except rows marked **CHANGES**. Rulings RUL-*, RUL2-*, RUL3-* continue;
stage-4 rulings are RUL4-n (`RULINGS.md`). One command: `stage-4/acceptance/run_probes.sh`.

## Changes to earlier stages

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R4.1 | Investors | **CHANGES R3.1**: every fields map holds an eighth field `investors` after `executives`; feed entries of one build end with `investors`. | P4_SHAPE (every build), P4_INVESTORS |
| R4.2 | Own pages | **CHANGES R2.9/RUL2-2**: kind `own` only when the page's registrant is the company's domain; any other page stating `Kind: own` (or defaulting to own) reports `aggregator`. | P4_LINEAGE (lookalike, own-kind on foreign registrant) |
| R4.3 | Budget | **CHANGES R1.4**: spending never exceeds any budget (80 per build, batch budget_units). | P4_BATCH_BUDGET, P_BUDGET |
| R4.4 | Idempotency | **CHANGES §7**: three idempotent write paths incl. POST /batches. | P4_BATCH_IDEM |
| R4.5 | §8 | **CHANGES**: POST /batches is a request that makes provider calls; all others still make none. | P4_BATCH, P_NO_CALLS |

## Lineage and origins

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R4.6 | Lineage | Registrant / Canonical / First-Published-By header lines; domains and Canonical host normalised (§4). | P4_LINEAGE |
| R4.7 | Lineage | No valid Registrant -> registrant = page URL host normalised. | P4_LINEAGE |
| R4.8 | Own | Lookalike = states Kind: own and registrant != own URL host (normalised). | P4_LINEAGE |
| R4.9 | Origins | Origin = First-Published-By; else origin of the Canonical original (when Canonical != own URL); else company domain for a lookalike; else registrant. | P4_ORIGINS |
| R4.10 | Origins | The build obtains each original rule 2 needs from a provider. | P4_ORIGINS (original non-searchable; must be served in the log) |
| R4.11 | Origins | At most three Canonical hops in a row; a fourth hop, or an original no provider serves, uses that URL's host as origin. | P4_ORIGINS (3-hop and 4-hop chains, dangling canonical) |
| R4.12 | Origins | Candidates carry `origin`. | P4_ORIGINS |
| R4.13 | Origins | Field `origins` = sorted distinct origins of candidates with the selected value; [] when unknown. | P4_CORROBORATION |
| R4.14 | Origins | `corroborated` = 2+ origins. | P4_CORROBORATION |
| R4.15 | Origins | `corroborated_since` = time of the earliest ready build after which the selected value had 2+ standing origins (since it became selected); null otherwise; new selected value starts with none. | P4_CORR_SINCE (epochs) |
| R4.16 | Origins | Imported candidates without an origin take their URL host; imported candidates count as gathered at the imported researched_at (stage-3 builds: at each build's time). | P4_UPGRADE_S1/S2/S3 |
| R4.17 | Origins | executives/investors: origins/corroborated/corroborated_since follow members (every member needs 2+ origins). | P4_CORROBORATION, P4_INVESTORS |

## Investors

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R4.18 | App. A | Phrases investor, investors, led by, backed by, participated; name + phrases removed; runs of 2+ capitalised words ending Ventures/Capital/Partners/Fund/Investments/Holdings/Equity; with an amount, the run directly after `led by `/`backed by ` is a name. | P4_INVESTORS (oracle), oracle selftest |
| R4.19 | App. A | Rules 1–4 of A.2 apply; an excerpt supports each investor name it contains. | P4_INVESTORS |
| R4.20 | Investors | Candidate value = one investor name; research claims never candidates. | P4_INVESTORS |
| R4.21 | Investors | Member = a candidate with kind own/filing, or 2+ distinct origins for that name. | P4_INVESTORS |
| R4.22 | Investors | Value = members sorted by code point, null when none; known iff a member. | P4_INVESTORS |
| R4.23 | Investors | selected true on every member candidate; candidates in stage-2 rank order; citations per member in value order, rank order. | P4_INVESTORS |
| R4.24 | Investors | Member true_from = earliest non-null among its candidates; field true_from = latest member's, null if any null. | P4_INVESTORS |
| R4.25 | Investors | /values decides membership from candidates at true_at. | P4_INVESTORS_VALUES |
| R4.26 | Investors | History/feed typed by name (correction iff every name in exactly one value is a correction). | P4_INVESTORS_HISTORY |
| R4.27 | Investors | UI: no stage-2 testids; /contested ignores it. | U_* carried over |

## Batches

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R4.28 | POST /batches | 202 {batch_id, state running, budget_units, spent_units, dossiers[{domain,state}]} in given order, normalised. | P4_BATCH |
| R4.29 | Validation | domains missing/empty/>50, invalid entry, duplicate after normalisation; budget_units missing/non-integer (any JSON type)/<1/>100000 -> 422. 50 and 1/100000 ok. | P4_BATCH_422 |
| R4.30 | Idempotency | Key required; replay 200 same body; different body 409; scoped per user. | P4_BATCH_IDEM |
| R4.31 | Ownership | Another user's batch -> 404; unknown -> 404. | P4_BATCH |
| R4.32 | Batch | New domain gets a dossier and its first build; existing dossier not researched, costs 0. | P4_BATCH |
| R4.33 | Budget | spent_units = cost of the batch's builds' calls; never > budget_units; each build <= 80; build cost also in dossier spent_units. | P4_BATCH_BUDGET |
| R4.34 | Budget | Over budget: no more calls; remaining builds complete with what they have; fields known exactly when that supports. | P4_BATCH_BUDGET |
| R4.35 | GET /batches/{id} | Same shape; running while any build runs, then done. | P4_BATCH |

## Provider failure

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R4.36 | Failure | 5xx/429 answers: build continues, may retry via same or other provider. | P4_FAILURE_MATRIX |
| R4.37 | Failure | Every call to one or more providers fails while nimble answers -> ready with fields the reachable evidence supports. | P4_FAILURE_MATRIX (tavily 500, tavily 429) |
| R4.38 | Failure | Every research run fails, search/extract answered -> ready with fields search/extract evidence supports. | P4_FAILURE_MATRIX (research 500/429) |
| R4.39 | Failure | Every call to every provider fails -> failed within §8 bound. | P4_FAILURE_MATRIX |
| R4.40 | Failure | Refused calls cost nothing. | P4_FAILURE_MATRIX (spent == log cost) |

## Restarts with running builds

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R4.41 | Restart | Stage-3 restart requirements hold for batches. | P4_RESTART |
| R4.42 | Restart | A build running at the stop ends ready/failed within 10 s of first /health 200 (calls <= 1 s). Failed leaves fields. | P4_RESTART |
| R4.43 | Restart | One build across restart: <= 80 units; batch total <= budget_units. | P4_RESTART (mock log costs) |
| R4.44 | Restart | Every billed unit counted in dossier and batch spent_units (in-flight unbilled may count). | P4_RESTART |
| R4.45 | Restart | Refresh after restart starts a new build. | P4_RESTART |

## Upgrades

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R4.46 | Upgrade | Accept stage-1/2/3 exports (frozen 43177be / f4d6775 / f9f0e7e); preserve dossiers, candidates, history, feed, idempotent responses. | P4_UPGRADE_S1, P4_UPGRADE_S2, P4_UPGRADE_S3 |
| R4.47 | Upgrade | Stage-3 export keeps builds: as_of and /values answer as stage 3 did, with the new keys. | P4_UPGRADE_S3 |
| R4.48 | Upgrade | Imported investors unknown in state and kept builds, no history; first ready build with a value adds change (initial on first ready build). | P4_UPGRADE_S1..S3 |
| R4.49 | Upgrade | Imported citations remain citations served to this service. | P4_UPGRADE_S3 |

## Coverage

49 stage-4 requirements, all probed. Earlier ledgers continue.

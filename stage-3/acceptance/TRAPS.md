# Stage 2 trap list

Stage-1 traps T1–T59 (`stage-1/acceptance/TRAPS.md`) still apply, except T6 which stage 2
inverts (rendered text is now the evidence). Each trap names the probe that catches it.

## Evidence and candidates

| # | Trap | Probe |
|---|---|---|
| S1 | Keeping stage-1 static text as evidence: `Quillmate has its head office in Brno` (static) vs `Manchester` (rendered). Static-only sentences must not be candidates. | P2_EVIDENCE_TEXT, P2_CAND_VALID |
| S2 | Rendering nothing (cheap) and so missing values that only the rendered text shows (`Probe Alpha has raised $99M in total.`). | P2_CAND_COMPLETE (probe-alpha numbers page) |
| S3 | Rendering everything and breaking the 80-unit cap (3/URL). | P2_BUDGET |
| S4 | Deduplicating candidates by value instead of by (page, value): two pages stating the same value are two candidates. | P2_CAND_COMPLETE |
| S5 | Two candidates for one page (two sentences, same value). | P2_CAND_UNIQUE |
| S6 | Dropping the page a non-supporting research claim cites (it is evidence now; its other sentences give candidates). | P2_RESEARCH_PAGE (probe-eta registry page: founded 1987 becomes a candidate) |
| S7 | Adding the non-supporting research claim itself as a candidate (Paul Grant, $9M). | P2_RESEARCH_PAGE |
| S8 | Excerpt copied from a search snippet that was cut mid-sentence (RUL-1). | P2_CAND_VALID |

## Kind, publication time, ranking

| # | Trap | Probe |
|---|---|---|
| S9 | Kind taken from corpus intuition instead of the header; missing Kind defaulting to `own` for every page or by substring of the host (`blog.<domain>` and `<domain>.evil.test` are aggregator; `www.<domain>` is own). | P2_KIND |
| S10 | `Kind: Own` / `Kind: registry` treated as valid kinds. | P2_KIND |
| S11 | Date-only `Published: 2026-02-20` taken as a publication time. | P2_PUBLISHED |
| S12 | Recency compared as strings (`+01:00` vs `Z`) instead of instants. | P2_RANK (offset tie page pair) |
| S13 | `own` ranked above `filing` (they are equal), or news above filing. | P2_RANK |
| S14 | Candidates without a publication time ranked above dated ones of the same authority. | P2_RANK |
| S15 | URL ties broken by locale collation instead of code point (`https://B...` < `https://a...`). | P2_RANK |
| S16 | Integer values compared as strings (`900` vs `1000`). | P2_RANK (same-page two funding amounts) |
| S17 | Citations listing only the selected candidate instead of every candidate with that value, or not in rank order. | P2_CITATIONS |
| S18 | `contested` decided on formatted strings or untrimmed strings. | P2_STATUS |
| S19 | Candidates replaced while a refresh is building or by a failed build. | P2_DURING_REFRESH |
| S20 | `retrieved_at` set to completion time, or not updated by the next build. | P2_RETRIEVED_AT |

## Rate limits and providers

| # | Trap | Probe |
|---|---|---|
| S21 | Treating 429 as a failure (build `failed` or fields lost). | P2_429_THROTTLE, P2_429_WEATHER |
| S22 | Retrying a 429 sooner than 1 s (gets 429 again, may loop). | P2_429_THROTTLE (finishes; log shows waits) |
| S23 | Counting 429 waiting time against the 10 s build bound or giving up. | P2_429_THROTTLE |
| S24 | Opening more than 4 browser sessions or leaking sessions (5th open 429 forever). | P2_BUDGET (via cost), advisory |

## Browser

| # | Trap | Probe |
|---|---|---|
| S25 | `/dossiers/{domain}` returning HTML to API clients or JSON to browsers. | P2_ACCEPT |
| S26 | Horizontal scroll at 375 px from long URLs, excerpts or domain names. | U_OVERFLOW (long-domain dossier) |
| S27 | Testids present but in wrong order (fields not in §4 order; list not by domain; contested not by domain then field). | U_DOSSIER, U_LIST, U_CONTESTED |
| S28 | `data-value` formatted (`$12M`, `12,000,000`) instead of API text. | U_DOSSIER, U_EVIDENCE |
| S29 | `dossier-researched-at` rendered as empty element when null; `field-value-*` present for unknown fields; `auth-error` present but empty. | U_DOSSIER, U_AUTH |
| S30 | Polling slower than every 2 s, or stopping before ready/failed, or never showing the new fields. | U_POLL |
| S31 | Out-of-order responses: an older reload response overwriting a newer one. | U_LATEST_READ |
| S32 | Lost response shown as an error, or retry sent with a new Idempotency-Key (second build). | U_UNCERTAIN |
| S33 | Research of an existing domain (created by another client after the list loaded) showing an error or starting a build. | U_RESEARCH |
| S34 | Navigating before the write succeeded (stale dossier shown after research). | U_RESEARCH |
| S35 | Signed-in and signed-out controls both visible; `[hidden]` overridden by CSS. | U_AUTH (uiaudit hidden-rendered) |
| S36 | States not distinct: known/unknown/contested/building/failed look the same. | U_STATES_DISTINCT |
| S37 | External fonts/CDN scripts (no egress at runtime). | U_NO_EXTERNAL |

## Upgrade

| # | Trap | Probe |
|---|---|---|
| S38 | Stage-1 export rejected (format_version/track checks too strict, missing candidate keys). | P2_MIGRATE |
| S39 | Imported dossiers re-researched or given candidates from new provider calls. | P2_MIGRATE (no provider calls during import/read) |
| S40 | Imported candidates invented from citations only when the export holds more served text, or kind guessed instead of null. | P2_MIGRATE |
| S41 | Stage-1 tokens or idempotent responses lost on upgrade; lost-response retry after import starting a new build. | P2_MIGRATE, U_UPGRADE |

# Stage 2 requirement ledger

Source: stage-2 specification (Dossier — Stage 2: competing sources and the dossier screens).
Stage-1 requirements R1.1–R1.149 (`stage-1/acceptance/LEDGER.md`, frozen at
43177bee1a42b1c20ee1653bc5951ebb08d0446d) continue to apply except where a row below marked
**CHANGES** replaces them. Rulings RUL-1..RUL-7 continue; stage-2 rulings are RUL2-n in
`RULINGS.md`. Probes: `stage-2/acceptance/run_probes.sh` (API) and the `ui` group (Playwright).

## Changes to stage-1 behaviour

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R2.1 | Page text | **CHANGES R1.148/R1.3**: a page's text is the text a browser shows once loaded (corpus `text`, served by a rendered nimble extract); evidence is read from it and every excerpt must appear in it. Static-only sentences (e.g. `... head office in Brno ...` behind `Current figures: loading.`) are not evidence. | P2_EVIDENCE_TEXT, P2_CAND_VALID |
| R2.2 | Web access | **CHANGES R1.114**: a nimble extract may set `render` (3 units per URL requested). | P2_SPENT (cost from log), P2_RENDER_COST |
| R2.3 | Status | **CHANGES R1.43**: `status` is `known`, `contested` or `unknown`. | P2_STATUS |
| R2.4 | Selection | **CHANGES R1.51**: with several supported values the field holds the value the selection rule picks (not "one of them"), and `citations` are every candidate with that value in rank order. | P2_SELECT, P2_CITATIONS |
| R2.5 | Rate limits | **CHANGES R1.94**: time waiting after a 429 before calling again does not count toward the 10 s bound. | P2_429_THROTTLE |
| R2.6 | Candidates | The evidence also holds the page each research claim cites (read like any other page), even when the claim's citation does not support it (RUL-5 narrows: such a page's sentences are now evidence). | P2_RESEARCH_PAGE |
| R2.7 | §8/§10 | Stage-1 invariants still hold: <= 80 units per build, exactly one successful search whose query is the domain, spent_units = log cost, idempotency, export/import, list. | stage-1 probe set re-run against stage 2 (`-k S1_`) |

## Page kind and publication time

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R2.8 | Kind | `Kind: own|filing|news|aggregator` header gives the page's kind. | P2_KIND |
| R2.9 | Kind | No `Kind` line, or an unlisted value: kind `own` when the URL host normalised as a domain equals the company's domain (`www.` host counts), else `aggregator`. | P2_KIND (probe corpus pages with null kind, own host, www host, subdomain host, foreign host) |
| R2.10 | Published | `Published:` RFC 3339 gives `published_at`; missing or not RFC 3339 -> null. | P2_PUBLISHED |

## Web access, sessions, rate limits

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R2.11 | Web access | Rendered nimble extract via `provider_options={"render": True}`; costs 3/URL incl. URLs with no page. | P2_RENDER_COST (spent_units == log cost) |
| R2.12 | Web access | Kernel/Browserbase optional; Nimble render alone suffices. Their costs (open 0/2, page 1, browse 4; failed open/load and release 0) count in spent_units and the 80 cap. | P2_SPENT, P2_BUDGET |
| R2.13 | Web access | At most 4 sessions per provider; a 5th open is an error/429 until one closes. | untestable as a requirement on the service (mock behaviour); P2_BUDGET covers spend |
| R2.14 | Rate limits | A 429 costs nothing; the same call within 1 s after a 429 gets 429 again; no call gets more than 3 429s in a row. A build retries and still ends `ready` with the same result. | P2_429_THROTTLE, P2_429_WEATHER |
| R2.15 | Rate limits | 429 handling never produces a 5xx or a `failed` build while the provider eventually answers. | P2_429_THROTTLE, GLOBAL no_5xx |

## Candidates

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R2.16 | Candidates | Every field has `candidates` (list). | P2_SHAPE |
| R2.17 | Candidates | One candidate per (field, page, value) for every value a page of the evidence supports (App. A on page text). | P2_CAND_COMPLETE |
| R2.18 | Candidates | No candidate whose excerpt is not served/in page text/supporting (stage-1 citation rules). | P2_CAND_VALID |
| R2.19 | Candidates | Research claim whose citation does not support it is not a candidate; its cited page is still read. | P2_RESEARCH_PAGE |
| R2.20 | Candidates | Candidate keys: value, url, excerpt, provider, kind, published_at, retrieved_at, selected. | P2_SHAPE |
| R2.21 | Candidates | `kind` = page kind; `published_at` = publication time or null; only imported candidates have null kind. | P2_KIND, P2_PUBLISHED, P2_MIGRATE |
| R2.22 | Candidates | `retrieved_at` = time of the build that gathered it (its request time). | P2_RETRIEVED_AT |
| R2.23 | Candidates | Exactly one `selected: true` when candidates exist, the first one. | P2_SELECT |
| R2.24 | Candidates | Candidates are those of the last build that completed `ready`, in rank order; unchanged while a later build runs or after a failed build. | P2_RANK, P2_DURING_REFRESH |
| R2.25 | Candidates | Field with no candidate: `candidates: []`, `unknown`, null, `[]` citations. | P2_STATUS |
| R2.26 | Candidates | Same value = equal JSON values; strings compared after trimming. | P2_STATUS (oracle) |

## Selection rule and status

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R2.27 | Selection | Rank by authority: own = filing > news > aggregator (imported null kind = aggregator). | P2_RANK |
| R2.28 | Selection | Then recency: later `published_at` first; no publication time ranks below all with one (same authority). Instants compared, not strings (RUL2-3). | P2_RANK |
| R2.29 | Selection | Then URL by Unicode code point ascending; same URL: provider order nimble, tavily, kernel, browserbase. | P2_RANK (tie corpus) |
| R2.30 | Selection | Then value: integers numerically, strings by code point after trimming. | P2_RANK (same-page two values) |
| R2.31 | Selection | `value` = selected candidate's value; `citations` = url/excerpt/provider of every candidate with that value, in rank order. | P2_CITATIONS |
| R2.32 | Selection | Same candidates always give the same value (determinism, refresh with unchanged web). | P2_DETERMINISM |
| R2.33 | Status | known = all candidates same value; contested = 2+ values; unknown = none. | P2_STATUS |
| R2.34 | Status | `GET /dossiers` unchanged; listed `legal_name` = selected value. | P2_LIST |

## Screens (browser) — group `ui`, Playwright at 375 and 1280 px

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R2.35 | Screens | `/`, `/dossiers/{domain}`, `/dossiers/{domain}/evidence`, `/contested`, `/signup`, `/login` reachable by URL. | U_ROUTES |
| R2.36 | Screens | `/dossiers/{domain}` returns UI for `Accept: text/html`, JSON otherwise (no Accept, `application/json`, `*/*`). | P2_ACCEPT |
| R2.37 | Screens | Domain in a browser route is normalised (`/dossiers/WWW.X.test.` shows `x.test`). | U_DOSSIER_NORM |
| R2.38 | Screens | Every listed `data-testid` exists in its state. | U_* (each testid) |
| R2.39 | Visual | No horizontal page scroll at 375 and 1280 px on every route and state. | U_OVERFLOW (uiaudit) |
| R2.40 | Visual | Inputs have visible labels; buttons/links have names; focus visible; contrast. | U_A11Y (uiaudit + focus ring + contrast check) |
| R2.41 | Visual | known/unknown/contested/building/failed/loading/success/refused/uncertain states visually distinct. | U_STATES_DISTINCT (computed style differs) |
| R2.42 | Visual | Citation shows excerpt as quoted text and links to its URL. | U_DOSSIER |
| R2.43 | Visual | Self-contained: no external fonts/scripts/styles. | U_NO_EXTERNAL |
| R2.44 | Auth UI | signup-*/login-* inputs and buttons; `auth-error` only when there is an error; `current-user` with display name on every screen when signed in; `logout-button`. | U_AUTH |
| R2.45 | List UI | `research-domain`, `research-submit` sends POST /dossiers; success (202/200) opens `/dossiers/{normalised}`; existing dossier opens and starts no build (incl. created by another client after the list was read). | U_RESEARCH |
| R2.46 | List UI | `research-error` on refusal incl. invalid domain; `research-uncertain` on lost response. | U_RESEARCH_ERROR, U_UNCERTAIN |
| R2.47 | List UI | `dossier-search` filters like `q`; `dossier-list` children by domain asc; `dossier-item-{domain}` with `data-state`, domain + legal name text, link; `empty-dossiers`. | U_LIST |
| R2.48 | Dossier UI | `dossier-domain` exact, `dossier-state` exact, `dossier-spent` data-units, `dossier-researched-at` (absent when null). | U_DOSSIER |
| R2.49 | Dossier UI | `field-{field}` x6 in §4 order with `data-status`; `field-value-{field}` with `data-value` only when not null; `field-contested-{field}` only when contested. | U_DOSSIER |
| R2.50 | Dossier UI | `field-citations-{field}` / `citation-{field}-{n}` in API order with excerpt text, link href = url, `data-provider`. | U_DOSSIER |
| R2.51 | Dossier UI | `dossier-evidence-link`, `dossier-refresh` (POST refresh), `refresh-error`, `refresh-uncertain`, `dossier-reload` (GET, no build), `dossier-not-found`. | U_DOSSIER, U_REFRESH, U_NOT_FOUND |
| R2.52 | Dossier UI | `data-value`: strings unchanged, integers plain digits. | U_DOSSIER |
| R2.53 | Dossier UI | While building, re-read at least every 2 s until ready/failed, then show new fields without manual reload. | U_POLL |
| R2.54 | Evidence UI | `evidence-{field}` x6, `candidate-{field}-{n}` in API order with formatted value + excerpt text and data-value/-provider/-kind/-url/-published-at/-selected; `evidence-empty-{field}`. | U_EVIDENCE |
| R2.55 | Contested UI | `contested-list` ordered by domain then field order; `contested-item-{domain}-{field}` with data-value (selected), text with domain, field and every distinct candidate value, link to evidence; `empty-contested`. | U_CONTESTED |
| R2.56 | Refresh UI | After a successful action the page shows the new state without manual reload; navigation waits for the write. | U_RESEARCH, U_REFRESH |
| R2.57 | Refresh UI | Latest read wins for reloads and building polls, also with out-of-order responses. | U_LATEST_READ |
| R2.58 | Refresh UI | Refresh while another client's build runs -> 202, screen follows the build to its end. | U_REFRESH_COMPETING |
| R2.59 | Refresh UI | Lost research/refresh response (also after commit) -> `*-uncertain` (non-empty), not `*-error`; retry uses the same key and body; success removes both, shows the dossier, at most one build. | U_UNCERTAIN |

## Existing clients after an upgrade

| Id | Section | Requirement | Probe |
|---|---|---|---|
| R2.60 | Upgrade | Stage-2 import accepts a stage-1 export of this team's stage-1 service (frozen 43177be). | P2_MIGRATE |
| R2.61 | Upgrade | Stage-1 tokens remain valid; a browser signed in before export/import remains signed in. | P2_MIGRATE, U_UPGRADE |
| R2.62 | Upgrade | Imported dossiers appear in list and screens with ids, states, researched_at, spent_units preserved. | P2_MIGRATE, U_UPGRADE |
| R2.63 | Upgrade | Each imported field gains one candidate per (page, value) that text served to the last ready stage-1 build supports; excerpt from that text; provider = server of that text; kind/published_at as recorded or null; retrieved_at = researched_at. | P2_MIGRATE |
| R2.64 | Upgrade | Imported value/status/citations follow from candidates by the selection rule and Status. | P2_MIGRATE |
| R2.65 | Upgrade | A research/refresh request whose response was lost before export is retryable after import with same key+body (original response); UI recovers it and shows the dossier. | P2_MIGRATE (API), U_UPGRADE (UI) |
| R2.66 | Upgrade | The next completed build replaces imported candidates. | P2_MIGRATE |

## Coverage

66 stage-2 requirements; 65 probed; 1 untestable as a service requirement (R2.13, provider-side
session cap). Stage-1 ledger continues (145 probed there).

# Stage 1 requirement ledger

Source: stage-1 specification (Dossier — Stage 1: company profiles), plus the task's extra
research policy (marked `TASK`). Each row: id, section, one testable sentence, probe(s).
Probes live in `stage-1/acceptance/probes/` and run with `stage-1/acceptance/run_probes.sh`.
Rulings referenced as RUL-n are in `RULINGS.md`.

Legend: `untestable: ...` = no black-box probe; reason given.

Probe names map to check ids printed by the runner: P_ALPHA..P_ETA = `P_TRAPS.probe-<name>.*`;
P_CITE_SERVED / P_CITE_WHOLE / P_CITE_SUPPORTS / P_KNOWN_EXACT / P_BUDGET / P_SPENT /
P_DOMAIN_QUERY / P_NO_RENDER / P_RESEARCH_REQ are checks run on every build (in P_TRAPS,
P_KNOWN_EXACT, P_REFRESH, P_CONC_BUILDS, ...); P_SIGNUP / P_LOGIN = `P_SIGNUP_LOGIN`;
P_LIMIT / P_OFFSET = `P_QUERY_INT`; P_IDEM_* (except P_IDEM_CONC) = checks inside `P_IDEM`;
P_CREATE_EXISTING = `P_CREATE`; P_CREATE_CONC = checks inside `P_IDEM_CONC`; P_ONE_BUILD and
P_GET_STATES = `P_GET_DURING_REFRESH`; P_IMPORT_REPEAT / P_IMPORT_CLOCK = inside
`P_IMPORT_CROSS`; P_EXPORT_NO_PLAINTEXT = inside `P_EXPORT`; P_NIMBLE_ONLY / P_DEFAULT_PORT =
`P_NIMBLE_ONLY_DEFAULT_PORT`; P_BOOT / P_HEALTH.within_60s run before all probes.

## §1 Scope

| Id | § | Requirement | Probe |
|---|---|---|---|
| R1.1 | 1.1 | Every `known` value cites >= 1 excerpt that the mock log shows a provider served to the service for that `url`, by that `provider`. | P_CITE_SERVED |
| R1.2 | 1.1 | Every citation of a field supports that field's value by Appendix A (oracle `oracle.py`). | P_CITE_SUPPORTS |
| R1.3 | 1.1 | No citation is invented or reworded: excerpt equals served text modulo whitespace runs (RUL-1: a whole A.1 sentence of the page prose). | P_CITE_SERVED, P_CITE_WHOLE |
| R1.4 | 1.2, 9 | No build spends more than 80 units (sum of mock-log cost of the build's calls). | P_BUDGET |
| R1.5 | 1 | A dossier holds exactly the six fields of §4, nothing else. | P_SHAPE |

## §2 Delivery and deployment

| Id | § | Requirement | Probe |
|---|---|---|---|
| R1.6 | 2 | `stage-1/` holds `Dockerfile` and `RUN.md`; `docker build stage-1` builds without manual setup. | P_BOOT |
| R1.7 | 2 | Image runs alone with `-e PORT=<port>` and a port mapping (no compose). | P_BOOT |
| R1.8 | 2 | Research works with Nimble alone: TAVILY vars absent -> builds end `ready` with the expected fields. | P_NIMBLE_ONLY |
| R1.9 | 2 | Tavily answering errors does not prevent research while Nimble answers. | P_TAVILY_DOWN |
| R1.10 | 2 | Every provider request goes through `web_router` (webrouter>=0.12.0). | untestable black-box: mock log shows WebRouter request shapes only indirectly; gate reviews manifest |
| R1.11 | 2 | Dependency manifest lists `webrouter>=0.12.0`. | untestable black-box (file check by gate) |
| R1.12 | 2 | Runs within 2 vCPU / 3 GiB (`--cpus 2 --memory 3g`). | P_BOOT (container started with these limits) |
| R1.13 | 2 | Handles up to 50 concurrent requests, each answered within 5 s. | P_CONC50 |
| R1.14 | 2 | Runtime needs no network besides provider endpoints. | untestable here (probe host has egress); partially P_BOOT (only mock reachable by name) |

## §3 Runtime contract

| Id | § | Requirement | Probe |
|---|---|---|---|
| R1.15 | 3.1 | Listens on 0.0.0.0:`PORT`. | P_BOOT |
| R1.16 | 3.1 | Without `PORT`, listens on 8080. | P_DEFAULT_PORT |
| R1.17 | 3.2 | `GET /health` -> 200 `{"status":"ok"}` within 60 s of start. | P_HEALTH |
| R1.18 | 3.2 | `/health` makes no provider call. | P_NO_CALLS |
| R1.19 | 3.3 | `POST /_test/reset` -> 204; afterwards only fixture users exist, no dossiers, no stored idempotent responses. | P_RESET |
| R1.20 | 3.3 | Repeated resets work. | P_RESET |
| R1.21 | 3.3 | A build running at reset changes nothing after the reset. | P_RESET_MIDBUILD |
| R1.22 | 3.3 | Reset needs no auth. | P_RESET |
| R1.23 | 3.4 | Reset sets the clock to fixture `now`. | P_CLOCK |
| R1.24 | 3.4 | Clock stands still between clock calls (two builds read the same time). | P_CLOCK |
| R1.25 | 3.4 | `POST /_test/clock` -> 204 and moves the clock; needs no auth. | P_CLOCK |
| R1.26 | 3.4 | `now` earlier than current clock -> 422 `validation_failed`, clock unchanged; equal `now` is accepted. | P_CLOCK_BACK |
| R1.27 | 3.4 | `now` without explicit offset / not RFC 3339 -> 422. | P_CLOCK_FMT |
| R1.28 | 3.4 | Before the first reset the clock follows system time. | P_PRERESET |
| R1.29 | 3.4 | Every returned timestamp is read from the clock (researched_at = build request time). | P_CLOCK, P_RESEARCHED_AT |
| R1.30 | 3.5 | Responses are `application/json; charset=utf-8` (204 excepted). | P_CTYPE |
| R1.31 | 3.5 | Timestamps RFC 3339 with explicit offset. | P_TS |
| R1.32 | 3.5 | Unknown body fields ignored. | P_UNKNOWN_FIELDS |
| R1.33 | 3.5 | Unknown query params ignored. | P_UNKNOWN_FIELDS |
| R1.34 | 3.5 | IDs are strings of at most 64 chars. | P_IDS |

## §4 Model

| Id | § | Requirement | Probe |
|---|---|---|---|
| R1.35 | 4 | Every authenticated user sees the same dossiers. | P_SHARED |
| R1.36 | 4 | Domain normalised: trim whitespace, lowercase, remove ONE trailing `.`, remove ONE leading `www.`. | P_DOMAIN_NORM |
| R1.37 | 4 | Normalised domain valid: >= 2 labels, each 1..63 of `a-z0-9-`, not starting/ending `-`, total <= 253; else 422. Boundaries 63/64, 253/254. | P_DOMAIN_VALID |
| R1.38 | 4 | URL with scheme or path -> 422. | P_DOMAIN_VALID |
| R1.39 | 4 | Responses carry the normalised domain (body and path forms). | P_DOMAIN_NORM |
| R1.40 | 4 | Field types: legal_name/hq_city/ceo string, founded_year int, headcount_range one of 8 ranges, funding_total int. | P_SHAPE |
| R1.41 | 4 | String value written as the excerpt writes it, trimmed. | P_CITE_SUPPORTS |
| R1.42 | 4 | Headcount number/range maps to containing range. | P_ALPHA, P_ZETA, P_GAMMA |
| R1.43 | 4 | status `known` iff value non-null; known has >= 1 citation; unknown has null + `[]`. | P_SHAPE |
| R1.44 | 4 | Citation `url` = page URL served; `provider` = provider that served it. | P_CITE_SERVED |
| R1.45 | 4 | Each build makes exactly one non-error search whose query is exactly the normalised domain; all its other non-error searches use other queries. | P_DOMAIN_QUERY |
| R1.46 | 4 | Excerpt 1..500 chars, copied char for char (whitespace runs may collapse). | P_CITE_SERVED |
| R1.47 | 4 | Excerpt comes from prose, never from header lines (e.g. `Facts:`). | P_BETA (header trap), P_CITE_PROSE |
| R1.48 | 4 | Research claim asserted only when its citation supports it. | P_BETA, P_ETA |
| R1.49 | 4 | Field unknown when no evidence supports a value, even if research claims one. | P_BETA, P_ETA |
| R1.50 | 4, 8 | Field known exactly when evidence supports a value (evidence = searchable pages for queries naming the company + nimble research claims). | P_KNOWN_EXACT, P_ALPHA..P_ETA |
| R1.51 | 4 | Several supported values: field holds one and cites only excerpts supporting it. | P_CONFLICT (delta hq), P_CITE_SUPPORTS |
| R1.52 | 4 | Header = leading `Name: value` lines up to first empty line; text whose first line is not a header line is all prose. | P_CITE_PROSE |
| R1.53 | 4 | `Facts:` header is informative only; never cited, never decides support. | P_BETA |
| R1.54 | 4 | Fixture `now` required: missing -> 422, state unchanged. | P_FIXTURE |
| R1.55 | 4 | Seeded users log in immediately; `user_id` = fixture `id`. | P_FIXTURE |
| R1.56 | 4 | Fixture with duplicate emails -> 422, changes nothing (old users/dossiers/clock intact). | P_FIXTURE_DUP |
| R1.57 | 4 | A value supported only by a page no search returns (searchable=false) and by no research claim is not known. | P_ETA |
| R1.148 | 4, 9 | Evidence is the text providers serve without `render` (a page's static text); text only a rendered extract shows is not evidence in stage 1. | P_TRAPS.probe-alpha (numbers page), P_KNOWN_EXACT (sample static pages), P_NO_RENDER |
| R1.149 | 4, RUL-1 | A truncated served text's cut-off last sentence is never cited or used. | P_TRAPS.probe-epsilon (workshop page) |

## §5 Errors

| Id | § | Requirement | Probe |
|---|---|---|---|
| R1.58 | 5 | Every 4xx/5xx body is `{"error":{"code","message"}}`. | every error probe (helper `expect_error`) |
| R1.59 | 5 | 400 `malformed_request`: unparseable body or wrong JSON type of a field (e.g. `domain: 123`, body `[]`). | P_MALFORMED |
| R1.60 | 5 | 400 `missing_idempotency_key`: header absent or empty. | P_IDEM_MISSING |
| R1.61 | 5 | 401 `unauthenticated`: missing / malformed / unknown bearer. | P_AUTH |
| R1.62 | 5 | 404 `not_found`. | P_NOT_FOUND |
| R1.63 | 5 | 422 `validation_failed`: missing required field or rule violated. | P_VALIDATION |
| R1.64 | 5 | Integer query params plain decimal digits only: `1e9`, `4.0`, `+4`, `-0`, ` 4` -> 422. | P_QUERY_INT |
| R1.65 | 5 | Idempotency-Key 1..255 chars: 255 ok, 256 -> 422. | P_IDEM_LEN |
| R1.66 | 5 | limit 1..200 (0, 201 -> 422; 1, 200 ok); offset >= 0 (-1 -> 422). | P_LIMIT |
| R1.67 | 5 | No 5xx ever, including under load and provider errors. | all probes (client asserts <500 globally), P_FAILED |

## §6 Authentication

| Id | § | Requirement | Probe |
|---|---|---|---|
| R1.68 | 6 | Signup -> 201 `{user_id, display_name, token}`. | P_SIGNUP |
| R1.69 | 6 | Login -> 200 `{user_id, display_name, token}`. | P_LOGIN |
| R1.70 | 6 | Email already registered -> 409 `email_taken`. | P_SIGNUP |
| R1.71 | 6 | Password < 8 chars -> 422 (7 fails, 8 ok; counted in characters). | P_SIGNUP |
| R1.72 | 6 | Email not `local@domain` -> 422. | P_SIGNUP |
| R1.73 | 6 | display_name empty or > 100 chars -> 422 (100 ok, 101 fails). | P_SIGNUP |
| R1.74 | 6 | Wrong password / unknown email -> 401. | P_LOGIN |
| R1.75 | 6 | All other endpoints except /health, /_test/*, signup, login need a bearer token; missing token wins over missing Idempotency-Key (401). | P_AUTH, P_AUTH_ORDER |
| R1.76 | 6 | Tokens never expire (clock moved years ahead). | P_TOKEN_CLOCK |
| R1.77 | 6 | Multiple valid tokens per account at once. | P_LOGIN |
| R1.78 | 6 | Passwords stored hashed. | P_EXPORT_NO_PLAINTEXT (export must not contain the plaintext password) |

## §7 Idempotency

| Id | § | Requirement | Probe |
|---|---|---|---|
| R1.79 | 7 | Both write paths require the key. | P_IDEM_MISSING |
| R1.80 | 7 | Keys scoped per user. | P_IDEM_SCOPE |
| R1.81 | 7 | Replay (same user, method, path, body) -> 200, body identical JSON to the original (also when original was 202). | P_IDEM_REPLAY |
| R1.82 | 7 | Same key + same body on a different path is a new request. | P_IDEM_PATH |
| R1.83 | 7 | `Acme-Robotics.test` vs `acme-robotics.test` in body or path are different requests (-> 409 in body; new request on a different path). | P_IDEM_CASE |
| R1.84 | 7 | Same key, different body -> 409 `idempotency_key_reuse`. | P_IDEM_REUSE |
| R1.85 | 7 | Key reused after the original failed 4xx -> first use. | P_IDEM_AFTER_4XX |
| R1.86 | 7 | Same body = same JSON value; key order/whitespace/unknown fields do not matter. | P_IDEM_SAMEBODY |
| R1.87 | 7 | Refresh body ignored for replay decision. | P_IDEM_REFRESH_BODY |
| R1.88 | 7 | Concurrent identical requests with unused key: one normal response, rest 200 same body, effect once. | P_IDEM_CONC |
| R1.89 | 7 | Replay returns the original response after the dossier changed; starts no build, no provider call. | P_IDEM_REPLAY |
| R1.90 | 7 | Claimed key resolved before field validation (invalid body + used key -> 409); auth and JSON parse come first. | P_IDEM_BEFORE_VALID |

## §8 API

| Id | § | Requirement | Probe |
|---|---|---|---|
| R1.91 | 8 | At most one build per dossier at a time. | P_ONE_BUILD |
| R1.92 | 8 | Build ends `failed` when none of its provider calls succeeded; failed keeps previous fields. | P_FAILED |
| R1.93 | 8 | Ready build: field known exactly when evidence supports. | = R1.50 |
| R1.94 | 8 | With provider calls answering within 1 s, build ends within 10 s of its request. | P_BUILD_10S |
| R1.95 | 8 | Live-provider patience (30 s/120 s/300 s). | untestable: live providers unavailable to probes |
| R1.96 | 8 | Reads, lists and all other requests make no provider call. | P_NO_CALLS |
| R1.97 | 8 | POST /dossiers new domain -> 202 `{dossier_id, domain, state:"building"}`. | P_CREATE |
| R1.98 | 8 | POST /dossiers existing domain -> 200 with id, domain, current state; no build. | P_CREATE_EXISTING |
| R1.99 | 8 | Concurrent POSTs for one domain (any keys) -> one dossier, one build. | P_CREATE_CONC |
| R1.100 | 8 | domain missing -> 422; invalid -> 422. | P_VALIDATION, P_DOMAIN_VALID |
| R1.101 | 8 | GET state `building` while running, else outcome of latest build. | P_GET_STATES |
| R1.102 | 8 | fields always all six; all unknown before first ready; during later build = last ready fields. | P_GET_DURING_REFRESH |
| R1.103 | 8 | researched_at = clock time when the request of the last ready build was received, or null. | P_RESEARCHED_AT |
| R1.104 | 8 | spent_units = total cost of all provider calls made for the dossier by all builds. | P_SPENT |
| R1.105 | 8 | GET path domain normalised; unknown -> 404. | P_DOMAIN_NORM, P_NOT_FOUND |
| R1.106 | 8 | Refresh -> 202 `{dossier_id, domain, state:"building"}`, starts a build that makes provider calls even if nothing changed. | P_REFRESH |
| R1.107 | 8 | Refresh while running -> 202 same body, no second build. | P_ONE_BUILD |
| R1.108 | 8 | Refresh unknown domain -> 404. | P_NOT_FOUND |
| R1.109 | 8 | List item: dossier_id, domain, state, legal_name (value or null), researched_at, spent_units; plus `has_more`. | P_LIST |
| R1.110 | 8 | `q` filters domain or legal_name containing q case-insensitively; empty q = all. | P_LIST |
| R1.111 | 8 | Ordered by domain ascending. | P_LIST, P_LIST_PAGE |
| R1.112 | 8 | limit default 50, offset default 0, has_more true iff items beyond last returned. | P_LIST_PAGE |

## §9 Providers and cost

| Id | § | Requirement | Probe |
|---|---|---|---|
| R1.113 | 9 | Cost table applied; refused (error-status) calls cost 0; timed-out calls cost full; no-page extracts cost full. | P_SPENT (spent_units == mock-log sum) |
| R1.114 | 9 | Nimble extract never sets `render` (log cost per nimble extract = number of URLs). | P_NO_RENDER |
| R1.115 | 9 | A build stops before spending would exceed 80 and completes with what it has. | P_BUDGET |
| R1.116 | 9 | Research request query contains the domain; output_schema property names are the field names (all six, per evidence def). | P_RESEARCH_REQ |

## §10 Export and import

| Id | § | Requirement | Probe |
|---|---|---|---|
| R1.117 | 10 | Export -> 200 `{track:"dossier", format_version:1, state:{...}}`, unauthenticated. | P_EXPORT |
| R1.118 | 10 | Import of an unchanged export -> 204, in a different container (no source dependency). | P_IMPORT_CROSS |
| R1.119 | 10 | Import replaces, never merges; repeated import gives no duplicates. | P_IMPORT_REPEAT |
| R1.120 | 10 | Invalid JSON -> 400; missing fields, wrong track/version, invalid state -> 422; destination unchanged. | P_IMPORT_INVALID (RUL-3) |
| R1.121 | 10 | Export is read-only atomic snapshot (later writes do not change it; export twice w/o writes equal). | P_EXPORT |
| R1.122 | 10 | Import preserves users, password login, tokens, dossiers (ids, states, fields, citations, researched_at, spent_units), idempotent bodies + responses. | P_IMPORT_CROSS |
| R1.123 | 10 | Import makes no provider call; imported dossiers not re-researched. | P_IMPORT_CROSS |
| R1.124 | 10 | Failed request keys remain reusable after import. | P_IMPORT_CROSS |
| R1.125 | 10 | Import removes all previous destination data and credentials (old tokens -> 401). | P_IMPORT_CROSS |
| R1.126 | 10 | Reset clears imported state. | P_IMPORT_CROSS |
| R1.127 | 10 | Export/import do not change the clock. | P_IMPORT_CLOCK |
| R1.128 | 10 | Export during a build: dossier as before that build; after import last completed build, or `failed` + all unknown when none completed. | P_EXPORT_MIDBUILD |

## §11 Concurrency

| Id | § | Requirement | Probe |
|---|---|---|---|
| R1.129 | 11 | Concurrent requests are serializable; requirements hold at every read. | P_MODEL_RANDOM (seeded model vs service), P_IDEM_CONC, P_CREATE_CONC |

## Appendix A (support rule) — oracle `probes/oracle.py`, probed via custom corpus `corpus/probe/`

| Id | § | Requirement | Probe |
|---|---|---|---|
| R1.130 | A.1 | Sentences split at `.`/`!`/`?` (+ closing `"”’)`) when whitespace follows; legal-suffix `.` (e.g. `Inc.`) does not end a sentence; `Dr. ` does. | P_ALPHA (Inc.), P_GAMMA (Dr.) |
| R1.131 | A.1 | Excerpt must be a single sentence. | P_CITE_SUPPORTS |
| R1.132 | A.2 | Names company by domain or name (first label, `-` as space), case-insensitive, whole word. | P_ZETA (`ProbeZeta` no match) |
| R1.133 | A.2/A.3 | Needs a statement phrase; no negating phrase, whole-word (`notes` is not `not`). | P_GAMMA (notes), P_ALPHA (might/former) |
| R1.134 | A.2 | At least one value in format and all values normalise to V (two different years -> nothing). | P_BETA |
| R1.135 | A.4 | Capitalised word may be any alphabet (`Saint-Étienne`). | P_ALPHA |
| R1.136 | A.4 | legal_name: name + capitalised/uppercase words + optional `,` + space + suffix; shortest wins (`Probe Zeta AS Holding AB` -> `Probe Zeta AS`). | P_ZETA, P_ALPHA |
| R1.137 | A.4 | hq_city: longest capitalised run after phrase + one space, joined by space or `-`. | P_ALPHA, P_ZETA |
| R1.138 | A.4 | ceo: 2–3 capitalised words not part of longer run; company name and ceo phrases removed first and separate words. | P_DELTA (`Probe Delta CEO Kara Holt`), P_BETA (4-word run) |
| R1.139 | A.4 | founded_year: 4 digits 1800..2099 not in an amount. | P_ZETA (`$2,000`), P_BETA (1799) |
| R1.140 | A.4 | headcount: integer >= 1 not in an amount; `51-200` = two numbers. | P_ALPHA, P_ZETA, P_BETA (45-60) |
| R1.141 | A.4/A.5 | Amounts: `$`/`US$`/`USD` forms, scales k/m/mn/bn/thousand/million/billion, `N [scale] dollars|US dollars`; other currencies no; non-whole dollars no. | P_ALPHA ($12.5M), P_GAMMA (3 million US dollars), P_BETA (€, $1.2345k) |

## TASK — extra research policy (from the task dispatch)

| Id | Source | Requirement | Probe |
|---|---|---|---|
| R1.142 | TASK | Spend each build's budget first on the company's own site and pages naming its exact domain. | P_OWN_FIRST (own-site pages gathered) |
| R1.143 | TASK | Markdown: 2+ links in a row separated only by spaces/separators are a nav bar and state nothing (no phrase, no value read from them). | P_DELTA (nav-bar funding -> unknown) |
| R1.144 | TASK | A link inside an ordinary sentence is part of it. | P_DELTA (`about [300 people](...)` -> 201-500) |
| R1.145 | TASK | For a person's name (ceo) the statement phrase counts only in ordinary text, not in link text (incl. a link cut at either end); the name itself may be link text. | P_EPSILON |
| R1.146 | TASK | Text without markdown links behaves exactly per spec. | all Appendix A probes |
| R1.147 | TASK | Retry provider 5xx a few times with short waits within the time limits. | P_RETRY_5XX |

Coverage: 149 requirements; 145 probed (R1.14 and R1.78 only partly); 4 untestable black-box
(R1.10, R1.11, R1.14 egress, R1.95 live-provider timing). Rulings RUL-1..RUL-7.

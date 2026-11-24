# Stage 1 cost model (from §3 rule 2, §9 Providers and cost, §build rules)

Unit = one metered provider-call charge. Hard cap: **80 units per build** (one `POST /dossiers`
or `POST /dossiers/{domain}/refresh`). A build must stop making calls *before* spend would
exceed 80, then complete with what it has. Budget is per build, not per dossier lifetime.

## Price table (spec §9)
| Call | Units |
|---|---|
| nimble search lite (title, URL, snippet) | 1 |
| nimble search fast (truncated body) | 5 |
| nimble search deep (full page) | 15 |
| tavily search lite | 8 |
| tavily search fast | 16 |
| tavily search deep | 16 |
| nimble extract | 1 per URL requested (even if no page returned) |
| tavily extract | 2 per URL requested (even if no page returned) |
| nimble research run | 25 at start; poll/collect free |

WebRouter `search_depth` = lite|fast|deep. Search returns <=10 results whatever is asked.
Nimble extract must NOT set `render` (mock: render costs 3/URL, a spec violation).

## Accounting rules
- Refused with an error status (500/429 etc.): **0 units**. Retrying costs nothing when refused.
- Timeout / connection failure (answer never arrives): **full table price**, even if the
  provider never received it. So a timeout on `deep` is 15 spent, 0 gained. Never retry a slow
  call blindly: each retry that times out is charged again.
- Extract answered "no page" (any status) : charged in full. Do not extract guessed URLs.
- Extract charges per URL *requested*: batching N URLs = N x unit price; no batch discount.
- Research run: 25 when started; checking/collecting free. Do not start a second run.
- Pre-flight: before every call compute `spent + price(call) <= 80`; if not, stop calling.
  Count a call's price as spent the moment it is sent (timeouts are charged).
- Kernel/Browserbase are not in the stage-1 §9 table (mock charges: BB open 2, page 1, agent
  run 4; Kernel page 1). Treat as out of budget: do not use.

## Cheapest-evidence ladder (unit per unit of evidence)
1. nimble lite search = 1 (snippet only, first 300 chars) - cheapest discovery; query with the
   exact domain: mock ranks that company's pages first.
2. nimble extract = 1/URL for the full served text of a chosen page (own site / pages naming the
   exact domain). Cheaper than nimble fast (5) or deep (15) which bill a whole search.
3. nimble research = 25 for all six fields with one citation each (but only if the run's
   excerpts are served pages; needs cited excerpt that supports the value).
4. tavily is 8x-16x nimble for the same search: avoid unless nimble is failing.
Rule of thumb: 80 units = e.g. 3 lite searches (3) + ~20 nimble extracts (20) + research (25)
with ~30 left; or without research, ~70 extracts.

## Time budgets (not units, but metered)
- providers each answering <1s => build ends <=10 s after request.
- live providers: never abandon a call waiting <30 s; do not stop gathering for time in first
  120 s; build ends ready|failed within 300 s.
- GET/list/etc. make zero provider calls (any provider call from them is a cost bug).

## Scored metric
spend per correct field on the fixed workload (lower is better at equal correctness).
Correctness first: never skip evidence that costs <=1 unit/URL at the price of a wrong or
unsupported field. Findings go to the builder concerned; quality-gate rejects on a spend rise at
equal-or-lower correctness.

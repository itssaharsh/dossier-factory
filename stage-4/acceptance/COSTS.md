# Stage 2 cost model (stage-1 model plus Web access, Rate limits, Candidates)

(Stage 1 text below is unchanged except where the Stage 2 section overrides it.)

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
Stage 1 forbade `render`; Stage 2 allows it at 3/URL (see below).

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
- Kernel/Browserbase: see Stage 2 section.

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

# Stage 2 additions
Every build still <= 80 units (§9 cap unchanged).

## New prices (Web access)
| Call | Units |
|---|---|
| nimble extract with `provider_options={"render": True}` | 3 per URL requested (also if no page returned) |
| kernel open session | 0 |
| browserbase open session | 2 |
| each page served to a session (kernel or browserbase) | 1 |
| browserbase browse run | 4 |
Failed open, failed page load, release a session: 0. Max 4 open sessions per provider; the 5th
open is answered 429 (0 units). A session with no client for 60 s is closed. Close sessions you
open (release is free) so the 4-slot cap never blocks later builds.

## Render policy (the cost lever)
- CORRECTION after RUL2-1 (evidence = browser-shown text): a value seen only in plain/search
  text is NOT evidence if the rendered text differs. Correctness outranks the 2-unit saving:
  never decide "plain is enough" from the value being present in plain text alone. A page seen
  only in a search snippet must be extracted (rendered unless plain text is visibly final, i.e.
  no loading/placeholder text) before it is cited. Cheapest safe pattern: nimble lite search (1)
  for URLs, then render-extract (3/URL) only the pages chosen to cite; never render pages that
  will not be cited.
- SCOPE (spec-analyst, P2_CAND_VALID/P2_CAND_COMPLETE): "pages you will cite" = every page that
  yields a candidate (selected AND non-selected/contested values), not only the selected
  value's citation. Each candidate excerpt must be a whole sentence of the browser text.
  So budget the render for all candidate-yielding pages; measure.py's spend per correct field
  is judged at equal correctness, never by dropping candidates.
- Plain nimble extract = 1/URL serves `static_text` (what the page says before scripts run).
  Rendered extract = 3/URL serves what the browser shows. Neither is "better": use render
  ONLY for a page whose plain text lacks the field value and where the page is the company's own
  (or names its exact domain). Never render-by-default; tripling cost of every URL is a
  regression at equal correctness.
- Kernel/Browserbase are never cheaper than nimble render for one page (BB 2+1 = 3, kernel 1 but
  needs a CDP client). Do not use browserbase browse (4) unless a page needs a disclosure click
  (spec says the graded corpus has none; the README says nimble render suffices for all graded text).
- A rendered extract of a URL whose plain text already supported the value is pure waste (+2).

## 429 and retry accounting
- 429 costs 0. Retrying costs 0 units but costs time.
- Same call (provider, op, args) within 1 s of a 429 is answered 429 again, so wait >= 1 s before
  retrying the same call (retrying sooner burns one of the <=3 consecutive 429s for nothing).
  After 3 consecutive 429s the next attempt is answered normally.
- Time spent waiting after a 429 does not count toward the 10 s bound (stage-1 §8).
- Do not change the call's arguments to dodge a 429 (a different call is a different charge).
- A fault on search/extract does not change the cost of the eventual successful call.
- Timeouts (delay fault): charged in full whether or not answered; don't resend a call that
  timed out unless the budget still covers it (spent + price <= 80).

## Candidates (§Candidates)
- A candidate = one value supported by one page excerpt; all supporting pages count.
- The evidence now also includes the page each research claim cites, even if the citation does
  not support the claim. Reading that page costs an extract (1/URL nimble) unless it was already
  served by a search/extract in this build. Do not re-extract a URL already served.
- A research claim not supported by its citation is not a candidate (still pay 25 for the run; so
  start research only when the budget leaves room for the cited pages too).

## Budget priority when 80 cannot cover everything
Spend first on pages naming the company's exact domain / own site (spec ranks these highest),
then pages that disambiguate contested same-name companies; last on aggregators.

## Stage 2 metric
spend per correct KNOWN field (known & value allowed & citations verified), same 80 cap, now with
429 weather on for a second fixed pass (--weather) and render/contested pages in the workload.

# Stage 4 additions (batches, provider failure, restarts, origins, investors)
Stage-1..3 prices and the 80-unit build cap stand. New accounting rules:

## Batches (`POST /batches`)
- One shared `budget_units` (1..100000); batch `spent_units` = sum of its builds' provider-call
  costs and never exceeds `budget_units`. Each build <= 80, and also counted in its dossier's
  `spent_units`. A domain that already has a dossier costs the batch 0 and is not researched.
- Check `batch_spent + price(call) <= budget_units` before EVERY call of every build (shared
  counter, atomic across concurrent builds). When the next call would exceed the budget, stop
  all calls and finish builds with what they hold.
- Spend priority when the budget cannot cover everyone: each build's first spend goes to the
  domain search and the own-site / exact-domain pages (cheapest, highest-ranked evidence); the
  25-unit research run and renders come after. Do not let one build starve the rest on
  extras: cap per-build spend at min(80, budget/remaining builds) for non-essential calls.

## Provider failure (§9: refused call = 0 units)
- 5xx/429 answers cost 0: retry the same call a few times with a short wait (>=1 s after a 429);
  a retry never costs units unless it is answered or times out.
- A timeout (no answer) costs the full table price, retried or not: do not resend a timed-out
  call unless spent + price still fits the cap/budget.
- Every research run failed: still `ready`; nimble search/extract carry the evidence; do not
  start a second research run after a failed one is refused (a refused run costs 0, so retrying
  is free, but a *started* run is 25).
- One provider fully down (nimble up): go through the other; tavily is 8x on lite search
  (8/16/16) and 2/URL on extract: use tavily only for the calls nimble cannot answer.
- Everything failing: `failed` within the time bound; spend stays whatever was billed (0).

## Restarts
- A build split by a restart is one build: calls before + after together <= 80 and the batch
  never exceeds `budget_units`. Persist the running spend counter after every call
  (before sending, as timeouts are billed) and reload it on restart; the restarted build must
  not re-fetch URLs it already served (repeated URL = pure waste).
- `spent_units` counts every billed unit before and after the stop (calls in flight may count
  even if unbilled).

## Origins / canonical (Lineage)
- Origin of a page: First-Published-By domain (rule 1) else follow `Canonical` (rule 2, <=3
  hops, then use the URL host) else lookalike -> company domain else registrant.
- A build must obtain each original rule 2 needs. Cost: nimble extract = 1 per original URL
  (render never needed for the origin; the original only supplies its own header lines).
- Do NOT fetch an original when (a) rule 1 already gives the origin (First-Published-By set),
  (b) the page yields no candidate (its origin is never reported), (c) the page is a lookalike
  (rule 3), or (d) the URL was already served in this build. Fetch each distinct original once,
  and only up to 3 hops. An original not served by any provider (extract failed/no page) is
  charged 1 anyway: do not guess canonical URLs, only fetch URLs written in a Canonical line.

## Investors (eighth field)
- Candidates are investor names in sentences of pages already in the evidence; research claims
  are never candidates. It needs no new provider operation: the phrases `investor(s)`,
  `backed by`, ... are searched with the pages already read. Budget for AT MOST ONE extra lite
  search (1 unit) naming the company plus `investors backed by funded`; prefer none when the
  pages already read yield candidates.

## Stage 4 metric (scored)
Web-research spend per correct field on the fixed stage-4 workload: lower at equal correctness.
measure.py counts seven fields (six + executives; investors once the oracle is shipped),
reports repeated_url_units and uncited_units, and `--batch` checks batch spend vs budget and the
per-build cap. Reference: stage 3 gate run 534 units / 12 builds, 7.42 per correct field.

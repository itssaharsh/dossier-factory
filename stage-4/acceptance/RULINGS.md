# Stage 4 rulings

Earlier rulings (RUL-*, RUL2-*, RUL3-*) continue. Probes follow these rulings.

## RUL4-1

```
RULING by spec-analyst  at 2026-11-24T13:59:42Z
question: RUL4-1: Lineage lines: what is a valid Registrant / Canonical / First-Published-By, and when is a Canonical 'not the page's own URL'?
decision: A Registrant or First-Published-By value is valid when it normalises (§4) to a valid domain; an invalid Registrant falls back to the page URL's host (normalised); an invalid First-Published-By is ignored. A Canonical value is used when it is an http(s) URL; it is the page's own URL when scheme, normalised host and the rest of the URL are equal; otherwise it names an original. The lookalike test compares the registrant with the page URL's host, both normalised.
reason: Stage 4 'Lineage header lines' and 'Own pages'.
spec_ref: Stage 4 Lineage header lines, Own pages
```

## RUL4-2

```
RULING by spec-analyst  at 2026-11-24T13:59:42Z
question: RUL4-2: Origin rule 2: how are Canonical hops counted, and what is an original's origin?
decision: From the page P: hop 1 goes to P's Canonical (O1); if O1 needs rule 2, hop 2 goes to O2; then hop 3 to O3. An original's origin applies rules 1-4 to the original itself (its First-Published-By first; rule 3 makes it the company's domain when the original is a lookalike). If O3 would need rule 2 (a fourth hop) its origin is the host of O3's Canonical URL, normalised. If no provider serves a page at a Canonical URL (any hop), the origin is that URL's host, normalised. The build must obtain each needed original from a provider (rule 2), searchable or not.
reason: Stage 4 Origins: 'rule 2 follows at most three Canonical URLs in a row. Where it would follow a fourth, or where no provider serves a page at the URL, the host of that URL takes the place of the original's origin.'
spec_ref: Stage 4 Origins
```

## RUL4-3

```
RULING by spec-analyst  at 2026-11-24T13:59:42Z
question: RUL4-3: corroborated_since: when does it start, accumulate and reset?
decision: After each ready build, a selected value's standing origins are the origins of every candidate with that value gathered by any ready build since the build that made it the selected value (inclusive). corroborated_since is the time of the first such build after which there were 2+ standing origins; it stays set while the value stays selected, even if later builds gather fewer origins (origins/corroborated still describe the current candidates only). A changed selected value starts with none (null until it reaches 2). Failed builds gather nothing. For executives/investors the same per member; a member that leaves and rejoins starts again.
reason: Stage 4 Origins: corroborated_since and standing origins definitions.
spec_ref: Stage 4 Origins
```

## RUL4-4

```
RULING by spec-analyst  at 2026-11-24T13:59:42Z
question: RUL4-4: Investors details: the led by / backed by run, status, removed names in typing, kind for membership.
decision: With an amount in the excerpt, the investor name is the maximal run of capitalised words joined by single spaces starting at the character right after 'led by ' or 'backed by ' (case-insensitive phrase, whole words); company-name occurrences end the run. investors is never 'contested': known iff it has a member, else unknown. Membership uses the stage-4 kind (registrant-based own; lookalike -> aggregator). History typing: a name added to the value is a correction only under the stated date rule; a name removed never counts as a correction, so any removal makes the entry a change.
reason: Stage 4 Investors.
spec_ref: Stage 4 Investors
```

## RUL4-5

```
RULING by spec-analyst  at 2026-11-24T13:59:42Z
question: RUL4-5: POST /batches validation details and order.
decision: Order: 401 auth, 400 missing Idempotency-Key, 400 unparseable body/not an object, claimed key (409 or replay), then validation. Listed rows are 422. budget_units of any non-integer JSON type (string, true, 1.5, null) is 422; 1 and 100000 are valid; 1.0 is not probed (JSON parsers may not distinguish it from 1). domains that is not an array, or an entry that is not a string, is 400 malformed_request per §5 (probes accept 400 or 422 there). 50 entries valid, 51 invalid. Duplicates are judged after normalisation (Acme.test and www.acme.test). A domain whose dossier exists (any state, incl. building) is not researched and costs the batch 0.
reason: Stage 4 POST /batches table and the sentence on budget_units types; stage-1 §5 and §7.
spec_ref: Stage 4 Batches; stage-1 §5, §7
```

## RUL4-6

```
RULING by spec-analyst  at 2026-11-24T13:59:42Z
question: RUL4-6: Batch budget under concurrency and at the limit.
decision: The batch's spent_units (sum of mock-billed costs of its builds' calls) must never exceed budget_units at any moment, including when its builds run concurrently: a call is made only if the batch total plus that call's full table price fits. A call refused with an error costs nothing but is still not allowed to push a reservation over the budget. When the budget leaves no room for any call, the remaining builds make no call and complete with nothing gathered: every field unknown; probes accept ready or failed for such a build.
reason: Stage 4 Batches: 'It never exceeds budget_units' and 'When the budget would be exceeded by a further call, the batch makes no more provider calls'; §8 failed = none of its provider calls succeeded.
spec_ref: Stage 4 Batches; stage-1 §8
```

## RUL4-7

```
RULING by spec-analyst  at 2026-11-24T13:59:42Z
question: RUL4-7: Restart with running builds: how probes measure it.
decision: Probes start builds (single and batch) with every provider call delayed 3 s, SIGKILL the container mid-build, clear the delay (calls then answer < 1 s), start the container and wait for /health 200. Each such dossier must leave building within 10 s of that 200. Per build, mock-billed cost of its calls before and after the stop <= 80; per batch <= budget_units. The dossier's and batch's spent_units must be >= the billed cost of their calls and <= billed cost + the price of calls in flight at the stop. A refresh after restart starts a new build.
reason: Stage 4 Restarts.
spec_ref: Stage 4 Restarts
```

## RUL4-8

```
RULING by spec-analyst  at 2026-11-24T13:59:42Z
question: RUL4-8: Upgrades: origins and corroboration of imported candidates; investors after import.
decision: Imported candidates take their URL host (normalised) as origin unless the export records one; they count as gathered at the imported researched_at (stage-3 builds: at each build's time) for corroborated_since. origins/corroborated follow from those origins. Imported kind stays as recorded (stage-4 registrant rule applies only to pages this service gathers). investors is unknown with no history after any stage-1/2/3 import, in every kept build (as_of and /values).
reason: Stage 4 Origins ('Imported candidates whose export records no origin take the host of their URL') and Upgrades.
spec_ref: Stage 4 Origins, Upgrades
```

## RUL4-9

```
RULING by spec-analyst  at 2026-11-24T14:16:41Z
question: RUL4-9: Stage-1 export imported into stage 4: are imported values kept as exported, or re-derived from the re-derived candidates (stage-2 upgrade rule)?
decision: Re-derived. The stage-2 rule still applies: each imported field's value, status and citations follow from its re-derived candidates by the selection rule and Status (imported kind/published_at null per RUL2-8, so ties fall to URL order). Dossier ids, states, researched_at and spent_units are kept. Probes compare values only for stage-2 and stage-3 exports.
reason: Stage 4 'All requirements from stages 1-3 continue to apply'; stage-2 'Existing clients after an upgrade': 'Each imported field's value, status and citations then follow from its candidates by the selection rule and Status'.
spec_ref: Stage 2 Existing clients after an upgrade; Stage 4 Upgrades
```

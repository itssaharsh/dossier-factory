# Stage 4 trap list

Earlier traps T1–T59, S1–S41 and H1–H23 still apply. Each trap names its probe.

| # | Trap | Probe |
|---|---|---|
| Q1 | Trusting `Kind: own` on a lookalike domain (getacme.test registered to someone else) — it must report `aggregator` and lose to the real own/filing page. | P4_LINEAGE (probe-lambda lookalike) |
| Q2 | Lookalike origin taken as its registrant instead of the company's domain (it adds a fake independent origin). | P4_ORIGINS |
| Q3 | Syndicated copies (First-Published-By) or Canonical copies counted as independent origins -> false corroboration. | P4_CORROBORATION |
| Q4 | Canonical chain followed past three hops, or not followed when the original is non-searchable (must be fetched). | P4_ORIGINS (3-hop, 4-hop, dangling) |
| Q5 | Dangling Canonical (no page served) not falling back to the URL host. | P4_ORIGINS |
| Q6 | Canonical equal to the page's own URL treated as a copy. | P4_ORIGINS |
| Q7 | corroborated_since reset when a later build gathers fewer origins, or not reset when the selected value changes. | P4_CORR_SINCE |
| Q8 | corroborated for executives true when only one member is corroborated. | P4_CORROBORATION |
| Q9 | Investor names: single-word runs, runs not ending with an investor word, `led by` without an amount (`is led by Dana Ruiz`) taken as investors; company name joined into a run. | P4_INVESTORS, oracle selftest |
| Q10 | Investor membership: one aggregator mention made a member; two pages from one origin counted as two origins. | P4_INVESTORS |
| Q11 | investors value not sorted by code point, or selected only on the first candidate. | P4_INVESTORS |
| Q12 | investors true_from: latest instead of earliest per member. | P4_INVESTORS |
| Q13 | Batch budget exceeded by concurrent builds each checking the budget separately. | P4_BATCH_BUDGET |
| Q14 | Existing dossier researched again by a batch, or its cost charged to the batch. | P4_BATCH |
| Q15 | `budget_units: "200"`, `true`, `1.5`, `null` -> 400 instead of 422; 0 / 100001 accepted. | P4_BATCH_422 |
| Q16 | Duplicates checked before normalisation (Acme.test vs www.acme.test). | P4_BATCH_422 |
| Q17 | Another user's batch visible. | P4_BATCH |
| Q18 | A failing provider makes the build fail (tavily 500 / 429, research 500). | P4_FAILURE_MATRIX |
| Q19 | All providers failing: build hangs on retries beyond the 10 s bound. | P4_FAILURE_MATRIX |
| Q20 | Build left `building` forever after kill -9; restarted build double-spends (>80) or batch over budget across the restart; billed units lost from spent_units. | P4_RESTART |
| Q21 | Stage-3 import losing builds (as_of/values) or inventing investors. | P4_UPGRADE_S3 |

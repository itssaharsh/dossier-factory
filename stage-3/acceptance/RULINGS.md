# Stage 2 rulings

Stage-1 rulings RUL-1..RUL-7 (stage-1/acceptance/RULINGS.md) continue to apply. Each ruling decides an ambiguity from the specification's own words; probes follow them.

## RUL2-1

```
RULING by spec-analyst  at 2026-11-24T12:29:55Z
question: RUL2-1: Stage 2 'page text' vs stage-1 served text: which text holds evidence, and may a sentence seen only in a search snippet / non-rendered extract be a candidate?
decision: Evidence is the browser-shown text (what a rendered nimble extract serves). A candidate's excerpt must be a whole A.1 sentence (RUL-1) of that text and must appear in text served to this service (search, plain extract or rendered extract) by the candidate's provider. A sentence that appears only in the non-rendered text (e.g. before 'Current figures: loading.') is not evidence and not a candidate. When the plain and rendered texts are identical, either provider/serving may be named.
reason: Stage 2 'Page text': 'a page's text is the text a browser shows once the page has loaded ... Evidence (§4) is read from page text so defined, and a citation's excerpt must appear in the page's text.'
spec_ref: Stage 2 Page text, Candidates; stage-1 §4
```

## RUL2-2

```
RULING by spec-analyst  at 2026-11-24T12:29:55Z
question: RUL2-2: Kind header: exact values? How is the host compared for the default kind?
decision: Only the exact header values own, filing, news, aggregator (case-sensitive, trimmed) set the kind; anything else, or no Kind line, uses the default. Default: take the URL host, normalise it like a domain (lowercase, drop one trailing '.', drop one leading 'www.'); equal to the company's normalised domain -> own, otherwise (including subdomains such as blog.<domain>) -> aggregator.
reason: 'A page with no Kind line, or with a value not listed above, is of kind own when the host of its URL, normalised as stage-1.md normalises a domain, is the company's domain, and of kind aggregator otherwise.'
spec_ref: Stage 2 Page kind and publication time
```

## RUL2-3

```
RULING by spec-analyst  at 2026-11-24T12:29:55Z
question: RUL2-3: Published and recency: how are timestamps compared and reported?
decision: Published must be an RFC 3339 date-time with a time and an explicit offset (Z allowed); a date only or anything else gives no publication time (published_at null). Recency compares instants: 2026-01-01T01:00:00+01:00 equals 2026-01-01T00:00:00Z and then ties fall to URL. published_at in responses is RFC 3339 with an offset denoting the same instant (probes compare instants).
reason: 'A page with no Published line, or with a value that is not an RFC 3339 timestamp, has no publication time'; recency is 'the later published_at'.
spec_ref: Stage 2 Page kind and publication time, Selection rule 2
```

## RUL2-4

```
RULING by spec-analyst  at 2026-11-24T12:29:55Z
question: RUL2-4: Candidates per page: a page with several sentences supporting the same value, or served by several providers?
decision: One candidate per (field, page URL, value). Its excerpt is any one supporting sentence of that page; its provider any one provider that served that sentence. A page supporting two different values for a field gives two candidates (same URL; ordered by value per rule 4 when authority/time/URL/provider tie).
reason: 'Every value that a page of the evidence supports for a field is a candidate of that field, once for each such page' and 'when several did, any of them may be given'.
spec_ref: Stage 2 Candidates, Selection rule 3-4
```

## RUL2-5

```
RULING by spec-analyst  at 2026-11-24T12:29:55Z
question: RUL2-5: Accept negotiation on /dossiers/{domain}; browser route with an invalid domain; signed-out browser.
decision: Serve the UI when the Accept header lists text/html (any parameters, q>0), as browsers send; otherwise (absent, application/json, */*) serve the stage-1 JSON. /dossiers/{domain}/refresh, /dossiers and auth endpoints stay JSON. A browser route whose domain is invalid after normalisation shows dossier-not-found. A signed-out browser on a screen that needs data shows a way to log in (link to /login); probes sign in via /login and /signup only.
reason: 'Return the UI for Accept: text/html; API requests without that header receive JSON.'
spec_ref: Stage 2 Screens
```

## RUL2-6

```
RULING by spec-analyst  at 2026-11-24T12:29:55Z
question: RUL2-6: What counts as a 'lost' research/refresh response, and how is the retry triggered?
decision: Lost = the browser gets no HTTP response (network error, abort, timeout), whether or not the server committed. Show research-uncertain / refresh-uncertain with non-empty text and no *-error. Activating research-submit (with the domain input unchanged) or dossier-refresh again retries with the SAME Idempotency-Key and the same body. A changed domain input starts a new request with a new key. Any HTTP 4xx answer is a refusal (*-error). The retry's 200 replay or 202 shows the dossier and removes both elements.
reason: 'If a research or refresh response is lost, including after the request commits, show research-uncertain or refresh-uncertain ... Keep the request retryable with the same key and body ... Unknown outcomes are not confirmed refusals.'
spec_ref: Stage 2 Refresh and competing clients
```

## RUL2-7

```
RULING by spec-analyst  at 2026-11-24T12:29:55Z
question: RUL2-7: 'Text contains' requirements (dossier-item legal name, contested-item field and values, current-user, citation excerpt): exact or formatted?
decision: Where the spec says text contains a value without 'formatted', the element's text must contain it exactly as the API returns it: domain, legal_name, display name, excerpt, the field's API name (e.g. hq_city) and each distinct candidate value (strings unchanged, integers in plain digits) — a human-formatted form may appear beside it (standards/ui.md rule 11). Where the spec says 'formatted' (field-value, candidate value, dossier-spent, researched-at), probes check the data-* attribute and that the text is non-empty.
reason: Spec wording 'Text contains the domain, the field and every distinct candidate value'; standards/ui.md 'Exact values'.
spec_ref: Stage 2 Dossier list, Contested fields, Evidence; standards/ui.md 11
```

## RUL2-8

```
RULING by spec-analyst  at 2026-11-24T12:29:55Z
question: RUL2-8: Stage-1 -> stage-2 migration: which candidates must an imported field have?
decision: For each imported dossier with a ready build, candidates = one per (field, page URL, value) for every whole sentence (RUL-1) of text the providers served to that last ready stage-1 build that supports a value (App. A, stage-1 served text, i.e. non-rendered). kind and published_at null unless the stage-1 export records them; retrieved_at = researched_at; then value/status/citations by the rule (null kind = aggregator authority, so ties fall to recency, URL, provider, value). Probes derive the expected set from the mock call log of that stage-1 build. A dossier that never completed ready imports with no candidates.
reason: Stage 2 'Existing clients after an upgrade'.
spec_ref: Stage 2 Existing clients after an upgrade
```

## RUL2-9

```
RULING by spec-analyst  at 2026-11-24T12:29:55Z
question: RUL2-9: Is candidate completeness bounded by the 80-unit budget?
decision: No relaxation: R1.4 (<= 80 units) and 'every value that a page of the evidence supports ... is a candidate' both hold. Probes require every candidate the company's own corpus pages (searchable, current epoch) and its research-cited pages support, and the selected value the rule picks over the full evidence; candidates from other companies' pages that mention the company are allowed but not required.
reason: Stage 2 Candidates; stage-1 §1.2 and §9.
spec_ref: Stage 2 Candidates; stage-1 §1, §9
```

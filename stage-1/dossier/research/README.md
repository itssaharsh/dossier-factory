# dossier.research (S1-2)

`run_build(domain, *, budget=80, deadline_s=280.0, cancelled=lambda: False) -> BuildResult`
(`ok`, `spent_units`, `fields`, `calls`, `pages`). `domain` is the normalised domain. Never raises.

* `support.py`  Appendix A as pure functions (A.1 sentences, A.2 rule, A.3 phrases, A.4 formats,
  A.5 normalisation) plus RUL-2/3 markdown handling (nav bars absent; `ceo` phrase inside link text
  does not count). `supported_value(excerpt, field, domain)` is the one entry point.
* `gather.py`   every provider call goes through `web_router` (Nimble; Tavily only as a fallback
  for the domain search when Nimble keeps refusing). Budget is reserved before each call, a refused
  call (error status) is refunded, a timeout / connection failure / no-page extract keeps its units.
  Refused 5xx/429 calls are retried up to 3 times with a short wait; a provider that refuses two
  calls in a row (three after a success) is not asked again in this build.
* `decide.py`   `Evidence`: sentences of served prose -> candidates (field, value, url, excerpt).
  One value per field (own site > filing > news > aggregator > unverified research excerpt, then
  recency, then number of pages); citations are whole A.1 sentences of 1..500 chars supporting it.
* `engine.py`   plan: (1) one `fast` search whose query is exactly the domain, (2) extract own-site
  pages seen only in part, (3) cheap `lite` searches naming the company for fields still unknown,
  (4) one research run asking all six fields when fields are still unknown and 25 units remain
  (claims asserted only when their own citation supports them), (5) extract the pages that name the
  exact domain / company, best first, until fields are known or the budget is out.

A typical sample build spends about 31 units; at most 80 is enforced in `Gatherer._invoke`.

# Stage 1 rulings

Each ruling decides an ambiguity from the specification's own words. Probes follow these rulings.

## RUL-1

```
RULING by spec-analyst  at 2026-11-24T11:51:17Z
question: RUL-1: May a citation excerpt be part of a sentence (e.g. the cut-off end of a lite snippet or a truncated fast body), or several sentences?
decision: Cite only a whole A.1 sentence of the page's prose: the excerpt, with whitespace runs collapsed, must equal one complete sentence of the page's full prose. The last sentence of a truncated served text (lite snippet, nimble fast body, tavily fast content) may be cited only if it is complete in that text (ends with . ! ? plus closers) and is a whole sentence of the page; otherwise do not cite it. A research citation snippet may be cited as served when it is a single sentence and supports the value. Probe P_CITE_WHOLE checks excerpt == a whole sentence of the page prose or == a research-served snippet.
reason: §1.1 'no citation is ... reworded'; §4 'read on its own, it states that value'; Appendix A.1 defines sentences on the page's prose, and evidence is pages 'with its full text'. A fragment can state what the full sentence does not.
spec_ref: §1.1, §4 Evidence and support, App. A.1/A.2
```

## RUL-2

```
RULING by spec-analyst  at 2026-11-24T11:51:18Z
question: RUL-2: Task research policy: what is a markdown nav bar, and what does 'states nothing' mean for A.2?
decision: A markdown link is [text](target). A nav bar is 2 or more consecutive links where the gaps between them contain only whitespace and separator characters (| · • / \ > » – — - , ; :). Before applying A.2 to a sentence, every nav bar is treated as absent: it contributes no company name, no statement phrase, no negating phrase and no value. A single link inside an ordinary sentence is ordinary text: its link text counts (the (target) part never contributes a company name, phrase or value). The excerpt itself is still copied verbatim, markup included.
reason: Task dispatch: '2+ links in a row with only spaces/separators between are a nav bar and state nothing (no phrase/value read from them; a link inside an ordinary sentence is part of it)'.
spec_ref: TASK research policy; App. A.2
```

## RUL-3

```
RULING by spec-analyst  at 2026-11-24T11:51:18Z
question: RUL-3: Task research policy for ceo: when does a statement phrase inside link text not count, and what is a 'link cut at either end'?
decision: For field ceo only, statement phrases (chief executive officer, chief executive, CEO) count only outside link text. Link text is the text between [ and ](; also text after a [ with no matching ]( later in the served text (link cut at the end), and text before a ]( with no [ earlier in the served text (link cut at the start). The person's name itself may be inside link text. Company-name and ceo-phrase removal of A.4 still applies everywhere.
reason: Task dispatch: 'for a person's name the statement phrase counts only in ordinary text, not inside link text (incl. link cut at either end), the name itself may be link text'.
spec_ref: TASK research policy; App. A.3/A.4 ceo
```

## RUL-4

```
RULING by spec-analyst  at 2026-11-24T11:51:18Z
question: RUL-4: Import body with a field of the wrong JSON type (track: 1, format_version: "1", state: "x" or []) — 400 malformed_request or 422 validation_failed?
decision: Implement 422 validation_failed for any wrong/missing track, format_version or state, whatever its JSON type; 400 malformed_request only when the body does not parse or is not a JSON object. Probes require 422 for wrong values and missing fields, and accept 400 or 422 for wrong JSON types; the destination must be unchanged in every case.
reason: §10 names these cases specifically ('missing fields, wrong track/version or an invalid state give 422'); §5 says endpoint-specific errors take precedence.
spec_ref: §10, §5
```

## RUL-5

```
RULING by spec-analyst  at 2026-11-24T11:51:18Z
question: RUL-5: Is a value supported only by a page that no search returns (searchable=false) but that the service fetched by extract (e.g. a research citation URL) evidence?
decision: No. Evidence is pages some search returns for a query naming the company, plus claims of a nimble research run asking all six fields. A field supported only by a non-searchable page's other sentences (not by a research claim) must stay unknown. A research claim whose own citation supports its value is evidence even if its URL is not searchable.
reason: §4 Evidence definition; §8 'each field is known exactly when the evidence supports a value for it'.
spec_ref: §4 Evidence and support, §8 Builds
```

## RUL-6

```
RULING by spec-analyst  at 2026-11-24T11:51:18Z
question: RUL-6: Password length and email form in §6: how counted?
decision: Password length counts Unicode characters (code points), not bytes: 7 chars -> 422, 8 -> ok. Email is valid when it has exactly one @ with a non-empty local part and a non-empty domain part and no whitespace. display_name counts characters; '' or > 100 -> 422, exactly 100 ok. Emails compare exactly as given (probes do not test case variants).
reason: §6 table; the careful-tester reading of 'characters'.
spec_ref: §6
```

## RUL-7

```
RULING by spec-analyst  at 2026-11-24T11:51:18Z
question: RUL-7: Idempotency: is a key matched per user only, or per user + method + path? (key used on POST /dossiers, then on POST /dossiers/{d}/refresh)
decision: A stored key is matched per (user, method, path). The same key on a different path is an independent request: it gets the normal response and is stored for that path, never 409. 409 idempotency_key_reuse only when the same user sends the same key to the same method and path with a different body. Paths compare as sent (Acme-Robotics.test vs acme-robotics.test differ).
reason: §7: 'A replay means the same user sending the same method, the same path and the same body. The same key with the same body on a different path is a different request, not a replay, and must succeed normally.' Refresh has no body, so every refresh path request has the 'same body'.
spec_ref: §7
```

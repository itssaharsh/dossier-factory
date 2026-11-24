"""Checks of a finished dossier against the corpus, the oracle and the mock call log."""
from __future__ import annotations

from expected import expected, page_sentences
from lib import RFC3339
from oracle import FIELDS, RANGE_NAMES, supports, ws

TYPES = {"legal_name": str, "hq_city": str, "ceo": str, "founded_year": int,
         "headcount_range": str, "funding_total": int}


def check_shape(ctx, doc, tag):
    ok = isinstance(doc, dict) and set(["dossier_id", "domain", "state", "researched_at",
                                        "spent_units", "fields"]) <= set(doc)
    ctx.check(f"{tag}.keys", ok, f"doc keys {sorted(doc) if isinstance(doc, dict) else doc}")
    if not ok:
        return False
    flds = doc["fields"]
    ctx.check(f"{tag}.six_fields", isinstance(flds, dict) and sorted(flds) == sorted(FIELDS),
              f"fields {sorted(flds) if isinstance(flds, dict) else flds}")
    good = True
    for f in FIELDS:
        fv = flds.get(f) if isinstance(flds, dict) else None
        if not isinstance(fv, dict):
            good = ctx.check(f"{tag}.{f}.shape", False, repr(fv)) and good
            continue
        v, st, cits = fv.get("value"), fv.get("status"), fv.get("citations")
        if v is None:
            good = ctx.check(f"{tag}.{f}.unknown_shape", st == "unknown" and cits == [], repr(fv)) and good
        else:
            t_ok = isinstance(v, TYPES[f]) and not isinstance(v, bool)
            if f == "headcount_range":
                t_ok = t_ok and v in RANGE_NAMES
            if isinstance(v, str):
                t_ok = t_ok and v == v.strip() and v != ""
            good = ctx.check(f"{tag}.{f}.known_shape", st == "known" and isinstance(cits, list)
                             and len(cits) >= 1 and t_ok, repr(fv)[:400]) and good
    ra = doc.get("researched_at")
    ctx.check(f"{tag}.researched_at_fmt", ra is None or (isinstance(ra, str) and RFC3339.match(ra)), repr(ra))
    ctx.check(f"{tag}.spent_units_int", isinstance(doc.get("spent_units"), int)
              and not isinstance(doc.get("spent_units"), bool) and doc["spent_units"] >= 0, repr(doc.get("spent_units")))
    ctx.check(f"{tag}.dossier_id", isinstance(doc.get("dossier_id"), str) and 0 < len(doc["dossier_id"]) <= 64,
              repr(doc.get("dossier_id")))
    return good


def served_index(log):
    """(provider, url) -> list of ws-normalised served texts; research snippets separately."""
    idx, research = {}, {}
    for e in log:
        if e.get("status") != 200:
            continue
        for s in e.get("served") or []:
            u, t = s.get("url"), s.get("text") or ""
            idx.setdefault((e["provider"], u), []).append(ws(t))
            if e.get("method") == "research":
                research.setdefault((e["provider"], u), set()).add(ws(t))
    return idx, research


def check_citations(ctx, doc, domain, log, tag):
    idx, research = served_index(log)
    for f in FIELDS:
        fv = doc["fields"].get(f) or {}
        if fv.get("value") is None:
            continue
        for c in fv.get("citations") or []:
            url, ex, prov = c.get("url"), c.get("excerpt"), c.get("provider")
            if not (isinstance(url, str) and isinstance(ex, str) and prov in ("nimble", "tavily")):
                ctx.check(f"{tag}.{f}.citation_shape", False, repr(c))
                continue
            wex = ws(ex)
            served = any(wex in t for t in idx.get((prov, url), []))
            ctx.check(f"{tag}.{f}.P_CITE_SERVED", served and 1 <= len(ex) <= 500,
                      f"excerpt not served by {prov} for {url}: {ex!r}")
            whole = wex in page_sentences(ctx.corpus, url) or wex in research.get((prov, url), set())
            ctx.check(f"{tag}.{f}.P_CITE_WHOLE", whole,
                      f"not a whole prose sentence of {url} (RUL-1) / header text: {ex!r}")
            ctx.check(f"{tag}.{f}.P_CITE_SUPPORTS", supports(ex, f, fv["value"], domain),
                      f"{ex!r} does not support {fv['value']!r}")


def check_expected(ctx, doc, domain, epoch, tag):
    e = expected(ctx.corpus, domain, epoch)
    for f in FIELDS:
        v = doc["fields"][f].get("value")
        req, allowed = e["required"][f], e["allowed"][f]
        if v is None:
            ctx.check(f"{tag}.{f}.P_KNOWN_EXACT", not req,
                      f"unknown, but evidence supports {sorted(map(str, allowed))}")
        else:
            ctx.check(f"{tag}.{f}.P_KNOWN_EXACT", v in allowed,
                      f"value {v!r} not supported by evidence (allowed {sorted(map(str, allowed))})")


def check_build_log(ctx, doc, domain, window, tag, expect_calls=True):
    """window = mock log entries of exactly this build (sequential execution)."""
    cost = sum(e.get("cost", 0) for e in window)
    ctx.check(f"{tag}.P_BUDGET", cost <= 80, f"build spent {cost} units")
    ok_dom = [e for e in window if e.get("method") == "search" and e.get("status") == 200
              and e.get("query") == domain]
    if expect_calls:
        ctx.check(f"{tag}.P_DOMAIN_QUERY", len(ok_dom) == 1,
                  f"{len(ok_dom)} successful searches with query == {domain!r}; queries="
                  f"{[e.get('query') for e in window if e.get('method') == 'search']}")
    bad_ext = [e for e in window if e.get("provider") == "nimble" and e.get("method") == "extract"
               and e.get("cost") != len(e.get("urls") or [])]
    ctx.check(f"{tag}.P_NO_RENDER", not bad_ext, f"nimble extracts with render cost: {bad_ext[:1]}")
    rs = [e for e in window if e.get("method") == "research"]
    for e in rs:
        ctx.check(f"{tag}.P_RESEARCH_REQ", domain in (e.get("query") or "")
                  and bool(e.get("fields")) and set(e.get("fields")) <= set(FIELDS),
                  f"research query={e.get('query')!r} fields={e.get('fields')}")
    return cost

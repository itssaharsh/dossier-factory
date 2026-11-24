"""Stage-2 checks of a finished dossier: shape, candidates, selection rule, status,
citations, and the build's mock-log invariants. The stage-1 entry points keep their names
(check_shape, check_expected, check_citations, check_build_log) so the carried-over stage-1
probes run the stage-2 rules."""
from __future__ import annotations

from expected2 import (FIELDS, page_by_url, page_kind, page_published, page_text_sentences,
                       parse_ts, rank_key, same_value, expected_candidates)
from lib import RFC3339
from oracle import RANGE_NAMES, supports, values, ws
from expected3 import candidates3, page_true_from, parse_date
from expected4 import investor_members, origin

TYPES = {"legal_name": str, "hq_city": str, "ceo": str, "founded_year": int,
         "headcount_range": str, "funding_total": int}
CAND_KEYS = {"value", "url", "excerpt", "provider", "kind", "published_at", "retrieved_at", "selected"}


def _typed(f, v):
    ok = isinstance(v, TYPES[f]) and not isinstance(v, bool)
    if ok and f == "headcount_range":
        ok = v in RANGE_NAMES
    if ok and isinstance(v, str):
        ok = v == v.strip() and v != ""
    return ok


def check_shape(ctx, doc, tag):
    ok = isinstance(doc, dict) and {"dossier_id", "domain", "state", "researched_at",
                                    "spent_units", "fields"} <= set(doc)
    ctx.check(f"{tag}.keys", ok, f"doc keys {sorted(doc) if isinstance(doc, dict) else doc}")
    if not ok:
        return False
    flds = doc["fields"]
    ctx.check(f"{tag}.P3_SHAPE.seven_fields", isinstance(flds, dict) and list(flds) == FIELDS + ["executives", "investors"]
              if isinstance(flds, dict) else False, repr(list(flds) if isinstance(flds, dict) else flds)[:200])
    if isinstance(flds, dict):
        for f in FIELDS + ["executives", "investors"]:
            fv = flds.get(f) or {}
            ok4 = isinstance(fv, dict) and isinstance(fv.get("origins"), list) and fv.get("origins") == sorted(set(fv.get("origins") or [])) \
                and isinstance(fv.get("corroborated"), bool) and (fv.get("corroborated_since") is None or (
                    isinstance(fv.get("corroborated_since"), str) and RFC3339.match(fv["corroborated_since"]))) \
                and all(isinstance(c, dict) and isinstance(c.get("origin"), str) and c["origin"] for c in fv.get("candidates") or [])
            if fv.get("value") is None and isinstance(fv, dict):
                ok4 = ok4 and fv.get("origins") == [] and fv.get("corroborated") is False and fv.get("corroborated_since") is None
            ctx.check(f"{tag}.{f}.P4_SHAPE", ok4, repr({k: fv.get(k) for k in ("value", "origins", "corroborated", "corroborated_since")})[:300])
            ok3 = isinstance(fv, dict) and "true_from" in fv and "learned_at" in fv and (
                (fv.get("value") is None and fv.get("true_from") is None and fv.get("learned_at") is None)
                or (fv.get("value") is not None and (fv.get("true_from") is None or parse_date(fv["true_from"]) is not None)
                    and isinstance(fv.get("learned_at"), str) and RFC3339.match(fv["learned_at"])))
            ctx.check(f"{tag}.{f}.P3_SHAPE.times", ok3, repr({k: fv.get(k) for k in ("value", "true_from", "learned_at")})[:300])
            for c in (fv.get("candidates") or []) if isinstance(fv, dict) else []:
                if not (isinstance(c, dict) and "true_from" in c and "learned_at" in c
                        and (c["true_from"] is None or parse_date(c["true_from"]) is not None)
                        and isinstance(c["learned_at"], str) and RFC3339.match(c["learned_at"])
                        and (f != "executives" or c.get("title") in ("cfo", "coo", "cto"))):
                    ctx.check(f"{tag}.{f}.P3_SHAPE.candidate_times", False, repr(c)[:300])
                    break
    good = True
    for f in FIELDS:
        fv = flds.get(f) if isinstance(flds, dict) else None
        if not isinstance(fv, dict):
            good = ctx.check(f"{tag}.{f}.shape", False, repr(fv)) and good
            continue
        v, st, cits, cands = fv.get("value"), fv.get("status"), fv.get("citations"), fv.get("candidates")
        c_ok = isinstance(cands, list) and all(isinstance(c, dict) and set(c) >= CAND_KEYS for c in cands)
        good = ctx.check(f"{tag}.{f}.P2_SHAPE.candidates", c_ok, repr(cands)[:300]) and good
        if v is None:
            good = ctx.check(f"{tag}.{f}.unknown_shape", st == "unknown" and cits == [] and cands == [],
                             repr(fv)[:300]) and good
        else:
            good = ctx.check(f"{tag}.{f}.known_shape", st in ("known", "contested") and isinstance(cits, list)
                             and len(cits) >= 1 and _typed(f, v) and bool(cands), repr(fv)[:400]) and good
        if c_ok:
            for c in cands:
                t_ok = (_typed(f, c["value"]) and isinstance(c["url"], str) and isinstance(c["excerpt"], str)
                        and c["provider"] in ("nimble", "tavily", "kernel", "browserbase")
                        and c["kind"] in ("own", "filing", "news", "aggregator", None)
                        and (c["published_at"] is None or (isinstance(c["published_at"], str)
                                                           and RFC3339.match(c["published_at"])))
                        and isinstance(c["retrieved_at"], str) and RFC3339.match(c["retrieved_at"])
                        and isinstance(c["selected"], bool))
                if not t_ok:
                    good = ctx.check(f"{tag}.{f}.P2_SHAPE.candidate_types", False, repr(c)[:300]) and good
                    break
    ra = doc.get("researched_at")
    ctx.check(f"{tag}.researched_at_fmt", ra is None or (isinstance(ra, str) and RFC3339.match(ra)), repr(ra))
    ctx.check(f"{tag}.spent_units_int", isinstance(doc.get("spent_units"), int)
              and not isinstance(doc.get("spent_units"), bool) and doc["spent_units"] >= 0, repr(doc.get("spent_units")))
    ctx.check(f"{tag}.dossier_id", isinstance(doc.get("dossier_id"), str) and 0 < len(doc["dossier_id"]) <= 64)
    return good


def served_by(log, provider, url, excerpt):
    w = ws(excerpt)
    for e in log:
        if e.get("status") != 200 or e.get("provider") != provider:
            continue
        for s in e.get("served") or []:
            if s.get("url") == url and w in ws(s.get("text") or ""):
                return True
    return False


def check_rule(ctx, fv, tag, f):
    """Selection rule, selected flags, citations and status, from the candidates as given."""
    cands = fv.get("candidates") or []
    if not cands:
        ctx.check(f"{tag}.{f}.P2_STATUS", fv.get("status") == "unknown" and fv.get("value") is None
                  and fv.get("citations") == [], repr(fv)[:200])
        return
    keyed = [dict(c, published=parse_ts(c.get("published_at"))) for c in cands]
    order = sorted(range(len(keyed)), key=lambda i: rank_key(keyed[i]))
    ctx.check(f"{tag}.{f}.P2_RANK", order == list(range(len(keyed))),
              "candidates not in rank order: " + "; ".join(
                  f"{c['value']}@{c['url']}[{c['kind']},{c['published_at']},{c['provider']}]" for c in cands)[:600])
    sel = [i for i, c in enumerate(cands) if c.get("selected") is True]
    ctx.check(f"{tag}.{f}.P2_SELECT", sel == [0] and same_value(fv.get("value"), cands[0]["value"]),
              f"selected idx {sel}, value {fv.get('value')!r}, first {cands[0]['value']!r}")
    want = [{"url": c["url"], "excerpt": c["excerpt"], "provider": c["provider"]}
            for c in cands if same_value(c["value"], cands[0]["value"])]
    got = [{"url": c.get("url"), "excerpt": c.get("excerpt"), "provider": c.get("provider")}
           for c in fv.get("citations") or []]
    ctx.check(f"{tag}.{f}.P2_CITATIONS", got == want, f"citations {got} != {want}"[:600])
    distinct = []
    for c in cands:
        if not any(same_value(c["value"], d) for d in distinct):
            distinct.append(c["value"])
    st = "known" if len(distinct) == 1 else "contested"
    ctx.check(f"{tag}.{f}.P2_STATUS", fv.get("status") == st, f"status {fv.get('status')} != {st} ({distinct})")


def check_expected(ctx, doc, domain, epoch, tag, log=None):
    """Full stage-2 candidate check for a dossier whose last ready build ran at researched_at."""
    log = log if log is not None else ctx.mock.log()
    exp = expected_candidates(ctx.corpus, domain, epoch)
    built = parse_ts(doc.get("researched_at"))
    for f in FIELDS:
        fv = doc["fields"][f]
        cands = fv.get("candidates") or []
        req, allowed = exp[f]["required"], exp[f]["allowed"]
        have = {(c["url"], c["value"].strip() if isinstance(c["value"], str) else c["value"]) for c in cands}
        missing = [k for k in req if k not in have]
        ctx.check(f"{tag}.{f}.P2_CAND_COMPLETE", not missing, f"missing candidates (url, value): {missing}")
        extra = [k for k in have if k not in allowed]
        ctx.check(f"{tag}.{f}.P2_CAND_ALLOWED", not extra, f"candidates not supported by evidence page text: {extra}")
        ctx.check(f"{tag}.{f}.P2_CAND_UNIQUE", len(have) == len(cands), "two candidates for one (page, value)")
        for c in cands:
            url, ex, prov = c["url"], c["excerpt"], c["provider"]
            bad = []
            if not (1 <= len(ex) <= 500):
                bad.append("length")
            if ws(ex) not in page_text_sentences(ctx.corpus, url, epoch):
                bad.append("not a whole sentence of the page's browser text (RUL2-1/RUL-1)")
            if not supports(ex, f, c["value"], domain):
                bad.append("does not support value")
            if not served_by(log, prov, url, ex):
                bad.append(f"not served by {prov}")
            _o, pg = page_by_url(ctx.corpus, url, epoch)
            if pg is not None:
                if c["kind"] != page_kind(pg, domain):
                    bad.append(f"kind {c['kind']} != {page_kind(pg, domain)}")
                pp, cp = page_published(pg), parse_ts(c["published_at"])
                if pp != cp:
                    bad.append(f"published_at {c['published_at']} != {pg.get('published_at')}")
            if pg is not None and c.get("origin") != origin(ctx.corpus, pg, domain, epoch):
                bad.append(f"origin {c.get('origin')} != {origin(ctx.corpus, pg, domain, epoch)}")
            if pg is not None and parse_date(c.get("true_from")) != page_true_from(pg):
                bad.append(f"true_from {c.get('true_from')} != {page_true_from(pg)}")
            rt = parse_ts(c["retrieved_at"])
            if built is not None and rt != built:
                bad.append(f"retrieved_at {c['retrieved_at']} != build time {doc.get('researched_at')}")
            ctx.check(f"{tag}.{f}.P2_CAND_VALID", not bad, f"{c['value']!r}@{url}: {bad} :: {ex!r}"[:500])
        check_rule(ctx, fv, tag, f)
        if cands:
            want_o = sorted({c.get("origin") for c in cands if same_value(c["value"], fv.get("value"))})
            ctx.check(f"{tag}.{f}.P4_CORROBORATION.origins", fv.get("origins") == want_o and
                      fv.get("corroborated") is (len(want_o) >= 2), f"{fv.get('origins')} {fv.get('corroborated')} != {want_o}")
            ctx.check(f"{tag}.{f}.P3_TRUE_FROM.field", fv.get("true_from") == cands[0].get("true_from"),
                      f"field true_from {fv.get('true_from')} != selected candidate's {cands[0].get('true_from')}")
        # the selected value is what the rule picks over required + present candidates
        pool = {}
        for k, info in req.items():
            pool[k] = dict(info, provider="nimble")
        for c in cands:
            k = (c["url"], c["value"].strip() if isinstance(c["value"], str) else c["value"])
            info = allowed.get(k)
            if info:
                pool[k] = dict(info, provider=c["provider"])
        if pool:
            top = sorted(pool.values(), key=rank_key)[0]
            ctx.check(f"{tag}.{f}.P2_SELECT_ORACLE", same_value(fv.get("value"), top["value"]),
                      f"value {fv.get('value')!r}, rule picks {top['value']!r} from {top['url']}")
        else:
            ctx.check(f"{tag}.{f}.P2_SELECT_ORACLE", fv.get("value") is None, f"value {fv.get('value')!r} without evidence")
    if "executives" in doc["fields"]:
        check_executives(ctx, doc, domain, epoch, tag, log)
    if "investors" in doc["fields"]:
        check_investors(ctx, doc, domain, epoch, tag, log)


def check_executives(ctx, doc, domain, epoch, tag, log=None):
    """Executives: candidates per title (complete/valid), order, selection, citations, status, true_from."""
    log = log if log is not None else ctx.mock.log()
    fv = doc["fields"].get("executives") or {}
    cands = fv.get("candidates") or []
    exp = candidates3(ctx.corpus, domain, epoch)
    titles = ["cfo", "coo", "cto"]
    have = {(c.get("title"), c["url"], c["value"]) for c in cands}
    want = {(t, k[0], k[1]) for t in titles for k in exp[t]}
    ctx.check(f"{tag}.executives.P3_EXEC.complete", want <= have, f"missing {sorted(want - have)}")
    for c in cands:
        bad = []
        if c.get("title") not in titles:
            bad.append("title")
        elif not supports(c["excerpt"], c["title"], c["value"], domain):
            bad.append("excerpt does not support name for title")
        if ws(c["excerpt"]) not in page_text_sentences(ctx.corpus, c["url"], epoch):
            bad.append("not a whole sentence of page text")
        if not served_by(log, c["provider"], c["url"], c["excerpt"]):
            bad.append("not served")
        ctx.check(f"{tag}.executives.P3_EXEC.cand_valid", not bad, f"{c}: {bad}"[:400])
    order = [titles.index(c["title"]) for c in cands if c.get("title") in titles]
    ctx.check(f"{tag}.executives.P3_EXEC.title_order", order == sorted(order), repr(order))
    members, cits, statuses, tfs = [], [], set(), []
    for t in titles:
        tc = [c for c in cands if c.get("title") == t]
        if not tc:
            continue
        keyed = [dict(c, published=parse_ts(c.get("published_at"))) for c in tc]
        ctx.check(f"{tag}.executives.{t}.P3_EXEC.rank", [rank_key(k) for k in keyed] == sorted(rank_key(k) for k in keyed))
        ctx.check(f"{tag}.executives.{t}.P3_EXEC.selected", [c["selected"] for c in tc] == [True] + [False] * (len(tc) - 1))
        members.append({"title": t, "name": tc[0]["value"]})
        tfs.append(tc[0].get("true_from"))
        cits += [{"url": c["url"], "excerpt": c["excerpt"], "provider": c["provider"]}
                 for c in tc if same_value(c["value"], tc[0]["value"])]
        if len({c["value"].strip() for c in tc}) > 1:
            statuses.add("contested")
    if not members:
        ctx.check(f"{tag}.executives.P3_EXEC.unknown", fv.get("value") is None and fv.get("status") == "unknown"
                  and fv.get("citations") == [] and fv.get("true_from") is None, repr(fv)[:300])
        return
    ctx.check(f"{tag}.executives.P3_EXEC.value", fv.get("value") == members, f"{fv.get('value')} != {members}")
    ctx.check(f"{tag}.executives.P3_EXEC.citations", [{k: c.get(k) for k in ("url", "excerpt", "provider")}
                                                       for c in fv.get("citations") or []] == cits)
    ctx.check(f"{tag}.executives.P3_EXEC.status", fv.get("status") == ("contested" if statuses else "known"),
              f"{fv.get('status')}")
    want_tf = None if any(x is None for x in tfs) else max(tfs)
    ctx.check(f"{tag}.executives.P3_EXEC.true_from", fv.get("true_from") == want_tf, f"{fv.get('true_from')} != {want_tf}")
    per = [{c.get("origin") for c in cands if c.get("title") == m["title"] and same_value(c["value"], m["name"])} for m in members]
    want_o = sorted(set().union(*per))
    ctx.check(f"{tag}.executives.P4_CORROBORATION", fv.get("origins") == want_o
              and fv.get("corroborated") is all(len(x) >= 2 for x in per), f"{fv.get('origins')} {fv.get('corroborated')} vs {want_o} {per}")


def check_investors(ctx, doc, domain, epoch, tag, log=None):
    """Investors: candidates complete/valid (incl. origin, kind), membership, value, selected, order,
    citations, true_from, status, origins/corroborated."""
    log = log if log is not None else ctx.mock.log()
    fv = doc["fields"].get("investors") or {}
    cands = fv.get("candidates") or []
    exp = candidates3(ctx.corpus, domain, epoch)["investors"]
    have = {(c["url"], c["value"]) for c in cands}
    ctx.check(f"{tag}.investors.P4_INVESTORS.complete", set(exp) <= have, f"missing {sorted(set(exp) - have)}")
    for c in cands:
        bad = []
        names = values(c["excerpt"], "investors", domain)
        if not names or c["value"] not in names:
            bad.append("excerpt does not name this investor")
        if ws(c["excerpt"]) not in page_text_sentences(ctx.corpus, c["url"], epoch):
            bad.append("not a whole sentence of page text")
        if not served_by(log, c["provider"], c["url"], c["excerpt"]):
            bad.append("not served")
        _o, pg = page_by_url(ctx.corpus, c["url"], epoch)
        if pg is not None:
            if c.get("kind") != page_kind(pg, domain):
                bad.append(f"kind {c.get('kind')} != {page_kind(pg, domain)}")
            if c.get("origin") != origin(ctx.corpus, pg, domain, epoch):
                bad.append(f"origin {c.get('origin')} != {origin(ctx.corpus, pg, domain, epoch)}")
            if parse_date(c.get("true_from")) != page_true_from(pg):
                bad.append("true_from")
        ctx.check(f"{tag}.investors.P4_INVESTORS.cand_valid", not bad, f"{c}: {bad}"[:400])
    keyed = [dict(c, published=parse_ts(c.get("published_at"))) for c in cands]
    ctx.check(f"{tag}.investors.P4_INVESTORS.rank", [rank_key(k) for k in keyed] == sorted(rank_key(k) for k in keyed))
    infos = {(c["url"], c["value"]): {"kind": c.get("kind"), "origin": c.get("origin")} for c in cands}
    members, by = investor_members(infos)
    if not members:
        ctx.check(f"{tag}.investors.P4_INVESTORS.unknown", fv.get("value") is None and fv.get("status") == "unknown"
                  and fv.get("citations") == [] and fv.get("true_from") is None and not any(c.get("selected") for c in cands),
                  repr({k: fv.get(k) for k in ("value", "status")}))
        return
    ctx.check(f"{tag}.investors.P4_INVESTORS.value", fv.get("value") == members and fv.get("status") == "known",
              f"{fv.get('value')} {fv.get('status')} != {members}")
    ctx.check(f"{tag}.investors.P4_INVESTORS.selected", all(c.get("selected") is (c["value"] in members) for c in cands))
    cits = [{"url": c["url"], "excerpt": c["excerpt"], "provider": c["provider"]} for m in members for c in cands
            if c["value"] == m]
    ctx.check(f"{tag}.investors.P4_INVESTORS.citations", [{k: c.get(k) for k in ("url", "excerpt", "provider")}
                                                          for c in fv.get("citations") or []] == cits)
    mt = []
    for m in members:
        tfs = [parse_date(c.get("true_from")) for c in cands if c["value"] == m and c.get("true_from")]
        mt.append(min(tfs) if tfs else None)
    want_tf = None if any(x is None for x in mt) else max(mt)
    ctx.check(f"{tag}.investors.P4_INVESTORS.true_from", parse_date(fv.get("true_from")) == want_tf,
              f"{fv.get('true_from')} != {want_tf}")
    per = [{c.get("origin") for c in cands if c["value"] == m} for m in members]
    ctx.check(f"{tag}.investors.P4_CORROBORATION", fv.get("origins") == sorted(set().union(*per))
              and fv.get("corroborated") is all(len(x) >= 2 for x in per), f"{fv.get('origins')} {fv.get('corroborated')} {per}")


def check_citations(ctx, doc, domain, log, tag):
    """Stage 2: citations are checked through candidates (check_expected)."""
    return None


def check_build_log(ctx, doc, domain, window, tag, expect_calls=True):
    cost = sum(e.get("cost", 0) for e in window)
    ctx.check(f"{tag}.P_BUDGET", cost <= 80, f"build spent {cost} units")
    ok_dom = [e for e in window if e.get("method") == "search" and e.get("status") == 200
              and e.get("query") == domain]
    if expect_calls:
        ctx.check(f"{tag}.P_DOMAIN_QUERY", len(ok_dom) == 1,
                  f"{len(ok_dom)} successful searches with query == {domain!r}")
    bad_ext = [e for e in window if e.get("provider") == "nimble" and e.get("method") == "extract"
               and e.get("status") == 200 and e.get("cost") not in (len(e.get("urls") or []), 3 * len(e.get("urls") or []))]
    ctx.check(f"{tag}.P2_RENDER_COST", not bad_ext, f"nimble extract costs off-table: {bad_ext[:1]}")
    for e in [e for e in window if e.get("method") == "research"]:
        ctx.check(f"{tag}.P_RESEARCH_REQ", domain in (e.get("query") or "")
                  and bool(e.get("fields")) and set(e.get("fields")) <= set(FIELDS),
                  f"research query={e.get('query')!r} fields={e.get('fields')}")
    return cost

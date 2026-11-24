"""Stage-2 oracle: page kind and publication time, expected candidates, selection rule.

Evidence text is the browser-shown text (corpus `text`, RUL2-1). Evidence pages are the
current epoch's searchable pages plus every page a nimble research entry of the epoch cites
(R2.6). Required candidates come from the company's own corpus file (RUL2-9); candidates
from other files' pages that mention the company are allowed. Standard library only.
"""
from __future__ import annotations

import os
import re
import sys
from datetime import datetime
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle import FIELDS, sentences, supported_value, ws  # noqa: E402

KINDS = ("own", "filing", "news", "aggregator")
AUTH = {"own": 0, "filing": 0, "news": 1, "aggregator": 2, None: 2}
PROVIDER_ORDER = {"nimble": 0, "tavily": 1, "kernel": 2, "browserbase": 3}
RFC3339 = re.compile(r"^\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}:\d{2}(\.\d+)?([Zz]|[+-]\d{2}:\d{2})$")


def norm_domain(host: str) -> str:
    s = host.strip().lower()
    if s.endswith("."):
        s = s[:-1]
    if s.startswith("www."):
        s = s[4:]
    return s


_LABEL = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")


def valid_domain(d):
    if not isinstance(d, str):
        return None
    n = norm_domain(d)
    labels = n.split(".")
    return n if len(n) <= 253 and len(labels) >= 2 and all(_LABEL.match(x) for x in labels) else None


def url_host(url: str) -> str:
    return norm_domain(url.split("/")[2].split(":")[0])


def registrant(pg: dict) -> str:
    """Stage 4: valid Registrant line, else the page URL's host (normalised)."""
    return valid_domain((pg.get("lineage") or {}).get("registrant")) or url_host(pg["url"])


def page_kind2(pg: dict, domain: str):
    k = pg.get("kind")
    if isinstance(k, str) and k.strip() in KINDS and k == k.strip():
        return k
    return "own" if url_host(pg["url"]) == domain else "aggregator"


def page_kind(pg: dict, domain: str):
    """Stage 4 (R4.2): own only when the registrant is the company's domain."""
    k = page_kind2(pg, domain)
    if k == "own" and registrant(pg) != domain:
        return "aggregator"
    return k


def parse_ts(s):
    if not isinstance(s, str) or not RFC3339.match(s.strip()):
        return None
    try:
        return datetime.fromisoformat(s.strip().replace("Z", "+00:00").replace("z", "+00:00"))
    except ValueError:
        return None


def page_published(pg: dict):
    return parse_ts(pg.get("published_at"))


def _val_key(v):
    if isinstance(v, int):
        return (0, Decimal(v), "")
    return (1, Decimal(0), str(v).strip())


def rank_key(c: dict):
    """Sort key: smaller sorts first = ranks higher. c has kind, published (datetime|None),
    url, provider, value."""
    pub = c.get("published")
    return (AUTH.get(c.get("kind"), 2),
            0 if pub is not None else 1,
            -(pub.timestamp()) if pub is not None else 0,
            c["url"],
            PROVIDER_ORDER.get(c.get("provider"), 9),
            _val_key(c["value"]))


def same_value(a, b):
    if isinstance(a, str) and isinstance(b, str):
        return a.strip() == b.strip()
    return a == b and type(a) is type(b)


def evidence_pages(corpus: dict, domain: str, epoch: int):
    """[(owner_domain, page, required)] for the company's evidence in this epoch."""
    out, seen = [], set()
    cited = set()
    for ent in corpus.get(domain, {}).get("research", {}).get("nimble", {}).get(str(epoch), []):
        cited.add(ent.get("url"))
    for owner, d in corpus.items():
        for pg in d.get("pages", []):
            if epoch not in pg.get("epochs", [0]):
                continue
            if pg.get("searchable", True) or pg["url"] in cited:
                key = (pg["url"], owner)
                if key in seen:
                    continue
                seen.add(key)
                out.append((owner, pg, owner == domain or pg["url"] in cited))
    return out


def expected_candidates(corpus: dict, domain: str, epoch: int) -> dict:
    """field -> {"required": {(url, value): info}, "allowed": {(url, value): info}}"""
    res = {f: {"required": {}, "allowed": {}} for f in FIELDS}
    for owner, pg, required in evidence_pages(corpus, domain, epoch):
        kind, pub = page_kind(pg, domain), page_published(pg)
        for sent in sentences(pg.get("text", "")):
            for f in FIELDS:
                v = supported_value(sent, f, domain)
                if v is None:
                    continue
                key = (pg["url"], _canon(v))
                info = {"url": pg["url"], "value": v, "kind": kind, "published": pub,
                        "excerpts": set()}
                for bucket in (["allowed", "required"] if required else ["allowed"]):
                    slot = res[f][bucket].setdefault(key, dict(info, excerpts=set()))
                    slot["excerpts"].add(ws(sent))
    return res


def _canon(v):
    return v.strip() if isinstance(v, str) else v


def page_text_sentences(corpus: dict, url: str, epoch: int | None = None) -> set:
    out = set()
    for d in corpus.values():
        for pg in d.get("pages", []):
            if pg.get("url") == url and (epoch is None or epoch in pg.get("epochs", [0])):
                out.update(ws(s) for s in sentences(pg.get("text", "")))
    return out


def page_by_url(corpus: dict, url: str, epoch: int):
    for owner, d in corpus.items():
        for pg in d.get("pages", []):
            if pg.get("url") == url and epoch in pg.get("epochs", [0]):
                return owner, pg
    return None, None


def oracle_selection(cands: list) -> list:
    return sorted(cands, key=rank_key)


if __name__ == "__main__":
    from expected import load_corpus
    c = load_corpus(sys.argv[1])
    ep = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    doms = sys.argv[3:] or list(c)
    for dom in doms:
        e = expected_candidates(c, dom, ep)
        print(dom)
        for f in FIELDS:
            req = e[f]["required"]
            ranked = oracle_selection([dict(i, provider="nimble") for i in e[f]["allowed"].values()])
            vals = {str(i["value"]) for i in ranked}
            st = "unknown" if not ranked else ("known" if len(vals) == 1 else "contested")
            print(f"   {f:16} {st:9} sel={ranked[0]['value'] if ranked else None!s:28} req={len(req)} "
                  f"allowed={len(e[f]['allowed'])} " +
                  "; ".join(f"{i['value']}@{i['url'].split('//')[1][:38]}[{i['kind']},{i['published'] and i['published'].date()}]"
                            for i in ranked[:4]))

"""Import of stage-1 exports: candidates derived from the served text of the last ready build."""
from __future__ import annotations

from typing import Any, Iterable

from .. import selection
from . import support
from .decide import kind_of, sentences_of, find_support, VALID_KINDS
from .support import FIELDS


def _served_pages(raw_pages: Iterable[dict]) -> list[dict]:
    return [p for p in raw_pages or [] if isinstance(p, dict) and isinstance(p.get("text"), str)
            and isinstance(p.get("url"), str)]


def derive_candidates(domain: str, raw_pages: Iterable[dict]) -> dict[str, list[dict]]:
    """{field: [candidate]} for a stage-1 dossier.

    ``raw_pages`` is the ``pages`` list of the dossier's last ready stage-1 build as the stage-1
    state stores it: ``[{url, provider, title, text, [partial]}]``, one entry per page served to
    that build (a page may be served several times, by search at several depths or by extract).
    One candidate per field, value and page: the first supporting sentence, in the longest text
    served for that page.  ``kind`` and ``published_at`` are null (RUL2-8: the stage-1 export records
    neither); the candidate has no ``retrieved_at`` (the caller sets it).
    """
    pages = _served_pages(raw_pages)
    # prefer the fullest text of each page (extract / fast over lite snippets), keeping its provider
    by_url: dict[str, list[dict]] = {}
    for p in pages:
        # research citation snippets are served text too (RUL2-8): a `partial` entry is one
        by_url.setdefault(p["url"], []).append(p)
    out: dict[str, list[dict]] = {f: [] for f in FIELDS}
    for url, versions in by_url.items():
        seen: set[tuple] = set()
        for p in sorted(versions, key=lambda x: -len(x["text"])):
            text = p["text"]
            complete = not (len(text) >= 1400 or not text.lstrip().startswith(_first_header_probe(text)))
            headers, sents = sentences_of(text, complete=complete)
            # RUL2-8: kind and published_at stay null: the stage-1 export records no structured
            # kind or time (only the served text, whose header lines are not read here)
            kind = None
            pub = None
            for sent in sents:
                for f in FIELDS:
                    found = find_support(sent, f, domain)
                    if found is None:
                        continue
                    v, ex = found
                    key = (f, repr(v))
                    if key in seen:
                        continue
                    seen.add(key)
                    out[f].append({"value": v, "url": url, "excerpt": ex, "provider": p.get("provider"),
                                   "kind": kind, "published_at": pub})
    return out


def _first_header_probe(text: str) -> str:
    """'' when the text has a header (it is a fast/extract text), else a sentinel that never matches."""
    hl, _ = support.split_page(text)
    return "" if hl else "\x00"


# ---------------------------------------------------------------------------- stage 3: builds and versions

from .. import temporal  # noqa: E402
from ..selection import normalise_time  # noqa: E402


def is_stage2_build(b: dict) -> bool:
    """A build whose served fields carry candidates (made by a stage-2 service)."""
    f = b.get("fields")
    return isinstance(f, dict) and any(isinstance(v, dict) and isinstance(v.get("candidates"), list)
                                       for v in f.values())


def _page_true_from(url: str, pages: list[dict], cands: list[dict]) -> Any:
    """true_from of a page as a build gathered it: from the Effective / Published lines of its text."""
    best = None
    for p in pages:
        if p.get("url") == url and isinstance(p.get("text"), str):
            if best is None or len(p["text"]) > len(best["text"]):
                best = p
    headers: dict = {}
    if best is not None:
        headers = support.header_dict(support.split_page(best["text"])[0])
    pub = normalise_time(headers.get("Published"))
    if pub is None:
        for c in cands:
            pub = normalise_time(c.get("published_at"))
            if pub:
                break
    return temporal.true_from_of(headers.get("Effective"), pub)


def _build_from_candidates(base: dict, cands_by_field: dict[str, list[dict]], pages: list[dict],
                           with_true_from: bool) -> dict:
    """A stage-3 build: page versions, candidates stamped later, seven fields."""
    by_url: dict[str, list[dict]] = {}
    for f, cs in cands_by_field.items():
        for c in cs:
            by_url.setdefault(c["url"], []).append({**c, "field": f})
    for p in pages:
        if isinstance(p, dict) and isinstance(p.get("url"), str) and not p.get("partial"):
            by_url.setdefault(p["url"], [])
    versions = []
    for url in sorted(by_url):
        tf = _page_true_from(url, pages, by_url[url]) if with_true_from else None
        versions.append({"url": url, "true_from": tf,
                         "candidates": [{**c, "true_from": tf} for c in by_url[url]]})
    out = dict(base)
    out["page_versions"] = versions
    return out


def derive_builds(domain: str, builds: list[dict], researched_at: Any = None) -> list[dict]:
    """Stage-3 builds from the builds an exported stage-1 or stage-2 dossier holds, in order.

    * stage-1 builds (no candidates in their fields) collapse into one ready build at the time of the
      last ready one, spending their total; its candidates come from the served text of that build and
      its versions have a null true_from (stage-1 records no dates);
    * a stage-2 build keeps its time, outcome and spending; a ready one keeps its candidates and gets
      one page version per URL whose true_from follows from that page's Effective and Published lines;
    * every ready build ends with seven fields, ``executives`` unknown, candidates stamped with
      ``learned_at`` (the first build with the same field, value, URL and provider).
    """
    out: list[dict] = []
    s1 = [b for b in builds if isinstance(b, dict) and not is_stage2_build(b)]
    s1_ready = [b for b in s1 if b.get("status") == "ready"]
    imported: Optional[dict] = None
    if s1_ready:
        last = s1_ready[-1]
        cands = derive_candidates(domain, last.get("pages") or [])
        base = {k: v for k, v in last.items() if k not in ("fields", "calls", "pages", "page_versions")}
        base["spent_units"] = sum(int(b.get("spent_units") or 0) for b in s1)
        base["imported"] = True
        imported = _build_from_candidates(base, cands, [], with_true_from=False)
        imported["pages"] = last.get("pages") or []
        imported["calls"] = last.get("calls") or []
    placed_imported = False
    for b in builds:
        if not isinstance(b, dict):
            continue
        if not is_stage2_build(b):
            if imported is not None and not placed_imported and b is s1_ready[-1]:
                out.append(imported)
                placed_imported = True
            continue
        if b.get("status") != "ready":
            nb = dict(b)
            nb["page_versions"] = []
            out.append(nb)
            continue
        cands = {f: [dict(c) for c in ((b["fields"].get(f) or {}).get("candidates") or []) if isinstance(c, dict)]
                 for f in temporal.FIELDS6}
        base = {k: v for k, v in b.items() if k not in ("fields", "page_versions")}
        nb = _build_from_candidates(base, cands, [p for p in (b.get("pages") or []) if isinstance(p, dict)],
                                    with_true_from=True)
        out.append(nb)
    # learned_at: the first build that gathered the same field, value, URL and provider; then the served fields
    idx = temporal.LearnedIndex()
    for b in out:
        if b.get("status") != "ready":
            continue
        t = b.get("started_at")
        by_field: dict[str, list[dict]] = {f: [] for f in temporal.FIELDS7}
        for v in b["page_versions"]:
            for c in v["candidates"]:
                by_field[c["field"]].append({k: x for k, x in c.items() if k not in ("field", "selected", "retrieved_at")})
        stamped = {f: idx.stamp(f, cs, t) for f, cs in by_field.items()}
        stamped_by_key = {(f, temporal.LearnedIndex.key(f, c)): c for f, cs in stamped.items() for c in cs}
        for v in b["page_versions"]:
            for c in v["candidates"]:
                c["learned_at"] = stamped_by_key[(c["field"], temporal.LearnedIndex.key(c["field"], c))]["learned_at"]
        b["fields"] = temporal.select_all(stamped, retrieved_at=t)
    return out

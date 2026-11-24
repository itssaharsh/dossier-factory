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

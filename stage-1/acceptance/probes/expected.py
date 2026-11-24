"""Expected dossier per company, computed from the corpus with the Appendix A oracle.

For a company (domain) and mock epoch:
  required[f]  -> True when the field must be known: a searchable page of the company's own
                  corpus file, or a nimble research claim whose own excerpt supports exactly
                  the claimed value, supports a value.
  allowed[f]   -> set of values the field may hold: values supported by any searchable page
                  of the corpus (any company file) or by any nimble research excerpt for it.
A field that is not required and has no allowed value must be unknown (RUL-5).
Standard library only. Never reads key.json.
"""
from __future__ import annotations

import glob
import json
import os

import sys as _sys
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle import FIELDS, normalise_claim, sentences, supported_value  # noqa: E402


def load_corpus(corpus_dir: str) -> dict:
    out = {}
    for p in sorted(glob.glob(os.path.join(corpus_dir, "*.json"))):
        name = os.path.basename(p)
        if name in ("traits.json", "key.json"):
            continue
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        out[d["domain"]] = d
    return out


def served_text(pg: dict) -> str:
    """Text a search or a non-rendered extract serves: the page's static_text when the
    corpus gives one (the text before any script runs), else its text."""
    return pg.get("static_text") or pg.get("text", "")


def pages_in_epoch(corpus: dict, epoch: int):
    for dom, d in corpus.items():
        for pg in d.get("pages", []):
            if epoch in pg.get("epochs", [0]):
                yield dom, pg


def expected(corpus: dict, domain: str, epoch: int) -> dict:
    required = {f: False for f in FIELDS}
    allowed = {f: set() for f in FIELDS}
    for owner, pg in pages_in_epoch(corpus, epoch):
        if not pg.get("searchable", True):
            continue
        for sent in sentences(served_text(pg)):
            for f in FIELDS:
                v = supported_value(sent, f, domain)
                if v is not None:
                    allowed[f].add(v)
                    if owner == domain:
                        required[f] = True
    comp = corpus.get(domain, {})
    for ent in comp.get("research", {}).get("nimble", {}).get(str(epoch), []):
        f = ent.get("field")
        if f not in FIELDS:
            continue
        v = supported_value(ent.get("excerpt", ""), f, domain)
        if v is not None:
            allowed[f].add(v)
            if normalise_claim(f, ent.get("value")) == v:
                required[f] = True
    return {"required": required, "allowed": allowed}


def page_sentences(corpus: dict, url: str) -> set:
    """Whitespace-normalised sentences of every corpus page with this URL (any epoch)."""
    out = set()
    for d in corpus.values():
        for pg in d.get("pages", []):
            if pg.get("url") == url:
                for t in (pg.get("text", ""), pg.get("static_text") or ""):
                    out.update(" ".join(s.split()) for s in sentences(t))
    return out


if __name__ == "__main__":
    import sys
    c = load_corpus(sys.argv[1])
    ep = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    for dom in c:
        e = expected(c, dom, ep)
        print(dom)
        for f in FIELDS:
            print(f"   {f:16} req={e['required'][f]!s:5} allowed={sorted(map(str, e['allowed'][f]))}")

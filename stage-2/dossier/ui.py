"""Browser UI: the HTML shell for browser routes and the static assets under /ui/ (stage 2).

Everything the UI needs ships in dossier/ui/; nothing is loaded from another origin.
"""
from __future__ import annotations

import os

UI_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")

_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".png": "image/png",
    ".json": "application/json; charset=utf-8",
    ".woff2": "font/woff2",
}


class Raw:
    """A non-JSON response body."""

    def __init__(self, data: bytes, content_type: str, headers: dict | None = None):
        self.data = data
        self.content_type = content_type
        self.headers = headers or {}


def wants_html(headers) -> bool:
    accept = (headers.get("Accept") or "").lower()
    return "text/html" in accept


def shell() -> Raw:
    with open(os.path.join(UI_DIR, "index.html"), "rb") as f:
        return Raw(f.read(), _TYPES[".html"], {"Cache-Control": "no-cache"})


def asset(rel: str) -> Raw | None:
    """Serve dossier/ui/<rel>; None when absent or outside the UI folder."""
    if not rel or "\x00" in rel:
        return None
    full = os.path.realpath(os.path.join(UI_DIR, rel))
    if not full.startswith(os.path.realpath(UI_DIR) + os.sep) or not os.path.isfile(full):
        return None
    ext = os.path.splitext(full)[1].lower()
    with open(full, "rb") as f:
        return Raw(f.read(), _TYPES.get(ext, "application/octet-stream"),
                   {"Cache-Control": "no-cache"})

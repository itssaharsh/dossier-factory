"""HTTP service: routing, validation and handlers (spec §3-§8, §10, §11).

Run: python -m dossier.app   (listens on 0.0.0.0:$PORT, default 8080)
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

from . import auth, batches, idem, ui
from . import clock as clk
from . import errors
from . import temporal
from .builds import BuildManager, valid_day
from .errors import ApiError
from .store import ALL_FIELDS, FIELD_NAMES, Store, empty_fields, fresh_state, prepare_import

log = logging.getLogger("dossier")

MAX_BODY = 1024 * 1024 * 1024  # import bodies carry raw provider responses
_LABEL = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?", re.ASCII)
_DIGITS = re.compile(r"[0-9]+", re.ASCII)
_HEX = re.compile(r"[0-9A-Fa-f]{1,16}", re.ASCII)
JSON_CT = "application/json; charset=utf-8"


# ---- helpers ---------------------------------------------------------------------------
def normalise_domain(value: str) -> str:
    """§4: strip, lowercase, drop one trailing '.', drop one leading 'www.', then validate."""
    d = value.strip().lower()
    if d.endswith("."):
        d = d[:-1]
    if d.startswith("www."):
        d = d[4:]
    if not d or len(d) > 253 or not d.isascii():
        raise errors.invalid("domain is not a valid host name")
    labels = d.split(".")
    if len(labels) < 2 or not all(_LABEL.fullmatch(lab) for lab in labels):
        raise errors.invalid("domain is not a valid host name")
    return d


def parse_object(body: bytes) -> dict:
    try:
        obj = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise errors.malformed("body is not valid JSON")
    if not isinstance(obj, dict):
        raise errors.malformed("body must be a JSON object")
    return obj


def get_str(obj: dict, name: str, required: bool = True):
    if name not in obj or obj[name] is None:
        if required:
            raise errors.invalid(f"{name} is required")
        return None
    v = obj[name]
    if not isinstance(v, str):
        raise errors.malformed(f"{name} must be a string")
    return v


def int_param(qs: dict, name: str, default: int, lo: int, hi: int | None) -> int:
    if name not in qs:
        return default
    raw = qs[name][0]
    if not _DIGITS.fullmatch(raw):
        raise errors.invalid(f"{name} must be an integer")
    digits = raw.lstrip("0") or "0"
    if len(digits) > 18:  # beyond any bound; never hand Python's int() 4300+ digits
        if hi is not None:
            raise errors.invalid(f"{name} is out of range")
        return 10 ** 18  # a valid, unbounded value (offset): past every item
    v = int(digits)
    if v < lo or (hi is not None and v > hi):
        raise errors.invalid(f"{name} is out of range")
    return v


def fields_view(src: dict | None) -> dict:
    """All seven fields as served (stage 3: true_from and learned_at; executives last)."""
    fields = {}
    src = src or empty_fields()
    for n in ALL_FIELDS:
        f = src.get(n) or {}
        v = f.get("value")
        fields[n] = {"value": v, "status": f.get("status", "unknown"),
                     "true_from": f.get("true_from") if v is not None else None,
                     "learned_at": f.get("learned_at") if v is not None else None,
                     "citations": f.get("citations") or [],
                     "candidates": f.get("candidates") or [],
                     "origins": f.get("origins") or [] if v is not None else [],
                     "corroborated": bool(f.get("corroborated")) if v is not None else False,
                     "corroborated_since": f.get("corroborated_since") if v is not None else None}
    return fields


def dossier_view(st_dossier: dict) -> dict:
    return {"dossier_id": st_dossier["dossier_id"], "domain": st_dossier["domain"],
            "state": Store.dossier_state(st_dossier),
            "researched_at": st_dossier.get("researched_at"),
            "spent_units": st_dossier.get("spent_units", 0),
            "fields": fields_view(st_dossier.get("fields"))}


def ts_param(qs: dict, name: str):
    """An RFC 3339 query timestamp with an explicit offset (422 otherwise); None if absent."""
    if name not in qs:
        return None, None
    raw = qs[name][0]
    # query timestamps need the 'T' separator (a space is not accepted here)
    dt = clk.parse_rfc3339(raw) if len(raw) > 10 and raw[10] in "Tt" else None
    if dt is None:
        raise errors.invalid(f"{name} must be an RFC 3339 timestamp with an offset")
    return raw, dt


def dossier_builds(st: dict, d: dict) -> list:
    """The dossier's builds in build order (stage 3: they answer ?as_of= and /values)."""
    return [st["builds"][bid] for bid in d.get("builds") or [] if bid in st["builds"]]


def summary(st_dossier: dict) -> dict:
    return {"dossier_id": st_dossier["dossier_id"], "domain": st_dossier["domain"],
            "state": Store.dossier_state(st_dossier)}


# ---- service ---------------------------------------------------------------------------
class Service:
    def __init__(self, data_dir: str | None = None):
        self.store = Store(data_dir)
        self.builds = BuildManager(self.store)
        self._hash_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="hash")

    # Returns (status, body or None)
    def handle(self, method: str, target: str, headers, body: bytes):
        received = self.store.now()  # the request's time, read once at receipt
        parts = urlsplit(target)
        path = parts.path or "/"
        if len(path) > 1 and path.endswith("/"):
            path = path[:-1]
        segs = [unquote(s) for s in path.split("/")[1:]]
        qs = parse_qs(parts.query, keep_blank_values=True)

        route = None
        browser = method in ("GET", "HEAD")
        if browser and segs and segs[0] == "ui" and len(segs) > 1:
            body_ = ui.asset("/".join(segs[1:]))
            if body_ is None:
                raise errors.not_found("no such asset")
            return 200, body_
        if browser and (path in ("/", "/signup", "/login", "/contested")
                        or (len(segs) == 3 and segs[0] == "dossiers" and segs[2] == "evidence")
                        or (len(segs) == 2 and segs[0] == "dossiers" and ui.wants_html(headers))):
            return 200, ui.shell()
        if path == "/health":
            route = {"GET": self.health}
        elif path == "/_test/reset":
            route = {"POST": self.reset}
        elif path == "/_test/clock":
            route = {"POST": self.set_clock}
        elif path == "/_test/export":
            route = {"GET": self.export}
        elif path == "/_test/import":
            route = {"POST": self.import_}
        elif path == "/auth/signup":
            route = {"POST": self.signup}
        elif path == "/auth/login":
            route = {"POST": self.login}
        elif path == "/dossiers":
            route = {"GET": self.list_dossiers, "POST": self.create_dossier}
        elif path == "/changes":
            route = {"GET": self.changes}
        elif path == "/batches":
            route = {"POST": self.create_batch}
        elif len(segs) == 2 and segs[0] == "batches":
            route = {"GET": self.get_batch}
        elif len(segs) == 2 and segs[0] == "dossiers":
            route = {"GET": self.get_dossier}
        elif len(segs) == 3 and segs[0] == "dossiers" and segs[2] == "history":
            route = {"GET": self.history}
        elif len(segs) == 3 and segs[0] == "dossiers" and segs[2] == "values":
            route = {"GET": self.values}
        elif len(segs) == 3 and segs[0] == "dossiers" and segs[2] == "refresh":
            route = {"POST": self.refresh}
        if route is None:
            raise errors.not_found("no such route")
        fn = route.get(method)
        if fn is None:
            raise ApiError(405, "method_not_allowed", "method not allowed")
        ctx = {"headers": headers, "body": body, "segs": segs, "qs": qs,
               "raw_path": parts.path, "received": received}
        return fn(ctx)

    # ---- auth ----------------------------------------------------------------------
    def authenticate(self, ctx) -> str:
        tok = auth.bearer_token(ctx["headers"].get("Authorization"))
        if tok is None:
            raise errors.unauthenticated()
        with self.store.lock:
            rec = self.store.state["tokens"].get(auth.token_digest(tok))
            if rec is None or rec["user_id"] not in self.store.state["users"]:
                raise errors.unauthenticated()
            return rec["user_id"]

    # ---- control endpoints -----------------------------------------------------------
    def health(self, ctx):
        return 200, {"status": "ok"}

    def reset(self, ctx):
        obj = parse_object(ctx["body"])
        now_s = get_str(obj, "now")
        now = clk.parse_rfc3339(now_s)
        if now is None:
            raise errors.invalid("now must be an RFC 3339 timestamp with an offset")
        users = obj.get("users", [])
        if users is None:
            users = []
        if not isinstance(users, list):
            raise errors.malformed("users must be an array")
        seen_ids, seen_emails, clean = set(), set(), []
        for u in users:
            if not isinstance(u, dict):
                raise errors.malformed("each user must be an object")
            uid = get_str(u, "id")
            email = get_str(u, "email")
            password = get_str(u, "password")
            name = get_str(u, "display_name", required=False)
            if name is None:
                name = ""
            if not uid or len(uid) > 64 or uid in seen_ids:
                raise errors.invalid("user ids must be unique non-empty strings of at most 64 characters")
            ek = auth.email_key(email)
            if ek in seen_emails:
                raise errors.invalid("two users share an email")
            seen_ids.add(uid)
            seen_emails.add(ek)
            clean.append((uid, email, password, name))
        hashes = list(self._hash_pool.map(lambda c: auth.hash_password(c[2]), clean))
        st = fresh_state()
        at = clk.fmt(now)
        for (uid, email, _pw, name), h in zip(clean, hashes):
            st["users"][uid] = {"id": uid, "email": email, "display_name": name,
                                "password_hash": h, "created_at": at, "source": "fixture"}
            st["emails"][auth.email_key(email)] = uid
        self.store.replace(st, now)
        return 204, None

    def set_clock(self, ctx):
        obj = parse_object(ctx["body"])
        now = clk.parse_rfc3339(get_str(obj, "now"))
        if now is None:
            raise errors.invalid("now must be an RFC 3339 timestamp with an offset")
        with self.store.lock:
            if now < self.store.now():
                raise errors.invalid("now is earlier than the clock's current time")
            self.store.set_clock(now)
        return 204, None

    def export(self, ctx):
        st = self.store.export_state()
        st["provenance"] = {"service": "dossier", "stage": 4, "state_version": st["state_version"]}
        return 200, {"track": "dossier", "format_version": 1, "state": st}

    def import_(self, ctx):
        try:
            obj = json.loads(ctx["body"].decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            raise errors.malformed("body is not valid JSON")
        if not isinstance(obj, dict):
            raise errors.malformed("body must be a JSON object")  # RUL-4
        if obj.get("track") != "dossier":
            raise errors.invalid("track must be dossier")
        fv = obj.get("format_version")
        if fv != 1 or isinstance(fv, bool):
            raise errors.invalid("format_version must be 1")
        st = prepare_import(obj.get("state"))
        if st is None:
            raise errors.invalid("state is invalid")
        st = dict(st)
        st.pop("provenance", None)
        for d in st["dossiers"].values():
            d["building"] = None
            if not d.get("outcome"):
                d["outcome"] = "failed"
        self.store.replace(st, None, keep_clock=True)
        return 204, None

    # ---- signup / login ----------------------------------------------------------------
    def signup(self, ctx):
        obj = parse_object(ctx["body"])
        for n in ("email", "password", "display_name"):
            if n in obj and obj[n] is not None and not isinstance(obj[n], str):
                raise errors.malformed(f"{n} must be a string")
        email = get_str(obj, "email")
        password = get_str(obj, "password")
        name = get_str(obj, "display_name")
        if not auth.EMAIL_RE.fullmatch(email):
            raise errors.invalid("email must be of the form local@domain")
        if len(password) < 8:
            raise errors.invalid("password must be at least 8 characters")
        if not name or len(name) > 100:  # RUL-6: counted in characters
            raise errors.invalid("display_name must be 1 to 100 characters")
        ek = auth.email_key(email)
        with self.store.lock:
            if ek in self.store.state["emails"]:
                raise errors.email_taken()
        h = auth.hash_password(password)
        token = auth.new_token()
        with self.store.lock:
            st = self.store.state
            if ek in st["emails"]:
                raise errors.email_taken()
            uid, n = self.store.next_id("user", "u_", st["users"])
            at = clk.fmt(ctx["received"])
            self.store.commit([
                (("seq", "user"), n),
                (("users", uid), {"id": uid, "email": email, "display_name": name,
                                  "password_hash": h, "created_at": at, "source": "signup"}),
                (("emails", ek), uid),
                (("tokens", auth.token_digest(token)), {"user_id": uid, "created_at": at}),
            ])
        return 201, {"user_id": uid, "display_name": name, "token": token}

    def login(self, ctx):
        obj = parse_object(ctx["body"])
        for n in ("email", "password"):
            if n in obj and obj[n] is not None and not isinstance(obj[n], str):
                raise errors.malformed(f"{n} must be a string")
        email = get_str(obj, "email")
        password = get_str(obj, "password")
        with self.store.lock:
            st = self.store.state
            uid = st["emails"].get(auth.email_key(email))
            user = st["users"].get(uid) if uid else None
            h = user["password_hash"] if user else None
            gen = self.store.generation
        if h is None or not auth.verify_password(password, h):
            raise errors.unauthenticated("wrong email or password")
        token = auth.new_token()
        with self.store.lock:
            if self.store.generation != gen or uid not in self.store.state["users"]:
                raise errors.unauthenticated("wrong email or password")
            self.store.commit([(("tokens", auth.token_digest(token)),
                                {"user_id": uid, "created_at": clk.fmt(ctx["received"])})])
            name = self.store.state["users"][uid]["display_name"]
        return 200, {"user_id": uid, "display_name": name, "token": token}

    # ---- dossiers ----------------------------------------------------------------------
    def create_dossier(self, ctx):
        uid = self.authenticate(ctx)
        key_raw = ctx["headers"].get("Idempotency-Key")
        if not key_raw:
            raise errors.missing_idem()
        obj = parse_object(ctx["body"])
        key = idem.header_key(key_raw)
        canon = idem.canonical({"domain": obj["domain"]} if "domain" in obj else {})
        rid = idem.record_id(uid, key, "POST", ctx["raw_path"])
        launch = None
        with self.store.lock:
            st = self.store.state
            replay = idem.lookup(st, rid, canon)
            if replay is not None:
                return 200, replay
            if "domain" not in obj or obj["domain"] is None:
                raise errors.invalid("domain is required")
            if not isinstance(obj["domain"], str):
                raise errors.malformed("domain must be a string")
            domain = normalise_domain(obj["domain"])
            at = clk.fmt(ctx["received"])
            existing = st["dossiers"].get(domain)
            if existing is not None:
                status, resp, ops = 200, summary(existing), []
            else:
                did, n = self.store.next_id(
                    "dossier", "d_", {d["dossier_id"] for d in st["dossiers"].values()})
                dossier = {"dossier_id": did, "domain": domain, "created_at": at,
                           "outcome": None, "fields": empty_fields(), "researched_at": None,
                           "spent_units": 0, "builds": [], "building": None,
                           "history": {n: [] for n in ALL_FIELDS}, "learned": {}}
                bops, bid = self.builds.start(domain, at, dossier)
                ops = [(("seq", "dossier"), n), (("dossiers", domain), dossier)] + bops
                status = 202
                resp = {"dossier_id": did, "domain": domain, "state": "building"}
                launch = bid
            ops.append((("idem", rid), idem.make_record(uid, key, "POST", ctx["raw_path"],
                                                        canon, status, resp, at)))
            self.store.commit(ops)
            if launch:
                self.builds.launch(domain, launch)
        return status, resp

    def _new_dossier(self, st, domain: str, at: str) -> tuple[dict, list]:
        did, n = self.store.next_id("dossier", "d_", {d["dossier_id"] for d in st["dossiers"].values()})
        dossier = {"dossier_id": did, "domain": domain, "created_at": at,
                   "outcome": None, "fields": empty_fields(), "researched_at": None,
                   "spent_units": 0, "builds": [], "building": None,
                   "history": {n_: [] for n_ in ALL_FIELDS}, "learned": {}}
        return dossier, [(("seq", "dossier"), n)]

    def create_batch(self, ctx):
        uid = self.authenticate(ctx)
        key_raw = ctx["headers"].get("Idempotency-Key")
        if not key_raw:
            raise errors.missing_idem()
        obj = parse_object(ctx["body"])
        key = idem.header_key(key_raw)
        canon = batches.canonical_body(obj)
        rid = idem.record_id(uid, key, "POST", ctx["raw_path"])
        with self.store.lock:
            st = self.store.state
            replay = idem.lookup(st, rid, canon)
            if replay is not None:
                return 200, replay
            domains, budget = batches.validate(obj, normalise_domain)
            at = clk.fmt(ctx["received"])
            taken = set(st.get("batches") or {})
            batch_id, n = self.store.next_id("batch", "bt_", taken)
            batch = batches.new_batch(batch_id, uid, domains, budget, at)
            ops = [(("seq", "batch"), n)]
            launches = []
            pending = {}  # dossiers created by this request, so the build manager can see them
            for dom in domains:
                if dom in st["dossiers"]:
                    continue  # an existing dossier is not researched by the batch
                dossier, dops = self._new_dossier(st, dom, at)
                ops += dops
                # ids must stay unique within this request
                st["seq"]["dossier"] = dops[0][1]
                bops, bid = self.builds.start(dom, at, dossier, batch_id=batch_id)
                st["seq"]["build"] = bops[0][1]
                pending[dom] = dossier
                ops += [(("dossiers", dom), dossier)] + bops
                batch["builds"][dom] = bid
                launches.append((dom, bid))
            ops.append((("batches", batch_id), batch))
            # the 202 body: every new dossier is building, existing ones keep their state
            view = {"batch_id": batch_id, "state": "running" if launches else "done",
                    "budget_units": budget, "spent_units": 0,
                    "dossiers": [{"domain": dom, "state": "building" if dom in pending
                                  else Store.dossier_state(st["dossiers"][dom])} for dom in domains]}
            ops.append((("idem", rid), idem.make_record(uid, key, "POST", ctx["raw_path"], canon, 202, view, at)))
            self.store.commit(ops)
            self.builds.open_batch(batch_id, budget)
            for dom, bid in launches:
                self.builds.launch(dom, bid)
        return 202, view

    def get_batch(self, ctx):
        uid = self.authenticate(ctx)
        bid = ctx["segs"][1]
        with self.store.lock:
            st = self.store.state
            b = (st.get("batches") or {}).get(bid)
            if b is None or b.get("user_id") != uid:
                raise errors.not_found("no such batch")
            return 200, json.loads(json.dumps(batches.view(st, b, Store.dossier_state)))

    def refresh(self, ctx):
        uid = self.authenticate(ctx)
        key = idem.header_key(ctx["headers"].get("Idempotency-Key"))
        canon = idem.canonical(None)  # the body plays no part
        rid = idem.record_id(uid, key, "POST", ctx["raw_path"])
        launch = None
        with self.store.lock:
            st = self.store.state
            replay = idem.lookup(st, rid, canon)
            if replay is not None:
                return 200, replay
            domain = normalise_domain(ctx["segs"][1])
            d = st["dossiers"].get(domain)
            if d is None:
                raise errors.not_found("no dossier for this domain")
            at = clk.fmt(ctx["received"])
            ops = []
            if not d.get("building"):
                ops, launch = self.builds.start(domain, at)
            resp = {"dossier_id": d["dossier_id"], "domain": domain, "state": "building"}
            ops.append((("idem", rid), idem.make_record(uid, key, "POST", ctx["raw_path"],
                                                        canon, 202, resp, at)))
            self.store.commit(ops)
            if launch:
                self.builds.launch(domain, launch)
        return 202, resp

    def get_dossier(self, ctx):
        self.authenticate(ctx)
        domain = normalise_domain(ctx["segs"][1])
        as_of_raw, as_of = ts_param(ctx["qs"], "as_of")
        with self.store.lock:
            st = self.store.state
            d = st["dossiers"].get(domain)
            if d is None:
                raise errors.not_found("no dossier for this domain")
            if as_of is None:
                return 200, json.loads(json.dumps(dossier_view(d)))
            builds = dossier_builds(st, d)
            snap_build = temporal.ready_build_at(builds, as_of)
            if snap_build is None:
                raise errors.not_found("no build of this dossier completed ready at or before as_of")
            snap = snap_build.get("snapshot") or {}
            fields = fields_view(snap.get("fields") or snap_build.get("fields"))
            # RUL3-9: each field's true_from/learned_at are those of its latest history entry
            # at or before the snapshot build (null when none, or its value is null); values,
            # candidates and citations are exactly the snapshot's
            snap_time = clk.parse_rfc3339(snap_build.get("started_at"))
            hist = d.get("history") or {}
            for n, f in fields.items():
                h = temporal.field_as_of(hist.get(n) or [], snap_time)
                f["true_from"], f["learned_at"] = h["true_from"], h["learned_at"]
            view = {"dossier_id": d["dossier_id"], "domain": domain, "state": "ready",
                    "researched_at": snap.get("researched_at") or snap_build.get("started_at"),
                    "spent_units": temporal.spent_at(builds, as_of), "fields": fields}
            return 200, json.loads(json.dumps(view))

    def values(self, ctx):
        self.authenticate(ctx)
        domain = normalise_domain(ctx["segs"][1])
        qs = ctx["qs"]
        true_at = valid_day(qs["true_at"][0]) if "true_at" in qs else None
        if true_at is None:
            raise errors.invalid("true_at must be a YYYY-MM-DD date")
        as_of_raw, as_of = ts_param(qs, "as_of")
        with self.store.lock:
            st = self.store.state
            if as_of is None:
                as_of = self.store.now()
                as_of_raw = clk.fmt(as_of)
            d = st["dossiers"].get(domain)
            if d is None:
                raise errors.not_found("no dossier for this domain")
            builds = dossier_builds(st, d)
            if temporal.ready_build_at(builds, as_of) is None:
                raise errors.not_found("no build of this dossier completed ready at or before as_of")
            out = temporal.values_at(builds, as_of, true_at)
            return 200, json.loads(json.dumps({"domain": domain, "true_at": true_at, "as_of": as_of_raw,
                                               "fields": out}))

    def history(self, ctx):
        self.authenticate(ctx)
        domain = normalise_domain(ctx["segs"][1])
        with self.store.lock:
            d = self.store.state["dossiers"].get(domain)
            if d is None:
                raise errors.not_found("no dossier for this domain")
            hist = d.get("history") or {}
            out = {n: list(hist.get(n) or []) for n in ALL_FIELDS}
            return 200, json.loads(json.dumps({"domain": domain, "fields": out}))

    def changes(self, ctx):
        self.authenticate(ctx)
        qs = ctx["qs"]
        since = int_param(qs, "since", 0, 0, None)
        limit = int_param(qs, "limit", 50, 1, 200)
        with self.store.lock:
            feed = self.store.state.get("feed") or []
            # the feed is kept in seq order; find the first entry past `since`
            lo, hi = 0, len(feed)
            while lo < hi:
                mid = (lo + hi) // 2
                if feed[mid]["seq"] <= since:
                    lo = mid + 1
                else:
                    hi = mid
            page = feed[lo:lo + limit]
            more = lo + limit < len(feed)
            return 200, json.loads(json.dumps({"changes": page, "has_more": more}))

    def list_dossiers(self, ctx):
        self.authenticate(ctx)
        qs = ctx["qs"]
        limit = int_param(qs, "limit", 50, 1, 200)
        offset = int_param(qs, "offset", 0, 0, None)
        q = qs["q"][0].lower() if "q" in qs else ""
        with self.store.lock:
            items = []
            for domain in sorted(self.store.state["dossiers"]):
                d = self.store.state["dossiers"][domain]
                lf = (d.get("fields") or {}).get("legal_name") or {}
                legal = lf.get("value")
                if q and q not in domain and not (isinstance(legal, str) and q in legal.lower()):
                    continue
                items.append({"dossier_id": d["dossier_id"], "domain": domain,
                              "state": Store.dossier_state(d),
                              "legal_name": legal if isinstance(legal, str) else None,
                              "researched_at": d.get("researched_at"),
                              "spent_units": d.get("spent_units", 0)})
        page = items[offset:offset + limit]
        return 200, {"dossiers": page, "has_more": offset + limit < len(items)}


# ---- HTTP layer ----------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "dossier/1"
    timeout = 120  # idle keep-alive connections are closed

    def log_message(self, fmt, *args):  # quiet
        pass

    def _read_body(self) -> bytes:
        te = (self.headers.get("Transfer-Encoding") or "").lower()
        if "chunked" in te:
            chunks, total = [], 0
            while True:
                line = self.rfile.readline(65537)
                size_s = line.split(b";")[0].strip().decode("latin-1")
                if not _HEX.fullmatch(size_s):
                    self.close_connection = True
                    raise errors.malformed("bad chunk size")
                size = int(size_s, 16)
                if size == 0:
                    while self.rfile.readline(65537) not in (b"\r\n", b"\n", b""):
                        pass
                    break
                total += size
                if total > MAX_BODY:
                    raise ApiError(413, "payload_too_large", "body too large")
                chunks.append(self.rfile.read(size))
                self.rfile.readline(65537)
            return b"".join(chunks)
        cl = self.headers.get("Content-Length")
        if not cl:
            return b""
        if not _DIGITS.fullmatch(cl.strip()) or len(cl.strip()) > 12:
            self.close_connection = True
            raise errors.malformed("bad Content-Length")
        n = int(cl.strip())
        if n < 0 or n > MAX_BODY:
            self.close_connection = True
            raise ApiError(413, "payload_too_large", "body too large")
        return self.rfile.read(n)

    def _dispatch(self):
        try:
            body = self._read_body()
            status, payload = self.server.service.handle(self.command, self.path, self.headers, body)
        except ApiError as e:
            status, payload = e.status, e.body()
        except Exception:  # noqa: BLE001
            log.exception("unhandled error")
            status, payload = 500, {"error": {"code": "internal_error", "message": "internal error"}}
        self._send(status, payload)

    def send_error(self, code, message=None, explain=None):
        """http.server's own errors (bad request line, oversized headers) also get the
        JSON error body of spec §5."""
        self.close_connection = True
        codes = {400: "malformed_request", 404: "not_found", 431: "malformed_request",
                 414: "malformed_request"}
        try:
            self._send(code, {"error": {"code": codes.get(code, "malformed_request"),
                                        "message": message or "bad request"}})
        except OSError:
            pass

    def _send(self, status: int, payload):
        if isinstance(payload, ui.Raw):
            self.send_response(status)
            self.send_header("Content-Type", payload.content_type)
            self.send_header("Content-Length", str(len(payload.data)))
            for k, v in payload.headers.items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(payload.data)
            return
        if payload is None:
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", JSON_CT)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = do_HEAD = _dispatch


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 512

    def __init__(self, addr, service: Service):
        self.service = service
        super().__init__(addr, Handler)

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionError, TimeoutError)):
            return  # the client went away; nothing to answer
        log.exception("connection error from %s", client_address)


def make_server(host: str = "0.0.0.0", port: int = 8080, data_dir: str | None = None) -> Server:
    return Server((host, port), Service(data_dir))


def main() -> None:
    logging.basicConfig(level=logging.INFO, stream=sys.stderr,
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    port = int(os.environ.get("PORT") or 8080)
    data_dir = os.environ.get("DOSSIER_DATA_DIR") or "/var/lib/dossier"
    try:  # warm the research engine and its provider SDKs before serving
        from .research import engine  # noqa: F401
    except Exception:  # noqa: BLE001
        log.exception("research engine import failed")
    srv = make_server("0.0.0.0", port, data_dir)
    log.info("listening on 0.0.0.0:%d", port)
    srv.serve_forever()


if __name__ == "__main__":
    main()

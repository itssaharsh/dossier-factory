// Dossier browser app: router, session, API client and shared view helpers.
// Screens live in /ui/screens/*.js and export `render(ctx)`, which may return a cleanup function.

export const FIELDS = ["legal_name", "hq_city", "ceo", "founded_year", "headcount_range", "funding_total"];
export const FIELD_LABELS = {
  legal_name: "Legal name",
  hq_city: "Headquarters",
  ceo: "Chief executive",
  founded_year: "Founded",
  headcount_range: "Headcount",
  funding_total: "Total funding",
  executives: "Executives",
  investors: "Investors",
};
// executives (stage 3): titles in API order
export const EXEC_TITLES = ["cfo", "coo", "cto"];
export const EXEC_LABELS = { cfo: "Chief financial officer", coo: "Chief operating officer", cto: "Chief technology officer" };
export const HISTORY_TEXT = { initial: "First value", change: "Change", correction: "Correction" };
export const STATUS_TEXT = {
  known: "Known",
  contested: "Contested",
  unknown: "Unknown",
  building: "Building",
  ready: "Ready",
  failed: "Failed",
};
export const KIND_TEXT = {
  own: "Company site",
  filing: "Filing registry",
  news: "News report",
  aggregator: "Data aggregator",
};
export const PROVIDER_TEXT = { nimble: "Nimble", tavily: "Tavily", kernel: "Kernel", browserbase: "Browserbase" };

const SESSION_KEY = "dossier.session";
const REQUEST_TIMEOUT_MS = 10000;

// ---- session ------------------------------------------------------------------------------
export function getSession() {
  try {
    const s = JSON.parse(localStorage.getItem(SESSION_KEY) || "null");
    return s && typeof s.token === "string" ? s : null;
  } catch {
    return null;
  }
}
export function setSession(s) {
  localStorage.setItem(SESSION_KEY, JSON.stringify(s));
  renderNav();
}
export function clearSession() {
  localStorage.removeItem(SESSION_KEY);
  renderNav();
}

// ---- API client ---------------------------------------------------------------------------
// Resolves {status, data} for every answered request below 500. Rejects with an
// UncertainError when no answer arrived (network failure, timeout, 5xx): the request may or
// may not have taken effect.
export class UncertainError extends Error {
  constructor(message) {
    super(message);
    this.uncertain = true;
  }
}

export async function api(method, path, { body, key, auth = true, timeoutMs = REQUEST_TIMEOUT_MS } = {}) {
  const headers = { Accept: "application/json" };
  const session = getSession();
  if (auth && session) headers.Authorization = `Bearer ${session.token}`;
  if (key) headers["Idempotency-Key"] = key;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  let res;
  try {
    res = await fetch(path, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: ctrl.signal,
      cache: "no-store",
      credentials: "omit",
    });
  } catch (e) {
    throw new UncertainError("No response from the server.");
  } finally {
    clearTimeout(timer);
  }
  let data = null;
  try {
    const text = await res.text();
    data = text ? JSON.parse(text) : null;
  } catch {
    if (res.status < 500) data = null;
    else throw new UncertainError("The server's answer could not be read.");
  }
  if (res.status >= 500) throw new UncertainError(`The server answered ${res.status}.`);
  if (res.status === 401 && auth && session) {
    clearSession();
    navigate(`/login?next=${encodeURIComponent(location.pathname + location.search)}&expired=1`, { replace: true });
  }
  return { status: res.status, data };
}

export function errorMessage(data, fallback) {
  return (data && data.error && data.error.message) || fallback;
}

export function newKey() {
  if (crypto && crypto.randomUUID) return crypto.randomUUID();
  return `k-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

// A write that can be retried with the same Idempotency-Key and body after an unknown outcome.
export class RetryableWrite {
  constructor() {
    this.pending = null; // {key, method, path, body}
  }
  // Reuse the pending key when the same request is sent again; otherwise start a new one.
  prepare(method, path, body) {
    const p = this.pending;
    if (p && p.method === method && p.path === path && JSON.stringify(p.body) === JSON.stringify(body)) return p;
    this.pending = { key: newKey(), method, path, body };
    return this.pending;
  }
  async send(method, path, body) {
    const p = this.prepare(method, path, body);
    const r = await api(p.method, p.path, { body: p.body, key: p.key });
    // A definite answer (success or refusal) ends this request; the key is not reused.
    this.pending = null;
    return r;
  }
  clear() {
    this.pending = null;
  }
}

// Latest-read-wins guard: only the most recently started read may apply its result.
export function latestGuard() {
  let seq = 0;
  return {
    next() {
      seq += 1;
      return seq;
    },
    isLatest(t) {
      return t === seq;
    },
    cancel() {
      seq += 1;
    },
  };
}

// ---- domains ------------------------------------------------------------------------------
const LABEL = /^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$/;
export function normaliseDomain(input) {
  if (typeof input !== "string") return null;
  let d = input.trim().toLowerCase();
  if (d.endsWith(".")) d = d.slice(0, -1);
  if (d.startsWith("www.")) d = d.slice(4);
  if (!d || d.length > 253 || !/^[\x00-\x7f]*$/.test(d)) return null;
  const labels = d.split(".");
  if (labels.length < 2 || !labels.every((l) => LABEL.test(l))) return null;
  return d;
}

// ---- formatting ---------------------------------------------------------------------------
const nf = new Intl.NumberFormat("en-US");
export function fmtNumber(n) {
  return nf.format(n);
}
export function fmtUnits(n) {
  return `${nf.format(n)} ${n === 1 ? "unit" : "units"}`;
}
export function fmtMoney(n) {
  const full = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(n);
  if (Math.abs(n) < 1e6) return full;
  const compact = new Intl.NumberFormat("en-US", {
    style: "currency", currency: "USD", notation: "compact", compactDisplay: "long", maximumFractionDigits: 1,
  }).format(n);
  return `${compact} (${full})`;
}
export function fmtHeadcount(v) {
  if (typeof v !== "string") return String(v);
  const m = v.match(/^(\d+)-(\d+)$/);
  if (m) return `${nf.format(+m[1])}–${nf.format(+m[2])} employees`;
  const p = v.match(/^(\d+)\+$/);
  if (p) return `${nf.format(+p[1])}+ employees`;
  return `${v} employees`;
}
export function fmtValue(field, value) {
  if (value === null || value === undefined) return "";
  if (field === "funding_total" && typeof value === "number") return fmtMoney(value);
  if (field === "headcount_range") return fmtHeadcount(value);
  if (field === "founded_year") return String(value);
  if (field === "investors" && Array.isArray(value)) return value.join(", ");
  if (field === "executives" && Array.isArray(value)) {
    return value.map((m) => `${EXEC_LABELS[m.title] || m.title}: ${m.name}`).join("; ");
  }
  if (typeof value === "number") return fmtNumber(value);
  return String(value).trim();
}
// data-value: a string unchanged, an integer in plain decimal digits
export function dataValue(value) {
  if (value === null || value === undefined) return "";
  if (typeof value === "number") return Number.isInteger(value) ? BigInt(value).toString() : String(value);
  return typeof value === "string" ? value : JSON.stringify(value);
}
const dtf = new Intl.DateTimeFormat("en-GB", {
  day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "UTC", hour12: false,
});
const df = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
export function fmtDateTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${dtf.format(d)} UTC`;
}
// A YYYY-MM-DD date (true_from, true_at) for people, e.g. "1 Sep 2025".
export function fmtDay(day) {
  if (!day || !/^\d{4}-\d{2}-\d{2}$/.test(day)) return day || "";
  return df.format(new Date(`${day}T00:00:00Z`));
}
export function fmtDate(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return df.format(d);
}
// A <time> showing the people-first form with the exact API value beside it.
export function timeEl(iso, { prefix = "", exact = true } = {}) {
  return h("span", { class: "time" },
    prefix,
    h("time", { datetime: iso, title: iso }, fmtDateTime(iso)),
    exact ? h("span", { class: "raw" }, ` · ${iso}`) : null);
}

// ---- DOM helpers --------------------------------------------------------------------------
export function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "dataset") Object.assign(el.dataset, v);
      else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
      else if (k === "testid") el.setAttribute("data-testid", v);
      else if (v === true) el.setAttribute(k, "");
      else el.setAttribute(k, String(v));
    }
  }
  appendAll(el, children);
  return el;
}
function appendAll(el, children) {
  for (const c of children) {
    if (c === null || c === undefined || c === false) continue;
    if (Array.isArray(c)) appendAll(el, c);
    else if (c instanceof Node) el.appendChild(c);
    else el.appendChild(document.createTextNode(String(c)));
  }
}
export function link(href, attrs, ...children) {
  return h("a", { href, "data-link": "", ...(attrs || {}) }, ...children);
}
export function badge(status, text) {
  return h("span", { class: `badge badge-${status}` }, text ?? STATUS_TEXT[status] ?? status);
}
export function kindChip(kind) {
  if (!kind) return h("span", { class: "chip", title: "Imported from an earlier version; ranked as an aggregator" }, "Imported source");
  return h("span", { class: `chip chip-${kind}` }, KIND_TEXT[kind] || kind);
}
export function providerText(p) {
  return PROVIDER_TEXT[p] || p;
}
export function hostOf(url) {
  try {
    return new URL(url).host;
  } catch {
    return url;
  }
}
// notice(kind, title, body, actions[]): kind is error | uncertain | success | info
export function notice(kind, title, body, actions = [], attrs = {}) {
  return h("div", { class: `notice notice-${kind}`, role: kind === "error" || kind === "uncertain" ? "alert" : "status", ...attrs },
    title ? h("p", { class: "notice-title" }, title) : null,
    body ? h("p", null, body) : null,
    actions.length ? h("div", { class: "notice-actions" }, actions) : null);
}
export function loading(text = "Loading…") {
  return h("p", { class: "loading-line", role: "status" }, h("span", { class: "spinner", "aria-hidden": "true" }), text);
}
export function setBusy(button, busy, busyText) {
  if (busy) {
    button.dataset.label = button.dataset.label || button.textContent;
    button.disabled = true;
    button.setAttribute("aria-busy", "true");
    button.replaceChildren(h("span", { class: "spinner", "aria-hidden": "true" }), busyText);
  } else {
    button.disabled = false;
    button.removeAttribute("aria-busy");
    if (button.dataset.label) button.textContent = button.dataset.label;
  }
}
export function focusEl(el) {
  if (!el) return;
  if (!el.hasAttribute("tabindex") && !/^(A|BUTTON|INPUT|SELECT|TEXTAREA)$/.test(el.tagName)) el.setAttribute("tabindex", "-1");
  el.focus({ preventScroll: false });
}
export function setTitle(t) {
  document.title = t ? `${t} · Dossier` : "Dossier";
}

// ---- router -------------------------------------------------------------------------------
const ROUTES = [
  { name: "list", re: /^\/$/, module: "./screens/list.js", auth: true },
  { name: "contested", re: /^\/contested$/, module: "./screens/contested.js", auth: true },
  { name: "evidence", re: /^\/dossiers\/([^/]+)\/evidence$/, module: "./screens/evidence.js", auth: true, domain: true },
  { name: "dossier", re: /^\/dossiers\/([^/]+)$/, module: "./screens/dossier.js", auth: true, domain: true },
  { name: "signup", re: /^\/signup$/, module: "./screens/auth.js", auth: false },
  { name: "login", re: /^\/login$/, module: "./screens/auth.js", auth: false },
];

let cleanup = null;
let routeSeq = 0;

export function navigate(path, { replace = false } = {}) {
  if (replace) history.replaceState(null, "", path);
  else history.pushState(null, "", path);
  route();
}

async function route() {
  const seq = ++routeSeq;
  if (cleanup) {
    try { cleanup(); } catch { /* ignore */ }
    cleanup = null;
  }
  let path = location.pathname;
  if (path.length > 1 && path.endsWith("/")) path = path.slice(0, -1);
  const main = document.getElementById("main");
  const match = ROUTES.map((r) => ({ r, m: path.match(r.re) })).find((x) => x.m);
  renderNav(match && match.r.name);
  if (!match) {
    setTitle("Page not found");
    main.replaceChildren(h("div", { class: "empty" }, h("strong", null, "Page not found"),
      h("p", null, "There is no page at this address. ", link("/", null, "Go to the dossier list"), ".")));
    return;
  }
  const { r, m } = match;
  if (r.auth && !getSession()) {
    navigate(`/login?next=${encodeURIComponent(location.pathname + location.search)}`, { replace: true });
    return;
  }
  const params = {};
  if (r.domain) {
    let raw;
    try { raw = decodeURIComponent(m[1]); } catch { raw = m[1]; }
    params.rawDomain = raw;
    params.domain = normaliseDomain(raw);
    if (params.domain && params.domain !== raw) {
      const canonical = r.name === "evidence" ? `/dossiers/${params.domain}/evidence` : `/dossiers/${params.domain}`;
      history.replaceState(null, "", canonical + location.search);
    }
  }
  main.replaceChildren(loading());
  let mod;
  try {
    mod = await import(r.module);
  } catch (e) {
    if (seq !== routeSeq) return;
    main.replaceChildren(notice("error", "This screen could not be loaded.", "Check your connection and reload the page.",
      [h("button", { class: "btn btn-quiet btn-small", type: "button", onclick: () => location.reload() }, "Reload page")]));
    return;
  }
  if (seq !== routeSeq) return;
  const root = h("div", { class: "screen" });
  main.replaceChildren(root);
  const ret = mod.render({ root, params, query: new URLSearchParams(location.search), route: r.name });
  cleanup = typeof ret === "function" ? ret : null;
  window.scrollTo(0, 0);
}

function renderNav(active) {
  const s = getSession();
  const inEl = document.getElementById("nav-signed-in");
  const userEl = document.getElementById("nav-user");
  const outEl = document.getElementById("nav-signed-out");
  if (!inEl) return;
  inEl.hidden = !s;
  userEl.hidden = !s;
  outEl.hidden = !!s;
  document.getElementById("current-user-name").textContent = s ? s.display_name : "";
  for (const a of document.querySelectorAll("[data-nav]")) {
    if (active && a.dataset.nav === active) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
}

function onClick(e) {
  if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  const a = e.target.closest("a[data-link]");
  if (!a || a.target === "_blank") return;
  const url = new URL(a.href, location.href);
  if (url.origin !== location.origin) return;
  e.preventDefault();
  navigate(url.pathname + url.search);
}

function start() {
  document.addEventListener("click", onClick);
  window.addEventListener("popstate", route);
  window.addEventListener("storage", (e) => {
    if (e.key === SESSION_KEY) renderNav();
  });
  document.getElementById("logout-button").addEventListener("click", () => {
    clearSession();
    navigate("/login?signed_out=1");
  });
  route();
}

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
else start();

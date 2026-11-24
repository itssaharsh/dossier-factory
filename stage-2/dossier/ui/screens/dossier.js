// /dossiers/{domain} — one dossier: state, six fields with values, status and citations,
// refresh and reload. While building, reads again every 1.5 s; the latest read always wins.
import {
  api, badge, dataValue, errorMessage, FIELDS, FIELD_LABELS, fmtDate, fmtUnits, fmtValue, focusEl, h, hostOf,
  kindChip, latestGuard, link, loading, notice, providerText, RetryableWrite, setBusy, setTitle, timeEl,
  UncertainError,
} from "../app.js";

const POLL_MS = 1500;

function sameValue(a, b) {
  const ca = typeof a === "string" ? a.trim() : a;
  const cb = typeof b === "string" ? b.trim() : b;
  return JSON.stringify(ca) === JSON.stringify(cb);
}

function shortUrl(url) {
  try {
    const u = new URL(url);
    const path = u.pathname === "/" ? "" : u.pathname;
    return `${u.host}${path}`;
  } catch {
    return url;
  }
}

function sourceLine(c, { withLink = true } = {}) {
  return h("div", { class: "source" },
    withLink ? h("a", { href: c.url, rel: "noopener noreferrer", target: "_blank", title: c.url }, shortUrl(c.url)) : null,
    c.kind !== undefined ? kindChip(c.kind) : null,
    c.published_at ? h("span", null, `Published ${fmtDate(c.published_at)}`)
      : c.kind !== undefined ? h("span", null, "No publication date") : null,
    h("span", null, `via ${providerText(c.provider)}`));
}

function fieldCard(name, f, pending) {
  const status = f.status || "unknown";
  const cands = Array.isArray(f.candidates) ? f.candidates : [];
  const cits = Array.isArray(f.citations) ? f.citations : [];
  const label = FIELD_LABELS[name];
  const kids = [
    h("div", { class: "field-top" },
      h("h3", { class: "field-label", id: `label-${name}` }, label),
      badge(status)),
  ];
  if (f.value !== null && f.value !== undefined) {
    kids.push(h("p", { class: "field-value", "data-testid": `field-value-${name}`, "data-value": dataValue(f.value), title: dataValue(f.value) },
      fmtValue(name, f.value)));
  } else {
    kids.push(h("p", { class: "field-value-none" }, pending
      ? "Waiting for research — no value yet."
      : "Not found — no source in the evidence states this."));
  }
  if (status === "contested") {
    const others = [];
    for (const c of cands) {
      if (sameValue(c.value, f.value)) continue;
      let entry = others.find((o) => sameValue(o.value, c.value));
      if (!entry) {
        entry = { value: c.value, sources: [] };
        others.push(entry);
      }
      entry.sources.push(c);
    }
    const distinct = others.length + 1;
    kids.push(h("p", { class: "contested-marker", "data-testid": `field-contested-${name}` },
      `Sources disagree: ${distinct} different values. The value shown ranks highest by source authority and recency.`));
    kids.push(h("div", { class: "alternatives" },
      h("h4", null, others.length === 1 ? "Competing value" : "Competing values"),
      h("ul", null, others.map((o) => h("li", null,
        h("span", { class: "alt-value", "data-value": dataValue(o.value) }, fmtValue(name, o.value)),
        h("ul", { class: "alt-sources" }, o.sources.map((c) => h("li", null,
          h("q", { class: "small" }, c.excerpt), sourceLine(c)))))))));
  }
  // citations, in API order, with provenance from the matching candidate
  const citList = h("ol", { class: "citations", "data-testid": `field-citations-${name}`, "aria-label": `Citations for ${label}` },
    cits.map((c, i) => {
      const cand = cands.find((x) => x.url === c.url && x.excerpt === c.excerpt && x.provider === c.provider)
        || cands.find((x) => x.url === c.url) || {};
      return h("li", { class: "citation", "data-testid": `citation-${name}-${i + 1}`, "data-provider": c.provider },
        h("blockquote", { cite: c.url }, c.excerpt),
        sourceLine({ ...c, kind: cand.kind, published_at: cand.published_at }));
    }));
  if (cits.length) {
    kids.push(h("div", { class: "cites" },
      h("p", { class: "small muted" }, cits.length === 1 ? "1 citation" : `${cits.length} citations`),
      citList));
  } else {
    kids.push(citList);
  }
  return h("article", { class: "field-card", "data-testid": `field-${name}`, "data-status": status, "aria-labelledby": `label-${name}` }, kids);
}

export function render({ root, params }) {
  const domain = params.domain;
  setTitle(domain || "Dossier");
  let alive = true;
  let last = null;           // last dossier shown
  let pollTimer = null;
  const guard = latestGuard();
  const writer = new RetryableWrite();

  const crumbs = h("p", { class: "crumbs" }, link("/", null, "Dossiers"), " / ", domain || params.rawDomain);
  const title = h("h1", { "data-testid": "dossier-domain" }, domain || params.rawDomain);
  const legal = h("p", { class: "lead" });
  const meta = h("div", { class: "dossier-meta" });
  const banner = h("div", { "aria-live": "polite" });
  const outcome = h("div", { "aria-live": "polite" });
  const readStatus = h("span", { class: "small muted", role: "status" });
  const refreshBtn = h("button", { type: "button", class: "btn btn-primary", "data-testid": "dossier-refresh" }, "Refresh research");
  const reloadBtn = h("button", { type: "button", class: "btn btn-quiet", "data-testid": "dossier-reload" }, "Reload");
  const evidenceLink = link(`/dossiers/${domain}/evidence`, { class: "btn btn-secondary", "data-testid": "dossier-evidence-link" }, "All evidence");
  const actions = h("div", { class: "actions" }, refreshBtn, reloadBtn, evidenceLink, readStatus);
  const summary = h("p", { class: "muted small" });
  const body = h("div", { class: "dossier-body" }, loading("Loading dossier…"));

  root.append(h("div", { class: "dossier-head" }, crumbs,
    h("div", { class: "dossier-title-row" }, title), legal, meta, actions, outcome, banner), summary, body);

  function setReadStatus(text) {
    readStatus.replaceChildren(text ? h("span", { class: "spinner", "aria-hidden": "true" }) : "", text ? ` ${text}` : "");
  }

  function showNotFound(text) {
    last = null;
    stopPolling();
    meta.replaceChildren();
    legal.textContent = "";
    banner.replaceChildren();
    summary.textContent = "";
    refreshBtn.hidden = true;
    evidenceLink.hidden = true;
    reloadBtn.textContent = "Check again";
    body.replaceChildren(h("div", { class: "empty", "data-testid": "dossier-not-found" },
      h("strong", null, "No dossier for this domain"),
      h("p", null, text, " ", link("/", null, "Go to the dossier list"), " to research it.")));
  }

  function show(d) {
    last = d;
    refreshBtn.hidden = false;
    evidenceLink.hidden = false;
    reloadBtn.textContent = "Reload";
    const lf = d.fields && d.fields.legal_name;
    legal.textContent = lf && lf.value ? lf.value : "";
    meta.replaceChildren(
      h("span", null, "State ", h("span", { class: `badge badge-${d.state}`, "data-testid": "dossier-state" }, d.state)),
      h("span", null, "Spent ", h("strong", { "data-testid": "dossier-spent", "data-units": String(d.spent_units) }, fmtUnits(d.spent_units))),
      d.researched_at
        ? h("span", { "data-testid": "dossier-researched-at" }, "Researched ", timeEl(d.researched_at))
        : h("span", null, "Not researched yet"),
      h("span", null, "ID ", h("span", { class: "mono" }, d.dossier_id)));
    if (d.state === "building") {
      banner.replaceChildren(notice("info", "Research in progress.",
        d.researched_at
          ? "Showing the fields of the last completed research. This page checks for the new results every 2 seconds."
          : "This page checks for results every 2 seconds and shows them as soon as research completes."));
    } else if (d.state === "failed") {
      banner.replaceChildren(notice("error", "The last research failed.",
        d.researched_at
          ? "No provider answered. The fields below are from the last research that completed. Refresh to try again."
          : "No provider answered, so no values were found. Refresh to try again."));
    } else {
      banner.replaceChildren();
    }
    const counts = { known: 0, contested: 0, unknown: 0 };
    for (const n of FIELDS) counts[(d.fields[n] && d.fields[n].status) || "unknown"] += 1;
    summary.textContent = `${counts.known} known · ${counts.contested} contested · ${counts.unknown} unknown`;
    body.replaceChildren(h("div", { class: "fields" }, FIELDS.map((n) => fieldCard(n, d.fields[n] || { status: "unknown", value: null, citations: [], candidates: [] },
      d.state === "building" && !d.researched_at))));
    if (d.state === "building") startPolling();
    else stopPolling();
  }

  async function read({ manual = false } = {}) {
    if (!domain) return;
    const t = guard.next();
    if (manual) setReadStatus("Reloading…");
    let r;
    try {
      r = await api("GET", `/dossiers/${encodeURIComponent(domain)}`);
    } catch (e) {
      if (!alive || !guard.isLatest(t)) return;
      setReadStatus("");
      const retry = h("button", { type: "button", class: "btn btn-secondary btn-small", onclick: () => read({ manual: true }) }, "Try again");
      if (last) {
        banner.replaceChildren(notice("error", "Could not reload the dossier.", "No answer from the server. The values below may be out of date.", [retry]));
      } else {
        body.replaceChildren(notice("error", "The dossier could not be loaded.", "No answer from the server. Check your connection and try again.", [retry]));
      }
      return;
    }
    if (!alive || !guard.isLatest(t)) return; // an older read never overwrites a newer one
    setReadStatus("");
    if (r.status === 200) show(r.data);
    else if (r.status === 404) showNotFound(`There is no dossier for ${domain} yet.`);
    else if (r.status === 422) showNotFound(`“${params.rawDomain}” is not a valid domain.`);
    else if (r.status !== 401) {
      body.replaceChildren(notice("error", "The dossier could not be loaded.", errorMessage(r.data, `The server answered ${r.status}.`)));
    }
  }

  function startPolling() {
    if (pollTimer) return;
    pollTimer = setInterval(() => read(), POLL_MS);
  }
  function stopPolling() {
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = null;
  }

  let refreshing = false;
  async function refresh() {
    if (refreshing || !domain) return;
    refreshing = true;
    setBusy(refreshBtn, true, "Starting refresh…");
    outcome.replaceChildren();
    try {
      const r = await writer.send("POST", `/dossiers/${encodeURIComponent(domain)}/refresh`, undefined);
      if (!alive) return;
      if (r.status === 202 || r.status === 200) {
        outcome.replaceChildren(notice("success", "Refresh started.", "New research is running; the fields update when it completes."));
        if (last) show({ ...last, state: "building" });
        await read();
        startPolling();
        return;
      }
      if (r.status === 401) return;
      const msg = r.status === 404
        ? `There is no dossier for ${domain}. It may have been removed.`
        : errorMessage(r.data, `The server refused the refresh (${r.status}).`);
      const box = notice("error", "Refresh was not started.", msg, [], { "data-testid": "refresh-error" });
      outcome.replaceChildren(box);
      focusEl(box);
    } catch (e) {
      if (!alive) return;
      if (!(e instanceof UncertainError)) throw e;
      const retry = h("button", { type: "button", class: "btn btn-secondary btn-small", onclick: refresh }, "Retry refresh");
      const box = notice("uncertain", "We could not confirm whether the refresh started.",
        "The answer to your request was lost. Retrying is safe: it repeats the same request and starts at most one build.",
        [retry], { "data-testid": "refresh-uncertain" });
      outcome.replaceChildren(box);
      focusEl(box);
    } finally {
      refreshing = false;
      if (alive) setBusy(refreshBtn, false);
    }
  }

  refreshBtn.addEventListener("click", refresh);
  reloadBtn.addEventListener("click", () => read({ manual: true }));

  if (!domain) {
    showNotFound(`“${params.rawDomain}” is not a valid domain.`);
    reloadBtn.hidden = true;
  } else {
    read();
  }
  focusEl(title);
  return () => {
    alive = false;
    stopPolling();
    guard.cancel();
  };
}

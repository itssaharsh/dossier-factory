// /dossiers/{domain} — one dossier: state, six fields with values, status and citations,
// refresh and reload. While building, reads again every 1.5 s; the latest read always wins.
import {
  api, badge, dataValue, errorMessage, EXEC_LABELS, EXEC_TITLES, FIELDS, FIELD_LABELS, fmtDate, fmtDateTime, fmtDay,
  fmtUnits, fmtValue, focusEl, h, hostOf, HISTORY_TEXT, kindChip, latestGuard, link, loading, notice, providerText,
  RetryableWrite, setBusy, setTitle, timeEl, UncertainError,
} from "../app.js";

// "True from 1 Sep 2025 · Learned 1 Mar 2026, 09:00 UTC" for a selected value (stage 3)
function timesLine(f) {
  if (f.value === null || f.value === undefined) return null;
  if (f.true_from === undefined && f.learned_at === undefined) return null;
  return h("p", { class: "times small muted" },
    h("span", null, "True from ", f.true_from ? h("time", { datetime: f.true_from }, fmtDay(f.true_from)) : "an unknown date"),
    f.learned_at ? h("span", null, " · Learned ", h("time", { datetime: f.learned_at, title: f.learned_at }, fmtDateTime(f.learned_at))) : null);
}

// Executives (stage 3): one row per title with a selected person, competing names, sources.
// Shown with its own markup: the stage-2 data-testids name only the six fields.
// Stage 4: the independent origins behind the selected value, and since when it is corroborated.
function originsLine(f) {
  if (!Array.isArray(f.origins) || f.value === null || f.value === undefined) return null;
  const n = f.origins.length;
  return h("div", { class: `origins ${f.corroborated ? "origins-yes" : "origins-no"}` },
    h("span", { class: `chip ${f.corroborated ? "chip-corroborated" : "chip-single"}` },
      f.corroborated ? "Corroborated" : (n === 1 ? "Single source" : "No independent source")),
    h("span", { class: "small" },
      n ? `${n} independent ${n === 1 ? "origin" : "origins"}: ` : "", n ? h("span", { class: "mono" }, f.origins.join(", ")) : null,
      f.corroborated_since ? ` · corroborated since ${fmtDateTime(f.corroborated_since)}` : ""));
}

// Stage 4: investors — members (an own/filing page, or two independent origins) and names
// the evidence mentions that are not (yet) members, each with its sources.
function investorsCard(f, pending) {
  const status = f.status || "unknown";
  const cands = Array.isArray(f.candidates) ? f.candidates : [];
  const members = Array.isArray(f.value) ? f.value : [];
  const byName = new Map();
  for (const c of cands) {
    if (!byName.has(c.value)) byName.set(c.value, []);
    byName.get(c.value).push(c);
  }
  const row = (name, isMember) => h("li", { class: "exec-row", "data-investor": name },
    h("p", { class: "exec-name" }, name, " ", isMember
      ? h("span", { class: "chip chip-corroborated" }, "Member")
      : h("span", { class: "chip chip-single" }, "Not confirmed")),
    h("ol", { class: "citations" }, (byName.get(name) || []).map((c) => h("li", { class: "citation", "data-provider": c.provider },
      h("blockquote", { cite: c.url }, c.excerpt), sourceLine(c),
      c.origin ? h("p", { class: "small muted" }, "Origin ", h("span", { class: "mono" }, c.origin)) : null))));
  const others = [...byName.keys()].filter((n) => !members.includes(n)).sort();
  return h("article", { class: "field-card exec-card", "data-field": "investors", "data-field-status": status, "aria-labelledby": "label-investors" },
    h("div", { class: "field-top" },
      h("h3", { class: "field-label", id: "label-investors" }, FIELD_LABELS.investors),
      badge(status)),
    members.length ? h("ul", { class: "exec-list" }, members.map((n) => row(n, true)))
      : h("p", { class: "field-value-none" }, pending ? "Waiting for research — no value yet."
        : "No investor is stated by a company or filing page, or by two independent sources."),
    originsLine(f),
    others.length ? h("div", { class: "alternatives" },
      h("h4", null, others.length === 1 ? "Also mentioned (not confirmed)" : "Also mentioned (not confirmed)"),
      h("ul", { class: "exec-list" }, others.map((n) => row(n, false)))) : null,
    timesLine(f));
}

function executivesCard(f, pending) {
  const status = f.status || "unknown";
  const cands = Array.isArray(f.candidates) ? f.candidates : [];
  const cits = Array.isArray(f.citations) ? f.citations : [];
  const members = Array.isArray(f.value) ? f.value : [];
  const rows = EXEC_TITLES.map((title) => {
    const tc = cands.filter((c) => c.title === title);
    const member = members.find((m) => m.title === title);
    if (!member && !tc.length) return null;
    // competing names of this title, each with every source that states it (ui.md rule 10)
    const others = [];
    for (const c of tc) {
      if (member && sameValue(c.value, member.name)) continue;
      let entry = others.find((o) => sameValue(o.value, c.value));
      if (!entry) {
        entry = { value: c.value, sources: [] };
        others.push(entry);
      }
      entry.sources.push(c);
    }
    // the selected member's citations (citations of this title's candidates with its name)
    const mc = member ? cits.filter((c) => tc.some((x) => x.url === c.url && x.excerpt === c.excerpt && sameValue(x.value, member.name))) : [];
    return h("li", { class: "exec-row", "data-title": title },
      h("p", { class: "exec-title" }, EXEC_LABELS[title], " ", h("span", { class: "mono muted" }, title)),
      member ? h("p", { class: "exec-name" }, member.name) : h("p", { class: "field-value-none" }, "No selected person"),
      mc.length ? h("ol", { class: "citations" }, mc.map((c) => {
        const cand = tc.find((x) => x.url === c.url && x.excerpt === c.excerpt) || {};
        return h("li", { class: "citation", "data-provider": c.provider },
          h("blockquote", { cite: c.url }, c.excerpt),
          sourceLine({ ...c, kind: cand.kind, published_at: cand.published_at }));
      })) : null,
      others.length ? h("p", { class: "contested-marker" },
        `Sources disagree: ${others.length + (member ? 1 : 0)} different names for this title. The name shown ranks highest by source authority and recency.`) : null,
      others.length ? h("div", { class: "alternatives" },
        h("h4", null, others.length === 1 ? "Competing name" : "Competing names"),
        h("ul", null, others.map((o) => h("li", null,
          h("span", { class: "alt-value", "data-value": o.value }, o.value),
          h("ul", { class: "alt-sources" }, o.sources.map((c) => h("li", null,
            h("q", { class: "small" }, c.excerpt), sourceLine(c)))))))) : null);
  }).filter(Boolean);
  return h("article", { class: "field-card exec-card", "data-field": "executives", "data-field-status": status, "aria-labelledby": "label-executives" },
    h("div", { class: "field-top" },
      h("h3", { class: "field-label", id: "label-executives" }, FIELD_LABELS.executives),
      badge(status)),
    rows.length ? h("ul", { class: "exec-list" }, rows)
      : h("p", { class: "field-value-none" }, pending ? "Waiting for research — no value yet." : "No chief financial, operating or technology officer found in the evidence."),
    originsLine(f),
    timesLine(f));
}

function historyEntry(field, e) {
  const value = e.value === null || e.value === undefined ? "No value" : fmtValue(field, e.value);
  return h("li", { class: "history-entry" },
    h("div", { class: "history-head" },
      h("span", { class: `chip chip-history-${e.type}` }, HISTORY_TEXT[e.type] || e.type),
      h("strong", null, value)),
    h("p", { class: "small muted" },
      e.true_from ? `True from ${fmtDay(e.true_from)}` : "True from an unknown date",
      e.learned_at ? ` · Learned ${fmtDateTime(e.learned_at)}` : "",
      Array.isArray(e.citations) && e.citations.length ? ` · ${e.citations.length} ${e.citations.length === 1 ? "source" : "sources"}` : ""));
}

function historySection(hist) {
  const fields = (hist && hist.fields) || {};
  const names = [...FIELDS, "executives", "investors"].filter((n) => Array.isArray(fields[n]) && fields[n].length);
  if (!names.length) {
    return h("div", { class: "empty" }, h("strong", null, "No history yet"),
      h("p", null, "Each field records its first value and every later change or correction once research completes."));
  }
  return h("div", { class: "history-grid" }, names.map((n) =>
    h("section", { class: "history-field card", "aria-labelledby": `hist-${n}` },
      h("h3", { id: `hist-${n}` }, FIELD_LABELS[n]),
      h("ol", { class: "history-list", reversed: true }, fields[n].slice().reverse().map((e) => historyEntry(n, e))))));
}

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
  const tl = timesLine(f);
  if (tl) kids.push(tl);
  const ol = originsLine(f);
  if (ol) kids.push(ol);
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
  const historySlot = h("div", { class: "history-slot" }, loading("Loading history…"));
  const histGuard = latestGuard();
  async function loadHistory() {
    if (!domain) return;
    const t = histGuard.next();
    let r;
    try {
      r = await api("GET", `/dossiers/${encodeURIComponent(domain)}/history`);
    } catch {
      if (alive && histGuard.isLatest(t)) historySlot.replaceChildren(notice("error", "The history could not be loaded.", "No answer from the server. Reload to try again."));
      return;
    }
    if (!alive || !histGuard.isLatest(t)) return;
    if (r.status === 200) historySlot.replaceChildren(historySection(r.data));
    else if (r.status !== 401) historySlot.replaceChildren(notice("error", "The history could not be loaded.", errorMessage(r.data, `The server answered ${r.status}.`)));
  }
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
    const pending = d.state === "building" && !d.researched_at;
    body.replaceChildren(
      h("div", { class: "fields" }, FIELDS.map((n) => fieldCard(n, d.fields[n] || { status: "unknown", value: null, citations: [], candidates: [] }, pending)),
        d.fields.executives ? executivesCard(d.fields.executives, pending) : null,
        d.fields.investors ? investorsCard(d.fields.investors, pending) : null),
      h("section", { class: "section", "aria-labelledby": "history-title" },
        h("div", { class: "section-head" }, h("h2", { id: "history-title" }, "Change history"),
          h("p", { class: "small muted" }, "Newest first. A correction replaces a value with one true from the same date or earlier.")),
        historySlot));
    loadHistory();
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
    histGuard.cancel();
  };
}

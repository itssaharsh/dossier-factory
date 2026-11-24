// /contested — every contested field of every dossier: the selected value, and every competing
// value with the sources that state it, with a link to that dossier's evidence.
import {
  api, dataValue, errorMessage, FIELDS, FIELD_LABELS, fmtValue, focusEl, h, hostOf, kindChip, latestGuard, link,
  loading, notice, providerText, setTitle,
} from "../app.js";

const PAGE = 200;
const CONCURRENCY = 6;

function same(a, b) {
  const ca = typeof a === "string" ? a.trim() : a;
  const cb = typeof b === "string" ? b.trim() : b;
  return JSON.stringify(ca) === JSON.stringify(cb);
}

async function listAll() {
  const items = [];
  for (let offset = 0; ; offset += PAGE) {
    const r = await api("GET", `/dossiers?limit=${PAGE}&offset=${offset}`);
    if (r.status !== 200) return r;
    items.push(...r.data.dossiers);
    if (!r.data.has_more) return { status: 200, data: items };
  }
}

async function readEach(domains, onProgress) {
  const out = [];
  let next = 0;
  let failed = 0;
  async function worker() {
    while (next < domains.length) {
      const i = next++;
      try {
        const r = await api("GET", `/dossiers/${encodeURIComponent(domains[i])}`);
        if (r.status === 200) out[i] = r.data;
        else if (r.status !== 404) failed += 1;
      } catch {
        failed += 1;
      }
      onProgress(i + 1);
    }
  }
  await Promise.all(Array.from({ length: Math.min(CONCURRENCY, domains.length) }, worker));
  return { dossiers: out.filter(Boolean), failed };
}

function distinctValues(cands) {
  const groups = [];
  for (const c of cands) {
    let g = groups.find((x) => same(x.value, c.value));
    if (!g) {
      g = { value: c.value, sources: [] };
      groups.push(g);
    }
    g.sources.push(c);
  }
  return groups;
}

function valueText(field, v) {
  const pretty = fmtValue(field, v);
  const exact = dataValue(v);
  return h("span", { class: "alt-value" }, h("strong", null, pretty), pretty !== exact ? h("span", { class: "raw" }, ` · ${exact}`) : null);
}

function groupItem(field, f, g) {
  const sources = g.sources.map((c) => h("li", { class: "source" },
    kindChip(c.kind), h("span", null, hostOf(c.url)), h("span", null, `via ${providerText(c.provider)}`)));
  return h("li", null,
    valueText(field, g.value),
    same(g.value, f.value) ? h("span", { class: "badge badge-known" }, "Selected") : null,
    h("ul", { class: "alt-sources" }, sources));
}

function item(d, field) {
  const f = d.fields[field];
  const groups = distinctValues(f.candidates || []);
  return h("li", {
    class: "list-item contested-item",
    "data-testid": `contested-item-${d.domain}-${field}`,
    "data-value": dataValue(f.value),
  },
    h("div", { class: "contested-head" },
      h("h2", null, d.domain),
      h("p", { class: "small muted" }, FIELD_LABELS[field], " · ", h("span", { class: "mono" }, field))),
    h("p", null, "Selected: ", valueText(field, f.value)),
    h("p", { class: "small muted" }, `${groups.length} different values from ${(f.candidates || []).length} sources`),
    h("ul", { class: "alt-sources" }, groups.map((g) => groupItem(field, f, g))),
    link(`/dossiers/${d.domain}/evidence`, { class: "btn btn-secondary btn-small", "aria-label": `Compare the evidence for ${d.domain}` }, "Compare the evidence"));
}

export function render({ root }) {
  setTitle("Contested fields");
  let alive = true;
  const guard = latestGuard();
  const title = h("h1", null, "Contested fields");
  const reload = h("button", { type: "button", class: "btn btn-quiet", "data-testid": "contested-reload" }, "Reload");
  const body = h("div", null, loading("Loading dossiers…"));
  root.append(
    h("div", { class: "page-head" }, title,
      h("p", { class: "lead" }, "Fields where the sources of a dossier disagree. The value in use ranks highest by source authority and recency; every competing value is listed with where it came from."),
      h("div", { class: "actions" }, reload)),
    body);

  async function read() {
    const t = guard.next();
    reload.disabled = true;
    body.replaceChildren(loading("Loading dossiers…"));
    let list;
    try {
      list = await listAll();
    } catch {
      if (alive && guard.isLatest(t)) fail("No answer from the server.");
      return;
    }
    if (!alive || !guard.isLatest(t)) return;
    if (list.status !== 200) {
      if (list.status !== 401) fail(errorMessage(list.data, `The server answered ${list.status}.`));
      return;
    }
    const domains = list.data.map((x) => x.domain).sort();
    const progress = (n) => {
      if (alive && guard.isLatest(t)) body.replaceChildren(loading(`Reading dossiers… ${n} of ${domains.length}`));
    };
    const { dossiers, failed } = await readEach(domains, progress);
    if (!alive || !guard.isLatest(t)) return; // the latest read wins
    reload.disabled = false;
    dossiers.sort((a, b) => (a.domain < b.domain ? -1 : a.domain > b.domain ? 1 : 0));
    const items = [];
    for (const d of dossiers) {
      for (const field of FIELDS) {
        if (d.fields && d.fields[field] && d.fields[field].status === "contested") items.push(item(d, field));
      }
    }
    const kids = [];
    if (failed) {
      kids.push(notice("error", "Some dossiers could not be read.", `${failed} of ${domains.length} did not answer, so their contested fields may be missing.`,
        [h("button", { type: "button", class: "btn btn-secondary btn-small", onclick: read }, "Try again")]));
    }
    if (items.length) {
      kids.push(h("p", { class: "small muted", role: "status" }, `${items.length} contested ${items.length === 1 ? "field" : "fields"} in ${domains.length} ${domains.length === 1 ? "dossier" : "dossiers"}`));
      kids.push(h("ul", { class: "list", "data-testid": "contested-list" }, items));
    } else if (!failed) {
      kids.push(h("div", { class: "empty", "data-testid": "empty-contested" },
        h("strong", null, "No contested fields"),
        h("p", null, "Every field of every dossier has a single agreed value, or none. Fields where sources disagree will be listed here.")));
    }
    body.replaceChildren(...kids);
  }

  function fail(msg) {
    reload.disabled = false;
    body.replaceChildren(notice("error", "Contested fields could not be loaded.", msg,
      [h("button", { type: "button", class: "btn btn-secondary btn-small", onclick: read }, "Try again")]));
  }

  reload.addEventListener("click", read);
  read();
  focusEl(title);
  return () => {
    alive = false;
    guard.cancel();
  };
}

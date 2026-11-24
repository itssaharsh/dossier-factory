// /dossiers/{domain}/evidence — every candidate of every field, in the order the API ranks them.
// The selected candidate is marked; each candidate shows its value, excerpt, page kind, publication
// time, provider and URL, and carries the raw values as data attributes.
import {
  api, badge, dataValue, errorMessage, FIELDS, FIELD_LABELS, fmtValue, focusEl, h, kindChip, latestGuard, link,
  loading, notice, providerText, setTitle, timeEl,
} from "../app.js";

function shortUrl(url) {
  try {
    const u = new URL(url);
    return `${u.host}${u.pathname === "/" ? "" : u.pathname}`;
  } catch {
    return url;
  }
}

function valueBlock(field, value) {
  const pretty = fmtValue(field, value);
  const exact = dataValue(value);
  return h("p", { class: "cand-value" },
    h("strong", null, pretty),
    pretty !== exact ? h("span", { class: "raw" }, ` · ${exact}`) : null);
}

function candidateCard(field, c, n) {
  const selected = c.selected === true;
  return h("article", {
    class: `candidate${selected ? " candidate-selected" : ""}`,
    "data-testid": `candidate-${field}-${n}`,
    "data-value": dataValue(c.value),
    "data-provider": c.provider,
    "data-kind": c.kind || "",
    "data-url": c.url,
    "data-published-at": c.published_at || "",
    "data-selected": selected ? "true" : "false",
  },
    h("div", { class: "cand-top" },
      valueBlock(field, c.value),
      selected ? h("span", { class: "badge badge-known" }, "Selected") : h("span", { class: "badge badge-unknown" }, "Not selected")),
    h("blockquote", { class: "quote", cite: c.url }, c.excerpt),
    h("div", { class: "source" },
      link(c.url, { href: c.url, "data-link": null, rel: "noopener noreferrer", target: "_blank", title: c.url }, shortUrl(c.url)),
      kindChip(c.kind),
      c.published_at ? timeEl(c.published_at, { prefix: "Published ", exact: true }) : h("span", null, "No publication date"),
      h("span", null, `via ${providerText(c.provider)}`),
      c.origin ? h("span", null, "Origin ", h("span", { class: "mono" }, c.origin)) : null,
      c.retrieved_at ? timeEl(c.retrieved_at, { prefix: "Retrieved ", exact: false }) : null));
}

function fieldSection(name, f) {
  const cands = Array.isArray(f.candidates) ? f.candidates : [];
  const status = f.status || "unknown";
  const box = h("div", { class: "evidence-field", "data-testid": `evidence-${name}` });
  if (cands.length) {
    cands.forEach((c, i) => box.append(candidateCard(name, c, i + 1)));
  } else {
    box.append(h("div", { class: "empty", "data-testid": `evidence-empty-${name}` },
      h("strong", null, "No candidates"),
      h("p", null, "No page of the evidence states this field, so it has no value.")));
  }
  const distinct = new Set(cands.map((c) => dataValue(c.value))).size;
  return h("section", { class: "section field-evidence", "aria-labelledby": `ev-${name}` },
    h("div", { class: "section-head" },
      h("h2", { id: `ev-${name}` }, FIELD_LABELS[name], " ", h("span", { class: "mono muted" }, name)),
      h("span", { class: "evidence-meta" }, badge(status),
        h("span", { class: "small muted" }, ` ${cands.length} ${cands.length === 1 ? "candidate" : "candidates"}`,
          distinct > 1 ? `, ${distinct} different values` : ""))),
    box);
}

export function render({ root, params }) {
  const domain = params.domain;
  setTitle(domain ? `Evidence · ${domain}` : "Evidence");
  let alive = true;
  const guard = latestGuard();
  const title = h("h1", null, "Evidence");
  const reload = h("button", { type: "button", class: "btn btn-quiet", "data-testid": "evidence-reload" }, "Reload");
  const back = domain ? link(`/dossiers/${domain}`, { class: "btn btn-secondary" }, "Back to the dossier") : null;
  const banner = h("div", { "aria-live": "polite" });
  const body = h("div", { class: "evidence-body" }, loading("Loading evidence…"));
  root.append(
    h("div", { class: "page-head" },
      h("p", { class: "crumbs" }, link("/", null, "Dossiers"), " / ", domain ? link(`/dossiers/${domain}`, null, domain) : params.rawDomain, " / Evidence"),
      title,
      h("p", { class: "lead" }, "Every value the evidence supports for each field, with the page it came from. ",
        "The selected candidate ranks first: own and filing pages outrank news, news outranks aggregators, then the later publication wins."),
      h("div", { class: "actions" }, back, domain ? reload : null)),
    banner, body);

  function notFound(text) {
    body.replaceChildren(h("div", { class: "empty", "data-testid": "dossier-not-found" },
      h("strong", null, "No dossier for this domain"),
      h("p", null, text, " ", link("/", null, "Go to the dossier list"), " to research it.")));
    reload.hidden = true;
  }

  function show(d) {
    banner.replaceChildren(d.state === "building"
      ? notice("info", "Research in progress.", "These candidates are from the last completed research. Reload to check for new results.")
      : d.state === "failed"
        ? notice("error", "The last research failed.", "The candidates are from the last research that completed.")
        : "");
    const sections = FIELDS.map((n) => fieldSection(n, (d.fields && d.fields[n]) || { status: "unknown", candidates: [] }));
    if (d.fields && d.fields.executives) {
      // stage 3: executives with its own markup — the stage-2 data-testids name only the six fields
      const ex = fieldSection("executives", d.fields.executives);
      for (const el of [ex, ...ex.querySelectorAll("[data-testid]")]) el.removeAttribute("data-testid");
      for (const card of ex.querySelectorAll(".candidate")) {
        const i = [...ex.querySelectorAll(".candidate")].indexOf(card);
        const c = (d.fields.executives.candidates || [])[i];
        if (c && c.title) card.querySelector(".cand-top").prepend(h("span", { class: "chip" }, c.title.toUpperCase()));
      }
      sections.push(ex);
    }
    if (d.fields && d.fields.investors) {
      // stage 4: investors with its own markup as well
      const inv = fieldSection("investors", d.fields.investors);
      for (const el of [inv, ...inv.querySelectorAll("[data-testid]")]) el.removeAttribute("data-testid");
      sections.push(inv);
    }
    body.replaceChildren(...sections);
  }

  async function read() {
    if (!domain) return;
    const t = guard.next();
    reload.disabled = true;
    let r;
    try {
      r = await api("GET", `/dossiers/${encodeURIComponent(domain)}`);
    } catch {
      if (!alive || !guard.isLatest(t)) return;
      reload.disabled = false;
      body.replaceChildren(notice("error", "The evidence could not be loaded.", "No answer from the server. Check your connection and try again.",
        [h("button", { type: "button", class: "btn btn-secondary btn-small", onclick: read }, "Try again")]));
      return;
    }
    if (!alive || !guard.isLatest(t)) return; // the latest read wins
    reload.disabled = false;
    if (r.status === 200) show(r.data);
    else if (r.status === 404) notFound(`There is no dossier for ${domain} yet.`);
    else if (r.status !== 401) body.replaceChildren(notice("error", "The evidence could not be loaded.", errorMessage(r.data, `The server answered ${r.status}.`)));
  }

  reload.addEventListener("click", read);
  if (!domain) notFound(`“${params.rawDomain}” is not a valid domain.`);
  else read();
  focusEl(title);
  return () => {
    alive = false;
    guard.cancel();
  };
}

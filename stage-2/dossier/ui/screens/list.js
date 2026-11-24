// "/" — research form and the dossier list with search.
import {
  api, badge, errorMessage, fmtUnits, focusEl, h, latestGuard, link, loading, navigate, normaliseDomain,
  notice, RetryableWrite, setBusy, setTitle, timeEl, UncertainError,
} from "../app.js";

const PAGE = 200;

// Every dossier matching q, following has_more.
async function readAll(q) {
  const items = [];
  for (let offset = 0; ; offset += PAGE) {
    const qs = new URLSearchParams({ limit: String(PAGE), offset: String(offset) });
    if (q) qs.set("q", q);
    const r = await api("GET", `/dossiers?${qs}`);
    if (r.status !== 200) return r;
    items.push(...r.data.dossiers);
    if (!r.data.has_more) return { status: 200, data: { dossiers: items } };
  }
}

const STATE_HELP = {
  building: "Research in progress",
  ready: "Research complete",
  failed: "Last research failed",
};

export function render({ root, query }) {
  setTitle("Dossiers");
  let alive = true;

  // ---- research form ------------------------------------------------------------------
  const domainInput = h("input", {
    id: "research-domain", type: "text", "data-testid": "research-domain", autocomplete: "off",
    autocapitalize: "off", spellcheck: "false", inputmode: "url", placeholder: "acme-robotics.test",
    "aria-describedby": "research-hint",
  });
  const submit = h("button", { type: "submit", class: "btn btn-primary", "data-testid": "research-submit" }, "Research");
  const outcome = h("div", { class: "outcome", "aria-live": "polite" });
  const form = h("form", { class: "form", novalidate: true },
    h("div", { class: "form-row" },
      h("div", { class: "field-input" },
        h("label", { for: "research-domain" }, "Company domain"),
        domainInput),
      submit),
    h("p", { class: "hint", id: "research-hint" }, "Enter a domain such as acme-robotics.test. If a dossier already exists for it, you go straight to it."),
    outcome);

  const writer = new RetryableWrite();
  let sending = false;

  async function sendResearch() {
    if (sending) return;
    const raw = domainInput.value;
    const body = { domain: raw };
    sending = true;
    setBusy(submit, true, "Starting research…");
    outcome.replaceChildren();
    try {
      const r = await writer.send("POST", "/dossiers", body);
      if (!alive) return;
      if (r.status === 202 || r.status === 200) {
        navigate(`/dossiers/${r.data.domain}`);
        return;
      }
      let msg;
      if (r.status === 422) msg = `“${raw.trim() || "(empty)"}” is not a domain we can research. Enter a host name such as acme-robotics.test, without https:// or a path.`;
      else if (r.status === 400) msg = "The request could not be read. Check the domain and try again.";
      else if (r.status === 409) msg = "This request conflicts with an earlier one. Try again.";
      else if (r.status === 401) return;
      else msg = errorMessage(r.data, `The server refused the request (${r.status}).`);
      const box = notice("error", "Research was not started.", msg, [], { "data-testid": "research-error" });
      outcome.replaceChildren(box);
      domainInput.setAttribute("aria-invalid", r.status === 422 ? "true" : "false");
      focusEl(box);
    } catch (e) {
      if (!alive) return;
      if (!(e instanceof UncertainError)) throw e;
      const retry = h("button", { type: "button", class: "btn btn-secondary btn-small" }, "Retry");
      retry.addEventListener("click", () => {
        // the same key and body as the request whose answer was lost
        const p = writer.pending;
        if (p) domainInput.value = p.body.domain;
        sendResearch();
      });
      const box = notice("uncertain", "We could not confirm whether research started.",
        "The answer to your request was lost. Retrying is safe: it sends the same request again and starts at most one build.",
        [retry], { "data-testid": "research-uncertain" });
      outcome.replaceChildren(box);
      focusEl(box);
    } finally {
      sending = false;
      if (alive) setBusy(submit, false);
    }
  }
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    sendResearch();
  });
  domainInput.addEventListener("input", () => {
    domainInput.removeAttribute("aria-invalid");
    const n = normaliseDomain(domainInput.value);
    domainInput.title = n ? `Will research ${n}` : "";
  });

  // ---- list + search ------------------------------------------------------------------
  const search = h("input", {
    id: "dossier-search", type: "search", "data-testid": "dossier-search", autocomplete: "off",
    placeholder: "Domain or legal name", value: query.get("q") || "",
  });
  const count = h("p", { class: "muted small", "aria-live": "polite" });
  const listSlot = h("div", { class: "list-slot" });
  const guard = latestGuard();
  let timer = null;

  function item(d) {
    const legal = d.legal_name;
    return h("li", { class: "list-item", "data-testid": `dossier-item-${d.domain}`, "data-state": d.state },
      link(`/dossiers/${d.domain}`, { class: "list-link" },
        h("span", { class: "title" }, d.domain),
        legal ? h("span", { class: "sub" }, legal) : h("span", { class: "sub muted" }, "Legal name not known yet"),
        badge(d.state, d.state),
        h("span", { class: "meta" },
          h("span", null, STATE_HELP[d.state] || d.state),
          d.researched_at ? timeEl(d.researched_at, { prefix: "Researched ", exact: false }) : h("span", null, "Not researched yet"),
          h("span", null, `${fmtUnits(d.spent_units)} spent`))));
  }

  async function load() {
    const q = search.value;
    const t = guard.next();
    listSlot.setAttribute("aria-busy", "true");
    if (!listSlot.firstChild || listSlot.dataset.loaded !== "1") listSlot.replaceChildren(loading("Loading dossiers…"));
    let r;
    try {
      r = await readAll(q);
    } catch (e) {
      if (!alive || !guard.isLatest(t)) return;
      listSlot.removeAttribute("aria-busy");
      count.textContent = "";
      listSlot.replaceChildren(notice("error", "The dossier list could not be loaded.", "No answer from the server. Check your connection and try again.",
        [h("button", { type: "button", class: "btn btn-secondary btn-small", onclick: load }, "Try again")]));
      return;
    }
    if (!alive || !guard.isLatest(t)) return; // a newer read owns the screen
    listSlot.removeAttribute("aria-busy");
    if (r.status !== 200) {
      if (r.status === 401) return;
      listSlot.replaceChildren(notice("error", "The dossier list could not be loaded.", errorMessage(r.data, `The server answered ${r.status}.`),
        [h("button", { type: "button", class: "btn btn-secondary btn-small", onclick: load }, "Try again")]));
      return;
    }
    const items = r.data.dossiers;
    listSlot.dataset.loaded = "1";
    count.textContent = q
      ? `${items.length} ${items.length === 1 ? "dossier matches" : "dossiers match"} “${q}”`
      : `${items.length} ${items.length === 1 ? "dossier" : "dossiers"}`;
    if (!items.length) {
      listSlot.replaceChildren(h("div", { class: "empty", "data-testid": "empty-dossiers" },
        h("strong", null, q ? "No dossiers match your search" : "No dossiers yet"),
        h("p", null, q
          ? `Nothing has a domain or legal name containing “${q}”. Try a shorter search, or research the domain above.`
          : "Research a company domain above and its dossier appears here.")));
      return;
    }
    listSlot.replaceChildren(h("ul", { class: "list", "data-testid": "dossier-list" }, items.map(item)));
  }

  search.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      const url = new URL(location.href);
      if (search.value) url.searchParams.set("q", search.value);
      else url.searchParams.delete("q");
      history.replaceState(null, "", url.pathname + url.search);
      load();
    }, 200);
  });
  search.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      clearTimeout(timer);
      load();
    }
  });

  root.append(
    h("div", { class: "page-head" },
      h("h1", null, "Company dossiers"),
      h("p", { class: "lead" }, "Research a company by its domain, then review each field with the sources behind it.")),
    h("section", { class: "card", "aria-labelledby": "research-title" },
      h("h2", { id: "research-title", class: "visually-hidden" }, "Research a domain"),
      form),
    h("section", { class: "section", "aria-labelledby": "list-title" },
      h("div", { class: "section-head" },
        h("h2", { id: "list-title" }, "All dossiers"),
        count),
      h("div", { class: "field-input search-box" },
        h("label", { for: "dossier-search" }, "Search dossiers"),
        search),
      h("div", { class: "spacer" }),
      listSlot));

  load();
  focusEl(domainInput);
  return () => {
    alive = false;
    clearTimeout(timer);
    guard.cancel();
  };
}

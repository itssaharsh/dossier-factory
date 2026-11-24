// /dossiers/{domain}/evidence — placeholder until builder-two's screen lands.
import { h, link, setTitle } from "../app.js";

export function render({ root, params }) {
  setTitle("Evidence");
  root.append(h("div", { class: "page-head" }, h("h1", null, "Evidence"),
    h("p", { class: "lead" }, "This screen is being built. ",
      params.domain ? link(`/dossiers/${params.domain}`, null, "Back to the dossier") : null)));
}

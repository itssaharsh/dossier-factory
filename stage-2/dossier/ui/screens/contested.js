// /contested — placeholder until builder-two's screen lands.
import { h, setTitle } from "../app.js";

export function render({ root }) {
  setTitle("Contested fields");
  root.append(h("div", { class: "page-head" }, h("h1", null, "Contested fields"),
    h("p", { class: "lead" }, "This screen is being built.")));
}

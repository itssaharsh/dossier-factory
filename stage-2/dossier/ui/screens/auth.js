// /signup and /login
import { api, errorMessage, focusEl, getSession, h, link, navigate, notice, setBusy, setSession, setTitle, UncertainError } from "../app.js";

function safeNext(query) {
  const n = query.get("next");
  return n && n.startsWith("/") && !n.startsWith("//") ? n : "/";
}

function input(id, testid, label, type, autocomplete, hint) {
  const el = h("input", { id, name: id, type, "data-testid": testid, autocomplete, required: true });
  return {
    el,
    wrap: h("div", { class: "field-input" },
      h("label", { for: id }, label),
      el,
      hint ? h("p", { class: "hint", id: `${id}-hint` }, hint) : null),
  };
}

export function render({ root, query, route }) {
  const isSignup = route === "signup";
  setTitle(isSignup ? "Sign up" : "Log in");
  const next = safeNext(query);
  const session = getSession();

  const fields = isSignup
    ? [input("signup-email", "signup-email", "Email", "email", "email"),
       input("signup-display-name", "signup-display-name", "Display name", "text", "name", "Shown to you while signed in. Up to 100 characters."),
       input("signup-password", "signup-password", "Password", "password", "new-password", "At least 8 characters.")]
    : [input("login-email", "login-email", "Email", "email", "username"),
       input("login-password", "login-password", "Password", "password", "current-password")];
  if (isSignup) fields[2].el.setAttribute("aria-describedby", "signup-password-hint");
  const submit = h("button", { type: "submit", class: "btn btn-primary", "data-testid": isSignup ? "signup-submit" : "login-submit" },
    isSignup ? "Create account" : "Log in");
  const errorSlot = h("div", { "aria-live": "assertive" });
  const form = h("form", { class: "form", novalidate: true }, errorSlot, fields.map((f) => f.wrap), h("div", { class: "actions" }, submit));

  let banner = null;
  if (query.get("expired")) banner = notice("info", "Your session has ended.", "Log in again to continue.");
  else if (query.get("signed_out")) banner = notice("success", "You are logged out.", null);
  else if (session) banner = notice("info", `You are signed in as ${session.display_name}.`, null,
    [link("/", { class: "btn btn-secondary btn-small" }, "Go to dossiers")]);

  root.append(h("div", { class: "auth-wrap" },
    h("div", { class: "page-head" },
      h("h1", null, isSignup ? "Create your account" : "Log in to Dossier"),
      h("p", { class: "lead" }, isSignup
        ? "Research companies and review the evidence behind every field."
        : "Pick up your company research where you left it.")),
    banner,
    h("div", { class: "card" }, form),
    h("p", { class: "muted small switch" }, isSignup ? "Already have an account? " : "New to Dossier? ",
      link(isSignup ? `/login${next !== "/" ? `?next=${encodeURIComponent(next)}` : ""}` : `/signup${next !== "/" ? `?next=${encodeURIComponent(next)}` : ""}`,
        null, isSignup ? "Log in" : "Create an account"))));

  function showError(text) {
    const box = notice("error", isSignup ? "Could not create the account." : "Could not log in.", text, [], { "data-testid": "auth-error" });
    errorSlot.replaceChildren(box);
    focusEl(box);
  }

  let sending = false;
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (sending) return;
    const values = Object.fromEntries(fields.map((f) => [f.el.id, f.el.value]));
    const body = isSignup
      ? { email: values["signup-email"], password: values["signup-password"], display_name: values["signup-display-name"] }
      : { email: values["login-email"], password: values["login-password"] };
    sending = true;
    setBusy(submit, true, isSignup ? "Creating account…" : "Logging in…");
    try {
      const r = await api("POST", isSignup ? "/auth/signup" : "/auth/login", { body, auth: false });
      if (r.status === 200 || r.status === 201) {
        errorSlot.replaceChildren();
        setSession({ token: r.data.token, user_id: r.data.user_id, display_name: r.data.display_name });
        navigate(next, { replace: true });
        return;
      }
      let msg;
      if (r.status === 401) msg = "The email or password is not right. Check both and try again.";
      else if (r.status === 409) msg = "An account with this email already exists. Log in instead, or use another email.";
      else if (r.status === 422) msg = isSignup
        ? "Check the form: the email needs the form name@domain, the password at least 8 characters, and the display name 1 to 100 characters."
        : "Enter your email and password.";
      else msg = errorMessage(r.data, `The server refused the request (${r.status}).`);
      showError(msg);
    } catch (err) {
      showError(err instanceof UncertainError
        ? "No answer from the server. Check your connection and try again."
        : "Something went wrong. Try again.");
    } finally {
      sending = false;
      setBusy(submit, false);
    }
  });
  focusEl(fields[0].el);
}

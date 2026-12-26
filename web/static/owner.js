const $ = id => document.getElementById(id);
const el = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(c => c !== null && c !== undefined));
  return node;
};
async function api(path, options = {}) {
  let r;
  try { r = await fetch(`/api/owner${path}`, options); }
  catch { throw new Error("The server is not answering. Check that it is running."); }
  if (r.status === 401) { location.href = "/login"; throw new Error("Log in to continue."); }
  const data = await r.json();
  if (!r.ok) throw new Error(data.error);
  return data;
}
const sendJson = (method, body) => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

async function connections() {
  const s = await api("/status");
  $("links").replaceChildren(...[["AI", s.ai], ["Email", s.email], ["Webhook", s.webhook]].map(([name, state]) =>
    el("div", {}, name, el("b", { textContent: state, className: state === "Simulated" ? "sim" : ["Live", "Connected"].includes(state) ? "" : "bad" }))));
  return s;
}
const status = connections().catch(() => ({}));
$("logout").onclick = async () => { await fetch("/api/logout", { method: "POST" }); location.href = "/login"; };

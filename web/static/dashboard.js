const TICK = '<svg viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7.5 6 10.5 11 4"/></svg>';
const CROSS = '<svg viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M4 4l6 6M10 4l-6 6"/></svg>';
const STEPS = { captured: "Details and consent", duplicates: "Duplicate check", score: "Lead score", summary: "Chat summary",
  draft: "Follow-up draft", alert: "Owner alert", sync: "Webhook sync", send: "Follow-up email" };
let leads = [], filter = "all", current = null, detail = null, tab = "follow", edited = false, sending = false;

const cap = s => s ? s[0].toUpperCase() + s.slice(1) : "";
function ago(iso) {
  const m = Math.floor((Date.now() - new Date(iso)) / 60000);
  return m < 1 ? "Just now" : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.floor(m / 60)} h ago` : `${Math.floor(m / 1440)} d ago`;
}
const badge = l => el("span", { className: `score ${l.score || "wait"}`, textContent: l.score ? `${cap(l.score)} ${l.score_points}` : "New" });

function drawList(fresh) {
  const count = s => leads.filter(l => s === "all" || l.score === s).length;
  $("filters").replaceChildren(...["all", "hot", "warm", "cold"].map(s => {
    const b = el("button", { type: "button", textContent: `${cap(s)} ${count(s)}`, onclick: () => { filter = s; drawList(); } });
    b.setAttribute("aria-pressed", filter === s);
    return b;
  }));
  const shown = leads.filter(l => filter === "all" || l.score === filter);
  $("rows").replaceChildren(...shown.map(l => {
    const row = el("button", { type: "button", className: `row${l.id === fresh ? " fresh" : ""}`, onclick: () => open(l.id) },
      el("strong", { textContent: l.name }), badge(l),
      el("span", { textContent: l.workspace === "default" ? l.service : `${l.business}: ${l.service}` }),
      el("span", { className: "meta" }, l.is_sample ? el("span", { className: "tag", textContent: "Sample" }) : ago(l.updated_at)));
    row.setAttribute("aria-current", l.id === current);
    return row;
  }));
  if (!shown.length) $("rows").append(el("div", { className: "empty" },
    el("b", { textContent: leads.length ? `No ${filter} leads` : "No leads yet" }),
    leads.length ? "Choose another filter to see the rest." : "Open the website and leave your details in the chat. The lead appears here."));
}

function stepNode(s, lit) {
  const node = el("li", { className: `step ${s.state}${lit ? " lit" : ""}` });
  node.dataset.step = s.step;
  const mark = el("i");
  mark.innerHTML = s.state === "failed" ? CROSS : TICK;
  const title = el("b", { textContent: STEPS[s.step] });
  if (s.mode === "simulated") title.append(el("span", { className: "tag sim", textContent: "Simulated" }));
  const text = s.detail || (s.state === "running" ? "Working" : s.state === "waiting" ? "Waiting" : "");
  node.append(mark, title, el("p", { textContent: text }));
  return node;
}

function followUp(d, box) {
  const summary = el("div", { className: "sum" }, el("b", { textContent: "Chat summary" }));
  summary.append(d.summary ? el("span", { textContent: d.summary }) : el("div", { className: "ghost" }));
  box.append(summary);
  if (!d.draft_body) { box.append(el("label", { textContent: "Follow-up" }), ...[90, 75, 82, 40].map(w => { const g = el("div", { className: "ghost" }); g.style.width = `${w}%`; return g; })); return; }
  const open = ["pending", "failed"].includes(d.draft_status);
  const subject = el("input", { className: "field", id: "subject", value: d.draft_subject, maxLength: 180, readOnly: !open, oninput: () => { edited = true; } });
  const body = el("textarea", { className: "field", id: "body", value: d.draft_body, maxLength: 4000, readOnly: !open, oninput: () => { edited = true; } });
  body.dir = "auto";
  const button = el("button", { className: "btn key", type: "button", disabled: !open || sending });
  const note = el("p", { id: "sendnote" });
  if (open) {
    button.textContent = sending ? "Sending" : d.email ? "Approve and send" : "Approve and copy";
    const failed = d.steps.find(s => s.step === "send" && s.state === "failed");
    note.textContent = failed ? failed.detail : d.email ? `To ${d.email}. Nothing is sent until you approve.` : "No email address. Copy the message and send it by phone.";
    if (failed) note.className = "error";
    status.then(s => { if (!failed && d.email && (s.email === "Simulated" || d.is_sample)) note.textContent = "Simulated mode: no email is really sent."; });
    button.onclick = () => approve(d, subject, body, note);
  } else {
    button.textContent = "Approved";
    note.textContent = d.steps.find(s => s.step === "send")?.detail || "";
  }
  box.append(el("label", { htmlFor: "subject", textContent: "Subject" }), subject, el("label", { htmlFor: "body", textContent: "Message" }), body,
    el("div", { className: "send" }, button, note));
}

async function approve(d, subject, body, note) {
  if (!subject.value.trim() || !body.value.trim()) { note.className = "error"; note.textContent = "Add a subject and a message first."; return; }
  const copy = d.email ? null : body.value;
  sending = true;
  document.querySelector(".send .btn").disabled = true;
  if (copy) await navigator.clipboard?.writeText(copy).catch(() => {});
  try {
    await api(`/leads/${d.id}/approve`, sendJson("POST", { subject: subject.value, body: body.value }));
    edited = false;
  } catch (e) { note.className = "error"; note.textContent = e.message; }
  sending = false;
  refresh(d.id);
}

function transcript(d, box) {
  const talk = el("div", { className: "talk" });
  for (const m of d.messages) {
    const p = el("p", { className: m.role, textContent: m.text });
    p.dir = "auto";
    talk.append(p);
    if (m.sources.length) talk.append(el("small", { textContent: `Source: ${m.sources.map(s => [s.title, s.section].filter(Boolean).join(", ")).join("; ")}` }));
  }
  box.append(talk);
}

function drawDetail(lit) {
  const box = $("detail");
  if (!detail) {
    box.replaceChildren(el("div", { className: "empty" }, el("b", { textContent: "Select a lead" }), "Its timeline, summary and follow-up open here."));
    return;
  }
  const d = detail;
  const pick = el("select", { onchange: e => api(`/leads/${d.id}`, sendJson("PATCH", { status: e.target.value })).then(load).catch(err => alertBar(err.message)) },
    ...["new", "contacted", "booked", "lost"].map(s => el("option", { value: s, textContent: cap(s), selected: s === d.status })));
  pick.setAttribute("aria-label", "Lead status");
  const bin = el("button", { className: "btn quiet small", type: "button", textContent: "Delete" });
  bin.onclick = () => {
    if (bin.dataset.sure) return api(`/leads/${d.id}`, { method: "DELETE" }).catch(err => alertBar(err.message));
    bin.dataset.sure = 1; bin.textContent = "Delete for good?";
    setTimeout(() => { delete bin.dataset.sure; bin.textContent = "Delete"; }, 4000);
  };
  const fact = (name, value) => value ? el("span", {}, `${name} `, el("b", { textContent: value })) : null;
  const who = el("header", { className: "who" },
    el("div", {}, el("h2", { textContent: d.name }), badge(d), d.is_sample ? el("span", { className: "tag", textContent: "Sample" }) : null, el("div", { className: "acts" }, pick, bin)),
    el("p", { className: "why", textContent: d.score_reason || "Working out the score" }),
    el("div", { className: "facts" }, fact("Phone", d.phone), fact("Email", d.email), fact("Needs", d.service), fact("Prefers", d.preferred_time), d.visits > 1 ? fact("Requests", d.visits) : null));
  const steps = el("ol", {}, ...d.steps.map(s => stepNode(s, lit === s.step)));
  const names = [["follow", "Follow-up"], ["chat", "Full transcript"]];
  const tabs = el("div", { className: "tabs" }, ...names.map(([key, label]) => {
    const b = el("button", { type: "button", textContent: label, onclick: () => { tab = key; edited = false; drawDetail(); } });
    b.setAttribute("aria-pressed", tab === key);
    return b;
  }));
  const pane = el("div", { className: "pane" });
  tab === "follow" ? followUp(d, pane) : transcript(d, pane);
  const old = box.querySelector(".time")?.scrollTop || 0;
  box.replaceChildren(who, el("div", { className: "work" },
    el("section", { className: "time" }, el("h3", { textContent: "Activity" }), steps),
    el("section", { className: "say" }, tabs, pane)));
  box.querySelector(".time").scrollTop = old;
}

async function open(id) {
  if (id !== current) { edited = false; tab = "follow"; }
  current = id;
  drawList();
  await refresh(id);
}
async function refresh(id, lit) {
  if (id !== current) return;
  try {
    const got = await api(`/leads/${id}`);
    if (id !== current) return;
    detail = got;
    // Keep what the owner is typing. Only the timeline moves underneath it.
    if (edited) document.querySelector(".time ol").replaceChildren(...detail.steps.map(s => stepNode(s, lit === s.step)));
    else drawDetail(lit);
  } catch (e) { if (id === current) { detail = null; drawDetail(); alertBar(e.message); } }
}
async function load(fresh) {
  leads = await api("/leads");
  drawList(fresh);
}

let bar;
function alertBar(text, id) {
  bar?.remove();
  const mine = bar = el("button", { type: "button", className: "toast", textContent: text, onclick: () => { mine.remove(); if (id) open(id); } });
  mine.setAttribute("role", "status");
  document.body.append(mine);
  setTimeout(() => mine.remove(), 6000);
}

function listen() {
  const source = new EventSource("/api/owner/events");
  const live = $("live");
  source.onmessage = async m => {
    const e = JSON.parse(m.data);
    if (e.type === "hello") {
      live.textContent = "Live"; live.className = "live";
      await load();                       // catches up after a dropped connection
      if (current) refresh(current);
    } else if (e.type === "new_lead") {
      await load(e.id);
      if (!edited) { filter = "all"; await open(e.id); drawList(e.id); }
    } else if (e.type === "merged") {
      if (current === e.id) current = e.into;
      await load(e.into);
      refresh(current);
    } else if (e.type === "step") {
      if (e.id === current && detail?.id === e.id) {
        const at = detail.steps.findIndex(s => s.step === e.step);
        if (at >= 0) {
          detail.steps[at] = e;
          document.querySelector(`.step[data-step="${e.step}"]`)?.replaceWith(stepNode(e, e.state === "done"));
        }
        if (e.state === "done" && ["score", "summary", "draft"].includes(e.step)) refresh(e.id);
      }
      if (e.state === "done" && e.step === "score") load();
    } else if (e.type === "alert") alertBar(`${cap(e.score)} lead: ${e.name}, ${e.service}`, e.id);
    else if (e.type === "deleted") {
      if (current === e.id) { current = null; detail = null; edited = false; drawDetail(); }
      load();
    } else if (e.type === "reset") location.reload();
    else if (e.type === "lead") { load(); if (tab === "chat") refresh(e.id); }
  };
  source.onerror = () => {
    live.textContent = "Reconnecting"; live.className = "live off";
    if (source.readyState === EventSource.CLOSED) setTimeout(() => api("/status").then(listen, listen), 3000);
  };
}
$("rows").append(el("div", { className: "empty", textContent: "Loading leads" }));
drawDetail();
load().then(() => { if (leads.length && !current) open(leads[0].id); }).catch(e => $("rows").replaceChildren(el("div", { className: "empty error", textContent: e.message })));
listen();
setInterval(() => drawList(), 60000);

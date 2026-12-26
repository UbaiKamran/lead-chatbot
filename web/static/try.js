const form = document.getElementById("read"), input = document.getElementById("url");
const button = form.querySelector("button"), error = document.querySelector(".error");
const log = document.querySelector(".log"), stage = document.getElementById("stage");
const empty = stage.innerHTML;
const TICK = '<svg viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.5 6.5 5 9l4.5-6"/></svg>';
let source;

function finishLast() {
  const spin = log.querySelector(".busy");
  if (spin) { spin.className = "dot"; spin.innerHTML = TICK; }
}
function line(e) {
  finishLast();
  const li = document.createElement("li"), mark = document.createElement("i"), text = document.createElement("span"), time = document.createElement("time");
  mark.className = e.stage === "ready" ? "dot" : "busy";
  if (e.stage === "ready") { mark.innerHTML = TICK; li.className = "big"; }
  text.textContent = e.stage === "page" ? `Read: ${e.text}` : e.text;
  text.title = e.url || "";
  time.textContent = `${e.seconds.toFixed(1)} s`;
  li.append(mark, text, time);
  log.append(li);
}
function stop(message) {
  source?.close();
  log.querySelector("li:has(.busy)")?.remove();
  if (message) { error.textContent = message; error.hidden = false; }
  button.disabled = false;
  button.textContent = "Read website";
}
form.addEventListener("submit", async e => {
  e.preventDefault();
  source?.close();
  log.replaceChildren();
  error.hidden = true;
  stage.innerHTML = empty;
  button.disabled = true;
  button.textContent = "Reading";
  try {
    const r = await fetch("/api/try", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url: input.value }) });
    const data = await r.json();
    if (!r.ok) return stop(data.error);
    source = new EventSource(`/api/try/${data.id}/events`);
    let seen = 0, count = 0;
    source.onopen = () => { count = 0; };
    source.onmessage = async m => {
      if (++count <= seen) return;   // a reconnect replays earlier lines
      seen = count;
      const item = JSON.parse(m.data);
      if (item.stage === "failed") return stop(item.text);
      line(item);
      if (item.stage === "ready") {
        stop();
        stage.replaceChildren();
        window.LeadChat.mount({ workspace: data.id, target: stage }).ready.catch(() => {});
      }
    };
    source.onerror = () => { if (source.readyState === EventSource.CLOSED) stop("The connection was lost. Try again."); };
  } catch {
    stop("The server is not answering. Try again in a moment.");
  }
});
const given = new URLSearchParams(location.search).get("url");
if (given) { input.value = given; history.replaceState(null, "", "/try"); addEventListener("load", () => form.requestSubmit()); } else input.focus();

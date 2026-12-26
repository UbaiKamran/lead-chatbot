const NS = "http://www.w3.org/2000/svg";
const ask = text => window.LeadChat.open(text);

document.querySelectorAll("[data-ask]").forEach(b => b.addEventListener("click", () => ask(b.dataset.ask)));
document.querySelectorAll("[data-lead]").forEach(b => b.addEventListener("click", () => window.LeadChat.lead(b.textContent.trim())));
document.getElementById("ask").addEventListener("submit", e => {
  e.preventDefault();
  const box = document.getElementById("question");
  const text = box.value.trim();
  if (!text) return box.focus();
  box.value = "";
  ask(text);
});

const week = document.querySelector(".week");
const today = new Intl.DateTimeFormat("en-US", { weekday: "long", timeZone: week.dataset.zone }).format();
week.querySelector(`[data-day="${today}"]`)?.classList.add("today");

// The arch: sixteen upper teeth, six of them stand for a service.
const services = [...document.querySelectorAll("[data-service]")].map(li => li.dataset);
const arch = document.getElementById("arch");
const svg = arch.querySelector("svg");
const pick = arch.querySelector(".pick");
const places = [1, 3, 6, 9, 12, 14];
const widths = [64, 66, 64, 52, 50, 46, 44, 50, 50, 44, 46, 50, 52, 64, 66, 64];
const teeth = [];

function select(index) {
  const s = services[index];
  teeth.forEach(t => { t.node.classList.toggle("on", t.index === index); t.node.setAttribute("aria-pressed", t.index === index); });
  pick.querySelector("h2").textContent = s.service;
  pick.querySelector("strong").textContent = s.price;
  pick.querySelector("span").textContent = s.note;
  pick.querySelector("button").onclick = () => ask(`How much is ${s.service.toLowerCase()} and what does it include?`);
}

if (services.length) {
  const path = document.createElementNS(NS, "path");
  path.setAttribute("d", "M62 478 C 34 266, 74 60, 250 60 S 466 266, 438 478");
  const gum = document.createElementNS(NS, "path");
  gum.setAttribute("d", "M76 640 L62 478 C 34 266, 74 60, 250 60 S 466 266, 438 478 L424 640");
  gum.setAttribute("class", "gum");
  svg.append(gum);
  const length = path.getTotalLength();
  const gap = (length - widths.reduce((a, b) => a + b)) / (widths.length - 1);
  let at = 0;
  widths.forEach((w, i) => {
    const middle = at + w / 2;
    at += w + gap;
    const p = path.getPointAtLength(middle), q = path.getPointAtLength(Math.min(length, middle + 1)), o = path.getPointAtLength(Math.max(0, middle - 1));
    const angle = Math.atan2(q.y - o.y, q.x - o.x) * 180 / Math.PI;
    const depth = w > 60 ? 66 : w > 48 && (i < 5 || i > 10) ? 56 : 46;
    const spot = document.createElementNS(NS, "g");
    spot.setAttribute("transform", `translate(${p.x} ${p.y}) rotate(${angle})`);
    const slot = document.createElementNS(NS, "g");
    slot.setAttribute("class", "slot");
    slot.style.setProperty("--i", i);
    const r = document.createElementNS(NS, "rect");
    const width = w - 5;
    for (const [k, v] of Object.entries({ x: -width / 2, y: -depth / 2, width, height: depth, rx: w > 60 ? 19 : 16 })) r.setAttribute(k, v);
    r.setAttribute("class", "tooth");
    const index = places.indexOf(i);
    if (index >= 0 && services[index]) {
      r.classList.add("live");
      r.setAttribute("role", "button");
      r.setAttribute("tabindex", "0");
      r.setAttribute("aria-label", services[index].service);
      r.addEventListener("click", () => select(index));
      r.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); select(index); } });
      teeth.push({ node: r, index });
    }
    slot.append(r);
    if (r.classList.contains("live")) {
      const pip = document.createElementNS(NS, "circle");
      pip.setAttribute("r", 5);
      pip.setAttribute("class", "pip");
      slot.append(pip);
    }
    spot.append(slot); svg.append(spot);
  });
  select(Math.min(1, services.length - 1));
}

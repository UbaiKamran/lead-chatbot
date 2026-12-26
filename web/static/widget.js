/* Embeddable chat. Add to any page:
   <script src="https://your-domain/widget.js" defer></script>
   Options: data-workspace, data-target="#element" for an inline chat. */
(() => {
  if (window.LeadChat) return;
  const script = document.currentScript;
  const base = new URL(script.src).origin;

  const CSS = `
:host{all:initial}
:host>div{all:initial;display:block;--ink:color-mix(in srgb,var(--accent) 62%,#04100c);--slate:color-mix(in srgb,var(--accent) 62%,#98a39d);--line:color-mix(in srgb,var(--soft) 62%,#fff);--mist:color-mix(in srgb,var(--soft) 38%,#fff);
  font:400 16.5px/1.5 "Onest","Segoe UI",system-ui,sans-serif;color:var(--ink);-webkit-font-smoothing:antialiased}
*{box-sizing:border-box}button,textarea{font:inherit;color:inherit}button{cursor:pointer}[hidden]{display:none!important}
:focus-visible{outline:3px solid var(--highlight);outline-offset:2px}
.launch{position:fixed;right:24px;bottom:24px;z-index:2147483000;display:flex;align-items:center;gap:10px;height:60px;padding:0 26px 0 21px;border:3px solid #fff;border-radius:99px;
  background:var(--accent);color:var(--on-accent);font-weight:650;font-size:17px;box-shadow:0 14px 28px -12px rgb(0 20 14/.6);transition:translate .18s}
.launch:hover{translate:0 -2px}.launch svg{width:24px;height:24px;color:var(--highlight)}
.panel{position:fixed;right:24px;bottom:24px;z-index:2147483000;width:408px;height:min(640px,calc(100vh - 48px));display:flex;flex-direction:column;
  background:#fff;border-radius:28px;overflow:hidden;box-shadow:0 0 0 1px rgb(0 30 20/.07),0 30px 60px -20px rgb(0 30 20/.55);animation:open .24s cubic-bezier(.2,.9,.3,1)}
.inline .panel{position:static;width:100%;height:100%;border-radius:0;box-shadow:none;animation:none}
@keyframes open{from{opacity:0;translate:0 18px;scale:.97}}
header{display:flex;align-items:center;gap:12px;padding:17px 14px 15px 22px;background:var(--accent);color:var(--on-accent)}
header div{flex:1;min-width:0}header strong{display:block;font:650 19px/1.2 Gabarito,"Trebuchet MS",sans-serif;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
header span{font-size:15px;opacity:.92}
.x{width:40px;height:40px;border:0;border-radius:10px;background:none;color:inherit;display:grid;place-items:center}.x:hover{background:rgb(255 255 255/.16)}.x svg{width:20px;height:20px}
.inline .x{display:none}
.list{flex:1;overflow-y:auto;overscroll-behavior:contain;padding:18px 18px 8px;display:flex;flex-direction:column;gap:12px;scrollbar-width:thin;scrollbar-color:var(--line) transparent}
.msg{max-width:88%;padding:11px 16px;border-radius:20px;white-space:pre-wrap;overflow-wrap:anywhere;animation:rise .2s both}
@keyframes rise{from{opacity:0;translate:0 6px}}
.bot{align-self:flex-start;background:var(--mist);border-bottom-left-radius:6px}
.me{align-self:flex-end;background:var(--accent);color:var(--on-accent);border-bottom-right-radius:6px}
.bad{background:#fde5df;color:#8f1f0d}
.wait{display:flex;gap:5px;padding:16px 17px}.wait i{width:8px;height:8px;border-radius:50%;background:var(--slate);animation:nod 1.1s infinite}
.wait i:nth-child(2){animation-delay:.15s}.wait i:nth-child(3){animation-delay:.3s}@keyframes nod{30%{translate:0 -5px;background:var(--highlight)}60%{translate:0 0}}
.src{align-self:flex-start;max-width:94%;margin-top:-4px;display:flex;flex-direction:column;gap:6px}
.src button{align-self:flex-start;max-width:100%;display:flex;align-items:center;gap:7px;padding:3px 6px;border:0;border-radius:9px;background:none;color:var(--slate);font-size:15px;font-weight:600;text-align:left;text-decoration:underline;text-decoration-color:var(--line);text-decoration-thickness:2px;text-underline-offset:4px}
.src button:hover,.src button[aria-expanded=true]{color:var(--ink);text-decoration-color:var(--highlight)}
.src svg{width:16px;height:16px;flex:none;color:var(--accent)}
.src p{margin:0;padding:11px 15px;border-radius:14px;box-shadow:inset 0 0 0 2px var(--mist);font-size:15px;white-space:pre-line;overflow-wrap:anywhere;max-height:190px;overflow:auto}
.src a{color:var(--accent);display:block;margin-top:6px}
.quick{display:flex;flex-wrap:wrap;gap:8px;animation:rise .2s both}
.quick button{padding:9px 16px;border:0;border-radius:99px;background:var(--line);color:var(--ink);font-weight:600;text-align:left;transition:background .15s}
.quick button:hover{background:var(--soft)}
.quick button.main{background:var(--highlight);color:var(--on-highlight)}.quick button.main:hover{background:color-mix(in srgb,var(--highlight) 88%,#000)}
form{display:flex;align-items:flex-end;gap:8px;margin:8px 14px 14px;padding:6px 6px 6px 18px;border:2px solid transparent;border-radius:28px;background:var(--mist)}
form:focus-within{border-color:var(--accent);background:#fff}
textarea{flex:1;min-width:0;height:42px;max-height:112px;padding:9px 0;border:0;outline:0;resize:none;background:none;line-height:1.45}
textarea::placeholder{color:var(--slate)}
textarea:focus-visible{outline:0}
.go{width:42px;height:42px;flex:none;border:0;border-radius:50%;background:var(--accent);color:var(--on-accent);display:grid;place-items:center}
.go:disabled{background:var(--soft);color:var(--slate);cursor:default}.go svg{width:20px;height:20px}
@media (max-width:480px){.panel{inset:0;width:100%;height:100dvh;border-radius:0}.launch{right:16px;bottom:16px;width:58px;padding:0;justify-content:center}.launch span{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}}
@media (prefers-reduced-motion:reduce){*{animation-duration:.01ms!important;transition:none!important}}`;

  const icon = (d, fill) => `<svg viewBox="0 0 24 24" aria-hidden="true" fill="${fill ? "currentColor" : "none"}" stroke="currentColor" stroke-width="${fill ? 0 : 2.2}" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
  const CHAT = icon('<path d="M4 5h16v11H11l-5 4v-4H4z"/>');
  const SEND = icon('<path d="M12 20V5M5.5 11.5 12 5l6.5 6.5"/>');
  const CLOSE = icon('<path d="M6 6l12 12M18 6 6 18"/>');
  const PAGE = icon('<path d="M6 3h8l4 4v14H6zM9 12h6M9 16h6"/>');

  for (const [name, file] of [["Gabarito", "gabarito"], ["Onest", "onest"]]) {
    if (![...document.fonts].some(f => f.family.replace(/"/g, "") === name)) {
      const face = new FontFace(name, `url(${base}/static/fonts/${file}.woff2)`, { weight: "400 800" });
      face.load().then(f => document.fonts.add(f)).catch(() => {});
    }
  }

  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;   // text only, so messages can never become HTML
    return node;
  };

  class Chat {
    constructor({ workspace = "default", target = null } = {}) {
      Object.assign(this, { workspace, target, session: "", busy: false });
      this.host = el("div");
      this.root = this.host.attachShadow({ mode: "open" });
      const sheet = new CSSStyleSheet();
      sheet.replaceSync(CSS);
      this.root.adoptedStyleSheets = [sheet];
      this.box = el("div", target ? "inline" : "");
      if (target) { this.host.style.cssText = "display:block;height:100%;min-height:0"; this.box.style.height = "100%"; }
      this.root.append(this.box);
      this.ready = this.load();
    }

    async load() {
      try {
        const r = await fetch(`${base}/api/widget/config?workspace=${this.workspace}`);
        if (!r.ok) throw new Error((await r.json()).error);
        this.config = await r.json();
      } catch (e) {
        if (this.target) { const p = el("p", "msg bad", "The chat could not load. Reload the page to try again."); this.box.append(p); this.target.append(this.host); }
        throw e;
      }
      for (const [name, value] of Object.entries(this.config.colors)) this.box.style.setProperty(`--${name}`, value);
      this.build();
      (this.target || document.body).append(this.host);
      if (this.target) this.panel.hidden = false;
    }

    build() {
      const c = this.config;
      this.launch = el("button", "launch");
      this.launch.innerHTML = CHAT;
      this.launch.append(el("span", "", "Ask a question"));
      this.launch.onclick = () => this.open();
      this.launch.hidden = !!this.target;
      this.panel = el("section", "panel");
      this.panel.hidden = true;
      this.panel.setAttribute("role", this.target ? "region" : "dialog");
      this.panel.setAttribute("aria-label", c.title);
      const head = el("header"), names = el("div");
      names.append(el("strong", "", c.title), el("span", "", "Answers from our own documents"));
      if (this.target) names.lastChild.textContent = "Answers from this website";
      const close = el("button", "x");
      close.innerHTML = CLOSE;
      close.setAttribute("aria-label", "Close chat");
      close.onclick = () => this.close();
      head.append(names, close);
      this.list = el("div", "list");
      this.list.setAttribute("role", "log");
      this.list.setAttribute("aria-live", "polite");
      this.form = el("form");
      this.input = el("textarea");
      Object.assign(this.input, { rows: 1, maxLength: c.max, placeholder: "Type your question" });
      this.input.setAttribute("aria-label", "Your message");
      this.go = el("button", "go");
      this.go.innerHTML = SEND;
      this.go.setAttribute("aria-label", "Send");
      this.go.disabled = true;
      this.form.append(this.input, this.go);
      this.panel.append(head, this.list, this.form);
      this.box.append(this.launch, this.panel);

      const size = () => {
        this.go.disabled = this.busy || !this.input.value.trim();
        this.input.style.height = "42px";
        this.input.style.height = Math.min(112, this.input.scrollHeight) + "px";
      };
      this.size = size;
      this.input.addEventListener("input", size);
      this.input.addEventListener("keydown", e => {
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); this.form.requestSubmit(); }
      });
      this.form.addEventListener("submit", e => {
        e.preventDefault();
        const text = this.input.value.trim();
        if (!text || this.busy) return;
        this.input.value = "";
        size();
        this.send(text);
      });
      this.panel.addEventListener("keydown", e => { if (e.key === "Escape" && !this.target) this.close(); });
      this.bubble("bot", c.greeting);
      this.quick(c.suggestions.map(s => ({ label: s, send: s })));
    }

    async open(text) {
      await this.ready;
      this.launch.hidden = true;
      this.panel.hidden = false;
      if (matchMedia("(hover:hover)").matches) this.input.focus();
      if (text) this.send(text);
    }

    async lead(label) { await this.open(); this.send(label, "lead"); }

    close() { this.panel.hidden = true; this.launch.hidden = false; this.launch.focus(); }

    bubble(who, text) {
      const node = el("div", `msg ${who}`, text);
      node.dir = "auto";
      this.list.append(node);
      this.scroll();
      return node;
    }

    scroll() { this.list.scrollTop = this.list.scrollHeight; }

    quick(items) {
      if (!items.length) return;
      const row = el("div", "quick");
      for (const item of items) {
        const b = el("button", item.action ? "main" : "", item.label);
        if (item.action === "consent_no") b.className = "";
        b.type = "button";
        b.dir = "auto";
        b.onclick = () => this.send(item.send || item.label, item.action || "");
        row.append(b);
      }
      this.list.append(row);
      this.scroll();
    }

    sources(items) {
      if (!items.length) return;
      const box = el("div", "src");
      for (const s of items) {
        const b = el("button");
        b.type = "button";
        b.innerHTML = PAGE;
        b.append(el("span", "", `Source: ${s.title}${s.section ? ", " + s.section : ""}`));
        b.setAttribute("aria-expanded", "false");
        const quote = el("p", "", s.text);
        quote.dir = "auto";
        quote.hidden = true;
        if (/^https?:\/\//.test(s.url)) {
          const a = el("a", "", "Open this page");
          Object.assign(a, { href: s.url, target: "_blank", rel: "noopener noreferrer nofollow" });
          quote.append(a);
        }
        b.onclick = () => {
          quote.hidden = !quote.hidden;
          b.setAttribute("aria-expanded", String(!quote.hidden));
          if (!quote.hidden) quote.scrollIntoView({ block: "nearest" });
        };
        box.append(b, quote);
      }
      this.list.append(box);
      this.scroll();
    }

    async send(text, action = "") {
      if (this.busy) return;
      this.busy = true;
      this.size();
      this.root.querySelectorAll(".quick").forEach(n => n.remove());
      this.bubble("me", text);
      const wait = el("div", "msg bot wait");
      wait.append(el("i"), el("i"), el("i"));
      wait.setAttribute("aria-label", "Writing a reply");
      this.list.append(wait);
      this.scroll();
      let node = null, finished = false;
      const show = () => { wait.remove(); node = node || this.bubble("bot", ""); return node; };
      const fail = message => {
        wait.remove();
        this.bubble("bot bad", message);
        this.quick([{ label: "Try again", send: text, action }]);
      };
      try {
        const r = await fetch(`${base}/api/widget/chat`, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session: this.session, workspace: this.workspace, message: text, action }),
          signal: AbortSignal.timeout(90000),
        });
        if (!r.ok) throw Object.assign(new Error((await r.json()).error), { known: true });
        const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
        let buffer = "";
        for (;;) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += value;
          let cut;
          while ((cut = buffer.indexOf("\n\n")) >= 0) {
            const line = buffer.slice(0, cut);
            buffer = buffer.slice(cut + 2);
            if (!line.startsWith("data: ")) continue;
            const e = JSON.parse(line.slice(6));
            if (e.type === "session") this.session = e.id;
            else if (e.type === "token") { show().textContent += e.text; this.scroll(); }
            else if (e.type === "replace") { show().textContent = e.text; this.scroll(); }
            else if (e.type === "break") { this.sources(e.sources); node = null; }
            else if (e.type === "error") { finished = true; fail(e.text); }
            else if (e.type === "done") { finished = true; wait.remove(); this.sources(e.sources); this.quick(e.quick); }
          }
        }
        if (!finished) fail("The connection dropped before the reply was finished.");
      } catch (e) {
        fail(e.known ? e.message : "We couldn’t reach the chat. Check your connection and try again.");
      }
      this.busy = false;
      this.size();
    }
  }

  let main = null;
  const first = () => main || (main = new Chat());
  window.LeadChat = {
    open: text => first().open(text),
    lead: label => first().lead(label),
    mount: options => new Chat(options),
  };
  const start = () => {
    const { workspace, target, manual } = script.dataset;
    if (manual !== undefined) return;
    if (target || workspace) main = new Chat({ workspace, target: target && document.querySelector(target) });
    else first();
    main.ready.catch(() => {});
  };
  document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", start) : start();
})();

const DOC = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6"/></svg>';
const size = b => b < 1024 ? `${b} B` : b < 1048576 ? `${Math.round(b / 1024)} KB` : `${(b / 1048576).toFixed(1)} MB`;

function say(text, bad = false) {
  const note = $("note");
  note.hidden = !text;
  note.className = bad ? "note error" : "note";
  note.textContent = text;
}
async function draw(fresh) {
  const docs = await api("/documents");
  if (!docs.length) return $("docs").replaceChildren(el("li", { className: "empty", textContent: "No files yet. The chatbot cannot answer until you add one." }));
  $("docs").replaceChildren(...docs.map(d => {
    const li = el("li", { className: d.id === fresh ? "fresh" : "" });
    li.innerHTML = DOC;
    li.append(el("strong", { textContent: d.name }), el("span", { textContent: `${d.chunks} passage${d.chunks === 1 ? "" : "s"}, ${size(d.size)}` }));
    if (d.origin === "upload") {
      const b = el("button", { type: "button", className: "btn quiet small", textContent: "Remove" });
      b.setAttribute("aria-label", `Remove ${d.name}`);
      b.onclick = async () => {
        b.disabled = true;
        try { await api(`/documents/${d.id}`, { method: "DELETE" }); say(`${d.name} was removed. The chatbot no longer uses it.`); }
        catch (e) { say(e.message, true); }
        draw();
      };
      li.append(b);
    } else li.append(el("span", { className: "tag", textContent: "Folder" }));
    return li;
  }));
}
async function upload(file) {
  if (!file) return;
  if (!/\.(pdf|txt|md)$/i.test(file.name)) return say("Only PDF, TXT and MD files are supported.", true);
  if (file.size > 5 * 1024 * 1024) return say("This file is larger than 5 MB.", true);
  const button = $("choose");
  button.disabled = true;
  button.textContent = "Reading file";
  say("");
  const data = new FormData();
  data.append("file", file);
  try {
    const doc = await api("/documents", { method: "POST", body: data });
    await draw(doc.id);
    say(`${doc.name} is ready. Ask about it in the chat.`);
  } catch (e) { say(e.message, true); }
  button.disabled = false;
  button.textContent = "Choose file";
  $("file").value = "";
}
$("choose").onclick = () => $("file").click();
$("file").onchange = e => upload(e.target.files[0]);
const drop = $("drop");
for (const name of ["dragenter", "dragover"]) drop.addEventListener(name, e => { e.preventDefault(); drop.classList.add("over"); });
for (const name of ["dragleave", "drop"]) drop.addEventListener(name, e => { e.preventDefault(); drop.classList.remove("over"); });
drop.addEventListener("drop", e => upload(e.dataTransfer.files[0]));
draw().catch(e => say(e.message, true));

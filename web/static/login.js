document.getElementById("login").addEventListener("submit", async e => {
  e.preventDefault();
  const button = e.target.querySelector("button"), error = e.target.querySelector(".error");
  button.disabled = true;
  error.hidden = true;
  try {
    const r = await fetch("/api/login", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password: document.getElementById("password").value }),
    });
    if (r.ok) {
      const next = new URLSearchParams(location.search).get("next");
      location.href = ["/try", "/dashboard/knowledge"].includes(next) ? next : "/dashboard";
      return;
    }
    error.textContent = (await r.json()).error;
  } catch {
    error.textContent = "The server is not answering. Check that it is running.";
  }
  error.hidden = false;
  button.disabled = false;
  document.getElementById("password").select();
});

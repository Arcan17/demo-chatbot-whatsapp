(function () {
  const log = document.getElementById("log");
  const form = document.getElementById("form");
  const input = document.getElementById("msg");
  const KEY = "wa_demo_session";
  let sid = sessionStorage.getItem(KEY);

  function add(text, who) {
    const d = document.createElement("div");
    d.className = "bubble " + who;
    d.textContent = text;
    if (who === "me") { const c = document.createElement("span"); c.className = "tick"; c.textContent = " ✓✓"; d.appendChild(c); }
    log.appendChild(d);
    log.scrollTop = log.scrollHeight;
  }

  async function send(text) {
    add(text, "me");
    try {
      const r = await fetch("/chat", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, session_id: sid }) });
      if (!r.ok) throw new Error(r.status);
      const j = await r.json();
      sid = j.session_id; sessionStorage.setItem(KEY, sid);
      add(j.reply, "bot");
    } catch (e) { add("No pude conectar con el servidor. Intenta de nuevo.", "bot"); }
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const t = input.value.trim();
    if (!t) return;
    input.value = "";
    send(t);
  });
  document.querySelectorAll(".chip").forEach((b) => b.addEventListener("click", () => send(b.dataset.q)));
  add("Estás hablando con el bot de demostración de " + window.BIZ + ". Todo es ficticio. Escribe «hola».", "bot");
})();

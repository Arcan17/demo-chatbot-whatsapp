document.querySelectorAll("button[data-id]").forEach((b) => {
  b.addEventListener("click", async () => {
    const r = await fetch(`/inbox/handoffs/${b.dataset.id}/status`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: b.dataset.status }) });
    if (r.ok) document.getElementById("st-" + b.dataset.id).textContent = b.dataset.status;
    else alert("No se pudo actualizar (¿sesión vencida?)");
  });
});

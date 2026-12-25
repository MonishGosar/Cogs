// Team screen: save, stop and delete. The page reloads after each, so the server stays the truth.

async function ask(form, url, method, body) {
  const problem = form.querySelector(".problem");
  let message = "Internet nahi mil raha. Phir koshish kijiye.";
  try {
    const answer = await fetch(url, {
      method, headers: { "Content-Type": "application/json" }, body: body && JSON.stringify(body),
    });
    if (answer.ok) { location.reload(); return; }
    message = (await answer.json()).message;
  } catch { /* the message above already says it */ }
  problem.textContent = message;
  problem.hidden = false;
}

for (const form of document.querySelectorAll("form")) {
  const id = form.dataset.id;
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(form));
    ask(form, "/api/workers", "POST", { ...data, consent: data.consent === "on", id: id ? Number(id) : null });
  });
  form.querySelector("[data-do=stop]")?.addEventListener("click", () => ask(form, `/api/workers/${id}/stop`, "POST"));
  form.querySelector("[data-do=delete]")?.addEventListener("click", (event) => {
    const { name } = event.currentTarget.dataset;
    if (confirm(`${name} aur unke saare calls hamesha ke liye hat jayenge. Hatayein?`)) ask(form, `/api/workers/${id}`, "DELETE");
  });
}

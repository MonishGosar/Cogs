// Connected apps: save today's summary, or disconnect.

const problem = document.getElementById("problem");

async function ask(url) {
  let message = "No internet right now. Please try again.";
  problem.hidden = true;
  try {
    const answer = await fetch(url, { method: "POST" });
    const data = await answer.json();
    if (answer.ok) return data;
    message = data.message;
  } catch { /* the message above already says it */ }
  problem.textContent = message;
  problem.hidden = false;
}

document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-do]");
  if (!button) return;
  button.disabled = true;
  if (button.dataset.do === "disconnect" && await ask(`/api/apps/${button.dataset.name}/disconnect`)) location.reload();
  if (button.dataset.do === "summary") {
    const saved = await ask("/api/apps/notion/summary");
    if (saved) {
      const link = Object.assign(document.createElement("a"), { textContent: "Open today's page in Notion", target: "_blank", rel: "noreferrer" });
      if (/^https:\/\//.test(saved.url)) link.href = saved.url;
      button.replaceWith(link);
    }
  }
  button.disabled = false;
});

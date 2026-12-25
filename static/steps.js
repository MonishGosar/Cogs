// Steps screen: the list is the picture. In order, the steps join up. Side by side, they don't.

const form = document.getElementById("steps");
const list = document.getElementById("list");
const problem = form.querySelector(".problem");
const before = new Map([...list.children].map((row) => [row.dataset.was, Number(row.dataset.size)]));

function add(name = "") {
  const row = document.getElementById("row").content.cloneNode(true).querySelector("li");
  row.querySelector("input").value = name;
  row.dataset.was = "";
  // A step that already has people keeps them when a list with the same name is picked.
  row.querySelector(".aside").textContent = before.get(name) ? `${before.get(name)} people` : "";
  list.append(row);
  return row;
}

const draw = () => list.classList.toggle("apart", form.flow.value === "no");

for (const chip of form.querySelectorAll(".chip")) {
  chip.onclick = () => {
    list.replaceChildren();
    chip.dataset.steps.split("|").forEach((name) => add(name));
    form.flow.value = chip.dataset.flow;
    draw();
  };
}
form.addEventListener("change", draw);
document.getElementById("more").onclick = () => add().querySelector("input").focus();

list.onclick = (event) => {
  const row = event.target.closest("li");
  const what = event.target.dataset.do;
  if (what === "up") row.previousElementSibling?.before(row);
  if (what === "down") row.nextElementSibling?.after(row);
  if (what === "drop") row.remove();
  else if (what) event.target.focus();
};

form.onsubmit = async (event) => {
  event.preventDefault();
  const steps = [...list.children].map((row) => ({ name: row.querySelector("input").value, was: row.dataset.was }));
  const kept = new Set(steps.flatMap((step) => [step.was, step.name.trim()]));
  const loose = [...before].filter(([name, size]) => size && !kept.has(name));
  if (loose.length && !confirm(`${loose.map(([name, size]) => `${name} has ${size === 1 ? "1 person" : `${size} people`}`).join(", ")}. They stay on your team without a step. Save anyway?`)) return;
  let message = "No internet right now. Please try again.";
  problem.hidden = true;
  try {
    const answer = await fetch("/api/steps", {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ steps, flow: form.flow.value === "yes" }),
    });
    if (answer.ok) { location.href = "/team"; return; }
    message = (await answer.json()).message || "That's too many steps. Keep it to 50.";
  } catch { /* the message above already says it */ }
  problem.textContent = message;
  problem.hidden = false;
};

if (!list.children.length) add();
draw();

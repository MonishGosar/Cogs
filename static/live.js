// Today and Orders screens. The server draws the page; this fetches a fresh copy and swaps in what changed.

const $ = (id) => document.getElementById(id);
const PARTS = ["headline", "live", "dock"];
const drawn = Object.fromEntries(PARTS.map((id) => [id, $(id).innerHTML]));
const still = matchMedia("(prefers-reduced-motion: reduce)");
let timer;

async function refresh() {
  clearTimeout(timer);
  try {
    const answer = await fetch(location.pathname);
    if (!answer.ok) throw new Error(answer.status);
    const fresh = new DOMParser().parseFromString(await answer.text(), "text/html");
    if (fresh.getElementById("dock").dataset.sample !== $("dock").dataset.sample) { location.reload(); return; }  // signed in or out elsewhere
    for (const id of PARTS) swap(id, fresh.getElementById(id));
    $("dock").dataset.running = fresh.getElementById("dock").dataset.running;
    $("sky").style.cssText = fresh.getElementById("sky").style.cssText;
    document.querySelector(".time").textContent = fresh.querySelector(".time").textContent;
    $("note").hidden = true;
  } catch {
    $("note").textContent = `No internet right now. This is the list from ${document.querySelector(".time").textContent}.`;
    $("note").hidden = false;
  }
  plan();
}

function swap(id, next) {
  if (next.innerHTML === drawn[id]) return;
  const part = $(id);
  if (part.contains(document.activeElement) && document.activeElement.matches("input")) return;  // someone is typing
  const places = new Map([...part.querySelectorAll("[data-spot]")].map((n) => [n.dataset.spot, n.getBoundingClientRect()]));
  const open = [...part.querySelectorAll("details[open]")].map((n) => n.dataset.key);
  part.innerHTML = drawn[id] = next.innerHTML;
  for (const key of open) part.querySelector(`[data-key="${key}"]`)?.setAttribute("open", "");
  settle(part, places);
}

// The one animation: people glide from where they were to where they belong.
function settle(part, places) {
  if (still.matches) return;
  for (const node of part.querySelectorAll("[data-spot]")) {
    const before = places.get(node.dataset.spot);
    const after = node.getBoundingClientRect();
    const [x, y] = [before?.left - after.left, before?.top - after.top];
    if (!before?.height || !after.height || Math.abs(x) + Math.abs(y) < 1) continue;
    node.animate([{ transform: `translate(${x}px, ${y}px)` }, { transform: "none" }],
      { duration: 400, easing: "cubic-bezier(.2, .8, .2, 1)" });
  }
}

function plan() {
  clearTimeout(timer);
  timer = setTimeout(refresh, $("dock").dataset.running === "yes" ? 2000 : 30000);
}

async function send(url, body) {
  try {
    const answer = await fetch(url, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}),
    });
    const data = await answer.json();
    if (answer.ok) { await refresh(); if (data.message) toast(data.message); return true; }
    toast(data.message);
  } catch {
    toast("No internet right now. Please try again.");
  }
  return false;
}

let toastTimer;
function toast(message, undo) {
  clearTimeout(toastTimer);
  $("toast").replaceChildren(message);
  if (undo) {
    const button = document.createElement("button");
    Object.assign(button, { className: "quiet", type: "button", textContent: "Undo", onclick: undo });
    $("toast").append(button);
  }
  $("toast").hidden = false;
  toastTimer = setTimeout(() => { $("toast").hidden = true; }, 5000);
}

const DO = {
  call: () => toast("This is a sample team, so no phone will ring."),
  later: async () => { if (await send("/api/later")) scrollTo({ top: 0 }); },
  start: async () => { if (await send("/api/rounds")) scrollTo({ top: 0 }); },
  sorted: async ({ id, name }) => {
    if (!await send(`/api/calls/${id}/sorted`, { value: true })) return;
    toast(`${name} is marked as sorted.`, () => { $("toast").hidden = true; send(`/api/calls/${id}/sorted`, { value: false }); });
  },
};
DO.unsort = ({ id }) => send(`/api/calls/${id}/sorted`, { value: false });
DO.mail = async ({ name }) => {
  $("mail").textContent = "Reading your recent emails...";
  try {
    const answer = await fetch(`/api/apps/${name}/orders`, { method: "POST" });
    const data = await answer.json();
    if (!answer.ok) { $("mail").textContent = data.message; return; }
    $("mail").textContent = data.orders.length ? "" : `No new orders in ${data.read} recent emails.`;
    for (const order of data.orders) {
      const form = $("mail-order").content.cloneNode(true).firstElementChild;
      form.querySelector(".from").textContent = `${order.sender}: ${order.subject}`;
      for (const key of ["target", "what", "due"]) form.elements[key].value = order[key];
      $("mail").append(form);
    }
  } catch {
    $("mail").textContent = "No internet right now. Please try again.";
  }
};
DO.remove = async ({ id, name }) => {
  if (!confirm(`Remove ${name}? Its counts are deleted too, and this can't be undone.`)) return;
  try {
    const answer = await fetch(`/api/orders/${id}`, { method: "DELETE" });
    if (answer.ok) location.reload(); else toast((await answer.json()).message);
  } catch {
    toast("No internet right now. Please try again.");
  }
};
document.addEventListener("submit", async (event) => {
  const form = event.target;
  if (!form.dataset.url) return;
  event.preventDefault();
  const problem = form.querySelector(".problem");
  let message = "No internet right now. Please try again.";
  problem.hidden = true;
  try {
    const answer = await fetch(form.dataset.url, {
      method: form.dataset.method, headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.fromEntries(new FormData(form))),
    });
    if (answer.ok) {
      if (form.dataset.keep) { document.activeElement.blur(); const { message: news } = await answer.json(); await refresh(); toast(news); return; }
      if (form.closest("#mail")) { form.remove(); refresh(); } else location.reload();
      return;
    }
    message = (await answer.json()).message;
  } catch { /* the message above already says it */ }
  problem.textContent = message;
  problem.hidden = false;
});
document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-do]");
  if (button) DO[button.dataset.do](button.dataset);
});
document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });

plan();

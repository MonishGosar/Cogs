// Home screen. The server decides everything; this only draws it and keeps it fresh.

const LIVE = { queued: "Agla number", calling: "Call ja raha hai", processing: "Samajh rahe hain" };
const CARDS = { urgent: "Abhi call karo", stuck: "Atka", unclear: "Saaf nahi" };
const FOLDS = { fine: "Theek", no_answer: "Phone nahi uthaya", failed: "Call nahi laga" };

const $ = (id) => document.getElementById(id);
const still = matchMedia("(prefers-reduced-motion: reduce)");
let today = JSON.parse($("today").textContent);
let timer;

function el(tag, props, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (key in node) node[key] = value; else node.setAttribute(key, value);
  }
  node.append(...children.filter(Boolean));
  return node;
}

// --- Drawing ---------------------------------------------------------------

function who(person) {
  return el("span", { className: "who" }, el("b", {}, person.name), " ", el("span", {}, person.task));
}

function card(person, first) {
  const call = `${person.name} ko call karo`;
  // Only the first card gets the dark button: one screen, one answer to "kisko call karun?"
  const look = first ? "button" : "button line";
  return el("article", { className: "card", "data-id": person.id },
    el("header", {}, el("b", {}, person.name), el("span", { className: "aside" }, person.task)),
    el("p", { className: "what" }, person.text),
    person.need && el("p", { className: "need" }, "Chahiye: ", el("b", {}, person.need)),
    person.quote && el("blockquote", { lang: person.quote_lang }, `“${person.quote}”`),
    person.phone
      ? el("a", { className: look, href: `tel:${person.phone}` }, call)
      : el("button", { className: look, type: "button", onclick: () => toast("Yeh sample team hai, isliye phone nahi lagega.") }, call),
    el("button", { className: "quiet", type: "button", onclick: () => markSorted(person, true) }, "Ho gaya"));
}

function row(person, aside) {
  return el("li", { className: "row", "data-id": person.id }, who(person), aside,
    person.state === "done" && person.text && el("span", { className: "said" }, person.text));
}

function fold(key, title, people) {
  const again = (person) => key === "no_answer" && person.can_retry &&
    el("button", { className: "quiet", type: "button", onclick: () => send(`/api/calls/${person.id}/retry`) }, "Phir se call karo");
  return el("details", { className: "fold", "data-fold": key },
    el("summary", {}, el("span", { className: `badge ${key}` }, `${title} (${people.length})`)),
    el("ul", { className: "rows" }, ...people.map((person) => row(person, again(person)))));
}

function sections() {
  const done = today.people.filter((p) => p.state === "done" && !p.sorted);
  const live = today.people.filter((p) => p.state in LIVE);
  const out = [];
  let first = true;
  for (const [status, title] of Object.entries(CARDS)) {
    const people = done.filter((p) => p.status === status);
    if (!people.length) continue;
    out.push(el("section", { className: "group" },
      el("h2", { className: status === "unclear" ? "" : "sun" }, title),
      ...people.map((person) => { const c = card(person, first); first = false; return c; })));
  }
  if (live.length) {
    out.push(el("section", { className: "group" }, el("ul", { className: "rows" },
      ...live.map((p) => row(p, el("span", { className: "aside" }, LIVE[p.state]))))));
  }
  for (const [status, title] of Object.entries(FOLDS)) {
    const people = done.filter((p) => p.status === status);
    if (people.length) out.push(fold(status, title, people));
  }
  const sorted = today.people.filter((p) => p.sorted && p.state === "done");
  if (sorted.length) out.push(fold("sorted", "Suljh gaya", sorted));
  return out;
}

function draw() {
  const list = $("people");
  const places = new Map([...list.querySelectorAll("[data-id]")].map((n) => [n.dataset.id, n.getBoundingClientRect()]));
  const open = [...list.querySelectorAll("details[open]")].map((n) => n.dataset.fold);

  list.replaceChildren(...sections());
  for (const key of open) list.querySelector(`[data-fold="${key}"]`)?.setAttribute("open", "");

  $("sky").style.setProperty("--heat", today.heat);
  $("time").textContent = today.time;
  const lines = today.headline.map((line) => el("span", {}, line));
  if ($("headline").innerText.trim() !== today.headline.join("\n")) $("headline").replaceChildren(...lines);

  const cards = list.querySelector(".card");
  const button = $("call-all");
  const nobody = !today.people.length;
  button.className = cards ? "button line" : "button";
  button.disabled = today.running;
  button.textContent = today.running ? "Call chal rahe hain" : nobody ? "Team jodiye" : "Sabko call karo";

  settle(list, places);
}

// The one animation: people glide from where they were to where they belong.
function settle(list, places) {
  if (still.matches) return;
  for (const node of list.querySelectorAll("[data-id]")) {
    const before = places.get(node.dataset.id);
    const after = node.getBoundingClientRect();
    if (!before?.height || !after.height || Math.abs(before.top - after.top) < 1) continue;
    node.animate([{ transform: `translateY(${before.top - after.top}px)` }, { transform: "none" }],
      { duration: 400, easing: "cubic-bezier(.2, .8, .2, 1)" });
  }
}

let toastTimer;
function toast(message, undo) {
  clearTimeout(toastTimer);
  $("toast").replaceChildren(message, ...(undo ? [el("button", { className: "quiet", type: "button", onclick: undo }, "Wapas lao")] : []));
  $("toast").hidden = false;
  toastTimer = setTimeout(() => { $("toast").hidden = true; }, 5000);
}

// --- Talking to the server --------------------------------------------------

function show(next) {
  $("note").hidden = true;
  if (JSON.stringify(next) !== JSON.stringify(today)) { today = next; draw(); }
  plan();
}

function plan() {
  clearTimeout(timer);
  timer = setTimeout(refresh, today.running ? 2000 : 30000);
}

async function refresh() {
  try {
    const answer = await fetch("/api/today");
    if (!answer.ok) throw new Error(answer.status);
    show(await answer.json());
  } catch {
    $("note").textContent = `Internet nahi mil raha. Yeh ${today.time} ki list hai.`;
    $("note").hidden = false;
    plan();
  }
}

async function send(url, body) {
  try {
    const answer = await fetch(url, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}),
    });
    const next = await answer.json();
    if (answer.ok) { show(next); return true; }
    toast(next.message);
  } catch {
    toast("Internet nahi mil raha. Phir koshish kijiye.");
  }
  return false;
}

async function markSorted(person, value) {
  const saved = await send(`/api/calls/${person.id}/sorted`, { value });
  if (!saved) return;
  if (value) toast(`${person.name} ka kaam suljh gaya.`, () => { $("toast").hidden = true; markSorted(person, false); });
}

$("call-all").onclick = async () => {
  if (!today.people.length) { location.href = "/team"; return; }
  if (await send("/api/rounds")) scrollTo({ top: 0 });
};
document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });

draw();
plan();

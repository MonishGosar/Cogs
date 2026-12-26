// Team screen: read a pasted list, let the owner fix it, then save. The page reloads after a save.

const $ = (id) => document.getElementById(id);
const KEYS = ["name", "phone", "step", "task", "manager", "language"];
// Numbers that start with 00000 cannot ring anyone.
const EXAMPLE = `Name, Phone, Team, Work, Language
Asha, 00000 00011, Cutting, Shear 2, Marathi
Bharat, 00000 00012, Dispatch, Loading, Gujarati
Celine, 00000 00013, Quality check, Final check, English
Dinesh, 0000 14, Rolling, Stand 2, Hindi`;

async function ask(url, method, body, problem) {
  let message = "No internet right now. Please try again.";
  problem.hidden = true;
  try {
    const answer = await fetch(url, {
      method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}),
    });
    const data = await answer.json();
    if (answer.ok) return data;
    message = data.message || "That list is too long. Try 500 people at a time.";
  } catch { /* the message above already says it */ }
  problem.textContent = message;
  problem.hidden = false;
}

const read = (box) => Object.fromEntries(KEYS.map((key) => [key, box.querySelector(`[name=${key}]`).value]));
function fill(box, person) {
  for (const key of KEYS) box.querySelector(`[name=${key}]`).value = person[key] || (key === "language" ? "Hindi" : "");
  const phone = box.querySelector("[name=phone]");
  phone.value = phone.value.replace(/^\+91(\d{5})(\d{5})$/, "$1 $2");
}

// --- Adding ----------------------------------------------------------------

function show(people) {
  people = [...people].sort((a, b) => Boolean(b.problem) - Boolean(a.problem));  // the ones to fix come first
  $("found").replaceChildren(...people.map((person) => {
    const row = $("row").content.cloneNode(true).firstElementChild;
    fill(row, person);
    const problem = row.querySelector(".problem");
    problem.textContent = person.problem || "";
    problem.hidden = !person.problem;
    return row;
  }));
  count();
}

function count() {
  const total = $("found").children.length;
  const bad = $("found").querySelectorAll(".problem:not([hidden])").length;
  const people = (n) => `${n} ${n === 1 ? "person" : "people"}`;
  $("checked").hidden = !total;
  $("count").textContent = bad ? `${people(total)} found. ${bad} to fix.` : `${people(total)} found.`;
  $("save").textContent = `Add ${people(total)}`;
}

$("read").onclick = async () => {
  const data = await ask("/api/people/read", "POST", { text: $("paste").value }, $("read-problem"));
  if (!data) return;
  show(data.people);
  if (!data.people.length) {
    $("read-problem").textContent = "The list is empty. Paste at least one name and phone number.";
    $("read-problem").hidden = false;
  }
};
if ($("sheet")) $("sheet").onclick = async () => {
  const data = await ask("/api/apps/drive/people", "POST", { link: $("link").value }, $("read-problem"));
  if (data) show(data.people);
};
$("by-hand").onclick = () => {
  $("found").append($("row").content.cloneNode(true));
  count();
  $("found").lastElementChild.querySelector("input").focus();
};
if ($("example")) $("example").onclick = () => { $("paste").value = EXAMPLE; $("read").click(); };
$("file").onchange = async (event) => {
  const [file] = event.target.files;
  if (!file) return;
  $("paste").value = await file.text();
  event.target.value = "";
  $("read").click();
};
$("found").onclick = (event) => {
  if (event.target.dataset.do === "drop") { event.target.closest("li").remove(); count(); }
};
$("save").onclick = async () => {
  const people = [...$("found").children].map(read);
  const data = await ask("/api/people", "POST", { people, consent: $("consent").checked }, $("save-problem"));
  if (!data) return;
  if (!data.left.length) { location.reload(); return; }
  show(data.left);
  $("save-problem").textContent = `${data.added} saved. Fix the ones left here and save again.`;
  $("save-problem").hidden = false;
};

// --- Finding and changing --------------------------------------------------

if ($("find")) $("find").oninput = () => {
  const words = $("find").value.trim().toLowerCase();
  for (const group of document.querySelectorAll(".teams .group")) {
    const title = group.querySelector("h2").textContent.toLowerCase();
    let any = false;
    for (const row of group.querySelectorAll("li")) {
      row.hidden = !(title + row.textContent.toLowerCase()).includes(words);
      any ||= !row.hidden;
    }
    group.hidden = !any;
  }
};

for (const one of document.querySelectorAll(".one")) {
  one.addEventListener("toggle", () => {
    if (!one.open || one.querySelector("form")) return;
    const { id, person, calls } = one.dataset;
    const url = `/api/people/${id}`;
    one.append($("edit").content.cloneNode(true));
    const form = one.querySelector("form");
    const problem = form.querySelector(".problem");
    const done = (data) => { if (data) location.reload(); };
    fill(form, JSON.parse(person));
    // Their yes is asked for again only when it is missing or they stopped the calls.
    form.querySelector(".tick").hidden = calls === "yes";
    form.querySelector("[data-do=stop]").hidden = calls !== "yes";
    form.onsubmit = async (event) => {
      event.preventDefault();
      done(await ask(url, "PUT", { ...read(form), consent: form.querySelector("[name=consent]").checked }, problem));
    };
    form.querySelector("[data-do=stop]").onclick = async () => done(await ask(`${url}/stop`, "POST", null, problem));
    form.querySelector("[data-do=delete]").onclick = async () => {
      if (confirm(`Delete ${JSON.parse(person).name}? Their calls are deleted too, and this can't be undone.`)) {
        done(await ask(url, "DELETE", null, problem));
      }
    };
  });
}

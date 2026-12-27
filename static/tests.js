// Test calls screen: make a test, share its link, and follow it until the answer is in.

const $ = (id) => document.getElementById(id);
const form = $("new");
let toastTimer, timer;

function toast(message) {
  clearTimeout(toastTimer);
  $("toast").textContent = message;
  $("toast").hidden = false;
  toastTimer = setTimeout(() => { $("toast").hidden = true; }, 5000);
}

async function send(url, method, body) {
  try {
    const answer = await fetch(url, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
    const data = await answer.json();
    return answer.ok ? { data } : { message: data.message };
  } catch {
    return { message: "No internet right now. Please try again." };
  }
}

if (form) {
  const show = () => {
    const phone = form.elements.way.value === "phone";
    $("phone").hidden = !phone;
    const cases = form.elements.case;
    for (const option of cases.options) option.disabled = phone ? option.value === "demo" : "phone" in option.dataset;
    if (cases.selectedOptions[0].disabled) cases.value = "fine";
    form.querySelector("button[type=submit]").textContent = cases.value === "demo" ? "Create demo link" : "Make the test";
  };
  form.onchange = show;
  show();
  form.onsubmit = async (event) => {
    event.preventDefault();
    const problem = form.querySelector(".problem"), button = form.querySelector(".button");
    problem.hidden = button.disabled = true;
    const { name, language, case: act, way, phone, agreed } = form.elements;
    const { message } = await send("/api/tests", "POST",
      { name: name.value, language: language.value, case: act.value, way: way.value, phone: phone.value, agreed: agreed.checked });
    if (!message) { location.reload(); return; }
    button.disabled = false;
    problem.textContent = message;
    problem.hidden = false;
  };
}

document.addEventListener("click", async ({ target }) => {
  if (target.dataset.copy) {
    try { await navigator.clipboard.writeText(target.dataset.copy); toast("Link copied."); } catch { toast(target.dataset.copy); }
  }
  if (target.dataset.drop && confirm("Delete this test? What was said is deleted too, and this can't be undone.")) {
    const { message } = await send(`/api/tests/${target.dataset.drop}`, "DELETE");
    if (message) toast(message); else location.reload();
  }
});

// Swaps in the list only, so a half-filled form is left alone.
async function refresh() {
  clearTimeout(timer);
  try {
    const answer = await fetch(location.pathname);
    const fresh = new DOMParser().parseFromString(await answer.text(), "text/html");
    const list = document.querySelector("#tests .group .rows"), next = fresh.querySelector("#tests .group .rows");
    if (list.innerHTML !== next.innerHTML) {
      const open = [...list.querySelectorAll("details[open]")].map((n) => n.dataset.key);
      list.innerHTML = next.innerHTML;
      for (const one of list.querySelectorAll("details")) one.open = open.includes(one.dataset.key);
    }
    $("headline").innerHTML = fresh.getElementById("headline").innerHTML;
    $("tests").dataset.running = fresh.getElementById("tests").dataset.running;
  } catch { /* the next look may work */ }
  plan();
}
function plan() {
  clearTimeout(timer);
  if (form && document.querySelector(".one")) timer = setTimeout(refresh, $("tests").dataset.running === "yes" ? 4000 : 20000);
}
document.addEventListener("visibilitychange", () => { if (!document.hidden && document.querySelector(".one")) refresh(); });
plan();

// Process screen. The server draws the whole page; this fetches a fresh copy and swaps in what changed.

const work = $("work");
let drawn = work.innerHTML;
let timer;

function plan() {
  clearTimeout(timer);
  timer = setTimeout(refresh, work.dataset.running === "yes" ? 2000 : 30000);
  $("call-all").disabled = work.dataset.running === "yes";
  $("call-all").textContent = work.dataset.running === "yes" ? "Call chal rahe hain" : "Sabko call karo";
}

async function refresh() {
  try {
    const answer = await fetch("/kaam");
    if (!answer.ok) throw new Error(answer.status);
    const fresh = new DOMParser().parseFromString(await answer.text(), "text/html");
    const next = fresh.getElementById("work");
    if (next.innerHTML !== drawn) {
      drawn = next.innerHTML;
      const open = [...work.querySelectorAll("details[open]")].map((d) => d.closest("li").dataset.id);
      work.innerHTML = drawn;
      for (const id of open) work.querySelector(`[data-id="${id}"] details`)?.setAttribute("open", "");
    }
    work.dataset.running = next.dataset.running;
    $("sky").style.cssText = fresh.getElementById("sky").style.cssText;
    $("time").textContent = fresh.getElementById("time").textContent;
    const headline = fresh.getElementById("headline").innerHTML;
    if ($("headline").innerHTML !== headline) $("headline").innerHTML = headline;
    $("note").hidden = true;
  } catch {
    $("note").textContent = `Internet nahi mil raha. Yeh ${$("time").textContent} ki jaankari hai.`;
    $("note").hidden = false;
  }
  plan();
}

async function send(url, body) {
  try {
    const answer = await fetch(url, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}),
    });
    if (answer.ok) { await refresh(); return true; }
    toast((await answer.json()).message);
  } catch {
    toast("Internet nahi mil raha. Phir koshish kijiye.");
  }
  return false;
}

async function markSorted(id, name, value) {
  if (!await send(`/api/calls/${id}/sorted`, { value })) return;
  if (value) toast(`${name} ka kaam suljh gaya.`, () => { $("toast").hidden = true; markSorted(id, name, false); });
}

work.addEventListener("click", (event) => {
  const button = event.target.closest("[data-do]");
  if (!button) return;
  if (button.dataset.do === "call") toast("Yeh sample team hai, isliye phone nahi lagega.");
  else markSorted(button.closest("li").dataset.id, button.dataset.name, true);
});
$("call-all").onclick = async () => {
  if (!work.children.length) { location.href = "/team"; return; }
  if (await send("/api/rounds")) scrollTo({ top: 0 });
};
document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });

plan();

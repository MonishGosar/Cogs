// Plays the example call, one line after another, and marks the line being spoken.

const heard = document.getElementById("heard"), play = document.getElementById("play"), silent = document.getElementById("silent");
const lines = [...heard.querySelectorAll("li")];
const player = new Audio();
let now = -1, pause;

// All the sound comes with the page. The free server falls asleep, and then a clip asked for later can take a minute.
const fetched = lines.map((_, i) => `/static/call/${i + 1}.mp3?v=2`);
const clips = [...fetched];
fetched.forEach(async (address, i) => {
  try {
    const answer = await fetch(address);
    if (answer.ok) clips[i] = URL.createObjectURL(await answer.blob());
  } catch { /* the player asks for it again, and says so if that fails too */ }
});

function speak(line) {
  clearTimeout(pause);
  now = line;
  lines.forEach((row, i) => row.classList.toggle("now", i === line));
  heard.classList.toggle("on", line >= 0);
  play.textContent = line >= 0 ? "Stop" : "Play again";
  if (line < 0) { player.pause(); return; }
  player.src = clips[line];
  player.play().catch(() => fail(line));
}

function fail(line) {
  if (now !== line || line < 0) return;  // they pressed Stop, or it has moved on
  speak(-1);
  silent.hidden = false;
}

player.onended = () => { pause = setTimeout(() => speak(now + 1 < lines.length ? now + 1 : -1), 350); };
player.onerror = () => fail(now);
play.onclick = () => { silent.hidden = true; speak(now >= 0 ? -1 : 0); };

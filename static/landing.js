// Plays the example call, one line after another, and marks the line being spoken.

const heard = document.getElementById("heard"), play = document.getElementById("play");
const lines = [...heard.querySelectorAll("li")];
const player = new Audio();
let now = -1;

function speak(line) {
  now = line;
  lines.forEach((row, i) => row.classList.toggle("now", i === line));
  heard.classList.toggle("on", line >= 0);
  play.textContent = line >= 0 ? "Stop" : "Play again";
  if (line < 0) { player.pause(); return; }
  player.src = `/static/call/${line + 1}.mp3`;
  player.play().catch(() => { if (now === line) speak(-1); });
}

player.onended = () => setTimeout(() => { if (now >= 0) speak(now + 1 < lines.length ? now + 1 : -1); }, 350);
player.onerror = () => { if (now >= 0) speak(-1); };
play.onclick = () => speak(now >= 0 ? -1 : 0);

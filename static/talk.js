// A call in the browser. We speak, the person taps to answer, and taps again when they are done.

const $ = (id) => document.getElementById(id);
const button = $("talk"), { token, brand } = button.dataset;
const player = new Audio();
const LONGEST = 28000;  // Sarvam reads up to 30 seconds
let microphone, recorder, stopper, step = "start";

function show(name, title, label) {
  step = name;
  $("headline").textContent = title;
  button.textContent = label;
  button.disabled = name === "wait";
}

function fail(message) {
  $("problem").textContent = message;
  $("problem").hidden = false;
}

function line(who, words, english) {
  const row = document.createElement("li"), name = document.createElement("b"), said = document.createElement("span");
  name.textContent = who;
  said.textContent = words;
  row.append(name, said);
  if (english && english !== words) {
    const small = document.createElement("small");
    small.textContent = english;
    row.append(small);
  }
  $("said").append(row);
  row.scrollIntoView({ block: "nearest" });
}

async function post(what, body) {
  let answer, data;
  try {
    answer = await fetch(`/api/talk/${token}/${what}`, { method: "POST", body, headers: { "Content-Type": "application/octet-stream" } });
    data = await answer.json();
  } catch {
    throw new Error("No internet right now. Please try again.");
  }
  if (!answer.ok) throw new Error(data.message);
  return data;
}

async function say({ said, english, sound }) {
  line(brand, said, english);
  show("wait", `${brand} is speaking.`, "Listen first");
  player.src = `data:audio/mpeg;base64,${sound}`;
  try {
    await player.play();
    await new Promise((done) => { player.onended = player.onerror = done; });
  } catch { /* no sound: the words are on the page */ }
}

const yourTurn = () => show("answer", "Your turn.", "Tap to speak");

async function start() {
  try {
    microphone = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
  } catch {
    fail("The microphone is off. Allow it for this page in your browser, then try again.");
    return;
  }
  player.play().catch(() => {});  // iPhones allow sound later only if it was asked for during a tap
  show("wait", "Calling.", "One moment");
  try {
    const first = await post("start");
    $("notice").hidden = true;
    $("end").hidden = false;
    await say(first);
    if (step !== "over") yourTurn();
  } catch (error) {
    fail(error.message);
    show("start", "Ready to talk?", "Try again");
  }
}

function listen() {
  const parts = [];
  recorder = new MediaRecorder(microphone, { audioBitsPerSecond: 32000 });
  recorder.ondataavailable = ({ data }) => parts.push(data);
  recorder.onstop = () => { clearTimeout(stopper); if (step !== "over") answer(new Blob(parts)); };
  recorder.start();
  stopper = setTimeout(() => recorder.state === "recording" && recorder.stop(), LONGEST);
  show("listen", `${brand} is listening.`, "Done speaking");
}

async function answer(sound) {
  show("wait", `${brand} is thinking.`, "One moment");
  try {
    const reply = await post("answer", sound);
    line("You", reply.heard, reply.heard_english);
    await say(reply);
    if (reply.ended) over("The call has ended. Thank you.");
    else if (step !== "over") yourTurn();
  } catch (error) {
    if (step === "over") return;
    fail(error.message);
    yourTurn();
  }
}

function over(title) {
  step = "over";
  $("headline").textContent = title;
  button.hidden = $("end").hidden = true;
  microphone?.getTracks().forEach((track) => track.stop());
}

button.onclick = () => {
  $("problem").hidden = true;
  if (step === "start") start();
  else if (step === "answer") listen();
  else if (step === "listen") recorder.stop();
};
$("end").onclick = () => {
  player.pause();
  over("You ended the call.");
  post("end").catch(() => {});
};

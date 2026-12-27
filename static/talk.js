// A call in the browser. We speak, the person taps to answer, and taps again when they are done.

const $ = (id) => document.getElementById(id);
const button = $("talk"), { brand } = button.dataset;
let token = button.dataset.token;
const language = $("language");
if (language) {
  $("share").onclick = async () => {
    const link = new URL("/tests", location.origin);
    link.searchParams.set("language", language.value);
    try {
      await navigator.clipboard.writeText(link.href);
      $("share").textContent = "Link copied";
    } catch {
      window.prompt("Copy this demo link", link.href);
    }
  };
  language.onchange = () => { $("share").textContent = "Copy demo link"; };
}
const player = new Audio();
const LONGEST = 28000;  // Sarvam reads up to 30 seconds
let microphone, recorder, stopper, step = "start";
let finishAudio;

function show(name, title, label) {
  step = name;
  $("headline").textContent = title;
  button.textContent = label;
  button.disabled = name === "wait";
  for (const replay of $("said").querySelectorAll("button")) replay.disabled = name === "listen" || name === "wait";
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
  $("said").scrollTop = $("said").scrollHeight;
  return row;
}

function updateOrder(order) {
  if (!order || !$("plated")) return;
  $("plated").value = order.done;
  $("done").textContent = order.done.toLocaleString("en-IN");
  $("status").textContent = order.status;
  $("fact").textContent = order.fact;
  for (const key of ["promise", "action"]) {
    $(key).hidden = !order[key];
    $(key).textContent = order[key];
  }
}

async function post(what, body) {
  let answer, data;
  const opening = language && what === "start";
  try {
    const kind = /mp4|m4a|aac/.test(body?.type) ? "?kind=mp4" : /ogg/.test(body?.type) ? "?kind=ogg" : "";
    answer = await fetch(opening ? "/api/demo/start" : `/api/talk/${token}/${what}${kind}`, {
      method: "POST",
      body: opening ? JSON.stringify({ language: language.value, agreed: true }) : await body?.arrayBuffer(),
      headers: { "Content-Type": opening ? "application/json" : "application/octet-stream" },
    });
    data = await answer.json();
  } catch {
    throw new Error("No internet right now. Please try again.");
  }
  if (language && answer.status === 404) throw new Error("This call has ended.");
  if (!answer.ok) throw new Error(data.message);
  return data;
}

// Only the AI's replies can be replayed. They stay in this tab.
function play(row, sound) {
  finishAudio?.();
  return new Promise((resolve) => {
    const finish = (error) => {
      if (finishAudio !== finish) return;
      finishAudio = null;
      player.pause();
      row.classList.remove("speaking");
      if (error) fail("The sound didn’t play. Tap Replay or read the words below.");
      resolve();
    };
    finishAudio = finish;
    player.onended = () => finish();
    player.onerror = () => finish(true);
    row.classList.add("speaking");
    player.src = `data:audio/mpeg;base64,${sound}`;
    player.play().catch(() => finish(true));
  });
}

async function say({ said, english, sound }) {
  const follow = $("said").childElementCount && english.includes("?");
  const row = line(follow ? `${brand} · Follow-up` : brand, said, english);
  row.className = "agent";
  const replay = document.createElement("button");
  replay.className = "quiet";
  replay.textContent = "Replay";
  replay.onclick = () => { $("problem").hidden = true; play(row, sound); };
  row.querySelector("b").append(replay);
  $("said").scrollTop = $("said").scrollHeight;
  show("wait", `${brand} is speaking.`, "Listen first");
  await play(row, sound);
}

const yourTurn = () => show("answer", "Your turn.", "Tap to speak");

async function start() {
  if (!window.MediaRecorder) {
    fail("This browser cannot record audio. Open the link in a browser with microphone support.");
    return;
  }
  show("wait", "Allow microphone access.", "One moment");
  try {
    await openMicrophone();
    microphone.getAudioTracks().forEach((track) => track.enabled = false);
  } catch {
    fail("The microphone is off. Allow it for this page in your browser, then try again.");
    show("start", "Ready to talk?", "Try again");
    return;
  }
  show("wait", "Calling.", "One moment");
  if (language) language.disabled = true;
  try {
    const first = await post("start");
    if (language) {
      token = first.token;
      $("limit").hidden = true;
    }
    $("notice").hidden = true;
    if ($("plated")) $("brief").hidden = true;
    $("end").hidden = false;
    await say(first);
    if (step !== "over") yourTurn();
  } catch (error) {
    microphone.getTracks().forEach((track) => track.stop());
    if (language) language.disabled = false;
    fail(error.message);
    show("start", "Ready to talk?", "Try again");
  }
}

// Playback or an interruption can leave the old track muted.
async function openMicrophone() {
  const track = microphone?.getAudioTracks()[0];
  if (track && track.readyState === "live" && !track.muted) return;
  microphone?.getTracks().forEach((each) => each.stop());
  microphone = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
}

async function listen() {
  finishAudio?.();
  show("wait", "Opening the microphone.", "One moment");
  await openMicrophone();
  if (step === "over") {
    microphone.getTracks().forEach((track) => track.stop());
    return;
  }
  const parts = [];
  let failed = false;
  recorder = new MediaRecorder(microphone, { audioBitsPerSecond: 32000 });
  recorder.onerror = () => { failed = true; };
  recorder.ondataavailable = ({ data }) => data.size && parts.push(data);
  recorder.onstop = () => {
    clearTimeout(stopper);
    microphone.getAudioTracks().forEach((track) => track.enabled = false);
    if (step === "over") return;
    const sound = new Blob(parts, { type: recorder.mimeType || parts[0]?.type || "" });
    if (failed || !sound.size) {
      microphone.getTracks().forEach((track) => track.stop());
      fail("Nothing was recorded. Tap to speak again and wait for “Done speaking” before you start talking.");
      yourTurn();
      return;
    }
    answer(sound);
  };
  microphone.getAudioTracks().forEach((track) => track.enabled = true);
  recorder.start(1000);  // Collect audio throughout the answer, including Safari's final chunk.
  stopper = setTimeout(() => recorder.state === "recording" && recorder.stop(), LONGEST);
  show("listen", `${brand} is listening.`, "Done speaking");
}

async function answer(sound) {
  show("wait", `${brand} is thinking.`, "One moment");
  try {
    const reply = await post("answer", sound);
    if (step === "over") return;
    line("You", reply.heard, reply.heard_english);
    updateOrder(reply.order);
    if (reply.turn && $("turn")) {
      $("turn-number").textContent = reply.turn;
      $("turn").hidden = false;
    }
    await say(reply);
    if (step === "over") return;
    if (reply.ended) over("The call has ended. Thank you.");
    else if (reply.optional) show("answer", "Update saved.", "Add another update");
    else yourTurn();
  } catch (error) {
    if (step === "over") return;
    if (error.message === "This call has ended.") {
      over(error.message);
      return;
    }
    fail(error.message);
    yourTurn();
  }
}

function over(title) {
  finishAudio?.();
  clearTimeout(stopper);
  show("over", title, "");
  button.hidden = $("end").hidden = true;
  microphone?.getTracks().forEach((track) => track.stop());
}

button.onclick = () => {
  $("problem").hidden = true;
  if (step === "start") start();
  else if (step === "answer") {
    listen().catch(() => {
      microphone?.getTracks().forEach((track) => track.stop());
      if (step === "over") return;
      fail("Couldn’t start recording. Check your microphone and try again.");
      yourTurn();
    });
  }
  else if (step === "listen" && recorder.state === "recording") {
    show("wait", "Finishing your recording.", "One moment");
    recorder.stop();
  }
};
$("end").onclick = () => {
  over("You ended the call.");
  post("end").catch(() => {});
};

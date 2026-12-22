// Too Many Hats browser UI. No build step, no dependencies.
// The server sends ordered actions; this page performs them on the drawn robot.
// Every dynamic string is written with textContent.
"use strict";

const SESSION_PATTERN = /^[A-Za-z0-9_-]{1,64}$/;
const MOVE_MS = 600;
const GESTURE_MS = { nod: 1000, celebrate: 3400 }; // gestures are animations and take longer than a pose
const DRAWN_HATS = ["crown", "pirate", "chef"];

const $ = (id) => document.getElementById(id);
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const app = {
  session: "",
  modes: {},
  mode: "",
  threshold: 3,
  postures: [],
  played: new Set(),
  queue: Promise.resolve(),
  pending: 0,
  retryMs: 1000,
};

function showError(text) {
  $("error-text").textContent = text;
  $("error").hidden = false;
}

function errorText(detail, status) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) return detail.map((item) => item.msg || "Invalid request").join("; ");
  return `Request failed (${status})`;
}

function chooseSession(defaultSession) {
  const fromUrl = new URLSearchParams(location.search).get("session");
  if (fromUrl && SESSION_PATTERN.test(fromUrl)) return fromUrl;
  if (defaultSession) return defaultSession;
  let saved = null;
  try {
    saved = localStorage.getItem("hats.session");
  } catch (error) {
    saved = null;
  }
  if (saved && SESSION_PATTERN.test(saved)) return saved;
  const fresh = crypto.randomUUID ? crypto.randomUUID() : `s-${Date.now()}-${Math.floor(Math.random() * 1e9)}`;
  try {
    localStorage.setItem("hats.session", fresh);
  } catch (error) {
    // Private browsing: the session simply does not survive a reload.
  }
  return fresh;
}

function setPosture(posture) {
  const robot = $("robot");
  for (const name of app.postures) robot.classList.remove(`posture-${name}`);
  robot.classList.add(`posture-${app.postures.includes(posture) ? posture : "upright"}`);
}

function restingPosture(status) {
  if (status.finale_delivered) return "lower_head";
  if (status.fatigue_level >= status.threshold) return "droop";
  return status.fatigue_level > 1 ? "head_tilt" : "upright";
}

function wearHat(name) {
  for (const drawn of [...DRAWN_HATS, "generic"]) $(`hat-${drawn}`).classList.remove("worn");
  if (name) {
    const drawn = DRAWN_HATS.includes(name) ? name : "generic";
    if (drawn === "generic") $("hat-label").textContent = name;
    $(`hat-${drawn}`).classList.add("worn");
  }
  for (const button of $("hats").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(button.dataset.hat === name));
  }
}

// Draw one mode's controls: its hat buttons, and the story panel only where jobs pile up.
function renderMode(name) {
  const mode = app.modes[name];
  if (!mode) return;
  app.mode = name;
  $("mode").value = name;
  const story = mode.rules === "story";
  $("story-panel").hidden = !story;
  $("remove").hidden = !story; // a persona stays after its hat is gone
  const hats = $("hats");
  hats.replaceChildren();
  for (const [hatName, hat] of Object.entries(mode.hats)) {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.hat = hatName;
    button.textContent = hatName;
    button.title = hat.persona;
    button.setAttribute("aria-pressed", "false");
    button.addEventListener("click", () => send("hat_placed", hatName));
    hats.append(button);
  }
}

function renderStatus(status) {
  app.threshold = status.threshold;
  if (status.mode !== app.mode) renderMode(status.mode);
  wearHat(status.active_hat);
  $("persona").textContent = status.active_persona || "none";
  $("fatigue").textContent = `${status.fatigue_level} / ${status.threshold}`;
  const bar = $("fatigue-bar");
  bar.style.width = `${Math.min(100, (100 * status.fatigue_level) / status.threshold)}%`;
  bar.classList.toggle("full", status.fatigue_level >= status.threshold);
  const list = $("responsibilities");
  list.replaceChildren();
  for (const item of status.responsibilities) {
    const row = document.createElement("li");
    row.textContent = item;
    list.append(row);
  }
  $("no-responsibilities").hidden = status.responsibilities.length > 0;
}

function speak(text, waitMs) {
  if (!$("speak").checked || !("speechSynthesis" in window)) return sleep(waitMs);
  return new Promise((resolve) => {
    const utterance = new SpeechSynthesisUtterance(text);
    const timer = setTimeout(resolve, Math.max(waitMs * 3, 15000));
    const done = () => {
      clearTimeout(timer);
      resolve();
    };
    utterance.onend = done;
    utterance.onerror = done;
    window.speechSynthesis.speak(utterance);
  });
}

async function perform(action) {
  if (action.kind === "say") {
    const text = String(action.value);
    $("bubble").textContent = text;
    await speak(text, Math.max(1200, 45 * text.length));
  } else if (action.kind === "move") {
    const posture = String(action.value);
    setPosture(posture);
    await sleep(GESTURE_MS[posture] || MOVE_MS);
    if (GESTURE_MS[posture]) setPosture("upright"); // a gesture ends standing, as on the robot
  } else if (action.kind === "pause") {
    await sleep(1000 * Number(action.value));
  }
}

async function play(result) {
  $("note").textContent = "";
  if (result.kind === "hat_placed" && result.actions.length) wearHat(result.status.active_hat);
  if (result.kind === "reset" || result.kind === "mode_selected") {
    $("bubble").textContent = "";
    renderMode(result.status.mode); // before the robot stands up, so the new hats are there to click
    wearHat("");
  }
  for (const action of result.actions) await perform(action);
  renderStatus(result.status);
  if (result.message) $("note").textContent = result.message;
}

// One queue for everything: a result arriving during playback waits its turn and is never dropped.
function enqueue(result) {
  if (app.played.has(result.event_id)) return;
  app.played.add(result.event_id);
  app.pending += 1;
  app.queue = app.queue
    .then(() => play(result))
    .catch((error) => console.error(error))
    .finally(() => {
      app.pending -= 1;
    });
}

async function send(kind, value) {
  let response;
  try {
    response = await fetch(`api/sessions/${encodeURIComponent(app.session)}/events`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ kind, value: value || "" }),
    });
  } catch (error) {
    showError("The server did not answer.");
    return;
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    showError(errorText(body.detail, response.status));
    return;
  }
  $("error").hidden = true;
  enqueue(body);
}

function setConnection(connected) {
  const badge = $("connection");
  badge.textContent = connected ? "connected" : "reconnecting";
  badge.classList.toggle("connected", connected);
  badge.classList.toggle("reconnecting", !connected);
}

function connect() {
  const scheme = location.protocol === "https:" ? "wss:" : "ws:";
  const socket = new WebSocket(`${scheme}//${location.host}/api/sessions/${encodeURIComponent(app.session)}/ws`);
  socket.onopen = () => {
    app.retryMs = 1000;
    setConnection(true);
  };
  socket.onmessage = (message) => {
    const frame = JSON.parse(message.data);
    if (frame.type === "result") {
      enqueue(frame);
    } else if (frame.type === "status" && app.pending === 0) {
      renderStatus(frame.status);
      setPosture(restingPosture(frame.status));
    }
  };
  socket.onclose = () => {
    setConnection(false);
    setTimeout(connect, app.retryMs);
    app.retryMs = Math.min(10000, app.retryMs * 2);
  };
}

async function start() {
  let wardrobe;
  try {
    const response = await fetch("api/hats");
    if (!response.ok) throw new Error(String(response.status));
    wardrobe = await response.json();
  } catch (error) {
    showError("Could not load the hats from the server.");
    return;
  }
  app.threshold = wardrobe.threshold;
  app.postures = wardrobe.postures;
  app.modes = wardrobe.modes;
  app.session = chooseSession(wardrobe.default_session);
  $("session-id").textContent = app.session;

  for (const [name, mode] of Object.entries(wardrobe.modes)) {
    const option = document.createElement("option");
    option.value = name;
    option.textContent = mode.title;
    $("mode").append(option);
  }
  $("mode").addEventListener("change", () => {
    const chosen = $("mode").value;
    $("mode").value = app.mode; // the page changes mode when the server says so, not before
    send("mode_selected", chosen);
  });
  renderMode(wardrobe.default_mode);

  $("remove").addEventListener("click", () => send("hat_removed"));
  $("reset").addEventListener("click", () => send("reset"));
  $("error-dismiss").addEventListener("click", () => {
    $("error").hidden = true;
  });
  $("ask").addEventListener("submit", (event) => {
    event.preventDefault();
    const question = $("question").value.trim();
    if (!question) return;
    $("question").value = "";
    send("question", question);
  });

  connect();
}

start();

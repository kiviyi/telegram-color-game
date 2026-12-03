const $ = (selector) => document.querySelector(selector);
const API_BASE = "";
const api = (path) => `${API_BASE}${path}`;
import { soundEnabled, setSoundEnabled } from "/sound.js?v=audio-14";
const soundToggle = document.querySelector("#sound-toggle");
function updateSoundToggle() {
  soundToggle.textContent = soundEnabled() ? "Звук: вкл." : "Звук: выкл.";
  soundToggle.setAttribute("aria-label", soundEnabled() ? "Выключить звук" : "Включить звук");
  soundToggle.setAttribute("aria-pressed", String(soundEnabled()));
}
soundToggle.addEventListener("click", () => { setSoundEnabled(!soundEnabled()); updateSoundToggle(); });
updateSoundToggle();
const status = $("#status");
const gameMenu = $("#game-menu");
const lobby = $("#lobby");
const game = $("#game");
const raceLobby = $("#race-lobby");
const board = $("#board");
const colors = $("#colors");
let room = null;
let playerToken = null;
let pollTimer = null;
let setupDraft = null;
let readyRequestPending = false;
let raceRoom = null;
let raceToken = null;
let racePollTimer = null;
let racePollingGeneration = 0;
let raceModulePromise = null;
let raceConditionLap = 0;
let shooterRoom = null;
let shooterToken = null;
let shooterModulePromise = null;
let bomberRoom = null;
let bomberToken = null;
let bomberTimer = null;
let party = null;
let partyToken = null;
let partyTimer = null;
let partyJoining = false;
let partySeenGame = "";
const partyLobby = $("#party-lobby");

function showParty() {
  gameMenu.hidden = true;
  lobby.hidden = true;
  raceLobby.hidden = true;
  $("#shooter-lobby").hidden = true;
  $("#bomber-lobby").hidden = true;
  partyLobby.hidden = false;
  $("#back-to-menu").hidden = true;
  $("#back-to-party").hidden = true;
}
function renderParty() {
  if (!party) return;
  $("#party-code").textContent = party.code;
  $("#party-players").replaceChildren(...party.players.map((name) => {
    const item = document.createElement("li");
    item.textContent = name;
    return item;
  }));
  $("#party-host-actions").hidden = !party.host;
  $("#party-championship-toggle").textContent = party.championship ? "Завершить чемпионат" : "Начать чемпионат";
  $("#party-standings").replaceChildren(...party.standings.map((entry) => {
    const row = document.createElement("li");
    row.textContent = `${entry.name}: ${entry.points}`;
    return row;
  }));
  $("#party-history").textContent = party.history.map((round) => `${{ racing: "Гонки", shooter: "Шутер", bomber: "Бомбер", "color-track": "Цветная дорожка" }[round.game]}: ${round.awards.map((entry) => `${entry.name} +${entry.points}`).join(", ")}`).join(" · ");
  $("#party-current").textContent = party.game ? `Сейчас играем: ${{ racing: "Гонки", shooter: "Шутер", bomber: "Бомбер", "color-track": "Цветная дорожка" }[party.game]}` : "Ведущий выбирает игру.";
  $("#back-to-party").hidden = !partyLobby.hidden;
}
async function partyRequest(path, body) {
  const response = await fetch(api(path), { method: body === undefined ? "GET" : "POST", cache: "no-store", headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Не удалось связаться с компанией");
  return data;
}
function rememberParty(data) {
  party = data.party;
  partyToken = data.playerToken;
  partySeenGame = "";
  sessionStorage.setItem("party-session", JSON.stringify({ code: party.code, playerToken: partyToken }));
  showParty();
  renderParty();
  clearInterval(partyTimer);
  partyTimer = setInterval(pollParty, 1200);
}
async function pollParty() {
  if (!party || partyJoining) return;
  try {
    const response = await partyRequest(`/api/parties/${encodeURIComponent(party.code)}?playerToken=${encodeURIComponent(partyToken)}`);
    if (!party || response.party.code !== party.code) return;
    party = response.party;
    renderParty();
    if (party.gameCode && partySeenGame !== `${party.game}:${party.gameCode}`) await joinPartyGame();
  } catch (error) {
    if (error.message === "Компания не найдена" || error.message === "Участник не найден") {
      clearInterval(partyTimer);
      party = null;
      partyToken = null;
      sessionStorage.removeItem("party-session");
      partyLobby.hidden = true;
      gameMenu.hidden = false;
    } else $("#party-status").textContent = error.message;
  }
}
async function joinPartyGame() {
  if (partyJoining || !party) return;
  partyJoining = true;
  const key = `${party.game}:${party.gameCode}`;
  const code = encodeURIComponent(party.gameCode);
  try {
    if (party.game === "racing" && !$("#shooter").hidden) await leaveShooterRoom();
    if (party.game === "shooter" && !$("#racing").hidden) await leaveRaceRoom();
    if (party.game !== "color-track" && !game.hidden) await leaveGame();
    if (party.game === "bomber" && !$("#shooter").hidden) await leaveShooterRoom();
    if (party.game === "bomber" && !$("#racing").hidden) await leaveRaceRoom();
    if (party.game !== "bomber" && !$("#bomber-game").hidden) await leaveBomber();
    if (party.game === "color-track" && !$("#racing").hidden) await leaveRaceRoom();
    if (party.game === "color-track" && !$("#shooter").hidden) await leaveShooterRoom();
    if (party.game === "racing") {
      if (raceRoom?.code !== party.gameCode) await enterRaceRoom(await partyRequest(`/api/races/${code}/join`, {}));
    } else if (party.game === "shooter") {
      if (shooterRoom?.code !== party.gameCode) await enterShooterRoom(await partyRequest(`/api/shooter/rooms/${code}/join`, { playerName: sessionStorage.getItem("party-name") || "Игрок" }));
    } else if (party.game === "color-track") {
      if (room?.code !== party.gameCode) {
        const data = await partyRequest(`/api/rooms/${code}/join`, {});
        saveSession(data); render(data.room);
      }
    } else if (party.game === "bomber") {
      if (bomberRoom?.code !== party.gameCode) enterBomber(await partyRequest(`/api/bomber/rooms/${code}/join`, { name: sessionStorage.getItem("party-name") || "Игрок" }));
    }
    partySeenGame = key;
    if (party.championship) await partyRequest(`/api/parties/${encodeURIComponent(party.code)}/register`, { playerToken: partyToken, gameToken: { racing: raceToken, shooter: shooterToken, bomber: bomberToken, "color-track": playerToken }[party.game] });
    partyLobby.hidden = true;
    $("#back-to-party").hidden = false;
    $("#party-status").textContent = "";
  } catch (error) {
    $("#party-status").textContent = error.message;
  } finally { partyJoining = false; }
}
async function partyExitGame() {
  if (!$("#racing").hidden) await leaveRaceRoom();
  else if (!$("#shooter").hidden) await leaveShooterRoom();
  else if (!game.hidden) await leaveGame();
  else if (!$("#bomber-game").hidden) await leaveBomber();
  else { raceLobby.hidden = true; $("#shooter-lobby").hidden = true; $("#bomber-lobby").hidden = true; lobby.hidden = true; }
  showParty();
  renderParty();
}
$("#back-to-party").addEventListener("click", partyExitGame);
$("#party-create").addEventListener("click", async () => {
  try {
    const name = $("#party-name").value.trim() || "Игрок";
    sessionStorage.setItem("party-name", name);
    rememberParty(await partyRequest("/api/parties", { name }));
  } catch (error) { $("#party-entry-status").textContent = error.message; }
});
$("#party-join").addEventListener("click", async () => {
  try {
    const name = $("#party-name").value.trim() || "Игрок";
    sessionStorage.setItem("party-name", name);
    rememberParty(await partyRequest(`/api/parties/${encodeURIComponent($("#party-join-code").value.trim())}/join`, { name }));
  } catch (error) { $("#party-entry-status").textContent = error.message; }
});
$("#party-leave").addEventListener("click", async () => {
  await partyExitGame();
  if (party) await partyRequest(`/api/parties/${encodeURIComponent(party.code)}/leave`, { playerToken: partyToken }).catch(() => {});
  clearInterval(partyTimer);
  party = null;
  partyToken = null;
  sessionStorage.removeItem("party-session");
  partyLobby.hidden = true;
  gameMenu.hidden = false;
});
$("#party-championship-toggle").addEventListener("click", async () => {
  if (!party?.host) return;
  try {
    const data = await partyRequest(`/api/parties/${encodeURIComponent(party.code)}/championship`, { playerToken: partyToken, active: !party.championship });
    party = data.party;
    partySeenGame = "";
    $("#party-status").textContent = party.championship ? "Чемпионат начался! Выберите игру." : "Чемпионат завершён.";
    renderParty();
  } catch (error) { $("#party-status").textContent = error.message; }
});
document.querySelectorAll("[data-party-game]").forEach((button) => button.addEventListener("click", () => {
  if (!party?.host) return;
  if (button.dataset.partyGame === "color-track" && party.players.length !== 2) {
    $("#party-status").textContent = "Для цветной дорожки нужны ровно два игрока.";
    return;
  }
  partyLobby.hidden = true;
  $("#back-to-party").hidden = false;
  if (button.dataset.partyGame === "racing") {
    $("#race-player-count").value = party.players.length;
    $("#race-bot-count").value = 0;
    openRacing();
  } else if (button.dataset.partyGame === "shooter") {
    $("#shooter-player-count").value = Math.max(2, party.players.length);
    $("#shooter-bot-count").value = 0;
    if (party.championship) $("#shooter-mode").value = "ffa";
    $("#shooter-player-name").value = sessionStorage.getItem("party-name") || "Игрок";
    openShooter();
  } else if (button.dataset.partyGame === "bomber") {
    $("#bomber-count").value = Math.max(2, party.players.length);
    $("#bomber-bots").value = 0;
    $("#bomber-name").value = sessionStorage.getItem("party-name") || "Игрок";
    openBomber();
  } else openGame();
}));
async function publishPartyGame(gameName, data) {
  if (!party?.host) return;
  try {
    const response = await partyRequest(`/api/parties/${encodeURIComponent(party.code)}/launch`, { playerToken: partyToken, game: gameName, gameCode: data.room.code, gameToken: data.playerToken });
    party = response.party;
    partySeenGame = `${party.game}:${party.gameCode}`;
    if (party.championship) await partyRequest(`/api/parties/${encodeURIComponent(party.code)}/register`, { playerToken: partyToken, gameToken: data.playerToken });
    renderParty();
  } catch (error) { $("#party-status").textContent = error.message; }
}

$('.game-option.available[data-game="color-track"]').addEventListener("click", () => openGame());
$('.game-option.available[data-game="racing"]').addEventListener("click", openRacing);
$('.game-option.available[data-game="shooter"]').addEventListener("click", openShooter);
$('.game-option.available[data-game="bomber"]').addEventListener("click", openBomber);
$("#back-to-menu").addEventListener("click", () => {
  if (!raceLobby.hidden) {
    raceLobby.hidden = true;
    gameMenu.hidden = false;
    $("#back-to-menu").hidden = true;
    return;
  }
  if (!$("#bomber-lobby").hidden) {
    $("#bomber-lobby").hidden = true;
    gameMenu.hidden = false;
    $("#back-to-menu").hidden = true;
    if (party) showParty();
    return;
  }
  if (!$("#shooter-lobby").hidden) {
    $("#shooter-lobby").hidden = true;
    gameMenu.hidden = false;
    $("#back-to-menu").hidden = true;
    return;
  }
  if (!$("#racing").hidden) window.dispatchEvent(new Event("race:exit"));
  gameMenu.hidden = false;
  lobby.hidden = true;
  status.hidden = true;
  $("#back-to-menu").hidden = true;
  if (party) { showParty(); renderParty(); }
});
function openGame() {
  gameMenu.hidden = true;
  lobby.hidden = false;
  status.hidden = false;
  $("#back-to-menu").hidden = false;
}
function openRacing() {
  gameMenu.hidden = true;
  raceLobby.hidden = false;
  $("#back-to-menu").hidden = false;
  status.hidden = true;
  loadRaceModule().catch((error) => {
    $("#race-lobby-status").textContent = `Не удалось загрузить гонки: ${error.message}`;
  });
}
function loadRaceModule() {
  if (!raceModulePromise) {
    raceModulePromise = import("/race.js?v=audio-14").catch((error) => {
      raceModulePromise = null;
      throw error;
    });
  }
  return raceModulePromise;
}
window.addEventListener("race:exit", () => leaveRaceRoom());
window.addEventListener("race:closed", () => {
  $("#racing").hidden = true;
  raceLobby.hidden = true;
  gameMenu.hidden = false;
  $("#back-to-menu").hidden = true;
  if (party) { showParty(); renderParty(); }
});

$("#show-create").addEventListener("click", () => switchMode("create"));
$("#show-join").addEventListener("click", () => switchMode("join"));
$("#create-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  await send("/api/rooms", "POST", { roomCode: $("#custom-room-code").value.trim(), tilesCount: Number($("#tiles-count").value), colorsCount: Number($("#colors-count").value) }, (data) => {
    saveSession(data); $("#created-code").textContent = data.room.code; $("#room-created").hidden = false; render(data.room);
    publishPartyGame("color-track", data);
  });
});
$("#join-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const code = $("#room-code").value.trim();
  await send(`/api/rooms/${encodeURIComponent(code)}/join`, "POST", {}, (data) => { saveSession(data); render(data.room); });
});

function switchMode(mode) {
  const create = mode === "create";
  $("#create-form").hidden = !create; $("#join-form").hidden = create;
  $("#show-create").classList.toggle("active", create); $("#show-join").classList.toggle("active", !create);
}
$("#leave-game").addEventListener("click", leaveGame);
$("#exit-after-victory").addEventListener("click", leaveGame);
$("#continue-game").addEventListener("click", continueGame);
$("#finish-setup").addEventListener("click", finishSetup);

$("#race-show-create").addEventListener("click", () => switchRaceMode("create"));
$("#race-show-join").addEventListener("click", () => switchRaceMode("join"));
$("#race-create-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  await sendRace("/api/races", "POST", {
    roomCode: $("#race-custom-code").value.trim(),
    maxPlayers: Number($("#race-player-count").value),
    laps: Number($("#race-lap-count").value),
    timeOfDay: $("#race-time-of-day").value,
    weather: $("#race-weather").value,
    changingConditions: $("#race-changing-conditions").checked,
    map: $("#race-map").value,
    public: $("#race-public").checked,
    bots: Number($("#race-bot-count").value),
    botDifficulty: $("#race-bot-difficulty").value,
  }, async (data) => { await enterRaceRoom(data); await publishPartyGame("racing", data); });
});
$("#race-join-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const code = $("#race-room-code").value.trim();
  await sendRace(`/api/races/${encodeURIComponent(code)}/join`, "POST", {}, enterRaceRoom);
});
$("#race-reset").addEventListener("click", () => window.dispatchEvent(new Event("race:exit")));
document.addEventListener("click", (event) => {
  const action = event.target.closest("[data-race-action]")?.dataset.raceAction;
  if (action === "continue") continueRace();
  if (action === "exit") window.dispatchEvent(new Event("race:exit"));
});
window.addEventListener("race:closed", () => {
  racePollingGeneration++;
  clearInterval(racePollTimer);
  window.dispatchEvent(new Event("race:leave"));
  raceRoom = null;
  raceToken = null;
  sessionStorage.removeItem("race-session");
});

function switchRaceMode(mode) {
  const create = mode === "create";
  $("#race-create-form").hidden = !create;
  $("#race-join-form").hidden = create;
  $("#race-show-create").classList.toggle("active", create);
  $("#race-show-join").classList.toggle("active", !create);
  $("#race-lobby-status").textContent = "";
}
/* ---------------------------------------------------------------- шутер --- */
function openShooter() {
  gameMenu.hidden = true;
  $("#shooter-lobby").hidden = false;
  $("#back-to-menu").hidden = false;
  status.hidden = true;
  $("#shooter-lobby-status").textContent = "";
}
function openBomber() {
  gameMenu.hidden = true;
  $("#bomber-lobby").hidden = false;
  $("#back-to-menu").hidden = false;
  status.hidden = true;
}
function renderBomber(next) {
  bomberRoom = next;
  $("#bomber-heading").textContent = `Комната ${next.code} · раунд ${next.round}`;
  $("#bomber-message").textContent = next.winner ? `Победитель: ${next.winner}` : !next.started ? "Ожидаем игроков…" : next.players.map((p) => `${p.name}: ${p.score}${p.alive ? "" : " ✕"}`).join(" · ");
  $("#bomber-restart").hidden = !next.winner;
  const occupants = new Map(next.players.filter((p) => p.alive).map((p) => [`${p.x},${p.y}`, p]));
  const bombs = new Set(next.bombs.map((b) => `${b.x},${b.y}`));
  const cells = [];
  for (let y = 0; y < next.grid.length; y++) for (let x = 0; x < next.grid[y].length; x++) {
    const cell = document.createElement("div");
    const occupant = occupants.get(`${x},${y}`);
    cell.className = `bomber-cell ${next.grid[y][x] === "#" ? "solid" : next.grid[y][x] === "+" ? "block" : "floor"}${occupant?.me ? " self" : ""}`;
    cell.textContent = occupant ? occupant.bot ? "◆" : "●" : bombs.has(`${x},${y}`) ? "✹" : "";
    cell.title = occupant?.name || "";
    cells.push(cell);
  }
  $("#bomber-board").replaceChildren(...cells);
}
function enterBomber(data) {
  bomberToken = data.playerToken;
  sessionStorage.setItem("bomber-session", JSON.stringify({ code: data.room.code, playerToken: bomberToken }));
  $("#bomber-lobby").hidden = true;
  gameMenu.hidden = true;
  $("#back-to-menu").hidden = true;
  $("#bomber-game").hidden = false;
  $("#back-to-party").hidden = !party;
  renderBomber(data.room);
  clearInterval(bomberTimer);
  bomberTimer = setInterval(async () => {
    if (!bomberRoom || !bomberToken) return;
    try {
      const data = await partyRequest(`/api/bomber/rooms/${encodeURIComponent(bomberRoom.code)}?playerToken=${encodeURIComponent(bomberToken)}`);
      if (bomberRoom?.code === data.room.code && data.room.revision >= bomberRoom.revision) renderBomber(data.room);
    } catch { /* Next poll can recover a transient connection. */ }
  }, 250);
}
async function bomberAction(action) {
  if (!bomberRoom || !bomberToken) return;
  try {
    const data = await partyRequest(`/api/bomber/rooms/${encodeURIComponent(bomberRoom.code)}/action`, { playerToken: bomberToken, action });
    if (data.room.revision >= bomberRoom.revision) renderBomber(data.room);
  } catch (error) { $("#bomber-message").textContent = error.message; }
}
async function leaveBomber() {
  clearInterval(bomberTimer);
  const code = bomberRoom?.code;
  const token = bomberToken;
  bomberRoom = null;
  bomberToken = null;
  sessionStorage.removeItem("bomber-session");
  $("#bomber-game").hidden = true;
  if (code && token) await partyRequest(`/api/bomber/rooms/${encodeURIComponent(code)}/leave`, { playerToken: token }).catch(() => {});
  if (party) showParty();
  else { gameMenu.hidden = false; $("#bomber-lobby").hidden = true; }
}
$("#bomber-create").addEventListener("click", async () => {
  try {
    const data = await partyRequest("/api/bomber/rooms", { name: $("#bomber-name").value.trim(), maxPlayers: Number($("#bomber-count").value), bots: Number($("#bomber-bots").value) });
    enterBomber(data);
    await publishPartyGame("bomber", data);
  } catch (error) { $("#bomber-status").textContent = error.message; }
});
$("#bomber-join").addEventListener("click", async () => {
  try { enterBomber(await partyRequest(`/api/bomber/rooms/${encodeURIComponent($("#bomber-code").value.trim())}/join`, { name: $("#bomber-name").value.trim() })); }
  catch (error) { $("#bomber-status").textContent = error.message; }
});
$("#bomber-exit").addEventListener("click", leaveBomber);
$("#bomber-restart").addEventListener("click", () => bomberAction("restart"));
document.querySelectorAll("[data-bomber-action]").forEach((button) => button.addEventListener("click", () => bomberAction(button.dataset.bomberAction)));
document.addEventListener("keydown", (event) => {
  if ($("#bomber-game").hidden) return;
  const action = { ArrowUp: "up", KeyW: "up", ArrowDown: "down", KeyS: "down", ArrowLeft: "left", KeyA: "left", ArrowRight: "right", KeyD: "right", Space: "bomb" }[event.code];
  if (action) { event.preventDefault(); if (!event.repeat) bomberAction(action); }
});
function loadShooterModule() {
  if (!shooterModulePromise) {
    shooterModulePromise = import("/shooter.js?v=audio-14").catch((error) => {
      shooterModulePromise = null;
      throw error;
    });
  }
  return shooterModulePromise;
}
$("#shooter-show-create").addEventListener("click", () => switchShooterMode("create"));
$("#shooter-show-join").addEventListener("click", () => switchShooterMode("join"));
function switchShooterMode(mode) {
  const create = mode === "create";
  $("#shooter-create-form").hidden = !create;
  $("#shooter-join-form").hidden = create;
  $("#shooter-show-create").classList.toggle("active", create);
  $("#shooter-show-join").classList.toggle("active", !create);
  $("#shooter-lobby-status").textContent = "";
}
$("#shooter-create-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  await sendShooter("/api/shooter/rooms", "POST", {
    roomCode: $("#shooter-custom-code").value.trim(),
    mode: $("#shooter-mode").value,
    maxPlayers: Number($("#shooter-player-count").value),
    bots: Number($("#shooter-bot-count").value),
    playerName: $("#shooter-player-name").value.trim(),
    map: $("#shooter-map").value,
    public: $("#shooter-public").checked,
    botDifficulty: $("#shooter-bot-difficulty").value,
  }, async (data) => { await enterShooterRoom(data); await publishPartyGame("shooter", data); });
});
$("#shooter-join-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const code = $("#shooter-room-code").value.trim();
  await sendShooter(`/api/shooter/rooms/${encodeURIComponent(code)}/join`, "POST", {
    playerName: $("#shooter-join-name").value.trim(),
  }, enterShooterRoom);
});
$("#shooter-exit").addEventListener("click", () => leaveShooterRoom());
async function sendShooter(url, method, body, callback) {
  const message = $("#shooter-lobby-status");
  try {
    const response = await fetch(api(url), { method, headers: { "Content-Type": "application/json" }, body: method === "GET" ? undefined : JSON.stringify(body) });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Ошибка сервера");
    await callback(data);
  } catch (error) {
    message.textContent = error.message;
  }
}
async function enterShooterRoom(data) {
  try {
    await loadShooterModule();
  } catch (error) {
    $("#shooter-lobby-status").textContent = `Не удалось загрузить шутер: ${error.message}`;
    return;
  }
  shooterRoom = data.room;
  shooterToken = data.playerToken;
  sessionStorage.setItem("shooter-session", JSON.stringify({ code: shooterRoom.code, playerToken: shooterToken }));
  $("#shooter-lobby").hidden = true;
  gameMenu.hidden = true;
  $("#back-to-menu").hidden = true;
  $("#shooter").hidden = false;
  document.body.style.overflow = "hidden";
  try {
    await shooterModulePromise.then((module) => module.startShooter(shooterRoom, shooterToken));
  } catch (error) {
    $("#shooter-lobby-status").textContent = `Не удалось начать бой: ${error.message}`;
    $("#shooter").hidden = true;
    $("#shooter-lobby").hidden = false;
    document.body.style.overflow = "";
  }
}
async function leaveShooterRoom() {
  const current = shooterRoom;
  const token = shooterToken;
  shooterRoom = null;
  shooterToken = null;
  if (current && token) {
    await fetch(api(`/api/shooter/rooms/${encodeURIComponent(current.code)}/leave`), {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ playerToken: token }),
    }).catch(() => {});
  }
  if (shooterModulePromise) {
    const module = await shooterModulePromise.catch(() => null);
    if (module) module.stopShooter();
  }
  sessionStorage.removeItem("shooter-session");
  $("#shooter").hidden = true;
  $("#shooter-lobby").hidden = false;
  document.body.style.overflow = "";
  gameMenu.hidden = false;
  $("#back-to-menu").hidden = true;
  if (party) { showParty(); renderParty(); }
}
window.addEventListener("shooter:closed", () => {
  shooterRoom = null;
  shooterToken = null;
  sessionStorage.removeItem("shooter-session");
  if (shooterModulePromise) {
    shooterModulePromise.then((module) => module.stopShooter()).catch(() => {});
  }
  $("#shooter").hidden = true;
  $("#shooter-lobby").hidden = false;
  document.body.style.overflow = "";
  gameMenu.hidden = false;
  $("#back-to-menu").hidden = true;
  $("#shooter-lobby-status").textContent = "Комната закрыта.";
  if (party) { showParty(); renderParty(); }
});

async function sendRace(url, method, body, callback) {
  const message = $("#race-lobby-status");
  try {
    const response = await fetch(api(url), { method, headers: { "Content-Type": "application/json" }, body: method === "GET" ? undefined : JSON.stringify(body) });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Ошибка сервера");
    await callback(data);
  } catch (error) {
    message.textContent = error.message;
  }
}
async function enterRaceRoom(data) {
  try {
    await loadRaceModule();
  } catch (error) {
    $("#race-lobby-status").textContent = `Не удалось загрузить гонки: ${error.message}`;
    return;
  }
  raceRoom = data.room;
  raceToken = data.playerToken;
  raceConditionLap = raceRoom.conditionLap || 0;
  sessionStorage.setItem("race-session", JSON.stringify({ code: raceRoom.code, playerToken: raceToken }));
  raceLobby.hidden = true;
  $("#racing").hidden = false;
  $("#back-to-menu").hidden = true;
  gameMenu.hidden = true;
  window.dispatchEvent(new CustomEvent("race:join", { detail: { room: raceRoom, token: raceToken } }));
  startRacePolling();
}
function startRacePolling() {
  const generation = ++racePollingGeneration;
  clearInterval(racePollTimer);
  if (!raceRoom || !raceToken) return;
  const code = encodeURIComponent(raceRoom.code);
  const sessionToken = raceToken;
  let inFlight = false;
  // Short HTTP requests keep waiting/finished clients synchronized too. An
  // open SSE connection or heartbeat must never suppress room snapshots.
  const poll = async () => {
    if (generation !== racePollingGeneration || !raceRoom || raceToken !== sessionToken || encodeURIComponent(raceRoom.code) !== code || inFlight) return;
    inFlight = true;
    try {
      const signal = typeof AbortSignal !== "undefined" && typeof AbortSignal.timeout === "function" ? AbortSignal.timeout(2000) : undefined;
      const response = await fetch(api(`/api/races/${code}/snapshot`), {
        method: "POST",
        cache: "no-store",
        signal,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ playerToken: sessionToken }),
      });
      const data = response.ok ? await response.json() : null;
      if (generation !== racePollingGeneration || raceToken !== sessionToken || encodeURIComponent(raceRoom?.code) !== code) return;
      if (response.status === 403 || response.status === 404) window.dispatchEvent(new Event("race:closed"));
      else if (response.ok) window.dispatchEvent(new CustomEvent("race:session-snapshot", {
        detail: { room: data.room, token: sessionToken, code: raceRoom.code },
      }));
    } catch { /* A failed request is retried on the next poll. */ }
    finally { inFlight = false; }
  };
  racePollTimer = setInterval(poll, 250);
  poll();
}
window.addEventListener("race:session-snapshot", (event) => {
  const { room: nextRoom, token, code } = event.detail || {};
  if (!raceRoom || raceToken !== token || raceRoom.code !== code) return;
  if (!nextRoom || nextRoom.code !== code || Number(nextRoom.revision || 0) <= Number(raceRoom.revision || 0)) return;
  raceRoom = nextRoom;
  if (raceRoom.conditionLap > raceConditionLap) {
    raceConditionLap = raceRoom.conditionLap;
    window.dispatchEvent(new CustomEvent("race:conditions-changed", { detail: raceRoom }));
  }
  window.dispatchEvent(new CustomEvent("race:room-update", { detail: { room: raceRoom, token: raceToken } }));
});
async function continueRace() {
  if (!raceRoom || !raceToken) return;
  const sessionToken = raceToken;
  const sessionCode = raceRoom.code;
  await sendRace(`/api/races/${encodeURIComponent(sessionCode)}/ready`, "POST", { playerToken: sessionToken }, (data) => {
    if (raceToken !== sessionToken || raceRoom?.code !== sessionCode || Number(data.room.revision || 0) <= Number(raceRoom.revision || 0)) return;
    raceRoom = data.room;
    window.dispatchEvent(new CustomEvent("race:room-update", { detail: { room: raceRoom, token: raceToken } }));
  });
}
async function leaveRaceRoom() {
  const current = raceRoom;
  const currentToken = raceToken;
  const leaveRequest = current && currentToken
    ? sendRace(`/api/races/${encodeURIComponent(current.code)}/leave`, "POST", { playerToken: currentToken }, () => {})
    : Promise.resolve();
  clearInterval(racePollTimer);
  racePollingGeneration++;
  window.dispatchEvent(new Event("race:leave"));
  window.dispatchEvent(new Event("race:closed"));
  await leaveRequest;
}
function clearRaceSession() {
  raceRoom = null;
  raceToken = null;
  raceConditionLap = 0;
  sessionStorage.removeItem("race-session");
}
async function send(url, method, body, callback) {
  try {
    const response = await fetch(api(url), { method, headers: { "Content-Type": "application/json" }, body: method === "GET" ? undefined : JSON.stringify(body) });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Ошибка сервера");
    callback(data);
  } catch (error) { status.textContent = error.message; }
}
function saveSession(data) {
  room = data.room; playerToken = data.playerToken;
  setupDraft = null;
  // sessionStorage is isolated per browser tab. localStorage made every tab
  // become the same player after one tab created a room.
  sessionStorage.setItem("color-track-session", JSON.stringify({ code: room.code, playerToken }));
  gameMenu.hidden = true; lobby.hidden = true; status.hidden = false; game.hidden = false; $("#back-to-menu").hidden = true; startPolling();
}
function startPolling() {
  clearInterval(pollTimer);
  pollTimer = setInterval(async () => {
    if (!room) return;
    const response = await fetch(api(`/api/rooms/${room.code}?playerToken=${encodeURIComponent(playerToken)}`), { cache: "no-store" });
    if (response.ok) render((await response.json()).room);
  }, 700);
}
function render(nextRoom) {
  if (room?.code === nextRoom.code && Number.isInteger(room.revision) && Number.isInteger(nextRoom.revision) && nextRoom.revision < room.revision) return;
  const previousPhase = room ? getPhase(room) : null;
  const nextPhase = getPhase(nextRoom);
  if (nextPhase === "setup" && previousPhase !== "setup") {
    setupDraft = nextRoom.tiles ? [...nextRoom.tiles] : null;
    selectedSetupColor = null;
  }
  room = nextRoom;
  if (nextPhase === "setup" && setupDraft === null && room.tiles) setupDraft = [...room.tiles];
  const me = room.players.find((player) => player.token === playerToken);
  $("#game-code").textContent = `Комната: ${room.code}`;
  $("#players-info").textContent = `${room.players.length}/2 игрока`;
  $("#board-title").textContent = room.winner
    ? "Ваше поле — по нему двигалась ваша фишка"
    : room.started ? "Поле соперника" : "Поле соперника для расстановки";
  if (nextPhase === "waiting") $("#turn-status").textContent = "Ожидаем второго игрока...";
  else if (nextPhase === "setup") $("#turn-status").textContent = room.setupComplete ? `Расстановка сохранена. Игроков завершили: ${room.setupPlayers}/2` : "Расставьте цвета для поля соперника.";
  else if (room.winner) $("#turn-status").textContent = room.winner === playerToken ? "Вы победили!" : "Победил соперник.";
  else $("#turn-status").textContent = room.turn === (room.players.indexOf(me) + 1) ? "Ваш ход — выберите цвет." : "Ход соперника...";
  $("#game").classList.toggle("your-turn", room.started && !room.winner && room.turn === (room.players.indexOf(me) + 1));
  if (room.lastMove && !room.winner) status.textContent = `Вы пошли: ${room.lastMove}`;
  const displayedTiles = nextPhase === "setup" && setupDraft ? setupDraft : room.tiles;
  const displayedPosition = room.winner ? me?.position : room.opponentPosition;
  board.innerHTML = (displayedTiles || []).map((color, index) => {
    const playerHere = displayedPosition === index;
    const finish = index === displayedTiles.length - 1;
    return `<div class="tile color-${color} ${playerHere ? "opponent" : ""} ${nextPhase === "setup" ? "setup-tile" : ""}" data-index="${index}" title="Плитка ${index + 1}">${playerHere ? "●" : finish ? "🏁" : index + 1}</div>`;
  }).join("");
  const availableColors = ["red", "blue", "green", "yellow", "purple", "orange", "pink", "cyan"];
  const setupMode = nextPhase === "setup" && room.players.length === 2 && !room.setupComplete;
  colors.innerHTML = availableColors.slice(0, room.colorsCount).map((color) => `<button class="color-button color-${color}" data-color="${color}" ${setupMode ? "" : (!room.started || room.winner || room.turn !== (room.players.indexOf(me) + 1) ? "disabled" : "")}>${color}</button>`).join("");
  colors.querySelectorAll("button").forEach((button) => button.addEventListener("click", () => {
    if (setupMode) {
      selectedSetupColor = button.dataset.color;
      colors.querySelectorAll("button").forEach((item) => item.classList.toggle("selected", item === button));
    } else {
      move(button.dataset.color);
    }
  }));
  if (setupMode) board.querySelectorAll(".setup-tile").forEach((tile) => tile.addEventListener("click", () => chooseSetupColor(Number(tile.dataset.index))));
  $("#finish-setup").hidden = !setupMode || room.setupComplete;
  colors.hidden = Boolean(room.winner);
  $("#game-hint").hidden = Boolean(room.winner);
  $("#game-hint").textContent = nextPhase === "setup"
    ? "Выберите цвет и нажмите на плитки, чтобы расставить поле, по которому будет ходить соперник. После обеих расстановок начнётся раунд."
    : "Выберите цвет. Фишка переместится на ближайшую плитку этого цвета. При равном расстоянии движение идёт вперёд.";
  if (room.winner) showVictory(room.winner === playerToken);
  else $("#victory").hidden = true;
}
function getPhase(currentRoom) {
  return currentRoom.phase || (currentRoom.winner ? "finished" : currentRoom.started ? "playing" : currentRoom.players.length < 2 ? "waiting" : "setup");
}
function showVictory(isWinner) {
  $("#victory-message").textContent = isWinner ? "Победа!" : "Соперник победил.";
  const iAmReady = room.ready === true;
  const opponentIsReady = room.opponentReady === true;
  $("#ready-status").textContent = room.readyPlayers === 2
    ? "Оба готовы — начинаем раунд."
    : iAmReady
      ? "Вы готовы. Ждём подтверждения соперника."
      : opponentIsReady
        ? "Соперник готов — нажмите «Продолжить», чтобы начать раунд."
        : `Готовы продолжить: ${room.readyPlayers}/2`;
  $("#victory").hidden = false;
  $("#continue-game").textContent = iAmReady ? "Вы готовы — ждём соперника" : "Продолжить";
  // Readiness belongs to the current player only. Do not let another player's
  // confirmation disable this player's button; only lock it during our request.
  // Keep this clickable after one player is ready. The server treats ready
  // as idempotent, so a stale client state cannot block the other player.
  $("#continue-game").disabled = readyRequestPending || room.canContinue === false;
}
async function continueGame() {
  if (!room || !room.winner || room.canContinue === false || readyRequestPending) return;
  readyRequestPending = true;
  $("#continue-game").disabled = true;
  try {
    await send(`/api/rooms/${room.code}/ready`, "POST", { playerToken }, (data) => render(data.room));
  } finally {
    readyRequestPending = false;
    if (room?.winner) showVictory(room.winner === playerToken);
  }
}
async function move(color) { await send(`/api/rooms/${room.code}/move`, "POST", { playerToken, color }, (data) => render(data.room)); }
let selectedSetupColor = null;
function chooseSetupColor(index) {
  if (!selectedSetupColor || !setupDraft) return;
  setupDraft[index] = selectedSetupColor;
  render(room);
}
function finishSetup() {
  if (!setupDraft) return;
  send(`/api/rooms/${room.code}/setup`, "POST", { playerToken, colors: setupDraft }, (data) => {
    setupDraft = [...data.room.tiles];
    render(data.room);
  });
}
async function leaveGame() {
  if (room) await send(`/api/rooms/${room.code}/leave`, "POST", { playerToken }, () => {});
  clearInterval(pollTimer); room = null; playerToken = null;
  sessionStorage.removeItem("color-track-session"); game.hidden = true; gameMenu.hidden = false; lobby.hidden = true; $("#back-to-menu").hidden = true; $("#victory").hidden = true; status.hidden = true; status.textContent = "Вы вышли из игры.";
  if (party) { showParty(); renderParty(); }
}

const partySaved = JSON.parse(sessionStorage.getItem("party-session") || "null");
if (partySaved) {
  partyToken = partySaved.playerToken;
  partyRequest(`/api/parties/${encodeURIComponent(partySaved.code)}?playerToken=${encodeURIComponent(partyToken)}`)
    .then((data) => { party = data.party; partySeenGame = party.gameCode ? `${party.game}:${party.gameCode}` : ""; renderParty(); clearInterval(partyTimer); partyTimer = setInterval(pollParty, 1200); if (!sessionStorage.getItem("race-session") && !sessionStorage.getItem("shooter-session") && !sessionStorage.getItem("color-track-session") && !sessionStorage.getItem("bomber-session")) showParty(); })
    .catch(() => { party = null; partyToken = null; sessionStorage.removeItem("party-session"); });
}

const saved = JSON.parse(sessionStorage.getItem("color-track-session") || "null");
if (saved) {
  playerToken = saved.playerToken;
  fetch(api(`/api/rooms/${saved.code}?playerToken=${encodeURIComponent(playerToken)}`)).then(async (response) => {
    if (!response.ok) return;
    const data = await response.json(); room = data.room; setupDraft = null; gameMenu.hidden = true; lobby.hidden = true; status.hidden = false; $("#back-to-menu").hidden = true; game.hidden = false; render(room); startPolling();
  });
}

const shooterSaved = JSON.parse(sessionStorage.getItem("shooter-session") || "null");
const bomberSaved = JSON.parse(sessionStorage.getItem("bomber-session") || "null");
if (bomberSaved) partyRequest(`/api/bomber/rooms/${encodeURIComponent(bomberSaved.code)}?playerToken=${encodeURIComponent(bomberSaved.playerToken)}`)
  .then((data) => enterBomber({ room: data.room, playerToken: bomberSaved.playerToken }))
  .catch(() => sessionStorage.removeItem("bomber-session"));
if (shooterSaved) {
  fetch(api(`/api/shooter/rooms/${encodeURIComponent(shooterSaved.code)}?playerToken=${encodeURIComponent(shooterSaved.playerToken)}`))
    .then(async (response) => {
      if (!response.ok) {
        sessionStorage.removeItem("shooter-session");
        return;
      }
      const data = await response.json();
      await enterShooterRoom({ room: data.room, playerToken: shooterSaved.playerToken });
    })
    .catch(() => sessionStorage.removeItem("shooter-session"));
}

const publicMapNames = { classic: "Классика", harbor: "Портовый спринт", canyon: "Каньон", factory: "Завод", depot: "Контейнерный терминал", courtyard: "Песчаный двор" };
async function refreshPublicRooms(game) {
  const prefix = game === "racing" ? "race" : "shooter";
  const list = $(`#${prefix}-public-rooms`);
  const refresh = $(`#${prefix}-refresh-rooms`);
  if (refresh.disabled) return;
  refresh.disabled = true;
  try {
    const response = await fetch(api(`/api/public-rooms?game=${game}`), { cache: "no-store" });
    if (!response.ok) throw new Error("Не удалось получить комнаты");
    const data = await response.json();
    list.replaceChildren();
    if (!data.rooms.length) list.textContent = "Открытых комнат пока нет. Создайте свою!";
    for (const room of data.rooms) {
      const row = document.createElement("div");
      row.className = "public-room";
      const description = document.createElement("span");
      description.textContent = `${room.code} · ${publicMapNames[room.map] || room.map} · ${room.players}/${room.maxPlayers}${room.bots ? ` · ботов: ${room.bots}` : ""}${game === "shooter" ? (room.mode === "team" ? " · команды" : " · каждый за себя") : ""}`;
      const join = document.createElement("button");
      join.type = "button";
      join.textContent = "Войти";
      join.addEventListener("click", async () => {
        join.disabled = true;
        if (game === "racing") await sendRace(`/api/races/${encodeURIComponent(room.code)}/join`, "POST", {}, enterRaceRoom);
        else await sendShooter(`/api/shooter/rooms/${encodeURIComponent(room.code)}/join`, "POST", { playerName: $("#shooter-player-name").value.trim() }, enterShooterRoom);
        await refreshPublicRooms(game);
      });
      row.append(description, join);
      list.append(row);
    }
  } catch (error) {
    list.textContent = error.message;
  } finally { refresh.disabled = false; }
}
$("#race-refresh-rooms").addEventListener("click", () => refreshPublicRooms("racing"));
$("#shooter-refresh-rooms").addEventListener("click", () => refreshPublicRooms("shooter"));
for (const game of ["racing", "shooter"]) {
  $(`.game-option[data-game="${game}"]`).addEventListener("click", () => refreshPublicRooms(game));
}
setInterval(() => {
  if (!raceLobby.hidden) refreshPublicRooms("racing");
  if (!$("#shooter-lobby").hidden) refreshPublicRooms("shooter");
}, 5000);

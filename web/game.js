const $ = (selector) => document.querySelector(selector);
// Replace this with your Render backend URL after deploying app.py.
// Leave empty when the frontend and backend are served from the same address.
const API_BASE = "";
const api = (path) => `${API_BASE}${path}`;
const status = $("#status");
const lobby = $("#lobby");
const game = $("#game");
const board = $("#board");
const colors = $("#colors");
let room = null;
let playerToken = null;
let pollTimer = null;

$("#show-create").addEventListener("click", () => switchMode("create"));
$("#show-join").addEventListener("click", () => switchMode("join"));
$("#create-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  await send("/api/rooms", "POST", {
    tilesCount: Number($("#tiles-count").value), colorsCount: Number($("#colors-count").value),
  }, (data) => {
    saveSession(data);
    $("#created-code").textContent = data.room.code;
    $("#room-created").hidden = false;
    status.textContent = "Ожидаем второго игрока...";
    render(data.room);
  });
});
$("#join-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const code = $("#room-code").value.trim();
  await send(`/api/rooms/${code}/join`, "POST", {}, (data) => { saveSession(data); render(data.room); });
});

function switchMode(mode) {
  const create = mode === "create";
  $("#create-form").hidden = !create;
  $("#join-form").hidden = create;
  $("#show-create").classList.toggle("active", create);
  $("#show-join").classList.toggle("active", !create);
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
  room = data.room;
  playerToken = data.playerToken;
  localStorage.setItem("color-track-session", JSON.stringify({ code: room.code, playerToken }));
  lobby.hidden = true;
  game.hidden = false;
  startPolling();
}

function startPolling() {
  clearInterval(pollTimer);
  pollTimer = setInterval(async () => {
    if (!room) return;
    const response = await fetch(api(`/api/rooms/${room.code}`));
    if (response.ok) { room = (await response.json()).room; render(room); }
  }, 1000);
}

function render(nextRoom) {
  room = nextRoom;
  $("#game-code").textContent = `Комната: ${room.code}`;
  const me = room.players.find((player) => player.token === playerToken);
  const opponent = room.players.find((player) => player.token !== playerToken);
  $("#players-info").textContent = `${room.players.length}/2 игрока`;
  if (!room.started) $("#turn-status").textContent = "Ожидаем второго игрока...";
  else if (room.winner) $("#turn-status").textContent = room.winner === playerToken ? "Вы победили!" : "Победил соперник.";
  else $("#turn-status").textContent = `Ваша позиция: ${me.position + 1}. Позиция соперника: ${opponent?.position + 1 ?? "—"}`;

  board.innerHTML = room.tiles.map((color, index) => {
    const opponentHere = opponent?.position === index;
    const finish = index === room.tiles.length - 1;
    return `<div class="tile color-${color} ${opponentHere ? "opponent" : ""}" title="Плитка ${index + 1}">${opponentHere ? "●" : finish ? "🏁" : index + 1}</div>`;
  }).join("");
  colors.innerHTML = [...new Set(room.tiles)].map((color) => `<button class="color-button color-${color}" data-color="${color}" ${!room.started || room.winner ? "disabled" : ""}>${color}</button>`).join("");
  colors.querySelectorAll("button").forEach((button) => button.addEventListener("click", () => move(button.dataset.color)));
}

async function move(color) {
  await send(`/api/rooms/${room.code}/move`, "POST", { playerToken, color }, (data) => render(data.room));
}

const saved = JSON.parse(localStorage.getItem("color-track-session") || "null");
if (saved) {
  fetch(api(`/api/rooms/${saved.code}`)).then(async (response) => {
    if (!response.ok) return;
    playerToken = saved.playerToken;
    const data = await response.json();
    if (data.room.players.some((player) => player.token === playerToken)) { lobby.hidden = true; game.hidden = false; render(data.room); startPolling(); }
  });
}

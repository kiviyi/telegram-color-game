const $ = (selector) => document.querySelector(selector);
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
  await send("/api/rooms", "POST", { roomCode: $("#custom-room-code").value.trim(), tilesCount: Number($("#tiles-count").value), colorsCount: Number($("#colors-count").value) }, (data) => {
    saveSession(data); $("#created-code").textContent = data.room.code; $("#room-created").hidden = false; render(data.room);
  });
});
$("#join-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const code = $("#room-code").value.trim();
  await send(`/api/rooms/${code}/join`, "POST", {}, (data) => { saveSession(data); render(data.room); });
});

function switchMode(mode) {
  const create = mode === "create";
  $("#create-form").hidden = !create; $("#join-form").hidden = create;
  $("#show-create").classList.toggle("active", create); $("#show-join").classList.toggle("active", !create);
}
$("#leave-game").addEventListener("click", leaveGame);
$("#exit-after-victory").addEventListener("click", leaveGame);
$("#continue-game").addEventListener("click", () => send(`/api/rooms/${room.code}/ready`, "POST", { playerToken }, (data) => render(data.room)));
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
  // sessionStorage is isolated per browser tab. localStorage made every tab
  // become the same player after one tab created a room.
  sessionStorage.setItem("color-track-session", JSON.stringify({ code: room.code, playerToken }));
  lobby.hidden = true; game.hidden = false; startPolling();
}
function startPolling() {
  clearInterval(pollTimer);
  pollTimer = setInterval(async () => {
    if (!room) return;
    const response = await fetch(api(`/api/rooms/${room.code}?playerToken=${encodeURIComponent(playerToken)}`));
    if (response.ok) { room = (await response.json()).room; render(room); }
  }, 700);
}
function render(nextRoom) {
  room = nextRoom;
  const me = room.players.find((player) => player.token === playerToken);
  $("#game-code").textContent = `Комната: ${room.code}`;
  $("#players-info").textContent = `${room.players.length}/2 игрока`;
  $("#board-title").textContent = room.started ? "Поле соперника" : "Поле появится после подключения соперника";
  if (!room.started) $("#turn-status").textContent = "Ожидаем второго игрока...";
  else if (room.winner) $("#turn-status").textContent = room.winner === playerToken ? "Вы победили!" : "Победил соперник.";
  else $("#turn-status").textContent = room.turn === (room.players.indexOf(me) + 1) ? "Ваш ход — выберите цвет." : "Ход соперника...";
  $("#game").classList.toggle("your-turn", room.started && !room.winner && room.turn === (room.players.indexOf(me) + 1));
  if (room.lastMove && !room.winner) status.textContent = `Вы пошли: ${room.lastMove}`;
  board.innerHTML = (room.tiles || []).map((color, index) => {
    const opponentHere = room.opponentPosition === index;
    const finish = index === room.tiles.length - 1;
    return `<div class="tile color-${color} ${opponentHere ? "opponent" : ""}" title="Плитка ${index + 1}">${opponentHere ? "●" : finish ? "🏁" : index + 1}</div>`;
  }).join("");
  const availableColors = ["red", "blue", "green", "yellow", "purple", "orange", "pink", "cyan"];
  colors.innerHTML = availableColors.slice(0, room.colorsCount).map((color) => `<button class="color-button color-${color}" data-color="${color}" ${!room.started || room.winner || room.turn !== (room.players.indexOf(me) + 1) ? "disabled" : ""}>${color}</button>`).join("");
  colors.querySelectorAll("button").forEach((button) => button.addEventListener("click", () => move(button.dataset.color)));
  if (room.winner) showVictory(room.winner === playerToken);
}
function showVictory(isWinner) {
  $("#victory-message").textContent = isWinner ? "Победа!" : "Соперник победил.";
  $("#ready-status").textContent = room.readyPlayers === 2 ? "Оба готовы — начинаем раунд." : `Готовы продолжить: ${room.readyPlayers}/2`;
  $("#victory").hidden = false;
  $("#continue-game").disabled = room.ready;
}
async function move(color) { await send(`/api/rooms/${room.code}/move`, "POST", { playerToken, color }, (data) => render(data.room)); }
async function leaveGame() {
  if (room) await send(`/api/rooms/${room.code}/leave`, "POST", { playerToken }, () => {});
  clearInterval(pollTimer); room = null; playerToken = null;
  sessionStorage.removeItem("color-track-session"); game.hidden = true; lobby.hidden = false; $("#victory").hidden = true; status.textContent = "Вы вышли из игры.";
}

const saved = JSON.parse(sessionStorage.getItem("color-track-session") || "null");
if (saved) {
  playerToken = saved.playerToken;
  fetch(api(`/api/rooms/${saved.code}?playerToken=${encodeURIComponent(playerToken)}`)).then(async (response) => {
    if (!response.ok) return;
    const data = await response.json(); room = data.room; lobby.hidden = true; game.hidden = false; render(room); startPolling();
  });
}

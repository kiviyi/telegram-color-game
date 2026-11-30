import os
import random
import secrets
import threading
import re
from dataclasses import dataclass, field
from typing import Any

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(BASE_DIR, "web")
app = Flask(__name__, static_folder=None)
CORS(app)

COLORS = ["red", "blue", "green", "yellow", "purple", "orange", "pink", "cyan"]
rooms: dict[str, "Room"] = {}
rooms_lock = threading.Lock()


@dataclass
class Player:
    token: str
    field: list[str]
    position: int = 0
    ready: bool = False
    setup_complete: bool = False


@dataclass
class Room:
    code: str
    tiles_count: int
    colors_count: int
    players: list[Player] = field(default_factory=list)
    started: bool = False
    winner: str | None = None
    turn: int | None = None
    last_move: dict[str, str] = field(default_factory=dict)
    revision: int = 0


def make_code() -> str:
    while True:
        code = f"{random.randint(0, 999999):06d}"
        if code not in rooms:
            return code


def find_player(room: Room, token: str) -> Player | None:
    return next((player for player in room.players if player.token == token), None)


def room_view(room: Room, token: str | None = None) -> dict[str, Any]:
    me_index = next((i for i, player in enumerate(room.players) if player.token == token), None)
    opponent = room.players[1 - me_index] if me_index is not None and len(room.players) == 2 else None
    current_player = find_player(room, token) if token else None
    # In the active round each player sees the opponent's field. After the
    # round, reveal the field their own piece moved across.
    visible_field = (
        current_player.field if room.winner and current_player
        else opponent.field if opponent
        else None
    )
    return {
        "code": room.code,
        "tiles": visible_field,
        "visibleFieldOwner": current_player.token if room.winner and current_player else (opponent.token if opponent else None),
        "tilesCount": room.tiles_count,
        "colorsCount": room.colors_count,
        "started": room.started,
        "phase": "finished" if room.winner else ("playing" if room.started else ("waiting" if len(room.players) < 2 else "setup")),
        "winner": room.winner,
        "turn": room.turn,
        "yourToken": token,
        "players": [
            {"token": player.token, "position": player.position, "number": index + 1}
            for index, player in enumerate(room.players)
        ],
        "opponentPosition": opponent.position if opponent else None,
        "ready": find_player(room, token).ready if token and find_player(room, token) else False,
        "canContinue": bool(room.winner and current_player and not current_player.ready),
        "readyPlayers": sum(player.ready for player in room.players),
        "opponentReady": opponent.ready if opponent else False,
        "lastMove": room.last_move.get(token) if token else None,
        "setupComplete": current_player.setup_complete if current_player else False,
        "setupPlayers": sum(player.setup_complete for player in room.players),
        "revision": room.revision,
    }


def prepare_next_round(room: Room) -> None:
    for player in room.players:
        player.position = 0
        player.ready = False
        player.setup_complete = False
    room.winner = None
    room.started = False
    room.turn = None
    room.last_move = {}


@app.get("/")
def index():
    response = send_from_directory(WEB_DIR, "index.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response


@app.get("/<path:filename>")
def static_files(filename):
    response = send_from_directory(WEB_DIR, filename)
    if filename.endswith((".js", ".css")):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response


@app.after_request
def prevent_api_caching(response):
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response


@app.get("/api/health")
def health():
    return jsonify({"status": "ok"})


@app.post("/api/rooms")
def create_room():
    payload = request.get_json(silent=True) or {}
    try:
        tiles_count = int(payload.get("tilesCount", 10))
        colors_count = int(payload.get("colorsCount", 4))
    except (TypeError, ValueError):
        return jsonify({"error": "Некорректные настройки комнаты"}), 400
    if not 5 <= tiles_count <= 100 or not 2 <= colors_count <= min(len(COLORS), tiles_count):
        return jsonify({"error": "Плитки: 5-100; цвета: 2-8"}), 400

    with rooms_lock:
        requested_code = str(payload.get("roomCode", "")).strip()
        if requested_code:
            if len(requested_code) > 64 or not re.fullmatch(r"[A-Za-z0-9_-]+", requested_code):
                return jsonify({"error": "Код должен содержать только латинские буквы, цифры, _ или -"}), 400
            if requested_code in rooms:
                return jsonify({"error": "Комната с таким кодом уже существует"}), 409
            code = requested_code
        else:
            code = make_code()
        token = secrets.token_urlsafe(16)
        room = Room(
            code=code,
            tiles_count=tiles_count,
            colors_count=colors_count,
        )
        room.players.append(Player(token=token, field=[random.choice(COLORS[:colors_count]) for _ in range(tiles_count)]))
        rooms[code] = room
        return jsonify({"room": room_view(room, token), "playerToken": token}), 201


@app.post("/api/rooms/<code>/join")
def join_room(code: str):
    with rooms_lock:
        room = rooms.get(code)
        if room is None:
            return jsonify({"error": "Комната не найдена"}), 404
        if len(room.players) >= 2:
            return jsonify({"error": "Комната уже заполнена"}), 409
        token = secrets.token_urlsafe(16)
        room.players.append(Player(token=token, field=[random.choice(COLORS[:room.colors_count]) for _ in range(room.tiles_count)]))
        room.started = False
        room.revision += 1
        return jsonify({"room": room_view(room, token), "playerToken": token})


@app.get("/api/rooms/<code>")
def get_room(code: str):
    token = request.args.get("playerToken", "")
    with rooms_lock:
        room = rooms.get(code)
        if room is None:
            return jsonify({"error": "Комната не найдена"}), 404
        if find_player(room, token) is None:
            return jsonify({"error": "Игрок не найден"}), 403
        return jsonify({"room": room_view(room, token)})


@app.post("/api/rooms/<code>/move")
def move(code: str):
    payload = request.get_json(silent=True) or {}
    token = payload.get("playerToken", "")
    selected_color = payload.get("color", "")
    with rooms_lock:
        room = rooms.get(code)
        if room is None:
            return jsonify({"error": "Комната не найдена"}), 404
        player_index = next((i for i, player in enumerate(room.players) if player.token == token), None)
        if player_index is None:
            return jsonify({"error": "Игрок не найден"}), 403
        if not room.started:
            return jsonify({"error": "Ожидаем второго игрока"}), 409
        if room.winner:
            return jsonify({"room": room_view(room, token)})
        if room.turn != player_index + 1:
            return jsonify({"error": "Сейчас ход другого игрока"}), 409

        # The player sees the opponent's field, but their own move is calculated
        # on their hidden field. The opponent will see this movement on the next poll.
        player = room.players[player_index]
        candidates = [i for i, color in enumerate(player.field) if color == selected_color and i != player.position]
        if not candidates:
            return jsonify({"error": "На поле нет другой плитки этого цвета"}), 400
        previous_position = player.position
        player.position = min(candidates, key=lambda i: (abs(i - player.position), -i))
        room.last_move[player.token] = "ближе" if player.position > previous_position else "дальше"
        if player.position == room.tiles_count - 1:
            room.winner = player.token
            # The client displays the win animation, then asks for a fresh round.
        else:
            room.turn = 2 if room.turn == 1 else 1
        room.revision += 1
        return jsonify({"room": room_view(room, token)})


@app.post("/api/rooms/<code>/setup")
def setup(code: str):
    payload = request.get_json(silent=True) or {}
    token = payload.get("playerToken", "")
    colors = payload.get("colors")
    with rooms_lock:
        room = rooms.get(code)
        if room is None:
            return jsonify({"error": "Комната не найдена"}), 404
        player = find_player(room, token)
        if player is None:
            return jsonify({"error": "Игрок не найден"}), 403
        if room.started:
            return jsonify({"error": "Игра уже началась"}), 409
        opponent = next((current for current in room.players if current.token != token), None)
        if opponent is None:
            return jsonify({"error": "Ожидаем второго игрока"}), 409
        if not isinstance(colors, list) or len(colors) != room.tiles_count or any(color not in COLORS[:room.colors_count] for color in colors):
            return jsonify({"error": "Нужно выбрать цвет для каждой плитки"}), 400
        opponent.field = colors
        player.setup_complete = True
        if len(room.players) == 2 and all(current.setup_complete for current in room.players):
            room.started = True
            room.turn = random.randint(1, 2)
        room.revision += 1
        return jsonify({"room": room_view(room, token)})


@app.post("/api/rooms/<code>/ready")
def ready(code: str):
    token = (request.get_json(silent=True) or {}).get("playerToken", "")
    with rooms_lock:
        room = rooms.get(code)
        if room is None:
            return jsonify({"error": "Комната не найдена"}), 404
        if find_player(room, token) is None:
            return jsonify({"error": "Игрок не найден"}), 403
        player = find_player(room, token)
        if player is None:
            return jsonify({"error": "Игрок не найден"}), 403
        if room.winner:
            player.ready = True
            if len(room.players) == 2 and all(current.ready for current in room.players):
                # Both players agreed to continue: return to board setup.
                # The next round begins only after both submit their fields.
                prepare_next_round(room)
            room.revision += 1
        return jsonify({"room": room_view(room, token)})


@app.post("/api/rooms/<code>/leave")
def leave(code: str):
    token = (request.get_json(silent=True) or {}).get("playerToken", "")
    with rooms_lock:
        room = rooms.get(code)
        if room is None:
            return jsonify({"error": "Комната не найдена"}), 404
        if find_player(room, token) is None:
            return jsonify({"error": "Игрок не найден"}), 403
        room.players = [player for player in room.players if player.token != token]
        if not room.players:
            del rooms[code]
        else:
            room.started = False
            room.winner = None
            room.turn = None
            room.last_move = {}
            room.players[0].ready = False
            room.players[0].setup_complete = False
        if code in rooms:
            room.revision += 1
        return jsonify({"ok": True})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)

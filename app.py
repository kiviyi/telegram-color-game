import random
import secrets
import threading
from dataclasses import dataclass, field
from typing import Any
import os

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
    position: int = 0


@dataclass
class Room:
    code: str
    tiles_count: int
    colors_count: int
    tiles: list[str]
    players: list[Player] = field(default_factory=list)
    started: bool = False
    winner: str | None = None


def make_code() -> str:
    while True:
        code = f"{random.randint(0, 999999):06d}"
        if code not in rooms:
            return code


def room_view(room: Room) -> dict[str, Any]:
    return {
        "code": room.code,
        "tiles": room.tiles,
        "tilesCount": room.tiles_count,
        "colorsCount": room.colors_count,
        "started": room.started,
        "winner": room.winner,
        "players": [
            {"token": player.token, "position": player.position, "number": index + 1}
            for index, player in enumerate(room.players)
        ],
    }


def find_player(room: Room, token: str) -> Player | None:
    return next((player for player in room.players if player.token == token), None)


@app.get("/")
def index():
    return send_from_directory(WEB_DIR, "index.html")


@app.get("/<path:filename>")
def static_files(filename):
    return send_from_directory(WEB_DIR, filename)


@app.get("/api/health")
def health():
    return jsonify({"status": "ok"})


@app.post("/api/rooms")
def create_room():
    payload = request.get_json(silent=True) or {}
    try:
        tiles_count = int(payload.get("tilesCount", 30))
        colors_count = int(payload.get("colorsCount", 4))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid room settings"}), 400

    if not 5 <= tiles_count <= 100 or not 2 <= colors_count <= min(len(COLORS), tiles_count):
        return jsonify({"error": "Tiles: 5-100; colors: 2-8"}), 400

    with rooms_lock:
        code = make_code()
        tiles = [random.choice(COLORS[:colors_count]) for _ in range(tiles_count)]
        room = Room(code, tiles_count, colors_count, tiles)
        rooms[code] = room
        player = Player(token=secrets.token_urlsafe(16))
        room.players.append(player)
        return jsonify({"room": room_view(room), "playerToken": player.token}), 201


@app.post("/api/rooms/<code>/join")
def join_room(code: str):
    with rooms_lock:
        room = rooms.get(code)
        if room is None:
            return jsonify({"error": "Room not found"}), 404
        if len(room.players) >= 2:
            return jsonify({"error": "Room is full"}), 409
        player = Player(token=secrets.token_urlsafe(16))
        room.players.append(player)
        room.started = True
        return jsonify({"room": room_view(room), "playerToken": player.token})


@app.get("/api/rooms/<code>")
def get_room(code: str):
    with rooms_lock:
        room = rooms.get(code)
        if room is None:
            return jsonify({"error": "Room not found"}), 404
        return jsonify({"room": room_view(room)})


@app.post("/api/rooms/<code>/move")
def move(code: str):
    payload = request.get_json(silent=True) or {}
    token = payload.get("playerToken", "")
    selected_color = payload.get("color", "")
    with rooms_lock:
        room = rooms.get(code)
        if room is None:
            return jsonify({"error": "Room not found"}), 404
        player = find_player(room, token)
        if player is None:
            return jsonify({"error": "Player not found"}), 403
        if not room.started or room.winner:
            return jsonify({"room": room_view(room)})

        candidates = [
            index for index, tile_color in enumerate(room.tiles)
            if tile_color == selected_color and index != player.position
        ]
        if not candidates:
            return jsonify({"error": "Choose a color on the board"}), 400

        target = min(candidates, key=lambda index: (abs(index - player.position), -index))
        player.position = target
        if player.position == room.tiles_count - 1:
            room.winner = token
        return jsonify({"room": room_view(room)})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)

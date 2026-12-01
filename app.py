import os
import random
import secrets
import threading
import re
import math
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
races: dict[str, "RaceRoom"] = {}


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


@dataclass
class RacePlayer:
    token: str
    position: float = 0.0
    x: float = 0.0
    y: float = 0.0
    heading: float = 0.0
    speed: float = 0.0
    steering: float = 0.0
    finished: bool = False
    elapsed: float | None = None
    best_lap: float | None = None
    ready: bool = False


@dataclass
class RaceRoom:
    code: str
    max_players: int
    laps: int
    time_of_day: str = "day"
    weather: str = "dry"
    changing_conditions: bool = False
    condition_lap: int = 0
    start_time_of_day: str = "day"
    start_weather: str = "dry"
    players: list[RacePlayer] = field(default_factory=list)
    started: bool = False
    revision: int = 0
    round_number: int = 1
    closed: bool = False


def race_room_view(room: RaceRoom, token: str | None = None) -> dict[str, Any]:
    ranked_players = sorted(
        enumerate(room.players),
        key=lambda item: (not item[1].finished, item[1].elapsed if item[1].elapsed is not None else float("inf"), -item[1].position),
    )
    leaderboard = [
        {
            "place": place,
            "number": index + 1,
            "finished": player.finished,
            "elapsed": player.elapsed,
            "bestLap": player.best_lap,
        }
        for place, (index, player) in enumerate(ranked_players, start=1)
    ]
    return {
        "code": room.code,
        "maxPlayers": room.max_players,
        "laps": room.laps,
        "timeOfDay": room.time_of_day,
        "weather": room.weather,
        "startTimeOfDay": room.start_time_of_day,
        "startWeather": room.start_weather,
        "changingConditions": room.changing_conditions,
        "conditionLap": room.condition_lap,
        "started": room.started,
        "finished": bool(room.players) and all(player.finished for player in room.players),
        "round": room.round_number,
        "closed": room.closed,
        "players": [
            {
                "number": index + 1,
                "token": player.token if player.token == token else None,
                "position": player.position,
                "x": player.x,
                "y": player.y,
                "heading": player.heading,
                "speed": player.speed,
                "steering": player.steering,
                "finished": player.finished,
                "elapsed": player.elapsed,
                "ready": player.ready,
            }
            for index, player in enumerate(room.players)
        ],
        "readyPlayers": sum(player.ready for player in room.players),
        "leaderboard": leaderboard,
        "yourToken": token,
        "revision": room.revision,
    }


def find_race_player(room: RaceRoom, token: str) -> RacePlayer | None:
    return next((player for player in room.players if player.token == token), None)


def make_code() -> str:
    while True:
        code = f"{random.randint(0, 999999):06d}"
        if code not in rooms and code not in races:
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


@app.post("/api/races")
def create_race():
    payload = request.get_json(silent=True) or {}
    try:
        max_players = int(payload.get("maxPlayers", 1))
        laps = int(payload.get("laps", 3))
    except (TypeError, ValueError):
        return jsonify({"error": "Некорректные настройки гонки"}), 400
    time_of_day = payload.get("timeOfDay", "day")
    weather = payload.get("weather", "dry")
    changing_conditions = bool(payload.get("changingConditions", False))
    if not 1 <= max_players <= 8 or not 1 <= laps <= 5:
        return jsonify({"error": "Участников: 1–8, кругов: 1–5"}), 400
    if time_of_day not in ("day", "night") or weather not in ("dry", "rain"):
        return jsonify({"error": "Некорректные условия гонки"}), 400
    requested_code = str(payload.get("roomCode", "")).strip()
    with rooms_lock:
        if requested_code:
            if len(requested_code) > 64 or not re.fullmatch(r"[A-Za-z0-9_-]+", requested_code):
                return jsonify({"error": "Код должен содержать только латинские буквы, цифры, _ или -"}), 400
            if requested_code in rooms or requested_code in races:
                return jsonify({"error": "Комната с таким кодом уже существует"}), 409
            code = requested_code
        else:
            code = make_code()
        token = secrets.token_urlsafe(16)
        room = RaceRoom(code=code, max_players=max_players, laps=laps, time_of_day=time_of_day, weather=weather, changing_conditions=changing_conditions, start_time_of_day=time_of_day, start_weather=weather)
        room.players.append(RacePlayer(token=token))
        room.started = max_players == 1
        races[code] = room
        return jsonify({"room": race_room_view(room, token), "playerToken": token}), 201


@app.post("/api/races/<code>/join")
def join_race(code: str):
    with rooms_lock:
        room = races.get(code)
        if room is None:
            return jsonify({"error": "Гоночная комната не найдена"}), 404
        if room.closed or room.started or len(room.players) >= room.max_players:
            return jsonify({"error": "Гонка уже началась или комната заполнена"}), 409
        token = secrets.token_urlsafe(16)
        room.players.append(RacePlayer(token=token))
        if len(room.players) == room.max_players:
            room.started = True
        room.revision += 1
        return jsonify({"room": race_room_view(room, token), "playerToken": token})


@app.get("/api/races/<code>")
def get_race(code: str):
    token = request.args.get("playerToken", "")
    with rooms_lock:
        room = races.get(code)
        if room is None:
            return jsonify({"error": "Гоночная комната не найдена"}), 404
        if find_race_player(room, token) is None:
            return jsonify({"error": "Игрок не найден"}), 403
        return jsonify({"room": race_room_view(room, token)})


@app.post("/api/races/<code>/state")
def update_race_state(code: str):
    payload = request.get_json(silent=True) or {}
    token = payload.get("playerToken", "")
    try:
        values = {key: float(payload[key]) for key in ("position", "x", "y", "heading", "speed")}
        values["steering"] = float(payload.get("steering", 0))
    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "Некорректное состояние автомобиля"}), 400
    if any(not math.isfinite(value) for value in values.values()):
        return jsonify({"error": "Некорректное состояние автомобиля"}), 400
    with rooms_lock:
        room = races.get(code)
        if room is None:
            return jsonify({"error": "Гоночная комната не найдена"}), 404
        player = find_race_player(room, token)
        if player is None:
            return jsonify({"error": "Игрок не найден"}), 403
        if not room.started or room.closed or player.finished:
            return jsonify({"room": race_room_view(room, token)})
        player.position = max(0.0, min(values["position"], 100000.0))
        player.x = max(-1000.0, min(values["x"], 1000.0))
        player.y = max(-1000.0, min(values["y"], 1000.0))
        player.heading = values["heading"]
        player.speed = max(-100.0, min(values["speed"], 100.0))
        player.steering = max(-1.0, min(values["steering"], 1.0))
        if payload.get("finished"):
            try:
                elapsed = max(0.0, float(payload.get("elapsed", 0)))
            except (TypeError, ValueError):
                elapsed = 0.0
            player.finished = True
            player.elapsed = elapsed if math.isfinite(elapsed) else 0.0
            try:
                best_lap = float(payload.get("bestLap"))
            except (TypeError, ValueError):
                best_lap = None
            player.best_lap = best_lap if best_lap is not None and math.isfinite(best_lap) and best_lap >= 0 else None
            player.speed = 0.0
        elif room.changing_conditions and payload.get("crossedLap"):
            try:
                completed_laps = max(0, int(payload.get("completedLaps", 0)))
            except (TypeError, ValueError):
                completed_laps = 0
            if completed_laps > room.condition_lap:
                room.condition_lap = completed_laps
                room.time_of_day = room.start_time_of_day if completed_laps % 2 == 0 else ("night" if room.start_time_of_day == "day" else "day")
                room.weather = room.start_weather if completed_laps % 2 == 0 else ("rain" if room.start_weather == "dry" else "dry")
        room.revision += 1
        return jsonify({"room": race_room_view(room, token)})


@app.post("/api/races/<code>/ready")
def ready_race(code: str):
    token = (request.get_json(silent=True) or {}).get("playerToken", "")
    with rooms_lock:
        room = races.get(code)
        if room is None:
            return jsonify({"error": "Гоночная комната не найдена"}), 404
        player = find_race_player(room, token)
        if player is None:
            return jsonify({"error": "Игрок не найден"}), 403
        if room.closed or not all(current.finished for current in room.players):
            return jsonify({"error": "Дождитесь окончания гонки всеми участниками"}), 409
        player.ready = True
        if all(current.ready for current in room.players):
            room.round_number += 1
            room.started = True
            for current in room.players:
                current.position = 0.0
                current.x = 0.0
                current.y = 0.0
                current.heading = 0.0
                current.speed = 0.0
                current.steering = 0.0
                current.finished = False
                current.elapsed = None
                current.best_lap = None
                current.ready = False
            room.time_of_day = room.start_time_of_day
            room.weather = room.start_weather
            room.condition_lap = 0
        room.revision += 1
        return jsonify({"room": race_room_view(room, token)})


@app.post("/api/races/<code>/leave")
def leave_race(code: str):
    token = (request.get_json(silent=True) or {}).get("playerToken", "")
    with rooms_lock:
        room = races.get(code)
        if room is None:
            return jsonify({"ok": True})
        if find_race_player(room, token) is None:
            return jsonify({"error": "Игрок не найден"}), 403
        room.players = [player for player in room.players if player.token != token]
        if not room.players:
            del races[code]
        else:
            room.closed = True
            room.revision += 1
        return jsonify({"ok": True})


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

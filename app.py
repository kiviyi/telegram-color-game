import os
import random
import secrets
import threading
import re
import math
import json
import time
from dataclasses import dataclass, field
from typing import Any

from flask import Flask, Response, jsonify, request, send_from_directory, stream_with_context
from flask_cors import CORS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(BASE_DIR, "web")
app = Flask(__name__, static_folder=None)
CORS(app)

COLORS = ["red", "blue", "green", "yellow", "purple", "orange", "pink", "cyan"]
rooms: dict[str, "Room"] = {}
rooms_lock = threading.Lock()
race_revision_changed = threading.Condition(rooms_lock)
race_stream_slots = threading.BoundedSemaphore(16)
race_event_tickets: dict[str, tuple[str, str, float]] = {}
races: dict[str, "RaceRoom"] = {}
parties: dict[str, "Party"] = {}


@dataclass
class Party:
    code: str
    members: dict[str, str] = field(default_factory=dict)
    host: str = ""
    game: str = ""
    game_code: str = ""
    revision: int = 0
    updated_at: float = field(default_factory=time.time)
    championship: bool = False
    scores: dict[str, int] = field(default_factory=dict)
    game_tokens: dict[str, str] = field(default_factory=dict)
    scored_games: set[str] = field(default_factory=set)
    history: list[dict] = field(default_factory=list)


def party_view(party: Party, token: str) -> dict[str, Any]:
    party_collect_result(party)
    return {"code": party.code, "players": list(party.members.values()),
            "host": token == party.host, "game": party.game,
            "gameCode": party.game_code, "revision": party.revision,
            "championship": party.championship,
            "standings": [{"name": name, "points": party.scores.get(member, 0)}
                          for member, name in sorted(party.members.items(), key=lambda item: (-party.scores.get(item[0], 0), item[1]))],
            "history": party.history[-8:]}


def party_collect_result(party: Party) -> None:
    if not party.championship or not party.game_code or party.game_code in party.scored_games or len(party.game_tokens) != len(party.members):
        return
    code = party.game_code
    participants = party.game_tokens
    ranks = []
    if party.game == "color-track":
        match = rooms.get(code)
        if not match or not match.winner or len(participants) < 2:
            return
        ranks = [(member, 1 if match.winner == game_token else 2) for member, game_token in participants.items()]
    elif party.game == "racing":
        match = races.get(code)
        if not match or not match.started or not all(p.finished for p in match.players) or len(participants) < 2 or any(game_token not in {p.token for p in match.players} for game_token in participants.values()):
            return
        positions = {p.token: place for place, p in enumerate(sorted(match.players, key=lambda p: p.elapsed if p.elapsed is not None else float("inf")), 1)}
        ranks = [(member, positions[game_token]) for member, game_token in participants.items() if game_token in positions]
    elif party.game == "shooter":
        match = shooter_rooms.get(code)
        if not match or len(participants) < 2 or any(game_token not in {p.token for p in match.players} for game_token in participants.values()):
            return
        round_event = next((event for event in reversed(match.events) if event["kind"] == "round"), None)
        if not round_event or round_event.get("time", 0) < party.updated_at or any(game_token not in round_event["scores"] for game_token in participants.values()):
            return
        scores = round_event["scores"]
        positions = {game_token: 1 + sum(score > scores.get(game_token, 0) for score in scores.values())
                     for game_token in participants.values() if game_token in scores}
        ranks = [(member, positions[game_token]) for member, game_token in participants.items() if game_token in positions]
    elif party.game == "bomber":
        match = bomber_rooms.get(code)
        if not match or not match.winner or len(participants) < 2 or any(game_token not in match.players for game_token in participants.values()):
            return
        ranks = [(member, 0 if match.winner == "Ничья" else 1 if match.players[game_token]["alive"] else 2)
                 for member, game_token in participants.items() if game_token in match.players]
    if len(ranks) < 2:
        return
    awards = []
    for member, place in ranks:
        points = 3 if place == 1 else 1 if place == 2 else 0
        party.scores[member] = party.scores.get(member, 0) + points
        awards.append({"name": party.members[member], "points": points})
    party.history.append({"game": party.game, "awards": awards})
    party.scored_games.add(code)
    party.revision += 1


@app.post("/api/parties/<code>/championship")
def party_championship(code):
    data = request.get_json(silent=True) or {}
    with rooms_lock:
        party = parties.get(code)
        if not party or party.host != data.get("playerToken"):
            return jsonify({"error": "Чемпионатом управляет ведущий"}), 403
        if data.get("active") is True:
            if party.championship:
                return jsonify({"error": "Чемпионат уже идёт"}), 409
            party.championship = True
            party.scores = {member: 0 for member in party.members}
            party.history.clear()
            party.scored_games.clear()
            party.game_tokens.clear()
            party.game = ""
            party.game_code = ""
        elif data.get("active") is False:
            if not party.championship:
                return jsonify({"error": "Чемпионат не начат"}), 409
            party_collect_result(party)
            party.championship = False
        else:
            return jsonify({"error": "Неверный режим"}), 400
        party.revision += 1
        return jsonify({"party": party_view(party, data["playerToken"])})


@app.post("/api/parties/<code>/register")
def party_register(code):
    data = request.get_json(silent=True) or {}
    with rooms_lock:
        party = parties.get(code)
        member = data.get("playerToken")
        game_token = data.get("gameToken")
        if not party or not party.championship or member not in party.members or not party.game_code or party.game_code in party.scored_games:
            return jsonify({"error": "Участник не найден"}), 403
        if member == party.host and party.game_tokens.get(member) != game_token:
            return jsonify({"error": "Ведущий уже зарегистрирован"}), 403
        if party.game == "color-track":
            match = rooms.get(party.game_code)
            valid = match and any(p.token == game_token for p in match.players)
        elif party.game == "racing":
            match = races.get(party.game_code)
            valid = match and any(p.token == game_token and not p.is_bot for p in match.players)
        elif party.game == "shooter":
            match = shooter_rooms.get(party.game_code)
            valid = match and any(p.token == game_token and not p.is_bot for p in match.players)
        else:
            match = bomber_rooms.get(party.game_code)
            valid = match and game_token in match.players and not match.players[game_token]["bot"]
        if not valid or (game_token in party.game_tokens.values() and party.game_tokens.get(member) != game_token):
            return jsonify({"error": "Игрок не найден в матче"}), 403
        party.game_tokens[member] = game_token
        return jsonify({"party": party_view(party, member)})


@app.post("/api/parties")
def create_party():
    name = str((request.get_json(silent=True) or {}).get("name", "")).strip()[:16] or "Игрок"
    with rooms_lock:
        code = make_code()
        token = secrets.token_urlsafe(16)
        party = Party(code, {token: name}, token)
        parties[code] = party
        return jsonify({"party": party_view(party, token), "playerToken": token}), 201


@app.post("/api/parties/<code>/join")
def join_party(code):
    name = str((request.get_json(silent=True) or {}).get("name", "")).strip()[:16] or "Игрок"
    with rooms_lock:
        party = parties.get(code)
        if party is None:
            return jsonify({"error": "Компания не найдена"}), 404
        if len(party.members) >= 8:
            return jsonify({"error": "Компания заполнена"}), 409
        token = secrets.token_urlsafe(16)
        if party.championship:
            return jsonify({"error": "Дождитесь окончания чемпионата"}), 409
        party.members[token] = name
        party.revision += 1
        party.updated_at = time.time()
        return jsonify({"party": party_view(party, token), "playerToken": token})


@app.get("/api/parties/<code>")
def get_party(code):
    token = request.args.get("playerToken", "")
    with rooms_lock:
        party = parties.get(code)
        if party is None:
            return jsonify({"error": "Компания не найдена"}), 404
        if token not in party.members:
            return jsonify({"error": "Участник не найден"}), 403
        return jsonify({"party": party_view(party, token)})


@app.post("/api/parties/<code>/launch")
def launch_party(code):
    payload = request.get_json(silent=True) or {}
    token = payload.get("playerToken", "")
    game_name = payload.get("game", "")
    with rooms_lock:
        party = parties.get(code)
        if party is None:
            return jsonify({"error": "Компания не найдена"}), 404
        if party.host != token:
            return jsonify({"error": "Игру выбирает ведущий"}), 403
        if game_name not in ("color-track", "racing", "shooter", "bomber"):
            return jsonify({"error": "Неизвестная игра"}), 400
        party_collect_result(party)
        if party.championship and party.game_code and party.game_code not in party.scored_games:
            return jsonify({"error": "Дождитесь завершения матча перед следующей игрой"}), 409
        if game_name == "color-track" and len(party.members) != 2:
            return jsonify({"error": "Для цветной дорожки нужны ровно два игрока"}), 409
        game_code = str(payload.get("gameCode", ""))
        if game_name == "color-track":
            game_room = rooms.get(game_code)
            valid = game_room is not None and any(p.token == payload.get("gameToken") for p in game_room.players)
        elif game_name == "racing":
            game_room = races.get(game_code)
            valid = game_room is not None and game_room.max_players >= len(party.members) and any(p.token == payload.get("gameToken") for p in game_room.players)
        elif game_name == "shooter":
            game_room = shooter_rooms.get(game_code)
            valid = game_room is not None and game_room.max_players >= len(party.members) and any(p.token == payload.get("gameToken") for p in game_room.players)
        else:
            game_room = bomber_rooms.get(game_code)
            valid = game_room is not None and game_room.max_players >= len(party.members) and payload.get("gameToken") in game_room.players
        if not valid:
            return jsonify({"error": "Сначала создайте комнату для всей компании"}), 409
        party.game_tokens = {token: payload["gameToken"]}
        party.game = game_name
        party.game_code = game_code
        party.updated_at = time.time()
        party.revision += 1
        return jsonify({"party": party_view(party, token)})


@app.post("/api/parties/<code>/leave")
def leave_party(code):
    token = (request.get_json(silent=True) or {}).get("playerToken", "")
    with rooms_lock:
        party = parties.get(code)
        if party is None or token not in party.members:
            return jsonify({"error": "Участник не найден"}), 403
        party_collect_result(party)
        del party.members[token]
        party.scores.pop(token, None)
        party.game_tokens.pop(token, None)
        if not party.members:
            del parties[code]
        else:
            if party.host == token:
                party.host = next(iter(party.members))
            party.revision += 1
            party.updated_at = time.time()
        return jsonify({"ok": True})


@dataclass
class BomberRoom:
    code: str
    max_players: int = 4
    bots: int = 0
    players: dict[str, dict] = field(default_factory=dict)
    bombs: list[dict] = field(default_factory=list)
    walls: set[tuple[int, int]] = field(default_factory=set)
    round: int = 1
    started: bool = False
    winner: str = ""
    revision: int = 0
    last_tick: float = field(default_factory=time.monotonic)
    last_move: dict[str, float] = field(default_factory=dict)


bomber_rooms: dict[str, BomberRoom] = {}
BOMBER_SPAWNS = [(1, 1), (11, 9), (11, 1), (1, 9), (1, 5), (11, 5), (6, 1), (6, 9)]


def bomber_grid(room):
    return [["#" if x in (0, 12) or y in (0, 10) or x % 2 == y % 2 == 0 else
             "+" if (x, y) in room.walls else "." for x in range(13)] for y in range(11)]


def bomber_reset(room):
    room.walls = {(x, y) for y in range(1, 10) for x in range(1, 12)
                  if not (x % 2 == y % 2 == 0) and (x * 7 + y * 11) % 4 == 0
                  and all(abs(x - sx) + abs(y - sy) > 2 for sx, sy in BOMBER_SPAWNS)}
    room.bombs.clear()
    for index, player in enumerate(room.players.values()):
        player.update(x=BOMBER_SPAWNS[index][0], y=BOMBER_SPAWNS[index][1], alive=True, score=player.get("score", 0))
    room.started = len(room.players) >= 2
    room.winner = ""
    room.last_tick = time.monotonic()
    room.revision += 1


def bomber_tick(room):
    now = time.monotonic()
    grid = bomber_grid(room)
    for token, player in list(room.players.items()):
        if not player["bot"] or not player["alive"] or not room.started or room.winner or now - room.last_move.get(token, 0) < .6:
            continue
        room.last_move[token] = now
        choices = [(dx, dy) for dx, dy in ((0, 1), (1, 0), (0, -1), (-1, 0))
                   if grid[player["y"] + dy][player["x"] + dx] == "." and
                   not any(p["alive"] and (p["x"], p["y"]) == (player["x"] + dx, player["y"] + dy) for p in room.players.values())]
        if choices:
            dx, dy = random.choice(choices)
            player["x"] += dx
            player["y"] += dy
            room.revision += 1
        if random.random() < .23 and not any(b["x"] == player["x"] and b["y"] == player["y"] for b in room.bombs):
            room.bombs.append({"x": player["x"], "y": player["y"], "at": now + 2.2, "owner": token})
            room.revision += 1
    pending = [bomb for bomb in room.bombs if bomb["at"] <= now]
    while pending:
        bomb = pending.pop()
        if bomb not in room.bombs:
            continue
        room.bombs.remove(bomb)
        cells = [(bomb["x"], bomb["y"])]
        for dx, dy in ((0, 1), (1, 0), (0, -1), (-1, 0)):
            for distance in (1, 2):
                x, y = bomb["x"] + dx * distance, bomb["y"] + dy * distance
                if grid[y][x] == "#":
                    break
                cells.append((x, y))
                if grid[y][x] == "+":
                    room.walls.discard((x, y))
                    break
        for player in room.players.values():
            if player["alive"] and (player["x"], player["y"]) in cells:
                player["alive"] = False
        for other in room.bombs:
            if (other["x"], other["y"]) in cells and other not in pending:
                pending.append(other)
        room.revision += 1
    if room.started and not room.winner:
        alive = [p for p in room.players.values() if p["alive"]]
        if len(alive) <= 1:
            room.winner = alive[0]["name"] if alive else "Ничья"
            if alive:
                alive[0]["score"] += 1
            room.revision += 1


def bomber_view(room, token):
    bomber_tick(room)
    return {"code": room.code, "maxPlayers": room.max_players, "grid": bomber_grid(room),
            "players": [{"name": p["name"], "x": p["x"], "y": p["y"], "alive": p["alive"],
                         "bot": p["bot"], "score": p["score"], "me": t == token} for t, p in room.players.items()],
            "bombs": [{"x": b["x"], "y": b["y"], "remaining": max(0, b["at"] - time.monotonic())} for b in room.bombs],
            "started": room.started, "winner": room.winner, "round": room.round, "revision": room.revision}


@app.post("/api/bomber/rooms")
def create_bomber():
    data = request.get_json(silent=True) or {}
    with rooms_lock:
        capacity = int(data.get("maxPlayers", 4))
        bots = int(data.get("bots", 0))
        if capacity < 2 or capacity > 8 or bots < 0 or bots >= capacity:
            return jsonify({"error": "Неверное число игроков"}), 400
        code = make_code()
        token = secrets.token_urlsafe(16)
        room = BomberRoom(code, capacity, bots)
        room.players[token] = {"name": str(data.get("name", "Игрок"))[:16] or "Игрок", "bot": False, "score": 0}
        for index in range(bots):
            room.players[f"bot-{index}"] = {"name": f"Бот {index + 1}", "bot": True, "score": 0}
        bomber_reset(room)
        bomber_rooms[code] = room
        return jsonify({"room": bomber_view(room, token), "playerToken": token}), 201


@app.post("/api/bomber/rooms/<code>/join")
def join_bomber(code):
    data = request.get_json(silent=True) or {}
    with rooms_lock:
        room = bomber_rooms.get(code)
        if room is None:
            return jsonify({"error": "Комната не найдена"}), 404
        if len(room.players) >= room.max_players:
            return jsonify({"error": "Комната заполнена"}), 409
        token = secrets.token_urlsafe(16)
        room.players[token] = {"name": str(data.get("name", "Игрок"))[:16] or "Игрок", "bot": False, "score": 0}
        bomber_reset(room)
        return jsonify({"room": bomber_view(room, token), "playerToken": token})


@app.get("/api/bomber/rooms/<code>")
def get_bomber(code):
    token = request.args.get("playerToken", "")
    with rooms_lock:
        room = bomber_rooms.get(code)
        if room is None or token not in room.players:
            return jsonify({"error": "Комната не найдена"}), 404
        return jsonify({"room": bomber_view(room, token)})


@app.post("/api/bomber/rooms/<code>/action")
def bomber_action(code):
    data = request.get_json(silent=True) or {}
    token = data.get("playerToken", "")
    with rooms_lock:
        room = bomber_rooms.get(code)
        if room is None or token not in room.players or room.players[token]["bot"]:
            return jsonify({"error": "Игрок не найден"}), 403
        bomber_tick(room)
        player = room.players[token]
        action = data.get("action")
        if action == "restart" and room.winner:
            for party in parties.values():
                if party.game == "bomber" and party.game_code == code:
                    party_collect_result(party)
            room.round += 1
            bomber_reset(room)
        elif action in ("up", "down", "left", "right", "bomb") and room.started and not room.winner and player["alive"]:
            now = time.monotonic()
            if action == "bomb":
                if not any(b["owner"] == token for b in room.bombs) and not any(b["x"] == player["x"] and b["y"] == player["y"] for b in room.bombs):
                    room.bombs.append({"x": player["x"], "y": player["y"], "at": now + 2.2, "owner": token})
                    room.revision += 1
            elif now - room.last_move.get(token, 0) >= .12:
                dx, dy = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}[action]
                x, y = player["x"] + dx, player["y"] + dy
                if bomber_grid(room)[y][x] == "." and not any(p["alive"] and (p["x"], p["y"]) == (x, y) for p in room.players.values()) and not any((b["x"], b["y"]) == (x, y) for b in room.bombs):
                    player["x"], player["y"] = x, y
                    room.last_move[token] = now
                    room.revision += 1
        return jsonify({"room": bomber_view(room, token)})


@app.post("/api/bomber/rooms/<code>/leave")
def leave_bomber(code):
    token = (request.get_json(silent=True) or {}).get("playerToken", "")
    with rooms_lock:
        room = bomber_rooms.get(code)
        if room is None or token not in room.players:
            return jsonify({"error": "Игрок не найден"}), 403
        for party in parties.values():
            if party.game == "bomber" and party.game_code == code:
                party_collect_result(party)
        del room.players[token]
        if not any(not p["bot"] for p in room.players.values()):
            del bomber_rooms[code]
        else:
            bomber_reset(room)
        return jsonify({"ok": True})

RACE_ROUTE = [
    (-31, -40), (-15, -40), (5, -40), (28, -40), (45, -38), (55, -30),
    (59, -20), (55, -9), (46, -3), (38, 1), (34, 9), (36, 16), (43, 21),
    (53, 25), (60, 33), (60, 43), (53, 50), (42, 53), (30, 52), (21, 47),
    (14, 39), (8, 31), (-1, 29), (-12, 33), (-21, 43), (-31, 50), (-43, 51),
    (-53, 45), (-59, 36), (-59, 25), (-53, 16), (-43, 10), (-35, 4),
    (-33, -4), (-38, -11), (-47, -16), (-57, -23), (-61, -32), (-57, -39),
    (-48, -40),
]
RACE_CHECKPOINT_SPACING = 14.0
with open(os.path.join(WEB_DIR, "maps.json"), encoding="utf-8") as map_file:
    GAME_MAPS = json.load(map_file)
BOT_LEVELS = {
    "easy": {"reaction": 0.8, "accuracy": 0.38, "speed": 2.1, "headshot": 0.02, "raceSpeed": 12.0},
    "normal": {"reaction": 0.4, "accuracy": 0.65, "speed": 3.2, "headshot": 0.08, "raceSpeed": 16.0},
    "hard": {"reaction": 0.18, "accuracy": 0.88, "speed": 4.4, "headshot": 0.18, "raceSpeed": 20.0},
}


def race_route(map_name="classic"):
    return GAME_MAPS["races"].get(map_name, {}).get("route", RACE_ROUTE)


def race_route_metrics(map_name="classic") -> tuple[list[tuple[float, float, float, float, float]], float]:
    segments = []
    distance = 0.0
    route = race_route(map_name)
    for index, start in enumerate(route):
        end = route[(index + 1) % len(route)]
        length = math.hypot(end[0] - start[0], end[1] - start[1])
        segments.append((distance, length, start[0], start[1], end[0], end[1]))
        distance += length
    return segments, distance


RACE_SEGMENTS, RACE_ROUTE_LENGTH = race_route_metrics()
RACE_CHECKPOINT_COUNT = int(RACE_ROUTE_LENGTH // RACE_CHECKPOINT_SPACING)


def race_route_point(distance: float, map_name="classic") -> tuple[float, float, float, float]:
    segments, route_length = race_route_metrics(map_name)
    distance %= route_length
    for start_distance, length, ax, ay, bx, by in segments:
        if distance <= start_distance + length:
            progress = (distance - start_distance) / length
            dx, dy = (bx - ax) / length, (by - ay) / length
            return ax + (bx - ax) * progress, ay + (by - ay) * progress, dx, dy
    return *RACE_ROUTE[0], 1.0, 0.0


def crossed_race_gate(previous: tuple[float, float], current: tuple[float, float], distance: float, map_name="classic") -> bool:
    gx, gy, dx, dy = race_route_point(distance, map_name)
    before = (previous[0] - gx) * dx + (previous[1] - gy) * dy
    after = (current[0] - gx) * dx + (current[1] - gy) * dy
    if before >= 0 or after < 0 or after - before < 1e-6:
        return False
    fraction = -before / (after - before)
    crossing_x = previous[0] + (current[0] - previous[0]) * fraction
    crossing_y = previous[1] + (current[1] - previous[1]) * fraction
    lateral_offset = (crossing_x - gx) * -dy + (crossing_y - gy) * dx
    return abs(lateral_offset) <= 8.0


def nearest_race_route_distance(x: float, y: float, map_name="classic") -> tuple[float, float]:
    best_distance = float("inf")
    best_route_distance = 0.0
    for start, length, ax, ay, bx, by in race_route_metrics(map_name)[0]:
        dx, dy = bx - ax, by - ay
        progress = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (length * length)))
        distance = math.hypot(x - (ax + dx * progress), y - (ay + dy * progress))
        if distance < best_distance:
            best_distance = distance
            best_route_distance = start + length * progress
    return best_distance, best_route_distance


def race_start_pose(number: int, map_name="classic") -> tuple[float, float, float]:
    start, following = race_route(map_name)[:2]
    heading = math.atan2(following[1] - start[1], following[0] - start[0])
    offset = (max(1, number) - 1) * 2.4
    return (
        start[0] - math.sin(heading) * offset,
        start[1] + math.cos(heading) * offset,
        heading,
    )


def place_race_player(player: "RacePlayer", number: int, map_name="classic") -> None:
    player.x, player.y, player.heading = race_start_pose(number, map_name)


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
    is_bot: bool = False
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
    next_checkpoint: int = 0
    completed_laps: int = 0
    last_state_x: float | None = None
    last_state_y: float | None = None
    last_state_at: float = 0.0
    state_sequence: int = -1


@dataclass
class RaceRoom:
    code: str
    max_players: int
    laps: int
    map_name: str = "classic"
    public: bool = False
    bot_difficulty: str = "normal"
    bot_started_at: float = 0.0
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
    update_race_bots(room)
    ranked_players = sorted(
        enumerate(room.players),
        key=lambda item: (
            not item[1].finished,
            (item[1].elapsed if item[1].elapsed is not None else float("inf")) if item[1].finished else -item[1].position,
            item[0],
        ),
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
        "map": room.map_name,
        "public": room.public,
        "botDifficulty": room.bot_difficulty,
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
                "bot": player.is_bot,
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
                "checkpoint": player.next_checkpoint,
                "completedLaps": player.completed_laps,
                "stateSequence": player.state_sequence,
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


def update_race_bots(room: RaceRoom) -> None:
    if not room.started or room.closed:
        return
    now = time.monotonic()
    if not room.bot_started_at:
        room.bot_started_at = now
    duration = now - room.bot_started_at
    if any(p.is_bot and not p.finished for p in room.players):
        room.revision += 1
    _, length = race_route_metrics(room.map_name)
    for index, player in enumerate(room.players):
        if not player.is_bot or player.finished:
            continue
        pace = BOT_LEVELS[room.bot_difficulty]["raceSpeed"] * (0.96 + index * 0.008)
        player.position = min(length * room.laps, max(0, duration - 0.8) * pace)
        player.x, player.y, dx, dy = race_route_point(player.position, room.map_name)
        start_offset = index * 2.4 * max(0.0, 1.0 - duration / 3.0)
        player.x -= dy * start_offset
        player.y += dx * start_offset
        player.heading = math.atan2(dy, dx)
        player.speed = pace
        player.state_sequence += 1
        player.completed_laps = min(room.laps, int(player.position / length))
        if player.position >= length * room.laps:
            player.finished = True
            player.elapsed = (length * room.laps / pace + 0.8) * 1000
            player.best_lap = length / pace * 1000
            player.speed = 0
            player.ready = True


def make_code() -> str:
    while True:
        code = f"{random.randint(0, 999999):06d}"
        if code not in rooms and code not in races and code not in shooter_rooms and code not in bomber_rooms and code not in parties:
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


@app.get("/api/public-rooms")
def public_rooms():
    game = request.args.get("game", "racing")
    if game not in ("racing", "shooter"):
        return jsonify({"error": "Неизвестная игра"}), 400
    with rooms_lock:
        available = []
        collection = races if game == "racing" else shooter_rooms
        for room in collection.values():
            if not room.public or len(room.players) >= room.max_players:
                continue
            if game == "racing" and (room.closed or room.started):
                continue
            available.append({"code": room.code, "players": len(room.players),
                              "maxPlayers": room.max_players, "map": room.map_name,
                              "mode": getattr(room, "mode", "race"),
                              "bots": sum(p.is_bot for p in room.players),
                              "botDifficulty": room.bot_difficulty})
        return jsonify({"rooms": available[:100]})


@app.post("/api/races")
def create_race():
    payload = request.get_json(silent=True) or {}
    try:
        max_players = int(payload.get("maxPlayers", 2))
        laps = int(payload.get("laps", 3))
        bots = int(payload.get("bots", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Некорректные настройки гонки"}), 400
    time_of_day = payload.get("timeOfDay", "day")
    weather = payload.get("weather", "dry")
    changing_conditions = bool(payload.get("changingConditions", False))
    map_name = payload.get("map", "classic")
    difficulty = payload.get("botDifficulty", "normal")
    if map_name not in ("classic", *GAME_MAPS["races"]) or difficulty not in BOT_LEVELS:
        return jsonify({"error": "Неизвестная карта или сложность ботов"}), 400
    if not 0 <= bots < max_players:
        return jsonify({"error": "Оставьте хотя бы одно место для игрока"}), 400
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
        room.map_name = map_name
        room.public = payload.get("public") is True
        room.bot_difficulty = difficulty
        player = RacePlayer(token=token)
        place_race_player(player, 1, room.map_name)
        room.players.append(player)
        for index in range(bots):
            bot = RacePlayer(token=f"bot-{index}", is_bot=True, ready=True)
            place_race_player(bot, len(room.players) + 1, room.map_name)
            room.players.append(bot)
        room.started = len(room.players) == max_players
        if room.started:
            room.bot_started_at = time.monotonic()
        races[code] = room
        return jsonify({"room": race_room_view(room, token), "playerToken": token}), 201


@app.post("/api/races/<code>/join")
def join_race(code: str):
    with rooms_lock:
        room = races.get(code)
        if room is None:
            return jsonify({"error": "Гоночная комната не найдена"}), 404
        if room.max_players == 1:
            return jsonify({"error": "Это одиночный заезд. Для игры вместе создайте комнату на 2 или больше участников."}), 409
        if room.closed or room.started or len(room.players) >= room.max_players:
            return jsonify({"error": "Гонка уже началась или комната заполнена"}), 409
        token = secrets.token_urlsafe(16)
        player = RacePlayer(token=token)
        place_race_player(player, len(room.players) + 1, room.map_name)
        room.players.append(player)
        if len(room.players) == room.max_players:
            room.started = True
            room.bot_started_at = time.monotonic()
        room.revision += 1
        race_revision_changed.notify_all()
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
        try:
            sequence = int(payload.get("sequence", player.state_sequence + 1))
        except (TypeError, ValueError):
            return jsonify({"error": "Некорректный номер состояния"}), 400
        if sequence <= player.state_sequence:
            return jsonify({"room": race_room_view(room, token), "stale": True})
        if payload.get("round", room.round_number) != room.round_number:
            return jsonify({"room": race_room_view(room, token), "stale": True})
        x = max(-1000.0, min(values["x"], 1000.0))
        y = max(-1000.0, min(values["y"], 1000.0))
        now = time.monotonic()
        route = race_route(room.map_name)
        _, route_length = race_route_metrics(room.map_name)
        checkpoint_count = int(route_length // RACE_CHECKPOINT_SPACING)
        if player.last_state_x is None or player.last_state_y is None:
            if math.hypot(x - route[0][0], y - route[0][1]) > 20.0:
                return jsonify({"error": "Автомобиль должен стартовать с линии старта"}), 400
            player.last_state_x, player.last_state_y = x, y
        else:
            state_delta = max(0.0, min(now - player.last_state_at, 2.0))
            max_travel = 32.0 * state_delta + 3.5
            if math.hypot(x - player.last_state_x, y - player.last_state_y) > max_travel:
                return jsonify({"error": "Слишком быстрое перемещение автомобиля"}), 400

            previous = (player.last_state_x, player.last_state_y)
            current = (x, y)
            nearest_distance, nearest_route_distance = nearest_race_route_distance(x, y, room.map_name)
            # Keep publishing cars that leave the track, but only award route
            # progress and checkpoints while they are close to the circuit.
            if nearest_distance <= 8.5:
                for _ in range(2):
                    if player.next_checkpoint < checkpoint_count:
                        gate_distance = (player.next_checkpoint + 1) * RACE_CHECKPOINT_SPACING
                        if not crossed_race_gate(previous, current, gate_distance, room.map_name):
                            break
                        player.next_checkpoint += 1
                    else:
                        if not crossed_race_gate(previous, current, 0.0, room.map_name):
                            break
                        player.completed_laps += 1
                        player.next_checkpoint = 0

                lap_base = player.completed_laps * route_length
                gate_progress = lap_base + min(player.next_checkpoint * RACE_CHECKPOINT_SPACING, route_length)
                route_progress = nearest_route_distance + round((gate_progress - nearest_route_distance) / route_length) * route_length
                progress_start = lap_base + player.next_checkpoint * RACE_CHECKPOINT_SPACING
                progress_end = lap_base + min((player.next_checkpoint + 1) * RACE_CHECKPOINT_SPACING, route_length) + 2.5
                if progress_start - 2.5 <= route_progress <= progress_end:
                    lap_progress = max(0.0, route_progress - lap_base)
                    player.position = lap_base + min(lap_progress, route_length)
            player.last_state_x, player.last_state_y = current
        player.last_state_at = now
        player.x = x
        player.y = y
        player.heading = values["heading"]
        player.speed = max(-100.0, min(values["speed"], 100.0))
        player.steering = max(-1.0, min(values["steering"], 1.0))
        player.state_sequence = sequence
        if payload.get("finished") and player.completed_laps >= room.laps:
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
                room.time_of_day = random.choice(("day", "night"))
                room.weather = random.choice(("dry", "rain"))
        room.revision += 1
        race_revision_changed.notify_all()
        return jsonify({"room": race_room_view(room, token)})


@app.post("/api/races/<code>/snapshot")
def post_race_snapshot(code: str):
    token = (request.get_json(silent=True) or {}).get("playerToken", "")
    with rooms_lock:
        room = races.get(code)
        if room is None:
            return jsonify({"error": "Гоночная комната не найдена"}), 404
        if find_race_player(room, token) is None:
            return jsonify({"error": "Игрок не найден"}), 403
        return jsonify({"room": race_room_view(room, token)})


@app.post("/api/races/<code>/events-ticket")
def create_race_event_ticket(code: str):
    token = (request.get_json(silent=True) or {}).get("playerToken", "")
    now = time.monotonic()
    with rooms_lock:
        room = races.get(code)
        if room is None:
            return jsonify({"error": "Гоночная комната не найдена"}), 404
        if find_race_player(room, token) is None:
            return jsonify({"error": "Игрок не найден"}), 403
        for old_ticket, (_, _, expires_at) in list(race_event_tickets.items()):
            if expires_at <= now:
                race_event_tickets.pop(old_ticket, None)
        ticket = secrets.token_urlsafe(24)
        race_event_tickets[ticket] = (code, token, now + 300)
        return jsonify({"ticket": ticket}), 201


@app.get("/api/races/<code>/events")
def race_events(code: str):
    ticket = request.args.get("ticket", "")
    try:
        after_revision = int(request.args.get("after", "-1"))
    except ValueError:
        after_revision = -1
    with rooms_lock:
        room = races.get(code)
        if room is None:
            return jsonify({"error": "Гоночная комната не найдена"}), 404
        grant = race_event_tickets.get(ticket)
        if grant is None or grant[0] != code or grant[2] <= time.monotonic():
            return jsonify({"error": "Недействительный гоночный поток"}), 403
        token = grant[1]
        if find_race_player(room, token) is None:
            return jsonify({"error": "Игрок не найден"}), 403

    def stream():
        revision = after_revision
        last_heartbeat = time.monotonic()
        heartbeat_interval = 5.0
        yield ": connected\n\n"
        while True:
            with race_revision_changed:
                current = races.get(code)
                closed = current is None or current.closed or find_race_player(current, token) is None
                if not closed and current.revision > revision:
                    revision = current.revision
                    payload = json.dumps({"room": race_room_view(current, token)}, separators=(",", ":"))
                else:
                    payload = None
                if not closed and payload is None:
                    remaining = heartbeat_interval - (time.monotonic() - last_heartbeat)
                    race_revision_changed.wait(timeout=max(0.001, remaining))
            if closed:
                yield "event: closed\ndata: {}\n\n"
                return
            if payload is not None:
                yield f"data: {payload}\n\n"
                last_heartbeat = time.monotonic()
            elif time.monotonic() - last_heartbeat >= heartbeat_interval:
                yield "event: heartbeat\ndata: {}\n\n"
                last_heartbeat = time.monotonic()

    if not race_stream_slots.acquire(blocking=False):
        return jsonify({"error": "Stream capacity reached; use polling"}), 503

    slot_released = False
    release_lock = threading.Lock()

    def release_slot():
        nonlocal slot_released
        with release_lock:
            if slot_released:
                return
            slot_released = True
        race_stream_slots.release()

    @stream_with_context
    def bounded_stream():
        try:
            yield from stream()
        finally:
            release_slot()

    response = Response(
        bounded_stream(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
    response.call_on_close(release_slot)
    return response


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
        for party in parties.values():
            if party.game == "racing" and party.game_code == code:
                party_collect_result(party)
        player.ready = True
        if all(current.ready for current in room.players):
            room.round_number += 1
            room.started = True
            for index, current in enumerate(room.players, start=1):
                current.position = 0.0
                place_race_player(current, index, room.map_name)
                current.speed = 0.0
                current.steering = 0.0
                current.finished = False
                current.elapsed = None
                current.best_lap = None
                current.ready = current.is_bot
                current.next_checkpoint = 0
                current.completed_laps = 0
                current.last_state_x = None
                current.last_state_y = None
                current.last_state_at = 0.0
                current.state_sequence = -1
            room.time_of_day = room.start_time_of_day
            room.weather = room.start_weather
            room.condition_lap = 0
            room.bot_started_at = time.monotonic()
        room.revision += 1
        race_revision_changed.notify_all()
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
        for party in parties.values():
            if party.game == "racing" and party.game_code == code:
                party_collect_result(party)
        room.players = [player for player in room.players if player.token != token]
        if not any(not player.is_bot for player in room.players):
            del races[code]
            for old_ticket, (ticket_code, _, _) in list(race_event_tickets.items()):
                if ticket_code == code:
                    race_event_tickets.pop(old_ticket, None)
        else:
            room.closed = True
            room.revision += 1
        race_revision_changed.notify_all()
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
            for party in parties.values():
                if party.game == "color-track" and party.game_code == code:
                    party_collect_result(party)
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
        for party in parties.values():
            if party.game == "color-track" and party.game_code == code:
                party_collect_result(party)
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


# ---------------------------------------------------------------------------
# Шутер: комнаты, спавны, урон
# ---------------------------------------------------------------------------

SHOOTER_MODES = ("team", "ffa")
SHOOTER_WEAPONS: dict[str, dict[str, Any]] = {
    "Pistol": {
        "damage": 26.0, "rpm": 340.0, "magazine": 15, "reserve": 60, "reload": 1.3,
        "spread": 0.010, "auto": False, "range": 70.0, "pellets": 1, "headshot": 2.0,
    },
    "Rifle": {
        "damage": 21.0, "rpm": 620.0, "magazine": 30, "reserve": 120, "reload": 2.0,
        "spread": 0.016, "auto": True, "range": 90.0, "pellets": 1, "headshot": 1.8,
    },
    "Shotgun": {
        "damage": 13.0, "rpm": 75.0, "magazine": 6, "reserve": 30, "reload": 2.9,
        "spread": 0.070, "auto": False, "range": 26.0, "pellets": 9, "headshot": 1.4,
    },
    "Sniper": {
        "damage": 95.0, "rpm": 48.0, "magazine": 5, "reserve": 20, "reload": 3.1,
        "spread": 0.0015, "auto": False, "range": 220.0, "pellets": 1, "headshot": 2.2,
    },
}

SHOOTER_GRENADES: dict[str, dict[str, Any]] = {
    "frag": {"damage": 130.0, "radius": 9.0, "fuse": 2.6, "cooldown": 1.0},
    "smoke": {"damage": 0.0, "radius": 6.5, "fuse": 1.2, "duration": 12.0, "cooldown": 1.0},
}

SHOOTER_TEAM_COLORS = {"A": "#3d8bfd", "B": "#f0563d"}
SHOOTER_FFA_COLORS = [
    "#f0563d", "#3d8bfd", "#43c07a", "#f2c14e", "#b06ef2",
    "#39c4c4", "#f07ab0", "#f59142", "#8fdc5a", "#7f9cff",
]
SHOOTER_BOT_NAMES = (
    "Бот-1", "Бот-2", "Бот-3", "Бот-4", "Бот-5", "Бот-6",
    "Бот-7", "Бот-8", "Бот-9", "Бот-10", "Бот-11", "Бот-12",
    "Бот-13", "Бот-14", "Бот-15",
)
SHOOTER_RESPAWN_TIME = 3.0
SHOOTER_ROUND_TIME = 420.0
SHOOTER_MAP_HALF = 51.0

shooter_rooms: dict[str, "ShooterRoom"] = {}
_shooter_spawns: list[tuple[float, float, float]] | None = None
_shooter_boxes: list[tuple[float, float, float, float, float, float]] | None = None


@dataclass
class ShooterPlayer:
    token: str
    name: str
    team: str
    color: str
    is_bot: bool = False
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    yaw: float = 0.0
    pitch: float = 0.0
    health: float = 100.0
    alive: bool = True
    weapon: str = "Rifle"
    ammo: int = 30
    reserve: int = 120
    grenades: dict[str, int] = field(default_factory=lambda: {"frag": 2, "smoke": 2})
    kills: int = 0
    deaths: int = 0
    score: int = 0
    last_seen: float = 0.0
    last_shot: float = 0.0
    respawn_at: float = 0.0
    reload_until: float = 0.0
    target: str = "Rifle"
    bot_waypoint: tuple[float, float] = (0.0, 0.0)
    next_think: float = 0.0
    last_tick: float = 0.0
    acquired_target: str = ""
    acquired_at: float = 0.0


@dataclass
class ShooterRoom:
    code: str
    mode: str
    max_players: int
    map_name: str = "factory"
    public: bool = False
    bot_difficulty: str = "normal"
    players: list[ShooterPlayer] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    event_seq: int = 0
    revision: int = 0
    created_at: float = 0.0
    round_ends_at: float = 0.0
    bot_counter: int = 0


def shooter_map_data(map_name="factory") -> tuple[list[tuple[float, float, float]], list[tuple[float, float, float, float, float, float]]]:
    """Точки спавна и коллайдеры карты (glTF-координаты)."""
    global _shooter_spawns, _shooter_boxes
    if map_name in GAME_MAPS["shooter"]:
        data = GAME_MAPS["shooter"][map_name]
        return ([(s["x"], s["y"], s["z"]) for s in data["spawns"]],
                [tuple(b["min"] + b["max"]) for b in data["boxes"]])
    if _shooter_spawns is None or _shooter_boxes is None:
        spawns: list[tuple[float, float, float]] = []
        boxes: list[tuple[float, float, float, float, float, float]] = []
        path = os.path.join(WEB_DIR, "assets", "shooter-map.collision.json")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            for spawn in data.get("spawns", []):
                spawns.append((float(spawn["x"]), float(spawn["y"]), float(spawn["z"])))
            for entry in data.get("boxes", []):
                low = entry["min"]
                high = entry["max"]
                boxes.append((float(low[0]), float(low[1]), float(low[2]),
                              float(high[0]), float(high[1]), float(high[2])))
        except (OSError, ValueError, KeyError, TypeError):
            spawns = [(0.0, 0.0, 0.0)]
            boxes = []
        _shooter_spawns = spawns
        _shooter_boxes = boxes
    return _shooter_spawns, _shooter_boxes


def shooter_is_ally(room: ShooterRoom, first: ShooterPlayer, second: ShooterPlayer) -> bool:
    if first is second:
        return True
    if room.mode == "team":
        return first.team == second.team
    return False


def shooter_add_event(room: ShooterRoom, event_kind: str, **payload: Any) -> dict[str, Any]:
    room.event_seq += 1
    event = {"seq": room.event_seq, "kind": event_kind, "time": time.time(), **payload}
    room.events.append(event)
    if len(room.events) > 120:
        del room.events[:-120]
    return event


def shooter_pick_spawn(room: ShooterRoom, player: ShooterPlayer) -> tuple[float, float, float]:
    spawns, _ = shooter_map_data(room.map_name)
    if not spawns:
        return (0.0, 0.0, 0.0)
    enemies = [
        other for other in room.players
        if other is not player and other.alive and not shooter_is_ally(room, player, other)
    ]
    def distance_to_enemies(spawn: tuple[float, float, float]) -> float:
        if not enemies:
            return 999.0
        return min(math.dist((spawn[0], spawn[2]), (enemy.x, enemy.z)) for enemy in enemies)
    best = max(spawns, key=distance_to_enemies)
    return (best[0], best[1], best[2])


def shooter_respawn(room: ShooterRoom, player: ShooterPlayer) -> None:
    spawn = shooter_pick_spawn(room, player)
    player.x, player.y, player.z = spawn
    player.health = 100.0
    player.alive = True
    player.respawn_at = 0.0
    weapon = SHOOTER_WEAPONS.get(player.weapon, SHOOTER_WEAPONS["Rifle"])
    player.ammo = int(weapon["magazine"])
    player.reserve = int(weapon["reserve"])
    player.grenades = {"frag": 2, "smoke": 2}
    shooter_add_event(room, "spawn", token=player.token, x=player.x, y=player.y, z=player.z)


def shooter_finish_reload(player: ShooterPlayer, now: float) -> None:
    if player.reload_until <= 0.0 or now < player.reload_until:
        return
    spec = SHOOTER_WEAPONS.get(player.weapon)
    if spec is not None:
        needed = max(0, int(spec["magazine"]) - player.ammo)
        transferred = min(needed, player.reserve)
        player.ammo += transferred
        player.reserve -= transferred
    player.reload_until = 0.0


def shooter_damage(room: ShooterRoom, attacker: ShooterPlayer | None, victim: ShooterPlayer,
                   damage: float, weapon: str) -> None:
    if not victim.alive or damage <= 0:
        return
    victim.health = max(0.0, victim.health - damage)
    if victim.health > 0.0:
        return
    victim.alive = False
    victim.deaths += 1
    victim.respawn_at = time.time() + SHOOTER_RESPAWN_TIME
    killer_name = ""
    killer_token = ""
    if attacker is not None and attacker is not victim:
        attacker.kills += 1
        attacker.score += 1
        killer_name = attacker.name
        killer_token = attacker.token
    shooter_add_event(room, "kill", killer=killer_name, killerToken=killer_token,
                      victim=victim.name, victimToken=victim.token, weapon=weapon)


def shooter_ray_box(origin: tuple[float, float, float], direction: tuple[float, float, float],
                     box: tuple[float, float, float, float, float, float]) -> float | None:
    """Пересечение луча с AABB, возвращает расстояние до входа или None."""
    t_min = 0.0
    t_max = 1e9
    for axis in range(3):
        low = box[axis]
        high = box[axis + 3]
        component = direction[axis]
        if abs(component) < 1e-8:
            if origin[axis] < low or origin[axis] > high:
                return None
            continue
        t1 = (low - origin[axis]) / component
        t2 = (high - origin[axis]) / component
        if t1 > t2:
            t1, t2 = t2, t1
        t_min = max(t_min, t1)
        t_max = min(t_max, t2)
        if t_min > t_max:
            return None
    return t_min


def shooter_has_line_of_sight(origin: tuple[float, float, float],
                              target: tuple[float, float, float], map_name="factory") -> bool:
    _, boxes = shooter_map_data(map_name)
    dx = target[0] - origin[0]
    dy = target[1] - origin[1]
    dz = target[2] - origin[2]
    distance = math.sqrt(dx * dx + dy * dy + dz * dz)
    if distance < 0.001:
        return True
    direction = (dx / distance, dy / distance, dz / distance)
    for box in boxes:
        hit = shooter_ray_box(origin, direction, box)
        if hit is not None and hit < distance - 0.35:
            return False
    return True


def shooter_update_bots(room: ShooterRoom, now: float) -> None:
    level = BOT_LEVELS[room.bot_difficulty]
    _, boxes = shooter_map_data(room.map_name)
    for bot in room.players:
        if not bot.is_bot:
            continue
        if not bot.alive:
            if now >= bot.respawn_at:
                shooter_respawn(room, bot)
            continue

        elapsed = min(0.25, max(0.0, now - bot.last_tick)) if bot.last_tick else 0.1
        bot.last_tick = now

        target: ShooterPlayer | None = None
        best = 1e9
        for other in room.players:
            if other is bot or not other.alive:
                continue
            if shooter_is_ally(room, bot, other):
                continue
            distance = math.dist((bot.x, bot.z), (other.x, other.z))
            if distance > 55.0:
                continue
            if not shooter_has_line_of_sight((bot.x, bot.y + 1.5, bot.z), (other.x, other.y + 1.2, other.z), room.map_name):
                continue
            if distance < best:
                best = distance
                target = other

        if target is not None:
            if bot.acquired_target != target.token:
                bot.acquired_target = target.token
                bot.acquired_at = now
            dx = target.x - bot.x
            dz = target.z - bot.z
            dy = (target.y + 1.2) - (bot.y + 1.5)
            planar = math.hypot(dx, dz)
            bot.yaw = math.atan2(-dx, -dz)
            bot.pitch = math.atan2(dy, max(0.01, planar))
            spec = SHOOTER_WEAPONS.get(bot.weapon, SHOOTER_WEAPONS["Rifle"])
            interval = 60.0 / spec["rpm"]
            if now - bot.acquired_at >= level["reaction"] and now - bot.last_shot >= max(interval, level["reaction"] * 0.55):
                bot.last_shot = now
                accuracy = max(0.05, level["accuracy"] - best / 100.0)
                if random.random() < accuracy:
                    headshot = random.random() < level["headshot"]
                    damage = spec["damage"] * random.uniform(0.65, 1.05)
                    if headshot:
                        damage *= spec["headshot"]
                    shooter_damage(room, bot, target, damage, bot.weapon)
                    shooter_add_event(room, "shot", token=bot.token, x=bot.x, y=bot.y + 1.5, z=bot.z,
                                      yaw=bot.yaw, pitch=bot.pitch, weapon=bot.weapon)
            # сближаемся, если цель далеко
            if best > 16.0:
                shooter_move_bot(bot, dx, dz, level["speed"] * elapsed, boxes)
        else:
            bot.acquired_target = ""
            if now >= bot.next_think or math.dist((bot.x, bot.z), bot.bot_waypoint) < 1.5:
                bot.bot_waypoint = (random.uniform(-46.0, 46.0), random.uniform(-46.0, 46.0))
                bot.next_think = now + random.uniform(4.0, 9.0)
            dx = bot.bot_waypoint[0] - bot.x
            dz = bot.bot_waypoint[1] - bot.z
            distance = math.hypot(dx, dz)
            if distance > 0.3:
                shooter_move_bot(bot, dx, dz, level["speed"] * elapsed, boxes)
                bot.yaw = math.atan2(-dx, -dz)

        bot.x = max(-SHOOTER_MAP_HALF, min(SHOOTER_MAP_HALF, bot.x))
        bot.z = max(-SHOOTER_MAP_HALF, min(SHOOTER_MAP_HALF, bot.z))


def shooter_move_bot(bot, dx, dz, distance, boxes):
    length = max(0.001, math.hypot(dx, dz))
    moved = False
    for axis, delta in (("x", dx / length * distance), ("z", dz / length * distance)):
        x = bot.x + (delta if axis == "x" else 0)
        z = bot.z + (delta if axis == "z" else 0)
        if not any(b[1] < bot.y + 1.78 and b[4] > bot.y + 0.05 and
                   b[0] - 0.4 < x < b[3] + 0.4 and b[2] - 0.4 < z < b[5] + 0.4 for b in boxes):
            setattr(bot, axis, getattr(bot, axis) + delta)
            moved = True
    if not moved:
        bot.next_think = 0


def shooter_room_view(room: ShooterRoom, token: str, since_seq: int = 0) -> dict[str, Any]:
    now = time.time()
    players = []
    for player in room.players:
        players.append({
            "token": player.token,
            "name": player.name,
            "team": player.team,
            "color": player.color,
            "bot": player.is_bot,
            "x": round(player.x, 2),
            "y": round(player.y, 2),
            "z": round(player.z, 2),
            "yaw": round(player.yaw, 3),
            "pitch": round(player.pitch, 3),
            "health": round(player.health, 1),
            "alive": player.alive,
            "weapon": player.weapon,
            "ammo": player.ammo,
            "reserve": player.reserve,
            "reloadIn": max(0.0, player.reload_until - now),
            "grenades": dict(player.grenades),
            "kills": player.kills,
            "deaths": player.deaths,
            "score": player.score,
            "respawnIn": round(max(0.0, player.respawn_at - now), 2) if not player.alive else 0.0,
        })
    team_scores: dict[str, int] = {}
    for player in room.players:
        if room.mode == "team":
            team_scores[player.team] = team_scores.get(player.team, 0) + player.score
    return {
        "code": room.code,
        "mode": room.mode,
        "maxPlayers": room.max_players,
        "map": room.map_name,
        "public": room.public,
        "botDifficulty": room.bot_difficulty,
        "players": players,
        "teamScores": team_scores,
        "events": [event for event in room.events if event["seq"] > since_seq],
        "eventSeq": room.event_seq,
        "timeLeft": round(max(0.0, room.round_ends_at - now), 1),
        "yourToken": token,
        "revision": room.revision,
    }


def shooter_assign_team(room: ShooterRoom) -> str:
    if room.mode == "team":
        counts = {"A": 0, "B": 0}
        for player in room.players:
            counts[player.team] = counts.get(player.team, 0) + 1
        return "A" if counts["A"] <= counts["B"] else "B"
    return ""


def shooter_assign_color(room: ShooterRoom) -> str:
    used = {player.color for player in room.players}
    for color in SHOOTER_FFA_COLORS:
        if color not in used:
            return color
    return random.choice(SHOOTER_FFA_COLORS)


def shooter_add_player(room: ShooterRoom, name: str, is_bot: bool = False) -> ShooterPlayer:
    team = shooter_assign_team(room)
    if room.mode == "team":
        color = SHOOTER_TEAM_COLORS.get(team, "#3d8bfd")
    else:
        color = shooter_assign_color(room)
    token = f"bot-{room.bot_counter}" if is_bot else secrets.token_urlsafe(16)
    if is_bot:
        room.bot_counter += 1
        index = room.bot_counter - 1
        bot_name = SHOOTER_BOT_NAMES[index % len(SHOOTER_BOT_NAMES)]
        if index >= len(SHOOTER_BOT_NAMES):
            bot_name = f"Бот-{index + 1}"
        name = bot_name
    player = ShooterPlayer(token=token, name=name[:16], team=team, color=color, is_bot=is_bot)
    room.players.append(player)
    shooter_respawn(room, player)
    return player


@app.post("/api/shooter/rooms")
def create_shooter_room():
    payload = request.get_json(silent=True) or {}
    map_name = payload.get("map", "factory")
    difficulty = payload.get("botDifficulty", "normal")
    if map_name not in ("factory", *GAME_MAPS["shooter"]) or difficulty not in BOT_LEVELS:
        return jsonify({"error": "Неизвестная карта или сложность ботов"}), 400
    mode = str(payload.get("mode", "team")).strip().lower()
    if mode not in SHOOTER_MODES:
        return jsonify({"error": "Режим должен быть team или ffa"}), 400
    try:
        max_players = int(payload.get("maxPlayers", 8))
        bots = int(payload.get("bots", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Некорректные настройки комнаты"}), 400
    max_players = max(2, min(16, max_players))
    bots = max(0, min(max_players - 1, bots))
    player_name = str(payload.get("playerName", "")).strip()[:16] or "Игрок"

    with rooms_lock:
        requested_code = str(payload.get("roomCode", "")).strip()
        if requested_code:
            if len(requested_code) > 64 or not re.fullmatch(r"[A-Za-z0-9_-]+", requested_code):
                return jsonify({"error": "Код должен содержать только латинские буквы, цифры, _ или -"}), 400
            if requested_code in shooter_rooms:
                return jsonify({"error": "Комната с таким кодом уже существует"}), 409
            code = requested_code
        else:
            code = make_code()
        now = time.time()
        room = ShooterRoom(code=code, mode=mode, max_players=max_players,
                           map_name=map_name, public=payload.get("public") is True, bot_difficulty=difficulty,
                           created_at=now, round_ends_at=now + SHOOTER_ROUND_TIME)
        player = shooter_add_player(room, player_name)
        for _ in range(bots):
            shooter_add_player(room, "", is_bot=True)
        shooter_rooms[code] = room
        return jsonify({"room": shooter_room_view(room, player.token), "playerToken": player.token}), 201


@app.post("/api/shooter/rooms/<code>/join")
def join_shooter_room(code: str):
    payload = request.get_json(silent=True) or {}
    player_name = str(payload.get("playerName", "")).strip()[:16] or "Игрок"
    with rooms_lock:
        room = shooter_rooms.get(code)
        if room is None:
            return jsonify({"error": "Комната не найдена"}), 404
        if len(room.players) >= room.max_players:
            return jsonify({"error": "Комната заполнена"}), 409
        player = shooter_add_player(room, player_name)
        room.revision += 1
        return jsonify({"room": shooter_room_view(room, player.token), "playerToken": player.token})


@app.post("/api/shooter/rooms/<code>/leave")
def leave_shooter_room(code: str):
    payload = request.get_json(silent=True) or {}
    token = payload.get("playerToken", "")
    with rooms_lock:
        room = shooter_rooms.get(code)
        if room is None:
            return jsonify({"ok": True})
        for party in parties.values():
            if party.game == "shooter" and party.game_code == code:
                party_collect_result(party)
        room.players = [player for player in room.players if player.token != token]
        if not any(not player.is_bot for player in room.players):
            shooter_rooms.pop(code, None)
        else:
            room.revision += 1
        return jsonify({"ok": True})


@app.get("/api/shooter/rooms/<code>")
def get_shooter_room(code: str):
    token = request.args.get("playerToken", "")
    with rooms_lock:
        room = shooter_rooms.get(code)
        if room is None:
            return jsonify({"error": "Комната не найдена"}), 404
        if not any(player.token == token for player in room.players):
            return jsonify({"error": "Игрок не найден"}), 403
        since = int(request.args.get("since", 0) or 0)
        return jsonify({"room": shooter_room_view(room, token, since)})


@app.post("/api/shooter/rooms/<code>/state")
def shooter_state(code: str):
    payload = request.get_json(silent=True) or {}
    token = payload.get("playerToken", "")
    with rooms_lock:
        room = shooter_rooms.get(code)
        if room is None:
            return jsonify({"error": "Комната не найдена"}), 404
        player = next((current for current in room.players if current.token == token), None)
        if player is None:
            return jsonify({"error": "Игрок не найден"}), 403

        now = time.time()
        shooter_finish_reload(player, now)
        try:
            player.x = max(-SHOOTER_MAP_HALF, min(SHOOTER_MAP_HALF, float(payload.get("x", player.x))))
            player.y = max(-5.0, min(40.0, float(payload.get("y", player.y))))
            player.z = max(-SHOOTER_MAP_HALF, min(SHOOTER_MAP_HALF, float(payload.get("z", player.z))))
            player.yaw = float(payload.get("yaw", player.yaw))
            player.pitch = max(-1.5, min(1.5, float(payload.get("pitch", player.pitch))))
        except (TypeError, ValueError):
            pass
        player.last_seen = now

        for event in payload.get("events", []) or []:
            if not isinstance(event, dict):
                continue
            kind = event.get("type")
            if kind == "switch":
                weapon = str(event.get("weapon", ""))
                if weapon in SHOOTER_WEAPONS:
                    player.weapon = weapon
                    player.reload_until = 0.0
                    spec = SHOOTER_WEAPONS[weapon]
                    player.ammo = min(int(spec["magazine"]), int(payload.get("ammo", spec["magazine"])))
            elif kind == "reload":
                weapon = str(event.get("weapon", ""))
                spec = SHOOTER_WEAPONS.get(weapon)
                if (spec is not None and weapon == player.weapon and player.alive
                        and player.reload_until <= now and player.ammo < int(spec["magazine"])
                        and player.reserve > 0):
                    player.reload_until = now + float(spec["reload"])
            elif kind == "shot":
                weapon = event.get("weapon", player.weapon)
                spec = SHOOTER_WEAPONS.get(weapon)
                if spec is None or player.reload_until > now:
                    continue
                interval = 60.0 / spec["rpm"]
                if now - player.last_shot < interval * 0.75:
                    continue
                player.last_shot = now
                player.ammo = max(0, player.ammo - 1)
                shooter_add_event(room, "shot", token=player.token, x=player.x, y=player.y + 1.5, z=player.z,
                                  yaw=player.yaw, pitch=player.pitch, weapon=weapon)
            elif kind == "hit":
                weapon = event.get("weapon", player.weapon)
                spec = SHOOTER_WEAPONS.get(weapon)
                if spec is None or player.reload_until > now:
                    continue
                if now - player.last_shot > 2.0 or not player.alive:
                    continue
                target = next((current for current in room.players
                               if current.token == event.get("target")), None)
                if target is None or target is player or not target.alive:
                    continue
                if shooter_is_ally(room, player, target):
                    continue
                try:
                    damage = float(event.get("damage", spec["damage"]))
                except (TypeError, ValueError):
                    damage = spec["damage"]
                damage = max(0.0, min(damage, spec["damage"] * spec["pellets"] * 1.2))
                shooter_damage(room, player, target, damage, weapon)
            elif kind == "grenade":
                grenade_kind = str(event.get("kind", "frag"))
                spec = SHOOTER_GRENADES.get(grenade_kind)
                if spec is None:
                    continue
                try:
                    position = [float(value) for value in event.get("position", [0, 0, 0])]
                except (TypeError, ValueError):
                    continue
                if len(position) != 3:
                    continue
                player.grenades[grenade_kind] = max(0, player.grenades.get(grenade_kind, 0) - 1)
                shooter_add_event(room, "grenadeThrow", token=player.token, grenade=grenade_kind,
                                  x=position[0], y=position[1], z=position[2])
            elif kind == "explosion":
                grenade_kind = str(event.get("kind", "frag"))
                spec = SHOOTER_GRENADES.get(grenade_kind)
                if spec is None:
                    continue
                try:
                    position = [float(value) for value in event.get("position", [0, 0, 0])]
                except (TypeError, ValueError):
                    continue
                if len(position) != 3:
                    continue
                if grenade_kind == "frag":
                    shooter_add_event(room, "explosion", token=player.token, grenade="frag",
                                      x=position[0], y=position[1], z=position[2],
                                      radius=spec["radius"], damage=spec["damage"])
                    for other in room.players:
                        if not other.alive or shooter_is_ally(room, player, other):
                            continue
                        distance = math.dist(position, (other.x, other.y + 0.9, other.z))
                        if distance > spec["radius"]:
                            continue
                        falloff = 1.0 - (distance / spec["radius"]) * 0.75
                        shooter_damage(room, player, other, spec["damage"] * falloff, "Frag")
                else:
                    shooter_add_event(room, "smoke", token=player.token, grenade="smoke",
                                      x=position[0], y=position[1], z=position[2],
                                      radius=spec["radius"], duration=spec["duration"])
            elif kind == "respawn":
                if not player.alive:
                    shooter_respawn(room, player)

        if not player.alive and now >= player.respawn_at:
            shooter_respawn(room, player)

        shooter_finish_reload(player, now)

        shooter_update_bots(room, now)

        if now >= room.round_ends_at:
            shooter_add_event(room, "round", scores={player.token: player.score for player in room.players})
            for party in parties.values():
                if party.game == "shooter" and party.game_code == code:
                    party_collect_result(party)
            for current in room.players:
                current.kills = 0
                current.deaths = 0
                current.score = 0
            room.round_ends_at = now + SHOOTER_ROUND_TIME
            room.revision += 1

        try:
            since = int(payload.get("since", 0) or 0)
        except (TypeError, ValueError):
            since = 0
        return jsonify({"room": shooter_room_view(room, token, since)})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)

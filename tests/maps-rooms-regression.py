"""Public discovery, shared map geometry, checkpoints and bot difficulty."""
import pathlib
import sys
import time
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import app


def main():
    client = app.app.test_client()
    app.parties.clear()
    host = client.post('/api/parties', json={'name': 'Ведущий'}).json
    code, token = host['party']['code'], host['playerToken']
    guest = client.post(f'/api/parties/{code}/join', json={'name': 'Друг'}).json
    assert client.get(f'/api/parties/{code}?playerToken={guest["playerToken"]}').json['party']['players'] == ['Ведущий', 'Друг']
    assert client.post(f'/api/parties/{code}/launch', json={'playerToken': guest['playerToken'], 'game': 'racing'}).status_code == 403
    assert client.post(f'/api/parties/{code}/launch', json={'playerToken': token, 'game': 'racing', 'gameCode': 'not-a-room'}).status_code == 409
    race = client.post('/api/races', json={'maxPlayers': 2}).json
    launch = client.post(f'/api/parties/{code}/launch', json={'playerToken': token, 'game': 'racing', 'gameCode': race['room']['code'], 'gameToken': race['playerToken']})
    assert launch.status_code == 200
    assert client.get(f'/api/parties/{code}?playerToken={guest["playerToken"]}').json['party']['gameCode'] == race['room']['code']
    assert client.post(f'/api/parties/{code}/leave', json={'playerToken': token}).status_code == 200
    assert client.get(f'/api/parties/{code}?playerToken={guest["playerToken"]}').json['party']['host']
    assert client.post(f'/api/parties/{code}/leave', json={'playerToken': guest['playerToken']}).status_code == 200
    assert client.get(f'/api/parties/{code}?playerToken={guest["playerToken"]}').status_code == 404
    app.races.clear()
    app.shooter_rooms.clear()
    for game, endpoint, maps in (
        ("racing", "/api/races", ("classic", "harbor", "canyon")),
        ("shooter", "/api/shooter/rooms", ("factory", "depot", "courtyard")),
    ):
        for map_name in maps:
            created = client.post(endpoint, json={"map": map_name, "public": True, "maxPlayers": 3, "bots": 1, "botDifficulty": "hard"})
            assert created.status_code == 201, created.json
            data = created.json
            code, token = data["room"]["code"], data["playerToken"]
            assert data["room"]["map"] == map_name
            listing = client.get(f"/api/public-rooms?game={game}").json["rooms"]
            listed = next(room for room in listing if room["code"] == code)
            assert listed["players"] == 2 and listed["bots"] == 1
            assert "token" not in str(listed).lower()
            joined = client.post(f"{endpoint}/{code}/join", json={})
            assert joined.status_code == 200
            assert code not in [r["code"] for r in client.get(f"/api/public-rooms?game={game}").json["rooms"]]
            client.post(f"{endpoint}/{code}/leave", json={"playerToken": token})
            client.post(f"{endpoint}/{code}/leave", json={"playerToken": joined.json["playerToken"]})
        private = client.post(endpoint, json={"maxPlayers": 2}).json
        assert private["room"]["code"] not in [r["code"] for r in client.get(f"/api/public-rooms?game={game}").json["rooms"]]
        for invalid in ({"map": "unknown"}, {"botDifficulty": "unknown"}):
            assert client.post(endpoint, json=invalid).status_code == 400

    for map_name in ("harbor", "canyon"):
        # Drive an entire lap through real state validation at a fixed 20 m/s.
        data = client.post('/api/races', json={"map": map_name, "maxPlayers": 1, "laps": 1}).json
        room = app.races[data["room"]["code"]]
        token = data["playerToken"]
        length = app.race_route_metrics(map_name)[1]
        clock = time.monotonic()
        for sequence in range(int(length) + 3):
            distance = min(sequence, length + 1)
            x, y, dx, dy = app.race_route_point(distance, map_name)
            with patch.object(app.time, 'monotonic', return_value=clock + sequence / 20):
                response = client.post(f'/api/races/{room.code}/state', json={
                    "playerToken": token, "sequence": sequence, "x": x, "y": y,
                    "heading": 0, "speed": 20, "position": distance, "finished": distance >= length,
                    "elapsed": sequence * 50,
                })
            assert response.status_code == 200, response.json
        assert room.players[0].finished, (map_name, room.players[0].next_checkpoint)

    distances = []
    data = client.post('/api/races', json={"maxPlayers": 2}).json
    ranking_room = app.races[data['room']['code']]
    client.post(f'/api/races/{ranking_room.code}/join', json={})
    ranking_room.players[0].position = 10
    ranking_room.players[0].elapsed = 100
    ranking_room.players[1].position = 30
    ranking_room.players[1].elapsed = 200
    assert [entry['number'] for entry in app.race_room_view(ranking_room)['leaderboard']] == [2, 1]
    ranking_room.players[0].finished = True
    assert app.race_room_view(ranking_room)['leaderboard'][0]['number'] == 1
    for difficulty in app.BOT_LEVELS:
        data = client.post('/api/races', json={"maxPlayers": 2, "bots": 1, "botDifficulty": difficulty, "map": "harbor"}).json
        room = app.races[data["room"]["code"]]
        room.bot_started_at -= 5
        app.update_race_bots(room)
        distances.append(room.players[1].position)
        room.bot_started_at -= 1000
        app.update_race_bots(room)
        assert room.players[1].finished
        room.players[0].finished = True
        response = client.post(f'/api/races/{room.code}/ready', json={"playerToken": data["playerToken"]})
        assert response.json["room"]["round"] == 2
        assert not room.players[1].finished
    assert distances == sorted(distances) and len(set(distances)) == 3

    for name in ("depot", "courtyard"):
        spawns, boxes = app.shooter_map_data(name)
        for x, y, z in spawns:
            assert not any(b[0] - .4 < x < b[3] + .4 and b[2] - .4 < z < b[5] + .4 for b in boxes)
        assert not app.shooter_has_line_of_sight((-12, 1, 0), (12, 1, 0), name)
        bot = app.ShooterPlayer(token="bot", name="bot", team="", color="", x=-12, z=0)
        for _ in range(100):
            app.shooter_move_bot(bot, 1, 0, .2, boxes)
        assert bot.x < -4, "bots must not walk through cover"
    for difficulty, level in app.BOT_LEVELS.items():
        room = app.ShooterRoom(code="test", mode="ffa", max_players=2, map_name="depot", bot_difficulty=difficulty)
        bot = app.shooter_add_player(room, "", True)
        target = app.shooter_add_player(room, "target")
        bot.x, bot.z, target.x, target.z = -40, -40, -35, -40
        app.shooter_update_bots(room, 100)
        assert target.health == 100, "bots must wait for reaction time"
        with patch.object(app.random, "random", return_value=0):
            app.shooter_update_bots(room, 100 + level["reaction"] + .01)
        assert target.health < 100
    print("PASS: public/private rooms, joining/full rooms, maps, complete laps, bot levels, replay and cover")


if __name__ == '__main__':
    main()

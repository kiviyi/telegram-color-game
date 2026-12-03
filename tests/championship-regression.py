"""Championship awards real finished rounds only once, and keeps standings."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import app
from unittest.mock import patch

client = app.app.test_client()
host = client.post('/api/parties', json={'name': 'A'}).json
code, token = host['party']['code'], host['playerToken']
guest = client.post(f'/api/parties/{code}/join', json={'name': 'B'}).json['playerToken']
assert client.post(f'/api/parties/{code}/championship', json={'playerToken': guest, 'active': True}).status_code == 403
assert client.post(f'/api/parties/{code}/championship', json={'playerToken': token, 'active': True}).json['party']['championship']
assert client.post(f'/api/parties/{code}/join', json={'name': 'C'}).status_code == 409
match = client.post('/api/bomber/rooms', json={'maxPlayers': 2, 'bots': 0}).json
match_code = match['room']['code']
launch = {'playerToken': token, 'game': 'bomber', 'gameCode': match_code, 'gameToken': match['playerToken']}
assert client.post(f'/api/parties/{code}/launch', json=launch).status_code == 200
assert client.post(f'/api/parties/{code}/launch', json=launch).status_code == 409
joined = client.post(f'/api/bomber/rooms/{match_code}/join', json={}).json
assert client.post(f'/api/parties/{code}/register', json={'playerToken': guest, 'gameToken': match['playerToken']}).status_code == 403
assert client.post(f'/api/parties/{code}/register', json={'playerToken': guest, 'gameToken': joined['playerToken']}).status_code == 200
assert client.post(f'/api/parties/{code}/register', json={'playerToken': token, 'gameToken': joined['playerToken']}).status_code == 403
app.bomber_rooms[match_code].players[match['playerToken']]['alive'] = False
app.bomber_rooms[match_code].winner = 'B'
state = client.get(f'/api/parties/{code}?playerToken={token}').json['party']
assert state['standings'] == [{'name': 'B', 'points': 3}, {'name': 'A', 'points': 1}]
assert len(client.get(f'/api/parties/{code}?playerToken={token}').json['party']['history']) == 1
assert client.post(f'/api/bomber/rooms/{match_code}/leave', json={'playerToken': joined['playerToken']}).status_code == 200
assert len(client.get(f'/api/parties/{code}?playerToken={token}').json['party']['history']) == 1
race = client.post('/api/races', json={'maxPlayers': 2, 'bots': 0}).json
race_code = race['room']['code']
assert client.post(f'/api/parties/{code}/launch', json={'playerToken': token, 'game': 'racing', 'gameCode': race_code, 'gameToken': race['playerToken']}).status_code == 200
race_guest = client.post(f'/api/races/{race_code}/join', json={}).json['playerToken']
assert client.post(f'/api/parties/{code}/register', json={'playerToken': guest, 'gameToken': race_guest}).status_code == 200
race_room = app.races[race_code]
race_room.started = True
for racer in race_room.players:
    racer.finished = True
    racer.elapsed = 1000 if racer.token == race_guest else 2000
assert client.post(f'/api/races/{race_code}/leave', json={'playerToken': race_guest}).status_code == 200
state = client.get(f'/api/parties/{code}?playerToken={token}').json['party']
assert state['standings'] == [{'name': 'B', 'points': 6}, {'name': 'A', 'points': 2}]
assert len(state['history']) == 2
shooter = client.post('/api/shooter/rooms', json={'maxPlayers': 2, 'bots': 0, 'mode': 'ffa', 'playerName': 'A'}).json
shooter_code = shooter['room']['code']
assert client.post(f'/api/parties/{code}/launch', json={'playerToken': token, 'game': 'shooter', 'gameCode': shooter_code, 'gameToken': shooter['playerToken']}).status_code == 200
shooter_guest = client.post(f'/api/shooter/rooms/{shooter_code}/join', json={'playerName': 'B'}).json['playerToken']
assert client.post(f'/api/parties/{code}/register', json={'playerToken': guest, 'gameToken': shooter_guest}).status_code == 200
shooter_room = app.shooter_rooms[shooter_code]
for player in shooter_room.players:
    player.score = 8 if player.token == shooter['playerToken'] else 2
shooter_room.round_ends_at = 0
with patch.object(app, 'shooter_update_bots'):
    assert client.post(f'/api/shooter/rooms/{shooter_code}/state', json={'playerToken': shooter['playerToken']}).status_code == 200
state = client.get(f'/api/parties/{code}?playerToken={token}').json['party']
assert state['standings'] == [{'name': 'B', 'points': 7}, {'name': 'A', 'points': 5}]
assert len(state['history']) == 3
color = client.post('/api/rooms', json={}).json
color_code = color['room']['code']
assert client.post(f'/api/parties/{code}/launch', json={'playerToken': token, 'game': 'color-track', 'gameCode': color_code, 'gameToken': color['playerToken']}).status_code == 200
color_guest = client.post(f'/api/rooms/{color_code}/join', json={}).json['playerToken']
assert client.post(f'/api/parties/{code}/register', json={'playerToken': guest, 'gameToken': color_guest}).status_code == 200
app.rooms[color_code].winner = color['playerToken']
assert client.post(f'/api/rooms/{color_code}/leave', json={'playerToken': color['playerToken']}).status_code == 200
state = client.get(f'/api/parties/{code}?playerToken={token}').json['party']
assert state['standings'] == [{'name': 'A', 'points': 8}, {'name': 'B', 'points': 8}]
assert len(state['history']) == 4
assert client.post(f'/api/parties/{code}/championship', json={'playerToken': token, 'active': False}).status_code == 200
print('PASS: championship authorization, registration, all four game results, once-only awards and standings')

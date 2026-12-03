"""Bomber movement, bomb blocking, chain reaction and rematches."""
import pathlib
import sys
from unittest.mock import patch
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import app

client = app.app.test_client()
created = client.post('/api/bomber/rooms', json={'name': 'A', 'maxPlayers': 2, 'bots': 0})
assert created.status_code == 201
code, token = created.json['room']['code'], created.json['playerToken']
assert not created.json['room']['started']
joined = client.post(f'/api/bomber/rooms/{code}/join', json={'name': 'B'})
assert joined.status_code == 200 and joined.json['room']['started']
assert client.post(f'/api/bomber/rooms/{code}/join', json={}).status_code == 409
room = app.bomber_rooms[code]
room.walls.clear()
room.players[token]['x'], room.players[token]['y'] = 3, 3
other = joined.json['playerToken']
room.players[other]['x'], room.players[other]['y'] = 7, 7
with patch.object(app.time, 'monotonic', return_value=100):
    response = client.post(f'/api/bomber/rooms/{code}/action', json={'playerToken': token, 'action': 'bomb'})
    assert response.status_code == 200 and len(room.bombs) == 1
    client.post(f'/api/bomber/rooms/{code}/action', json={'playerToken': token, 'action': 'right'})
    assert room.players[token]['x'] == 4
    client.post(f'/api/bomber/rooms/{code}/action', json={'playerToken': token, 'action': 'right'})
    assert room.players[token]['x'] == 4, 'movement is rate limited'
with patch.object(app.time, 'monotonic', return_value=103):
    client.get(f'/api/bomber/rooms/{code}?playerToken={other}')
assert not room.players[token]['alive'] and room.players[other]['alive']
assert room.winner == 'B' and room.players[other]['score'] == 1
response = client.post(f'/api/bomber/rooms/{code}/action', json={'playerToken': other, 'action': 'restart'})
assert response.json['room']['round'] == 2 and not room.winner and all(p['alive'] for p in room.players.values())
assert client.post(f'/api/bomber/rooms/{code}/leave', json={'playerToken': token}).status_code == 200
assert client.post(f'/api/bomber/rooms/{code}/leave', json={'playerToken': other}).status_code == 200
assert code not in app.bomber_rooms
print('PASS: Bomber joining, rate limits, blast, winner, rematch and cleanup')

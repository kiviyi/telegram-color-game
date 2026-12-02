import json
import pathlib
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import app


def post_state(client, code, token, sequence, pose, round_number=1):
    x, y, heading = pose
    return client.post(
        f"/api/races/{code}/state",
        json={
            "playerToken": token,
            "sequence": sequence,
            "round": round_number,
            "position": 0,
            "x": x,
            "y": y,
            "heading": heading,
            "speed": 3,
            "steering": 0,
        },
    )


def main():
    with app.rooms_lock:
        app.races.clear()
        app.race_event_tickets.clear()

    creator = app.app.test_client()
    # Default room creation must leave a place for a second browser/client.
    default_created = creator.post("/api/races", json={}).get_json()
    default_code = default_created["room"]["code"]
    assert default_created["room"]["maxPlayers"] == 2
    assert default_created["room"]["started"] is False
    guest = app.app.test_client()
    default_join = guest.post(f"/api/races/{default_code}/join", json={})
    assert default_join.status_code == 200, default_join.get_json()
    assert default_join.get_json()["room"]["started"] is True
    assert len(default_join.get_json()["room"]["players"]) == 2
    solo = creator.post("/api/races", json={"maxPlayers": 1}).get_json()
    solo_join = guest.post(f"/api/races/{solo['room']['code']}/join", json={})
    assert solo_join.status_code == 409
    assert "одиночный" in solo_join.get_json()["error"]

    created = creator.post("/api/races", json={"maxPlayers": 2, "laps": 1}).get_json()
    code = created["room"]["code"]
    first_token = created["playerToken"]
    joined = creator.post(f"/api/races/{code}/join", json={}).get_json()
    second_token = joined["playerToken"]
    positions = [(p["x"], p["y"], p["heading"]) for p in joined["room"]["players"]]

    for token, pose in zip((first_token, second_token), positions):
        response = post_state(creator, code, token, 0, pose)
        assert response.status_code == 200, response.get_json()

    def send(item):
        token, sequence, pose = item
        return post_state(app.app.test_client(), code, token, sequence, pose)

    # Requests can finish in any order. The server must retain the highest
    # sequence and must never let a late packet roll the player backwards.
    requests = [(first_token, sequence, (positions[0][0] + sequence * 0.02, positions[0][1], positions[0][2])) for sequence in (1, 3, 2)]
    with ThreadPoolExecutor(max_workers=3) as pool:
        responses = list(pool.map(send, requests))
    assert all(response.status_code == 200 for response in responses)

    room = creator.get(f"/api/races/{code}?playerToken={first_token}").get_json()["room"]
    first = next(player for player in room["players"] if player["number"] == 1)
    assert first["stateSequence"] == 3, first
    assert abs(first["x"] - (positions[0][0] + 3 * 0.02)) < 1e-9, first
    stale = post_state(creator, code, first_token, 2, positions[0])
    assert stale.status_code == 200 and stale.get_json().get("stale") is True
    after_stale = stale.get_json()["room"]["players"][0]
    assert after_stale["stateSequence"] == 3
    assert abs(after_stale["x"] - first["x"]) < 1e-9
    wrong_round = post_state(creator, code, first_token, 4, positions[0], round_number=99)
    assert wrong_round.status_code == 200 and wrong_round.get_json().get("stale") is True

    base_revision = room["revision"]
    ticket = creator.post(f"/api/races/{code}/events-ticket", json={"playerToken": first_token}).get_json()["ticket"]
    stream_response = app.app.test_client().get(
        f"/api/races/{code}/events?ticket={ticket}&after={base_revision}",
        buffered=False,
    )
    assert stream_response.status_code == 200
    stream_iterator = iter(stream_response.response)
    connected = next(stream_iterator).decode()
    assert connected.startswith(": connected")
    fresh_pose = (positions[0][0] + 0.12, positions[0][1], positions[0][2])
    fresh = post_state(creator, code, first_token, 4, fresh_pose)
    assert fresh.status_code == 200, fresh.get_json()
    event = next(stream_iterator).decode()
    stream_response.close()
    event_data = json.loads(event.removeprefix("data: ").strip())
    assert event_data["room"]["revision"] > base_revision

    # Enforce the configured connection bound without keeping many Flask test
    # request contexts alive at once.
    held_slots = 0
    while app.race_stream_slots.acquire(blocking=False):
        held_slots += 1
    assert held_slots == 16
    full = app.app.test_client().get(
        f"/api/races/{code}/events?ticket={ticket}&after=999999",
        buffered=False,
    )
    assert full.status_code == 503
    for _ in range(held_slots):
        app.race_stream_slots.release()

    close_response = app.app.test_client().get(
        f"/api/races/{code}/events?ticket={ticket}&after=999999",
        buffered=False,
    )
    close_iterator = iter(close_response.response)
    assert next(close_iterator).decode().startswith(": connected")
    close_response.close()
    assert app.race_stream_slots.acquire(blocking=False), "closing a stream must release its slot"
    app.race_stream_slots.release()

    close_response = app.app.test_client().get(
        f"/api/races/{code}/events?ticket={ticket}&after=999999",
        buffered=False,
    )
    close_iterator = iter(close_response.response)
    assert next(close_iterator).decode().startswith(": connected")
    left = creator.post(f"/api/races/{code}/leave", json={"playerToken": second_token})
    assert left.status_code == 200
    closed_event = next(close_iterator).decode()
    close_response.close()
    assert closed_event.startswith("event: closed"), "SSE clients must be notified when their room closes"
    assert creator.get(f"/api/races/{code}/events?ticket=invalid&after=0").status_code == 403

    with app.rooms_lock:
        app.races.clear()
        app.race_event_tickets.clear()
    print("PASS: concurrent sequence ordering, stale round rejection, bounded streams and SSE lifecycle")


if __name__ == "__main__":
    main()

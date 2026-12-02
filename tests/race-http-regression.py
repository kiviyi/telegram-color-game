import json
import pathlib
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen

from werkzeug.serving import make_server

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import app


def request_json(base_url, path, method="GET", payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    request = Request(
        base_url + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    with urlopen(request, timeout=4) as response:
        return json.loads(response.read())


def post_state(base_url, code, token, sequence, pose):
    x, y, heading = pose
    return request_json(
        base_url,
        f"/api/races/{code}/state",
        "POST",
        {
            "playerToken": token,
            "sequence": sequence,
            "round": 1,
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
    server = make_server("127.0.0.1", 0, app.app, threaded=True)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    try:
        created = request_json(base_url, "/api/races", "POST", {"maxPlayers": 2, "laps": 1})
        code, first_token = created["room"]["code"], created["playerToken"]
        joined = request_json(base_url, f"/api/races/{code}/join", "POST", {})
        second_token = joined["playerToken"]
        poses = [(p["x"], p["y"], p["heading"]) for p in joined["room"]["players"]]
        for token, pose in zip((first_token, second_token), poses):
            post_state(base_url, code, token, 0, pose)

        def send(sequence):
            pose = (poses[0][0] + sequence * 0.02, poses[0][1], poses[0][2])
            post_state(base_url, code, first_token, sequence, pose)

        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(send, (1, 3, 2)))
        current = request_json(base_url, f"/api/races/{code}?playerToken={first_token}")["room"]
        assert current["players"][0]["stateSequence"] == 3
        assert abs(current["players"][0]["x"] - (poses[0][0] + 3 * 0.02)) < 1e-9

        ticket = request_json(
            base_url,
            f"/api/races/{code}/events-ticket",
            "POST",
            {"playerToken": first_token},
        )["ticket"]
        event_request = Request(base_url + f"/api/races/{code}/events?ticket={ticket}&after={current['revision']}")
        streams = [urlopen(event_request, timeout=4), urlopen(event_request, timeout=4)]
        try:
            for stream in streams:
                assert stream.readline().startswith(b": connected")
                stream.readline()  # Empty line following initial comment.
            sent_at = time.perf_counter()
            post_state(
                base_url,
                code,
                first_token,
                4,
                (poses[0][0] + 0.12, poses[0][1], poses[0][2]),
            )
            for stream in streams:
                while True:
                    line = stream.readline()
                    if not line:
                        raise AssertionError("SSE closed before delivering the update")
                    if line.startswith(b"data: "):
                        event = json.loads(line.removeprefix(b"data: ").strip())
                        assert event["room"]["revision"] > current["revision"]
                        break
            event_latency_ms = (time.perf_counter() - sent_at) * 1000
            assert event_latency_ms < 250, f"local server SSE delivery took {event_latency_ms:.1f} ms"
        finally:
            for stream in streams:
                stream.close()

        request_json(base_url, f"/api/races/{code}/leave", "POST", {"playerToken": second_token})
        health = request_json(base_url, "/api/health")
        assert health["status"] == "ok"
        print(f"PASS: threaded HTTP, concurrent POST ordering, two SSE subscribers updated in {event_latency_ms:.1f} ms")
    finally:
        server.shutdown()
        server_thread.join(timeout=2)
        server.server_close()
        with app.rooms_lock:
            app.races.clear()
            app.race_event_tickets.clear()


if __name__ == "__main__":
    main()

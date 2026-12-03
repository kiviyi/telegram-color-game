"""Regression checks for shooter controls, reload state, models and map data."""

import json
import pathlib
import struct
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app


def glb_node_names(path: pathlib.Path) -> set[str]:
    with path.open("rb") as handle:
        magic, version, _ = struct.unpack("<4sII", handle.read(12))
        assert magic == b"glTF" and version == 2
        chunk_length, chunk_type = struct.unpack("<II", handle.read(8))
        assert chunk_type == 0x4E4F534A
        document = json.loads(handle.read(chunk_length))
    return {node["name"] for node in document.get("nodes", []) if node.get("name")}


def main() -> None:
    client = app.app.test_client()
    created = client.post("/api/shooter/rooms", json={"mode": "ffa", "roomCode": "shooter-regression"})
    assert created.status_code == 201, created.get_json()
    token = created.get_json()["playerToken"]
    state_url = "/api/shooter/rooms/shooter-regression/state"

    switched = client.post(state_url, json={
        "playerToken": token,
        "ammo": 10,
        "events": [{"type": "switch", "weapon": "Pistol"}],
    })
    assert switched.status_code == 200, switched.get_json()
    with app.rooms_lock:
        player = next(p for p in app.shooter_rooms["shooter-regression"].players if p.token == token)
        assert player.weapon == "Pistol" and player.ammo == 10

    started = client.post(state_url, json={
        "playerToken": token,
        "events": [{"type": "reload", "weapon": "Pistol"}],
    })
    assert started.status_code == 200, started.get_json()
    with app.rooms_lock:
        assert player.ammo == 10 and player.reserve == 120
        assert player.reload_until > time.time()

    blocked_shot = client.post(state_url, json={
        "playerToken": token,
        "events": [{"type": "shot", "weapon": "Pistol"}],
    })
    assert blocked_shot.status_code == 200, blocked_shot.get_json()
    with app.rooms_lock:
        assert player.ammo == 10, "firing during reload must not consume a round"
        player.reload_until = time.time() - 0.1

    finished = client.post(state_url, json={"playerToken": token})
    assert finished.status_code == 200, finished.get_json()
    with app.rooms_lock:
        assert player.ammo == 15 and player.reserve == 115
        assert player.reload_until == 0

    boxes = app.shooter_map_data()[1]
    assert len(boxes) >= 700, f"map collision data is missing: {len(boxes)} boxes"
    assert not app.shooter_has_line_of_sight((0, 2, -48), (0, 2, -51)), "perimeter wall must block line of sight"

    model_names = glb_node_names(ROOT / "web/assets/shooter-assets.glb")
    for weapon in ("Pistol", "Rifle", "Shotgun", "Sniper"):
        assert f"Weapon_{weapon}_Body" in model_names, f"missing {weapon} weapon model"

    shooter_js = (ROOT / "web/shooter.js").read_text(encoding="utf-8")
    assert 'event.code === "KeyR"' in shooter_js
    assert 'document.addEventListener("wheel", onMouseWheel' in shooter_js
    assert "switchWeapon(event.deltaY > 0 ? nextWeapon() : previousWeapon())" in shooter_js
    assert "resolveHorizontal(\"x\")" in shooter_js and "resolveHorizontal(\"z\")" in shooter_js

    client.post(f"/api/shooter/rooms/shooter-regression/leave", json={"playerToken": token})
    print("PASS: mouse-wheel/key controls, reload, weapon models, and map collision data")


if __name__ == "__main__":
    main()

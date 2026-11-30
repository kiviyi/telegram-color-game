import hashlib
import hmac
import json
import os
import time
from urllib.parse import parse_qsl

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(BASE_DIR, "web")
app = Flask(__name__, static_folder=None)


def validate_init_data(init_data: str, bot_token: str, max_age: int = 86400):
    """Validate Telegram Web App initData and return parsed fields, or None."""
    if not init_data or not bot_token:
        return None

    try:
        values = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
        received_hash = values.pop("hash")
        auth_date = int(values["auth_date"])
    except (KeyError, TypeError, ValueError):
        return None

    if auth_date > time.time() + 30 or time.time() - auth_date > max_age:
        return None

    data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(values.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_hash, received_hash):
        return None

    if "user" in values:
        try:
            values["user"] = json.loads(values["user"])
        except json.JSONDecodeError:
            return None
    return values


@app.get("/")
def index():
    return send_from_directory(WEB_DIR, "index.html")


@app.get("/<path:filename>")
def static_files(filename):
    return send_from_directory(WEB_DIR, filename)


@app.get("/api/health")
def health():
    return jsonify({"status": "ok"})


@app.post("/api/auth")
def authenticate():
    bot_token = os.getenv("BOT_TOKEN", "")
    payload = request.get_json(silent=True) or {}
    user_data = validate_init_data(payload.get("initData", ""), bot_token)
    if user_data is None:
        return jsonify({"ok": False, "error": "Invalid or expired Telegram data"}), 401
    return jsonify({"ok": True, "user": user_data.get("user")})


if __name__ == "__main__":
    app.run(
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG", "false").lower() == "true",
    )

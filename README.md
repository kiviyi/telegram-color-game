# Telegram Mini Games

Starter project for Telegram Mini Apps with a Python Flask backend and HTML5/JavaScript frontend.

## Requirements

- Python 3.10 or newer
- A Telegram bot token from [@BotFather](https://t.me/BotFather)
- A public HTTPS URL for Telegram to open the Mini App

## Setup

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set `BOT_TOKEN` and `WEBAPP_URL`. Never commit `.env` or expose the bot token in frontend files.

## Run locally

In one terminal, start the web app:

```powershell
py app.py
```

In another terminal, start the bot:

```powershell
py bot.py
```

The web app is available at `http://127.0.0.1:5000`; `/api/health` is its health check. Telegram requires a public HTTPS address to open the Mini App, so configure a deployment or HTTPS tunnel and set that URL in both `WEBAPP_URL` and the bot's Mini App settings in BotFather.

## Project structure

- `app.py` serves the frontend and validates Telegram `initData` on the backend.
- `bot.py` runs the Telegram bot and provides the `/start` launch button.
- `web/` contains the game HTML, CSS, and JavaScript.
- `.env.example` documents local secrets and settings; copy it to `.env`.

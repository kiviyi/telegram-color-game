# Telegram Mini Games

Starter project for Telegram HTML5 Games created through @BotFather, with a Python bot and HTML5/JavaScript frontend.

## Requirements

- Python 3.10 or newer
- A Telegram bot token from [@BotFather](https://t.me/BotFather)
- A public HTTPS URL registered as the game URL in @BotFather

## Setup

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

In @BotFather, create the game with `/newgame`, set its HTML5 URL in the game settings, and note the short name. Set `BOT_TOKEN`, `GAME_SHORT_NAME`, and the same HTML5 URL in `GAME_URL`. The `t.me/...?...` link is a Telegram launch link, not the HTML5 URL. Never commit `.env` or expose the bot token in frontend files.

## Run locally

In one terminal, start the web app:

```powershell
py app.py
```

In another terminal, start the bot:

```powershell
py bot.py
```

The web app is available at `http://127.0.0.1:5000`; `/api/health` is its health check. Telegram requires the game's configured URL in BotFather to be publicly accessible over HTTPS. `GAME_URL` must match that URL exactly.

## Project structure

- `app.py` serves the game frontend.
- `bot.py` runs the Telegram bot and sends the registered game with `sendGame`.
- `web/` contains the game HTML, CSS, and JavaScript.
- `.env.example` documents local secrets and settings; copy it to `.env`.

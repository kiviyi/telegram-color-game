# Цветная дорожка — Telegram HTML5 Game

Мультиплеерная игра для двух человек. Игроки создают комнату и подключаются по шестизначному коду. На каждом ходу выбирается цвет, а фишка перемещается на ближайшую плитку этого цвета; при равном расстоянии выбирается плитка впереди.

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

## Архитектура

- Netlify: статические файлы из папки `web/`.
- Render: Python API из `app.py`, который хранит комнаты в памяти.
- Telegram Bot: запускает зарегистрированную HTML5 Game.

После публикации backend откройте `web/game.js` и замените:

```js
const API_BASE = "https://YOUR-BACKEND.onrender.com";
```

на реальный адрес сервиса Render. После этого повторно загрузите папку `web/` в Netlify.

## Локальный запуск

Установите зависимости:

```powershell
pip install -r requirements.txt
```

В Windows запускайте backend так:

```powershell
py app.py
```

После запуска API будет доступен по адресу `http://127.0.0.1:5000`.

Команду `gunicorn app:app` не нужно запускать в Windows: Gunicorn предназначен для Linux и используется на Render.

Для локальной игры измените `API_BASE` в `web/game.js` на пустую строку:

```js
const API_BASE = "";
```

И откройте `http://127.0.0.1:5000`.

## Публикация backend на Render

1. Загрузите проект в GitHub.
2. В Render выберите `New → Web Service` и подключите репозиторий.
3. Render автоматически использует `render.yaml`, либо задайте вручную:
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `gunicorn app:app`
4. Скопируйте адрес Render в `web/game.js` как `API_BASE`.
5. Загрузите обновлённую папку `web/` в Netlify.
6. В BotFather укажите Netlify-адрес игры, а в `.env` оставьте такой же адрес в `GAME_URL`.

Для production следует заменить хранение комнат в памяти на Redis или базу данных: при перезапуске Render текущие комнаты исчезнут.

## Project structure

- `app.py` serves the game frontend.
- `bot.py` runs the Telegram bot and sends the registered game with `sendGame`.
- `web/` contains the game HTML, CSS, and JavaScript.
- `.env.example` documents local secrets and settings; copy it to `.env`.

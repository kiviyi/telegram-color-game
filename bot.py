import logging
import os

from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update, WebAppInfo
from telegram.ext import Application, CommandHandler, ContextTypes

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    webapp_url = os.getenv("WEBAPP_URL", "").strip()
    if not webapp_url.startswith("https://"):
        await update.message.reply_text(
            "Mini App is not configured yet. Set WEBAPP_URL to its public HTTPS address."
        )
        return

    keyboard = [[InlineKeyboardButton("Play", web_app=WebAppInfo(url=webapp_url))]]
    await update.message.reply_text("Welcome! Tap below to start playing.", reply_markup=InlineKeyboardMarkup(keyboard))


def main() -> None:
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token or token == "your_telegram_bot_token":
        raise RuntimeError("Set BOT_TOKEN in .env before starting the bot.")

    application = Application.builder().token(token).build()
    application.add_handler(CommandHandler("start", start))
    logger.info("Bot is running. Press Ctrl+C to stop.")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()

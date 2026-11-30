import logging
import os

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    game_short_name = os.getenv("GAME_SHORT_NAME", "").strip()
    game_url = os.getenv("GAME_URL", "").strip()
    if not game_short_name or game_short_name == "your_game_short_name":
        await update.message.reply_text("Set GAME_SHORT_NAME in .env to the short name from @BotFather.")
        return
    if not game_url.startswith("https://") or "example.com" in game_url:
        await update.message.reply_text("Set GAME_URL to the exact public HTTPS game URL from @BotFather.")
        return
    await update.message.reply_text("Choose the game button below:")
    await update.message.reply_game(game_short_name=game_short_name)


async def game_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Open the exact game URL registered for this short name in @BotFather."""
    query = update.callback_query
    if query and query.game_short_name:
        await query.answer(url=os.getenv("GAME_URL", "").strip())


def main() -> None:
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token or token == "your_telegram_bot_token":
        raise RuntimeError("Set BOT_TOKEN in .env before starting the bot.")

    application = Application.builder().token(token).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CallbackQueryHandler(game_callback))
    logger.info("Bot is running. Press Ctrl+C to stop.")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()

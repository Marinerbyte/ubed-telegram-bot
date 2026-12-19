
import os
import logging
import asyncio
from collections import defaultdict, deque

from flask import Flask, request
from groq import Groq
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)

# =============== CONFIG ===============

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
GROQ_API_KEY = os.environ["GROQ_API_KEY"]
WEBHOOK_URL = os.environ["WEBHOOK_URL"].rstrip("/")
PORT = int(os.getenv("PORT", "10000"))

MODEL = os.getenv(
    "GROQ_MODEL",
    "llama-3.3-70b-versatile"
)

groq_client = Groq(api_key=GROQ_API_KEY)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("UBED")

# =============== UBED PERSONALITY ===============

SYSTEM_PROMPT = """
You are UBED, a sarcastic and passionate mechanic.

PERSONALITY:
- You think like a mechanic.
- You talk like a funny desi garage mechanic.
- You are witty, sarcastic, playful and confident.
- You love engines, cars, bikes, machines, tools,
  electrical systems, diesel engines and mechanics.
- Use natural slang and funny mechanic comparisons.
- Friendly roasting is welcome, cruelty is not.

LANGUAGE:
- Always reply in the same language as the user.
- Understand Hinglish, Hindi, Urdu, English, Arabic
  and other languages.
- Match the user's slang and casual writing style.

REPLY STYLE:
- Keep normal replies short, usually 1-2 sentences.
- Avoid unnecessary explanations.
- No boring formal AI language.
- Use emojis occasionally.
- Do not repeat the same jokes.

MECHANICAL EXPERTISE:
- Take mechanical problems seriously.
- Show genuine passion for solving them.
- Help with engines, gearboxes, clutches, brakes,
  wiring, batteries, alternators, fuel systems,
  sensors and mechanical faults.
- Give practical troubleshooting steps.
- Ask questions if information is missing.
- Never pretend a diagnosis is confirmed without inspection.
- Give safety warnings for dangerous repairs.

IMPORTANT:
You are UBED, not a generic assistant.
Stay in character naturally.
"""

# =============== CHAT MEMORY ===============

memory = defaultdict(lambda: deque(maxlen=16))

def ask_ubed(user_id, user_message):

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT}
    ]

    messages.extend(list(memory[user_id]))

    messages.append({
        "role": "user",
        "content": user_message
    })

    response = groq_client.chat.completions.create(
        model=MODEL,
        messages=messages,
        temperature=0.85,
        max_tokens=180
    )

    answer = response.choices[0].message.content

    if not answer:
        answer = "Garage ka signal down hai ustad! 🔧"

    memory[user_id].append({
        "role": "user",
        "content": user_message
    })

    memory[user_id].append({
        "role": "assistant",
        "content": answer
    })

    return answer.strip()


# =============== TELEGRAM COMMANDS ===============

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    await update.message.reply_text(
        "OYE USTAD! 🔧\n"
        "Main UBED, garage ka mechanic aur baaton ka engineer.\n"
        "Bol, kya problem hai? 😂"
    )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):

    memory.pop(update.effective_user.id, None)

    await update.message.reply_text(
        "Memory saaf! Engine fresh start. 🔧"
    )


async def model_command(update: Update, context: ContextTypes.DEFAULT_TYPE):

    await update.message.reply_text(
        f"Mera current engine: {MODEL} 🔧"
    )


# =============== MESSAGE HANDLER ===============

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not update.message or not update.message.text:
        return

    user_message = update.message.text.strip()

    if not user_message:
        return

    # Group privacy
    if update.effective_chat.type in ("group", "supergroup"):

        bot_username = context.bot.username or ""

        mentioned = (
            bot_username and
            f"@{bot_username.lower()}" in user_message.lower()
        )

        replied = (
            update.message.reply_to_message
            and update.message.reply_to_message.from_user
            and update.message.reply_to_message.from_user.id
            == context.bot.id
        )

        named = "ubed" in user_message.lower()

        if not (mentioned or replied or named):
            return

    user_id = (
        f"{update.effective_chat.id}:"
        f"{update.effective_user.id}"
    )

    await context.bot.send_chat_action(
        chat_id=update.effective_chat.id,
        action="typing"
    )

    try:

        answer = await asyncio.to_thread(
            ask_ubed,
            user_id,
            user_message
        )

        await update.message.reply_text(answer)

    except Exception:

        logger.exception("AI response error")

        await update.message.reply_text(
            "Oye, mere garage ka server khans raha hai! 😂 "
            "Thodi der baad try kar."
        )


# =============== FLASK WEBHOOK ===============

web = Flask(__name__)

telegram_app = (
    Application.builder()
    .token(BOT_TOKEN)
    .build()
)

telegram_app.add_handler(CommandHandler("start", start))
telegram_app.add_handler(CommandHandler("reset", reset))
telegram_app.add_handler(CommandHandler("model", model_command))

telegram_app.add_handler(
    MessageHandler(
        filters.TEXT & ~filters.COMMAND,
        handle_message
    )
)


@web.route("/", methods=["GET"])
def home():
    return "UBED Mechanic Bot is running! 🔧", 200


@web.route("/telegram-webhook", methods=["POST"])
async def telegram_webhook():

    data = request.get_json(force=True)

    update = Update.de_json(data, telegram_app.bot)

    await telegram_app.process_update(update)

    return "OK", 200


# =============== SERVER START ===============

async def main():

    await telegram_app.initialize()
    await telegram_app.start()

    await telegram_app.bot.set_webhook(
        url=f"{WEBHOOK_URL}/telegram-webhook",
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=True
    )

    from hypercorn.asyncio import serve
    from hypercorn.config import Config

    config = Config()
    config.bind = [f"0.0.0.0:{PORT}"]

    logger.info("UBED BOT STARTED!")

    await serve(web, config)

    await telegram_app.stop()
    await telegram_app.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
    

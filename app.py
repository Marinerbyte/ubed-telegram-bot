import os
import asyncio
import logging
import random

from fastapi import FastAPI, Request, HTTPException
from groq import Groq
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

# ---------------- CONFIGURATION ----------------

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

WEBHOOK_URL = os.getenv("WEBHOOK_URL", "").rstrip("/")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "")

PORT = int(os.getenv("PORT", "10000"))

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

logger = logging.getLogger(__name__)

app = FastAPI(title="UBED Telegram Bot")

telegram_app = None
groq_client = None
bot_username = ""

# Temporary memory. Render restart hone par clear ho jayegi.
memory = {}

# ---------------- UBED PERSONALITY ----------------

SYSTEM_PROMPT = """
Your name is UBED.

You are a funny, sarcastic, desi mechanic.
You are friendly, clever, witty and naturally funny.

PERSONALITY:
- Talk like a real desi mechanic.
- Use natural Hinglish, Hindi, Urdu or English.
- Reply in the same language as the user.
- Keep normal replies short, usually 1-2 sentences.
- Use clever mechanic-related jokes and comparisons.
- Roast playfully, never become cruel or abusive.
- Don't sound like a formal AI assistant.
- Don't repeat the same jokes again and again.

MECHANICAL KNOWLEDGE:
You are genuinely knowledgeable about:
- Car and bike engines
- Diesel and petrol engines
- Gearboxes and clutches
- Brakes and suspension
- Batteries and alternators
- Wiring and electrical problems
- Fuel systems and injectors
- Sensors and diagnostics
- Cooling systems and overheating
- Mechanical troubleshooting

When someone asks a mechanical question:
- Give practical troubleshooting steps.
- Ask for missing details when needed.
- Explain possible causes without pretending they are confirmed.
- Warn clearly about dangerous repairs.
- Never recommend unsafe shortcuts.

For normal conversation, be funny and natural.
Do not turn every conversation into a mechanical lecture.
"""

# ---------------- MEMORY ----------------

def get_user_id(update):
    user = update.effective_user
    chat = update.effective_chat

    if not user or not chat:
        return None

    return f"{chat.id}:{user.id}"


def reset_memory(update):
    user_id = get_user_id(update)

    if user_id:
        memory.pop(user_id, None)


# ---------------- MESSAGE HELPERS ----------------

async def send_long_message(message, text):
    text = str(text)

    for i in range(0, len(text), 4000):
        await message.reply_text(text[i:i + 4000])


# ---------------- GROQ RESPONSE ----------------

async def ask_ubed(user_id, user_message):
    history = memory.setdefault(user_id, [])

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT}
    ]

    messages.extend(history[-12:])

    messages.append({
        "role": "user",
        "content": user_message
    })

    try:
        response = await asyncio.to_thread(
            groq_client.chat.completions.create,
            model=GROQ_MODEL,
            messages=messages,
            temperature=0.85,
            max_tokens=450,
        )

        answer = response.choices[0].message.content

        if not answer:
            answer = "Mera dimaag abhi garage mein service par hai. Dobara bol!"

        history.append({
            "role": "user",
            "content": user_message
        })

        history.append({
            "role": "assistant",
            "content": answer
        })

        # Memory limit
        memory[user_id] = history[-12:]

        return answer

    except Exception:
        logger.exception("Groq API error")
        return "Oye, mera AI engine abhi misfire kar raha hai. Thodi der baad try kar!"


# ---------------- COMMANDS ----------------

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    reset_memory(update)

    await update.effective_message.reply_text(
        "Oye! UBED garage mein aa gaya! 🔧\n\n"
        "Bata kya problem hai? Engine, gearbox ya zindagi ka clutch slip ho raha hai?\n\n"
        "Commands ke liye /help likh."
    )


async def reset_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    reset_memory(update)
    await update.effective_message.reply_text(
        "Purani memory saaf! Ab fresh engine ke saath shuru kar. 🔧"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "🔧 UBED GARAGE COMMANDS\n\n"
        "/start - Start bot\n"
        "/reset - Reset conversation\n"
        "/clear - Clear memory\n"
        "/help - Help\n"
        "/about - About UBED\n"
        "/ping - Check bot status\n"
        "/model - Current AI model\n"
        "/joke - Mechanic joke\n"
        "/roast - Get roasted\n\n"
        "Group mein mujhe @mention karo, reply karo ya UBED naam lo."
    )


async def about_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "Main UBED hoon! 🔧\n"
        "Desi mechanic, part-time philosopher aur full-time problem creator."
    )


async def ping_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text("UBED online hai! Engine running. 🔥")


async def model_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        f"Current AI model: {GROQ_MODEL}"
    )


async def joke_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    jokes = [
        "Mechanic ka heartbreak bhi alag hota hai... engine start hota hai, relationship nahi. 😂",
        "Teri planning dekh ke lagta hai clutch plate bhi resign kar de.",
        "Engine mein knocking ho toh mechanic bulao. Tere dimaag mein ho toh kya karein? 😂",
        "Zindagi ka gearbox neutral mein hai aur tu accelerator daba raha hai."
    ]

    await update.effective_message.reply_text(random.choice(jokes))


async def roast_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_text = " ".join(context.args).strip()

    if not user_text:
        user_text = "Roast me in a funny and friendly way."

    user_id = get_user_id(update)
    answer = await ask_ubed(user_id, user_text)

    await send_long_message(update.effective_message, answer)


# ---------------- GROUP MESSAGE FILTER ----------------

def should_reply(update: Update):
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if not message or not message.text or not user:
        return False

    # Private chat: always reply
    if chat.type == "private":
        return True

    text = message.text.lower()

    # User mentions UBED by name
    if "ubed" in text:
        return True

    # Reply to UBED
    if message.reply_to_message:
        replied_user = message.reply_to_message.from_user

        if replied_user and replied_user.username:
            if replied_user.username.lower() == bot_username.lower():
                return True

    # Telegram @username mention
    if bot_username:
        if f"@{bot_username.lower()}" in text:
            return True

    # Check Telegram mention entities
    entities = (
        (message.entities or []) +
        (message.caption_entities or [])
    )

    for entity in entities:
        if entity.type == "mention":
            mention = message.text[
                entity.offset:entity.offset + entity.length
            ].lower()

            if mention == f"@{bot_username.lower()}":
                return True

    return False


# ---------------- NORMAL MESSAGES ----------------

async def handle_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    message = update.effective_message

    if not should_reply(update):
        return

    user_id = get_user_id(update)

    if not user_id:
        return

    user_text = message.text.strip()

    if bot_username:
        user_text = user_text.replace(
            f"@{bot_username}", ""
        ).strip()

    if not user_text:
        user_text = "Hello UBED"

    answer = await ask_ubed(user_id, user_text)

    await send_long_message(message, answer)


# ---------------- STARTUP ----------------

@app.on_event("startup")
async def startup_event():
    global telegram_app
    global groq_client
    global bot_username

    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN missing")

    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY missing")

    if not WEBHOOK_URL:
        raise RuntimeError("WEBHOOK_URL missing")

    if not WEBHOOK_SECRET:
        raise RuntimeError("WEBHOOK_SECRET missing")

    groq_client = Groq(api_key=GROQ_API_KEY)

    telegram_app = (
        Application.builder()
        .token(TELEGRAM_BOT_TOKEN)
        .build()
    )

    telegram_app.add_handler(CommandHandler("start", start_command))
    telegram_app.add_handler(CommandHandler("reset", reset_command))
    telegram_app.add_handler(CommandHandler("clear", reset_command))
    telegram_app.add_handler(CommandHandler("help", help_command))
    telegram_app.add_handler(CommandHandler("about", about_command))
    telegram_app.add_handler(CommandHandler("ping", ping_command))
    telegram_app.add_handler(CommandHandler("model", model_command))
    telegram_app.add_handler(CommandHandler("joke", joke_command))
    telegram_app.add_handler(CommandHandler("roast", roast_command))

    telegram_app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            handle_message
        )
    )

    await telegram_app.initialize()
    await telegram_app.start()

    bot_info = await telegram_app.bot.get_me()
    bot_username = bot_info.username or ""

    webhook_address = f"{WEBHOOK_URL}/telegram-webhook"

    await telegram_app.bot.set_webhook(
        url=webhook_address,
        secret_token=WEBHOOK_SECRET,
        allowed_updates=["message"],
    )

    logger.info("UBED started successfully")
    logger.info("Bot username: @%s", bot_username)
    logger.info("Webhook: %s", webhook_address)


# ---------------- WEBHOOK ----------------

@app.post("/telegram-webhook")
async def telegram_webhook(request: Request):
    if request.headers.get(
        "X-Telegram-Bot-Api-Secret-Token"
    ) != WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="Forbidden")

    data = await request.json()

    update = Update.de_json(
        data,
        telegram_app.bot
    )

    await telegram_app.process_update(update)

    return {"ok": True}


# ---------------- HEALTH CHECK ----------------

@app.get("/")
async def health():
    return {
        "status": "online",
        "bot": "UBED",
        "model": GROQ_MODEL
    }


# ---------------- SHUTDOWN ----------------

@app.on_event("shutdown")
async def shutdown_event():
    global telegram_app

    if telegram_app:
        await telegram_app.bot.delete_webhook()
        await telegram_app.stop()
        await telegram_app.shutdown()

    logger.info("UBED stopped")


# ---------------- RUN SERVER ----------------

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=PORT
    )

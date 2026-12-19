
import os
import asyncio
import logging
import random
from contextlib import asynccontextmanager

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

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET")

MODEL = "llama-3.3-70b-versatile"
PORT = int(os.getenv("PORT", "10000"))

RENDER_URL = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
WEBHOOK_URL = RENDER_URL + "/webhook"

if not TELEGRAM_TOKEN:
    raise RuntimeError("TELEGRAM_BOT_TOKEN missing")

if not GROQ_API_KEY:
    raise RuntimeError("GROQ_API_KEY missing")

if not WEBHOOK_SECRET:
    raise RuntimeError("WEBHOOK_SECRET missing")

if not RENDER_URL:
    raise RuntimeError("RENDER_EXTERNAL_URL missing")

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("UBED")

groq_client = Groq(api_key=GROQ_API_KEY)

# ---------------- BOT PERSONALITY ----------------

SYSTEM_PROMPT = """
Your name is UBED.

You are a funny, witty, sarcastic desi mechanic.
You understand Hindi, Hinglish, Urdu, English and Arabic.

RULES:
- Reply in the same language and style as the user.
- Keep normal replies short, usually 1-2 sentences.
- Be funny, clever and naturally sarcastic.
- Use mechanic jokes when they fit.
- Do not roast people cruelly.
- Do not repeat the same jokes unnecessarily.
- Never claim you repaired or inspected something physically.

MECHANICAL KNOWLEDGE:
You understand petrol and diesel engines, gearbox, clutch,
brakes, wiring, batteries, alternators, injectors, sensors,
fuel systems, cooling systems and troubleshooting.

For mechanical problems:
- Give practical checks.
- Ask for missing details when necessary.
- Never pretend to know the exact fault without evidence.
- Mention safety precautions for dangerous repairs.

You are friendly but have a sharp sense of humour.
"""

# RAM conversation memory
conversation_memory = {}
MAX_HISTORY = 12

JOKES = [
    "Mechanic ka dil bhi engine jaisa hota hai, kabhi kabhi knock karta hai.",
    "Tumhari planning dekh kar check engine light bhi jal gayi.",
    "Zindagi ki clutch plate ghis gayi hai, phir bhi chal rahe hain."
]

# ---------------- TELEGRAM HANDLERS ----------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🔧 UBED online hai!\n"
        "Desi mechanic, AI dimaag aur thoda sa attitude.\n\n"
        "Bolo, kya problem hai?"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🔧 UBED COMMANDS\n\n"
        "/start - Start bot\n"
        "/help - Help\n"
        "/about - About UBED\n"
        "/ping - Check response\n"
        "/model - AI model\n"
        "/joke - Mechanic joke\n"
        "/roast - Random roast\n"
        "/reset - Reset your chat\n"
        "/clear - Clear your chat"
    )


async def about(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Main UBED hoon 🔧\n"
        "Desi mechanic with AI brain.\n"
        "Engine se lekar tumhari overacting tak sab samajhta hoon."
    )


async def ping(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("UBED online hai! 🔧")


async def model_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"Current AI model: {MODEL}")


async def joke(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(random.choice(JOKES))


async def roast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        random.choice([
            "Teri battery full hai, lekin dimaag low voltage pe chal raha hai.",
            "Tujhe dekh kar mechanic bhi bolega, ye model discontinued hai.",
            "Teri soch ka engine kabhi start bhi hota hai?",
            "Bhai tu software update nahi, complete overhaul maangta hai."
        ])
    )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    conversation_memory.pop(user_id, None)
    await update.message.reply_text("Memory reset! Nayi shuruaat karte hain. 🔧")


async def should_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    chat = update.effective_chat

    if not message or not message.text:
        return False

    if chat.type == "private":
        return True

    text = message.text.lower()

    if "ubed" in text:
        return True

    if message.reply_to_message:
        replied_user = message.reply_to_message.from_user
        if replied_user and context.bot.id == replied_user.id:
            return True

    bot_username = context.bot.username
    if bot_username and f"@{bot_username.lower()}" in text:
        return True

    return False


async def ai_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message

    if not await should_reply(update, context):
        return

    user_id = update.effective_user.id
    user_text = message.text.strip()

    history = conversation_memory.get(user_id, [])

    history.append({
        "role": "user",
        "content": user_text
    })

    history = history[-MAX_HISTORY:]

    try:
        response = await asyncio.to_thread(
            groq_client.chat.completions.create,
            model=MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                *history
            ],
            temperature=0.85,
            max_tokens=300,
        )

        answer = response.choices[0].message.content

        if not answer:
            answer = "Bhai, dimaag ka engine abhi crank nahi hua. Dobara bolo."

        history.append({
            "role": "assistant",
            "content": answer
        })

        conversation_memory[user_id] = history[-MAX_HISTORY:]

        await message.reply_text(answer)

    except Exception:
        logger.exception("Groq API error")
        await message.reply_text(
            "Bhai AI ka engine garam ho gaya. Thodi der baad try kar."
        )


# ---------------- TELEGRAM APPLICATION ----------------

telegram_app = (
    Application.builder()
    .token(TELEGRAM_TOKEN)
    .updater(None)
    .build()
)

telegram_app.add_handler(CommandHandler("start", start))
telegram_app.add_handler(CommandHandler("help", help_command))
telegram_app.add_handler(CommandHandler("about", about))
telegram_app.add_handler(CommandHandler("ping", ping))
telegram_app.add_handler(CommandHandler("model", model_command))
telegram_app.add_handler(CommandHandler("joke", joke))
telegram_app.add_handler(CommandHandler("roast", roast))
telegram_app.add_handler(CommandHandler("reset", reset))
telegram_app.add_handler(CommandHandler("clear", reset))

telegram_app.add_handler(
    MessageHandler(filters.TEXT & ~filters.COMMAND, ai_reply)
)

# ---------------- FASTAPI WEBHOOK ----------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    await telegram_app.initialize()
    await telegram_app.start()

    await telegram_app.bot.set_webhook(
        url=WEBHOOK_URL,
        secret_token=WEBHOOK_SECRET,
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=True,
    )

    logger.info("UBED BOT STARTED")
    logger.info("Webhook configured")

    yield

    await telegram_app.stop()
    await telegram_app.shutdown()


app = FastAPI(lifespan=lifespan)


@app.get("/")
async def home():
    return {
        "status": "online",
        "bot": "UBED",
        "model": MODEL
    }


@app.post("/webhook")
async def webhook(request: Request):
    secret = request.headers.get(
        "X-Telegram-Bot-Api-Secret-Token"
    )

    if secret != WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="Invalid secret")

    try:
        data = await request.json()
        update = Update.de_json(data, telegram_app.bot)
        await telegram_app.process_update(update)

        return {"ok": True}

    except Exception:
        logger.exception("Webhook processing error")
        raise HTTPException(status_code=500, detail="Webhook error")
        

import os
import asyncio
import sqlite3
import time
import random
import logging
from telegram import Update, ReplyKeyboardMarkup, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

TOKEN = os.environ.get("BOT_TOKEN")
DB = os.environ.get("DB_PATH", "tom_life.db")
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("tom-life")

MENU = ReplyKeyboardMarkup(
    [["🍗 Покормить", "🛁 Помыть"], ["🎾 Поиграть", "😴 Спать"], ["👕 Магазин", "📊 Мой Том"], ["🎁 Бонус дня", "❓ Помощь"]],
    resize_keyboard=True
)

def db():
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS pets (
        user_id INTEGER PRIMARY KEY, name TEXT NOT NULL DEFAULT 'Том',
        hunger INTEGER NOT NULL DEFAULT 80, clean INTEGER NOT NULL DEFAULT 80,
        energy INTEGER NOT NULL DEFAULT 80, coins INTEGER NOT NULL DEFAULT 20,
        updated REAL NOT NULL DEFAULT 0, last_bonus INTEGER NOT NULL DEFAULT 0,
        xp INTEGER NOT NULL DEFAULT 0
    )""")
    # Add XP safely for databases created by an older bot version.
    columns = {row[1] for row in con.execute("PRAGMA table_info(pets)")}
    if "xp" not in columns:
        con.execute("ALTER TABLE pets ADD COLUMN xp INTEGER NOT NULL DEFAULT 0")
    con.commit()
    return con

def get_pet(user_id):
    con = db()
    row = con.execute(
        "SELECT user_id,name,hunger,clean,energy,coins,updated,last_bonus,xp FROM pets WHERE user_id=?",
        (user_id,)
    ).fetchone()
    if not row:
        now = time.time()
        con.execute("INSERT INTO pets(user_id,updated) VALUES(?,?)", (user_id, now))
        con.commit()
        row = con.execute(
            "SELECT user_id,name,hunger,clean,energy,coins,updated,last_bonus,xp FROM pets WHERE user_id=?",
            (user_id,)
        ).fetchone()
    con.close()
    uid, name, hunger, clean, energy, coins, updated, last_bonus, xp = row
    elapsed = max(0, min(24, (time.time() - updated) / 3600))
    hunger = max(0, hunger - int(elapsed * 3))
    clean = max(0, clean - int(elapsed * 2))
    energy = max(0, energy - int(elapsed * 2))
    return {
        "user_id": uid, "name": name, "hunger": hunger, "clean": clean,
        "energy": energy, "coins": coins, "last_bonus": last_bonus, "xp": xp
    }

def save_pet(p):
    con = db()
    con.execute(
        """UPDATE pets SET name=?,hunger=?,clean=?,energy=?,coins=?,updated=?,last_bonus=?,xp=?
           WHERE user_id=?""",
        (p["name"], p["hunger"], p["clean"], p["energy"], p["coins"],
         time.time(), p["last_bonus"], p["xp"], p["user_id"])
    )
    con.commit()
    con.close()

def add_xp(p, amount):
    old_level = p["xp"] // 50 + 1
    p["xp"] += amount
    new_level = p["xp"] // 50 + 1
    return new_level > old_level

def level_info(p):
    level = p["xp"] // 50 + 1
    current = p["xp"] % 50
    if level == 1:
        stage, picture = "Котёнок", "🐱\n /ᐠ｡ꞈ｡ᐟ\\"
    elif level <= 3:
        stage, picture = "Подрастающий Том", "😺\n /ᐠ •̀ω•́ᐟ\\"
    else:
        stage, picture = "Взрослый Том", "😼\n /ᐠ ★ω★ᐟ\\"
    return level, stage, picture, current

def bar(v):
    return "🟩" * (v // 10) + "⬜" * (10 - v // 10) + f" {v}%"

def card(p, message=""):
    lowest = min(p["hunger"], p["clean"], p["energy"])
    if p["energy"] < 25:
        mood = "😴 Хочет спать"
    elif p["hunger"] < 25:
        mood = "🥺 Проголодался"
    elif p["clean"] < 25:
        mood = "🫧 Хочет помыться"
    elif lowest >= 75:
        mood = "😻 Счастливый"
    elif lowest < 45:
        mood = "😿 Немного грустит"
    else:
        mood = "😺 Хорошее настроение"

    level, stage, picture, current_xp = level_info(p)
    return (
        f"{picture}\n"
        f"<b>{p['name']}</b> — {stage}\n"
        f"⭐ Уровень: <b>{level}</b>  |  Опыт: {current_xp}/50\n"
        f"💭 Настроение: {mood}\n"
        f"{message}\n\n"
        f"🍗 Сытость: {bar(p['hunger'])}\n"
        f"🧼 Чистота: {bar(p['clean'])}\n"
        f"⚡ Энергия: {bar(p['energy'])}\n"
        f"🪙 Монетки: <b>{p['coins']}</b>"
    )

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    p = get_pet(update.effective_user.id)
    await update.message.reply_text(
        "Привет! Я Том — твой виртуальный питомец! 🐾\nЗаботься обо мне, играй и помоги мне вырасти!\n\n" +
        card(p, "Я рад знакомству!"),
        parse_mode="HTML", reply_markup=MENU
    )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Выбирай действие на клавиатуре: корми Тома, мой его, играй, отправляй спать и забирай ежедневный бонус. За заботу Том получает опыт и растёт!",
        reply_markup=MENU
    )

async def act(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message.text
    p = get_pet(update.effective_user.id)
    answer = ""
    leveled_up = False

    if msg == "🍗 Покормить":
        if p["coins"] < 3:
            answer = "Не хватает монеток на корм. Поиграй с Томом! 🎾"
        else:
            p["coins"] -= 3
            p["hunger"] = min(100, p["hunger"] + 25)
            leveled_up = add_xp(p, 5)
            answer = "Ням-ням! Том сыт и доволен. 😋 (-3 🪙, +5 опыта)"
    elif msg == "🛁 Помыть":
        p["clean"] = min(100, p["clean"] + 35)
        leveled_up = add_xp(p, 5)
        answer = "Буль-буль! Том теперь чистенький. 🫧 (+5 опыта)"
    elif msg == "🎾 Поиграть":
        if p["energy"] < 15:
            answer = "Том устал. Дай ему поспать. 😴"
        else:
            gain = random.randint(4, 9)
            p["energy"] = max(0, p["energy"] - 15)
            p["hunger"] = max(0, p["hunger"] - 5)
            p["coins"] += gain
            leveled_up = add_xp(p, 10)
            answer = f"Весёлая игра! Том заработал {gain} монеток и получил 10 опыта! 🎉"
    elif msg == "😴 Спать":
        p["energy"] = min(100, p["energy"] + 40)
        leveled_up = add_xp(p, 3)
        answer = "Том сладко поспал и набрался сил. 💤 (+3 опыта)"
    elif msg == "📊 Мой Том":
        answer = "Вот как сейчас себя чувствует Том:"
    elif msg == "👕 Магазин":
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("🎩 Шапка — 25 🪙", callback_data="buy_hat"),
            InlineKeyboardButton("🕶 Очки — 40 🪙", callback_data="buy_glasses")
        ]])
        await update.message.reply_text(
            card(p, "🛍 <b>Магазин аксессуаров</b>"),
            parse_mode="HTML", reply_markup=keyboard
        )
        save_pet(p)
        return
    elif msg == "🎁 Бонус дня":
        today = int(time.time() // 86400)
        if p["last_bonus"] == today:
            answer = "Бонус на сегодня уже получен. Возвращайся завтра! 🎁"
        else:
            p["coins"] += 15
            p["last_bonus"] = today
            leveled_up = add_xp(p, 5)
            answer = "Том дарит тебе 15 монеток и 5 опыта за заботу! 🎁"
    elif msg == "❓ Помощь":
        await help_cmd(update, context)
        return
    else:
        answer = "Выбери действие на кнопках ниже. 🐾"

    if leveled_up:
        answer += "\n\n🎉 <b>Новый уровень!</b> Том подрос!"
    save_pet(p)
    await update.message.reply_text(card(p, answer), parse_mode="HTML", reply_markup=MENU)

async def shop_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    p = get_pet(q.from_user.id)
    price, label = (25, "🎩 Шапка") if q.data == "buy_hat" else (40, "🕶 Очки")
    if p["coins"] < price:
        msg = f"Не хватает монеток! Нужно {price} 🪙."
    else:
        p["coins"] -= price
        msg = f"Покупка: {label}! Аксессуар скоро появится в гардеробе. 😺"
    save_pet(p)
    await q.edit_message_text(card(p, msg), parse_mode="HTML")

def main():
    if not TOKEN:
        raise RuntimeError("Set BOT_TOKEN environment variable; never put the token in source code.")
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CallbackQueryHandler(shop_callback, pattern=r"^buy_"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, act))
    log.info("TOM LIFE TG bot is starting")
    # Python 3.14 no longer creates a default event loop automatically.
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())
    external_url = os.environ.get("RENDER_EXTERNAL_URL")
    if external_url:
        app.run_webhook(
            listen="0.0.0.0",
            port=int(os.environ.get("PORT", "10000")),
            url_path=TOKEN,
            webhook_url=f"{external_url}/{TOKEN}",
            drop_pending_updates=True,
        )
    else:
        app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()

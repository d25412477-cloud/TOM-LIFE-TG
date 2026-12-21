import os
import asyncio
import sqlite3
import time
import random
import logging
from PIL import Image, ImageDraw
from telegram import Update, ReplyKeyboardMarkup, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

TOKEN = os.environ.get("BOT_TOKEN")
DB = os.environ.get("DB_PATH", "tom_life.db")
PET_IMAGE = "tom_pet.png"

def create_tom_image(mood="happy"):
    im = Image.new("RGB", (640, 640), (25, 32, 72))
    d = ImageDraw.Draw(im)
    # soft blue-purple background glow
    for r in range(290, 0, -1):
        c = int(30 + 35 * (1 - r / 290))
        d.ellipse((320-r, 290-r, 320+r, 290+r), fill=(c, c, min(120, c+45)))
    # shadow, tail and body
    d.ellipse((125, 545, 520, 610), fill=(18, 20, 45))
    d.arc((390, 365, 570, 565), 180, 500, fill=(100, 100, 125), width=65)
    d.ellipse((170, 300, 470, 580), fill=(115, 115, 140), outline=(225, 220, 230), width=6)
    d.ellipse((235, 365, 410, 555), fill=(235, 228, 225))
    # ears and head
    d.polygon([(170,180),(150,25),(285,125)], fill=(105,105,130), outline=(235,230,235))
    d.polygon([(470,180),(500,25),(365,125)], fill=(105,105,130), outline=(235,230,235))
    d.polygon([(185,145),(174,60),(258,130)], fill=(235,125,145))
    d.polygon([(455,145),(480,60),(392,130)], fill=(235,125,145))
    d.ellipse((120,95,520,440), fill=(125,125,150), outline=(240,235,240), width=6)
    d.ellipse((150,275,490,420), fill=(220,215,215))
    # big green eyes
    for x in (205,345):
        d.ellipse((x,205,x+90,315), fill=(250,250,245), outline=(60,55,70), width=4)
        d.ellipse((x+22,225,x+76,300), fill=(35,180,75))
        d.ellipse((x+39,238,x+64,285), fill=(10,15,25))
        d.ellipse((x+44,238,x+57,252), fill="white")
    # muzzle, nose, smile and whiskers
    d.ellipse((250,300,390,385), fill=(242,232,228))
    d.polygon([(300,320),(340,320),(320,346)], fill=(235,110,135))
    d.arc((270,325,370,405), 5, 175, fill=(65,35,45), width=7)
    for yy in (330,355):
        d.line((245,yy,145,yy-12), fill=(248,245,245), width=4)
        d.line((395,yy,495,yy-12), fill=(248,245,245), width=4)
    # waving paw
    d.ellipse((90,340,220,455), fill=(125,125,150), outline=(240,235,240), width=5)
    for x,y in ((125,380),(155,365),(185,385)):
        d.ellipse((x-13,y-14,x+13,y+14), fill=(235,145,160))
    d.ellipse((135,400,180,435), fill=(235,145,160))
    d.ellipse((420,390,525,485), fill=(125,125,150), outline=(240,235,240), width=5)
    # feet
    d.ellipse((155,525,300,610), fill=(210,205,210), outline=(245,240,240), width=4)
    d.ellipse((340,525,485,610), fill=(210,205,210), outline=(245,240,240), width=4)
    # Draw a clear expression for the pet's current mood.
    face = ImageDraw.Draw(im)
    if mood == "sleepy":
        for x in (205, 345):
            face.rectangle((x+5, 205, x+85, 265), fill=(125, 125, 150))
            face.arc((x+8, 220, x+82, 285), 190, 350, fill=(35, 30, 45), width=9)
        face.ellipse((300, 350, 340, 390), fill=(65, 35, 45))
    elif mood == "sad":
        face.arc((195, 185, 290, 245), 200, 330, fill=(55, 40, 55), width=9)
        face.arc((350, 185, 445, 245), 210, 340, fill=(55, 40, 55), width=9)
        face.arc((270, 350, 370, 415), 195, 345, fill=(65, 35, 45), width=8)
    elif mood == "playful":
        face.ellipse((265, 350, 375, 420), fill=(105, 35, 55))
        face.ellipse((292, 385, 350, 415), fill=(240, 105, 125))
    else:
        face.arc((270, 335, 370, 405), 5, 175, fill=(65, 35, 45), width=9)
    im.save(PET_IMAGE, "PNG")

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
        stage = "Котёнок"
    elif level <= 3:
        stage = "Подрастающий Том"
    else:
        stage = "Взрослый Том"
    return level, stage, current

def bar(v):
    return "🟩" * (v // 10) + "⬜" * (10 - v // 10) + f" {v}%"

def pet_mood(p):
    if p["energy"] < 25:
        return "sleepy"
    if p["hunger"] < 25 or p["clean"] < 25:
        return "sad"
    return "happy"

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

    level, stage, current_xp = level_info(p)
    return (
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
    create_tom_image(pet_mood(p))
    await update.message.reply_photo(photo=open(PET_IMAGE, "rb"), caption="Привет! Я Том — твой виртуальный питомец! 🐾\nЗаботься обо мне, играй и помоги мне вырасти!\n\n" + card(p, "Я рад знакомству!"), parse_mode="HTML", reply_markup=MENU)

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
        create_tom_image(pet_mood(p))
        await update.message.reply_photo(photo=open(PET_IMAGE, "rb"), caption=card(p, "🛍 <b>Магазин аксессуаров</b>"), parse_mode="HTML", reply_markup=keyboard)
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
    create_tom_image("playful" if msg == "🎾 Поиграть" else pet_mood(p))
    await update.message.reply_photo(photo=open(PET_IMAGE, "rb"), caption=card(p, answer), parse_mode="HTML", reply_markup=MENU)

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
    await q.edit_message_caption(caption=card(p, msg), parse_mode="HTML")

def main():
    if not TOKEN:
        raise RuntimeError("Set BOT_TOKEN environment variable; never put the token in source code.")
    create_tom_image()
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

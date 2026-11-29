import asyncio
import sqlite3
import os
import datetime
from aiogram import Bot, Dispatcher, F, Router
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.exceptions import TelegramBadRequest

# --- НАСТРОЙКИ ---
BOT_TOKEN = "8291513400:AAFoZhdkQ14YMoz73EnvL5b8sazyK71IpSU" 
OWNER_ID = 6996438891

# Используем /tmp, если не задан Volume. Это защитит от потери при обновлениях.
DB_PATH = os.getenv("RAILWAY_VOLUME_MOUNT_PATH", "/tmp")
DB_FILE = os.path.join(DB_PATH, "support_bot.db")

PHOTO_URL = "https://i.ibb.co/YTdF8pmS/23b6ce35e990dcdd1dc5f11f2cada1df.jpg"

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())
router = Router()
dp.include_router(router)

# --- БАЗА ДАННЫХ ---
conn = sqlite3.connect(DB_FILE, check_same_thread=False)
cur = conn.cursor()
cur.execute("""CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, username TEXT)""")
cur.execute("""CREATE TABLE IF NOT EXISTS admins (user_id INTEGER PRIMARY KEY)""")
cur.execute("""CREATE TABLE IF NOT EXISTS trusted_users (user_id INTEGER PRIMARY KEY)""")
cur.execute("""CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    username TEXT,
    text TEXT,
    status TEXT,
    admin_id INTEGER,
    answer TEXT,
    admin_msg_id INTEGER
)""")
cur.execute("""CREATE TABLE IF NOT EXISTS admin_activity (user_id INTEGER PRIMARY KEY, last_seen TEXT)""")
cur.execute("""CREATE TABLE IF NOT EXISTS accepted_stats (admin_id INTEGER PRIMARY KEY, count INTEGER DEFAULT 0)""")
conn.commit()

msg_storage = {}

class Form(StatesGroup):
    waiting_ticket = State()
    waiting_answer = State()

# --- ПРОВЕРКИ ПРАВ ---
def is_privileged(user_id: int) -> bool:
    if user_id == OWNER_ID: return True
    cur.execute("SELECT 1 FROM trusted_users WHERE user_id=?", (user_id,))
    return bool(cur.fetchone())

def is_admin(user_id: int) -> bool:
    if is_privileged(user_id): return True
    cur.execute("SELECT 1 FROM admins WHERE user_id=?", (user_id,))
    return bool(cur.fetchone())

async def update_admin_activity(user_id: int):
    if is_admin(user_id):
        now = datetime.datetime.now().isoformat()
        cur.execute("INSERT OR REPLACE INTO admin_activity (user_id, last_seen) VALUES (?, ?)", (user_id, now))
        conn.commit()

async def get_target_id(text_input: str):
    if text_input.isdigit(): return int(text_input)
    uname = text_input.lstrip("@")
    cur.execute("SELECT user_id FROM users WHERE lower(username)=lower(?)", (uname,))
    row = cur.fetchone()
    return row[0] if row else None

def get_status(last_seen_str):
    if not last_seen_str: return "⚪ Нет данных"
    diff = (datetime.datetime.now() - datetime.datetime.fromisoformat(last_seen_str)).total_seconds() / 60
    return "🟢 Онлайн" if diff <= 15 else f"🔴 Был(а) {int(diff)} мин. назад"

# --- КЛАВИАТУРЫ ---
def main_menu_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Связаться с тех.поддержкой", callback_data="contact_support")]
    ])

def back_kb(target="main"):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="← Назад", callback_data=f"back_{target}")]
    ])

def ticket_kb(ticket_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Ответить", callback_data=f"reply_{ticket_id}")]
    ])

def reply_kb(ticket_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Отправить", callback_data=f"send_reply_{ticket_id}")],
        [InlineKeyboardButton(text="← Назад", callback_data=f"back_main")]
    ])

# --- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ---
async def safe_edit(call: CallbackQuery, text: str, reply_markup=None):
    try:
        await call.message.edit_text(text, reply_markup=reply_markup)
    except Exception:
        try: await call.message.delete()
        except: pass
        msg = await call.message.answer(text, reply_markup=reply_markup)
        msg_storage[call.from_user.id] = msg.message_id

# --- ПОЛЬЗОВАТЕЛЬСКАЯ ЧАСТЬ ---
@router.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    cur.execute("INSERT OR REPLACE INTO users (user_id, username) VALUES (?, ?)", (uid, message.from_user.username or ""))
    conn.commit()
    await update_admin_activity(uid)

    text = 'Привет, это тех.поддержка "SWEETY NFT". Нажми "Связаться с тех.поддержкой", дабы отправить свой запрос.'
    msg = await message.answer_photo(photo=PHOTO_URL, caption=text, reply_markup=main_menu_kb())
    msg_storage[uid] = msg.message_id

@router.callback_query(F.data == "back_main")
async def back_main(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await update_admin_activity(call.from_user.id)
    text = 'Привет, это тех.поддержка "SWEETY NFT". Нажми "Связаться с тех.поддержкой", дабы отправить свой запрос.'
    try: await call.message.delete()
    except: pass
    
    msg = await call.message.answer_photo(photo=PHOTO_URL, caption=text, reply_markup=main_menu_kb())
    msg_storage[call.from_user.id] = msg.message_id

@router.callback_query(F.data == "contact_support")
async def contact_support(call: CallbackQuery, state: FSMContext):
    await update_admin_activity(call.from_user.id)
    await safe_edit(call, "Напишите вашу мысль и нажмите «Отправить»", reply_kb("new"))
    await state.set_state(Form.waiting_ticket)

@router.message(Form.waiting_ticket)
async def process_ticket(message: Message, state: FSMContext):
    uid = message.from_user.id
    ticket_text = message.text.strip()
    username = message.from_user.username or str(uid)
    
    try: await message.delete()
    except: pass

    cur.execute("INSERT INTO tickets (user_id, username, text, status) VALUES (?, ?, ?, 'new')", (uid, username, ticket_text))
    conn.commit()
    ticket_id = cur.lastrowid
    await state.clear()

    try: await bot.delete_message(message.chat.id, msg_storage.get(uid))
    except: pass

    msg = await message.answer(
        "✅ Отправлено тех.поддержке. Вашу заявку обработают и дадут ответ в течение 24 часов, ожидайте.",
        reply_markup=back_kb("main")
    )
    msg_storage[uid] = msg.message_id

    cur.execute("SELECT user_id FROM admins")
    recipients = {row[0] for row in cur.fetchall()}
    if OWNER_ID: recipients.add(OWNER_ID)
    
    for rid in recipients:
        try:
            sent = await bot.send_message(
                rid,
                f"⚔️ В техотдел поступила новая заявка: {ticket_text}",
                reply_markup=ticket_kb(ticket_id)
            )
            cur.execute("UPDATE tickets SET admin_msg_id=? WHERE id=?", (sent.message_id, ticket_id))
            conn.commit()
        except Exception: pass

# --- ОБРАБОТКА ЗАЯВОК АДМИНАМИ ---
@router.callback_query(F.data.startswith("reply_"))
async def start_reply(call: CallbackQuery, state: FSMContext):
    uid = call.from_user.id
    await update_admin_activity(uid)
    if not is_admin(uid):
        await call.answer("Нет прав.", show_alert=True)
        return

    ticket_id = int(call.data.split("_")[1])
    cur.execute("SELECT text, status FROM tickets WHERE id=?", (ticket_id,))
    row = cur.fetchone()
    
    if not row:
        await call.answer("Заявка не найдена.", show_alert=True)
        return
    if row[1] != 'new':
        await call.answer("Эта заявка уже обрабатывается или закрыта.", show_alert=True)
        return

    cur.execute("UPDATE tickets SET status='processing', admin_id=? WHERE id=?", (uid, ticket_id))
    conn.commit()

    text = (
        f"📑 Напиши ответ ниже и после нажмите «Отправить»...\n\n"
        f"Заявка: {row[0]}\n\n"
        f"Заявка на обработке агентом поддержки @{call.from_user.username or uid}"
    )
    
    await safe_edit(call, text, reply_kb(ticket_id))
    await state.update_data(ticket_id=ticket_id)
    await state.set_state(Form.waiting_answer)

@router.message(Form.waiting_answer)
async def process_answer(message: Message, state: FSMContext):
    uid = message.from_user.id
    answer_text = message.text.strip()
    user_data = await state.get_data()
    ticket_id = user_data.get("ticket_id")

    try: await message.delete()
    except: pass

    if not ticket_id:
        await state.clear()
        return

    cur.execute("SELECT user_id, text, admin_msg_id FROM tickets WHERE id=?", (ticket_id,))
    row = cur.fetchone()
    if not row:
        await state.clear()
        return
    user_id, original_text, admin_msg_id = row

    cur.execute("UPDATE tickets SET status='answered', answer=? WHERE id=?", (answer_text, ticket_id))
    cur.execute("INSERT INTO accepted_stats (admin_id, count) VALUES (?, 1) ON CONFLICT(admin_id) DO UPDATE SET count = count + 1", (uid,))
    conn.commit()
    await state.clear()

    final_text = (
        f"✨ Заявка обработана агентом поддержки @{message.from_user.username or uid}\n\n"
        f"Заявка: {original_text}\n"
        f"Ответ: {answer_text}"
    )
    
    try:
        if admin_msg_id:
            await bot.edit_message_text(chat_id=uid, message_id=admin_msg_id, text=final_text)
        else:
            raise Exception
    except Exception:
        await message.answer(final_text)

    cur.execute("SELECT user_id FROM admins")
    recipients = {r[0] for r in cur.fetchall()}
    if OWNER_ID: recipients.add(OWNER_ID)
    
    for rid in recipients:
        if rid != uid:
            try:
                await bot.send_message(rid, final_text)
            except Exception: pass

    try:
        await bot.send_message(
            user_id,
            f"👤 Ответ тех.поддержки: {answer_text}",
            reply_markup=back_kb("main")
        )
    except Exception: pass

# --- АДМИНСКИЕ КОМАНДЫ ---
@router.message(Command("sa"))
async def sa(message: Message):
    if message.chat.type != 'private': return
    uid = message.from_user.id
    cur.execute("SELECT count FROM accepted_stats WHERE admin_id=?", (uid,))
    row = cur.fetchone()
    count = row[0] if row else 0
    await message.answer(f"📊 **Ваша статистика:**\n\n✅ Вы обработали заявок: **{count}**", parse_mode="Markdown")

@router.message(Command("setsa"))
async def setsa(message: Message):
    uid = message.from_user.id
    if not is_privileged(uid):
        await message.answer("Команда доступна только владельцу или доверенным лицам.")
        return
    parts = message.text.split()
    if len(parts) != 2: return await message.answer("Формат: /setsa @username")
    target_id = await get_target_id(parts[1])
    if not target_id: return await message.answer("Пользователь не найден.")
    
    cur.execute("SELECT count FROM accepted_stats WHERE admin_id=?", (target_id,))
    count_row = cur.fetchone()
    count = count_row[0] if count_row else 0
    await message.answer(f"📊 **Статистика @{parts[1].lstrip('@')}:**\n\n✅ Принято заявок: **{count}**", parse_mode="Markdown")

@router.message(Command("setadmins"))
async def setadmins(message: Message):
    if message.from_user.id != OWNER_ID:
        return await message.answer("Команда доступна только владельцу.")
    parts = message.text.split()
    if len(parts) != 3 or parts[1] not in ("+", "-"): return await message.answer("Формат: /setadmins + @username")
    target_id = await get_target_id(parts[2])
    if not target_id: return await message.answer("Пользователь не найден.")
    
    uname = parts[2].lstrip('@')
    if parts[1] == "+":
        cur.execute("INSERT OR IGNORE INTO admins (user_id) VALUES (?)", (target_id,))
        conn.commit()
        await message.answer(f"📈 Вы назначили @{uname} агентом поддержки")
        try: await bot.send_message(target_id, "🗽 Вы назначены агентом поддержки")
        except: pass
    else:
        cur.execute("DELETE FROM admins WHERE user_id=?", (target_id,))
        conn.commit()
        await message.answer(f"💼 Вы сняли @{uname} с поста агента поддержки")
        try: await bot.send_message(target_id, "🗡️ Вы сняты с поста агента поддержки")
        except: pass

@router.message(Command("setdost"))
async def setdost(message: Message):
    if message.from_user.id != OWNER_ID:
        return await message.answer("Команда доступна только владельцу.")
    parts = message.text.split()
    if len(parts) != 3 or parts[1] not in ("+", "-"): return await message.answer("Формат: /setdost + @username")
    target_id = await get_target_id(parts[2])
    if not target_id: return await message.answer("Пользователь не найден.")
    
    uname = parts[2].lstrip('@')
    if parts[1] == "+":
        cur.execute("INSERT OR IGNORE INTO trusted_users (user_id) VALUES (?)", (target_id,))
        conn.commit()
        await message.answer(f"⛓️ Был выдан доступ @{uname}")
        try: await bot.send_message(target_id, "🔑 Вам был выдан доступ.")
        except: pass
    else:
        cur.execute("DELETE FROM trusted_users WHERE user_id=?", (target_id,))
        conn.commit()
        await message.answer(f"⛓️‍💥 Был забран доступ у @{uname}")
        try: await bot.send_message(target_id, "🔒 У вас забрали доступ.")
        except: pass

@router.message(Command("setmembers"))
async def setmembers(message: Message):
    if not is_admin(message.from_user.id):
        return await message.answer("Команда доступна только агентам поддержки.")
    
    cur.execute("""
        SELECT u.username, act.last_seen 
        FROM admins a JOIN users u ON a.user_id = u.user_id
        LEFT JOIN admin_activity act ON a.user_id = act.user_id
    """)
    rows = cur.fetchall()
    if not rows: return await message.answer("Список агентов пуст.")
    
    text = f"👥 **Всего агентов:** {len(rows)}\n\n"
    for name, seen in rows:
        text += f"• @{name} — {get_status(seen)}\n"
    await message.answer(text, parse_mode="Markdown")

@router.message(Command("ahelp"))
async def ahelp(message: Message):
    uid = message.from_user.id
    if not is_admin(uid): return await message.answer("Команда доступна только агентам поддержки.")

    if uid == OWNER_ID:
        text = (
            "👑 **Команды владельца:**\n\n"
            "🔹 `/setadmins + @username` — назначить агента.\n"
            "🔹 `/setadmins - @username` — снять агента.\n"
            "🔹 `/setdost + @username` — выдать полный доступ.\n"
            "🔹 `/setdost - @username` — забрать доступ.\n"
            "🔹 `/setnew Текст` — рассылка всем.\n"
            "🔹 `/setmembers` — список агентов.\n"
            "🔹 `/setsa @username` — статистика агента.\n"
            "🔹 `/sa` — ваша статистика."
        )
    elif is_privileged(uid):
        text = (
            "🔑 **Команды доверенного лица:**\n\n"
            "🔹 `/setadmins + @username` — назначить агента.\n"
            "🔹 `/setadmins - @username` — снять агента.\n"
            "🔹 `/setnew Текст` — рассылка всем.\n"
            "🔹 `/setmembers` — список агентов.\n"
            "🔹 `/setsa @username` — статистика агента.\n"
            "🔹 `/sa` — ваша статистика."
        )
    else:
        text = "👤 **Команды агента:**\n\n🔹 `/setmembers` — список агентов.\n🔹 `/sa` — ваша статистика."
    await message.answer(text, parse_mode="Markdown")

@router.message(Command("setnew"))
async def setnew(message: Message):
    if message.from_user.id != OWNER_ID and not is_privileged(message.from_user.id):
        return await message.answer("Команда доступна только владельцу или доверенным лицам.")
    
    text = message.text.replace("/setnew", "", 1).strip()
    if not text: return await message.answer("Формат: /setnew Текст рассылки")
    
    cur.execute("SELECT user_id FROM users")
    users = [r[0] for r in cur.fetchall()]
    status_msg = await message.answer(f"⏳ Начинаю рассылку для {len(users)} пользователей...")
    
    ok = 0
    for u in users:
        try:
            await bot.send_message(u, text)
            ok += 1
            await asyncio.sleep(0.05)
        except: pass
            
    await status_msg.edit_text(f"✅ Рассылка завершена. Успешно: {ok} из {len(users)}")

async def main():
    print("Бот техподдержки запущен...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

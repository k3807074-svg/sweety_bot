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

# ВАШИ ДАННЫЕ
BOT_TOKEN = "8989590381:AAGtF7ZOJcR_j93syd1SwbETj7mNEwIxCEk"
OWNER_ID = 6996438891

# Путь для базы данных
DB_PATH = os.getenv("RAILWAY_VOLUME_MOUNT_PATH", ".")
DB_FILE = os.path.join(DB_PATH, "sweety.db")

# ВАША КАРТИНКА
PHOTO_URL = "https://i.ibb.co/cX6dJ2JS/Screenshot-20261128-140431-com-android-chrome-Custom-Tab-Activity-edit-1459284823916605.jpg"

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())
router = Router()
dp.include_router(router)

# База данных
conn = sqlite3.connect(DB_FILE, check_same_thread=False)
cur = conn.cursor()
cur.execute("""CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, username TEXT)""")
cur.execute("""CREATE TABLE IF NOT EXISTS applications (user_id INTEGER PRIMARY KEY, username TEXT)""")
cur.execute("""CREATE TABLE IF NOT EXISTS admins (
    user_id INTEGER PRIMARY KEY,
    tag TEXT
)""")
cur.execute("""CREATE TABLE IF NOT EXISTS admin_activity (user_id INTEGER PRIMARY KEY, last_seen TEXT)""")
cur.execute("""CREATE TABLE IF NOT EXISTS trusted_users (user_id INTEGER PRIMARY KEY)""")
cur.execute("""CREATE TABLE IF NOT EXISTS accepted_stats (admin_id INTEGER PRIMARY KEY, count INTEGER DEFAULT 0)""")
conn.commit()

msg_storage = {}

class Form(StatesGroup):
    waiting_username = State()

def is_privileged(user_id: int) -> bool:
    if user_id == OWNER_ID:
        return True
    cur.execute("SELECT 1 FROM trusted_users WHERE user_id=?", (user_id,))
    return bool(cur.fetchone())

def is_admin(user_id: int) -> bool:
    if is_privileged(user_id):
        return True
    cur.execute("SELECT 1 FROM admins WHERE user_id=?", (user_id,))
    return bool(cur.fetchone())

async def update_admin_activity(user_id: int):
    cur.execute("SELECT 1 FROM admins WHERE user_id=?", (user_id,))
    if cur.fetchone():
        now = datetime.datetime.now().isoformat()
        cur.execute("INSERT OR REPLACE INTO admin_activity (user_id, last_seen) VALUES (?, ?)", (user_id, now))
        conn.commit()

async def get_target_id(text_input: str):
    """Ищет пользователя по @username или по числовому ID."""
    # Если ввели ID (только цифры)
    if text_input.isdigit():
        target_id = int(text_input)
        cur.execute("SELECT 1 FROM users WHERE user_id=?", (target_id,))
        if not cur.fetchone():
            # Пробуем получить инфу и добавить в базу
            try:
                chat = await bot.get_chat(target_id)
                cur.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)", (chat.id, chat.username or ""))
                conn.commit()
            except Exception:
                return None
        return target_id
        
    # Если ввели юзернейм
    uname_clean = text_input.lstrip("@")
    cur.execute("SELECT user_id FROM users WHERE lower(username)=lower(?)", (uname_clean,))
    row = cur.fetchone()
    if row:
        return row[0]
    try:
        chat = await bot.get_chat(f"@{uname_clean}")
        cur.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)", (chat.id, chat.username))
        conn.commit()
        return chat.id
    except TelegramBadRequest:
        return None

def main_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Подать заявку", callback_data="apply")],
        [InlineKeyboardButton(text="Информация", callback_data="info")]
    ])

def back_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="← Назад", callback_data="back_main")]
    ])

INFO_TEXT = (
    "Привет, наша тима называется SWEETY NFT. Мы одна из крупнейших тим СНГ. "
    "Здесь ты найдёшь себе друзей, с кем в будущем будешь зарабатывать рука об руку, и много знакомств. "
    "Скучно тебе не будет, это я тебе гарантирую. У нас ты сможешь легко заработать, будучи школьником, "
    "и научиться красиво разговаривать. Ведь у нас очень важно уметь контактировать с незнакомыми тебе людьми. "
    "Ждём тебя у нас, а пока что до встречи."
)

async def safe_edit(call: CallbackQuery, text: str, reply_markup=None):
    try:
        await call.message.edit_text(text, reply_markup=reply_markup)
    except Exception:
        try:
            await call.message.delete()
        except Exception:
            pass
        msg = await call.message.answer(text, reply_markup=reply_markup)
        msg_storage[call.from_user.id] = msg.message_id

async def show_main(call: CallbackQuery):
    caption = (
        'Привет, чтобы вступить в нашу тиму нажми "Подать заявку". '
        'Краткую информацию о нас можешь посмотреть, нажав на "Информация"'
    )
    try:
        await call.message.delete()
    except Exception:
        pass
        
    if PHOTO_URL:
        msg = await call.message.answer_photo(photo=PHOTO_URL, caption=caption, reply_markup=main_kb())
    else:
        msg = await call.message.answer(caption, reply_markup=main_kb())
    msg_storage[call.from_user.id] = msg.message_id

@router.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    cur.execute("INSERT OR REPLACE INTO users (user_id, username) VALUES (?, ?)",
                (uid, message.from_user.username or ""))
    conn.commit()
    await update_admin_activity(uid)

    caption = (
        'Привет, чтобы вступить в нашу тиму нажми "Подать заявку". '
        'Краткую информацию о нас можешь посмотреть, нажав на "Информация"'
    )
    if PHOTO_URL:
        msg = await message.answer_photo(photo=PHOTO_URL, caption=caption, reply_markup=main_kb())
    else:
        msg = await message.answer(caption, reply_markup=main_kb())
    msg_storage[uid] = msg.message_id

@router.callback_query(F.data == "back_main")
async def back_main(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await update_admin_activity(call.from_user.id)
    await show_main(call)

@router.callback_query(F.data == "info")
async def info(call: CallbackQuery):
    await update_admin_activity(call.from_user.id)
    await safe_edit(call, INFO_TEXT, back_kb())

@router.callback_query(F.data == "apply")
async def apply(call: CallbackQuery, state: FSMContext):
    uid = call.from_user.id
    await update_admin_activity(uid)
    cur.execute("SELECT 1 FROM applications WHERE user_id=?", (uid,))
    if cur.fetchone():
        await safe_edit(
            call, 
            "Вы уже подавали заявку. Пожалуйста, ожидайте ответа менеджера.", 
            back_kb()
        )
        return
    await safe_edit(call, "Напишите ваш юзернейм (пример: @hilon)", back_kb())
    await state.set_state(Form.waiting_username)

@router.message(Form.waiting_username)
async def process_username(message: Message, state: FSMContext):
    uid = message.from_user.id
    username = message.text.strip()
    try: await message.delete()
    except: pass

    if not username.startswith("@"):
        msg = await message.answer("Неверный формат", reply_markup=back_kb())
        msg_storage[uid] = msg.message_id
        return

    cur.execute("INSERT INTO applications (user_id, username) VALUES (?, ?)", (uid, username))
    conn.commit()
    await state.clear()

    try: await bot.delete_message(message.chat.id, msg_storage.get(uid))
    except: pass

    msg = await message.answer(
        "✅ Ваша заявка на вступление подана. В течение 24 часов с вами свяжется менеджер команды, ожидайте.",
        reply_markup=back_kb()
    )
    msg_storage[uid] = msg.message_id

    cur.execute("SELECT user_id FROM admins")
    recipients = {row[0] for row in cur.fetchall()}
    if OWNER_ID:
        recipients.add(OWNER_ID)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Принять", callback_data=f"accept_{uid}")]
    ])
    for rid in recipients:
        try:
            await bot.send_message(
                rid,
                f"🎀 Новая заявка на вступление. Пользователь {username} подал заявку на вступление. "
                f"Чтобы начать её обрабатывать, нажмите ниже «Принять»",
                reply_markup=kb
            )
        except Exception:
            pass

@router.callback_query(F.data.startswith("accept_"))
async def accept(call: CallbackQuery):
    uid = call.from_user.id
    await update_admin_activity(uid)
    if not is_admin(uid):
        await call.answer("Нет прав.", show_alert=True)
        return

    try:
        applicant_id = int(call.data.split("_")[1])
    except Exception:
        return

    cur.execute("SELECT username FROM applications WHERE user_id=?", (applicant_id,))
    row = cur.fetchone()
    applicant_username = row[0] if row else "—"
    admin_username = call.from_user.username or str(call.from_user.id)

    cur.execute("INSERT INTO accepted_stats (admin_id, count) VALUES (?, 1) ON CONFLICT(admin_id) DO UPDATE SET count = count + 1", (uid,))
    conn.commit()

    await safe_edit(
        call,
        f"Заявка пользователя {applicant_username} принята админом @{admin_username}"
    )

@router.message(Command("sa"))
async def sa(message: Message):
    if message.chat.type != 'private':
        return
        
    uid = message.from_user.id
    cur.execute("SELECT count FROM accepted_stats WHERE admin_id=?", (uid,))
    row = cur.fetchone()
    count = row[0] if row else 0
    
    cur.execute("SELECT tag FROM admins WHERE user_id=?", (uid,))
    tag_row = cur.fetchone()
    tag = tag_row[0] if tag_row else None

    tag_str = f" [{tag}]" if tag else ""

    await message.answer(
        f"📊 **Ваша статистика{tag_str}:**\n\n"
        f"✅ Вы приняли заявок: **{count}**",
        parse_mode="Markdown"
    )

@router.message(Command("setsa"))
async def setsa(message: Message):
    uid = message.from_user.id
    
    if not is_privileged(uid):
        await message.answer("Команда доступна только владельцу или доверенным лицам.")
        return

    parts = message.text.split()
    if len(parts) != 2:
        await message.answer("Формат: /setsa @username или /setsa ID")
        return

    target_id = await get_target_id(parts[1])
    if not target_id:
        await message.answer("Пользователь не найден в Telegram.")
        return

    cur.execute("SELECT username FROM users WHERE user_id=?", (target_id,))
    target_username_row = cur.fetchone()
    target_username = target_username_row[0] if target_username_row else str(target_id)

    cur.execute("SELECT count FROM accepted_stats WHERE admin_id=?", (target_id,))
    stats_row = cur.fetchone()
    count = stats_row[0] if stats_row else 0

    cur.execute("SELECT tag FROM admins WHERE user_id=?", (target_id,))
    tag_row = cur.fetchone()
    tag = tag_row[0] if tag_row else None

    tag_str = f" [{tag}]" if tag else ""

    await message.answer(
        f"📊 **Статистика @{target_username}{tag_str}:**\n\n"
        f"✅ Принято заявок: **{count}**",
        parse_mode="Markdown"
    )

@router.message(Command("setteg"))
async def setteg(message: Message):
    uid = message.from_user.id
    
    if not is_privileged(uid):
        await message.answer("Команда доступна только владельцу или доверенным лицам.")
        return

    parts = message.text.split(maxsplit=3)
    
    if len(parts) < 3:
        await message.answer("Формат: /setteg + @username Текст или /setteg - @username")
        return

    action = parts[1]
    if action not in ("+", "-"):
        await message.answer("Формат: /setteg + @username Текст или /setteg - @username")
        return

    if action == "-":
        if len(parts) != 3:
            await message.answer("Формат: /setteg - @username")
            return
        target_input = parts[2]
        tag_text = None
    else:
        if len(parts) != 4:
            await message.answer("Формат: /setteg + @username Текст")
            return
        target_input = parts[2]
        tag_text = parts[3]

    target_id = await get_target_id(target_input)
    if not target_id:
        await message.answer("Пользователь не найден в Telegram.")
        return

    cur.execute("SELECT tag FROM admins WHERE user_id=?", (target_id,))
    tag_row = cur.fetchone()
    if not tag_row:
        await message.answer("Этот пользователь не является админом.")
        return
    old_tag = tag_row[0]

    sender_username = message.from_user.username or "Владелец"
    
    display_name = target_input.lstrip("@") if not target_input.isdigit() else target_input

    if action == "+":
        cur.execute("UPDATE admins SET tag=? WHERE user_id=?", (tag_text, target_id))
        conn.commit()
        
        await message.answer(f"⚔️ Вы дали тег: *{tag_text}* пользователю: @{display_name}", parse_mode="Markdown")
        
        try:
            await bot.send_message(
                target_id, 
                f"⚔️ Вам присвоен тег: *{tag_text}* пользователем @{sender_username}",
                parse_mode="Markdown"
            )
        except Exception:
            pass
    else:
        if not old_tag:
            await message.answer("У этого админа нет тега, нечего удалять.")
            return
            
        cur.execute("UPDATE admins SET tag=NULL WHERE user_id=?", (target_id,))
        conn.commit()
        
        await message.answer(f"⚔️ Вы убрали тег: *{old_tag}* пользователю @{display_name}", parse_mode="Markdown")
        
        try:
            await bot.send_message(
                target_id, 
                f"⚔️ Вам был убран тег: *{old_tag}* пользователем @{sender_username}",
                parse_mode="Markdown"
            )
        except Exception:
            pass

@router.message(Command("setdost"))
async def setdost(message: Message):
    if message.from_user.id != OWNER_ID:
        await message.answer("Эта команда доступна только владельцу бота.")
        return

    parts = message.text.split()
    if len(parts) != 3 or parts[1] not in ("+", "-"):
        await message.answer("Формат: /setdost + @username или /setdost - @username")
        return

    action, target_input = parts[1], parts[2]

    target_id = await get_target_id(target_input)
    if not target_id:
        await message.answer("Пользователь не найден в Telegram.")
        return
        
    display_name = target_input.lstrip("@") if not target_input.isdigit() else target_input

    if action == "+":
        cur.execute("INSERT OR IGNORE INTO trusted_users (user_id) VALUES (?)", (target_id,))
        conn.commit()
        await message.answer(f"🏆 Вы дали доступ @{display_name}")
        try:
            await bot.send_message(target_id, "🔑 Вам выдан доступ к управлению ботом (команды админов и рассылки).")
        except Exception:
            pass
    else:
        cur.execute("DELETE FROM trusted_users WHERE user_id=?", (target_id,))
        conn.commit()
        await message.answer(f"❌ Вы забрали доступ у @{display_name}")
        try:
            await bot.send_message(target_id, "🔒 Ваш доступ к управлению ботом был отозван.")
        except Exception:
            pass

@router.message(Command("setadmins"))
async def setadmins(message: Message):
    if not is_privileged(message.from_user.id):
        await message.answer("Команда доступна только владельцу или доверенным лицам.")
        return

    parts = message.text.split()
    if len(parts) != 3 or parts[1] not in ("+", "-"):
        await message.answer("Формат: /setadmins + @username или /setadmins - @username")
        return

    action, target_input = parts[1], parts[2]

    target_id = await get_target_id(target_input)
    if not target_id:
        await message.answer("Пользователь не найден в Telegram.")
        return

    display_name = target_input.lstrip("@") if not target_input.isdigit() else target_input

    if action == "+":
        cur.execute("INSERT OR IGNORE INTO admins (user_id) VALUES (?)", (target_id,))
        conn.commit()
        await message.answer(f"Вы назначили на пост администратора @{display_name}")
        try:
            await bot.send_message(target_id, "🗽 Вы назначены админом бота")
        except Exception:
            pass
    else:
        cur.execute("DELETE FROM admins WHERE user_id=?", (target_id,))
        conn.commit()
        await message.answer(f"Вы сняли с поста администратора @{display_name}")
        try:
            await bot.send_message(target_id, "🎮 Вы сняты с поста админа бота. Спасибо за работу")
        except Exception:
            pass

@router.message(Command("setmembers"))
async def setmembers(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("Команда доступна только админам бота.")
        return

    cur.execute("""
        SELECT u.username, a.tag 
        FROM admins a
        JOIN users u ON a.user_id = u.user_id
    """)
    rows = cur.fetchall()
    
    if not rows:
        await message.answer("Список админов пуст.")
        return

    total_admins = len(rows)
    text = f"👥 **Всего админов:** {total_admins}\n\n"
    text += "📋 **Список админов:**\n"
    
    for admin_name, tag in rows:
        admin_display = f"@{admin_name}" if admin_name else "Без юзернейма"
        if tag:
            admin_display += f" [{tag}]"
        text += f"• {admin_display}\n"
        
    await message.answer(text, parse_mode="Markdown")

@router.message(Command("setadmonline"))
async def setadmonline(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("Команда доступна только админам бота.")
        return

    cur.execute("""SELECT u.username, a.last_seen, adm.tag
                   FROM admins adm 
                   JOIN users u ON adm.user_id = u.user_id 
                   LEFT JOIN admin_activity a ON adm.user_id = a.user_id""")
    rows = cur.fetchall()
    
    if not rows:
        await message.answer("Список админов пуст.")
        return

    now = datetime.datetime.now()
    text = "👑 **Список админов:**\n\n"
    
    for username, last_seen, tag in rows:
        name = f"@{username}" if username else "Без юзернейма"
        if tag:
            name += f" [{tag}]"
        
        if last_seen:
            last_seen_dt = datetime.datetime.fromisoformat(last_seen)
            diff = (now - last_seen_dt).total_seconds() / 60
            
            if diff <= 15:
                status = "🟢 Онлайн"
            else:
                status = f"🔴 Был(а) в сети {int(diff)} мин. назад"
        else:
            status = "⚪ Нет данных"
            
        text += f"{name} — {status}\n"
        
    await message.answer(text, parse_mode="Markdown")

@router.message(Command("ahelp"))
async def ahelp(message: Message):
    uid = message.from_user.id
    
    if not is_admin(uid):
        await message.answer("Команда доступна только админам бота.")
        return

    if uid == OWNER_ID:
        text = (
            "👑 **Команды владельца:**\n\n"
            "🔹 `/setdost + @username` — выдать доступ к управлению ботом.\n"
            "🔹 `/setdost - @username` — забрать доступ.\n"
            "🔹 `/setadmins + @username` — назначить админа.\n"
            "🔹 `/setadmins - @username` — снять админа.\n"
            "🔹 `/setteg + @username Текст` — установить тег админу.\n"
            "🔹 `/setteg - @username` — удалить тег.\n"
            "🔹 `/setnew Текст` — сделать рассылку всем пользователям.\n"
            "🔹 `/setmembers` — список всех админов.\n"
            "🔹 `/setadmonline` — онлайн-статус админов.\n"
            "🔹 `/setsa @username` — посмотреть статистику другого админа.\n"
            "🔹 `/sa` — ваша личная статистика.\n"
        )
    elif is_privileged(uid):
        text = (
            "🔑 **Команды доверенного лица:**\n\n"
            "🔹 `/setadmins + @username` — назначить админа.\n"
            "🔹 `/setadmins - @username` — снять админа.\n"
            "🔹 `/setteg + @username Текст` — установить тег админу.\n"
            "🔹 `/setteg - @username` — убрать тег.\n"
            "🔹 `/setnew Текст` — сделать рассылку всем пользователям.\n"
            "🔹 `/setmembers` — список всех админов.\n"
            "🔹 `/setadmonline` — онлайн-статус админов.\n"
            "🔹 `/setsa @username` — посмотреть статистику другого админа.\n"
            "🔹 `/sa` — ваша личная статистика.\n"
        )
    else:
        text = (
            "👤 **Команды администратора:**\n\n"
            "🔹 `/setmembers` — список всех админов.\n"
            "🔹 `/setadmonline` — онлайн-статус админов.\n"
            "🔹 `/sa` — ваша личная статистика.\n"
            "🔹 `/accept_N` — принять заявку (кнопка в уведомлении).\n"
        )
        
    await message.answer(text, parse_mode="Markdown")

@router.message(Command("setnew"))
async def setnew(message: Message):
    if not is_privileged(message.from_user.id):
        await message.answer("Команда доступна только владельцу или доверенным лицам.")
        return
    text = message.text.replace("/setnew", "", 1).strip()
    if not text:
        await message.answer("Формат: /setnew Текст рассылки")
        return

    cur.execute("SELECT user_id FROM users")
    users = [r[0] for r in cur.fetchall()]
    ok = 0
    errors = 0
    
    status_msg = await message.answer(f"⏳ Начинаю рассылку для {len(users)} пользователей...")

    for u in users:
        try:
            await bot.send_message(u, text)
            ok += 1
            await asyncio.sleep(0.05)
        except Exception as e:
            print(f"Ошибка при отправке пользователю {u}: {e}")
            errors += 1
            pass
            
    await status_msg.edit_text(f"✅ Рассылка завершена.\nУспешно: {ok}\nОшибок: {errors}")

async def main():
    print("Бот запущен...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

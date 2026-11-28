import asyncio
import sqlite3
import os
from aiogram import Bot, Dispatcher, F, Router
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

# Токен и ID берутся из настроек сервера Railway
BOT_TOKEN = os.getenv("BOT_TOKEN")
OWNER_ID = int(os.getenv("OWNER_ID", "0"))

# Путь для базы данных (на Railway это будет постоянный диск)
DB_PATH = os.getenv("RAILWAY_VOLUME_MOUNT_PATH", ".")
DB_FILE = os.path.join(DB_PATH, "sweety.db")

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
cur.execute("""CREATE TABLE IF NOT EXISTS admins (user_id INTEGER PRIMARY KEY)""")
conn.commit()

msg_storage = {}

class Form(StatesGroup):
    waiting_username = State()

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
    if call.message.photo:
        await safe_edit(call, "Главное меню", main_kb())
    else:
        await safe_edit(call, "Главное меню", main_kb())

@router.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    cur.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)",
                (uid, message.from_user.username or ""))
    conn.commit()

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
    await show_main(call)

@router.callback_query(F.data == "info")
async def info(call: CallbackQuery):
    await safe_edit(call, INFO_TEXT, back_kb())

@router.callback_query(F.data == "apply")
async def apply(call: CallbackQuery, state: FSMContext):
    uid = call.from_user.id
    cur.execute("SELECT 1 FROM applications WHERE user_id=?", (uid,))
    if cur.fetchone():
        await call.answer("Вы уже подали заявку.", show_alert=True)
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
    if uid != OWNER_ID:
        cur.execute("SELECT 1 FROM admins WHERE user_id=?", (uid,))
        if not cur.fetchone():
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

    await safe_edit(
        call,
        f"Заявка пользователя {applicant_username} принята админом @{admin_username}"
    )

@router.message(Command("setadmins"))
async def setadmins(message: Message):
    if message.from_user.id != OWNER_ID:
        await message.answer("Команда доступна только владельцу бота.")
        return

    parts = message.text.split()
    if len(parts) != 3 or parts[1] not in ("+", "-") or not parts[2].startswith("@"):
        await message.answer("Формат: /setadmins + @username или /setadmins - @username")
        return

    action, uname = parts[1], parts[2].lstrip("@")

    cur.execute("SELECT user_id FROM users WHERE lower(username)=lower(?)", (uname,))
    row = cur.fetchone()
    if not row:
        await message.answer("Пользователь не найден. Пусть он сначала запустит бота.")
        return
    target_id = row[0]

    if action == "+":
        cur.execute("INSERT OR IGNORE INTO admins (user_id) VALUES (?)", (target_id,))
        conn.commit()
        await message.answer(f"Вы назначили на пост администратора @{uname}")
        try:
            await bot.send_message(target_id, "🗽 Вы назначены админом бота")
        except Exception:
            pass
    else:
        cur.execute("DELETE FROM admins WHERE user_id=?", (target_id,))
        conn.commit()
        await message.answer(f"Вы сняли с поста администратора @{uname}")
        try:
            await bot.send_message(target_id, "🎮 Вы сняты с поста админа бота. Спасибо за работу")
        except Exception:
            pass

@router.message(Command("setnew"))
async def setnew(message: Message):
    if message.from_user.id != OWNER_ID:
        await message.answer("Команда доступна только владельцу бота.")
        return
    text = message.text.replace("/setnew", "", 1).strip()
    if not text:
        await message.answer("Формат: /setnew Текст рассылки")
        return

    cur.execute("SELECT user_id FROM users")
    users = [r[0] for r in cur.fetchall()]
    ok = 0
    for u in users:
        try:
            await bot.send_message(u, text)
            ok += 1
        except Exception:
            pass
    await message.answer(f"Рассылка отправлена: {ok} из {len(users)}")

async def main():
    print("Бот запущен...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

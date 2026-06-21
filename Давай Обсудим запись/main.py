import asyncio
import sqlite3
import re
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext

# ========== КОНФИГ ==========
BOT_TOKEN = "8961983756:AAFKtnV7zBcwrypooyQ9XZFJKXd3l75hp4w"  # Вставь сюда токен от @BotFather
ADMIN_ID = 794243621  # Твой Telegram ID (узнай через @userinfobot)

# ========== РАСПИСАНИЕ (ТВОИ ДАТЫ И ВРЕМЯ) ==========
SCHEDULE = {
    "2026-06-26": ["13:30", "14:30", "19:30"],
    "2026-06-27": ["13:30", "14:30", "18:30"]
}

SERVICE_NAME = "🧠 Психологическая консультация"
DURATION = 60  # 60 минут

# ========== БАЗА ДАННЫХ ==========
conn = sqlite3.connect('bookings.db', check_same_thread=False)
cursor = conn.cursor()

cursor.execute('''
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY,
    user_id INTEGER,
    username TEXT,
    name TEXT,
    phone TEXT,
    date TEXT,
    time TEXT,
    status TEXT DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
''')


# ========== FSM (состояния) ==========
class BookingStates(StatesGroup):
    choosing_date = State()
    choosing_time = State()
    entering_name = State()
    entering_phone = State()


# ========== ИНИЦИАЛИЗАЦИЯ ==========
bot = Bot(token=BOT_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)


# ========== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ==========
def get_available_times(date):
    """Возвращает свободное время на конкретную дату"""
    if date not in SCHEDULE:
        return []

    all_times = SCHEDULE[date]

    # Занятые слоты
    cursor.execute("SELECT time FROM bookings WHERE date=? AND status='active'", (date,))
    booked = [row[0] for row in cursor.fetchall()]

    return [t for t in all_times if t not in booked]


def get_available_dates():
    """Возвращает доступные даты (только те, где есть свободное время)"""
    dates = []
    for date in SCHEDULE.keys():
        if get_available_times(date):
            dates.append(date)
    return dates


def format_date(date_str):
    """Красивый формат даты"""
    date_obj = datetime.strptime(date_str, "%Y-%m-%d")
    days = ["ПН", "ВТ", "СР", "ЧТ", "ПТ", "СБ", "ВС"]
    months = ["янв", "фев", "мар", "апр", "май", "июн",
              "июл", "авг", "сен", "окт", "ноя", "дек"]
    return f"{date_obj.day} {months[date_obj.month - 1]} {date_obj.year} ({days[date_obj.weekday()]})"


def validate_phone(phone):
    """Проверка номера телефона (простая)"""
    # Удаляем пробелы, скобки, тире
    cleaned = re.sub(r'[\s\(\)\-]', '', phone)
    # Проверяем: начинается с + или цифры, длина 10-15 символов
    if re.match(r'^\+?[\d]{10,15}$', cleaned):
        return True
    return False


# ========== КОМАНДА /START ==========
@dp.message(Command("start"))
async def start(msg: types.Message):
    dates = get_available_dates()
    if not dates:
        await msg.answer(
            "🧠 Добро пожаловать!\n\n"
            "К сожалению, на данный момент нет свободных слотов.\n"
            "Попробуйте позже или свяжитесь с администратором."
        )
        return

    await msg.answer(
        f"🧠 Добро пожаловать на запись к психологу!\n\n"
        f"📋 Услуга: {SERVICE_NAME}\n"
        f"⏳ Длительность: {DURATION} минут\n\n"
        f"📅 Доступные даты:\n"
        + "\n".join([f"• {format_date(d)}" for d in dates]) +
        f"\n\n🔹 /book - записаться\n"
        f"🔹 /my - мои записи\n"
        f"🔹 /cancel - отменить запись\n"
        f"🔹 /admin - админ-панель"
    )


# ========== ЗАПИСЬ - ШАГ 1: ДАТА ==========
@dp.message(Command("book"))
async def book_start(msg: types.Message, state: FSMContext):
    dates = get_available_dates()

    if not dates:
        await msg.answer("😕 Извините, на данный момент нет свободного времени.")
        return

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=format_date(date), callback_data=f"date_{date}")]
        for date in dates
    ])

    await msg.answer("📅 Выберите дату для консультации:", reply_markup=keyboard)
    await state.set_state(BookingStates.choosing_date)


# ========== ШАГ 2: ВРЕМЯ ==========
@dp.callback_query(BookingStates.choosing_date)
async def choose_time(callback: types.CallbackQuery, state: FSMContext):
    date = callback.data.split("_")[1]
    await state.update_data(date=date)

    times = get_available_times(date)
    if not times:
        await callback.message.edit_text("😕 На эту дату нет свободного времени")
        await state.clear()
        return

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t, callback_data=f"time_{t}")]
        for t in times
    ])

    await callback.message.edit_text(
        f"🕐 Выберите время на {format_date(date)}:",
        reply_markup=keyboard
    )
    await state.set_state(BookingStates.choosing_time)
    await callback.answer()


# ========== ШАГ 3: ИМЯ ==========
@dp.callback_query(BookingStates.choosing_time)
async def ask_name(callback: types.CallbackQuery, state: FSMContext):
    time = callback.data.split("_")[1]
    await state.update_data(time=time)

    await callback.message.edit_text(
        f"✏️ Введите ваше Имя и Фамилию:\n\n"
        f"Например: Анна Иванова"
    )
    await state.set_state(BookingStates.entering_name)
    await callback.answer()


@dp.message(BookingStates.entering_name)
async def ask_phone(msg: types.Message, state: FSMContext):
    name = msg.text.strip()
    if len(name) < 2:
        await msg.answer("❌ Пожалуйста, введите полное имя (минимум 2 символа)")
        return

    await state.update_data(name=name)
    await msg.answer(
        "📱 Введите ваш номер телефона:\n\n"
        "Например: +7 900 123 45 67\n"
        "Или: 89001234567"
    )
    await state.set_state(BookingStates.entering_phone)


# ========== ШАГ 4: ТЕЛЕФОН И ПОДТВЕРЖДЕНИЕ ==========
@dp.message(BookingStates.entering_phone)
async def confirm_booking(msg: types.Message, state: FSMContext):
    phone = msg.text.strip()

    if not validate_phone(phone):
        await msg.answer(
            "❌ Некорректный номер телефона.\n\n"
            "Пожалуйста, введите номер в формате:\n"
            "+7 900 123 45 67\n"
            "или 89001234567"
        )
        return

    data = await state.get_data()
    date = data['date']
    time = data['time']
    name = data['name']

    # Сохраняем запись
    cursor.execute(
        "INSERT INTO bookings (user_id, username, name, phone, date, time) VALUES (?, ?, ?, ?, ?, ?)",
        (msg.from_user.id, msg.from_user.username, name, phone, date, time)
    )
    conn.commit()

    formatted_date = format_date(date)
    await msg.answer(
        f"✅ Вы записаны на консультацию!\n\n"
        f"📅 {formatted_date}\n"
        f"🕐 {time}\n"
        f"⏳ Длительность: {DURATION} минут\n"
        f"👤 Имя: {name}\n"
        f"📱 Телефон: {phone}\n\n"
        f"📍 Жду вас!\n"
        f"💬 Если нужно перенести - используйте /cancel"
    )
    await state.clear()

    # Уведомление админу
    await bot.send_message(
        ADMIN_ID,
        f"🔔 НОВАЯ ЗАПИСЬ!\n\n"
        f"🧠 Психологическая консультация\n"
        f"📅 {formatted_date}\n"
        f"🕐 {time}\n"
        f"👤 {name}\n"
        f"📱 {phone}\n"
        f"🆔 @{msg.from_user.username or 'нет'}\n"
        f"📩 ID: {msg.from_user.id}"
    )


# ========== МОИ ЗАПИСИ ==========
@dp.message(Command("my"))
async def my_bookings(msg: types.Message):
    cursor.execute('''
        SELECT date, time, name, phone, id 
        FROM bookings 
        WHERE user_id = ? AND status = 'active'
        ORDER BY date, time
    ''', (msg.from_user.id,))

    bookings = cursor.fetchall()

    if not bookings:
        await msg.answer("📭 У вас нет активных записей")
        return

    text = "📋 ВАШИ ЗАПИСИ:\n\n"
    for date, time, name, phone, _ in bookings:
        formatted = format_date(date)
        text += f"📌 {formatted} в {time}\n"
        text += f"   👤 {name} | 📱 {phone}\n\n"

    await msg.answer(text)


# ========== ОТМЕНА ==========
@dp.message(Command("cancel"))
async def cancel_booking(msg: types.Message):
    cursor.execute('''
        SELECT id, date, time 
        FROM bookings 
        WHERE user_id = ? AND status = 'active'
    ''', (msg.from_user.id,))

    bookings = cursor.fetchall()

    if not bookings:
        await msg.answer("❌ У вас нет активных записей для отмены")
        return

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"{format_date(date)} в {time}",
            callback_data=f"cancel_{id}"
        )]
        for id, date, time in bookings
    ])

    await msg.answer("❌ Выберите запись для отмены:", reply_markup=keyboard)


@dp.callback_query(lambda c: c.data.startswith("cancel_"))
async def confirm_cancel(callback: types.CallbackQuery):
    booking_id = int(callback.data.split("_")[1])
    cursor.execute("UPDATE bookings SET status='cancelled' WHERE id=?", (booking_id,))
    conn.commit()
    await callback.message.edit_text("✅ Запись успешно отменена")
    await callback.answer()


# ========== АДМИН-ПАНЕЛЬ ==========
@dp.message(Command("admin"))
async def admin_panel(msg: types.Message):
    if msg.from_user.id != ADMIN_ID:
        await msg.answer("⛔ Доступ запрещён")
        return

    cursor.execute('''
        SELECT date, time, name, phone, user_id, username
        FROM bookings 
        WHERE status = 'active'
        ORDER BY date, time
    ''')

    bookings = cursor.fetchall()

    if not bookings:
        await msg.answer("📭 Нет активных записей")
        return

    text = "📊 ВСЕ ЗАПИСИ:\n\n"
    for date, time, name, phone, user_id, username in bookings:
        formatted = format_date(date)
        tg = f"@{username}" if username else f"ID:{user_id}"
        text += f"📌 {formatted} в {time}\n"
        text += f"   👤 {name}\n"
        text += f"   📱 {phone}\n"
        text += f"   📩 {tg}\n\n"

    if len(text) > 4000:
        parts = [text[i:i + 4000] for i in range(0, len(text), 4000)]
        for part in parts:
            await msg.answer(part)
    else:
        await msg.answer(text)


# ========== ЗАПУСК ==========
async def main():
    print("🤖 Бот для психологических консультаций запущен!")
    print("📅 Доступные даты:")
    for date, times in SCHEDULE.items():
        print(f"   {date}: {', '.join(times)}")
    print(f"⏳ Длительность: {DURATION} минут")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

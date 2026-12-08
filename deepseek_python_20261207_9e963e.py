import asyncio
import random
import hashlib
import hmac
import json
import time
import requests
import os
from flask import Flask, request
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from crypto_pay_api import CryptoPay, CryptoPayConfig
from aiogram.client.session.aiohttp import AiohttpSession

# ========== НАСТРОЙКИ ПРОКСИ ==========
PROXY_URL = "http://proxy.server:3128"

# ========== НАСТРОЙКИ БОТА ==========
TELEGRAM_TOKEN = "9044481711:AAH7qVgHVQt1MnF2fV0mIyCnTx1KzHAwfXA"
CRYPTOBOT_TOKEN = "695535:AA8rdXqRAFzafLqRAcl6UURWLaJd63vNfyG"
OWNER_ID = 8712016657
CHANNEL_ID = "@litebetcasik"

CASINO_NAME = "LiteBet Casino"
MIN_BET = 0.1
MAX_BET = 100.0
MIN_WITHDRAW = 1.0
CASHBACK_PERCENT = 0.02
RAKEBACK_PERCENT = 0.05

IMG_WELCOME = "https://avatars.mds.yandex.net/i?id=4c24a1daf4ca404b35fae8efddb7321d_l-5241709-images-thumbs&n=13"
IMG_WIN = "https://avatars.mds.yandex.net/i?id=0be7f508239c09c23473c2acc418ee12_sr-8497113-images-thumbs&n=13"
IMG_LOSE = "https://avatars.mds.yandex.net/i?id=4c24a1daf4ca404b35fae8efddb7321d_l-5241709-images-thumbs&n=13"

# ========== ИНИЦИАЛИЗАЦИЯ ==========
session = AiohttpSession(proxy=PROXY_URL)
bot = Bot(token=TELEGRAM_TOKEN, session=session)
dp = Dispatcher()
app = Flask(__name__)

balances = {}
user_stats = {}
admin_states = {}
promocodes = {}
user_states = {}
banned_users = set()
all_users = set()

RAKE_FILE = "/home/LateBet/casino/rake_data.json"
if os.path.exists(RAKE_FILE):
    with open(RAKE_FILE, "r") as f:
        rakebacks = json.load(f)
else:
    rakebacks = {}

def save_rakebacks():
    with open(RAKE_FILE, "w") as f:
        json.dump(rakebacks, f)

cp_config = CryptoPayConfig(token=CRYPTOBOT_TOKEN, network="mainnet")
cp = CryptoPay(cp_config)

# ========== ХЕЛПЕРЫ ==========
def get_balance(uid): return balances.get(uid, 0.0)
def add_balance(uid, amt): balances[uid] = balances.get(uid, 0.0) + amt
def deduct_balance(uid, amt):
    if get_balance(uid) >= amt:
        balances[uid] -= amt
        return True
    return False
def get_stats(uid): return user_stats.setdefault(uid, {"wins": 0, "loses": 0})
def verify_webhook_signature(body, signature):
    secret = hashlib.sha256(CRYPTOBOT_TOKEN.encode()).digest()
    expected = hmac.new(secret, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)

def check_subscription(user_id: int) -> bool:
    if user_id == OWNER_ID: return True
    try:
        member = asyncio.run(bot.get_chat_member(chat_id=CHANNEL_ID, user_id=user_id))
        return member.status in ["member", "administrator", "creator"]
    except: return False

def send_to_channel_sync(user_name, game_name, bet, win_amount=0):
    try:
        try:
            r = requests.get("https://api.exchangerate-api.com/v4/latest/USD", timeout=3, proxies={"http": PROXY_URL, "https": PROXY_URL}).json()
            rub_rate = r["rates"]["RUB"]
        except: rub_rate = 95.0
        rub_bet = bet * rub_rate
        rub_win = win_amount * rub_rate

        bet_caption = f"🎰 <b>Ваша ставка принята</b>\n\n🔑 <b>Игрок:</b> {user_name}\n🚀 <b>Режим:</b> {game_name}\n💸 <b>Ставка:</b> {bet:.2f}$ [{rub_bet:.2f}₽]"
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Как сделать ставку?", url="https://telegra.ph/Kak-sdelat-stavku-v-LiteBet-Casino-12-07")],[InlineKeyboardButton(text="Канал", url="https://t.me/litebetcasik")]])
        
        msg = asyncio.run(bot.send_photo(chat_id=CHANNEL_ID, photo=IMG_WIN, caption=bet_caption, parse_mode="HTML", reply_markup=kb))

        if win_amount > 0:
            result_caption = f"🎉 <b>Вы выиграли {win_amount:.2f}$ ({rub_win:.2f}₽)!</b>\n\n🚀 Ваш выигрыш зачислен на баланс бота!\n🔥 Удачи в следующих ставках!\n\n🆘 <a href='https://t.me/dspiq'>Тех. поддержка</a> | 🤖 <a href='https://t.me/ltb_casino_bot'>Бот для ставок</a>"
            try: asyncio.run(bot.send_photo(chat_id=CHANNEL_ID, photo=IMG_WIN, caption=result_caption, reply_to_message_id=msg.message_id, parse_mode="HTML"))
            except: asyncio.run(bot.send_message(chat_id=CHANNEL_ID, text=result_caption, reply_to_message_id=msg.message_id, parse_mode="HTML"))
        else:
            result_caption = f"💥 <b>Вы проиграли {bet:.2f}$ ({rub_bet:.2f}₽)</b>\n\nВаш кэшбэк зачислен на баланс!\n🔥 Попытайте удачу снова!\n\n🆘 <a href='https://t.me/dspiq'>Тех. поддержка</a> | 🤖 <a href='https://t.me/ltb_casino_bot'>Бот для ставок</a>"
            try: asyncio.run(bot.send_photo(chat_id=CHANNEL_ID, photo=IMG_LOSE, caption=result_caption, reply_to_message_id=msg.message_id, parse_mode="HTML"))
            except: asyncio.run(bot.send_message(chat_id=CHANNEL_ID, text=result_caption, reply_to_message_id=msg.message_id, parse_mode="HTML"))
    except Exception as e: print(f"Ошибка канала: {e}")

FAQ_TEXT = """❓ **Частые вопросы**\n\n**Почему розыгрыш не анимируется?**\nЧтобы видеть анимацию, включите анимации в настройках Telegram.\n\nДругие ответы будут появляться по мере возникновения вопросов."""
TERMS_TEXT = """📜 **ПОЛЬЗОВАТЕЛЬСКОЕ СОГЛАШЕНИЕ**\n\n1. Бот для лиц 18+.\n2. Ставки только в USDT.\n3. Мин. вывод 1 USDT.\n4. Играйте ответственно."""

def get_ludo_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="▶️ Играть", callback_data="menu_play"), InlineKeyboardButton(text="👤 Профиль", callback_data="menu_profile")],
        [InlineKeyboardButton(text="🎧 Помощь", url="https://t.me/dspiq")],
        [InlineKeyboardButton(text="📜 Правила", callback_data="menu_terms"), InlineKeyboardButton(text="💸 Заработать", callback_data="menu_ref")],
        [InlineKeyboardButton(text="❓ Частые вопросы", callback_data="menu_faq")],
        [InlineKeyboardButton(text="🔄 Рейкбек", callback_data="menu_rake")],
        [InlineKeyboardButton(text="📥 Пополнить", callback_data="dep_0.2_USDT")]
    ])

def get_main_kb(uid):
    kb_list = [[KeyboardButton(text="💰 Баланс"), KeyboardButton(text="▶️ Играть")], [KeyboardButton(text="📋 Меню")]]
    if uid == OWNER_ID: kb_list.append([KeyboardButton(text="👑 Админка")])
    return ReplyKeyboardMarkup(keyboard=kb_list, resize_keyboard=True)

# ========== ОБРАБОТЧИКИ ==========
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    uid = message.from_user.id
    if uid in banned_users: return await message.answer("⛔ Ты забанен.")
    all_users.add(uid)
    if uid not in balances: balances[uid] = 0.0
    if not check_subscription(uid):
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="📢 Подписаться", url="https://t.me/litebetcasik")],[InlineKeyboardButton(text="✅ Я подписался", callback_data="check_sub")]])
        return await message.answer("⚠️ **Для доступа подпишись на канал!**", parse_mode="Markdown", reply_markup=kb)
    
    text = f"🎰 **Добро пожаловать в {CASINO_NAME}!**\n\n▶️ Нажмите «Играть» и задайте сумму.\n\n💰 Пополнение и вывод — в «Баланс»."
    try: await message.answer_photo(photo=IMG_WELCOME, caption=text, parse_mode="Markdown", reply_markup=get_ludo_menu())
    except: await message.answer(text, parse_mode="Markdown", reply_markup=get_ludo_menu())
    await message.answer("Выбери действие:", reply_markup=get_main_kb(uid))

@dp.callback_query(F.data == "check_sub")
async def check_sub_callback(callback: types.CallbackQuery):
    if check_subscription(callback.from_user.id):
        await callback.message.delete()
        await callback.message.answer("✅ Доступ разрешен! Нажми /start", reply_markup=get_main_kb(callback.from_user.id))
    else: await callback.answer("❌ Ты еще не подписался!", show_alert=True)

@dp.callback_query(F.data.startswith("menu_"))
async def process_menu(callback: types.CallbackQuery):
    action = callback.data
    if action == "menu_play":
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🎲", callback_data="game_dice"), InlineKeyboardButton(text="⚽", callback_data="game_foot"), InlineKeyboardButton(text="🏀", callback_data="game_basket")],
            [InlineKeyboardButton(text="🎯 Дартс", callback_data="game_darts"), InlineKeyboardButton(text="🎰 Слоты", callback_data="game_slots")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="menu_back")]
        ])
        await callback.message.edit_text("▶️ **Выберите игру**", reply_markup=kb, parse_mode="Markdown")
    
    elif action == "menu_balance":
        uid = callback.from_user.id
        rake = rakebacks.get(str(uid), 0.0)
        text = f"💰 **Основной баланс:** `{get_balance(uid):.2f} $`\n\n🔄 **Потенциальный рейкбек:** `{rake:.2f} $`"
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📥 Пополнить", callback_data="dep_0.2_USDT"), InlineKeyboardButton(text="📤 Вывести", callback_data="withdraw")],
            [InlineKeyboardButton(text="🔄 Забрать рейкбек", callback_data="claim_rake")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="menu_back")]
        ])
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")

    elif action == "menu_profile":
        uid = callback.from_user.id
        stats = get_stats(uid)
        text = f"👤 **Профиль**\n🆔 ID: `{uid}`\n💰 Баланс: `{get_balance(uid):.2f} $`\n🏆 Побед: {stats['wins']}\n💀 Поражений: {stats['loses']}"
        await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="◀️ Назад", callback_data="menu_back")]]), parse_mode="Markdown")

    elif action == "menu_ref":
        bot_info = await bot.get_me()
        ref_link = f"https://t.me/{bot_info.username}?start=ref_{callback.from_user.id}"
        text = f"💸 **РЕФЕРАЛЬНАЯ ПРОГРАММА**\n\n🔗 **Твоя ссылка:**\n`{ref_link}`\n\n👥 Приглашай друзей и получай **5%** с их проигрышей!"
        await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="◀️ Назад", callback_data="menu_back")]]), parse_mode="Markdown", disable_web_page_preview=True)

    elif action == "menu_faq":
        await callback.message.edit_text(FAQ_TEXT, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="◀️ Назад", callback_data="menu_back")]]), parse_mode="Markdown")

    elif action == "menu_terms":
        await callback.message.edit_text(TERMS_TEXT, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="◀️ Назад", callback_data="menu_back")]]), parse_mode="Markdown")

    elif action == "menu_rake":
        uid = callback.from_user.id
        rake = rakebacks.get(str(uid), 0.0)
        text = f"🔄 **Рейкбек 5%**\n\nТвой накопленный рейкбек: `{rake:.2f} $`"
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="💸 Забрать рейкбек", callback_data="claim_rake")],[InlineKeyboardButton(text="◀️ Назад", callback_data="menu_back")]])
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")

    elif action == "menu_back":
        await callback.message.delete()
        await callback.message.answer("Главное меню:", reply_markup=get_ludo_menu())
    else:
        await callback.answer("В разработке...", show_alert=True)

@dp.callback_query(F.data == "claim_rake")
async def claim_rake(callback: types.CallbackQuery):
    uid = callback.from_user.id
    rake = rakebacks.get(str(uid), 0.0)
    if rake < 0.1:
        return await callback.answer("❌ Слишком маленький рейкбек (мин. 0.1$)", show_alert=True)
    
    add_balance(uid, rake)
    rakebacks[str(uid)] = 0.0
    save_rakebacks()
    await callback.answer(f"✅ Ты забрал {rake:.2f} USDT!", show_alert=True)
    await callback.message.edit_text(f"✅ **Рейкбек получен!**\n\n+{rake:.2f} $ зачислено.", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="◀️ Назад", callback_data="menu_back")]]), parse_mode="Markdown")

@dp.message(F.text == "💰 Баланс")
async def btn_balance(message: types.Message):
    uid = message.from_user.id
    rake = rakebacks.get(str(uid), 0.0)
    text = f"💰 **Основной баланс:** `{get_balance(uid):.2f} $`\n\n🔄 **Рейкбек:** `{rake:.2f} $`"
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="📥 Пополнить", callback_data="dep_0.2_USDT"), InlineKeyboardButton(text="📤 Вывести", callback_data="withdraw")],[InlineKeyboardButton(text="🔄 Забрать рейкбек", callback_data="claim_rake")]])
    await message.answer(text, reply_markup=kb, parse_mode="Markdown")

@dp.message(F.text == "▶️ Играть")
async def btn_play(message: types.Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🎲", callback_data="game_dice"), InlineKeyboardButton(text="⚽", callback_data="game_foot"), InlineKeyboardButton(text="🏀", callback_data="game_basket")],[InlineKeyboardButton(text="🎯 Дартс", callback_data="game_darts"), InlineKeyboardButton(text="🎰 Слоты", callback_data="game_slots")]])
    await message.answer("▶️ **Выберите игру**", reply_markup=kb, parse_mode="Markdown")

@dp.message(F.text == "📋 Меню")
async def btn_menu(message: types.Message):
    await message.answer("Выбери раздел:", reply_markup=get_ludo_menu())

# ВЫВОД
@dp.callback_query(F.data == "withdraw")
async def process_withdraw(callback: types.CallbackQuery):
    uid = callback.from_user.id
    if get_balance(uid) < MIN_WITHDRAW:
        return await callback.answer(f"❌ Мин. сумма: {MIN_WITHDRAW}$", show_alert=True)
    admin_states[uid] = "withdraw_amount"
    await callback.message.answer("📤 Введи сумму в USDT:")
    await callback.answer()

@dp.message(lambda m: admin_states.get(m.from_user.id) == "withdraw_amount")
async def process_withdraw_amount(message: types.Message):
    uid = message.from_user.id
    try:
        amount = float(message.text)
        if amount < MIN_WITHDRAW or amount > get_balance(uid):
            return await message.answer("❌ Неверная сумма.")
        deduct_balance(uid, amount)
        admin_states[uid] = "withdraw_wallet"
        user_states[uid] = amount
        await message.answer("Введи адрес USDT кошелька (TRC20):")
    except: await message.answer("❌ Введи число.")

@dp.message(lambda m: admin_states.get(m.from_user.id) == "withdraw_wallet")
async def process_withdraw_wallet(message: types.Message):
    uid = message.from_user.id
    wallet = message.text.strip()
    amount = user_states.get(uid, 0)
    admin_states[uid] = None
    text_admin = f"💸 **ЗАЯВКА НА ВЫВОД!**\n\n🆔 ID: `{uid}`\n💰 Сумма: `{amount}$`\n💳 Кошелек: `{wallet}`"
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✅ Выплатить", callback_data=f"pay_{uid}_{amount}")], [InlineKeyboardButton(text="❌ Отклонить", callback_data=f"decline_{uid}_{amount}")]])
    try:
        await bot.send_message(OWNER_ID, text_admin, reply_markup=kb, parse_mode="Markdown")
        await message.answer("✅ Заявка создана. Ожидайте.")
    except: await message.answer("❌ Ошибка.")

@dp.callback_query(F.data.startswith("pay_"))
async def pay_user(callback: types.CallbackQuery):
    if callback.from_user.id != OWNER_ID: return
    parts = callback.data.split("_")
    uid, amount = int(parts[1]), float(parts[2])
    await callback.message.edit_text(f"✅ Выплата {amount}$ подтверждена.")
    try: await bot.send_message(uid, f"✅ Заявка на вывод {amount}$ одобрена!")
    except: pass

@dp.callback_query(F.data.startswith("decline_"))
async def decline_user(callback: types.CallbackQuery):
    if callback.from_user.id != OWNER_ID: return
    parts = callback.data.split("_")
    uid, amount = int(parts[1]), float(parts[2])
    add_balance(uid, amount)
    await callback.message.edit_text(f"❌ Отклонено. {amount}$ возвращено.")
    try: await bot.send_message(uid, f"❌ Заявка на вывод {amount}$ отклонена.")
    except: pass

# ИГРЫ
@dp.callback_query(F.data == "game_dice")
async def game_dice(callback: types.CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Меньше (1-3)", callback_data="dice_less")], [InlineKeyboardButton(text="Больше (4-6)", callback_data="dice_more")]])
    await callback.message.edit_text("🎲 **Выбери исход:**", reply_markup=kb, parse_mode="Markdown")

@dp.callback_query(F.data == "game_foot")
async def game_foot(callback: types.CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Гол", callback_data="foot_goal")], [InlineKeyboardButton(text="Мимо", callback_data="foot_miss")]])
    await callback.message.edit_text("⚽ **Выбери исход:**", reply_markup=kb, parse_mode="Markdown")

@dp.callback_query(F.data == "game_basket")
async def game_basket(callback: types.CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Гол", callback_data="basket_goal")], [InlineKeyboardButton(text="Мимо", callback_data="basket_miss")]])
    await callback.message.edit_text("🏀 **Выбери исход:**", reply_markup=kb, parse_mode="Markdown")

@dp.callback_query(F.data == "game_darts")
async def game_darts(callback: types.CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="В яблочко", callback_data="darts_goal")], [InlineKeyboardButton(text="Мимо", callback_data="darts_miss")]])
    await callback.message.edit_text("🎯 **Выбери исход:**", reply_markup=kb, parse_mode="Markdown")

@dp.callback_query(F.data == "game_slots")
async def game_slots(callback: types.CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Играть", callback_data="slots_play")]])
    await callback.message.edit_text("🎰 **Крутить барабаны:**", reply_markup=kb, parse_mode="Markdown")

@dp.callback_query(F.data.startswith(("dice_", "basket_", "foot_", "darts_")))
async def process_choice(callback: types.CallbackQuery):
    uid = callback.from_user.id
    action = callback.data
    if action == "dice_less": user_states[uid] = {"game": "dice", "choice": "Меньше", "name": "Кости"}
    elif action == "dice_more": user_states[uid] = {"game": "dice", "choice": "Больше", "name": "Кости"}
    elif action == "basket_goal": user_states[uid] = {"game": "basket", "choice": "Гол", "name": "Баскетбол"}
    elif action == "basket_miss": user_states[uid] = {"game": "basket", "choice": "Мимо", "name": "Баскетбол"}
    elif action == "foot_goal": user_states[uid] = {"game": "foot", "choice": "Гол", "name": "Футбол"}
    elif action == "foot_miss": user_states[uid] = {"game": "foot", "choice": "Мимо", "name": "Футбол"}
    elif action == "darts_goal": user_states[uid] = {"game": "darts", "choice": "В яблочко", "name": "Дартс"}
    elif action == "darts_miss": user_states[uid] = {"game": "darts", "choice": "Мимо", "name": "Дартс"}
    
    amounts = [1, 5, 10, 25, 50, 100]
    kb_list = [[InlineKeyboardButton(text=f"{a} USDT", callback_data=f"bet_{a}") for a in amounts[i:i+3]] for i in range(0, len(amounts), 3)]
    await callback.message.edit_text(f"🎯 Выбор: **{user_states[uid]['choice']}**\n💵 **Выбери сумму:**", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_list), parse_mode="Markdown")
    await callback.answer()

@dp.callback_query(F.data.startswith("bet_"))
async def process_bet(callback: types.CallbackQuery):
    amount = float(callback.data.split("_")[1])
    uid = callback.from_user.id
    if uid not in user_states: return await callback.answer("Начни заново", show_alert=True)
    if not deduct_balance(uid, amount): return await callback.answer("Недостаточно средств", show_alert=True)

    game_data = user_states[uid]
    await callback.message.edit_text(f"🎮 **Игра началась...**\nСтавка: `{amount} USDT`", parse_mode="Markdown")
    
    if game_data["game"] == "dice":
        dice_msg = await callback.message.answer_dice(emoji="🎲")
        await asyncio.sleep(3.5)
        res = dice_msg.dice.value
        win = (game_data["choice"] == "Больше" and res >= 4) or (game_data["choice"] == "Меньше" and res <= 3)
    elif game_data["game"] == "basket":
        dice_msg = await callback.message.answer_dice(emoji="🏀")
        await asyncio.sleep(4.0)
        res = dice_msg.dice.value
        win = (game_data["choice"] == "Гол" and res >= 4) or (game_data["choice"] == "Мимо" and res <= 3)
    elif game_data["game"] == "darts":
        dice_msg = await callback.message.answer_dice(emoji="🎯")
        await asyncio.sleep(4.0)
        res = dice_msg.dice.value
        win = (game_data["choice"] == "В яблочко" and res == 6) or (game_data["choice"] == "Мимо" and res < 6)
    else:
        dice_msg = await callback.message.answer_dice(emoji="⚽️")
        await asyncio.sleep(4.0)
        res = dice_msg.dice.value
        win = (game_data["choice"] == "Гол" and res >= 3) or (game_data["choice"] == "Мимо" and res <= 2)

    send_to_channel_sync(callback.from_user.first_name, game_data["name"], amount, amount * 1.8 if win else 0)

    if win:
        payout = amount * 1.8
        add_balance(uid, payout)
        try: await callback.message.answer_photo(photo=IMG_WIN, caption=f"🎉 **ПОБЕДА!** +{payout:.2f} USDT", parse_mode="Markdown")
        except: await callback.message.answer(f"🎉 **ПОБЕДА!** +{payout:.2f} USDT")
    else:
        cashback = amount * CASHBACK_PERCENT
        add_balance(uid, cashback)
        rake_amount = amount * RAKEBACK_PERCENT
        rakebacks[str(uid)] = rakebacks.get(str(uid), 0.0) + rake_amount
        save_rakebacks()
        try: await callback.message.answer_photo(photo=IMG_LOSE, caption=f"😢 **Проигрыш.** Кэшбэк: {cashback:.2f} USDT\n🔄 Рейкбек: {rake_amount:.2f} USDT", parse_mode="Markdown")
        except: await callback.message.answer(f"😢 **Проигрыш.** Кэшбэк: {cashback:.2f} USDT")
    
    del user_states[uid]
    await callback.answer()

@dp.callback_query(F.data == "slots_play")
async def slots_play(callback: types.CallbackQuery):
    uid = callback.from_user.id
    if not deduct_balance(uid, 1.0): return await callback.answer("Недостаточно средств (нужно 1$)", show_alert=True)
    dice_msg = await callback.message.answer_dice(emoji="🎰")
    await asyncio.sleep(3.5)
    if dice_msg.dice.value in [1, 22, 43, 64]:
        add_balance(uid, 5.0)
        await callback.message.answer(f"🎉 **ДЖЕКПОТ!** +5 USDT!")
    else:
        await callback.message.answer(f"😢 **Проигрыш.**")
    await callback.answer()

# АДМИНКА
@dp.message(F.text == "👑 Админка")
async def admin_panel(message: types.Message):
    if message.from_user.id != OWNER_ID: return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика", callback_data="adm_stats")],
        [InlineKeyboardButton(text="💸 Выдать 1000 себе", callback_data="adm_1000")],
        [InlineKeyboardButton(text="✏️ Выдать игроку", callback_data="adm_give_user")],
        [InlineKeyboardButton(text="🎫 Создать промокод", callback_data="adm_create_promo")],
    ])
    await message.answer("👑 **АДМИН-ПАНЕЛЬ**", reply_markup=kb, parse_mode="Markdown")

@dp.callback_query(F.data.startswith("adm_"))
async def admin_callbacks(callback: types.CallbackQuery):
    if callback.from_user.id != OWNER_ID: return
    data = callback.data
    if data == "adm_stats":
        total_money = sum(balances.values())
        await callback.message.answer(f"📊 **СТАТИСТИКА**\n👥 Игроков: `{len(all_users)}`\n💰 В системе: `{total_money:.2f}$`", parse_mode="Markdown")
    elif data == "adm_1000":
        add_balance(OWNER_ID, 1000)
        await callback.answer("✅ +1000 USDT")
    elif data == "adm_give_user":
        admin_states[OWNER_ID] = "give_user"
        await callback.message.answer("✏️ Введи ID и сумму:")
    elif data == "adm_create_promo":
        admin_states[OWNER_ID] = "create_promo"
        await callback.message.answer("🎫 Введи сумму для промокода:")
    await callback.answer()

@dp.message(lambda m: m.from_user.id == OWNER_ID and admin_states.get(OWNER_ID) == "give_user")
async def admin_give_user(message: types.Message):
    try:
        target, amount = message.text.split()
        add_balance(int(target), float(amount))
        await message.answer(f"✅ Выдано `{amount} USDT` игроку `{target}`")
        del admin_states[OWNER_ID]
    except: await message.answer("❌ Неверный формат")

@dp.message(lambda m: m.from_user.id == OWNER_ID and admin_states.get(OWNER_ID) == "create_promo")
async def admin_create_promo(message: types.Message):
    try:
        amt = float(message.text)
        code = "".join(random.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", k=6))
        promocodes[code] = amt
        await message.answer(f"✅ Промокод: `{code}` на {amt} USDT", parse_mode="Markdown")
        del admin_states[OWNER_ID]
    except: await message.answer("❌ Неверная сумма")

# ПОПОЛНЕНИЕ
@dp.callback_query(F.data.startswith("dep_"))
async def process_deposit(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    amount, asset = float(parts[1]), parts[2]
    try:
        invoice = cp.create_invoice(asset=asset, amount=amount, description="Пополнение", payload=f"{callback.from_user.id}:{amount}")
        await callback.message.edit_text(f"💳 Оплати: [Ссылка]({invoice['bot_invoice_url']})", parse_mode="Markdown", disable_web_page_preview=True)
    except Exception as e: await callback.message.edit_text(f"❌ Ошибка: {e}")

# ========== ВЕБХУКИ ==========
@app.route("/telegram-webhook", methods=["POST"])
def telegram_webhook():
    update = types.Update.model_validate(request.get_json(force=True))
    asyncio.run(dp.feed_update(bot, update))
    return "ok"

@app.route("/crypto/webhook", methods=["POST"])
def crypto_webhook():
    body = request.get_data()
    if not verify_webhook_signature(body, request.headers.get("crypto-pay-api-signature", "")): return "invalid", 403
    data = json.loads(body)
    if data.get("update_type") == "invoice_paid":
        inv = data["payload"]
        try:
            uid, amt = inv.get("payload", "").split(":")
            add_balance(int(uid), float(amt))
            asyncio.run(bot.send_message(int(uid), f"✅ Баланс пополнен на {amt} USDT"))
        except: pass
    return "ok"

@app.route("/")
def index(): return "Casino is running"

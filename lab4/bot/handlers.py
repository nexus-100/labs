"""Обработчики сообщений и кнопок бота (aiogram 3)."""

import asyncio
import logging

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    ErrorEvent,
    Message,
)

from bot import keyboards as kb
from bot.api import coin_title
from bot.charts import render_history_chart
from bot.errors import CryptoBotError, InvalidInputError
from bot.formatting import (
    HELP_TEXT,
    WELCOME_TEXT,
    format_favorites,
    format_history_summary,
    format_market_card,
    format_settings,
    format_top,
)
from bot.parsing import parse_favorite_args, parse_history_args, validate_days

router = Router()
logger = logging.getLogger(__name__)

PRICE_PROMPT = (
    "Напишите название или тикер монеты (например, <b>btc</b>, "
    "<b>ethereum</b>) либо выберите её кнопкой:")
HISTORY_PROMPT = (
    "Выберите монету или отправьте команду, например "
    "<code>/history btc 90</code>:")
GENERIC_ERROR = "Произошла непредвиденная ошибка. Попробуйте ещё раз."


async def run_blocking(function, *args, **kwargs):
    """Выполняет блокирующий вызов (requests, matplotlib) в потоке."""
    return await asyncio.to_thread(function, *args, **kwargs)


async def safe_edit(message, text, markup=None):
    """Редактирует сообщение; повтор того же текста не считается ошибкой."""
    try:
        await message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest as error:
        if "message is not modified" not in str(error):
            raise


def callback_message(callback):
    """Сообщение с кнопкой или None, если оно уже недоступно."""
    message = callback.message
    return message if isinstance(message, Message) else None


# ---------- общая логика ----------

async def send_card(message, query, api, db, user_id):
    """Находит монету и показывает карточку с курсом."""
    settings = db.get(user_id)
    coin = await run_blocking(api.resolve_coin, query)
    rows = await run_blocking(api.get_markets, settings.currency, [coin.id])
    row = rows[0]
    await message.answer(
        format_market_card(row, settings.currency),
        reply_markup=kb.card_keyboard(
            row.id, row.id in settings.favorites, settings.history_days))


async def send_history(message, coin_id, title, days, api, db, user_id):
    """Строит график и отправляет его с краткой статистикой."""
    settings = db.get(user_id)
    points = await run_blocking(
        api.get_history, coin_id, settings.currency, days)
    chart_title = f"{title} — {days} дн., {settings.currency.upper()}"
    image = await run_blocking(
        render_history_chart, points, chart_title, settings.currency)
    caption = format_history_summary(title, points, settings.currency, days)
    await message.answer_photo(
        BufferedInputFile(image, filename="chart.png"),
        caption=caption, reply_markup=kb.periods_keyboard(coin_id))


async def send_favorites(message, api, db, user_id):
    """Курсы избранных монет одним сообщением."""
    settings = db.get(user_id)
    if not settings.favorites:
        await message.answer(
            "Избранное пусто. Добавьте монету кнопкой под карточкой "
            "или командой <code>/fav add btc</code>.")
        return
    rows = await run_blocking(
        api.get_markets, settings.currency, list(settings.favorites))
    await message.answer(format_favorites(rows, settings.currency))


async def send_settings(message, db, user_id):
    """Экран настроек."""
    settings = db.get(user_id)
    await message.answer(
        format_settings(settings), reply_markup=kb.settings_keyboard(settings))


# ---------- команды ----------

@router.message(CommandStart())
async def cmd_start(message: Message, db):
    db.get(message.from_user.id)        # создаём запись с настройками
    await message.answer(WELCOME_TEXT, reply_markup=kb.main_menu())


@router.message(Command("help"))
@router.message(F.text == kb.BTN_HELP)
async def cmd_help(message: Message):
    await message.answer(HELP_TEXT)


@router.message(Command("price"))
async def cmd_price(message: Message, command: CommandObject, api, db):
    if not command.args:
        await message.answer(
            PRICE_PROMPT, reply_markup=kb.coins_keyboard("price"))
        return
    await send_card(message, command.args, api, db, message.from_user.id)


@router.message(F.text == kb.BTN_PRICE)
async def btn_price(message: Message):
    await message.answer(
        PRICE_PROMPT, reply_markup=kb.coins_keyboard("price"))


@router.message(Command("top"))
@router.message(F.text == kb.BTN_TOP)
async def cmd_top(message: Message, api, db):
    settings = db.get(message.from_user.id)
    rows = await run_blocking(
        api.get_markets, settings.currency, None, settings.top_n)
    await message.answer(format_top(rows, settings.currency))


@router.message(Command("history"))
async def cmd_history(message: Message, command: CommandObject, api, db):
    user_id = message.from_user.id
    settings = db.get(user_id)
    query, days = parse_history_args(command.args, settings.history_days)
    if query is None:
        await message.answer(
            HISTORY_PROMPT, reply_markup=kb.coins_keyboard("pick_hist"))
        return
    coin = await run_blocking(api.resolve_coin, query)
    title = f"{coin.name} ({coin.symbol})"
    await send_history(message, coin.id, title, days, api, db, user_id)


@router.message(F.text == kb.BTN_HISTORY)
async def btn_history(message: Message):
    await message.answer(
        HISTORY_PROMPT, reply_markup=kb.coins_keyboard("pick_hist"))


@router.message(Command("favorites"))
@router.message(F.text == kb.BTN_FAVORITES)
async def cmd_favorites(message: Message, api, db):
    await send_favorites(message, api, db, message.from_user.id)


@router.message(Command("fav"))
async def cmd_fav(message: Message, command: CommandObject, api, db):
    action, query = parse_favorite_args(command.args)
    user_id = message.from_user.id
    coin = await run_blocking(api.resolve_coin, query)
    title = f"{coin.name} ({coin.symbol})"
    if action == "add":
        added = db.add_favorite(user_id, coin.id)
        text = (f"{title} добавлена в избранное." if added
                else f"{title} уже в избранном.")
    else:
        removed = db.remove_favorite(user_id, coin.id)
        text = (f"{title} убрана из избранного." if removed
                else f"{title} не было в избранном.")
    await message.answer(text)


@router.message(Command("settings"))
@router.message(F.text == kb.BTN_SETTINGS)
async def cmd_settings(message: Message, db):
    await send_settings(message, db, message.from_user.id)


# ---------- нажатия на кнопки ----------

@router.callback_query(F.data.startswith("price:"))
async def cb_price(callback: CallbackQuery, api, db):
    await callback.answer()
    message = callback_message(callback)
    if message is not None:
        query = callback.data.split(":", 1)[1]
        await send_card(message, query, api, db, callback.from_user.id)


@router.callback_query(F.data.startswith("pick_hist:"))
async def cb_pick_history(callback: CallbackQuery, api):
    await callback.answer()
    message = callback_message(callback)
    if message is not None:
        coin = await run_blocking(
            api.resolve_coin, callback.data.split(":", 1)[1])
        await message.answer(
            f"{coin.name} ({coin.symbol}): выберите период",
            reply_markup=kb.periods_keyboard(coin.id))


@router.callback_query(F.data.startswith("hist:"))
async def cb_history(callback: CallbackQuery, api, db):
    await callback.answer("Строю график...")
    message = callback_message(callback)
    if message is None:
        return
    try:
        _, coin_id, days_text = callback.data.split(":")
        days = validate_days(int(days_text))
    except ValueError:
        raise InvalidInputError("Некорректные данные кнопки.") from None
    await send_history(
        message, coin_id, coin_title(coin_id), days, api, db,
        callback.from_user.id)


@router.callback_query(F.data.startswith(("fav_add:", "fav_del:")))
async def cb_favorite(callback: CallbackQuery, db):
    action, coin_id = callback.data.split(":", 1)
    user_id = callback.from_user.id
    if action == "fav_add":
        db.add_favorite(user_id, coin_id)
        await callback.answer("Добавлено в избранное")
    else:
        db.remove_favorite(user_id, coin_id)
        await callback.answer("Убрано из избранного")
    message = callback_message(callback)
    if message is not None:
        settings = db.get(user_id)
        await message.edit_reply_markup(
            reply_markup=kb.card_keyboard(
                coin_id, coin_id in settings.favorites,
                settings.history_days))


@router.callback_query(F.data.startswith("set:"))
async def cb_settings(callback: CallbackQuery, db):
    try:
        _, field, value = callback.data.split(":")
        if field == "currency":
            changes = {"currency": value}
        elif field in ("top_n", "history_days"):
            changes = {field: int(value)}
        else:
            raise ValueError
    except ValueError:
        raise InvalidInputError("Некорректные данные кнопки.") from None
    settings = db.update(callback.from_user.id, **changes)
    await callback.answer("Сохранено")
    message = callback_message(callback)
    if message is not None:
        await safe_edit(message, format_settings(settings),
                        kb.settings_keyboard(settings))


# ---------- свободный текст ----------

@router.message(F.text)
async def free_text(message: Message, api, db):
    text = message.text.strip()
    if text.startswith("/"):
        await message.answer("Неизвестная команда. Список команд: /help")
        return
    await send_card(message, text, api, db, message.from_user.id)


@router.message()
async def other_content(message: Message):
    await message.answer(
        "Я понимаю только текст. Напишите тикер, например btc.")


# ---------- обработка ошибок ----------

@router.error()
async def on_error(event: ErrorEvent):
    """Любая ошибка обработчика превращается в понятное сообщение."""
    error = event.exception
    if isinstance(error, CryptoBotError):
        logger.warning("Ожидаемая ошибка: %s", error)
        text = error.user_message
    else:
        logger.error("Необработанная ошибка", exc_info=error)
        text = GENERIC_ERROR

    update = event.update
    callback = update.callback_query
    target = update.message
    if callback is not None:
        target = callback_message(callback)
        try:
            await callback.answer()
        except TelegramAPIError:
            pass
    if target is not None:
        try:
            await target.answer(text)
        except TelegramAPIError:
            logger.exception("Не удалось отправить сообщение об ошибке")
    return True

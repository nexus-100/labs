"""Клавиатуры бота (aiogram)."""

from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

from bot.api import POPULAR
from bot.storage import HISTORY_PERIODS, TOP_SIZES

BTN_PRICE = "💰 Курс"
BTN_TOP = "🏆 Топ"
BTN_HISTORY = "📈 История"
BTN_FAVORITES = "⭐ Избранное"
BTN_SETTINGS = "⚙️ Настройки"
BTN_HELP = "ℹ️ Помощь"

CURRENCY_LABELS = (("usd", "USD"), ("eur", "EUR"), ("rub", "RUB"))


def main_menu():
    """Постоянное меню под полем ввода."""
    builder = ReplyKeyboardBuilder()
    for text in (BTN_PRICE, BTN_TOP, BTN_HISTORY,
                 BTN_FAVORITES, BTN_SETTINGS, BTN_HELP):
        builder.button(text=text)
    builder.adjust(3, 3)
    return builder.as_markup(resize_keyboard=True)


def coins_keyboard(prefix):
    """Кнопки популярных монет; callback: «prefix:тикер»."""
    builder = InlineKeyboardBuilder()
    for ticker in POPULAR:
        builder.button(text=ticker.upper(), callback_data=f"{prefix}:{ticker}")
    builder.adjust(4)
    return builder.as_markup()


def periods_keyboard(coin_id):
    """Выбор периода истории; callback: «hist:id:дней»."""
    builder = InlineKeyboardBuilder()
    for days in HISTORY_PERIODS:
        label = "1 год" if days == 365 else f"{days} дн."
        builder.button(text=label, callback_data=f"hist:{coin_id}:{days}")
    builder.adjust(4)
    return builder.as_markup()


def card_keyboard(coin_id, is_favorite, history_days):
    """Кнопки под карточкой монеты."""
    builder = InlineKeyboardBuilder()
    builder.button(text=f"📈 История ({history_days} дн.)",
                   callback_data=f"hist:{coin_id}:{history_days}")
    if is_favorite:
        builder.button(text="❌ Убрать из избранного",
                       callback_data=f"fav_del:{coin_id}")
    else:
        builder.button(text="⭐ В избранное",
                       callback_data=f"fav_add:{coin_id}")
    builder.adjust(1)
    return builder.as_markup()


def _mark(label, selected):
    return f"{label} ✓" if selected else label


def settings_keyboard(settings):
    """Кнопки настроек; callback: «set:поле:значение»."""
    builder = InlineKeyboardBuilder()
    for code, label in CURRENCY_LABELS:
        builder.button(text=_mark(label, settings.currency == code),
                       callback_data=f"set:currency:{code}")
    for size in TOP_SIZES:
        builder.button(text=_mark(f"Топ {size}", settings.top_n == size),
                       callback_data=f"set:top_n:{size}")
    for days in HISTORY_PERIODS:
        label = "1 год" if days == 365 else f"{days} дн."
        builder.button(
            text=_mark(label, settings.history_days == days),
            callback_data=f"set:history_days:{days}")
    builder.adjust(3, 3, 4)
    return builder.as_markup()

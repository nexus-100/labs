"""Разбор аргументов команд (без aiogram, чтобы можно было тестировать)."""

import re

from bot.api import MAX_HISTORY_DAYS
from bot.errors import InvalidInputError

NUMBER_PATTERN = re.compile(r"\d{1,5}", re.ASCII)
ADD_WORDS = {"add", "+", "добавить", "доб"}
DEL_WORDS = {"del", "remove", "rm", "-", "удалить", "уд"}


def validate_days(days):
    """Проверяет период истории в днях."""
    if not 1 <= days <= MAX_HISTORY_DAYS:
        raise InvalidInputError(
            f"Период — число дней от 1 до {MAX_HISTORY_DAYS}.")
    return days


def parse_history_args(args, default_days):
    """«btc 90» -> («btc», 90); «btc» -> («btc», период по умолчанию).

    Пустой ввод даёт (None, период по умолчанию).
    """
    parts = (args or "").split()
    if not parts:
        return None, default_days
    days = default_days
    if len(parts) > 1 and NUMBER_PATTERN.fullmatch(parts[-1]):
        days = int(parts.pop())
    return " ".join(parts), validate_days(days)


def parse_favorite_args(args):
    """«add btc» -> («add», «btc»); «удалить эфир» -> («del», «эфир»)."""
    parts = (args or "").split()
    usage = "Формат: /fav add btc  или  /fav del btc"
    if len(parts) < 2:
        raise InvalidInputError(usage)
    word = parts[0].lower()
    if word in ADD_WORDS:
        action = "add"
    elif word in DEL_WORDS:
        action = "del"
    else:
        raise InvalidInputError(usage)
    return action, " ".join(parts[1:])

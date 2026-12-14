"""Хранение пользовательских настроек в SQLite."""

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from bot.api import CURRENCIES
from bot.errors import InvalidInputError

TOP_SIZES = (5, 10, 20)
HISTORY_PERIODS = (7, 30, 90, 365)
MAX_FAVORITES = 10

DEFAULT_CURRENCY = "usd"
DEFAULT_TOP = 10
DEFAULT_HISTORY_DAYS = 30


@dataclass(frozen=True)
class Settings:
    """Настройки одного пользователя."""

    currency: str = DEFAULT_CURRENCY
    top_n: int = DEFAULT_TOP
    history_days: int = DEFAULT_HISTORY_DAYS
    favorites: tuple = ()


class SettingsStorage:
    """Настройки пользователей: валюта, размер топа, период, избранное."""

    def __init__(self, path):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        with self._conn:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS users ("
                "user_id INTEGER PRIMARY KEY, "
                "currency TEXT NOT NULL DEFAULT 'usd', "
                "top_n INTEGER NOT NULL DEFAULT 10, "
                "history_days INTEGER NOT NULL DEFAULT 30, "
                "favorites TEXT NOT NULL DEFAULT '[]')")

    def close(self):
        """Закрывает соединение с базой."""
        self._conn.close()

    def get(self, user_id):
        """Настройки пользователя (создаёт запись при первом обращении)."""
        row = self._conn.execute(
            "SELECT currency, top_n, history_days, favorites "
            "FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if row is None:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO users (user_id) VALUES (?)", (user_id,))
            return Settings()
        try:
            favorites = tuple(json.loads(row[3]))
        except ValueError:
            favorites = ()
        return Settings(row[0], row[1], row[2], favorites)

    def update(self, user_id, currency=None, top_n=None, history_days=None):
        """Меняет переданные настройки после проверки значений."""
        if currency is not None and currency not in CURRENCIES:
            raise InvalidInputError("Неизвестная валюта.")
        if top_n is not None and top_n not in TOP_SIZES:
            raise InvalidInputError("Недопустимый размер топа.")
        if history_days is not None and history_days not in HISTORY_PERIODS:
            raise InvalidInputError("Недопустимый период истории.")
        self.get(user_id)       # гарантирует наличие записи
        changes = {"currency": currency, "top_n": top_n,
                   "history_days": history_days}
        changes = {key: value for key, value in changes.items()
                   if value is not None}
        if not changes:
            return self.get(user_id)
        assignments = ", ".join(f"{key} = ?" for key in changes)
        with self._conn:
            self._conn.execute(
                f"UPDATE users SET {assignments} WHERE user_id = ?",
                (*changes.values(), user_id))
        return self.get(user_id)

    def _save_favorites(self, user_id, favorites):
        with self._conn:
            self._conn.execute(
                "UPDATE users SET favorites = ? WHERE user_id = ?",
                (json.dumps(list(favorites)), user_id))

    def add_favorite(self, user_id, coin_id):
        """Добавляет монету в избранное. False, если она уже там."""
        favorites = list(self.get(user_id).favorites)
        if coin_id in favorites:
            return False
        if len(favorites) >= MAX_FAVORITES:
            raise InvalidInputError(
                f"В избранном может быть не больше {MAX_FAVORITES} монет.")
        favorites.append(coin_id)
        self._save_favorites(user_id, favorites)
        return True

    def remove_favorite(self, user_id, coin_id):
        """Убирает монету из избранного. False, если её там не было."""
        favorites = list(self.get(user_id).favorites)
        if coin_id not in favorites:
            return False
        favorites.remove(coin_id)
        self._save_favorites(user_id, favorites)
        return True

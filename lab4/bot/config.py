"""Настройки запуска: токен бота и параметры из .env или окружения."""

import os
import re
from dataclasses import dataclass
from pathlib import Path

from bot.errors import ConfigError

ROOT = Path(__file__).resolve().parent.parent
TOKEN_PATTERN = re.compile(r"^\d+:[\w-]+$")
MAX_CACHE_TTL = 3600


@dataclass(frozen=True)
class Config:
    """Параметры приложения."""

    token: str
    api_key: str = ""           # необязательный ключ Demo API CoinGecko
    db_path: str = str(ROOT / "data" / "bot.db")
    cache_ttl: int = 120        # время жизни кэша ответов API, секунд


def parse_env_text(text):
    """Разбирает содержимое .env: строки КЛЮЧ=значение."""
    values = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip("'\"")
    return values


def read_env_file(path):
    """Читает .env; если файла нет, возвращает пустой словарь."""
    try:
        return parse_env_text(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError) as error:
        raise ConfigError(f"Не удалось прочитать {path}: {error}") from None


def load_config(env=None, env_file=ROOT / ".env"):
    """Собирает Config. Переменные окружения важнее файла .env."""
    values = read_env_file(env_file) if env_file else {}
    values.update(os.environ if env is None else env)

    token = values.get("BOT_TOKEN", "").strip()
    if not token:
        raise ConfigError(
            "Не задан BOT_TOKEN. Создайте файл .env рядом с main.py "
            "и впишите строку BOT_TOKEN=токен_от_BotFather"
        )
    if not TOKEN_PATTERN.match(token):
        raise ConfigError(
            "BOT_TOKEN имеет неверный формат (ожидается 123:ABC)")

    try:
        cache_ttl = int(values.get("CACHE_TTL", Config.cache_ttl))
    except ValueError:
        raise ConfigError("CACHE_TTL должен быть целым числом") from None
    if not 0 <= cache_ttl <= MAX_CACHE_TTL:
        raise ConfigError(f"CACHE_TTL должен быть от 0 до {MAX_CACHE_TTL}")

    return Config(
        token=token,
        api_key=values.get("COINGECKO_API_KEY", "").strip(),
        db_path=values.get("DB_PATH", Config.db_path),
        cache_ttl=cache_ttl,
    )

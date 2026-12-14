"""Запуск бота: настройка, диспетчер, опрос Telegram."""

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BotCommand
from aiogram.utils.token import TokenValidationError

from bot.api import CoinGeckoClient
from bot.config import load_config
from bot.errors import ConfigError
from bot.handlers import router
from bot.storage import SettingsStorage

COMMANDS = (
    ("start", "Начать работу"),
    ("price", "Курс монеты"),
    ("top", "Рейтинг по капитализации"),
    ("history", "График цены"),
    ("favorites", "Избранное"),
    ("settings", "Настройки"),
    ("help", "Справка"),
)


async def main():
    """Создаёт бота и запускает приём сообщений."""
    config = load_config()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    db = SettingsStorage(config.db_path)
    api = CoinGeckoClient(
        api_key=config.api_key, cache_ttl=config.cache_ttl)
    bot = Bot(token=config.token,
              default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dispatcher = Dispatcher(api=api, db=db)
    dispatcher.include_router(router)
    try:
        try:
            await bot.set_my_commands(
                [BotCommand(command=name, description=text)
                 for name, text in COMMANDS])
        except TelegramAPIError as error:
            logging.warning("Не удалось задать список команд: %s", error)
        logging.info("Бот запущен. Остановка: Ctrl+C")
        await dispatcher.start_polling(bot)
    finally:
        db.close()
        await bot.session.close()


def run():
    """Точка входа: понятные сообщения вместо трассировки при сбое запуска."""
    try:
        asyncio.run(main())
    except ConfigError as error:
        print(f"Ошибка настройки: {error}")
    except TokenValidationError:
        print("Ошибка настройки: BOT_TOKEN имеет неверный формат.")
    except KeyboardInterrupt:
        print("Бот остановлен.")

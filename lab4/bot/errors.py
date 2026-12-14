"""Исключения приложения и тексты для пользователя."""


class CryptoBotError(Exception):
    """Базовое исключение бота. Содержит текст для пользователя."""

    default_message = "Произошла ошибка. Попробуйте позже."

    def __init__(self, message=None):
        self.user_message = message or self.default_message
        super().__init__(self.user_message)


class InvalidInputError(CryptoBotError):
    """Пользователь ввёл некорректные данные."""

    default_message = "Некорректный ввод. Проверьте данные и повторите."


class CoinNotFoundError(CryptoBotError):
    """Монета не найдена."""

    default_message = (
        "Монета не найдена. Проверьте название или тикер, "
        "например: btc, eth, solana."
    )


class RateLimitError(CryptoBotError):
    """Превышен лимит запросов к API."""

    default_message = "Слишком много запросов к CoinGecko."

    def __init__(self, retry_after=None):
        message = self.default_message
        if retry_after:
            message += f" Повторите через {retry_after} с."
        else:
            message += " Повторите чуть позже."
        self.retry_after = retry_after
        super().__init__(message)


class ApiUnavailableError(CryptoBotError):
    """Сервис недоступен: сеть, тайм-аут, ошибка сервера."""

    default_message = "Сервис CoinGecko сейчас недоступен. Попробуйте позже."


class ApiDataError(CryptoBotError):
    """Сервис вернул данные в неожиданном виде."""

    default_message = "Сервис вернул неожиданные данные. Попробуйте позже."


class ConfigError(Exception):
    """Ошибка настройки запуска (токен, параметры). Не для пользователя."""

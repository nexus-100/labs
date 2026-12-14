"""Клиент CoinGecko API: курсы, рейтинг, архив цен.

Без ключа CoinGecko разрешает около 5 запросов в минуту, поэтому ответы
кэшируются. Ошибки сети и сервиса превращаются в исключения приложения.
"""

import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone

import requests

from bot.errors import (
    ApiDataError,
    ApiUnavailableError,
    CoinNotFoundError,
    InvalidInputError,
    RateLimitError,
)

BASE_URL = "https://api.coingecko.com/api/v3"
CURRENCIES = ("usd", "eur", "rub")
MAX_HISTORY_DAYS = 365          # столько истории отдаёт бесплатный API
MAX_LIMIT = 50
MAX_CACHE_ITEMS = 200

QUERY_PATTERN = re.compile(r"^[\w .\-]{1,40}$")
COIN_ID_PATTERN = re.compile(r"^[a-z0-9._-]{1,64}$")

# Тикер -> (идентификатор CoinGecko, название).
KNOWN_COINS = {
    "btc": ("bitcoin", "Bitcoin"),
    "eth": ("ethereum", "Ethereum"),
    "usdt": ("tether", "Tether"),
    "bnb": ("binancecoin", "BNB"),
    "xrp": ("ripple", "XRP"),
    "sol": ("solana", "Solana"),
    "usdc": ("usd-coin", "USDC"),
    "trx": ("tron", "TRON"),
    "doge": ("dogecoin", "Dogecoin"),
    "ada": ("cardano", "Cardano"),
    "ton": ("the-open-network", "Toncoin"),
    "ltc": ("litecoin", "Litecoin"),
    "dot": ("polkadot", "Polkadot"),
    "link": ("chainlink", "Chainlink"),
    "avax": ("avalanche-2", "Avalanche"),
}
# Монеты на кнопках быстрого выбора.
POPULAR = ("btc", "eth", "sol", "bnb", "xrp", "ton", "doge", "ada")
# Русские названия, которые пользователи вводят чаще всего.
ALIASES = {
    "биткоин": "btc", "биткойн": "btc", "эфир": "eth", "эфириум": "eth",
    "солана": "sol", "рипл": "xrp", "догикоин": "doge", "тон": "ton",
    "лайткоин": "ltc", "кардано": "ada", "тезер": "usdt",
}


@dataclass(frozen=True)
class CoinInfo:
    """Монета: идентификатор CoinGecko, тикер и название."""

    id: str
    symbol: str
    name: str


@dataclass(frozen=True)
class MarketRow:
    """Строка рыночных данных о монете."""

    id: str
    symbol: str
    name: str
    rank: int
    price: float
    change_24h: float
    market_cap: float
    high_24h: float
    low_24h: float


def _build_lookup():
    """Словарь быстрого поиска: тикер, id, название, русское имя."""
    lookup = {}
    for ticker, (coin_id, name) in KNOWN_COINS.items():
        coin = CoinInfo(coin_id, ticker.upper(), name)
        for key in (ticker, coin_id, name.lower()):
            lookup[key] = coin
    for alias, ticker in ALIASES.items():
        lookup[alias] = lookup[ticker]
    return lookup


_LOOKUP = _build_lookup()
_BY_ID = {coin.id: coin for coin in _LOOKUP.values()}


def coin_title(coin_id):
    """Красивое название по id: «Bitcoin (BTC)» или «Some Coin»."""
    coin = _BY_ID.get(coin_id)
    if coin:
        return f"{coin.name} ({coin.symbol})"
    return coin_id.replace("-", " ").title()


def _optional_float(value):
    """Число или None, если данных нет."""
    return None if value is None else float(value)


class CoinGeckoClient:
    """Работа с API CoinGecko через requests с кэшем ответов."""

    def __init__(self, api_key="", session=None, timeout=10,
                 cache_ttl=120, clock=time.monotonic):
        self.session = session or requests.Session()
        self.timeout = timeout
        self.cache_ttl = cache_ttl
        self._clock = clock
        self._cache = {}
        self.headers = {"Accept": "application/json"}
        if api_key:
            self.headers["x-cg-demo-api-key"] = api_key

    # ---------- низкий уровень ----------

    def clear_cache(self):
        """Очищает кэш ответов."""
        self._cache.clear()

    def _request(self, path, params):
        """GET-запрос с кэшем; возвращает разобранный JSON."""
        key = (path, tuple(sorted(params.items())))
        cached = self._cache.get(key)
        if cached and self._clock() - cached[0] < self.cache_ttl:
            return cached[1]
        try:
            response = self.session.get(
                BASE_URL + path, params=params, headers=self.headers,
                timeout=self.timeout)
        except requests.exceptions.Timeout:
            raise ApiUnavailableError(
                "CoinGecko не отвечает. Попробуйте позже.") from None
        except requests.exceptions.RequestException:
            raise ApiUnavailableError() from None
        self._check_status(response)
        try:
            data = response.json()
        except ValueError:
            raise ApiDataError() from None
        if len(self._cache) >= MAX_CACHE_ITEMS:
            self._cache.clear()
        self._cache[key] = (self._clock(), data)
        return data

    @staticmethod
    def _check_status(response):
        """Преобразует HTTP-коды ошибок в исключения приложения."""
        code = response.status_code
        if code == 429:
            retry = response.headers.get("Retry-After", "")
            raise RateLimitError(int(retry) if retry.isdigit() else None)
        if code == 404:
            raise CoinNotFoundError()
        if code in (401, 403):
            raise ApiUnavailableError(
                "Доступ к API отклонён. Проверьте COINGECKO_API_KEY.")
        if code >= 500:
            raise ApiUnavailableError()
        if code >= 400:
            raise ApiDataError(f"Запрос отклонён сервисом (код {code}).")

    # ---------- проверка параметров ----------

    @staticmethod
    def check_currency(currency):
        """Проверяет код валюты."""
        currency = str(currency).lower()
        if currency not in CURRENCIES:
            names = ", ".join(code.upper() for code in CURRENCIES)
            raise InvalidInputError(f"Доступные валюты: {names}")
        return currency

    @staticmethod
    def check_coin_id(coin_id):
        """Проверяет идентификатор монеты (он попадает в адрес запроса)."""
        if not isinstance(coin_id, str) or not COIN_ID_PATTERN.match(coin_id):
            raise InvalidInputError("Некорректный идентификатор монеты.")
        return coin_id

    # ---------- методы API ----------

    def resolve_coin(self, query):
        """Находит монету по тикеру, id или названию."""
        text = " ".join(str(query).split())
        if not text or not QUERY_PATTERN.match(text):
            raise InvalidInputError(
                "Введите название или тикер монеты, например: btc, ethereum.")
        key = text.lower()
        if key in _LOOKUP:
            return _LOOKUP[key]

        data = self._request("/search", {"query": text})
        coins = data.get("coins") if isinstance(data, dict) else None
        if not isinstance(coins, list):
            raise ApiDataError()
        if not coins:
            raise CoinNotFoundError(
                f"Монета «{text}» не найдена. Попробуйте тикер или "
                "английское название.")
        # Результаты отсортированы по капитализации; точное совпадение важнее.
        exact = [
            item for item in coins if isinstance(item, dict) and key in (
                str(item.get("symbol", "")).lower(),
                str(item.get("id", "")).lower(),
                str(item.get("name", "")).lower())
        ]
        chosen = (exact or coins)[0]
        try:
            return CoinInfo(
                chosen["id"], str(chosen["symbol"]).upper(), chosen["name"])
        except (KeyError, TypeError):
            raise ApiDataError() from None

    def get_markets(self, currency, ids=None, limit=10):
        """Рыночные данные: по списку id или топ по капитализации."""
        currency = self.check_currency(currency)
        params = {"vs_currency": currency, "order": "market_cap_desc",
                  "page": 1, "sparkline": "false"}
        if ids:
            ids = [self.check_coin_id(coin_id) for coin_id in ids]
            params["ids"] = ",".join(ids)
            params["per_page"] = len(ids)
        else:
            if not 1 <= limit <= MAX_LIMIT:
                raise InvalidInputError(
                    f"Размер списка: от 1 до {MAX_LIMIT}.")
            params["per_page"] = limit
        data = self._request("/coins/markets", params)
        if not isinstance(data, list):
            raise ApiDataError()
        rows = [self._parse_row(item) for item in data]
        if ids:
            if not rows:
                raise CoinNotFoundError()
            order = {coin_id: index for index, coin_id in enumerate(ids)}
            rows.sort(key=lambda row: order.get(row.id, len(order)))
        return rows

    @staticmethod
    def _parse_row(item):
        """Преобразует элемент ответа /coins/markets в MarketRow."""
        try:
            if item["current_price"] is None:
                raise ApiDataError()
            return MarketRow(
                id=item["id"],
                symbol=str(item["symbol"]).upper(),
                name=item["name"],
                rank=item.get("market_cap_rank"),
                price=float(item["current_price"]),
                change_24h=_optional_float(
                    item.get("price_change_percentage_24h")),
                market_cap=_optional_float(item.get("market_cap")),
                high_24h=_optional_float(item.get("high_24h")),
                low_24h=_optional_float(item.get("low_24h")),
            )
        except (KeyError, TypeError, ValueError, AttributeError):
            raise ApiDataError() from None

    def get_history(self, coin_id, currency, days):
        """Архив цен: список пар (дата UTC, цена)."""
        coin_id = self.check_coin_id(coin_id)
        currency = self.check_currency(currency)
        if not isinstance(days, int) or not 1 <= days <= MAX_HISTORY_DAYS:
            raise InvalidInputError(
                f"Период — число дней от 1 до {MAX_HISTORY_DAYS}.")
        data = self._request(
            f"/coins/{coin_id}/market_chart",
            {"vs_currency": currency, "days": days})
        try:
            raw = data["prices"]
            points = [
                (datetime.fromtimestamp(stamp / 1000, tz=timezone.utc),
                 float(price))
                for stamp, price in raw
            ]
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            raise ApiDataError() from None
        if len(points) < 2:
            raise ApiDataError("Для этой монеты слишком мало данных.")
        return points

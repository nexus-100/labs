"""Заглушки сети для тестов."""


class FakeResponse:
    """Ответ requests: код, заголовки и JSON (или ошибка разбора)."""

    def __init__(self, data=None, status=200, headers=None, bad_json=False):
        self.status_code = status
        self.headers = headers or {}
        self._data = data
        self._bad_json = bad_json

    def json(self):
        if self._bad_json:
            raise ValueError("not json")
        return self._data


class FakeSession:
    """Очередь заранее заданных ответов; запоминает запросы."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append(
            {"url": url, "params": params, "headers": headers,
             "timeout": timeout})
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeClock:
    """Управляемое время для проверки кэша."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def market_item(coin_id="bitcoin", symbol="btc", name="Bitcoin", price=67000.5,
                change=1.5, rank=1, cap=1.3e12, high=68000, low=66000):
    """Элемент ответа /coins/markets."""
    return {
        "id": coin_id, "symbol": symbol, "name": name,
        "current_price": price, "price_change_percentage_24h": change,
        "market_cap_rank": rank, "market_cap": cap,
        "high_24h": high, "low_24h": low,
    }

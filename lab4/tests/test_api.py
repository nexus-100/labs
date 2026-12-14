"""Тесты клиента CoinGecko (сеть заменена заглушками)."""

import unittest

import requests

from bot.api import CoinGeckoClient, coin_title
from bot.errors import (
    ApiDataError,
    ApiUnavailableError,
    CoinNotFoundError,
    InvalidInputError,
    RateLimitError,
)
from tests.helpers import FakeClock, FakeResponse, FakeSession, market_item


def make_client(*responses, **kwargs):
    session = FakeSession(*responses)
    return CoinGeckoClient(session=session, **kwargs), session


class TestResolveCoin(unittest.TestCase):
    def test_known_ticker_without_network(self):
        client, session = make_client()
        coin = client.resolve_coin("BTC")
        self.assertEqual((coin.id, coin.symbol), ("bitcoin", "BTC"))
        self.assertEqual(session.calls, [])

    def test_known_by_id_name_and_russian_alias(self):
        client, _ = make_client()
        for text in ("bitcoin", "Bitcoin", "  биткоин ", "эфир"):
            with self.subTest(text=text):
                self.assertIn(
                    client.resolve_coin(text).id, ("bitcoin", "ethereum"))

    def test_search_picks_exact_symbol_match(self):
        data = {"coins": [
            {"id": "pepe-fork", "name": "Pepe Fork", "symbol": "PEPEF"},
            {"id": "pepe", "name": "Pepe", "symbol": "PEPE"},
        ]}
        client, session = make_client(FakeResponse(data))
        coin = client.resolve_coin("pepe")
        self.assertEqual(coin.id, "pepe")
        self.assertEqual(session.calls[0]["params"], {"query": "pepe"})

    def test_search_without_exact_takes_first(self):
        data = {"coins": [{"id": "aave", "name": "Aave", "symbol": "AAVE"}]}
        client, _ = make_client(FakeResponse(data))
        self.assertEqual(client.resolve_coin("aav").id, "aave")

    def test_nothing_found(self):
        client, _ = make_client(FakeResponse({"coins": []}))
        with self.assertRaises(CoinNotFoundError):
            client.resolve_coin("zzzzzz")

    def test_bad_search_payload(self):
        for payload in ({"coins": "x"}, [], {"coins": [{"id": "a"}]}):
            with self.subTest(payload=payload):
                client, _ = make_client(FakeResponse(payload))
                with self.assertRaises(ApiDataError):
                    client.resolve_coin("zzz")

    def test_invalid_query(self):
        client, session = make_client()
        for text in ("", "   ", "a/b", "x" * 41, "btc;drop", "<b>"):
            with self.subTest(text=text):
                with self.assertRaises(InvalidInputError):
                    client.resolve_coin(text)
        self.assertEqual(session.calls, [])


class TestGetMarkets(unittest.TestCase):
    def test_by_ids_parses_rows(self):
        client, session = make_client(FakeResponse([market_item()]))
        rows = client.get_markets("usd", ["bitcoin"])
        self.assertEqual(rows[0].symbol, "BTC")
        self.assertEqual(rows[0].price, 67000.5)
        params = session.calls[0]["params"]
        self.assertEqual(params["ids"], "bitcoin")
        self.assertEqual(params["vs_currency"], "usd")
        self.assertTrue(session.calls[0]["url"].endswith("/coins/markets"))

    def test_rows_follow_requested_order(self):
        data = [market_item("bitcoin"), market_item("ethereum", "eth", "E")]
        client, _ = make_client(FakeResponse(data))
        rows = client.get_markets("usd", ["ethereum", "bitcoin"])
        self.assertEqual([r.id for r in rows], ["ethereum", "bitcoin"])

    def test_top_list(self):
        client, session = make_client(FakeResponse([market_item()] * 3))
        rows = client.get_markets("eur", limit=3)
        self.assertEqual(len(rows), 3)
        self.assertEqual(session.calls[0]["params"]["per_page"], 3)
        self.assertNotIn("ids", session.calls[0]["params"])

    def test_empty_result_for_ids_means_not_found(self):
        client, _ = make_client(FakeResponse([]))
        with self.assertRaises(CoinNotFoundError):
            client.get_markets("usd", ["nope"])

    def test_missing_optional_fields_allowed(self):
        item = market_item(change=None, cap=None, high=None, low=None,
                           rank=None)
        client, _ = make_client(FakeResponse([item]))
        row = client.get_markets("usd", ["bitcoin"])[0]
        self.assertIsNone(row.change_24h)
        self.assertIsNone(row.market_cap)

    def test_broken_items(self):
        for payload in ({"a": 1}, [{"id": "x"}],
                        [market_item(price=None)], ["str"]):
            with self.subTest(payload=payload):
                client, _ = make_client(FakeResponse(payload))
                with self.assertRaises(ApiDataError):
                    client.get_markets("usd", ["bitcoin"])

    def test_validation(self):
        client, session = make_client()
        with self.assertRaises(InvalidInputError):
            client.get_markets("gbp", ["bitcoin"])
        with self.assertRaises(InvalidInputError):
            client.get_markets("usd", limit=0)
        with self.assertRaises(InvalidInputError):
            client.get_markets("usd", limit=500)
        with self.assertRaises(InvalidInputError):
            client.get_markets("usd", ["bit/coin"])
        self.assertEqual(session.calls, [])


class TestGetHistory(unittest.TestCase):
    PRICES = {"prices": [[1700000000000, 100.0], [1700086400000, 110.5]]}

    def test_points(self):
        client, session = make_client(FakeResponse(self.PRICES))
        points = client.get_history("bitcoin", "usd", 7)
        self.assertEqual(len(points), 2)
        self.assertEqual(points[1][1], 110.5)
        self.assertEqual(points[0][0].year, 2023)
        self.assertTrue(
            session.calls[0]["url"].endswith("/coins/bitcoin/market_chart"))
        self.assertEqual(session.calls[0]["params"]["days"], 7)

    def test_days_validation(self):
        client, _ = make_client()
        for days in (0, 366, -5, "7", 7.5):
            with self.subTest(days=days):
                with self.assertRaises(InvalidInputError):
                    client.get_history("bitcoin", "usd", days)

    def test_coin_id_validation_blocks_path_injection(self):
        client, session = make_client()
        for coin_id in ("../x", "a b", "", "bitcoin/ohlc", None):
            with self.subTest(coin_id=coin_id):
                with self.assertRaises(InvalidInputError):
                    client.get_history(coin_id, "usd", 7)
        self.assertEqual(session.calls, [])

    def test_bad_payloads(self):
        for payload in ({}, {"prices": "x"}, {"prices": [[1, "a"]]},
                        {"prices": [[1700000000000, 1.0]]}, [1, 2]):
            with self.subTest(payload=payload):
                client, _ = make_client(FakeResponse(payload))
                with self.assertRaises(ApiDataError):
                    client.get_history("bitcoin", "usd", 7)


class TestErrors(unittest.TestCase):
    def check(self, response, error_type):
        client, _ = make_client(response)
        with self.assertRaises(error_type) as ctx:
            client.get_markets("usd", ["bitcoin"])
        return ctx.exception

    def test_rate_limit_with_retry_after(self):
        error = self.check(
            FakeResponse(status=429, headers={"Retry-After": "30"}),
            RateLimitError)
        self.assertEqual(error.retry_after, 30)
        self.assertIn("30 с", error.user_message)

    def test_rate_limit_without_header(self):
        error = self.check(FakeResponse(status=429), RateLimitError)
        self.assertIsNone(error.retry_after)

    def test_http_codes(self):
        self.check(FakeResponse(status=404), CoinNotFoundError)
        self.check(FakeResponse(status=401), ApiUnavailableError)
        self.check(FakeResponse(status=403), ApiUnavailableError)
        self.check(FakeResponse(status=500), ApiUnavailableError)
        self.check(FakeResponse(status=503), ApiUnavailableError)
        self.check(FakeResponse(status=400), ApiDataError)

    def test_network_errors(self):
        self.check(requests.exceptions.Timeout("t"), ApiUnavailableError)
        self.check(requests.exceptions.ConnectionError("c"),
                   ApiUnavailableError)
        self.check(requests.exceptions.RequestException("r"),
                   ApiUnavailableError)

    def test_invalid_json(self):
        self.check(FakeResponse(bad_json=True), ApiDataError)

    def test_failed_requests_are_not_cached(self):
        client, session = make_client(
            FakeResponse(status=500), FakeResponse([market_item()]))
        with self.assertRaises(ApiUnavailableError):
            client.get_markets("usd", ["bitcoin"])
        self.assertEqual(len(client.get_markets("usd", ["bitcoin"])), 1)
        self.assertEqual(len(session.calls), 2)


class TestCacheAndHeaders(unittest.TestCase):
    def test_second_call_uses_cache(self):
        client, session = make_client(FakeResponse([market_item()]))
        client.get_markets("usd", ["bitcoin"])
        client.get_markets("usd", ["bitcoin"])
        self.assertEqual(len(session.calls), 1)

    def test_cache_expires(self):
        clock = FakeClock()
        client, session = make_client(
            FakeResponse([market_item()]), FakeResponse([market_item()]),
            cache_ttl=60, clock=clock)
        client.get_markets("usd", ["bitcoin"])
        clock.now += 59
        client.get_markets("usd", ["bitcoin"])
        self.assertEqual(len(session.calls), 1)
        clock.now += 2
        client.get_markets("usd", ["bitcoin"])
        self.assertEqual(len(session.calls), 2)

    def test_different_params_not_shared(self):
        client, session = make_client(
            FakeResponse([market_item()]), FakeResponse([market_item()]))
        client.get_markets("usd", ["bitcoin"])
        client.get_markets("eur", ["bitcoin"])
        self.assertEqual(len(session.calls), 2)

    def test_clear_cache(self):
        client, session = make_client(
            FakeResponse([market_item()]), FakeResponse([market_item()]))
        client.get_markets("usd", ["bitcoin"])
        client.clear_cache()
        client.get_markets("usd", ["bitcoin"])
        self.assertEqual(len(session.calls), 2)

    def test_zero_ttl_disables_cache(self):
        client, session = make_client(
            FakeResponse([market_item()]), FakeResponse([market_item()]),
            cache_ttl=0)
        client.get_markets("usd", ["bitcoin"])
        client.get_markets("usd", ["bitcoin"])
        self.assertEqual(len(session.calls), 2)

    def test_api_key_header_only_when_given(self):
        client, _ = make_client()
        self.assertNotIn("x-cg-demo-api-key", client.headers)
        keyed = CoinGeckoClient(api_key="KEY", session=FakeSession())
        self.assertEqual(keyed.headers["x-cg-demo-api-key"], "KEY")

    def test_timeout_is_passed(self):
        client, session = make_client(
            FakeResponse([market_item()]), timeout=7)
        client.get_markets("usd", ["bitcoin"])
        self.assertEqual(session.calls[0]["timeout"], 7)


class TestCoinTitle(unittest.TestCase):
    def test_known_and_unknown(self):
        self.assertEqual(coin_title("bitcoin"), "Bitcoin (BTC)")
        self.assertEqual(coin_title("some-new-coin"), "Some New Coin")


if __name__ == "__main__":
    unittest.main()

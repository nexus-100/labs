"""Тесты оформления сообщений."""

import unittest
from datetime import datetime, timezone

from bot.api import MarketRow
from bot.formatting import (
    format_big_number,
    format_change,
    format_favorites,
    format_history_summary,
    format_market_card,
    format_price,
    format_settings,
    format_top,
)
from bot.storage import Settings


def row(**kwargs):
    base = dict(id="bitcoin", symbol="BTC", name="Bitcoin", rank=1,
                price=67123.456, change_24h=1.234, market_cap=1.3e12,
                high_24h=68000.0, low_24h=66000.0)
    base.update(kwargs)
    return MarketRow(**base)


class TestFormatPrice(unittest.TestCase):
    def test_large_values_have_separators(self):
        self.assertEqual(format_price(67123.456, "usd"), "$67 123.46")

    def test_small_values_keep_precision(self):
        self.assertEqual(format_price(0.5, "usd"), "$0.5000")
        self.assertEqual(format_price(0.00001234, "usd"), "$0.00001234")

    def test_zero(self):
        self.assertEqual(format_price(0, "usd"), "$0.00")

    def test_currency_symbols(self):
        self.assertEqual(format_price(10, "eur"), "€10.00")
        self.assertEqual(format_price(10, "rub"), "10.00 ₽")


class TestFormatChange(unittest.TestCase):
    def test_directions(self):
        self.assertEqual(format_change(1.234), "▲ +1.23%")
        self.assertEqual(format_change(-0.5), "▼ -0.50%")
        self.assertEqual(format_change(0), "▬ +0.00%")

    def test_missing(self):
        self.assertEqual(format_change(None), "н/д")


class TestBigNumber(unittest.TestCase):
    def test_units(self):
        self.assertEqual(format_big_number(1.32e12, "usd"), "$1.32 трлн")
        self.assertEqual(format_big_number(4.5e11, "rub"), "450.00 млрд ₽")
        self.assertEqual(format_big_number(2.5e6, "eur"), "€2.50 млн")

    def test_small_and_missing(self):
        self.assertEqual(format_big_number(5000, "usd"), "$5 000.00")
        self.assertEqual(format_big_number(None, "usd"), "н/д")


class TestMessages(unittest.TestCase):
    def test_card_contains_main_facts(self):
        text = format_market_card(row(), "usd")
        for part in ("Bitcoin (BTC)", "#1", "$67 123.46", "▲ +1.23%",
                     "$1.30 трлн", "CoinGecko"):
            self.assertIn(part, text)

    def test_card_without_optional_data(self):
        text = format_market_card(
            row(rank=None, change_24h=None, market_cap=None,
                high_24h=None, low_24h=None), "usd")
        self.assertIn("н/д", text)
        self.assertNotIn("Мин / макс", text)

    def test_html_in_names_is_escaped(self):
        text = format_market_card(row(name="<b>Evil</b>&"), "usd")
        self.assertNotIn("<b>Evil</b>", text)
        self.assertIn("&lt;b&gt;Evil", text)

    def test_top_numbering(self):
        rows = [row(symbol="BTC"), row(symbol="ETH", price=3000)]
        text = format_top(rows, "usd")
        self.assertIn("Топ-2", text)
        self.assertIn("1. <b>BTC</b>", text)
        self.assertIn("2. <b>ETH</b>", text)

    def test_favorites(self):
        text = format_favorites([row()], "eur")
        self.assertIn("Избранное", text)
        self.assertIn("EUR", text)

    def test_settings_text(self):
        text = format_settings(Settings("rub", 5, 90, ("bitcoin",)))
        for part in ("RUB", "топ 5", "90 дн.", "<b>1</b>"):
            self.assertIn(part, text)


class TestHistorySummary(unittest.TestCase):
    POINTS = [
        (datetime(2026, 1, 1, tzinfo=timezone.utc), 100.0),
        (datetime(2026, 1, 2, tzinfo=timezone.utc), 150.0),
        (datetime(2026, 1, 3, tzinfo=timezone.utc), 50.0),
        (datetime(2026, 1, 4, tzinfo=timezone.utc), 120.0),
    ]

    def test_summary(self):
        text = format_history_summary("Bitcoin (BTC)", self.POINTS, "usd", 30)
        self.assertIn("Начало: $100.00", text)
        self.assertIn("Сейчас: $120.00", text)
        self.assertIn("Минимум: $50.00 (03.01.2026)", text)
        self.assertIn("Максимум: $150.00 (02.01.2026)", text)
        self.assertIn("▲ +20.00%", text)

    def test_zero_first_price_does_not_crash(self):
        points = [(self.POINTS[0][0], 0.0), (self.POINTS[1][0], 1.0)]
        text = format_history_summary("X", points, "usd", 7)
        self.assertIn("н/д", text)


if __name__ == "__main__":
    unittest.main()

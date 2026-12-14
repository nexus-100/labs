"""Тесты настроек запуска, разбора аргументов и графика."""

import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from bot.charts import render_history_chart
from bot.config import load_config, parse_env_text
from bot.errors import ApiDataError, ConfigError, InvalidInputError
from bot.parsing import parse_favorite_args, parse_history_args

TOKEN = "123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ"


class TestConfig(unittest.TestCase):
    def test_parse_env_text(self):
        text = "# comment\nBOT_TOKEN = 'abc'\n\nX=\"1\"\nbroken line\nY=a=b\n"
        self.assertEqual(
            parse_env_text(text), {"BOT_TOKEN": "abc", "X": "1", "Y": "a=b"})

    def test_minimal_config(self):
        config = load_config({"BOT_TOKEN": TOKEN}, env_file=None)
        self.assertEqual(config.token, TOKEN)
        self.assertEqual(config.cache_ttl, 120)
        self.assertEqual(config.api_key, "")

    def test_all_values(self):
        config = load_config(
            {"BOT_TOKEN": TOKEN, "COINGECKO_API_KEY": " k ",
             "CACHE_TTL": "30", "DB_PATH": "x.db"}, env_file=None)
        self.assertEqual(
            (config.api_key, config.cache_ttl, config.db_path),
            ("k", 30, "x.db"))

    def test_missing_token(self):
        for env in ({}, {"BOT_TOKEN": "  "}):
            with self.subTest(env=env):
                with self.assertRaises(ConfigError):
                    load_config(env, env_file=None)

    def test_bad_values(self):
        for env in ({"BOT_TOKEN": "no-colon"},
                    {"BOT_TOKEN": TOKEN, "CACHE_TTL": "abc"},
                    {"BOT_TOKEN": TOKEN, "CACHE_TTL": "-1"},
                    {"BOT_TOKEN": TOKEN, "CACHE_TTL": "99999"}):
            with self.subTest(env=env):
                with self.assertRaises(ConfigError):
                    load_config(env, env_file=None)

    def test_env_file_and_priority(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, ".env")
            with open(path, "w", encoding="utf-8") as file:
                file.write(f"BOT_TOKEN={TOKEN}\nCACHE_TTL=10\n")
            self.assertEqual(
                load_config({}, env_file=path).cache_ttl, 10)
            overridden = load_config({"CACHE_TTL": "20"}, env_file=path)
            self.assertEqual(overridden.cache_ttl, 20)

    def test_missing_env_file_is_ok(self):
        config = load_config({"BOT_TOKEN": TOKEN}, env_file="/no/such/.env")
        self.assertEqual(config.token, TOKEN)


class TestParsing(unittest.TestCase):
    def test_history_args(self):
        self.assertEqual(parse_history_args("btc 90", 30), ("btc", 90))
        self.assertEqual(parse_history_args("btc", 30), ("btc", 30))
        self.assertEqual(parse_history_args("", 7), (None, 7))
        self.assertEqual(parse_history_args(None, 7), (None, 7))
        self.assertEqual(
            parse_history_args("the open network 14", 30),
            ("the open network", 14))

    def test_history_number_only_is_a_name(self):
        self.assertEqual(parse_history_args("90", 30), ("90", 30))

    def test_history_days_out_of_range(self):
        for text in ("btc 0", "btc 366", "btc 99999"):
            with self.subTest(text=text):
                with self.assertRaises(InvalidInputError):
                    parse_history_args(text, 30)

    def test_favorite_args(self):
        self.assertEqual(parse_favorite_args("add btc"), ("add", "btc"))
        self.assertEqual(parse_favorite_args("DEL eth"), ("del", "eth"))
        self.assertEqual(
            parse_favorite_args("удалить эфир"), ("del", "эфир"))
        self.assertEqual(
            parse_favorite_args("+ the open network"),
            ("add", "the open network"))

    def test_favorite_args_invalid(self):
        for text in (None, "", "add", "btc", "oops btc"):
            with self.subTest(text=text):
                with self.assertRaises(InvalidInputError):
                    parse_favorite_args(text)


class TestChart(unittest.TestCase):
    def points(self, count):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        return [(start + timedelta(days=i), 100 + i * 2.5)
                for i in range(count)]

    def test_returns_png(self):
        image = render_history_chart(self.points(30), "Bitcoin", "usd")
        self.assertTrue(image.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertGreater(len(image), 5000)

    def test_flat_series(self):
        points = [(p[0], 5.0) for p in self.points(10)]
        self.assertTrue(
            render_history_chart(points, "Flat", "eur").startswith(b"\x89PNG"))

    def test_too_few_points(self):
        for count in (0, 1):
            with self.subTest(count=count):
                with self.assertRaises(ApiDataError):
                    render_history_chart(self.points(count), "x", "usd")


if __name__ == "__main__":
    unittest.main()

"""Тесты хранилища настроек."""

import os
import tempfile
import unittest

from bot.errors import InvalidInputError
from bot.storage import MAX_FAVORITES, Settings, SettingsStorage


class TestSettingsStorage(unittest.TestCase):
    def setUp(self):
        self.db = SettingsStorage(":memory:")
        self.addCleanup(self.db.close)

    def test_defaults_for_new_user(self):
        self.assertEqual(self.db.get(1), Settings())

    def test_update_each_field(self):
        self.db.update(1, currency="rub")
        self.db.update(1, top_n=20)
        settings = self.db.update(1, history_days=90)
        self.assertEqual(
            (settings.currency, settings.top_n, settings.history_days),
            ("rub", 20, 90))

    def test_update_several_fields_at_once(self):
        settings = self.db.update(1, currency="eur", top_n=5)
        self.assertEqual((settings.currency, settings.top_n), ("eur", 5))

    def test_update_nothing_returns_current(self):
        self.assertEqual(self.db.update(1), Settings())

    def test_users_are_independent(self):
        self.db.update(1, currency="eur")
        self.assertEqual(self.db.get(2).currency, "usd")

    def test_invalid_values_rejected_and_not_saved(self):
        for kwargs in ({"currency": "gbp"}, {"top_n": 7},
                       {"history_days": 15}, {"currency": "usd; DROP"}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(InvalidInputError):
                    self.db.update(1, **kwargs)
        self.assertEqual(self.db.get(1), Settings())

    def test_favorites_add_remove(self):
        self.assertTrue(self.db.add_favorite(1, "bitcoin"))
        self.assertTrue(self.db.add_favorite(1, "ethereum"))
        self.assertEqual(self.db.get(1).favorites, ("bitcoin", "ethereum"))
        self.assertTrue(self.db.remove_favorite(1, "bitcoin"))
        self.assertEqual(self.db.get(1).favorites, ("ethereum",))

    def test_duplicate_and_missing_favorites(self):
        self.db.add_favorite(1, "bitcoin")
        self.assertFalse(self.db.add_favorite(1, "bitcoin"))
        self.assertFalse(self.db.remove_favorite(1, "dogecoin"))
        self.assertEqual(self.db.get(1).favorites, ("bitcoin",))

    def test_favorites_limit(self):
        for number in range(MAX_FAVORITES):
            self.db.add_favorite(1, f"coin{number}")
        with self.assertRaises(InvalidInputError):
            self.db.add_favorite(1, "one-more")
        self.assertEqual(len(self.db.get(1).favorites), MAX_FAVORITES)

    def test_settings_survive_reopen(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "sub", "bot.db")
            first = SettingsStorage(path)
            first.update(7, currency="eur", history_days=7)
            first.add_favorite(7, "solana")
            first.close()
            second = SettingsStorage(path)
            settings = second.get(7)
            second.close()
        self.assertEqual(settings.currency, "eur")
        self.assertEqual(settings.history_days, 7)
        self.assertEqual(settings.favorites, ("solana",))

    def test_corrupted_favorites_do_not_crash(self):
        self.db.get(1)
        self.db._conn.execute(
            "UPDATE users SET favorites = 'not json' WHERE user_id = 1")
        self.assertEqual(self.db.get(1).favorites, ())


if __name__ == "__main__":
    unittest.main()

"""Тесты анализа данных (на искусственных данных; нужны pandas и scipy)."""

import importlib.util
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bot.errors import RateLimitError

HAS_LIBS = all(importlib.util.find_spec(name)
               for name in ("pandas", "numpy", "scipy"))

if HAS_LIBS:
    import numpy as np
    import pandas as pd
    from analysis import analyze


def synthetic_prices(rows=120, coins=("a", "b", "c"), seed=3):
    rng = np.random.default_rng(seed)
    common = rng.standard_normal(rows) * 0.02
    data = {}
    for coin in coins:
        returns = 0.8 * common + 0.01 * rng.standard_normal(rows)
        data[coin] = 100 * np.exp(np.cumsum(returns))
    index = pd.date_range("2026-01-01", periods=rows, freq="D")
    table = pd.DataFrame(data, index=index)
    table.index.name = "date"
    return table


@unittest.skipUnless(HAS_LIBS, "нужны pandas, numpy, scipy")
class TestPrepare(unittest.TestCase):
    def test_returns_are_log_differences(self):
        prices, returns, gaps = analyze.prepare(synthetic_prices())
        self.assertEqual(gaps, 0)
        self.assertEqual(len(returns), len(prices) - 1)
        expected = np.log(prices["a"].iloc[1] / prices["a"].iloc[0])
        self.assertAlmostEqual(returns["a"].iloc[0], expected)

    def test_short_gaps_are_interpolated(self):
        table = synthetic_prices()
        table.iloc[10:12, 0] = np.nan
        prices, _, gaps = analyze.prepare(table)
        self.assertEqual(gaps, 2)
        self.assertFalse(prices.isna().any().any())
        self.assertEqual(len(prices), len(table))

    def test_missing_days_in_index_are_found(self):
        table = synthetic_prices().drop(synthetic_prices().index[[20, 21]])
        prices, _, gaps = analyze.prepare(table)
        self.assertEqual(gaps, 6)           # 2 дня x 3 монеты
        self.assertEqual(len(prices), 120)

    def test_duplicates_and_unsorted_input(self):
        table = synthetic_prices()
        messy = pd.concat([table.iloc[::-1], table.iloc[:3]])
        prices, _, _ = analyze.prepare(messy)
        self.assertEqual(len(prices), len(table))
        self.assertTrue(prices.index.is_monotonic_increasing)

    def test_non_positive_prices_removed(self):
        table = synthetic_prices()
        table.iloc[5, 1] = 0
        prices, _, _ = analyze.prepare(table)
        self.assertTrue((prices > 0).all().all())

    def test_too_little_data(self):
        with self.assertRaises(ValueError):
            analyze.prepare(synthetic_prices(rows=analyze.MIN_ROWS - 5))

    def test_summary_columns(self):
        _, returns, _ = analyze.prepare(synthetic_prices())
        summary = analyze.returns_summary(returns)
        self.assertEqual(list(summary.index), ["a", "b", "c"])
        self.assertIn("эксцесс", summary.columns)


@unittest.skipUnless(HAS_LIBS, "нужны pandas, numpy, scipy")
class TestHypotheses(unittest.TestCase):
    def test_correlated_series_reject_h0(self):
        _, returns, _ = analyze.prepare(synthetic_prices())
        result = analyze.test_correlation(returns["a"], returns["b"])
        self.assertGreater(result["pearson_r"], 0.6)
        self.assertLess(result["pearson_p"], analyze.ALPHA)
        self.assertTrue(result["reject"])
        self.assertAlmostEqual(result["pandas_r"], result["pearson_r"])

    def test_independent_series_keep_h0(self):
        rng = np.random.default_rng(5)
        first = pd.Series(rng.standard_normal(300))
        second = pd.Series(rng.standard_normal(300))
        self.assertFalse(analyze.test_correlation(first, second)["reject"])

    def test_normal_sample_keeps_h0(self):
        rng = np.random.default_rng(1)
        series = pd.Series(rng.standard_normal(500))
        self.assertFalse(analyze.test_normality(series)["reject"])

    def test_heavy_tails_reject_normality(self):
        rng = np.random.default_rng(1)
        series = pd.Series(rng.standard_t(2, 500))
        result = analyze.test_normality(series)
        self.assertTrue(result["reject"])
        self.assertGreater(result["kurt"], 3)

    def test_mean_zero(self):
        rng = np.random.default_rng(2)
        centered = pd.Series(rng.standard_normal(400))
        shifted = centered + 1.0
        self.assertFalse(analyze.test_mean_zero(centered)["reject"])
        self.assertTrue(analyze.test_mean_zero(shifted)["reject"])

    def test_report_text(self):
        _, returns, _ = analyze.prepare(synthetic_prices())
        text = analyze.hypotheses_report(returns, "a", "b")
        for part in ("Гипотеза 1", "Гипотеза 2", "Гипотеза 3", "Вывод"):
            self.assertIn(part, text)


@unittest.skipUnless(HAS_LIBS, "нужны pandas, numpy, scipy")
class TestCollect(unittest.TestCase):
    class FakeClient:
        def __init__(self, fail_first=0):
            self.calls = []
            self.fail_first = fail_first

        def get_history(self, coin, currency, days):
            self.calls.append(coin)
            if self.fail_first:
                self.fail_first -= 1
                raise RateLimitError(5)
            start = datetime(2026, 1, 1, tzinfo=timezone.utc)
            points = [(start + timedelta(days=i), 100.0 + i)
                      for i in range(10)]
            # две точки за последние сутки: должна остаться последняя
            points.append((start + timedelta(days=9, hours=5), 999.0))
            return points

    def test_collect_builds_table_and_pauses(self):
        sleeps = []
        table = analyze.collect_prices(
            self.FakeClient(), coins=("x", "y"), pause=7,
            sleep=sleeps.append, log=lambda text: None)
        self.assertEqual(list(table.columns), ["x", "y"])
        self.assertEqual(len(table), 10)
        self.assertEqual(table["x"].iloc[-1], 999.0)
        self.assertEqual(sleeps, [7])

    def test_retry_after_rate_limit(self):
        sleeps = []
        client = self.FakeClient(fail_first=2)
        analyze.fetch_history(client, "x", "usd", 365, sleeps.append)
        self.assertEqual(len(client.calls), 3)
        self.assertEqual(sleeps, [6, 6])

    def test_gives_up_after_attempts(self):
        client = self.FakeClient(fail_first=10)
        with self.assertRaises(RateLimitError):
            analyze.fetch_history(client, "x", "usd", 365, lambda s: None,
                                  attempts=3)
        self.assertEqual(len(client.calls), 3)


@unittest.skipUnless(HAS_LIBS, "нужны pandas, numpy, scipy")
class TestCsvAndRun(unittest.TestCase):
    def test_load_csv_errors(self):
        with tempfile.TemporaryDirectory() as folder:
            missing = Path(folder) / "none.csv"
            with self.assertRaises(ValueError):
                analyze.load_csv(missing)
            short = Path(folder) / "short.csv"
            synthetic_prices(rows=10).to_csv(short)
            with self.assertRaises(ValueError):
                analyze.load_csv(short)
            no_date = Path(folder) / "nodate.csv"
            no_date.write_text("x,y\n1,2\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                analyze.load_csv(no_date)

    def test_full_run_creates_all_files(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "prices.csv"
            synthetic_prices().to_csv(source)
            out = Path(folder) / "out"
            report = analyze.run(str(source), out, log=lambda text: None)
            names = sorted(path.name for path in out.iterdir())
            self.assertEqual(names, [
                "01_prices.png", "02_histogram.png", "03_boxplot.png",
                "04_correlation.png", "05_scatter.png", "06_volatility.png",
                "results.txt"])
            for name in names:
                if name.endswith(".png"):
                    self.assertTrue(
                        (out / name).read_bytes().startswith(b"\x89PNG"))
            self.assertIn("ПРОВЕРКА ГИПОТЕЗ", report)
            self.assertEqual(
                (out / "results.txt").read_text(encoding="utf-8"), report)

    def test_describe(self):
        text = analyze.describe_dataset(synthetic_prices())
        self.assertIn("Строк (дней): 120", text)
        self.assertIn("Столбцов (монет): 3", text)


if __name__ == "__main__":
    unittest.main()

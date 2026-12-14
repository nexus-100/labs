"""Анализ набора данных: дневные цены криптовалют.

Этапы: сбор -> описание -> подготовка -> визуализация -> гипотезы.

Запуск (нужен интернет, данные берутся из CoinGecko):
    python analysis/analyze.py

Запуск на готовом CSV (столбец date и по столбцу на каждую монету):
    python analysis/analyze.py --csv analysis/output/prices.csv
"""

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bot.api import CoinGeckoClient  # noqa: E402
from bot.errors import CryptoBotError, RateLimitError  # noqa: E402

COINS = ("bitcoin", "ethereum", "solana", "cardano", "dogecoin", "ripple")
DAYS = 365
ALPHA = 0.05
MIN_ROWS = 30
PAUSE = 13          # секунд между запросами: лимит ~5 запросов в минуту
DEFAULT_OUT = ROOT / "analysis" / "output"


# ---------- 1. Сбор данных ----------

def fetch_history(client, coin, currency, days, sleep=time.sleep,
                  attempts=4):
    """Загружает историю монеты, при лимите запросов ждёт и повторяет."""
    for attempt in range(attempts):
        try:
            return client.get_history(coin, currency, days)
        except RateLimitError as error:
            if attempt == attempts - 1:
                raise
            sleep((error.retry_after or 60) + 1)


def collect_prices(client, coins=COINS, currency="usd", days=DAYS,
                   pause=PAUSE, sleep=time.sleep, log=print):
    """Таблица дневных цен: строки - даты, столбцы - монеты."""
    series = {}
    for number, coin in enumerate(coins):
        if number:
            sleep(pause)
        log(f"Загрузка {coin} ({number + 1}/{len(coins)})...")
        points = fetch_history(client, coin, currency, days, sleep)
        # Несколько точек за одни сутки: остаётся последняя.
        series[coin] = pd.Series(
            {point[0].date(): point[1] for point in points})
    table = pd.DataFrame(series)
    table.index = pd.to_datetime(table.index)
    table.index.name = "date"
    return table.sort_index()


def load_csv(path):
    """Читает готовый CSV: столбец date и столбцы с ценами."""
    try:
        table = pd.read_csv(path, parse_dates=["date"], index_col="date")
    except (OSError, ValueError, KeyError) as error:
        raise ValueError(f"Не удалось прочитать {path}: {error}") from None
    table = table.apply(pd.to_numeric, errors="coerce")
    if table.shape[1] < 2 or len(table) < MIN_ROWS:
        raise ValueError(
            f"Нужно минимум 2 монеты и {MIN_ROWS} строк, "
            f"получено {table.shape[1]} и {len(table)}")
    return table.sort_index()


# ---------- 2. Описание ----------

def describe_dataset(table):
    """Текстовое описание набора данных."""
    lines = [
        "ОПИСАНИЕ НАБОРА ДАННЫХ",
        f"Строк (дней): {len(table)}",
        f"Столбцов (монет): {table.shape[1]}",
        f"Период: {table.index.min():%d.%m.%Y} - {table.index.max():%d.%m.%Y}",
        f"Столбцы: {', '.join(table.columns)}",
        f"Тип данных: {', '.join(sorted({str(t) for t in table.dtypes}))}",
        f"Пропусков: {int(table.isna().sum().sum())}",
        "",
        "Описательная статистика цен:",
        table.describe().round(2).to_string(),
    ]
    return "\n".join(lines)


# ---------- 3. Подготовка ----------

def prepare(table):
    """Очистка: порядок дат, дубли, пропуски, нулевые цены.

    Возвращает (цены, логарифмические доходности, число заполненных дней).
    """
    table = table.sort_index()
    table = table[~table.index.duplicated(keep="last")]
    full = pd.date_range(table.index.min(), table.index.max(), freq="D")
    table = table.reindex(full)
    gaps = int(table.isna().sum().sum())
    table = table.interpolate(limit=3, limit_area="inside").dropna()
    table = table[(table > 0).all(axis=1)]
    if len(table) < MIN_ROWS:
        raise ValueError("После очистки осталось слишком мало данных")
    returns = np.log(table).diff().dropna()
    return table, returns, gaps


def returns_summary(returns):
    """Описательная статистика доходностей (методы pandas)."""
    summary = pd.DataFrame({
        "среднее": returns.mean(),
        "ст. откл.": returns.std(),
        "асимметрия": returns.skew(),
        "эксцесс": returns.kurt(),
        "минимум": returns.min(),
        "максимум": returns.max(),
    })
    return summary


# ---------- 4. Визуализация ----------

def _save(figure, path):
    figure.tight_layout()
    figure.savefig(path, dpi=130)
    return path


def plot_prices(prices, path):
    """Цены, приведённые к 100 в начале периода."""
    figure = Figure(figsize=(9, 5))
    axes = figure.subplots()
    (prices / prices.iloc[0] * 100).plot(ax=axes, linewidth=1.4)
    axes.set_title("Динамика цен (начало периода = 100)")
    axes.set_ylabel("Индекс")
    axes.grid(True, alpha=0.3)
    return _save(figure, path)


def plot_histogram(series, path):
    """Гистограмма доходностей с кривой нормального распределения."""
    figure = Figure(figsize=(8, 4.8))
    axes = figure.subplots()
    axes.hist(series, bins=30, density=True, alpha=0.7, label="доходности")
    grid = np.linspace(series.min(), series.max(), 200)
    axes.plot(grid, stats.norm.pdf(grid, series.mean(), series.std()),
              color="red", label="нормальное распределение")
    axes.set_title(f"Распределение дневных доходностей: {series.name}")
    axes.set_xlabel("Логарифмическая доходность")
    axes.legend()
    return _save(figure, path)


def plot_boxplot(returns, path):
    """Диаграмма размаха доходностей по монетам."""
    figure = Figure(figsize=(9, 4.8))
    axes = figure.subplots()
    axes.boxplot([returns[c] for c in returns])
    axes.set_xticks(range(1, returns.shape[1] + 1), list(returns))
    axes.set_title("Диаграмма размаха дневных доходностей")
    axes.grid(True, axis="y", alpha=0.3)
    return _save(figure, path)


def plot_correlation(returns, path):
    """Тепловая карта корреляций доходностей."""
    matrix = returns.corr()
    figure = Figure(figsize=(7, 6))
    axes = figure.subplots()
    image = axes.imshow(matrix.values, vmin=-1, vmax=1, cmap="coolwarm")
    names = list(matrix.columns)
    axes.set_xticks(range(len(names)), names, rotation=45, ha="right")
    axes.set_yticks(range(len(names)), names)
    for row in range(len(names)):
        for col in range(len(names)):
            axes.text(col, row, f"{matrix.values[row, col]:.2f}",
                      ha="center", va="center", fontsize=9)
    figure.colorbar(image, ax=axes)
    axes.set_title("Корреляция дневных доходностей")
    return _save(figure, path)


def plot_scatter(returns, first, second, path):
    """Диаграмма рассеяния двух доходностей с линией регрессии."""
    figure = Figure(figsize=(7, 5.5))
    axes = figure.subplots()
    axes.scatter(returns[first], returns[second], s=14, alpha=0.6)
    slope, intercept = np.polyfit(returns[first], returns[second], 1)
    grid = np.linspace(returns[first].min(), returns[first].max(), 50)
    axes.plot(grid, slope * grid + intercept, color="red",
              label=f"y = {slope:.2f}x + {intercept:.4f}")
    axes.set_xlabel(f"{first}, доходность")
    axes.set_ylabel(f"{second}, доходность")
    axes.set_title("Связь дневных доходностей")
    axes.legend()
    axes.grid(True, alpha=0.3)
    return _save(figure, path)


def plot_volatility(returns, path):
    """Годовая волатильность по монетам."""
    volatility = returns.std() * np.sqrt(365) * 100
    figure = Figure(figsize=(8, 4.8))
    axes = figure.subplots()
    volatility.plot.bar(ax=axes, color="#1f77b4")
    axes.set_title("Годовая волатильность")
    axes.set_ylabel("%")
    axes.tick_params(axis="x", rotation=0)
    axes.grid(True, axis="y", alpha=0.3)
    return _save(figure, path)


# ---------- 5. Гипотезы ----------

def _verdict(p_value, rejected, kept):
    return rejected if p_value < ALPHA else kept


def test_normality(series):
    """H0: доходности распределены нормально (Шапиро-Уилк, Харке-Бера)."""
    shapiro = stats.shapiro(series)
    jarque = stats.jarque_bera(series)
    return {
        "skew": float(series.skew()), "kurt": float(series.kurt()),
        "shapiro_stat": float(shapiro.statistic),
        "shapiro_p": float(shapiro.pvalue),
        "jb_stat": float(jarque.statistic), "jb_p": float(jarque.pvalue),
        "reject": bool(shapiro.pvalue < ALPHA),
    }


def test_correlation(first, second):
    """H0: корреляции между доходностями нет (Пирсон и Спирмен)."""
    pearson = stats.pearsonr(first, second)
    spearman = stats.spearmanr(first, second)
    return {
        "pandas_r": float(first.corr(second)),
        "pearson_r": float(pearson.statistic),
        "pearson_p": float(pearson.pvalue),
        "spearman_r": float(spearman.statistic),
        "spearman_p": float(spearman.pvalue),
        "reject": bool(pearson.pvalue < ALPHA),
    }


def test_mean_zero(series):
    """H0: средняя дневная доходность равна нулю (t-критерий)."""
    result = stats.ttest_1samp(series, 0.0)
    return {
        "mean": float(series.mean()), "t": float(result.statistic),
        "p": float(result.pvalue), "n": int(series.count()),
        "reject": bool(result.pvalue < ALPHA),
    }


def hypotheses_report(returns, first, second):
    """Формулирует и проверяет три гипотезы; возвращает текст отчёта."""
    norm = test_normality(returns[first])
    corr = test_correlation(returns[first], returns[second])
    mean = test_mean_zero(returns[first])
    lines = [
        f"ПРОВЕРКА ГИПОТЕЗ (уровень значимости {ALPHA})",
        "",
        f"Гипотеза 1. Дневные доходности {first} распределены нормально.",
        "  H0: распределение нормальное; H1: нет.",
        f"  Асимметрия = {norm['skew']:.3f}, эксцесс = {norm['kurt']:.3f}",
        f"  Шапиро-Уилк: W = {norm['shapiro_stat']:.4f}, "
        f"p = {norm['shapiro_p']:.4g}",
        f"  Харке-Бера: JB = {norm['jb_stat']:.2f}, p = {norm['jb_p']:.4g}",
        "  Вывод: " + _verdict(
            norm["shapiro_p"],
            "H0 отвергается, распределение отличается от нормального.",
            "H0 не отвергается."),
        "",
        f"Гипотеза 2. Доходности {first} и {second} коррелируют.",
        "  H0: коэффициент корреляции равен 0; H1: не равен 0.",
        f"  pandas corr: r = {corr['pandas_r']:.3f}",
        f"  Пирсон: r = {corr['pearson_r']:.3f}, p = {corr['pearson_p']:.4g}",
        f"  Спирмен: rho = {corr['spearman_r']:.3f}, "
        f"p = {corr['spearman_p']:.4g}",
        "  Вывод: " + _verdict(
            corr["pearson_p"],
            "H0 отвергается, связь статистически значима.",
            "H0 не отвергается."),
        "",
        f"Гипотеза 3. Средняя дневная доходность {first} равна нулю.",
        "  H0: среднее равно 0; H1: не равно 0.",
        f"  Среднее = {mean['mean']:.5f}, n = {mean['n']}, "
        f"t = {mean['t']:.3f}, p = {mean['p']:.4g}",
        "  Вывод: " + _verdict(
            mean["p"],
            "H0 отвергается, среднее значимо отличается от нуля.",
            "H0 не отвергается, значимого тренда в среднем нет."),
    ]
    return "\n".join(lines)


# ---------- запуск ----------

def run(csv=None, out_dir=DEFAULT_OUT, client=None, log=print):
    """Весь анализ: данные -> описание -> подготовка -> графики -> гипотезы."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if csv:
        raw = load_csv(csv)
    else:
        raw = collect_prices(client or CoinGeckoClient(cache_ttl=0), log=log)
        raw.to_csv(out_dir / "prices.csv")

    prices, returns, gaps = prepare(raw)
    first, second = list(prices.columns[:2])

    plot_prices(prices, out_dir / "01_prices.png")
    plot_histogram(returns[first], out_dir / "02_histogram.png")
    plot_boxplot(returns, out_dir / "03_boxplot.png")
    plot_correlation(returns, out_dir / "04_correlation.png")
    plot_scatter(returns, first, second, out_dir / "05_scatter.png")
    plot_volatility(returns, out_dir / "06_volatility.png")

    report = "\n\n".join([
        describe_dataset(raw),
        f"ПОДГОТОВКА: пропущенных дней заполнено/удалено: {gaps}; "
        f"осталось строк: {len(prices)}",
        "ДОХОДНОСТИ (логарифмические, дневные):\n"
        + returns_summary(returns).round(5).to_string(),
        hypotheses_report(returns, first, second),
    ])
    (out_dir / "results.txt").write_text(report, encoding="utf-8")
    log(report)
    log(f"\nФайлы сохранены в {out_dir}")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--csv", help="готовый CSV вместо загрузки из API")
    parser.add_argument("--out", default=str(DEFAULT_OUT),
                        help="папка для результатов")
    args = parser.parse_args()
    try:
        run(args.csv, args.out)
    except (CryptoBotError, ValueError) as error:
        print(f"Ошибка: {getattr(error, 'user_message', error)}")


if __name__ == "__main__":
    main()

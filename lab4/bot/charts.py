"""График истории цены (matplotlib, без окон)."""

import io

import matplotlib.dates as mdates
from matplotlib.figure import Figure

from bot.errors import ApiDataError


def render_history_chart(points, title, currency):
    """Возвращает PNG-график цены в виде байтов."""
    if len(points) < 2:
        raise ApiDataError("Недостаточно данных для графика.")
    dates = [point[0] for point in points]
    prices = [point[1] for point in points]

    # Figure без pyplot: безопасно вызывать из потоков.
    figure = Figure(figsize=(8, 4.2), dpi=110)
    axes = figure.subplots()
    axes.plot(dates, prices, color="#1f77b4", linewidth=1.8)
    axes.fill_between(dates, prices, min(prices), color="#1f77b4", alpha=0.12)
    axes.set_title(title)
    axes.set_ylabel(f"Цена, {currency.upper()}")
    axes.grid(True, alpha=0.3)
    locator = mdates.AutoDateLocator()
    axes.xaxis.set_major_locator(locator)
    axes.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
    figure.tight_layout()

    buffer = io.BytesIO()
    figure.savefig(buffer, format="png")
    return buffer.getvalue()

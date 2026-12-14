"""Оформление сообщений бота (HTML-разметка Telegram)."""

from html import escape

CURRENCY_SYMBOLS = {"usd": "$", "eur": "€", "rub": "₽"}
SOURCE_LINE = "<i>Данные: CoinGecko</i>"

HELP_TEXT = (
    "<b>Бот «Индексы цен на криптовалюты»</b>\n\n"
    "Курсы и архив цен криптовалют (CoinGecko).\n\n"
    "<b>Команды</b>\n"
    "/price <i>монета</i> — текущий курс (btc, eth, solana...)\n"
    "/top — рейтинг по капитализации\n"
    "/history <i>монета</i> [дней] — график цены, например "
    "<code>/history btc 90</code>\n"
    "/favorites — курсы избранных монет\n"
    "/fav add|del <i>монета</i> — изменить избранное\n"
    "/settings — валюта, размер топа, период истории\n\n"
    "Можно просто написать название или тикер монеты, "
    "а также пользоваться кнопками меню.\n\n"
    + SOURCE_LINE
)

WELCOME_TEXT = (
    "Привет! Я показываю курсы и историю цен криптовалют.\n"
    "Напишите название или тикер монеты (например, <b>btc</b>) "
    "или выберите действие в меню."
)


def format_price(value, currency):
    """Цена с разумным числом знаков: $67 123.45, $0.00001234."""
    if abs(value) >= 1:
        text = f"{value:,.2f}".replace(",", " ")
    elif abs(value) >= 0.01:
        text = f"{value:.4f}"
    else:
        text = f"{value:.8f}".rstrip("0")
        if text.endswith("."):
            text += "0"
        if text == "0.0":
            text = "0.00"
    symbol = CURRENCY_SYMBOLS.get(currency, currency.upper())
    if currency == "rub":
        return f"{text} {symbol}"
    return f"{symbol}{text}"


def format_change(change):
    """Изменение в процентах со стрелкой: ▲ +1.23%."""
    if change is None:
        return "н/д"
    if change > 0:
        arrow = "▲"
    elif change < 0:
        arrow = "▼"
    else:
        arrow = "▬"
    return f"{arrow} {change:+.2f}%"


def format_big_number(value, currency):
    """Крупные суммы: $1.32 трлн, 450.00 млрд ₽."""
    if value is None:
        return "н/д"
    for limit, name in ((1e12, "трлн"), (1e9, "млрд"), (1e6, "млн")):
        if abs(value) >= limit:
            number = f"{value / limit:.2f} {name}"
            break
    else:
        return format_price(value, currency)
    symbol = CURRENCY_SYMBOLS.get(currency, currency.upper())
    if currency == "rub":
        return f"{number} {symbol}"
    return f"{symbol}{number}"


def format_market_card(row, currency):
    """Карточка монеты: цена, изменение, диапазон, капитализация."""
    rank = f"  #{row.rank}" if row.rank else ""
    lines = [
        f"<b>{escape(row.name)} ({escape(row.symbol)})</b>{rank}",
        f"Цена: <b>{format_price(row.price, currency)}</b>",
        f"За 24 ч: {format_change(row.change_24h)}",
    ]
    if row.low_24h is not None and row.high_24h is not None:
        lines.append(
            f"Мин / макс за 24 ч: {format_price(row.low_24h, currency)} — "
            f"{format_price(row.high_24h, currency)}")
    lines.append(
        f"Капитализация: {format_big_number(row.market_cap, currency)}")
    lines.append(SOURCE_LINE)
    return "\n".join(lines)


def format_top(rows, currency):
    """Рейтинг монет по капитализации."""
    lines = [f"<b>Топ-{len(rows)} по капитализации</b> "
             f"({currency.upper()})", ""]
    for number, row in enumerate(rows, start=1):
        lines.append(
            f"{number}. <b>{escape(row.symbol)}</b> — "
            f"{format_price(row.price, currency)}  "
            f"{format_change(row.change_24h)}")
    lines += ["", SOURCE_LINE]
    return "\n".join(lines)


def format_favorites(rows, currency):
    """Курсы избранных монет."""
    lines = [f"<b>Избранное</b> ({currency.upper()})", ""]
    for row in rows:
        lines.append(
            f"<b>{escape(row.symbol)}</b> — "
            f"{format_price(row.price, currency)}  "
            f"{format_change(row.change_24h)}")
    lines += ["", SOURCE_LINE]
    return "\n".join(lines)


def format_history_summary(title, points, currency, days):
    """Подпись к графику: границы периода, минимум, максимум, изменение."""
    prices = [price for _, price in points]
    first, last = prices[0], prices[-1]
    low = min(points, key=lambda point: point[1])
    high = max(points, key=lambda point: point[1])
    change = (last / first - 1) * 100 if first else None
    return "\n".join([
        f"<b>{escape(title)}</b> — за {days} дн.",
        f"Начало: {format_price(first, currency)}",
        f"Сейчас: {format_price(last, currency)}",
        f"Минимум: {format_price(low[1], currency)} "
        f"({low[0]:%d.%m.%Y})",
        f"Максимум: {format_price(high[1], currency)} "
        f"({high[0]:%d.%m.%Y})",
        f"Изменение: {format_change(change)}",
        SOURCE_LINE,
    ])


def format_settings(settings):
    """Текст экрана настроек."""
    favorites = len(settings.favorites)
    return "\n".join([
        "<b>Настройки</b>",
        f"Валюта: <b>{settings.currency.upper()}</b>",
        f"Размер рейтинга: <b>топ {settings.top_n}</b>",
        f"Период истории: <b>{settings.history_days} дн.</b>",
        f"Избранных монет: <b>{favorites}</b>",
        "",
        "Нажмите кнопку, чтобы изменить значение. "
        "Настройки сохраняются.",
    ])

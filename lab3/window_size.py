"""Расчёт размеров окна с учётом размера экрана (без Tkinter)."""

MIN_WINDOW_WIDTH = 520
MIN_WINDOW_HEIGHT = 560
SCREEN_MARGIN = 60        # запас под панель задач и рамки окна
DEFAULT_WIDTH_SHARE = 0.5
DEFAULT_HEIGHT_SHARE = 0.75


def max_window_size(screen_width, screen_height):
    """Максимальный размер окна, который помещается на экране."""
    return (
        max(MIN_WINDOW_WIDTH, screen_width - SCREEN_MARGIN),
        max(MIN_WINDOW_HEIGHT, screen_height - SCREEN_MARGIN),
    )


def clamp_window_size(width, height, screen_width, screen_height):
    """Ограничивает размер окна минимумом и размером экрана."""
    max_width, max_height = max_window_size(screen_width, screen_height)
    return (
        min(max(int(width), MIN_WINDOW_WIDTH), max_width),
        min(max(int(height), MIN_WINDOW_HEIGHT), max_height),
    )


def default_window_size(screen_width, screen_height):
    """Начальный размер: половина ширины и 3/4 высоты экрана."""
    return clamp_window_size(
        screen_width * DEFAULT_WIDTH_SHARE,
        screen_height * DEFAULT_HEIGHT_SHARE,
        screen_width,
        screen_height,
    )


def cell_size(canvas_width, canvas_height, columns, rows, minimum=6):
    """Размер клетки, при котором поле целиком помещается в окно."""
    return max(minimum, min(canvas_width // columns, canvas_height // rows))

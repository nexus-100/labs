"""Графическая игра «Змейка» на Tkinter.

Запуск: python main.py
"""

import tkinter as tk
import traceback
from tkinter import messagebox, simpledialog

import game_logic as logic
from window_size import (
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    cell_size,
    clamp_window_size,
    default_window_size,
    max_window_size,
)

# Цвета интерфейса.
BG = "#101820"
BOARD_BG = "#182B35"
GRID = "#223B46"
BORDER = "#2F4A57"
ACCENT = "#FEE715"
TEXT = "#C8D6DC"
HEAD = "#8BD3C7"
BODY = "#3BA99C"

# Клавиатура: стрелки (по keysym) и WASD (по символу, чтобы работала
# и русская раскладка).
ARROW_KEYS = {
    "Up": logic.UP, "Down": logic.DOWN,
    "Left": logic.LEFT, "Right": logic.RIGHT,
}
LETTER_KEYS = {
    "w": logic.UP, "ц": logic.UP,
    "s": logic.DOWN, "ы": logic.DOWN,
    "a": logic.LEFT, "ф": logic.LEFT,
    "d": logic.RIGHT, "в": logic.RIGHT,
}

# Готовые размеры окна: (название, ширина, высота).
WINDOW_PRESETS = (
    ("Малый (640 x 580)", 640, 580),
    ("Средний (800 x 700)", 800, 700),
    ("Большой (1000 x 800)", 1000, 800),
)

SPEED_MIN = 60     # мс между шагами, чем меньше - тем быстрее
SPEED_MAX = 250
SPEED_DEFAULT = 140

END_TEXT = {
    logic.HIT_WALL: "Столкновение со стеной",
    logic.HIT_SELF: "Столкновение с собой",
    logic.WON: "Поле заполнено",
}


class SnakeApp:
    """Окно игры: меню, поле, обработка событий и таймер."""

    def __init__(self, root):
        self.root = root
        self.engine = logic.SnakeEngine()
        self.speed = tk.IntVar(value=SPEED_DEFAULT)
        self.wrap = tk.BooleanVar(value=False)
        self.after_id = None

        # Любая необработанная ошибка в обработчике события попадает сюда,
        # а не закрывает приложение.
        self.root.report_callback_exception = self._report_error

        self._setup_window()
        self._build_menu()
        self._build_interface()
        self._bind_events()
        self._set_status("Нажмите Enter или «Новая игра»")
        self._update_stats()
        self._draw()

    # ---------- построение окна ----------

    def _setup_window(self):
        """Название, начальный размер по размеру экрана, минимум."""
        self.root.title("Змейка — Snake")
        self.root.configure(bg=BG)
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        width, height = default_window_size(screen_w, screen_h)
        left = max(0, (screen_w - width) // 2)
        top = max(0, (screen_h - height) // 3)
        self.root.geometry(f"{width}x{height}+{left}+{top}")
        self.root.minsize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)

    def _build_menu(self):
        """Главное меню: Игра, Настройки, Окно, Справка."""
        menubar = tk.Menu(self.root)

        game = tk.Menu(menubar, tearoff=False)
        game.add_command(
            label="Новая игра", accelerator="Enter", command=self.new_game)
        game.add_command(
            label="Пауза / продолжить", accelerator="Пробел",
            command=self.toggle_pause)
        game.add_separator()
        game.add_command(label="Выход", command=self.quit)
        menubar.add_cascade(label="Игра", menu=game)

        settings = tk.Menu(menubar, tearoff=False)
        settings.add_command(
            label="Скорость игры...", command=self._choose_speed)
        settings.add_checkbutton(
            label="Проходить сквозь стены", variable=self.wrap,
            command=self._on_wrap_toggle)
        menubar.add_cascade(label="Настройки", menu=settings)

        window = tk.Menu(menubar, tearoff=False)
        for title, width, height in WINDOW_PRESETS:
            window.add_command(
                label=title,
                command=lambda w=width, h=height: self._set_window_size(w, h))
        window.add_separator()
        window.add_command(
            label="По размеру экрана", command=self._fit_to_screen)
        window.add_command(
            label="Свой размер...", command=self._ask_custom_size)
        menubar.add_cascade(label="Окно", menu=window)

        help_menu = tk.Menu(menubar, tearoff=False)
        help_menu.add_command(label="Правила", command=self._show_rules)
        help_menu.add_command(label="Об игре", command=self._show_about)
        menubar.add_cascade(label="Справка", menu=help_menu)

        self.root.config(menu=menubar)

    def _build_interface(self):
        """Верхняя панель, поле (Canvas) и нижняя панель."""
        header = tk.Frame(self.root, bg=BG)
        header.pack(side="top", fill="x", padx=22, pady=(16, 8))
        tk.Label(
            header, text="ЗМЕЙКА", font=("Arial", 24, "bold"),
            fg=ACCENT, bg=BG,
        ).pack(side="left")
        stats = tk.Frame(header, bg=BG)
        stats.pack(side="right")
        self.score_label = tk.Label(
            stats, text="", font=("Arial", 12, "bold"), fg="#FFFFFF", bg=BG)
        self.score_label.pack(side="left", padx=12)
        self.best_label = tk.Label(
            stats, text="", font=("Arial", 12, "bold"), fg=HEAD, bg=BG)
        self.best_label.pack(side="left", padx=12)

        # Нижнюю панель упаковываем до поля, чтобы при уменьшении окна
        # она не обрезалась; кнопки - до подписи, чтобы их не вытеснял
        # длинный текст состояния.
        footer = tk.Frame(self.root, bg=BG)
        footer.pack(side="bottom", fill="x", padx=22, pady=(8, 18))
        # takefocus=0: кнопки не перехватывают пробел и Enter у окна.
        tk.Button(
            footer, text="Новая игра", command=self.new_game, takefocus=0,
            bg=ACCENT, fg=BG, activebackground="#E6D00F", relief="flat",
            font=("Arial", 10, "bold"), padx=16, pady=8,
        ).pack(side="right", padx=(8, 0))
        tk.Button(
            footer, text="Пауза", command=self.toggle_pause, takefocus=0,
            bg="#294653", fg="white", activebackground="#365B6B",
            relief="flat", font=("Arial", 10, "bold"), padx=16, pady=8,
        ).pack(side="right")
        self.status_label = tk.Label(
            footer, text="", font=("Arial", 10), fg=TEXT, bg=BG,
            anchor="w", justify="left", wraplength=300)
        self.status_label.pack(side="left", fill="x", expand=True)

        self.canvas = tk.Canvas(
            self.root, bg=BG, highlightthickness=0, width=200, height=150)
        self.canvas.pack(side="top", fill="both", expand=True,
                         padx=22, pady=8)

    def _bind_events(self):
        """Клавиатура, изменение размера поля, закрытие окна."""
        self.root.bind("<KeyPress>", self._on_key)
        # Поле перерисовывается при любом изменении размера окна.
        self.canvas.bind("<Configure>", self._on_canvas_resize)
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

    def _on_canvas_resize(self, event):
        """Размер окна изменился: подгоняем подпись и перерисовываем поле."""
        # Ширина подписи = ширина окна минус место под две кнопки.
        self.status_label.config(wraplength=max(120, event.width - 270))
        self._draw()

    # ---------- игровые действия ----------

    def new_game(self):
        """Начинает новую партию."""
        self._cancel_timer()
        self.engine.start()
        self._set_status("Управление: стрелки или WASD")
        self._update_stats()
        self._draw()
        self._schedule()
        self.root.focus_set()

    def toggle_pause(self):
        """Пауза и продолжение игры."""
        state = self.engine.toggle_pause()
        if state == logic.PAUSED:
            self._cancel_timer()
            self._set_status("Пауза. Пробел — продолжить")
        elif state == logic.RUNNING:
            self._set_status("Игра продолжается")
            self._schedule()
        self._draw()
        self.root.focus_set()

    def quit(self):
        """Останавливает таймер и закрывает окно."""
        self._cancel_timer()
        self.root.destroy()

    def _schedule(self):
        """Планирует следующий шаг змейки."""
        self._cancel_timer()
        if self.engine.state == logic.RUNNING:
            self.after_id = self.root.after(self.speed.get(), self._tick)

    def _cancel_timer(self):
        """Отменяет запланированный шаг."""
        if self.after_id is not None:
            self.root.after_cancel(self.after_id)
            self.after_id = None

    def _tick(self):
        """Один шаг игры по таймеру."""
        self.after_id = None
        result = self.engine.step()
        if result is None:
            return
        self._update_stats()
        self._draw()
        if result in END_TEXT:
            self._set_status(
                f"Игра окончена: {END_TEXT[result].lower()}. "
                "Enter — заново")
        else:
            self._schedule()

    def _on_key(self, event):
        """Клавиши: пауза, новая игра, направление движения."""
        if event.keysym == "space":
            self.toggle_pause()
        elif event.keysym in ("Return", "KP_Enter"):
            self.new_game()
        else:
            direction = ARROW_KEYS.get(event.keysym)
            if direction is None:
                direction = LETTER_KEYS.get(event.char.lower())
            if direction is not None:
                self.engine.turn(direction)

    # ---------- настройки ----------

    def _on_wrap_toggle(self):
        """Переключает режим прохождения сквозь стены."""
        self.engine.wrap = self.wrap.get()
        if self.engine.wrap:
            self._set_status("Режим: можно проходить сквозь стены")
        else:
            self._set_status("Режим: стены смертельны")
        self._draw()

    def _choose_speed(self):
        """Диалог выбора скорости; ввод проверяется самим диалогом."""
        value = simpledialog.askinteger(
            "Скорость игры",
            f"Интервал между шагами (мс), от {SPEED_MIN} до {SPEED_MAX}.\n"
            "Чем меньше число, тем быстрее змейка:",
            parent=self.root, minvalue=SPEED_MIN, maxvalue=SPEED_MAX,
            initialvalue=self.speed.get())
        if value is not None:
            self.speed.set(value)
            self._set_status(f"Интервал между шагами: {value} мс")

    def _screen_size(self):
        """Размер экрана в пикселях."""
        return self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    def _set_window_size(self, width, height):
        """Устанавливает размер окна, не выходя за пределы экрана."""
        screen_w, screen_h = self._screen_size()
        width, height = clamp_window_size(width, height, screen_w, screen_h)
        try:
            self.root.state("normal")
            self.root.geometry(f"{width}x{height}")
        except tk.TclError as error:
            messagebox.showwarning(
                "Размер окна", f"Не удалось изменить размер: {error}",
                parent=self.root)
            return
        self._set_status(f"Размер окна: {width} x {height}")

    def _fit_to_screen(self):
        """Размер окна по размеру экрана."""
        width, height = default_window_size(*self._screen_size())
        self._set_window_size(width, height)

    def _ask_custom_size(self):
        """Запрашивает ширину и высоту окна у пользователя."""
        max_w, max_h = max_window_size(*self._screen_size())
        width = simpledialog.askinteger(
            "Размер окна",
            f"Ширина окна, пикселей ({MIN_WINDOW_WIDTH}-{max_w}):",
            parent=self.root, minvalue=MIN_WINDOW_WIDTH, maxvalue=max_w,
            initialvalue=self.root.winfo_width())
        if width is None:
            return
        height = simpledialog.askinteger(
            "Размер окна",
            f"Высота окна, пикселей ({MIN_WINDOW_HEIGHT}-{max_h}):",
            parent=self.root, minvalue=MIN_WINDOW_HEIGHT, maxvalue=max_h,
            initialvalue=self.root.winfo_height())
        if height is None:
            return
        self._set_window_size(width, height)

    # ---------- справка ----------

    def _show_rules(self):
        messagebox.showinfo(
            "Правила игры",
            "Управление: стрелки или W, A, S, D.\n"
            "Собирайте жёлтые фрукты: змейка растёт, счёт увеличивается "
            "на 10 очков.\n"
            "Нельзя врезаться в стену или в собственное тело.\n"
            "Пробел — пауза, Enter — новая игра.\n"
            "В меню «Настройки» можно изменить скорость и включить "
            "прохождение сквозь стены.",
            parent=self.root)

    def _show_about(self):
        messagebox.showinfo(
            "Об игре",
            "Змейка — учебное графическое приложение на Python и Tkinter.\n"
            "Лабораторная работа № 3, дисциплина «Прикладное "
            "программирование».",
            parent=self.root)

    # ---------- обработка ошибок ----------

    def _report_error(self, exc_type, exc_value, exc_tb):
        """Показывает ошибку в окне и ставит игру на паузу, не закрывая
        приложение. Подставляется вместо стандартного обработчика Tkinter.
        """
        try:
            traceback.print_exception(exc_type, exc_value, exc_tb)
            if self.engine.state == logic.RUNNING:
                self.engine.toggle_pause()
                self._cancel_timer()
                self._set_status("Ошибка. Игра на паузе (пробел — дальше)")
                self._draw()
            messagebox.showerror(
                "Ошибка",
                f"Произошла ошибка: {exc_value}\n"
                "Приложение продолжает работу.",
                parent=self.root)
        except Exception:  # сам обработчик не должен ронять программу
            traceback.print_exc()

    # ---------- отображение ----------

    def _set_status(self, text):
        self.status_label.config(text=text)

    def _update_stats(self):
        self.score_label.config(text=f"СЧЁТ  {self.engine.score}")
        self.best_label.config(text=f"РЕКОРД  {self.engine.best_score}")

    def _draw(self):
        """Рисует поле; размер клетки подстраивается под размер окна."""
        canvas = self.canvas
        engine = self.engine
        canvas.delete("all")
        width = max(canvas.winfo_width(), 1)
        height = max(canvas.winfo_height(), 1)
        cell = cell_size(width, height, engine.columns, engine.rows)
        board_w = cell * engine.columns
        board_h = cell * engine.rows
        left = (width - board_w) // 2
        top = (height - board_h) // 2

        # Рамка жёлтая, если включено прохождение сквозь стены.
        border = ACCENT if engine.wrap else BORDER
        canvas.create_rectangle(
            left, top, left + board_w, top + board_h,
            fill=BOARD_BG, outline=border, width=2)
        for x in range(1, engine.columns):
            px = left + x * cell
            canvas.create_line(px, top, px, top + board_h, fill=GRID)
        for y in range(1, engine.rows):
            py = top + y * cell
            canvas.create_line(left, py, left + board_w, py, fill=GRID)

        if engine.food is not None:
            fx, fy = engine.food
            pad = max(2, cell // 5)
            canvas.create_oval(
                left + fx * cell + pad, top + fy * cell + pad,
                left + (fx + 1) * cell - pad, top + (fy + 1) * cell - pad,
                fill=ACCENT, outline="")

        pad = max(1, cell // 10)
        for index, (sx, sy) in enumerate(engine.snake):
            canvas.create_rectangle(
                left + sx * cell + pad, top + sy * cell + pad,
                left + (sx + 1) * cell - pad, top + (sy + 1) * cell - pad,
                fill=HEAD if index == 0 else BODY, outline="")

        if engine.state != logic.RUNNING:
            self._draw_overlay(width, height, cell)

    def _draw_overlay(self, width, height, cell):
        """Надпись поверх поля: старт, пауза или конец игры."""
        state = self.engine.state
        if state == logic.PAUSED:
            title, hint = "ПАУЗА", "Пробел — продолжить"
        elif state == logic.OVER:
            won = self.engine.result == logic.WON
            title = "ПОБЕДА!" if won else "ИГРА ОКОНЧЕНА"
            hint = END_TEXT[self.engine.result] + "\nEnter — новая игра"
        else:
            title, hint = "ЗМЕЙКА", "Enter — начать игру"
        box_w = min(width - 20, max(260, cell * 12))
        box_h = max(90, cell * 4)
        cx, cy = width // 2, height // 2
        self.canvas.create_rectangle(
            cx - box_w // 2, cy - box_h // 2,
            cx + box_w // 2, cy + box_h // 2,
            fill=BG, outline=ACCENT, width=2)
        self.canvas.create_text(
            cx, cy - box_h // 6, text=title, fill=ACCENT,
            font=("Arial", max(16, cell // 2 + 4), "bold"))
        self.canvas.create_text(
            cx, cy + box_h // 4, text=hint, fill=TEXT, justify="center",
            font=("Arial", max(10, cell // 3)))


def main():
    root = tk.Tk()
    SnakeApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

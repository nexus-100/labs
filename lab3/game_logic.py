"""Логика игры «Змейка», не зависящая от Tkinter."""

import random

# Состояния игры.
READY = "ready"        # поле готово, ждём начала
RUNNING = "running"    # идёт игра
PAUSED = "paused"      # пауза
OVER = "over"          # игра окончена

# Результаты одного шага.
MOVED = "moved"        # обычное перемещение
ATE = "ate"            # змейка съела фрукт
HIT_WALL = "wall"      # столкновение со стеной
HIT_SELF = "self"      # столкновение с собственным телом
WON = "won"            # поле заполнено

# Направления движения (dx, dy); ось Y направлена вниз.
UP = (0, -1)
DOWN = (0, 1)
LEFT = (-1, 0)
RIGHT = (1, 0)

FOOD_POINTS = 10
START_LENGTH = 4
MIN_GRID = 8           # минимальный размер поля в клетках


def is_opposite_direction(current, candidate):
    """Проверяет, противоположно ли новое направление текущему."""
    return candidate == (-current[0], -current[1])


def is_collision(new_head, snake, growing=False):
    """Столкнётся ли новая голова с телом змейки.

    Если змейка не растёт, хвост на этом шаге освобождает клетку,
    поэтому в позицию хвоста двигаться можно.
    """
    body = snake if growing else snake[:-1]
    return new_head in body


class SnakeEngine:
    """Состояние и правила игры на поле columns x rows клеток."""

    def __init__(self, columns=24, rows=18, wrap=False, rng=None):
        if columns < MIN_GRID or rows < MIN_GRID:
            raise ValueError(
                f"Поле должно быть не меньше {MIN_GRID}x{MIN_GRID} клеток"
            )
        self.columns = columns
        self.rows = rows
        self.wrap = wrap              # проходить сквозь стены
        self.rng = rng or random.Random()
        self.best_score = 0           # рекорд живёт между партиями
        self.reset()

    def reset(self):
        """Расставляет змейку и фрукт, переходит в состояние READY."""
        center_x = self.columns // 2
        center_y = self.rows // 2
        # snake[0] - голова, змейка изначально смотрит вправо
        self.snake = [(center_x - i, center_y) for i in range(START_LENGTH)]
        self.direction = RIGHT
        self.next_direction = RIGHT
        self.score = 0
        self.state = READY
        self.result = None
        self.food = None
        self._place_food()

    def start(self):
        """Начинает новую партию."""
        self.reset()
        self.state = RUNNING

    def toggle_pause(self):
        """Включает или выключает паузу; вне игры ничего не меняет."""
        if self.state == RUNNING:
            self.state = PAUSED
        elif self.state == PAUSED:
            self.state = RUNNING
        return self.state

    def turn(self, direction):
        """Запоминает новое направление. Разворот на 180 градусов запрещён.

        Возвращает True, если направление принято.
        """
        if self.state != RUNNING:
            return False
        if direction == self.direction:
            return False
        if is_opposite_direction(self.direction, direction):
            return False
        self.next_direction = direction
        return True

    def step(self):
        """Один ход змейки. Возвращает MOVED, ATE, HIT_WALL, HIT_SELF, WON.

        Вне состояния RUNNING возвращает None и ничего не меняет.
        """
        if self.state != RUNNING:
            return None
        self.direction = self.next_direction
        head_x, head_y = self.snake[0]
        new_head = (head_x + self.direction[0], head_y + self.direction[1])

        if self.wrap:
            new_head = (new_head[0] % self.columns, new_head[1] % self.rows)
        elif not self._inside(new_head):
            return self._finish(HIT_WALL)

        growing = new_head == self.food
        if is_collision(new_head, self.snake, growing):
            return self._finish(HIT_SELF)

        self.snake.insert(0, new_head)
        if not growing:
            self.snake.pop()
            return MOVED

        self.score += FOOD_POINTS
        self.best_score = max(self.best_score, self.score)
        self._place_food()
        if self.food is None:
            return self._finish(WON)
        return ATE

    def _inside(self, cell):
        """Лежит ли клетка внутри поля."""
        return 0 <= cell[0] < self.columns and 0 <= cell[1] < self.rows

    def _place_food(self):
        """Кладёт фрукт в случайную свободную клетку (или None)."""
        occupied = set(self.snake)
        free = [
            (x, y)
            for x in range(self.columns)
            for y in range(self.rows)
            if (x, y) not in occupied
        ]
        self.food = self.rng.choice(free) if free else None

    def _finish(self, reason):
        """Завершает партию с указанной причиной."""
        self.state = OVER
        self.result = reason
        return reason

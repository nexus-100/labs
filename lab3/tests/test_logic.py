"""Unit-тесты логики игры (без графического интерфейса)."""

import random
import unittest

import game_logic as logic
from game_logic import SnakeEngine, is_collision, is_opposite_direction


def make_engine(**kwargs):
    """Движок с фиксированным генератором случайных чисел."""
    return SnakeEngine(rng=random.Random(1), **kwargs)


class TestHelpers(unittest.TestCase):
    def test_opposite_direction(self):
        self.assertTrue(is_opposite_direction(logic.RIGHT, logic.LEFT))
        self.assertTrue(is_opposite_direction(logic.UP, logic.DOWN))

    def test_perpendicular_and_same_not_opposite(self):
        self.assertFalse(is_opposite_direction(logic.RIGHT, logic.UP))
        self.assertFalse(is_opposite_direction(logic.RIGHT, logic.RIGHT))

    def test_collision_with_body(self):
        snake = [(2, 2), (2, 3), (1, 3), (1, 2)]
        self.assertTrue(is_collision((2, 3), snake))

    def test_moving_into_vacated_tail_is_allowed(self):
        snake = [(2, 2), (2, 3), (1, 3), (1, 2)]
        self.assertFalse(is_collision((1, 2), snake, growing=False))

    def test_tail_is_deadly_when_growing(self):
        snake = [(2, 2), (2, 3), (1, 3), (1, 2)]
        self.assertTrue(is_collision((1, 2), snake, growing=True))

    def test_free_cell_is_not_collision(self):
        self.assertFalse(is_collision((5, 5), [(2, 2), (2, 3)]))


class TestEngineStart(unittest.TestCase):
    def test_initial_state(self):
        engine = make_engine()
        self.assertEqual(engine.state, logic.READY)
        self.assertEqual(len(engine.snake), logic.START_LENGTH)
        self.assertEqual(engine.score, 0)
        self.assertEqual(engine.direction, logic.RIGHT)

    def test_snake_inside_field_and_food_free(self):
        engine = make_engine()
        for x, y in engine.snake:
            self.assertTrue(0 <= x < engine.columns)
            self.assertTrue(0 <= y < engine.rows)
        self.assertNotIn(engine.food, engine.snake)

    def test_start_runs_game(self):
        engine = make_engine()
        engine.start()
        self.assertEqual(engine.state, logic.RUNNING)

    def test_too_small_field_rejected(self):
        with self.assertRaises(ValueError):
            SnakeEngine(columns=5, rows=20)
        with self.assertRaises(ValueError):
            SnakeEngine(columns=20, rows=3)

    def test_step_before_start_does_nothing(self):
        engine = make_engine()
        before = list(engine.snake)
        self.assertIsNone(engine.step())
        self.assertEqual(engine.snake, before)

    def test_restart_keeps_best_score(self):
        engine = make_engine()
        engine.start()
        engine.best_score = 50
        engine.start()
        self.assertEqual(engine.best_score, 50)
        self.assertEqual(engine.score, 0)


class TestEngineMoves(unittest.TestCase):
    def setUp(self):
        self.engine = make_engine()
        self.engine.start()
        self.engine.food = (0, 0)       # фрукт далеко от змейки

    def test_step_moves_forward_without_growth(self):
        head = self.engine.snake[0]
        self.assertEqual(self.engine.step(), logic.MOVED)
        self.assertEqual(self.engine.snake[0], (head[0] + 1, head[1]))
        self.assertEqual(len(self.engine.snake), logic.START_LENGTH)

    def test_turn_changes_direction_on_next_step(self):
        self.assertTrue(self.engine.turn(logic.UP))
        head = self.engine.snake[0]
        self.engine.step()
        self.assertEqual(self.engine.snake[0], (head[0], head[1] - 1))

    def test_reverse_turn_is_ignored(self):
        self.assertFalse(self.engine.turn(logic.LEFT))
        self.assertEqual(self.engine.next_direction, logic.RIGHT)

    def test_same_direction_is_ignored(self):
        self.assertFalse(self.engine.turn(logic.RIGHT))

    def test_two_quick_turns_cannot_reverse(self):
        # До шага змейка всё ещё смотрит вправо: UP принят, LEFT - нет.
        self.assertTrue(self.engine.turn(logic.UP))
        self.assertFalse(self.engine.turn(logic.LEFT))
        self.assertEqual(self.engine.step(), logic.MOVED)

    def test_eating_grows_and_scores(self):
        head = self.engine.snake[0]
        self.engine.food = (head[0] + 1, head[1])
        self.assertEqual(self.engine.step(), logic.ATE)
        self.assertEqual(len(self.engine.snake), logic.START_LENGTH + 1)
        self.assertEqual(self.engine.score, logic.FOOD_POINTS)
        self.assertEqual(self.engine.best_score, logic.FOOD_POINTS)
        self.assertNotIn(self.engine.food, self.engine.snake)

    def test_wall_collision_ends_game(self):
        result = None
        for _ in range(self.engine.columns):
            result = self.engine.step()
            if result != logic.MOVED:
                break
        self.assertEqual(result, logic.HIT_WALL)
        self.assertEqual(self.engine.state, logic.OVER)
        self.assertEqual(self.engine.result, logic.HIT_WALL)

    def test_no_moves_after_game_over(self):
        self.engine.snake = [(0, 5), (1, 5), (2, 5), (3, 5)]
        self.engine.direction = self.engine.next_direction = logic.LEFT
        self.assertEqual(self.engine.step(), logic.HIT_WALL)
        before = list(self.engine.snake)
        self.assertIsNone(self.engine.step())
        self.assertEqual(self.engine.snake, before)

    def test_self_collision_ends_game(self):
        engine = self.engine
        engine.snake = [(5, 5), (6, 5), (6, 4), (5, 4), (4, 4), (4, 5)]
        engine.direction = engine.next_direction = logic.UP
        # голова идёт вверх в клетку (5, 4), занятую телом
        self.assertEqual(engine.step(), logic.HIT_SELF)
        self.assertEqual(engine.state, logic.OVER)

    def test_following_own_tail_is_allowed(self):
        engine = self.engine
        engine.snake = [(2, 2), (2, 3), (1, 3), (1, 2)]
        engine.direction = engine.next_direction = logic.LEFT
        self.assertEqual(engine.step(), logic.MOVED)
        self.assertEqual(engine.snake[0], (1, 2))

    def test_wrap_mode_passes_through_walls(self):
        engine = self.engine
        engine.wrap = True
        engine.snake = [(engine.columns - 1, 3), (engine.columns - 2, 3),
                        (engine.columns - 3, 3), (engine.columns - 4, 3)]
        self.assertEqual(engine.step(), logic.MOVED)
        self.assertEqual(engine.snake[0], (0, 3))

    def test_wrap_mode_vertical(self):
        engine = self.engine
        engine.wrap = True
        engine.snake = [(5, 0), (6, 0), (7, 0), (8, 0)]
        engine.direction = engine.next_direction = logic.UP
        self.assertEqual(engine.step(), logic.MOVED)
        self.assertEqual(engine.snake[0], (5, engine.rows - 1))

    def test_win_when_field_is_full(self):
        engine = SnakeEngine(columns=8, rows=8, rng=random.Random(1))
        engine.start()
        # Змейка заполняет всё поле, кроме клетки (0, 0): ползёт "змейкой"
        # по строкам; голова в (1, 0), фрукт в (0, 0).
        cells = [(x, 0) for x in range(1, 8)]
        for y in range(1, 8):
            xs = range(7, -1, -1) if y % 2 else range(8)
            cells += [(x, y) for x in xs]
        engine.snake = cells
        engine.food = (0, 0)
        engine.direction = engine.next_direction = logic.LEFT
        self.assertEqual(engine.step(), logic.WON)
        self.assertEqual(engine.state, logic.OVER)
        self.assertIsNone(engine.food)


class TestPause(unittest.TestCase):
    def test_toggle_pause(self):
        engine = make_engine()
        engine.start()
        self.assertEqual(engine.toggle_pause(), logic.PAUSED)
        self.assertEqual(engine.toggle_pause(), logic.RUNNING)

    def test_pause_blocks_steps_and_turns(self):
        engine = make_engine()
        engine.start()
        engine.toggle_pause()
        before = list(engine.snake)
        self.assertIsNone(engine.step())
        self.assertFalse(engine.turn(logic.UP))
        self.assertEqual(engine.snake, before)

    def test_pause_before_start_and_after_end_ignored(self):
        engine = make_engine()
        self.assertEqual(engine.toggle_pause(), logic.READY)
        engine.start()
        engine._finish(logic.HIT_WALL)
        self.assertEqual(engine.toggle_pause(), logic.OVER)


class TestFoodPlacement(unittest.TestCase):
    def test_food_never_on_snake(self):
        for seed in range(50):
            engine = SnakeEngine(rng=random.Random(seed))
            self.assertNotIn(engine.food, engine.snake)
            self.assertTrue(0 <= engine.food[0] < engine.columns)
            self.assertTrue(0 <= engine.food[1] < engine.rows)


if __name__ == "__main__":
    unittest.main()

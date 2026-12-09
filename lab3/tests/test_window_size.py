"""Unit-тесты расчёта размеров окна."""

import unittest

import window_size as ws


class TestWindowSize(unittest.TestCase):
    def test_default_is_half_width_three_quarters_height(self):
        self.assertEqual(ws.default_window_size(1920, 1080), (960, 810))

    def test_default_on_small_screen_not_below_minimum(self):
        width, height = ws.default_window_size(800, 600)
        self.assertGreaterEqual(width, ws.MIN_WINDOW_WIDTH)
        self.assertGreaterEqual(height, ws.MIN_WINDOW_HEIGHT)

    def test_default_scales_with_screen(self):
        small = ws.default_window_size(1366, 768)
        large = ws.default_window_size(3840, 2160)
        self.assertLess(small[0], large[0])
        self.assertLess(small[1], large[1])

    def test_clamp_inside_range_unchanged(self):
        self.assertEqual(ws.clamp_window_size(800, 700, 1920, 1080),
                         (800, 700))

    def test_clamp_too_small(self):
        self.assertEqual(ws.clamp_window_size(10, 10, 1920, 1080),
                         (ws.MIN_WINDOW_WIDTH, ws.MIN_WINDOW_HEIGHT))

    def test_clamp_larger_than_screen(self):
        width, height = ws.clamp_window_size(5000, 5000, 1366, 768)
        self.assertEqual(width, 1366 - ws.SCREEN_MARGIN)
        self.assertEqual(height, 768 - ws.SCREEN_MARGIN)

    def test_clamp_accepts_float(self):
        self.assertEqual(ws.clamp_window_size(800.7, 700.2, 1920, 1080),
                         (800, 700))

    def test_max_size_never_below_minimum(self):
        self.assertEqual(ws.max_window_size(300, 300),
                         (ws.MIN_WINDOW_WIDTH, ws.MIN_WINDOW_HEIGHT))

    def test_cell_size_fits_both_axes(self):
        self.assertEqual(ws.cell_size(480, 360, 24, 18), 20)
        # ширина не ограничивает - работает меньшая из сторон
        self.assertEqual(ws.cell_size(960, 360, 24, 18), 20)
        self.assertEqual(ws.cell_size(480, 720, 24, 18), 20)

    def test_cell_size_has_minimum(self):
        self.assertEqual(ws.cell_size(10, 10, 24, 18), 6)

    def test_board_always_fits(self):
        for width in range(200, 1500, 97):
            for height in range(150, 1100, 89):
                cell = ws.cell_size(width, height, 24, 18, minimum=1)
                self.assertLessEqual(cell * 24, width)
                self.assertLessEqual(cell * 18, height)


if __name__ == "__main__":
    unittest.main()

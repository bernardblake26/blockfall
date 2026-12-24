import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import game as G  # noqa: E402
import settings  # noqa: E402
from screens.common import Controller, PieceGlide  # noqa: E402

FRAME = 1 / 60


def min_x(g):
    return min(x for x, _ in g.current.cells())


class AutoRepeatTest(unittest.TestCase):
    def hold_left(self, das, arr, seconds):
        g = G.Game(seed=3)
        c = Controller(das, arr)
        start = min_x(g)
        c.key_down("left", g)
        t = 0.0
        while t < seconds:
            c.update(FRAME, g)
            t += FRAME
        return start, min_x(g)

    def test_tap_moves_one_column(self):
        start, end = self.hold_left(130, 0, 0.05)
        self.assertEqual(end, start - 1)

    def test_holding_slides_to_the_wall_after_the_delay(self):
        start, end = self.hold_left(130, 0, 0.16)
        self.assertGreater(start, 1)
        self.assertEqual(end, 0)

    def test_arr_steps_one_column_at_a_time(self):
        _, end = self.hold_left(130, 33, 0.16)
        self.assertGreater(end, 0)


class SettingsMigrationTest(unittest.TestCase):
    def load(self, data):
        with tempfile.TemporaryDirectory() as d:
            old = settings.SETTINGS_PATH
            settings.SETTINGS_PATH = Path(d) / "s.json"
            try:
                settings.SETTINGS_PATH.write_text(json.dumps(data), "utf-8")
                return settings.load_settings()
            finally:
                settings.SETTINGS_PATH = old

    def test_old_defaults_move_to_new_defaults(self):
        s = self.load({"das": 160, "arr": 33})
        self.assertEqual((s["das"], s["arr"]), (settings.DEFAULT_DAS, settings.DEFAULT_ARR))

    def test_custom_values_are_kept(self):
        s = self.load({"das": 200, "arr": 50})
        self.assertEqual((s["das"], s["arr"]), (200, 50))

    def test_migration_runs_once(self):
        s = self.load({"das": 160, "arr": 33, "input_rev": settings.INPUT_REV})
        self.assertEqual((s["das"], s["arr"]), (160, 33))


class GlideTest(unittest.TestCase):
    def test_shift_glides_then_settles(self):
        glide = PieceGlide(30)
        cells = [(4, 20), (5, 20), (4, 21), (5, 21)]
        glide.offset(cells, "O")
        moved = [(x - 3, y) for x, y in cells]
        ox, _ = glide.offset(moved, "O")
        self.assertEqual(ox, 90)               # drawn where it was, about to glide left
        for _ in range(20):
            glide.dt = FRAME
            ox, oy = glide.offset(moved, "O")
        self.assertEqual((ox, oy), (0, 0))

    def test_new_piece_snaps(self):
        glide = PieceGlide(30)
        glide.offset([(4, 30), (5, 30), (4, 31), (5, 31)], "O")
        self.assertEqual(glide.offset([(4, 20), (5, 20), (4, 21), (5, 21)], "O"), (0, 0))


if __name__ == "__main__":
    unittest.main()

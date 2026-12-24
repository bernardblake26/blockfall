import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import game as G  # noqa: E402


def empty_game(**kw):
    g = G.Game(seed=1, **kw)
    g.board = [[0] * G.COLS for _ in range(G.ROWS)]
    return g


class TestPieces(unittest.TestCase):
    def test_bag_has_all_seven(self):
        g = G.Game(seed=42)
        seen = [g.current.kind] + g.queue[:6]
        self.assertEqual(sorted(seen), sorted(G.KINDS))

    def test_same_seed_same_sequence(self):
        a, b = G.Game(seed=7), G.Game(seed=7)
        self.assertEqual(a.current.kind, b.current.kind)
        self.assertEqual(a.queue, b.queue)

    def test_rotations_cycle(self):
        for k in G.KINDS:
            self.assertEqual(len(G.SHAPES[k]), 4)
            for s in G.SHAPES[k]:
                self.assertEqual(len(s), 4)

    def test_wall_kick_against_left_wall(self):
        g = empty_game()
        g._spawn("T")
        g.rotate(1)                # pointing right; column 0 of the box is empty
        while g.move(-1):
            pass
        self.assertTrue(g.rotate(-1), "rotation at the wall should kick")
        self.assertTrue(all(x >= 0 for x, _ in g.current.cells()))


class TestClearsAndGarbage(unittest.TestCase):
    def fill_rows(self, g, n, gap_col):
        for y in range(G.ROWS - n, G.ROWS):
            g.board[y] = [G.GARBAGE] * G.COLS
            g.board[y][gap_col] = 0

    def test_quad_clear_sends_four(self):
        g = empty_game(battle=True)
        self.fill_rows(g, 4, 0)
        g._spawn("I")
        g.rotate(1)
        while g.move(-1):
            pass
        g.hard_drop()
        self.assertEqual(g.lines, 4)
        self.assertTrue(all(not any(r) for r in g.board), "should be a perfect clear")
        self.assertEqual(g.outgoing, [4 + 10])   # quad + perfect clear bonus

    def test_attack_cancels_pending(self):
        g = empty_game(battle=True)
        g.receive_garbage(3)
        self.fill_rows(g, 2, 0)
        g._spawn("I")
        g.rotate(1)
        while g.move(-1):
            pass
        g.hard_drop()   # double: attack 1 cancels 1 of 3 pending
        self.assertEqual(g.pending_total, 2)
        self.assertEqual(g.outgoing, [])

    def test_garbage_rises_after_non_clearing_lock(self):
        g = empty_game(battle=True)
        g.receive_garbage(2)
        g._spawn("O")
        g.hard_drop()
        self.assertEqual(g.pending_total, 0)
        garbage_rows = [r for r in g.board if r.count(G.GARBAGE) == G.COLS - 1]
        self.assertEqual(len(garbage_rows), 2)

    def test_top_out(self):
        g = empty_game()
        for y in range(G.HIDDEN_ROWS, G.ROWS):
            g.board[y] = [G.GARBAGE] * G.COLS
            g.board[y][(y % 2) * 9] = 0
        for _ in range(10):
            if g.over:
                break
            g.hard_drop()
        self.assertTrue(g.over)


class TestTSpin(unittest.TestCase):
    def test_tspin_double(self):
        g = empty_game(battle=True)
        b = g.board
        bottom, mid = G.ROWS - 1, G.ROWS - 2
        # Classic T-spin double slot at columns 3-5.
        b[bottom] = [8, 8, 8, 8, 0, 8, 8, 8, 8, 8]
        b[mid] = [8, 8, 8, 0, 0, 0, 8, 8, 8, 8]
        b[mid - 1] = [0, 0, 0, 8, 0, 0, 0, 0, 0, 0]
        g._spawn("T")
        p = g.current
        p.rot, p.x, p.y = 1, 3, mid - 1     # pointing right, stem already in the slot
        self.assertTrue(g._fits("T", 1, 3, mid - 1))
        self.assertTrue(g.rotate(1))        # rotate into the slot, pointing down
        g.hard_drop()
        self.assertEqual(g.lines, 2)
        self.assertEqual(g.outgoing, [4])


class TestSnapshot(unittest.TestCase):
    def test_round_trip(self):
        g = G.Game(seed=3, battle=True)
        g.hard_drop()
        r = G.RemoteState()
        r.apply(g.snapshot())
        self.assertEqual(r.board, g.board)
        self.assertEqual(r.piece_cells(), g.current.cells())

    def test_bad_snapshot_ignored(self):
        r = G.RemoteState()
        r.apply({"b": "xyz", "p": ["Q", 0, 0, 0], "s": "nope"})
        self.assertIsNone(r.piece)


if __name__ == "__main__":
    unittest.main()

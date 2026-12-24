"""A small heuristic player for the menu's live demo board."""
import random

import game as G


def _fits(board, cells, x, y):
    for cx, cy in cells:
        bx, by = x + cx, y + cy
        if bx < 0 or bx >= G.COLS or by < 0 or by >= G.ROWS or board[by][bx]:
            return False
    return True


def evaluate(board):
    """Higher is better. Classic weights: height, holes, bumpiness (lines are scored by the caller)."""
    heights = []
    holes = 0
    for x in range(G.COLS):
        h = 0
        seen = False
        for y in range(G.ROWS):
            if board[y][x]:
                if not seen:
                    h = G.ROWS - y
                    seen = True
            elif seen:
                holes += 1
        heights.append(h)
    bump = sum(abs(heights[i] - heights[i + 1]) for i in range(G.COLS - 1))
    return -0.51 * sum(heights) - 0.36 * holes * 2 - 0.18 * bump - 0.3 * max(heights)


def best_placement(board, kind):
    best = None
    for rot in range(1 if kind == "O" else 4):
        cells = G.SHAPES[kind][rot]
        min_x = -min(c[0] for c in cells)
        max_x = G.COLS - 1 - max(c[0] for c in cells)
        for x in range(min_x, max_x + 1):
            y = G.HIDDEN_ROWS - 2
            if not _fits(board, cells, x, y):
                continue
            while _fits(board, cells, x, y + 1):
                y += 1
            b = [row[:] for row in board]
            for cx, cy in cells:
                b[y + cy][x + cx] = 1
            kept = [row for row in b if not all(row)]
            lines = G.ROWS - len(kept)
            b = [[0] * G.COLS for _ in range(lines)] + kept
            score = evaluate(b) + 0.76 * lines * (1.6 if lines == 4 else 1.0)
            if best is None or score > best[0]:
                best = (score, rot, x)
    return best


class DemoBot:
    STEP = 0.075

    def __init__(self):
        self.reset()

    def reset(self):
        self.g = G.Game(seed=random.randrange(1 << 30), start_level=1)
        self.target = None
        self.piece = None
        self.t = 0.0
        self.restart_t = 0.0

    def update(self, dt):
        g = self.g
        if g.over:
            self.restart_t += dt
            if self.restart_t > 1.6:
                self.reset()
            return
        p = g.current
        if p is None:
            return
        if p is not self.piece:
            self.piece = p
            plan = best_placement(g.board, p.kind)
            self.target = (plan[1], plan[2]) if plan else (0, p.x)
            self.t = -0.12
        self.t += dt
        while self.t >= self.STEP and g.current is p:
            self.t -= self.STEP
            self._step(p)
        if not g.over:
            g.update(dt)

    def _step(self, p):
        g = self.g
        rot, x = self.target
        if p.rot != rot:
            if not g.rotate(1):
                g.hard_drop()
        elif p.x < x:
            if not g.move(1):
                g.hard_drop()
        elif p.x > x:
            if not g.move(-1):
                g.hard_drop()
        else:
            g.hard_drop()

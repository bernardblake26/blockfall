"""Core falling-block game logic. No pygame dependency, so it can be unit tested."""
import random

COLS = 10
VISIBLE_ROWS = 20
HIDDEN_ROWS = 4                      # buffer rows above the visible field
ROWS = VISIBLE_ROWS + HIDDEN_ROWS
GARBAGE = 8                          # cell value used for garbage blocks
KINDS = "IOTSZJL"
COLOR_ID = {k: i + 1 for i, k in enumerate(KINDS)}

# Spawn orientation of each piece inside its n x n bounding box (y grows downward).
_BASE = {
    "I": (4, [(0, 1), (1, 1), (2, 1), (3, 1)]),
    "O": (2, [(0, 0), (1, 0), (0, 1), (1, 1)]),
    "T": (3, [(1, 0), (0, 1), (1, 1), (2, 1)]),
    "S": (3, [(1, 0), (2, 0), (0, 1), (1, 1)]),
    "Z": (3, [(0, 0), (1, 0), (1, 1), (2, 1)]),
    "J": (3, [(0, 0), (0, 1), (1, 1), (2, 1)]),
    "L": (3, [(2, 0), (0, 1), (1, 1), (2, 1)]),
}


def _rot_cw(cells, n):
    return [(n - 1 - y, x) for x, y in cells]


SHAPES = {}
for _k, (_n, _cells) in _BASE.items():
    _states = [_cells]
    for _ in range(3):
        _states.append(_rot_cw(_states[-1], _n))
    SHAPES[_k] = [sorted(s) for s in _states]


def _ydown(table):
    """Kick tables are commonly written with +y = up; convert to our +y = down."""
    return {key: [(x, -y) for x, y in kicks] for key, kicks in table.items()}


KICKS_JLSTZ = _ydown({
    (0, 1): [(0, 0), (-1, 0), (-1, 1), (0, -2), (-1, -2)],
    (1, 0): [(0, 0), (1, 0), (1, -1), (0, 2), (1, 2)],
    (1, 2): [(0, 0), (1, 0), (1, -1), (0, 2), (1, 2)],
    (2, 1): [(0, 0), (-1, 0), (-1, 1), (0, -2), (-1, -2)],
    (2, 3): [(0, 0), (1, 0), (1, 1), (0, -2), (1, -2)],
    (3, 2): [(0, 0), (-1, 0), (-1, -1), (0, 2), (-1, 2)],
    (3, 0): [(0, 0), (-1, 0), (-1, -1), (0, 2), (-1, 2)],
    (0, 3): [(0, 0), (1, 0), (1, 1), (0, -2), (1, -2)],
})
KICKS_I = _ydown({
    (0, 1): [(0, 0), (-2, 0), (1, 0), (-2, -1), (1, 2)],
    (1, 0): [(0, 0), (2, 0), (-1, 0), (2, 1), (-1, -2)],
    (1, 2): [(0, 0), (-1, 0), (2, 0), (-1, 2), (2, -1)],
    (2, 1): [(0, 0), (1, 0), (-2, 0), (1, -2), (-2, 1)],
    (2, 3): [(0, 0), (2, 0), (-1, 0), (2, 1), (-1, -2)],
    (3, 2): [(0, 0), (-2, 0), (1, 0), (-2, -1), (1, 2)],
    (3, 0): [(0, 0), (1, 0), (-2, 0), (1, -2), (-2, 1)],
    (0, 3): [(0, 0), (-1, 0), (2, 0), (-1, 2), (2, -1)],
})
KICKS_180 = [(0, 0), (0, -1), (1, 0), (-1, 0), (1, -1), (-1, -1), (0, 1)]

LOCK_DELAY = 0.5
MAX_LOCK_RESETS = 15
SOFT_DROP_INTERVAL = 0.03
GARBAGE_CAP_PER_LOCK = 8

CLEAR_NAMES = {1: "SINGLE", 2: "DOUBLE", 3: "TRIPLE", 4: "QUAD"}
SCORE_LINES = {0: 0, 1: 100, 2: 300, 3: 500, 4: 800}
SCORE_TSPIN = {0: 400, 1: 800, 2: 1200, 3: 1600}
SCORE_MINI = {0: 100, 1: 200, 2: 400}
ATTACK_LINES = {0: 0, 1: 0, 2: 1, 3: 2, 4: 4}
ATTACK_TSPIN = {0: 0, 1: 2, 2: 4, 3: 6}
ATTACK_MINI = {0: 0, 1: 0, 2: 1}
COMBO_ATTACK = [0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 4, 5]


def gravity_interval(level):
    """Seconds per row of natural fall."""
    level = max(1, min(level, 20))
    return (0.8 - (level - 1) * 0.007) ** (level - 1)


class Piece:
    __slots__ = ("kind", "rot", "x", "y")

    def __init__(self, kind):
        self.kind = kind
        self.rot = 0
        self.x = 4 if kind == "O" else 3
        self.y = HIDDEN_ROWS - 2

    def cells(self, rot=None, x=None, y=None):
        rot = self.rot if rot is None else rot
        x = self.x if x is None else x
        y = self.y if y is None else y
        return [(x + cx, y + cy) for cx, cy in SHAPES[self.kind][rot]]


class Game:
    def __init__(self, seed=None, battle=False, start_level=1):
        self.seed = random.randrange(1 << 30) if seed is None else seed
        self.rng = random.Random(self.seed)          # piece order (shared seed in battle = fair)
        self.garbage_rng = random.Random()           # garbage hole positions (local)
        self.battle = battle
        self.board = [[0] * COLS for _ in range(ROWS)]
        self.queue = []
        self.hold = None
        self.hold_used = False
        self.start_level = start_level
        self.level = start_level
        self.score = 0
        self.lines = 0
        self.combo = -1
        self.b2b = False
        self.pieces_placed = 0
        self.attack_sent = 0
        self.elapsed = 0.0
        self.pending = []      # incoming garbage chunks waiting to rise
        self.outgoing = []     # attack amounts for the network layer to send
        self.events = []       # (name, data) tuples for sound / visual effects
        self.over = False
        self.current = None
        self.fall_timer = 0.0
        self.lock_timer = 0.0
        self.lock_resets = 0
        self.lowest_y = 0
        self.last_rotated = False
        self.last_kick = 0
        self._spawn()

    # ---------- helpers ----------
    def _fits(self, kind, rot, x, y):
        for cx, cy in SHAPES[kind][rot]:
            bx, by = x + cx, y + cy
            if bx < 0 or bx >= COLS or by < 0 or by >= ROWS:
                return False
            if self.board[by][bx]:
                return False
        return True

    def _on_ground(self):
        p = self.current
        return not self._fits(p.kind, p.rot, p.x, p.y + 1)

    def _fill_queue(self):
        while len(self.queue) < 7:
            bag = list(KINDS)
            self.rng.shuffle(bag)
            self.queue.extend(bag)

    def _spawn(self, kind=None):
        if kind is None:
            self._fill_queue()
            kind = self.queue.pop(0)
            self._fill_queue()
        p = Piece(kind)
        if not self._fits(p.kind, p.rot, p.x, p.y):
            self.current = None
            self._top_out()
            return
        self.current = p
        if self._fits(p.kind, p.rot, p.x, p.y + 1):
            p.y += 1
        self.fall_timer = 0.0
        self.lock_timer = 0.0
        self.lock_resets = 0
        self.lowest_y = p.y
        self.last_rotated = False

    def _top_out(self):
        self.over = True
        self.events.append(("topout", None))

    def _after_move(self):
        self.lock_timer = 0.0
        if self._on_ground():
            self.lock_resets += 1

    @property
    def pending_total(self):
        return sum(self.pending)

    def ghost_cells(self):
        p = self.current
        if not p:
            return []
        y = p.y
        while self._fits(p.kind, p.rot, p.x, y + 1):
            y += 1
        return p.cells(y=y)

    # ---------- player actions ----------
    def move(self, dx):
        p = self.current
        if self.over or not p:
            return False
        if self._fits(p.kind, p.rot, p.x + dx, p.y):
            p.x += dx
            self.last_rotated = False
            self._after_move()
            self.events.append(("move", None))
            return True
        return False

    def rotate(self, d):
        """d = 1 clockwise, -1 counter-clockwise, 2 for 180 degrees."""
        p = self.current
        if self.over or not p or p.kind == "O":
            return False
        new = (p.rot + d) % 4
        if d == 2:
            kicks = KICKS_180
        elif p.kind == "I":
            kicks = KICKS_I[(p.rot, new)]
        else:
            kicks = KICKS_JLSTZ[(p.rot, new)]
        for i, (kx, ky) in enumerate(kicks):
            if self._fits(p.kind, new, p.x + kx, p.y + ky):
                p.x += kx
                p.y += ky
                p.rot = new
                self.last_rotated = True
                self.last_kick = i
                self._after_move()
                self.events.append(("rotate", None))
                return True
        return False

    def hard_drop(self):
        p = self.current
        if self.over or not p:
            return
        d = 0
        while self._fits(p.kind, p.rot, p.x, p.y + 1):
            p.y += 1
            d += 1
        if d:
            self.last_rotated = False
        self.score += 2 * d
        self.events.append(("harddrop", {"distance": d, "cells": p.cells(), "kind": p.kind}))
        self._lock()

    def do_hold(self):
        if self.over or not self.current or self.hold_used:
            return False
        kind = self.current.kind
        if self.hold is None:
            self.hold = kind
            self._spawn()
        else:
            self.hold, kind = kind, self.hold
            self._spawn(kind)
        self.hold_used = True
        self.events.append(("hold", None))
        return True

    def receive_garbage(self, n):
        if n > 0 and not self.over:
            self.pending.append(min(int(n), 20))
            self.events.append(("incoming", n))

    # ---------- simulation ----------
    def update(self, dt, soft=False):
        if self.over or not self.current:
            return
        self.elapsed += dt
        if self.battle:
            self.level = min(15, 1 + int(self.elapsed // 30))
        p = self.current
        interval = gravity_interval(self.level)
        if soft:
            interval = min(interval, SOFT_DROP_INTERVAL)
        if self._on_ground():
            self.fall_timer = 0.0
            self.lock_timer += dt
            if self.lock_timer >= LOCK_DELAY or self.lock_resets >= MAX_LOCK_RESETS:
                self._lock()
            return
        self.fall_timer += dt
        while self.fall_timer >= interval and not self._on_ground():
            self.fall_timer -= interval
            p.y += 1
            self.last_rotated = False
            if soft:
                self.score += 1
            if p.y > self.lowest_y:
                self.lowest_y = p.y
                self.lock_resets = 0
        if self._on_ground():
            self.fall_timer = 0.0

    def _tspin_type(self):
        p = self.current
        if p.kind != "T" or not self.last_rotated:
            return None
        cx, cy = p.x + 1, p.y + 1
        corners = [(cx - 1, cy - 1), (cx + 1, cy - 1), (cx + 1, cy + 1), (cx - 1, cy + 1)]

        def filled(x, y):
            return not (0 <= x < COLS and 0 <= y < ROWS) or self.board[y][x] != 0

        occ = [filled(x, y) for x, y in corners]
        if sum(occ) < 3:
            return None
        front = [(0, 1), (1, 2), (2, 3), (3, 0)][p.rot]
        if (occ[front[0]] and occ[front[1]]) or self.last_kick == 4:
            return "full"
        return "mini"

    def _lock(self):
        p = self.current
        tspin = self._tspin_type()
        cells = p.cells()
        cid = COLOR_ID[p.kind]
        for x, y in cells:
            self.board[y][x] = cid
        self.pieces_placed += 1
        self.current = None
        self.events.append(("lock", None))

        if all(y < HIDDEN_ROWS for _, y in cells):
            self._top_out()
            return

        full_rows = [y for y in range(ROWS) if all(self.board[y])]
        cleared_cells = {y: list(self.board[y]) for y in full_rows}
        n = len(full_rows)
        if n:
            self.board = [row for row in self.board if not all(row)]
            for _ in range(n):
                self.board.insert(0, [0] * COLS)

        lvl = self.level
        attack = 0
        if n:
            self.combo += 1
            difficult = n == 4 or tspin is not None
            if tspin == "full":
                name = "T-SPIN " + CLEAR_NAMES[n]
                base, attack = SCORE_TSPIN[n], ATTACK_TSPIN[n]
            elif tspin == "mini":
                name = "T-SPIN MINI " + CLEAR_NAMES[n]
                base, attack = SCORE_MINI.get(n, 400), ATTACK_MINI.get(n, 1)
            else:
                name = CLEAR_NAMES[n]
                base, attack = SCORE_LINES[n], ATTACK_LINES[n]
            text = [name]
            if difficult and self.b2b:
                base = base * 3 // 2
                attack += 1
                text.insert(0, "BACK-TO-BACK")
            self.b2b = difficult
            attack += COMBO_ATTACK[min(self.combo, len(COMBO_ATTACK) - 1)]
            if self.combo > 0:
                text.append(f"COMBO {self.combo}")
            self.score += base * lvl + 50 * self.combo * lvl
            perfect = not any(any(row) for row in self.board)
            if perfect:
                attack += 10
                self.score += 3000 * lvl
                text.append("PERFECT CLEAR")
            self.lines += n
            if not self.battle:
                new_level = max(self.start_level, self.lines // 10 + 1)
                if new_level > self.level:
                    self.level = new_level
                    self.events.append(("levelup", new_level))
            self.events.append(("clear", {
                "lines": n, "rows": full_rows, "cells": cleared_cells, "tspin": tspin,
                "text": text, "attack": attack, "perfect": perfect,
            }))
        else:
            self.combo = -1
            if tspin == "full":
                self.score += SCORE_TSPIN[0] * lvl
                self.events.append(("clear", {"lines": 0, "rows": [], "cells": {}, "tspin": tspin,
                                              "text": ["T-SPIN"], "attack": 0, "perfect": False}))
            elif tspin == "mini":
                self.score += SCORE_MINI[0] * lvl

        if self.battle and attack > 0:
            # Attack first cancels garbage that is waiting to rise.
            while attack > 0 and self.pending:
                c = min(attack, self.pending[0])
                attack -= c
                self.pending[0] -= c
                if self.pending[0] == 0:
                    self.pending.pop(0)
            if attack > 0:
                self.outgoing.append(attack)
                self.attack_sent += attack

        if n == 0 and self.pending:
            self._apply_garbage()
            if self.over:
                return

        self.hold_used = False
        self._spawn()

    def _apply_garbage(self):
        total = 0
        overflow = False
        while self.pending and total < GARBAGE_CAP_PER_LOCK:
            chunk = min(self.pending[0], GARBAGE_CAP_PER_LOCK - total)
            hole = self.garbage_rng.randrange(COLS)
            for _ in range(chunk):
                if any(self.board[0]):
                    overflow = True
                self.board.pop(0)
                row = [GARBAGE] * COLS
                row[hole] = 0
                self.board.append(row)
            total += chunk
            self.pending[0] -= chunk
            if self.pending[0] == 0:
                self.pending.pop(0)
        self.events.append(("garbage", total))
        if overflow:
            self._top_out()

    # ---------- network ----------
    def snapshot(self):
        p = self.current
        return {
            "t": "state",
            "b": "".join(str(c) for row in self.board for c in row),
            "p": [p.kind, p.rot, p.x, p.y] if p else None,
            "h": self.hold,
            "q": "".join(self.queue[:5]),
            "g": self.pending_total,
            "s": self.score,
            "l": self.lines,
            "n": self.pieces_placed,
            "a": self.attack_sent,
            "e": round(self.elapsed, 2),
            "o": self.over,
        }


class RemoteState:
    """The opponent's board as last reported over the network."""

    def __init__(self):
        self.board = [[0] * COLS for _ in range(ROWS)]
        self.piece = None
        self.hold = None
        self.queue = ""
        self.garbage = 0
        self.score = 0
        self.lines = 0
        self.pieces = 0
        self.attack = 0
        self.elapsed = 0.0
        self.over = False

    def apply(self, m):
        try:
            b = m.get("b")
            if isinstance(b, str) and len(b) == ROWS * COLS and all(c in "012345678" for c in b):
                self.board = [[int(c) for c in b[r * COLS:(r + 1) * COLS]] for r in range(ROWS)]
            p = m.get("p")
            if p and p[0] in SHAPES:
                self.piece = (p[0], int(p[1]) % 4, int(p[2]), int(p[3]))
            else:
                self.piece = None
            h = m.get("h")
            self.hold = h if h in SHAPES else None
            self.queue = "".join(c for c in str(m.get("q", ""))[:5] if c in SHAPES)
            self.garbage = int(m.get("g", 0))
            self.score = int(m.get("s", 0))
            self.lines = int(m.get("l", 0))
            self.pieces = int(m.get("n", 0))
            self.attack = int(m.get("a", 0))
            self.elapsed = float(m.get("e", 0))
            self.over = bool(m.get("o", False))
        except (TypeError, ValueError, IndexError):
            pass

    def piece_cells(self):
        if not self.piece:
            return []
        kind, rot, x, y = self.piece
        return [(x + cx, y + cy) for cx, cy in SHAPES[kind][rot]]

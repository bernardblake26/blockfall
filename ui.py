"""Drawing helpers: boards, pieces, panels, text and popups."""
import pygame

import game as G

W, H = 1200, 720

BG = (13, 15, 26)
PANEL = (26, 29, 48)
PANEL_EDGE = (52, 58, 92)
WELL = (9, 10, 18)
GRID = (28, 31, 50)
TEXT = (228, 231, 242)
DIM = (128, 134, 162)
ACCENT = (255, 198, 70)
RED = (238, 74, 92)
GREEN = (96, 214, 128)
BLUE = (96, 160, 255)

PIECE_COLORS = {
    "I": (40, 200, 226),
    "O": (245, 204, 52),
    "T": (176, 92, 230),
    "S": (88, 206, 100),
    "Z": (234, 76, 88),
    "J": (66, 120, 238),
    "L": (244, 146, 48),
}
CELL_COLORS = {G.COLOR_ID[k]: c for k, c in PIECE_COLORS.items()}
CELL_COLORS[G.GARBAGE] = (104, 108, 124)

_fonts = {}


def font(size, bold=False):
    key = (size, bold)
    if key not in _fonts:
        _fonts[key] = pygame.font.SysFont("segoeui,helveticaneue,arial", size, bold=bold)
    return _fonts[key]


def text(surf, s, size, pos, color=TEXT, anchor="topleft", bold=False):
    img = font(size, bold).render(str(s), True, color)
    rect = img.get_rect(**{anchor: pos})
    surf.blit(img, rect)
    return rect


def wrap(s, size, width, bold=False):
    """Splits text into lines that fit within `width` pixels."""
    f = font(size, bold)
    lines, cur = [], ""
    for word in s.split():
        trial = f"{cur} {word}".strip()
        if f.size(trial)[0] <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines or [""]


def _shade(c, f):
    if f >= 1:
        return tuple(min(255, int(v + (255 - v) * (f - 1))) for v in c)
    return tuple(int(v * f) for v in c)


def draw_cell(surf, x, y, size, color, ghost=False):
    r = pygame.Rect(int(x), int(y), size, size)
    if ghost:
        pygame.draw.rect(surf, _shade(color, 0.75), r.inflate(-2, -2), 2, border_radius=3)
        return
    pygame.draw.rect(surf, _shade(color, 0.55), r, border_radius=3)
    b = max(2, size // 9)
    inner = r.inflate(-b * 2, -b * 2)
    pygame.draw.rect(surf, color, inner, border_radius=2)
    hl = pygame.Rect(inner.left, inner.top, inner.width, max(2, inner.height // 4))
    pygame.draw.rect(surf, _shade(color, 1.35), hl, border_radius=2)


LOGO_B = ["XXXX.", "X...X", "X...X", "XXXX.", "X...X", "X...X", "XXXX."]
LOGO_ROWS = "IJTZLOS"


def draw_logo(size):
    """The app icon: a letter B built from blocks, on a rounded dark tile."""
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    radius = max(3, int(size * 0.22))
    pygame.draw.rect(s, (24, 28, 54), (0, 0, size, size), border_radius=radius)
    if size >= 32:
        pygame.draw.rect(s, (70, 78, 128), (0, 0, size, size), max(1, size // 40), border_radius=radius)
    cell = size // 9 if size >= 48 else max(1, size // 8)
    ox = (size - 5 * cell) // 2 + (cell // 6 if size >= 48 else 0)
    oy = (size - 7 * cell) // 2
    for r, row in enumerate(LOGO_B):
        color = PIECE_COLORS[LOGO_ROWS[r]]
        for c, ch in enumerate(row):
            if ch != "X":
                continue
            x, y = ox + c * cell, oy + r * cell
            if cell >= 8:
                draw_cell(s, x, y, cell, color)
            else:
                pygame.draw.rect(s, color, (x, y, cell, cell))
    return s


def panel(surf, rect, title=None):
    rect = pygame.Rect(rect)
    pygame.draw.rect(surf, PANEL, rect, border_radius=8)
    pygame.draw.rect(surf, PANEL_EDGE, rect, 1, border_radius=8)
    if title:
        text(surf, title, 15, (rect.x + 12, rect.y + 6), DIM, bold=True)
    return rect


def draw_mini(surf, kind, center, cell, faded=False):
    if not kind:
        return
    cells = G.SHAPES[kind][0]
    xs = [c[0] for c in cells]
    ys = [c[1] for c in cells]
    w = (max(xs) - min(xs) + 1) * cell
    h = (max(ys) - min(ys) + 1) * cell
    ox = center[0] - w / 2 - min(xs) * cell
    oy = center[1] - h / 2 - min(ys) * cell
    color = PIECE_COLORS[kind]
    if faded:
        color = _shade(color, 0.4)
    for cx, cy in cells:
        draw_cell(surf, ox + cx * cell, oy + cy * cell, cell, color)


def draw_hold(surf, x, y, w, kind, cell, used=False):
    h = cell * 2 + 50
    panel(surf, (x, y, w, h), "HOLD")
    draw_mini(surf, kind, (x + w / 2, y + 30 + cell), cell, faded=used)
    return h


def draw_queue(surf, x, y, w, kinds, cell, count=5):
    slot = cell * 3
    h = 34 + slot * count
    panel(surf, (x, y, w, h), "NEXT")
    for i, k in enumerate(kinds[:count]):
        c = cell if i == 0 else int(cell * 0.85)
        draw_mini(surf, k, (x + w / 2, y + 30 + slot * i + slot / 2), c)
    return h


def draw_board(surf, ox, oy, cell, board, piece_cells=(), piece_kind=None,
               ghost_cells=(), flashes=(), dim=False):
    w, h = G.COLS * cell, G.VISIBLE_ROWS * cell
    pygame.draw.rect(surf, PANEL_EDGE, (ox - 3, oy - 3, w + 6, h + 6), border_radius=4)
    pygame.draw.rect(surf, WELL, (ox, oy, w, h))
    for c in range(1, G.COLS):
        pygame.draw.line(surf, GRID, (ox + c * cell, oy), (ox + c * cell, oy + h - 1))
    for r in range(1, G.VISIBLE_ROWS):
        pygame.draw.line(surf, GRID, (ox, oy + r * cell), (ox + w - 1, oy + r * cell))

    top = G.HIDDEN_ROWS - 2   # allow pieces just above the field to show
    for y in range(top, G.ROWS):
        row = board[y]
        sy = oy + (y - G.HIDDEN_ROWS) * cell
        for x, v in enumerate(row):
            if v:
                color = CELL_COLORS.get(v, CELL_COLORS[G.GARBAGE])
                if dim:
                    color = _shade(color, 0.45)
                draw_cell(surf, ox + x * cell, sy, cell, color)

    if piece_kind:
        color = PIECE_COLORS[piece_kind]
        for x, y in ghost_cells:
            if y >= G.HIDDEN_ROWS:
                draw_cell(surf, ox + x * cell, oy + (y - G.HIDDEN_ROWS) * cell, cell, color, ghost=True)
        for x, y in piece_cells:
            if y >= top:
                draw_cell(surf, ox + x * cell, oy + (y - G.HIDDEN_ROWS) * cell, cell, color)

    for y, alpha in flashes:
        if y >= G.HIDDEN_ROWS and alpha > 0:
            s = pygame.Surface((w, cell), pygame.SRCALPHA)
            s.fill((255, 255, 255, int(alpha)))
            surf.blit(s, (ox, oy + (y - G.HIDDEN_ROWS) * cell))

    # Danger line marking the top of the visible field
    pygame.draw.line(surf, (70, 40, 54), (ox, oy), (ox + w - 1, oy), 2)


def draw_garbage_meter(surf, x, y, cell, n):
    h = G.VISIBLE_ROWS * cell
    pygame.draw.rect(surf, WELL, (x, y, 8, h), border_radius=3)
    n = min(n, G.VISIBLE_ROWS)
    if n:
        color = RED if n >= 4 else ACCENT
        pygame.draw.rect(surf, color, (x, y + h - n * cell, 8, n * cell), border_radius=3)


def overlay(surf, rect=None, alpha=170):
    rect = pygame.Rect(rect) if rect else surf.get_rect()
    s = pygame.Surface(rect.size, pygame.SRCALPHA)
    s.fill((5, 6, 12, alpha))
    surf.blit(s, rect.topleft)


def stat_lines(surf, x, y, rows, label_w=80):
    for label, value in rows:
        text(surf, label, 14, (x, y + 4), DIM, bold=True)
        text(surf, value, 22, (x, y + 20), TEXT, bold=True)
        y += 52
    return y


def fmt_time(t):
    t = max(0, int(t))
    return f"{t // 60}:{t % 60:02d}"


class Popups:
    """Floating text such as 'T-SPIN DOUBLE' that fades out."""

    def __init__(self):
        self.items = []

    def add(self, lines, color=ACCENT):
        self.items.append([list(lines), 1.6, color])
        self.items = self.items[-3:]

    def update(self, dt):
        for it in self.items:
            it[1] -= dt
        self.items = [it for it in self.items if it[1] > 0]

    def draw(self, surf, cx, y):
        for lines, t, color in self.items:
            alpha = max(0, min(255, int(255 * min(1.0, t / 0.5))))
            rise = int((1.6 - t) * 18)
            for i, line in enumerate(lines):
                minor = line == "BACK-TO-BACK" or line.startswith("COMBO")
                size = 20 if minor else 28
                img = font(size, True).render(line, True, color)
                img.set_alpha(alpha)
                r = img.get_rect(center=(cx, y - rise + i * 30))
                shadow = font(size, True).render(line, True, (0, 0, 0))
                shadow.set_alpha(alpha // 2)
                surf.blit(shadow, r.move(2, 2))
                surf.blit(img, r)


class Flashes:
    """Brief white flash over rows that were just cleared."""

    def __init__(self):
        self.items = []

    def add(self, rows):
        for y in rows:
            self.items.append([y, 0.18])

    def update(self, dt):
        for it in self.items:
            it[1] -= dt
        self.items = [it for it in self.items if it[1] > 0]

    def list(self):
        return [(y, 200 * t / 0.18) for y, t in self.items]

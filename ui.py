"""Blockfall design system: palette, typography, surfaces, blocks and widgets.

Everything expensive (text, cards, shadows, block sprites) is rendered once and cached.
"""
import math
import os
import sys

import pygame

import game as G

W, H = 1200, 720
TITLE_H = 32

# ---------------------------------------------------------------- palette
BG_TOP = (13, 15, 28)
BG_BOTTOM = (6, 7, 14)
SURFACE = (24, 28, 48)          # card base
WELL = (6, 7, 13)
TEXT = (236, 239, 248)
TEXT_2 = (164, 171, 197)
TEXT_3 = (104, 111, 141)
LINE = (255, 255, 255)          # used with low alpha
ACCENT = (124, 141, 255)        # indigo
ACCENT_2 = (183, 134, 255)      # violet, for gradients
GOLD = (255, 203, 112)
GOOD = (94, 220, 150)
BAD = (255, 94, 116)
WARN = (255, 178, 80)

PIECE_COLORS = {
    "I": (68, 200, 232),
    "O": (246, 202, 76),
    "T": (170, 112, 246),
    "S": (94, 210, 132),
    "Z": (240, 94, 112),
    "J": (88, 132, 246),
    "L": (247, 150, 74),
}
GARBAGE_COLOR = (86, 92, 114)
CELL_COLORS = {G.COLOR_ID[k]: c for k, c in PIECE_COLORS.items()}
CELL_COLORS[G.GARBAGE] = GARBAGE_COLOR

# Older names, kept so other modules read naturally
DIM = TEXT_2
RED = BAD
GREEN = GOOD
BLUE = ACCENT
BG = BG_BOTTOM
PANEL = SURFACE
PANEL_EDGE = (52, 58, 92)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def shade(c, f):
    if f >= 1:
        return mix(c, (255, 255, 255), f - 1)
    return tuple(int(v * f) for v in c[:3])


_shade = shade


def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def ease_out_back(t):
    t = max(0.0, min(1.0, t))
    c = 1.70158
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


# ---------------------------------------------------------------- fonts & text
def resource_path(*parts):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)


FONT_FILES = {
    "regular": "Inter-Regular.ttf",
    "medium": "Inter-Medium.ttf",
    "semibold": "Inter-SemiBold.ttf",
    "bold": "Inter-Bold.ttf",
    "display": "InterDisplay-Bold.ttf",
    "black": "InterDisplay-ExtraBold.ttf",
}
_fonts = {}
_text_cache = {}


def font(size, weight="regular"):
    if weight is True:
        weight = "semibold"
    elif weight is False or weight is None:
        weight = "regular"
    key = (size, weight)
    f = _fonts.get(key)
    if f is None:
        path = resource_path("assets", "fonts", FONT_FILES.get(weight, FONT_FILES["regular"]))
        try:
            f = pygame.font.Font(path, size)
        except (OSError, FileNotFoundError):
            f = pygame.font.SysFont("segoeui,arial", size, bold=weight in ("semibold", "bold", "display", "black"))
        _fonts[key] = f
    return f


def render_text(s, size, color=TEXT, weight="regular", tracking=0.0):
    s = str(s)
    key = (s, size, tuple(color[:3]), weight, tracking)
    img = _text_cache.get(key)
    if img is not None:
        return img
    f = font(size, weight)
    if tracking:
        glyphs = [f.render(ch, True, color[:3]) for ch in s]
        width = sum(g.get_width() for g in glyphs) + int(tracking * max(0, len(glyphs) - 1))
        img = pygame.Surface((max(1, width), f.get_height()), pygame.SRCALPHA)
        x = 0.0
        for g in glyphs:
            img.blit(g, (int(x), 0))
            x += g.get_width() + tracking
    else:
        img = f.render(s, True, color[:3])
    if len(_text_cache) > 3000:
        _text_cache.clear()
    _text_cache[key] = img
    return img


def text(surf, s, size, pos, color=TEXT, anchor="topleft", weight="regular", bold=None,
         tracking=0.0, alpha=255):
    if bold:
        weight = "semibold"
    img = render_text(s, size, color, weight, tracking)
    rect = img.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
    if alpha < 255:
        img = img.copy()
        img.set_alpha(max(0, int(alpha)))
    surf.blit(img, rect)
    return rect


def text_size(s, size, weight="regular", tracking=0.0):
    return render_text(s, size, TEXT, weight, tracking).get_size()


def label(surf, s, pos, color=TEXT_3, anchor="topleft", size=11, alpha=255):
    """Small uppercase label with letter spacing, used for section titles."""
    return text(surf, str(s).upper(), size, pos, color, anchor, "semibold", tracking=1.6, alpha=alpha)


def gradient_text(s, size, top, bottom, weight="black", tracking=0.0):
    key = ("grad", s, size, top, bottom, weight, tracking)
    img = _text_cache.get(key)
    if img is not None:
        return img
    base = render_text(s, size, (255, 255, 255), weight, tracking).copy()
    w, h = base.get_size()
    grad = vertical_gradient((w, h), top, bottom)
    base.blit(grad, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    _text_cache[key] = base
    return base


def wrap(s, size, width, weight="regular"):
    f = font(size, weight)
    lines, cur = [], ""
    for word in str(s).split():
        trial = f"{cur} {word}".strip()
        if f.size(trial)[0] <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines or [""]


# ---------------------------------------------------------------- surfaces
def vertical_gradient(size, top, bottom):
    w, h = size
    top = tuple(top) + ((255,) if len(top) == 3 else ())
    bottom = tuple(bottom) + ((255,) if len(bottom) == 3 else ())
    col = pygame.Surface((1, max(1, h)), pygame.SRCALPHA)
    for y in range(h):
        t = y / max(1, h - 1)
        col.set_at((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(4)))
    return pygame.transform.scale(col, (max(1, w), max(1, h)))


def _rounded_mask(size, radius):
    m = pygame.Surface(size, pygame.SRCALPHA)
    pygame.draw.rect(m, (255, 255, 255, 255), m.get_rect(), border_radius=radius)
    return m


def blur(surface, factor=6):
    w, h = surface.get_size()
    small = pygame.transform.smoothscale(surface, (max(1, w // factor), max(1, h // factor)))
    small = pygame.transform.smoothscale(small, (max(1, w // (factor * 2)), max(1, h // (factor * 2))))
    return pygame.transform.smoothscale(small, (w, h))


_cache = {}


def _cached(key, make):
    v = _cache.get(key)
    if v is None:
        v = make()
        _cache[key] = v
    return v


def shadow_surface(size, radius, spread=18, alpha=120):
    def make():
        w, h = size
        pad = spread * 2
        s = pygame.Surface((w + pad * 2, h + pad * 2), pygame.SRCALPHA)
        pygame.draw.rect(s, (0, 0, 0, alpha), (pad, pad, w, h), border_radius=radius)
        return blur(s, 8), pad
    return _cached(("shadow", size, radius, spread, alpha), make)


def card_surface(size, radius=16, tone=SURFACE, alpha=214, border=26, top_light=10):
    def make():
        w, h = size
        body = vertical_gradient((w, h), shade(tone, 1.06) + (alpha,), shade(tone, 0.86) + (alpha,))
        body.blit(_rounded_mask((w, h), radius), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        if top_light:
            hl = vertical_gradient((w, min(h, 60)), (255, 255, 255, top_light), (255, 255, 255, 0))
            m = _rounded_mask((w, h), radius).subsurface((0, 0, w, min(h, 60))).copy()
            hl.blit(m, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            body.blit(hl, (0, 0))
        if border:
            pygame.draw.rect(body, (255, 255, 255, border), body.get_rect(), 1, border_radius=radius)
        return body
    return _cached(("card", size, radius, tone, alpha, border, top_light), make)


def card(surf, rect, radius=16, shadow=True, tone=SURFACE, alpha=214, border=26, glow=None):
    rect = pygame.Rect(rect)
    if shadow:
        sh, pad = shadow_surface(rect.size, radius)
        surf.blit(sh, (rect.x - pad, rect.y - pad + 8))
    if glow:
        g, pad = glow_ring(rect.size, radius, glow)
        surf.blit(g, (rect.x - pad, rect.y - pad), special_flags=pygame.BLEND_RGB_ADD)
    surf.blit(card_surface(rect.size, radius, tone, alpha, border), rect.topleft)
    return rect


def glow_ring(size, radius, color, spread=14, strength=90):
    """Soft glow around a rounded rect. Premultiplied: blit with BLEND_RGB_ADD."""
    def make():
        w, h = size
        pad = spread * 2
        s = pygame.Surface((w + pad * 2, h + pad * 2))
        s.fill((0, 0, 0))
        k = strength / 255
        pygame.draw.rect(s, tuple(int(v * k) for v in color[:3]), (pad, pad, w, h), 3, border_radius=radius)
        return blur(s, 5), pad
    return _cached(("glow", size, radius, tuple(color[:3]), spread, strength), make)


def pill(surf, rect, color, alpha=40, border_alpha=90, radius=None):
    rect = pygame.Rect(rect)
    radius = rect.height // 2 if radius is None else radius
    s = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(s, tuple(color[:3]) + (alpha,), s.get_rect(), border_radius=radius)
    if border_alpha:
        pygame.draw.rect(s, tuple(color[:3]) + (border_alpha,), s.get_rect(), 1, border_radius=radius)
    surf.blit(s, rect)
    return rect


def badge(surf, s, pos, color=ACCENT, anchor="topleft", size=11):
    tw, th = text_size(s.upper(), size, "bold", 1.2)
    r = pygame.Rect(0, 0, tw + 16, th + 6)
    setattr(r, anchor, pos)
    pill(surf, r, color, 46, 110)
    text(surf, s.upper(), size, r.center, shade(color, 1.25), "center", "bold", tracking=1.2)
    return r


def keycap(surf, s, pos, anchor="midleft"):
    tw, th = text_size(s, 12, "semibold")
    r = pygame.Rect(0, 0, max(24, tw + 14), 22)
    setattr(r, anchor, pos)
    sh = pygame.Surface(r.size, pygame.SRCALPHA)
    pygame.draw.rect(sh, (255, 255, 255, 16), sh.get_rect(), border_radius=6)
    pygame.draw.rect(sh, (255, 255, 255, 46), sh.get_rect(), 1, border_radius=6)
    pygame.draw.line(sh, (0, 0, 0, 60), (4, r.height - 1), (r.width - 5, r.height - 1))
    surf.blit(sh, r)
    text(surf, s, 12, r.center, TEXT_2, "center", "semibold")
    return r


def hint_bar(surf, items, pos, anchor="center"):
    """items: list of (keys, description). Draws  [Key] description   [Key] description ..."""
    parts = []
    width = 0
    for keys, desc in items:
        kw = sum(max(24, text_size(k, 12, "semibold")[0] + 14) + 4 for k in keys)
        dw = text_size(desc, 13)[0]
        parts.append((keys, desc, kw, dw))
        width += kw + 6 + dw + 22
    width -= 22
    x = pos[0] - width // 2 if anchor == "center" else (pos[0] - width if anchor == "right" else pos[0])
    y = pos[1]
    for keys, desc, kw, dw in parts:
        for k in keys:
            r = keycap(surf, k, (x, y))
            x = r.right + 4
        text(surf, desc, 13, (x + 2, y), TEXT_3, "midleft")
        x += 6 + dw + 22


def button(surf, rect, s, hot=False, primary=False, enabled=True):
    rect = pygame.Rect(rect)
    if primary and enabled:
        top = shade(ACCENT, 1.12 if hot else 1.0)
        bottom = shade(ACCENT_2, 0.95 if hot else 0.85)
        body = vertical_gradient(rect.size, top, bottom)
        body.blit(_rounded_mask(rect.size, 12), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        sh, pad = shadow_surface(rect.size, 12, 14, 140)
        surf.blit(sh, (rect.x - pad, rect.y - pad + 6))
        if hot:
            g, pad = glow_ring(rect.size, 12, ACCENT, 16, 120)
            surf.blit(g, (rect.x - pad, rect.y - pad), special_flags=pygame.BLEND_RGB_ADD)
        surf.blit(body, rect)
        pygame.draw.rect(surf, shade(ACCENT, 1.3), rect, 1, border_radius=12)
        text(surf, s, 16, rect.center, (255, 255, 255), "center", "semibold")
    else:
        card(surf, rect, 12, shadow=False, alpha=230 if hot else 180, border=60 if hot else 30)
        text(surf, s, 16, rect.center, TEXT if hot and enabled else TEXT_2, "center", "semibold")
    return rect


def avatar(surf, name, center, r=16, color=ACCENT):
    pygame.draw.circle(surf, shade(color, 0.45), center, r)
    pygame.draw.circle(surf, color, center, r, 2)
    initial = (str(name).strip()[:1] or "?").upper()
    text(surf, initial, int(r * 1.05), center, TEXT, "center", "bold")


def horizontal_gradient(size, left, right):
    w, h = max(1, size[0]), max(1, size[1])
    left = tuple(left) + ((255,) if len(left) == 3 else ())
    right = tuple(right) + ((255,) if len(right) == 3 else ())
    row = pygame.Surface((w, 1), pygame.SRCALPHA)
    for x in range(w):
        t = x / max(1, w - 1)
        row.set_at((x, 0), tuple(int(left[i] + (right[i] - left[i]) * t) for i in range(4)))
    return pygame.transform.scale(row, (w, h))


def progress_bar(surf, rect, t, color=ACCENT, color2=ACCENT_2):
    rect = pygame.Rect(rect)
    pill(surf, rect, (255, 255, 255), 16, 0)
    t = max(0.0, min(1.0, t))
    if t > 0:
        fill = pygame.Rect(rect.x, rect.y, max(rect.height, int(rect.width * t)), rect.height)
        g = horizontal_gradient(fill.size, color, color2)
        g.blit(_rounded_mask(fill.size, rect.height // 2), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        surf.blit(g, fill)


# ---------------------------------------------------------------- background
def make_background():
    bg = vertical_gradient((W, H), BG_TOP, BG_BOTTOM).convert()
    glow = pygame.Surface((W // 8, H // 8), pygame.SRCALPHA)
    for (x, y, r, c, a) in [(0.18, 0.10, 46, ACCENT, 46), (0.86, 0.22, 40, ACCENT_2, 34),
                            (0.65, 1.05, 52, (60, 190, 230), 26), (0.02, 0.95, 30, ACCENT_2, 18)]:
        for i in range(8, 0, -1):
            pygame.draw.circle(glow, tuple(c) + (int(a * (1 - i / 9) * 0.6),), (int(x * W / 8), int(y * H / 8)),
                               int(r * i / 8))
    glow = pygame.transform.smoothscale(glow, (W, H))
    bg.blit(glow, (0, 0))
    # faint dot grid
    dots = pygame.Surface((W, H), pygame.SRCALPHA)
    for gx in range(0, W, 36):
        for gy in range(0, H, 36):
            dots.set_at((gx, gy), (255, 255, 255, 14))
    bg.blit(dots, (0, 0))
    # vignette
    vig = pygame.Surface((W // 10, H // 10), pygame.SRCALPHA)
    cx, cy = vig.get_width() / 2, vig.get_height() / 2
    for x in range(vig.get_width()):
        for y in range(vig.get_height()):
            d = math.hypot((x - cx) / cx, (y - cy) / cy)
            vig.set_at((x, y), (0, 0, 0, int(min(1, max(0, d - 0.55) * 1.4) * 150)))
    bg.blit(pygame.transform.smoothscale(vig, (W, H)), (0, 0))
    return bg


def frost(surf, rect=None, tint=(6, 7, 14, 150), factor=7):
    """Frosted-glass overlay: blurs what is already drawn, then tints it."""
    rect = pygame.Rect(rect) if rect else surf.get_rect()
    area = surf.subsurface(rect).copy()
    surf.blit(blur(area, factor), rect.topleft)
    s = pygame.Surface(rect.size, pygame.SRCALPHA)
    s.fill(tint)
    surf.blit(s, rect.topleft)


overlay = frost


# ---------------------------------------------------------------- blocks
def block_sprite(color, size, style="solid"):
    def make():
        s = pygame.Surface((size, size), pygame.SRCALPHA)
        r = max(2, int(size * 0.2))
        inner = pygame.Rect(1, 1, size - 2, size - 2)
        if style == "ghost":
            pygame.draw.rect(s, tuple(color) + (34,), inner, border_radius=r)
            pygame.draw.rect(s, tuple(color) + (150,), inner, max(1, size // 16), border_radius=r)
            return s
        if style == "flat":
            pygame.draw.rect(s, tuple(color) + (255,), inner, border_radius=r)
            return s
        body = vertical_gradient(inner.size, shade(color, 1.22), shade(color, 0.78))
        body.blit(_rounded_mask(inner.size, r), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        s.blit(body, inner.topleft)
        pygame.draw.rect(s, shade(color, 0.5) + (255,), inner, 1, border_radius=r)
        # specular highlight on the top edge
        hl = pygame.Rect(inner.x + r // 2 + 1, inner.y + 2, inner.width - r - 2, max(1, size // 10))
        pygame.draw.rect(s, (255, 255, 255, 80), hl, border_radius=hl.height)
        if style == "dim":
            veil = pygame.Surface((size, size), pygame.SRCALPHA)
            veil.fill((6, 7, 13, 150))
            veil.blit(_rounded_mask((size, size), r), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            s.blit(veil, (0, 0))
        return s
    return _cached(("block", tuple(color[:3]), size, style), make)


def draw_cell(surf, x, y, size, color, ghost=False):
    surf.blit(block_sprite(tuple(color[:3]), size, "ghost" if ghost else "solid"), (int(x), int(y)))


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
    spr = block_sprite(PIECE_COLORS[kind], cell, "dim" if faded else "solid")
    for cx, cy in cells:
        surf.blit(spr, (int(ox + cx * cell), int(oy + cy * cell)))


def well_surface(cell):
    def make():
        w, h = G.COLS * cell, G.VISIBLE_ROWS * cell
        s = vertical_gradient((w, h), (12, 14, 26, 238), (5, 6, 12, 246))
        for c in range(1, G.COLS):
            for r in range(1, G.VISIBLE_ROWS):
                s.fill((255, 255, 255, 30), (c * cell - 1, r * cell - 1, 2, 2))
        return s
    return _cached(("well", cell), make)


def draw_well(surf, ox, oy, cell, danger=0.0, glow_color=ACCENT):
    w, h = G.COLS * cell, G.VISIBLE_ROWS * cell
    frame = pygame.Rect(ox - 6, oy - 6, w + 12, h + 12)
    sh, pad = shadow_surface(frame.size, 14, 22, 150)
    surf.blit(sh, (frame.x - pad, frame.y - pad + 10))
    color = mix(glow_color, BAD, danger) if danger else glow_color
    g, pad = glow_ring(frame.size, 14, color, 16, 70 + int(110 * danger))
    surf.blit(g, (frame.x - pad, frame.y - pad), special_flags=pygame.BLEND_RGB_ADD)
    surf.blit(card_surface(frame.size, 14, (20, 23, 40), 235, 40, 0), frame.topleft)
    surf.blit(well_surface(cell), (ox, oy))
    if danger:
        edge = pygame.Surface(frame.size, pygame.SRCALPHA)
        pygame.draw.rect(edge, BAD + (int(140 * danger),), edge.get_rect(), 2, border_radius=14)
        surf.blit(edge, frame.topleft)


def draw_board(surf, ox, oy, cell, board, piece_cells=(), piece_kind=None, ghost_cells=(),
               flashes=(), dim=False, danger=0.0, glow_color=ACCENT):
    draw_well(surf, ox, oy, cell, danger, glow_color)
    top = G.HIDDEN_ROWS - 1
    style = "dim" if dim else "solid"
    for y in range(top, G.ROWS):
        sy = oy + (y - G.HIDDEN_ROWS) * cell
        for x, v in enumerate(board[y]):
            if v:
                surf.blit(block_sprite(CELL_COLORS.get(v, GARBAGE_COLOR), cell, style), (ox + x * cell, sy))
    if piece_kind:
        draw_board_piece(surf, ox, oy, cell, piece_cells, piece_kind, ghost_cells, dim)
    for y, alpha in flashes:
        if y >= G.HIDDEN_ROWS and alpha > 0:
            s = pygame.Surface((G.COLS * cell, cell), pygame.SRCALPHA)
            s.fill((255, 255, 255, int(alpha)))
            surf.blit(s, (ox, oy + (y - G.HIDDEN_ROWS) * cell))


def draw_board_piece(surf, ox, oy, cell, piece_cells, piece_kind, ghost_cells=(), dim=False):
    color = PIECE_COLORS[piece_kind]
    gs = block_sprite(color, cell, "ghost")
    for x, y in ghost_cells:
        if y >= G.HIDDEN_ROWS:
            surf.blit(gs, (ox + x * cell, oy + (y - G.HIDDEN_ROWS) * cell))
    ps = block_sprite(color, cell, "dim" if dim else "solid")
    for x, y in piece_cells:
        if y >= G.HIDDEN_ROWS - 1:
            surf.blit(ps, (ox + x * cell, oy + (y - G.HIDDEN_ROWS) * cell))


def danger_level(board):
    """0..1 depending on how close the stack is to the top of the field."""
    for y in range(G.HIDDEN_ROWS, G.ROWS):
        if any(board[y]):
            depth = y - G.HIDDEN_ROWS
            return max(0.0, min(1.0, (6 - depth) / 6))
    return 0.0


def draw_garbage_meter(surf, x, y, cell, n, width=8):
    h = G.VISIBLE_ROWS * cell
    track = pygame.Rect(x, y, width, h)
    pygame.draw.rect(surf, (14, 16, 28), track, border_radius=width // 2)
    pygame.draw.rect(surf, (40, 44, 70), track, 1, border_radius=width // 2)
    n = min(n, G.VISIBLE_ROWS)
    for i in range(n):
        seg = pygame.Rect(x + 1, y + h - (i + 1) * cell + 2, width - 2, cell - 3)
        color = BAD if n >= 6 else WARN
        pygame.draw.rect(surf, color, seg, border_radius=2)


def side_card(surf, x, y, w, h, title):
    r = card(surf, (x, y, w, h), 16)
    label(surf, title, (x + 16, y + 14))
    return r


def draw_hold(surf, x, y, w, kind, cell, used=False):
    h = 112
    side_card(surf, x, y, w, h, "Hold")
    draw_mini(surf, kind, (x + w / 2, y + 66), cell, faded=used)
    return h


def draw_queue(surf, x, y, w, kinds, cell, count=5):
    slot = int(cell * 2.9)
    h = 44 + slot * count
    side_card(surf, x, y, w, h, "Next")
    for i, k in enumerate(kinds[:count]):
        c = cell if i == 0 else int(cell * 0.82)
        draw_mini(surf, k, (x + w / 2, y + 40 + slot * i + slot / 2), c, faded=False)
    return h


def stat(surf, x, y, name, value, big=False, color=TEXT):
    label(surf, name, (x, y))
    text(surf, value, 28 if big else 20, (x, y + 16), color, weight="display" if big else "semibold")
    return y + (58 if big else 48)


def fmt_time(t):
    t = max(0, int(t))
    return f"{t // 60}:{t % 60:02d}"


# ---------------------------------------------------------------- logo
LOGO_B = ["XXXX.", "X...X", "X...X", "XXXX.", "X...X", "X...X", "XXXX."]
LOGO_ROWS = "IJTZLOS"


def draw_logo(size):
    """The app icon: a letter B built from blocks, on a rounded dark tile."""
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    radius = max(3, int(size * 0.22))
    tile = vertical_gradient((size, size), (30, 34, 64), (14, 16, 32))
    tile.blit(_rounded_mask((size, size), radius), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    s.blit(tile, (0, 0))
    if size >= 32:
        pygame.draw.rect(s, (86, 96, 160, 255), (0, 0, size, size), max(1, size // 40), border_radius=radius)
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
                s.blit(block_sprite(color, cell), (x, y))
            else:
                pygame.draw.rect(s, color, (x, y, cell, cell))
    return s

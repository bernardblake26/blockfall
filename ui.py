"""Blockfall design system: a neon synthwave look.

Palette, typography (Orbitron for display, Exo 2 for body), chamfered neon panels, glowing text,
neon-tube blocks and the sunset-and-grid backdrop. Everything expensive is rendered once and cached.
Glows are premultiplied colour on black and are blitted with BLEND_RGB_ADD.
"""
import math
import os
import random
import sys

import pygame

import game as G

W, H = 1200, 720
TITLE_H = 32

# ---------------------------------------------------------------- palette
BG_TOP = (7, 3, 20)
BG_BOTTOM = (5, 2, 12)
SURFACE = (20, 9, 44)           # panel base
WELL = (5, 2, 13)
TEXT = (244, 238, 255)
TEXT_2 = (192, 176, 228)
TEXT_3 = (134, 114, 182)
LINE = (255, 255, 255)
PINK = (255, 46, 160)
CYAN = (38, 226, 255)
PURPLE = (164, 84, 255)
ACCENT = PINK                   # main highlight
ACCENT_2 = CYAN                 # secondary highlight
EDGE = (124, 72, 230)           # default panel outline
LABEL = (98, 206, 240)          # small caps labels
GOLD = (255, 206, 64)
GOOD = (54, 255, 170)
BAD = (255, 56, 96)
WARN = (255, 150, 46)
SUN_TOP = (255, 226, 92)
SUN_BOTTOM = (255, 38, 140)

PIECE_COLORS = {
    "I": (30, 232, 255),
    "O": (255, 226, 52),
    "T": (196, 86, 255),
    "S": (52, 255, 140),
    "Z": (255, 48, 110),
    "J": (66, 118, 255),
    "L": (255, 146, 36),
}
GARBAGE_COLOR = (104, 82, 140)
CELL_COLORS = {G.COLOR_ID[k]: c for k, c in PIECE_COLORS.items()}
CELL_COLORS[G.GARBAGE] = GARBAGE_COLOR

# Older names, kept so other modules read naturally
DIM = TEXT_2
RED = BAD
GREEN = GOOD
BLUE = CYAN
BG = BG_BOTTOM
PANEL = SURFACE
PANEL_EDGE = EDGE


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def shade(c, f):
    if f >= 1:
        return mix(c, (255, 255, 255), min(1.0, f - 1))
    return tuple(int(v * f) for v in c[:3])


_shade = shade


def scale(c, k):
    """Colour times k, for premultiplied glows."""
    return tuple(max(0, min(255, int(v * k))) for v in c[:3])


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
    "regular": "Exo2-Regular.ttf",
    "medium": "Exo2-Medium.ttf",
    "semibold": "Exo2-SemiBold.ttf",
    "bold": "Exo2-Bold.ttf",
    "orb": "Orbitron-Medium.ttf",
    "display": "Orbitron-Bold.ttf",
    "black": "Orbitron-Black.ttf",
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
            f = pygame.font.SysFont("segoeui,arial", size, bold=weight not in ("regular", "medium"))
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


def label(surf, s, pos, color=LABEL, anchor="topleft", size=12, alpha=255):
    """Small uppercase label with wide letter spacing, used for section titles."""
    return text(surf, str(s).upper(), size, pos, color, anchor, "orb", tracking=2.2, alpha=alpha)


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


def _glow_of(s, size, color, weight, tracking, strength, spread):
    """Premultiplied blurred glow for a piece of text: blit with BLEND_RGB_ADD."""
    img = render_text(s, size, scale(color, strength), weight, tracking)
    w, h = img.get_size()
    pad = spread * 2
    solid = pygame.Surface((w + pad * 2, h + pad * 2))
    solid.fill((0, 0, 0))
    solid.blit(img, (pad, pad))
    return blur(solid, max(2, spread // 2)), pad


def neon(s, size, color, weight="black", tracking=0.0, core=None, strength=0.9, spread=None, top=None):
    """(glow, core, pad) for glowing text. core defaults to a near-white tint of color;
    give top to draw the core as a vertical gradient from top to core."""
    spread = spread or max(4, size // 4)
    key = ("neon", s, size, tuple(color), weight, tracking, core, strength, spread, top)
    v = _cache.get(key)
    if v is None:
        core_color = core or mix(color, (255, 255, 255), 0.6)
        if top:
            img = gradient_text(s, size, top, core_color, weight, tracking)
        else:
            img = render_text(s, size, core_color, weight, tracking)
        glow, pad = _glow_of(s, size, color, weight, tracking, strength, spread)
        v = (glow, img, pad)
        _cache[key] = v
    return v


def neon_text(surf, s, size, pos, color=PINK, anchor="topleft", weight="black", tracking=0.0, alpha=255,
              core=None, strength=0.9, spread=None, top=None, zoom=1.0):
    glow, img, pad = neon(s, size, color, weight, tracking, core, strength, spread, top)
    if zoom != 1.0:
        img = pygame.transform.smoothscale(img, (max(1, int(img.get_width() * zoom)),
                                                 max(1, int(img.get_height() * zoom))))
        glow = pygame.transform.smoothscale(glow, (max(1, int(glow.get_width() * zoom)),
                                                   max(1, int(glow.get_height() * zoom))))
        pad = int(pad * zoom)
    rect = img.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
    if alpha < 255:
        a = max(0, int(alpha))
        glow = glow.copy()
        glow.fill((a, a, a), special_flags=pygame.BLEND_RGB_MULT)
        img = img.copy()
        img.set_alpha(a)
    surf.blit(glow, (rect.x - pad, rect.y - pad), special_flags=pygame.BLEND_RGB_ADD)
    surf.blit(img, rect)
    return rect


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


def horizontal_gradient(size, left, right):
    w, h = max(1, size[0]), max(1, size[1])
    left = tuple(left) + ((255,) if len(left) == 3 else ())
    right = tuple(right) + ((255,) if len(right) == 3 else ())
    row = pygame.Surface((w, 1), pygame.SRCALPHA)
    for x in range(w):
        t = x / max(1, w - 1)
        row.set_at((x, 0), tuple(int(left[i] + (right[i] - left[i]) * t) for i in range(4)))
    return pygame.transform.scale(row, (w, h))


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


def chamfer_points(w, h, cut):
    """A rectangle with its top-left and bottom-right corners cut at 45 degrees."""
    return [(cut, 0), (w - 1, 0), (w - 1, h - 1 - cut), (w - 1 - cut, h - 1), (0, h - 1), (0, cut)]


def _cut_for(radius, size):
    return int(max(4, min(18, radius * 0.75, size[1] * 0.3)))


def _mask(size, cut):
    m = pygame.Surface(size, pygame.SRCALPHA)
    pygame.draw.polygon(m, (255, 255, 255, 255), chamfer_points(size[0], size[1], cut))
    return m


def _rounded_mask(size, radius):
    m = pygame.Surface(size, pygame.SRCALPHA)
    pygame.draw.rect(m, (255, 255, 255, 255), m.get_rect(), border_radius=radius)
    return m


def shadow_surface(size, radius, spread=18, alpha=120):
    def make():
        w, h = size
        pad = spread * 2
        s = pygame.Surface((w + pad * 2, h + pad * 2), pygame.SRCALPHA)
        s.blit(_mask((w, h), _cut_for(radius, size)), (pad, pad))
        s.fill((0, 0, 0, alpha), special_flags=pygame.BLEND_RGBA_MIN)
        return blur(s, 8), pad
    return _cached(("shadow", size, radius, spread, alpha), make)


def card_surface(size, radius=16, tone=SURFACE, alpha=214, border=26, top_light=10, edge=EDGE):
    def make():
        w, h = size
        cut = _cut_for(radius, size)
        body = vertical_gradient((w, h), shade(tone, 1.18) + (alpha,), shade(tone, 0.72) + (alpha,))
        body.blit(_mask((w, h), cut), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        if border:
            a = min(255, int(border * 3.4))
            pts = chamfer_points(w, h, cut)
            pygame.draw.lines(body, tuple(edge) + (a,), True, pts, 1)
            if top_light:
                # a bright accent along the top edge, next to the cut corner
                seg = min(w - cut - 8, max(24, w // 5))
                pygame.draw.line(body, tuple(shade(edge, 1.35)) + (min(255, a + 90),), (cut, 0), (cut + seg, 0), 2)
                pygame.draw.line(body, tuple(shade(edge, 1.35)) + (min(255, a + 90),), (0, cut), (cut, 0), 2)
        return body
    return _cached(("card", size, radius, tone, alpha, border, top_light, edge), make)


def card(surf, rect, radius=16, shadow=True, tone=SURFACE, alpha=214, border=26, glow=None, edge=None):
    rect = pygame.Rect(rect)
    if shadow:
        sh, pad = shadow_surface(rect.size, radius)
        surf.blit(sh, (rect.x - pad, rect.y - pad + 8))
    edge = edge or (glow if glow else EDGE)
    if glow:
        g, pad = glow_ring(rect.size, radius, glow)
        surf.blit(g, (rect.x - pad, rect.y - pad), special_flags=pygame.BLEND_RGB_ADD)
    surf.blit(card_surface(rect.size, radius, tone, alpha, border, 10, tuple(edge)), rect.topleft)
    return rect


def glow_ring(size, radius, color, spread=14, strength=90):
    """Soft neon glow around a chamfered panel. Premultiplied: blit with BLEND_RGB_ADD."""
    def make():
        w, h = size
        pad = spread * 2
        s = pygame.Surface((w + pad * 2, h + pad * 2))
        s.fill((0, 0, 0))
        k = strength / 255
        pts = [(x + pad, y + pad) for x, y in chamfer_points(w, h, _cut_for(radius, size))]
        pygame.draw.lines(s, scale(color, k * 1.6), True, pts, 4)
        return blur(s, 5), pad
    return _cached(("glow", size, radius, tuple(color[:3]), spread, strength), make)


def pill(surf, rect, color, alpha=40, border_alpha=90, radius=None):
    """A small chamfered tag."""
    rect = pygame.Rect(rect)
    cut = min(7, rect.height // 3) if radius is None or radius > 3 else radius
    s = pygame.Surface(rect.size, pygame.SRCALPHA)
    pts = chamfer_points(rect.width, rect.height, cut)
    pygame.draw.polygon(s, tuple(color[:3]) + (alpha,), pts)
    if border_alpha:
        pygame.draw.lines(s, tuple(color[:3]) + (min(255, border_alpha),), True, pts, 1)
    surf.blit(s, rect)
    return rect


def badge(surf, s, pos, color=ACCENT, anchor="topleft", size=11):
    tw, th = text_size(s.upper(), size, "display", 1.6)
    r = pygame.Rect(0, 0, tw + 18, th + 8)
    setattr(r, anchor, pos)
    pill(surf, r, color, 50, 200)
    text(surf, s.upper(), size, r.center, shade(color, 1.35), "center", "display", tracking=1.6)
    return r


def keycap(surf, s, pos, anchor="midleft"):
    tw, th = text_size(s, 13, "semibold")
    r = pygame.Rect(0, 0, max(28, tw + 16), 24)
    setattr(r, anchor, pos)
    pill(surf, r, (110, 70, 200), 60, 170)
    pygame.draw.line(surf, (60, 30, 110), (r.x + 5, r.bottom), (r.right - 2, r.bottom))
    text(surf, s, 13, r.center, TEXT, "center", "semibold")
    return r


def hint_bar(surf, items, pos, anchor="center"):
    """items: list of (keys, description). Draws  [Key] description   [Key] description ..."""
    parts = []
    width = 0
    for keys, desc in items:
        kw = sum(max(28, text_size(k, 13, "semibold")[0] + 16) + 4 for k in keys)
        dw = text_size(desc, 14, "medium")[0]
        parts.append((keys, desc, kw, dw))
        width += kw + 6 + dw + 24
    width -= 24
    x = pos[0] - width // 2 if anchor == "center" else (pos[0] - width if anchor == "right" else pos[0])
    y = pos[1]
    for keys, desc, kw, dw in parts:
        for k in keys:
            r = keycap(surf, k, (x, y))
            x = r.right + 4
        text(surf, desc, 14, (x + 2, y), TEXT_2, "midleft", "medium")
        x += 6 + dw + 24


def button(surf, rect, s, hot=False, primary=False, enabled=True):
    rect = pygame.Rect(rect)
    cut = min(12, rect.height // 3)
    pts = chamfer_points(rect.width, rect.height, cut)
    label_s = s.upper()
    size = 15 if primary else 14
    while size > 10 and text_size(label_s, size, "display", 2)[0] > rect.width - 28:
        size -= 1
    if primary and enabled:
        if hot:
            g, pad = glow_ring(rect.size, 14, PINK, 16, 150)
            surf.blit(g, (rect.x - pad, rect.y - pad), special_flags=pygame.BLEND_RGB_ADD)
        body = horizontal_gradient(rect.size, shade(PINK, 1.08 if hot else 0.92), shade(PURPLE, 1.05 if hot else 0.85))
        body.blit(_mask(rect.size, cut), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        surf.blit(body, rect)
        pygame.draw.lines(surf, shade(PINK, 1.45), True, [(x + rect.x, y + rect.y) for x, y in pts], 1)
        text(surf, label_s, size, rect.center, (255, 255, 255), "center", "display", tracking=2)
    else:
        edge = CYAN if hot and enabled else EDGE
        if hot and enabled:
            g, pad = glow_ring(rect.size, 14, CYAN, 14, 90)
            surf.blit(g, (rect.x - pad, rect.y - pad), special_flags=pygame.BLEND_RGB_ADD)
        s2 = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.polygon(s2, SURFACE + (230 if hot else 190,), pts)
        pygame.draw.lines(s2, tuple(edge) + (255 if hot else 170,), True, pts, 1)
        surf.blit(s2, rect)
        color = TEXT if hot and enabled else (TEXT_2 if enabled else TEXT_3)
        text(surf, label_s, size, rect.center, color, "center", "display", tracking=2)
    return rect


def avatar(surf, name, center, r=16, color=ACCENT):
    g = _cached(("avatar_glow", r, tuple(color)), lambda: _ring_glow(r, color))
    surf.blit(g, (center[0] - g.get_width() // 2, center[1] - g.get_height() // 2), special_flags=pygame.BLEND_RGB_ADD)
    pygame.draw.circle(surf, shade(color, 0.22), center, r)
    pygame.draw.circle(surf, color, center, r, 2)
    initial = (str(name).strip()[:1] or "?").upper()
    text(surf, initial, int(r * 0.95), (center[0], center[1] + 1), TEXT, "center", "black")


def _ring_glow(r, color):
    size = r * 4
    s = pygame.Surface((size, size))
    s.fill((0, 0, 0))
    pygame.draw.circle(s, scale(color, 0.8), (size // 2, size // 2), r + 1, 4)
    return blur(s, 4)


def progress_bar(surf, rect, t, color=ACCENT, color2=ACCENT_2):
    rect = pygame.Rect(rect)
    pygame.draw.rect(surf, (28, 14, 56), rect)
    t = max(0.0, min(1.0, t))
    if t > 0:
        fill = pygame.Rect(rect.x, rect.y, max(2, int(rect.width * t)), rect.height)
        surf.blit(horizontal_gradient(fill.size, color, color2), fill)
        tip = pygame.Rect(fill.right - 2, rect.y - 2, 3, rect.height + 4)
        pygame.draw.rect(surf, shade(color2, 1.5), tip)


# ---------------------------------------------------------------- backdrop
# Backdrop styles: horizon height, sun centre and radius, and how much it is dimmed.
BACKDROPS = {
    "menu": {"horizon": 352, "sun": (W // 2, 316), "r": 150, "dim": 0.0},
    "page": {"horizon": 600, "sun": (W // 2, 590), "r": 230, "dim": 0.35},
    "game": {"horizon": 610, "sun": (W // 2, 600), "r": 260, "dim": 0.55},
}


def _sun(r):
    d = r * 2
    s = vertical_gradient((d, d), SUN_TOP, SUN_BOTTOM)
    m = pygame.Surface((d, d), pygame.SRCALPHA)
    pygame.draw.circle(m, (255, 255, 255, 255), (r, r), r)
    # the classic cut stripes, thicker toward the bottom
    y = int(d * 0.5)
    gap = 2
    while y < d:
        m.fill((0, 0, 0, 0), (0, y, d, gap))
        y += gap + max(4, int((d - y) * 0.18))
        gap += 1
    s.blit(m, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return s


def _mountains(horizon, rnd):
    """Two ridges of low, jagged hills on the horizon, lower toward the middle."""
    layer = pygame.Surface((W, H), pygame.SRCALPHA)
    for depth, color, edge, amp in ((0, (24, 8, 52), (150, 60, 220), 70), (1, (14, 4, 32), (255, 46, 160), 44)):
        pts = [(0, horizon)]
        x = 0
        while x <= W:
            centre = abs(x - W / 2) / (W / 2)
            h = amp * (0.15 + 0.85 * centre ** 1.6) * rnd.uniform(0.55, 1.0)
            pts.append((x, horizon - h))
            x += rnd.randint(28, 64)
        pts.append((W, horizon))
        pygame.draw.polygon(layer, color + (255,), pts)
        pygame.draw.lines(layer, edge + (150 if depth else 90,), False, pts[1:-1], 1)
    return layer


def make_background(style="menu"):
    """The static part of the backdrop: night sky, stars, sun, hills and the floor."""
    def make():
        cfg = BACKDROPS[style]
        horizon, (sx, sy), r = cfg["horizon"], cfg["sun"], cfg["r"]
        rnd = random.Random(7)
        bg = pygame.Surface((W, H))
        sky = vertical_gradient((W, horizon), (6, 2, 18), (64, 12, 76))
        bg.blit(sky, (0, 0))
        floor = vertical_gradient((W, H - horizon), (22, 4, 40), (4, 1, 12))
        bg.blit(floor, (0, horizon))
        for _ in range(170):
            x, y = rnd.randrange(W), rnd.randrange(int(horizon * 0.85))
            b = rnd.randint(60, 230) * (1 - y / horizon * 0.6)
            bg.set_at((x, y), (int(b), int(b * 0.9), int(min(255, b * 1.1))))
        # sun with a soft halo, sitting on the horizon
        halo = pygame.Surface((r * 5, r * 5))
        halo.fill((0, 0, 0))
        pygame.draw.circle(halo, (150, 24, 96), (r * 5 // 2, r * 5 // 2), int(r * 1.25))
        halo = blur(halo, 10)
        bg.blit(halo, (sx - r * 5 // 2, sy - r * 5 // 2), special_flags=pygame.BLEND_RGB_ADD)
        sun = _sun(r)
        clip = sun.subsurface((0, 0, r * 2, max(1, min(r * 2, horizon - (sy - r))))).copy()
        bg.blit(clip, (sx - r, sy - r))
        bg.blit(_mountains(horizon, rnd), (0, 0))
        # horizon line
        line = pygame.Surface((W, 24))
        line.fill((0, 0, 0))
        pygame.draw.line(line, (255, 60, 180), (0, 12), (W, 12), 3)
        bg.blit(blur(line, 4), (0, horizon - 12), special_flags=pygame.BLEND_RGB_ADD)
        pygame.draw.line(bg, (255, 150, 220), (0, horizon), (W, horizon), 1)
        if cfg["dim"]:
            veil = pygame.Surface((W, H), pygame.SRCALPHA)
            veil.fill((4, 1, 12, int(255 * cfg["dim"])))
            bg.blit(veil, (0, 0))
        return bg.convert() if pygame.display.get_surface() else bg
    return _cached(("background", style), make)


def frost(surf, rect=None, tint=(8, 3, 22, 168), factor=7):
    """Blurs what is already drawn, then tints it, for overlays."""
    rect = pygame.Rect(rect) if rect else surf.get_rect()
    area = surf.subsurface(rect).copy()
    surf.blit(blur(area, factor), rect.topleft)
    s = pygame.Surface(rect.size, pygame.SRCALPHA)
    s.fill(tint)
    surf.blit(s, rect.topleft)
    # faint scanlines
    lines = _cached(("scan", rect.size), lambda: _scanlines(rect.size))
    surf.blit(lines, rect.topleft)


def _scanlines(size):
    s = pygame.Surface(size, pygame.SRCALPHA)
    for y in range(0, size[1], 3):
        s.fill((0, 0, 0, 40), (0, y, size[0], 1))
    return s


overlay = frost


# ---------------------------------------------------------------- blocks
def block_sprite(color, size, style="solid"):
    def make():
        s = pygame.Surface((size, size), pygame.SRCALPHA)
        inner = pygame.Rect(1, 1, size - 2, size - 2)
        r = max(1, size // 10)
        if style == "ghost":
            pygame.draw.rect(s, tuple(color) + (26,), inner, border_radius=r)
            pygame.draw.rect(s, tuple(color) + (170,), inner, 1, border_radius=r)
            return s
        if style == "flat":
            pygame.draw.rect(s, tuple(color) + (255,), inner, border_radius=r)
            return s
        body = vertical_gradient(inner.size, shade(color, 0.72), shade(color, 0.34))
        body.blit(_rounded_mask(inner.size, r), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        s.blit(body, inner.topleft)
        bw = 2 if size >= 18 else 1
        pygame.draw.rect(s, tuple(shade(color, 1.12)) + (255,), inner, bw, border_radius=r)
        if size >= 14:
            core = inner.inflate(-size * 0.42, -size * 0.42)
            pygame.draw.rect(s, tuple(shade(color, 1.45)) + (120,), core, 1)
            pygame.draw.line(s, (255, 255, 255, 120), (inner.x + bw + 1, inner.y + bw),
                             (inner.right - bw - 3, inner.y + bw))
        if style == "dim":
            veil = pygame.Surface((size, size), pygame.SRCALPHA)
            veil.fill((5, 2, 13, 165))
            s.blit(veil, (0, 0), special_flags=0)
            s.blit(_rounded_mask((size, size), r), (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        return s
    return _cached(("block", tuple(color[:3]), size, style), make)


def block_glow(color, size, strength=0.3):
    """Premultiplied halo for one block; blit with BLEND_RGB_ADD at (x - pad, y - pad)."""
    def make():
        pad = size // 2
        s = pygame.Surface((size + pad * 2, size + pad * 2))
        s.fill((0, 0, 0))
        pygame.draw.rect(s, scale(color, strength), (pad, pad, size, size))
        return blur(s, max(2, size // 6)), pad
    return _cached(("bglow", tuple(color[:3]), size, strength), make)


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
    color = PIECE_COLORS[kind]
    spr = block_sprite(color, cell, "dim" if faded else "solid")
    if not faded:
        g, pad = block_glow(color, cell, 0.32)
        for cx, cy in cells:
            surf.blit(g, (int(ox + cx * cell) - pad, int(oy + cy * cell) - pad), special_flags=pygame.BLEND_RGB_ADD)
    for cx, cy in cells:
        surf.blit(spr, (int(ox + cx * cell), int(oy + cy * cell)))


def well_surface(cell):
    def make():
        w, h = G.COLS * cell, G.VISIBLE_ROWS * cell
        s = vertical_gradient((w, h), (10, 3, 26, 255), (4, 1, 12, 255))
        for c in range(1, G.COLS):
            s.fill((90, 50, 170, 34), (c * cell, 0, 1, h))
        for r in range(1, G.VISIBLE_ROWS):
            s.fill((90, 50, 170, 34), (0, r * cell, w, 1))
        return s
    return _cached(("well", cell), make)


def draw_well(surf, ox, oy, cell, danger=0.0, glow_color=CYAN):
    w, h = G.COLS * cell, G.VISIBLE_ROWS * cell
    frame = pygame.Rect(ox - 4, oy - 4, w + 8, h + 8)
    color = mix(glow_color, BAD, danger) if danger else glow_color
    g, pad = glow_ring(frame.size, 4, color, 16, 80 + int(120 * danger))
    surf.blit(g, (frame.x - pad, frame.y - pad), special_flags=pygame.BLEND_RGB_ADD)
    surf.blit(well_surface(cell), (ox, oy))
    pygame.draw.rect(surf, (8, 3, 20), frame, 3)
    pygame.draw.rect(surf, color, frame, 2)
    pygame.draw.rect(surf, shade(color, 1.5), frame.inflate(-1, -1), 1)
    # corner brackets
    k = 14
    for (x, y, dx, dy) in ((frame.x, frame.y, 1, 1), (frame.right - 1, frame.y, -1, 1),
                           (frame.x, frame.bottom - 1, 1, -1), (frame.right - 1, frame.bottom - 1, -1, -1)):
        x0, y0 = x - 4 * dx, y - 4 * dy
        pygame.draw.lines(surf, shade(color, 1.4), False, [(x0 + k * dx, y0), (x0, y0), (x0, y0 + k * dy)], 2)


def draw_board(surf, ox, oy, cell, board, piece_cells=(), piece_kind=None, ghost_cells=(),
               flashes=(), dim=False, danger=0.0, glow_color=CYAN):
    draw_well(surf, ox, oy, cell, danger, glow_color)
    top = G.HIDDEN_ROWS - 1
    style = "dim" if dim else "solid"
    cells = []
    for y in range(top, G.ROWS):
        sy = oy + (y - G.HIDDEN_ROWS) * cell
        for x, v in enumerate(board[y]):
            if v:
                cells.append((ox + x * cell, sy, CELL_COLORS.get(v, GARBAGE_COLOR)))
    if not dim:
        for x, y, color in cells:
            g, pad = block_glow(color, cell, 0.22)
            surf.blit(g, (x - pad, y - pad), special_flags=pygame.BLEND_RGB_ADD)
    for x, y, color in cells:
        surf.blit(block_sprite(color, cell, style), (x, y))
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
    shown = [(ox + x * cell, oy + (y - G.HIDDEN_ROWS) * cell) for x, y in piece_cells if y >= G.HIDDEN_ROWS - 1]
    if not dim:
        g, pad = block_glow(color, cell, 0.45)
        for x, y in shown:
            surf.blit(g, (x - pad, y - pad), special_flags=pygame.BLEND_RGB_ADD)
    for x, y in shown:
        surf.blit(ps, (x, y))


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
    pygame.draw.rect(surf, (14, 5, 30), track)
    pygame.draw.rect(surf, (70, 40, 130), track, 1)
    n = min(n, G.VISIBLE_ROWS)
    color = BAD if n >= 6 else WARN
    for i in range(n):
        seg = pygame.Rect(x + 1, y + h - (i + 1) * cell + 2, width - 2, cell - 3)
        g, pad = block_glow(color, max(4, width), 0.5)
        surf.blit(g, (seg.x - pad, seg.y - pad), special_flags=pygame.BLEND_RGB_ADD)
        pygame.draw.rect(surf, color, seg)


def side_card(surf, x, y, w, h, title, edge=None):
    r = card(surf, (x, y, w, h), 14, edge=edge)
    label(surf, title, (x + 16, y + 14))
    return r


def draw_hold(surf, x, y, w, kind, cell, used=False):
    h = 118
    side_card(surf, x, y, w, h, "Hold")
    draw_mini(surf, kind, (x + w / 2, y + 70), cell, faded=used)
    return h


def draw_queue(surf, x, y, w, kinds, cell, count=5):
    slot = int(cell * 2.9)
    h = 46 + slot * count
    side_card(surf, x, y, w, h, "Next")
    for i, k in enumerate(kinds[:count]):
        c = cell if i == 0 else int(cell * 0.8)
        draw_mini(surf, k, (x + w / 2, y + 42 + slot * i + slot / 2), c, faded=False)
    return h


def stat(surf, x, y, name, value, big=False, color=TEXT):
    label(surf, name, (x, y), size=11)
    text(surf, value, 26 if big else 19, (x, y + 18), color, weight="display")
    return y + (62 if big else 50)


def fmt_time(t):
    t = max(0, int(t))
    return f"{t // 60}:{t % 60:02d}"


# ---------------------------------------------------------------- logo
LOGO_B = ["XXXX.", "X...X", "X...X", "XXXX.", "X...X", "X...X", "XXXX."]
LOGO_ROWS = "ZLOSIJT"


def draw_logo(size):
    """The app icon: a letter B built from neon blocks, on a dark tile with a sunset glow."""
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    radius = max(3, int(size * 0.2))
    tile = vertical_gradient((size, size), (44, 10, 76), (10, 3, 26))
    tile.blit(_rounded_mask((size, size), radius), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    s.blit(tile, (0, 0))
    if size >= 32:
        pygame.draw.rect(s, PINK + (255,), (0, 0, size, size), max(1, size // 36), border_radius=radius)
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

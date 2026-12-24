"""Motion and effects: particles, drop trails, clear beams, shake, popups and count-up numbers."""
import math
import random

import pygame

import game as G
import ui

_glow_cache = {}


def _glow_dot(color, r, level=8):
    """Premultiplied glow sprite (blit with BLEND_RGB_ADD); level 0..8 sets brightness."""
    key = (color, r, level)
    s = _glow_cache.get(key)
    if s is None:
        size = r * 4
        s = pygame.Surface((size, size))
        s.fill((0, 0, 0))
        for i in range(r * 2, 0, -1):
            k = (1 - i / (r * 2)) ** 2 * level / 8
            pygame.draw.circle(s, tuple(int(v * k) for v in color), (size // 2, size // 2), i)
        _glow_cache[key] = s
    return s


class BoardFX:
    """Effects drawn on top of one board. Coordinates are relative to the board's top-left."""

    def __init__(self, cell):
        self.cell = cell
        self.particles = []      # [x, y, vx, vy, life, max_life, color, r]
        self.trails = []         # [x, y_top, y_bottom, color, t]
        self.beams = []          # [y, t, strength]
        self.locks = []          # [cells, t]
        self.shake_t = 0.0
        self.shake_amp = 0.0
        self.bump = 0.0

    # ---- triggers
    def hard_drop(self, cells, kind, distance):
        c = self.cell
        color = ui.PIECE_COLORS.get(kind, (255, 255, 255))
        cols = {}
        for x, y in cells:
            cols[x] = min(cols.get(x, 99), y)
        for x, y in cols.items():
            bottom = (y - G.HIDDEN_ROWS) * c
            top = bottom - distance * c
            self.trails.append([x * c, top, bottom, color, 0.0])
        self.bump = min(6.0, 2.0 + distance * 0.25)
        self.locks.append([list(cells), 0.0])

    def clear(self, rows, row_cells):
        c = self.cell
        for y in rows:
            vy = (y - G.HIDDEN_ROWS) * c
            self.beams.append([vy, 0.0, 1.0])
            for x, v in enumerate(row_cells.get(y, [])):
                color = ui.CELL_COLORS.get(v, ui.GARBAGE_COLOR)
                for _ in range(3):
                    a = random.uniform(0, math.tau)
                    sp = random.uniform(60, 260)
                    self.particles.append([x * c + c / 2, vy + c / 2, math.cos(a) * sp,
                                           math.sin(a) * sp - 120, 0.0, random.uniform(0.45, 0.9),
                                           color, random.choice((2, 3, 3, 4))])
        if len(self.particles) > 600:
            self.particles = self.particles[-600:]

    def shake(self, amount=7.0):
        self.shake_amp = max(self.shake_amp, amount)
        self.shake_t = 0.0

    # ---- simulation
    def update(self, dt):
        for p in self.particles:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[3] += 620 * dt
            p[2] *= 0.985
            p[4] += dt
        self.particles = [p for p in self.particles if p[4] < p[5]]
        for t in self.trails:
            t[4] += dt
        self.trails = [t for t in self.trails if t[4] < 0.22]
        for b in self.beams:
            b[1] += dt
        self.beams = [b for b in self.beams if b[1] < 0.35]
        for lk in self.locks:
            lk[1] += dt
        self.locks = [lk for lk in self.locks if lk[1] < 0.18]
        self.shake_t += dt
        self.shake_amp *= 0.5 ** (dt / 0.06)
        self.bump *= 0.5 ** (dt / 0.05)

    def offset(self):
        x = math.sin(self.shake_t * 70) * self.shake_amp
        return int(x), int(self.bump)

    # ---- drawing
    def draw_under(self, surf, ox, oy):
        c = self.cell
        for x, top, bottom, color, t in self.trails:
            k = 1 - t / 0.22
            h = int(max(0, bottom - top))
            if h <= 0:
                continue
            g = ui.vertical_gradient((c, h), (0, 0, 0), tuple(int(v * 0.45 * k) for v in color))
            surf.blit(g, (ox + x, oy + top), special_flags=pygame.BLEND_RGB_ADD)

    def draw_over(self, surf, ox, oy):
        c = self.cell
        w = G.COLS * c
        for y, t, strength in self.beams:
            k = 1 - t / 0.35
            grow = int(c * 0.6 * (1 - k))
            v = 125 * k * k
            beam = pygame.Surface((w + 16, c + grow * 2))
            beam.fill((int(v), int(v * 0.55), int(v * 0.9)))
            surf.blit(beam, (ox - 8, oy + y - grow), special_flags=pygame.BLEND_RGB_ADD)
        for cells, t in self.locks:
            a = int(90 * (1 - t / 0.18))
            s = pygame.Surface((c, c))
            s.fill((a, a, a))
            for x, y in cells:
                if y >= G.HIDDEN_ROWS:
                    surf.blit(s, (ox + x * c, oy + (y - G.HIDDEN_ROWS) * c), special_flags=pygame.BLEND_RGB_ADD)
        for x, y, _, _, life, max_life, color, r in self.particles:
            level = max(0, min(8, int(9 * (1 - life / max_life))))
            if level:
                dot = _glow_dot(tuple(color), r, level)
                surf.blit(dot, (ox + x - r * 2, oy + y - r * 2), special_flags=pygame.BLEND_RGB_ADD)


class Counter:
    """A number that eases toward its target, for scores that count up."""

    def __init__(self, value=0):
        self.shown = float(value)

    def update(self, target, dt):
        self.shown += (target - self.shown) * min(1.0, dt * 10)
        if abs(target - self.shown) < 0.5:
            self.shown = float(target)
        return int(round(self.shown))


class Popups:
    """Action text (e.g. T-SPIN DOUBLE) that pops in, then fades and rises."""
    LIFE = 1.5

    def __init__(self):
        self.items = []

    def add(self, lines, color=ui.GOLD):
        self.items.append([list(lines), 0.0, color])
        self.items = self.items[-1:]

    def update(self, dt):
        for it in self.items:
            it[1] += dt
        self.items = [it for it in self.items if it[1] < self.LIFE]

    def draw(self, surf, cx, y):
        for lines, t, color in self.items:
            pop = ui.ease_out_back(t / 0.22)
            alpha = 255 if t < self.LIFE - 0.45 else int(255 * (self.LIFE - t) / 0.45)
            rise = int(t * 16)
            main = [l for l in lines if l != "BACK-TO-BACK" and not l.startswith("COMBO") and l != "PERFECT CLEAR"]
            chips = [l for l in lines if l not in main]
            yy = y - rise
            for line in main:
                ui.neon_text(surf, line, 28, (cx, yy), color, "center", "black", 1.0, alpha,
                             core=ui.shade(color, 1.55), strength=1.0, zoom=max(0.05, pop))
                yy += 36
            if chips:
                widths = [ui.text_size(c, 11, "display", 1.6)[0] + 18 for c in chips]
                x = cx - (sum(widths) + 6 * (len(chips) - 1)) // 2
                for c, w in zip(chips, widths):
                    col = ui.GOOD if c == "PERFECT CLEAR" else (ui.ACCENT if c.startswith("COMBO") else ui.GOLD)
                    tmp = pygame.Surface((w + 4, 32), pygame.SRCALPHA)
                    ui.badge(tmp, c, (2, 2), col)
                    tmp.set_alpha(alpha)
                    surf.blit(tmp, (x - 2, yy - 4))
                    x += w + 6


class Flashes:
    """Kept for compatibility; row flashes are now drawn by BoardFX beams."""

    def add(self, rows):
        pass

    def update(self, dt):
        pass

    def list(self):
        return []


class Ambient:
    """The moving part of the backdrop: a neon grid floor scrolling toward the viewer."""

    def __init__(self):
        self.t = 0.0
        self._layers = {}

    def update(self, dt):
        self.t += dt

    def _layer(self, fh):
        v = self._layers.get(fh)
        if v is None:
            fade = ui.vertical_gradient((ui.W, fh), (40, 40, 40), (255, 255, 255))
            v = (pygame.Surface((ui.W, fh)), fade)
            self._layers[fh] = v
        return v

    def draw(self, surf, style="menu"):
        cfg = ui.BACKDROPS[style]
        hz = cfg["horizon"]
        fh = ui.H - hz
        if fh <= 0:
            return
        k = 1.0 - cfg["dim"] * 0.9
        layer, fade = self._layer(fh)
        layer.fill((0, 0, 0))
        line = (255, 40, 190)
        cx = ui.W / 2
        soft, bright = ui.scale(line, 0.28 * k), ui.scale(line, 0.85 * k)
        for i in range(-16, 17):
            top, bottom = (cx + i * 16, 0), (cx + i * 130, fh)
            pygame.draw.line(layer, soft, top, bottom, 4)
            pygame.draw.line(layer, bright, top, bottom, 1)
        phase = (self.t * 0.55) % 1.0
        for n in range(18):
            z = n + 1 - phase
            y = int(fh * 1.4 / (z + 0.4))
            if y >= fh + 4:
                continue
            w = 2 if y > fh * 0.45 else 1
            pygame.draw.line(layer, soft, (0, y), (ui.W, y), w + 3)
            pygame.draw.line(layer, bright, (0, y), (ui.W, y), w)
        layer.blit(fade, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        surf.blit(layer, (0, hz + 1), special_flags=pygame.BLEND_RGB_ADD)

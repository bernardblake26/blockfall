"""Shared pieces for all screens: base Scene, key Controller, player view and page chrome."""
import math

import pygame

import fx
import game as G
import ui
from settings import DEFAULT_ARR, DEFAULT_DAS
from ui import H, W, text


class Scene:
    text_entry = False

    def __init__(self, app):
        self.app = app

    def handle(self, e):
        pass

    def update(self, dt):
        pass

    def draw(self, surf):
        pass

    def leave(self):
        pass


class Controller:
    """Turns key presses into game actions, with auto-repeat for sideways movement."""
    def __init__(self, das_ms=DEFAULT_DAS, arr_ms=DEFAULT_ARR):
        self.DAS = das_ms / 1000.0    # delay before auto-repeat starts
        self.ARR = arr_ms / 1000.0    # auto-repeat interval (0 = slide instantly)
        self.reset()

    def reset(self):
        self.held = []
        self.das_t = 0.0
        self.arr_t = 0.0
        self.soft = False

    def key_down(self, act, g):
        if act in ("left", "right"):
            d = -1 if act == "left" else 1
            if d in self.held:
                self.held.remove(d)
            self.held.append(d)
            self.das_t = self.arr_t = 0.0
            g.move(d)
        elif act == "soft":
            self.soft = True
        elif act == "hard":
            g.hard_drop()
        elif act == "cw":
            g.rotate(1)
        elif act == "ccw":
            g.rotate(-1)
        elif act == "180":
            g.rotate(2)
        elif act == "hold":
            g.do_hold()

    def key_up(self, act):
        if act in ("left", "right"):
            d = -1 if act == "left" else 1
            if d in self.held:
                self.held.remove(d)
                self.das_t = self.arr_t = 0.0
        elif act == "soft":
            self.soft = False

    def update(self, dt, g):
        if self.held:
            d = self.held[-1]
            self.das_t += dt
            if self.das_t >= self.DAS and self.ARR <= 0:
                while g.move(d):
                    pass
            elif self.das_t >= self.DAS:
                self.arr_t += dt
                while self.arr_t >= self.ARR:
                    self.arr_t -= self.ARR
                    if not g.move(d):
                        self.arr_t = 0.0
                        break
        g.update(dt, soft=self.soft)


class PieceGlide:
    """Draws the falling piece sliding smoothly between cells instead of jumping.

    Only the picture moves: the game itself always works on whole cells. When the piece shifts,
    the gap between where it was drawn and where it now is becomes a pixel offset that shrinks
    to zero within a few frames. New pieces, holds and big drops snap into place.
    """
    TAU = 0.028           # seconds for the remaining offset to shrink to about a third

    def __init__(self, cell):
        self.cell = cell
        self.dt = 0.0
        self.prev = None          # (kind, shape, min_x, min_y) last drawn
        self.ox = 0.0
        self.oy = 0.0

    def offset(self, cells, kind):
        dt, self.dt = self.dt, 0.0
        decay = math.exp(-dt / self.TAU) if dt > 0 else 1.0
        self.ox *= decay
        self.oy *= decay
        if not cells or not kind:
            self.prev = None
            self.ox = self.oy = 0.0
            return 0, 0
        mx = min(x for x, _ in cells)
        my = min(y for _, y in cells)
        shape = frozenset((x - mx, y - my) for x, y in cells)
        prev, self.prev = self.prev, (kind, shape, mx, my)
        if prev is None or prev[0] != kind:
            self.ox = self.oy = 0.0           # new or held piece
        else:
            dx, dy = mx - prev[2], my - prev[3]
            if dy < 0 or dy > 2 or abs(dx) > G.COLS:
                self.ox = self.oy = 0.0       # respawned or dropped far: snap
            elif prev[1] == shape:
                self.ox -= dx * self.cell     # a plain shift: glide across it
                self.oy -= dy * self.cell
        if abs(self.ox) < 0.5:
            self.ox = 0.0
        if abs(self.oy) < 0.5:
            self.oy = 0.0
        return int(round(self.ox)), int(round(self.oy))


class PlayerView:
    """A game plus everything needed to present it: effects, popups and a counting score."""

    def __init__(self, cell):
        self.cell = cell
        self.fx = fx.BoardFX(cell)
        self.popups = fx.Popups()
        self.score = fx.Counter()
        self.danger = 0.0
        self.glide = PieceGlide(cell)

    def consume(self, g, snd, sounds=True):
        """Turns the game's events into sounds and effects."""
        names = [e[0] for e in g.events]
        play = snd.play if sounds and snd else (lambda name: None)
        for name, data in g.events:
            if name == "move":
                play("move")
            elif name == "rotate":
                play("rotate")
            elif name == "harddrop":
                play("harddrop")
                self.fx.hard_drop(data["cells"], data["kind"], data["distance"])
            elif name == "lock" and "harddrop" not in names:
                play("lock")
            elif name == "hold":
                play("hold")
            elif name == "clear":
                n = data["lines"]
                if data["perfect"]:
                    play("perfect")
                elif data["tspin"]:
                    play("tspin")
                elif n == 4:
                    play("quad")
                elif n:
                    play(f"clear{n}")
                color = ui.ACCENT_2 if data["tspin"] else (ui.GOOD if data["perfect"] else ui.GOLD)
                if n >= 2 or data["tspin"] or data["perfect"] or g.combo > 0:
                    self.popups.add(data["text"], color)
                self.fx.clear(data["rows"], data.get("cells", {}))
            elif name == "garbage":
                play("garbage")
                self.fx.shake(8)
            elif name == "incoming":
                play("incoming")
            elif name == "levelup":
                play("levelup")
                self.popups.add([f"LEVEL {data}"], ui.GOOD)
        g.events.clear()

    def update(self, dt, board):
        self.glide.dt += dt
        self.fx.update(dt)
        self.popups.update(dt)
        target = ui.danger_level(board)
        self.danger += (target - self.danger) * min(1.0, dt * 6)

    def draw(self, surf, ox, oy, board, piece_cells=(), piece_kind=None, ghost=(), dim=False, pulse=0.0):
        dx, dy = self.fx.offset()
        ox, oy = ox + dx, oy + dy
        danger = self.danger * (0.65 + 0.35 * pulse) if self.danger > 0.05 else 0.0
        ui.draw_board(surf, ox, oy, self.cell, board, (), None, (), dim=dim, danger=danger)
        self.fx.draw_under(surf, ox, oy)
        if piece_kind:
            gx, gy = self.glide.offset(piece_cells, piece_kind)
            ui.draw_board_piece(surf, ox + gx, oy, self.cell, (), piece_kind, ghost, dim)
            ui.draw_board_piece(surf, ox + gx, oy + gy, self.cell, piece_cells, piece_kind, (), dim)
        else:
            self.glide.offset((), None)
        self.fx.draw_over(surf, ox, oy)
        self.popups.draw(surf, ox + G.COLS * self.cell // 2, oy + int(G.VISIBLE_ROWS * self.cell * 0.32))


def draw_backdrop(surf, app, style="page"):
    """Sunset sky, hills and the scrolling neon grid. style: menu, page or game."""
    surf.blit(ui.make_background(style), (0, 0))
    app.ambient.draw(surf, style)


def page_header(surf, eyebrow, title, subtitle=None, y=50):
    ui.label(surf, eyebrow, (W // 2, y), ui.CYAN, "center", size=13)
    ui.neon_text(surf, title.upper(), 34, (W // 2, y + 22), ui.PINK, "midtop", "black", 2.0,
                 top=(255, 236, 140), core=(255, 120, 200))
    if subtitle:
        text(surf, subtitle, 16, (W // 2, y + 72), ui.TEXT_2, "midtop", "medium")


class BackButton:
    def __init__(self):
        self.rect = pygame.Rect(32, 48, 112, 36)
        self.hot = False

    def handle(self, e):
        if e.type == pygame.MOUSEMOTION:
            self.hot = self.rect.collidepoint(e.pos)
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and self.rect.collidepoint(e.pos):
            return True
        return False

    def draw(self, surf):
        ui.button(surf, self.rect, "", self.hot)
        c = ui.CYAN if self.hot else ui.TEXT_2
        cx, cy = self.rect.x + 22, self.rect.centery
        pygame.draw.lines(surf, c, False, [(cx + 4, cy - 6), (cx - 2, cy), (cx + 4, cy + 6)], 2)
        text(surf, "BACK", 14, (cx + 16, cy), c, "midleft", "display", tracking=2)
        ui.keycap(surf, "Esc", (self.rect.right + 10, cy))


def modal(surf, title, title_colors, lines=(), hints=(), width=540, rect=None, extra=None):
    """Blurred overlay with a centred neon panel.

    lines: (text, size, color, weight) rows under the title; extra(surf, card_rect, y) may draw more.
    """
    area = pygame.Rect(rect) if rect else pygame.Rect(0, ui.TITLE_H, W, H - ui.TITLE_H)
    ui.frost(surf, area)
    body_h = sum(size + 12 for _, size, _, _ in lines)
    extra_h = extra(None, None, 0) if extra else 0
    h = 64 + 56 + body_h + extra_h + (56 if hints else 0)
    cr = pygame.Rect(0, 0, min(width, area.width - 24), h)
    cr.center = area.center
    ui.card(surf, cr, 22, glow=title_colors[1], alpha=236)
    r = ui.neon_text(surf, title.upper(), 40, (cr.centerx, cr.y + 30), title_colors[1], "midtop", "black", 2.0,
                     top=ui.shade(title_colors[0], 1.3), core=ui.shade(title_colors[1], 1.25))
    y = r.bottom + 18
    for s, size, color, weight in lines:
        text(surf, s, size, (cr.centerx, y), color, "midtop", weight)
        y += size + 12
    if extra:
        y += extra(surf, cr, y)
    if hints:
        ui.hint_bar(surf, hints, (cr.centerx, cr.bottom - 32))
    return cr

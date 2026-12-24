"""Single-player marathon."""
import math

import pygame

import game as G
import ui
from screens.common import PlayerView, Scene, draw_backdrop, modal
from settings import ENTER_KEYS
from ui import W, text

CELL = 31
BX, BY = (W - G.COLS * CELL) // 2, 68
SIDE_W = 184
HOLD_X = BX - 26 - SIDE_W
NEXT_X = BX + G.COLS * CELL + 26


def stats_grid(items):
    """Returns an `extra` callback for modal(): a row of stat columns."""
    def draw(surf, cr, y):
        if surf is None:
            return 70
        col_w = 120
        x0 = cr.centerx - col_w * len(items) // 2
        for i, (name, value) in enumerate(items):
            cx = x0 + col_w * i + col_w // 2
            ui.label(surf, name, (cx, y + 4), anchor="midtop", size=11)
            text(surf, value, 20, (cx, y + 24), ui.TEXT, "midtop", "display")
        return 70
    return draw


class SingleScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.new_game()

    def new_game(self):
        self.g = G.Game(start_level=self.app.settings["start_level"])
        self.ctrl = self.app.make_controller()
        self.view = PlayerView(CELL)
        self.paused = False
        self.finished = False
        self.new_best = False
        self.t = 0.0
        self.over_t = 0.0
        self.shown_score = 0

    def handle(self, e):
        app = self.app
        if e.type == pygame.WINDOWFOCUSLOST and not self.g.over:
            self.paused = True
            self.ctrl.reset()
        elif e.type == pygame.KEYDOWN:
            if self.g.over:
                if self.over_t < 0.5:
                    return
                if e.key in ENTER_KEYS or (e.key == pygame.K_r and e.key not in app.keymap):
                    self.new_game()
                elif e.key == pygame.K_ESCAPE:
                    app.go("menu")
            elif self.paused:
                if e.key in (pygame.K_ESCAPE, pygame.K_p) or e.key in ENTER_KEYS:
                    self.paused = False
                elif e.key == pygame.K_r:
                    self.new_game()
                elif e.key == pygame.K_q:
                    app.go("menu")
            else:
                act = self.app.keymap.get(e.key)
                if act:
                    self.ctrl.key_down(act, self.g)
                elif e.key in (pygame.K_ESCAPE, pygame.K_p):
                    self.paused = True
                    self.ctrl.reset()
        elif e.type == pygame.KEYUP:
            act = self.app.keymap.get(e.key)
            if act:
                self.ctrl.key_up(act)

    def update(self, dt):
        g = self.g
        self.t += dt
        if not self.paused and not g.over:
            self.ctrl.update(dt, g)
        self.view.consume(g, self.app.snd)
        if not self.paused:
            self.view.update(dt, g.board)
        self.shown_score = self.view.score.update(g.score, dt)
        if g.over:
            self.over_t += dt
        if g.over and not self.finished:
            self.finished = True
            self.app.snd.play("gameover")
            if g.score > self.app.settings["best"]:
                self.app.settings["best"] = g.score
                self.new_best = True
                self.app.save()

    def draw(self, surf):
        draw_backdrop(surf, self.app, "game")
        g = self.g
        pulse = 0.5 + 0.5 * math.sin(self.t * 6)

        ui.draw_hold(surf, HOLD_X, BY, SIDE_W, g.hold, 22, g.hold_used)
        p = g.current
        self.view.draw(surf, BX, BY, g.board, p.cells() if p else (), p.kind if p else None,
                       g.ghost_cells(), dim=g.over, pulse=pulse)
        qh = ui.draw_queue(surf, NEXT_X, BY, SIDE_W, g.queue, 22)

        # stats
        sy = BY + 132
        ui.card(surf, (HOLD_X, sy, SIDE_W, 300), 16)
        x = HOLD_X + 18
        right = HOLD_X + SIDE_W - 18
        y = ui.stat(surf, x, sy + 16, "Score", f"{self.shown_score:,}", big=True)
        pygame.draw.line(surf, (80, 40, 140), (x, y - 4), (right, y - 4))
        y += 10
        ui.label(surf, "Level", (x, y), size=11)
        ui.neon_text(surf, f"{g.level:02d}", 20, (right, y - 4), ui.CYAN, "topright", "black", 1.0,
                     core=(210, 250, 255), strength=0.6)
        ui.progress_bar(surf, (x, y + 28, SIDE_W - 36, 4), (g.lines % 10) / 10, ui.PINK, ui.CYAN)
        text(surf, f"{10 - g.lines % 10} lines to next level", 12, (x, y + 40), ui.TEXT_3, weight="medium")
        y += 72
        pps = g.pieces_placed / g.elapsed if g.elapsed > 1 else 0.0
        for i, (lab, val) in enumerate([("Lines", str(g.lines)), ("Time", ui.fmt_time(g.elapsed)),
                                        ("PPS", f"{pps:.2f}"), ("Pieces", str(g.pieces_placed))]):
            cx = x + (i % 2) * 80
            cy = y + (i // 2) * 52
            ui.label(surf, lab, (cx, cy), size=10)
            text(surf, val, 19, (cx, cy + 17), ui.TEXT, weight="display")

        by = BY + qh + 14
        ui.card(surf, (NEXT_X, by, SIDE_W, 76), 16, edge=ui.GOLD)
        ui.label(surf, "Best", (NEXT_X + 18, by + 14), ui.GOLD, size=11)
        ui.neon_text(surf, f"{max(self.app.settings['best'], g.score):,}", 22, (NEXT_X + 18, by + 34), ui.GOLD,
                     "topleft", "display", 1.0, core=(255, 240, 190), strength=0.6)
        ui.badge(surf, "Marathon", (NEXT_X, by + 92), ui.PINK)
        ui.hint_bar(surf, [(["Esc"], "Pause")], (NEXT_X, by + 140), "left")

        if self.paused:
            modal(surf, "Paused", ((255, 255, 255), ui.CYAN),
                  [("Take a breath. Your game is waiting.", 15, ui.TEXT_2, "regular")],
                  [(["Esc"], "Resume"), (["R"], "Restart"), (["Q"], "Quit to menu")])
        elif g.over and self.over_t > 0.35:
            title = ("New Best!", ((255, 255, 255), ui.GOLD)) if self.new_best else \
                ("Game Over", (ui.GOLD, ui.PINK))
            modal(surf, title[0], title[1],
                  [(f"{g.score:,}", 40, ui.TEXT, "display"), ("points", 13, ui.TEXT_3, "medium")],
                  [(["Enter"], "Play again"), (["Esc"], "Menu")],
                  extra=stats_grid([("Lines", str(g.lines)), ("Level", str(g.level)),
                                    ("Time", ui.fmt_time(g.elapsed))]))

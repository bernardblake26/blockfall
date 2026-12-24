"""Single-player marathon."""
import math

import pygame

import game as G
import ui
from screens.common import PlayerView, Scene, modal
from settings import ENTER_KEYS
from ui import W, text

CELL = 30
BX, BY = (W - G.COLS * CELL) // 2, 86
SIDE_W = 164
HOLD_X = BX - 24 - SIDE_W
NEXT_X = BX + G.COLS * CELL + 24


def stats_grid(items):
    """Returns an `extra` callback for modal(): a row of stat columns."""
    def draw(surf, cr, y):
        if surf is None:
            return 70
        col_w = 120
        x0 = cr.centerx - col_w * len(items) // 2
        for i, (name, value) in enumerate(items):
            cx = x0 + col_w * i + col_w // 2
            ui.label(surf, name, (cx, y + 4), ui.TEXT_3, "midtop")
            text(surf, value, 20, (cx, y + 22), ui.TEXT, "midtop", "semibold")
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
        surf.blit(self.app.background, (0, 0))
        g = self.g
        pulse = 0.5 + 0.5 * math.sin(self.t * 6)

        ui.draw_hold(surf, HOLD_X, BY, SIDE_W, g.hold, 22, g.hold_used)
        p = g.current
        self.view.draw(surf, BX, BY, g.board, p.cells() if p else (), p.kind if p else None,
                       g.ghost_cells(), dim=g.over, pulse=pulse)
        qh = ui.draw_queue(surf, NEXT_X, BY, SIDE_W, g.queue, 22)

        # stats
        sy = BY + 126
        ui.card(surf, (HOLD_X, sy, SIDE_W, 330), 16)
        x = HOLD_X + 18
        score = self.shown_score
        y = ui.stat(surf, x, sy + 16, "Score", f"{score:,}", big=True)
        pygame.draw.line(surf, (44, 50, 80), (x, y - 4), (HOLD_X + SIDE_W - 18, y - 4))
        y += 8
        ui.label(surf, "Level", (x, y))
        text(surf, str(g.level), 20, (HOLD_X + SIDE_W - 18, y - 3), ui.TEXT, "topright", "semibold")
        progress = (g.lines % 10) / 10
        ui.progress_bar(surf, (x, y + 26, SIDE_W - 36, 5), progress)
        text(surf, f"{10 - g.lines % 10} lines to next", 11, (x, y + 38), ui.TEXT_3)
        y += 62
        y = ui.stat(surf, x, y, "Lines", f"{g.lines}")
        y = ui.stat(surf, x, y, "Time", ui.fmt_time(g.elapsed))
        pps = g.pieces_placed / g.elapsed if g.elapsed > 1 else 0.0
        ui.stat(surf, x, y, "Pieces / sec", f"{pps:.2f}")

        by = BY + qh + 14
        ui.card(surf, (NEXT_X, by, SIDE_W, 72), 16)
        ui.stat(surf, NEXT_X + 18, by + 14, "Best", f"{max(self.app.settings['best'], g.score):,}",
                color=ui.GOLD)
        ui.badge(surf, "Marathon", (NEXT_X, by + 88), ui.ACCENT)
        ui.hint_bar(surf, [(["Esc"], "Pause")], (NEXT_X, by + 132), "left")

        if self.paused:
            modal(surf, "Paused", (ui.TEXT, ui.ACCENT),
                  [("Take a breath. Your game is waiting.", 15, ui.TEXT_2, "regular")],
                  [(["Esc"], "Resume"), (["R"], "Restart"), (["Q"], "Quit to menu")])
        elif g.over and self.over_t > 0.35:
            title = ("New Best!", (ui.shade(ui.GOLD, 1.25), ui.GOLD)) if self.new_best else \
                ("Game Over", (ui.shade(ui.BAD, 1.3), ui.ACCENT_2))
            modal(surf, title[0], title[1],
                  [(f"{g.score:,}", 40, ui.TEXT, "display"), ("points", 13, ui.TEXT_3, "medium")],
                  [(["Enter"], "Play again"), (["Esc"], "Menu")],
                  extra=stats_grid([("Lines", str(g.lines)), ("Level", str(g.level)),
                                    ("Time", ui.fmt_time(g.elapsed))]))

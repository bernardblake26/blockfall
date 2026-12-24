"""1 vs 1 LAN battle."""
import math
import random

import pygame

import game as G
import ui
from screens.common import PlayerView, Scene, draw_backdrop, modal
from settings import ENTER_KEYS
from ui import H, W, text

CELL = 30
BY = 94
HOLD_X, SIDE_W = 36, 156
BX = HOLD_X + SIDE_W + 34
NEXT_X, NEXT_W = BX + G.COLS * CELL + 16, 116
OCELL = 26
OX, OY = W - 36 - G.COLS * OCELL, BY
OSIDE_W = 88
OSIDE_X = OX - 22 - OSIDE_W
EMPTY = G.RemoteState().board


class BattleScene(Scene):
    def __init__(self, app, conn, is_host, opp_name, pending=()):
        super().__init__(app)
        self.conn = conn
        self.is_host = is_host
        self.me = "host" if is_host else "client"
        self.opp_name = opp_name or "Opponent"
        self.wins = 0
        self.losses = 0
        self.g = None
        self.remote = G.RemoteState()
        self.ctrl = self.app.make_controller()
        self.view = PlayerView(CELL)
        self.opp_view = PlayerView(OCELL)
        self.state = "waiting"
        self.result = None
        self.result_t = 0.0
        self.countdown = 0.0
        self.ready_self = False
        self.ready_opp = False
        self.sent_dead = False
        self.disconnected = False
        self.esc_t = 0.0
        self.send_t = 0.0
        self.pending = list(pending)
        self.t = 0.0
        self.go_t = 9.0
        self.round = 0
        self.shown_score = 0
        if is_host:
            self.start_round()

    def start_round(self):
        seed = random.randrange(1 << 30)
        self.conn.send({"t": "start", "seed": seed})
        self.begin(seed)

    def begin(self, seed):
        self.g = G.Game(seed=seed, battle=True)
        self.remote = G.RemoteState()
        self.ctrl.reset()
        self.view = PlayerView(CELL)
        self.opp_view = PlayerView(OCELL)
        self.state = "countdown"
        self.countdown = 3.0
        self.result = None
        self.ready_self = self.ready_opp = False
        self.sent_dead = False
        self.round += 1
        self.shown_score = 0
        self.app.snd.play("beep")

    def finish(self, winner):
        if self.state == "result":
            return
        if self.is_host:
            self.conn.send({"t": "result", "winner": winner})
        won = winner == self.me
        self.result = "win" if won else "lose"
        if won:
            self.wins += 1
        else:
            self.losses += 1
        self.state = "result"
        self.result_t = 0.0
        self.ready_self = self.ready_opp = False
        self.ctrl.reset()
        self.app.snd.play("win" if won else "gameover")
        if self.g:
            self.conn.send(self.g.snapshot())

    def check_rematch(self):
        if self.is_host and self.ready_self and self.ready_opp and self.state == "result":
            self.start_round()

    def handle(self, e):
        if e.type == pygame.KEYDOWN:
            if e.key == pygame.K_ESCAPE:
                if self.disconnected or self.esc_t > 0:
                    self.app.go("menu")
                else:
                    self.esc_t = 2.0
                return
            if self.disconnected:
                if e.key in ENTER_KEYS:
                    self.app.go("menu")
                return
            if self.state == "playing" and self.g and not self.g.over:
                act = self.app.keymap.get(e.key)
                if act:
                    self.ctrl.key_down(act, self.g)
            elif self.state == "result" and e.key in ENTER_KEYS and self.result_t > 0.6:
                if not self.ready_self:
                    self.ready_self = True
                    self.conn.send({"t": "ready"})
                    self.app.snd.play("confirm")
                    self.check_rematch()
        elif e.type == pygame.KEYUP:
            act = self.app.keymap.get(e.key)
            if act:
                self.ctrl.key_up(act)
        elif e.type == pygame.WINDOWFOCUSLOST:
            self.ctrl.reset()

    def update(self, dt):
        self.t += dt
        self.go_t += dt
        if self.esc_t > 0:
            self.esc_t -= dt
        msgs = self.pending + self.conn.poll()
        self.pending = []
        for m in msgs:
            t = m.get("t")
            if t == "start" and not self.is_host:
                try:
                    self.begin(int(m["seed"]))
                except (KeyError, TypeError, ValueError):
                    pass
            elif t == "state":
                self.remote.apply(m)
            elif t == "attack":
                if self.state == "playing" and self.g and not self.g.over:
                    try:
                        self.g.receive_garbage(int(m.get("n", 0)))
                    except (TypeError, ValueError):
                        pass
            elif t == "dead" and self.is_host:
                if self.state == "playing":
                    self.finish("host")
            elif t == "result" and not self.is_host:
                if self.state in ("playing", "countdown"):
                    self.finish(m.get("winner"))
            elif t == "ready":
                self.ready_opp = True
                self.check_rematch()
            elif t in ("bye", "_closed"):
                if not self.disconnected:
                    self.disconnected = True
                    self.ctrl.reset()
                    self.app.snd.play("gameover")
        if self.disconnected:
            return

        g = self.g
        if g:
            self.view.update(dt, g.board)
            self.shown_score = self.view.score.update(g.score, dt)
        self.opp_view.update(dt, self.remote.board)
        if self.state == "countdown":
            before = math.ceil(self.countdown)
            self.countdown -= dt
            if self.countdown <= 0:
                self.state = "playing"
                self.go_t = 0.0
                self.app.snd.play("go")
            elif math.ceil(self.countdown) != before:
                self.app.snd.play("beep")
        elif self.state == "playing":
            if not g.over:
                self.ctrl.update(dt, g)
            for a in g.outgoing:
                self.conn.send({"t": "attack", "n": a})
                self.opp_view.fx.shake(4 + min(a, 6))
            g.outgoing.clear()
            self.view.consume(g, self.app.snd)
            if g.over:
                if self.is_host:
                    self.finish("client")
                elif not self.sent_dead:
                    self.sent_dead = True
                    self.conn.send({"t": "dead"})
        elif self.state == "result":
            self.result_t += dt

        if g and self.state != "result":
            self.send_t += dt
            if self.send_t >= 0.05:
                self.send_t = 0.0
                self.conn.send(g.snapshot())

    def leave(self):
        self.conn.send({"t": "bye"})
        self.conn.close()

    # ---------------------------------------------------------------- draw
    def draw(self, surf):
        draw_backdrop(surf, self.app, "game")
        g = self.g
        pulse = 0.5 + 0.5 * math.sin(self.t * 6)
        self.draw_vs_bar(surf)

        # ---- you
        if g:
            ui.draw_hold(surf, HOLD_X, BY, SIDE_W, g.hold, 22, g.hold_used)
            ui.draw_garbage_meter(surf, BX - 20, BY, CELL, g.pending_total)
            p = g.current
            self.view.draw(surf, BX, BY, g.board, p.cells() if p else (), p.kind if p else None,
                           g.ghost_cells(), dim=g.over, pulse=pulse)
            ui.draw_queue(surf, NEXT_X, BY, NEXT_W, g.queue, 19)
            self.draw_stats(surf, g)
        else:
            ui.draw_hold(surf, HOLD_X, BY, SIDE_W, None, 22)
            ui.draw_garbage_meter(surf, BX - 20, BY, CELL, 0)
            self.view.draw(surf, BX, BY, EMPTY)
            ui.draw_queue(surf, NEXT_X, BY, NEXT_W, [], 19)

        # ---- opponent
        r = self.remote
        ui.draw_garbage_meter(surf, OX - 16, OY, OCELL, r.garbage, 7)
        self.opp_view.draw(surf, OX, OY, r.board, r.piece_cells(), r.piece[0] if r.piece else None,
                           dim=r.over)
        ui.side_card(surf, OSIDE_X, OY, OSIDE_W, 92, "Hold")
        ui.draw_mini(surf, r.hold, (OSIDE_X + OSIDE_W // 2, OY + 58), 14)
        ui.side_card(surf, OSIDE_X, OY + 104, OSIDE_W, 196, "Next")
        for i, k in enumerate(r.queue[:3]):
            ui.draw_mini(surf, k, (OSIDE_X + OSIDE_W // 2, OY + 162 + i * 46), 14 if i == 0 else 12)
        el = max(r.elapsed, 1.0)
        sr = ui.card(surf, (OX - 4, OY + G.VISIBLE_ROWS * OCELL + 18, G.COLS * OCELL + 8, 64), 14)
        cw = sr.width // 3
        for i, (lab, val) in enumerate([("Score", f"{r.score:,}"), ("Lines", str(r.lines)),
                                        ("APM", f"{r.attack * 60 / el:.1f}")]):
            cx = sr.x + cw * i + cw // 2
            ui.label(surf, lab, (cx, sr.y + 12), anchor="midtop", size=10)
            text(surf, val, 17, (cx, sr.y + 30), ui.TEXT, "midtop", "display")
        if r.over:
            ui.neon_text(surf, "K.O.", 56, (OX + G.COLS * OCELL // 2, OY + G.VISIBLE_ROWS * OCELL // 2), ui.PINK,
                         "center", "black", 3.0, top=(255, 255, 255), core=(255, 110, 190))

        # the centre gap between the two sides
        gx = (NEXT_X + NEXT_W + OSIDE_X) // 2
        ui.neon_text(surf, "VS", 40, (gx, BY + 300), ui.PINK, "center", "black", 2.0,
                     top=(255, 240, 150), core=(255, 70, 170), strength=0.6 + 0.3 * pulse)
        self.draw_states(surf, g)

    def draw_vs_bar(self, surf):
        y = 62
        name = self.app.settings["name"]
        ui.avatar(surf, name, (HOLD_X + 16, y), 15, ui.CYAN)
        text(surf, name, 18, (HOLD_X + 42, y), ui.TEXT, "midleft", "semibold")
        ui.label(surf, "You", (HOLD_X + 44 + ui.text_size(name, 18, "semibold")[0] + 10, y - 6), ui.CYAN, size=10)
        right = W - 36
        ui.avatar(surf, self.opp_name, (right - 16, y), 15, ui.PINK)
        r = text(surf, self.opp_name, 18, (right - 42, y), ui.TEXT, "midright", "semibold")
        ui.label(surf, "Rival", (r.x - 10, y - 6), ui.PINK, "topright", size=10)
        cx = W // 2
        ui.label(surf, f"Round {max(1, self.round)}", (cx, 38), ui.TEXT_2, "midtop", size=10)
        ui.neon_text(surf, str(self.wins), 30, (cx - 26, y + 6), ui.CYAN, "midright", "black", 0,
                     core=(200, 250, 255))
        text(surf, ":", 26, (cx, y + 4), ui.TEXT_2, "center", "black")
        ui.neon_text(surf, str(self.losses), 30, (cx + 26, y + 6), ui.PINK, "midleft", "black", 0,
                     core=(255, 200, 230))

    def draw_stats(self, surf, g):
        sy = BY + 130
        ui.card(surf, (HOLD_X, sy, SIDE_W, 270), 16)
        x = HOLD_X + 16
        y = ui.stat(surf, x, sy + 16, "Score", f"{self.shown_score:,}", big=True)
        pygame.draw.line(surf, (80, 40, 140), (x, y - 4), (HOLD_X + SIDE_W - 16, y - 4))
        el = max(g.elapsed, 1.0)
        grid = [("Lines", str(g.lines)), ("Attack", str(g.attack_sent)),
                ("APM", f"{g.attack_sent * 60 / el:.1f}"), ("PPS", f"{g.pieces_placed / el:.2f}"),
                ("Time", ui.fmt_time(g.elapsed)), ("Level", str(g.level))]
        for i, (lab, val) in enumerate(grid):
            cx = x + (i % 2) * 70
            cy = y + 8 + (i // 2) * 52
            ui.label(surf, lab, (cx, cy), size=10)
            text(surf, val, 18, (cx, cy + 17), ui.TEXT, weight="display")

    def draw_states(self, surf, g):
        board_rect = pygame.Rect(BX, BY, G.COLS * CELL, G.VISIBLE_ROWS * CELL)
        cx, cy = board_rect.center
        if self.state == "waiting":
            ui.frost(surf, board_rect)
            ui.neon_text(surf, "WAITING", 22, (cx, cy - 12), ui.CYAN, "center", "black", 2.0)
            for i in range(3):
                a = 0.5 + 0.5 * math.sin(self.t * 6 - i * 0.8)
                pygame.draw.circle(surf, ui.mix(ui.TEXT_3, ui.ACCENT, a), (cx + (i - 1) * 14, cy + 22), 4)
        elif self.state == "countdown":
            ui.frost(surf, board_rect, (8, 3, 22, 110), 5)
            n = max(1, math.ceil(self.countdown))
            phase = 1 - (self.countdown - math.floor(self.countdown)) if self.countdown % 1 else 0
            scale = 1.5 - 0.5 * ui.ease_out(phase * 2.2)
            ui.neon_text(surf, str(n), 120, (cx, cy - 20), ui.PINK, "center", "black",
                         alpha=int(255 * min(1.0, (1 - phase) * 3)), top=(255, 240, 150), core=(255, 80, 170),
                         zoom=scale)
            ui.label(surf, "Get ready", (cx, cy + 64), ui.CYAN, "midtop", 13)
        elif self.state == "playing" and self.go_t < 0.7:
            k = self.go_t / 0.7
            ui.neon_text(surf, "GO!", 90, (cx, cy - 20), ui.CYAN, "center", "black", 2.0,
                         alpha=int(255 * (1 - k)), top=(255, 255, 255), core=(60, 230, 255), zoom=1 + 0.4 * k)
        elif self.state == "playing" and g and g.over:
            ui.frost(surf, board_rect)
            ui.neon_text(surf, "TOPPED OUT", 24, (cx, cy - 12), ui.BAD, "center", "black", 2.0)
            text(surf, "Waiting for the result", 13, (cx, cy + 18), ui.TEXT_2, "center")

        if self.disconnected:
            modal(surf, "Disconnected", (ui.GOLD, ui.BAD),
                  [(f"{self.opp_name} left the match.", 15, ui.TEXT_2, "regular"),
                   (f"Final score  {self.wins} : {self.losses}", 18, ui.TEXT, "semibold")],
                  [(["Enter"], "Back to menu")])
        elif self.state == "result" and self.result_t > 0.3:
            won = self.result == "win"
            colors = (ui.shade(ui.GOLD, 1.25), ui.CYAN) if won else (ui.GOLD, ui.PINK)
            modal(surf, "Victory" if won else "Defeat", colors,
                  [(f"{self.wins} : {self.losses}", 34, ui.TEXT, "display"), ("match score", 12, ui.TEXT_3, "medium")],
                  [(["Enter"], "Rematch"), (["Esc"], "Leave (press twice)")],
                  width=480, extra=self.ready_rows)
        if self.esc_t > 0 and not self.disconnected:
            msg = "Press Esc again to leave the battle"
            tw = ui.text_size(msg, 14, "semibold")[0]
            pr = pygame.Rect(0, 0, tw + 36, 36)
            pr.midbottom = (W // 2, H - 16)
            ui.card(surf, pr, 12, alpha=235, border=60, edge=ui.GOLD)
            text(surf, msg, 14, pr.center, ui.GOLD, "center", "semibold")

    def ready_rows(self, surf, cr, y):
        if surf is None:
            return 104
        rows = [(self.app.settings["name"], self.ready_self, ui.CYAN), (self.opp_name, self.ready_opp, ui.PINK)]
        for i, (nm, ready, color) in enumerate(rows):
            r = pygame.Rect(cr.x + 40, y + i * 46, cr.width - 80, 40)
            ui.pill(surf, r, color, 18, 90)
            ui.avatar(surf, nm, (r.x + 22, r.centery), 13, color)
            text(surf, nm, 15, (r.x + 44, r.centery), ui.TEXT, "midleft", "semibold")
            if ready:
                ui.badge(surf, "ready", (r.right - 12, r.centery), ui.GOOD, "midright")
            else:
                text(surf, "deciding..." if i else "press Enter", 12, (r.right - 14, r.centery), ui.TEXT_3,
                     "midright")
        return 104

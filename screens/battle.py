"""1 vs 1 LAN battle."""
import math
import random

import pygame

import game as G
import ui
from screens.common import PlayerView, Scene, modal
from settings import ENTER_KEYS
from ui import H, W, text

CELL = 30
BX, BY = 228, 86
HOLD_X, SIDE_W = 40, 164
NEXT_X, NEXT_W = BX + G.COLS * CELL + 18, 130
OCELL = 24
OX, OY = 880, 150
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
        surf.blit(self.app.background, (0, 0))
        g = self.g
        pulse = 0.5 + 0.5 * math.sin(self.t * 6)
        name = self.app.settings["name"]

        # ---- you
        ui.avatar(surf, name, (HOLD_X + 16, 56), 15)
        text(surf, name, 17, (HOLD_X + 40, 56), ui.TEXT, "midleft", "semibold")
        if g:
            ui.draw_hold(surf, HOLD_X, BY, SIDE_W, g.hold, 22, g.hold_used)
            ui.draw_garbage_meter(surf, BX - 20, BY, CELL, g.pending_total)
            p = g.current
            self.view.draw(surf, BX, BY, g.board, p.cells() if p else (), p.kind if p else None,
                           g.ghost_cells(), dim=g.over, pulse=pulse)
            ui.draw_queue(surf, NEXT_X, BY, NEXT_W, g.queue, 20)
            self.draw_stats(surf, g)
        else:
            ui.draw_hold(surf, HOLD_X, BY, SIDE_W, None, 22)
            ui.draw_garbage_meter(surf, BX - 20, BY, CELL, 0)
            self.view.draw(surf, BX, BY, EMPTY)
            ui.draw_queue(surf, NEXT_X, BY, NEXT_W, [], 20)

        # ---- opponent
        r = self.remote
        ui.avatar(surf, self.opp_name, (OX + 15, OY - 56), 15, ui.ACCENT_2)
        text(surf, self.opp_name, 17, (OX + 38, OY - 56), ui.TEXT, "midleft", "semibold")
        ui.draw_garbage_meter(surf, OX - 18, OY, OCELL, r.garbage, 7)
        self.opp_view.draw(surf, OX, OY, r.board, r.piece_cells(), r.piece[0] if r.piece else None,
                           dim=r.over)
        nx = OX + G.COLS * OCELL + 12
        ui.card(surf, (nx, OY, 62, 150), 12)
        ui.label(surf, "Next", (nx + 31, OY + 10), anchor="midtop", size=9)
        for i, k in enumerate(r.queue[:3]):
            ui.draw_mini(surf, k, (nx + 31, OY + 46 + i * 36), 11)
        el = max(r.elapsed, 1.0)
        sr = ui.card(surf, (OX - 6, OY + G.VISIBLE_ROWS * OCELL + 18, G.COLS * OCELL + 12, 58), 14)
        cw = sr.width // 3
        for i, (lab, val) in enumerate([("Score", f"{r.score:,}"), ("Lines", str(r.lines)),
                                        ("APM", f"{r.attack * 60 / el:.1f}")]):
            cx = sr.x + cw * i + cw // 2
            ui.label(surf, lab, (cx, sr.y + 10), anchor="midtop", size=9)
            text(surf, val, 16, (cx, sr.y + 26), ui.TEXT, "midtop", "semibold")
        if r.over:
            img = ui.gradient_text("K.O.", 60, ui.shade(ui.BAD, 1.3), ui.ACCENT_2, "black", 2)
            surf.blit(img, img.get_rect(center=(OX + G.COLS * OCELL // 2, OY + G.VISIBLE_ROWS * OCELL // 2)))

        self.draw_tally(surf)
        self.draw_states(surf, g)

    def draw_stats(self, surf, g):
        sy = BY + 126
        ui.card(surf, (HOLD_X, sy, SIDE_W, 256), 16)
        x = HOLD_X + 18
        y = ui.stat(surf, x, sy + 16, "Score", f"{self.shown_score:,}", big=True)
        pygame.draw.line(surf, (44, 50, 80), (x, y - 4), (HOLD_X + SIDE_W - 18, y - 4))
        el = max(g.elapsed, 1.0)
        grid = [("Lines", str(g.lines)), ("Attack", str(g.attack_sent)),
                ("APM", f"{g.attack_sent * 60 / el:.1f}"), ("PPS", f"{g.pieces_placed / el:.2f}"),
                ("Time", ui.fmt_time(g.elapsed)), ("Speed", f"Lv {g.level}")]
        for i, (lab, val) in enumerate(grid):
            cx = x + (i % 2) * 70
            cy = y + 6 + (i // 2) * 48
            ui.label(surf, lab, (cx, cy))
            text(surf, val, 17, (cx, cy + 16), ui.TEXT, weight="semibold")

    def draw_tally(self, surf):
        cx = (NEXT_X + NEXT_W + OX - 18) // 2
        box = pygame.Rect(0, 0, 150, 150)
        box.center = (cx, 330)
        ui.card(surf, box, 18, glow=ui.ACCENT if self.state == "playing" else None)
        ui.label(surf, f"Round {max(1, self.round)}", (cx, box.y + 18), ui.TEXT_3, "midtop")
        img = ui.gradient_text(f"{self.wins} : {self.losses}", 46, (255, 255, 255), (170, 182, 255), "black", 1)
        surf.blit(img, img.get_rect(center=(cx, box.y + 82)))
        text(surf, "YOU", 11, (cx - 30, box.y + 120), ui.ACCENT, "midtop", "bold")
        text(surf, "OPP", 11, (cx + 30, box.y + 120), ui.ACCENT_2, "midtop", "bold")

    def draw_states(self, surf, g):
        board_rect = pygame.Rect(BX, BY, G.COLS * CELL, G.VISIBLE_ROWS * CELL)
        cx, cy = board_rect.center
        if self.state == "waiting":
            ui.frost(surf, board_rect)
            text(surf, "Waiting for host", 20, (cx, cy - 10), ui.TEXT, "center", "semibold")
            for i in range(3):
                a = 0.5 + 0.5 * math.sin(self.t * 6 - i * 0.8)
                pygame.draw.circle(surf, ui.mix(ui.TEXT_3, ui.ACCENT, a), (cx + (i - 1) * 14, cy + 22), 4)
        elif self.state == "countdown":
            ui.frost(surf, board_rect, (6, 7, 14, 110), 5)
            n = max(1, math.ceil(self.countdown))
            phase = 1 - (self.countdown - math.floor(self.countdown)) if self.countdown % 1 else 0
            scale = 1.5 - 0.5 * ui.ease_out(phase * 2.2)
            img = ui.gradient_text(str(n), 120, (255, 255, 255), ui.ACCENT, "black")
            img = pygame.transform.smoothscale(img, (int(img.get_width() * scale), int(img.get_height() * scale)))
            img.set_alpha(int(255 * min(1.0, (1 - phase) * 3)))
            surf.blit(img, img.get_rect(center=(cx, cy - 20)))
            ui.label(surf, "Get ready", (cx, cy + 60), ui.TEXT_2, "midtop", 12)
        elif self.state == "playing" and self.go_t < 0.7:
            k = self.go_t / 0.7
            img = ui.gradient_text("GO!", 96, (255, 255, 255), ui.GOOD, "black")
            sc = 1 + 0.4 * k
            img = pygame.transform.smoothscale(img, (int(img.get_width() * sc), int(img.get_height() * sc)))
            img.set_alpha(int(255 * (1 - k)))
            surf.blit(img, img.get_rect(center=(cx, cy - 20)))
        elif self.state == "playing" and g and g.over:
            ui.frost(surf, board_rect)
            text(surf, "Topped out", 24, (cx, cy - 12), ui.BAD, "center", "display")
            text(surf, "Waiting for the result", 13, (cx, cy + 18), ui.TEXT_2, "center")

        if self.disconnected:
            modal(surf, "Disconnected", (ui.shade(ui.BAD, 1.3), ui.ACCENT_2),
                  [(f"{self.opp_name} left the match.", 15, ui.TEXT_2, "regular"),
                   (f"Final score  {self.wins} : {self.losses}", 18, ui.TEXT, "semibold")],
                  [(["Enter"], "Back to menu")])
        elif self.state == "result" and self.result_t > 0.3:
            won = self.result == "win"
            colors = (ui.shade(ui.GOLD, 1.25), ui.GOOD) if won else (ui.shade(ui.BAD, 1.3), ui.ACCENT_2)
            modal(surf, "Victory" if won else "Defeat", colors,
                  [(f"{self.wins} : {self.losses}", 34, ui.TEXT, "display"), ("match score", 12, ui.TEXT_3, "medium")],
                  [(["Enter"], "Rematch"), (["Esc"], "Leave (press twice)")],
                  width=480, extra=self.ready_rows)
        if self.esc_t > 0 and not self.disconnected:
            msg = "Press Esc again to leave the battle"
            tw = ui.text_size(msg, 14, "semibold")[0]
            pr = pygame.Rect(0, 0, tw + 36, 36)
            pr.midbottom = (W // 2, H - 16)
            ui.card(surf, pr, 18, alpha=235, border=60)
            text(surf, msg, 14, pr.center, ui.GOLD, "center", "semibold")

    def ready_rows(self, surf, cr, y):
        if surf is None:
            return 104
        rows = [(self.app.settings["name"], self.ready_self, ui.ACCENT), (self.opp_name, self.ready_opp, ui.ACCENT_2)]
        for i, (nm, ready, color) in enumerate(rows):
            r = pygame.Rect(cr.x + 40, y + i * 46, cr.width - 80, 40)
            ui.pill(surf, r, (255, 255, 255), 10, 30, radius=12)
            ui.avatar(surf, nm, (r.x + 22, r.centery), 13, color)
            text(surf, nm, 15, (r.x + 44, r.centery), ui.TEXT, "midleft", "semibold")
            if ready:
                ui.badge(surf, "ready", (r.right - 12, r.centery), ui.GOOD, "midright")
            else:
                text(surf, "deciding..." if i else "press Enter", 12, (r.right - 14, r.centery), ui.TEXT_3,
                     "midright")
        return 104

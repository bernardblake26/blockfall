"""Main menu with a live demo board."""
import math

import pygame

import bot
import game as G
import ui
import updater
from screens.common import PlayerView, Scene, draw_backdrop
from settings import ENTER_KEYS
from ui import H, W, text
from version import __version__

PANEL = pygame.Rect(372, 398, 456, 286)
LEFT = PANEL.x + 14
ROW_W = PANEL.width - 28
ROW_H = 34
LIST_Y = PANEL.y + 7
DEMO_CELL = 20
DEMO_Y = 168
DEMO_X = (88, W - 88 - 10 * DEMO_CELL)


class MenuScene(Scene):
    def __init__(self, app, message=None):
        super().__init__(app)
        self.sel = 0
        self.editing = False
        self.name_buf = ""
        self.message = message
        self.message_color = ui.BAD
        self.rects = []
        self.awaiting_check = False
        self.version_rect = pygame.Rect(0, 0, 0, 0)
        self.version_hover = False
        self.t = 0.0
        self.sel_y = float(LIST_Y)
        if not hasattr(app, "demos"):
            app.demos = [bot.DemoBot(), bot.DemoBot()]
            app.demo_views = [PlayerView(DEMO_CELL), PlayerView(DEMO_CELL)]

    @property
    def text_entry(self):
        return self.editing

    # ---------------------------------------------------------------- items
    def items(self):
        s = self.app.settings
        return [
            ("single", "Single Player", "Marathon - the speed rises every 10 lines"),
            ("level", "Starting Level", "Left / Right to change"),
            ("host", "Host LAN Battle", "Open a 1 vs 1 game on your network"),
            ("join", "Join LAN Battle", "Find nearby games or enter an address"),
            ("name", "Player Name", "Shown to your opponent"),
            ("controls", "Controls", "Rebind keys and tune auto-repeat"),
            ("update",) + self.update_text(),
            ("quit", "Quit", f"Best score so far: {s['best']:,}"),
        ]

    def update_text(self):
        u = self.app.updater
        if u.state == "checking":
            return "Checking for Updates", "Asking GitHub for the latest release..."
        if u.state == "available":
            if updater.can_self_install() and u.asset_url:
                return f"Get Version {u.latest}", "A new version is available"
            return f"Version {u.latest} on GitHub", "Running from source - update with git pull"
        if u.state == "downloading":
            return "Downloading Update", f"Version {u.latest} - {int(u.progress * 100)}%"
        if u.state == "ready":
            return f"Restart to Update", f"Version {u.latest} is ready to install"
        if u.state == "error":
            return "Check for Updates", "Last check failed - try again"
        return "Check for Updates", f"You're on version {__version__}"

    def set_message(self, msg, color=ui.BAD):
        self.message, self.message_color = msg, color

    def activate_update(self):
        app, u = self.app, self.app.updater
        if u.state == "ready":
            app.install_update_and_restart()
        elif u.state == "available":
            if updater.can_self_install() and u.asset_url:
                u.download()
            else:
                import webbrowser
                webbrowser.open(u.page_url)
                self.set_message("Running from source: use 'git pull' to update", ui.GOLD)
        elif u.state not in ("checking", "downloading"):
            u.check()
            self.awaiting_check = True

    def change_level(self, d):
        s = self.app.settings
        s["start_level"] = (s["start_level"] - 1 + d) % 15 + 1
        self.app.snd.play("select")

    def activate(self, key):
        app = self.app
        app.snd.play("confirm")
        if key == "single":
            app.go("single")
        elif key == "level":
            self.change_level(1)
        elif key == "host":
            app.go("host")
        elif key == "join":
            app.go("join")
        elif key == "name":
            self.editing = True
            self.name_buf = app.settings["name"]
        elif key == "controls":
            app.go("controls")
        elif key == "update":
            self.activate_update()
        elif key == "quit":
            app.quit()

    # ---------------------------------------------------------------- input
    def handle(self, e):
        items = self.items()
        if self.editing:
            if e.type == pygame.TEXTINPUT:
                for ch in e.text:
                    if ch.isprintable() and len(self.name_buf) < 16:
                        self.name_buf += ch
            elif e.type == pygame.KEYDOWN:
                if e.key == pygame.K_BACKSPACE:
                    self.name_buf = self.name_buf[:-1]
                elif e.key in ENTER_KEYS:
                    self.app.settings["name"] = self.name_buf.strip() or "Player"
                    self.app.save()
                    self.editing = False
                    self.app.snd.play("confirm")
                elif e.key == pygame.K_ESCAPE:
                    self.editing = False
            elif e.type == pygame.MOUSEBUTTONDOWN:
                self.editing = False
            return
        if e.type == pygame.KEYDOWN:
            self.message = None
            if e.key in (pygame.K_UP, pygame.K_w):
                self.sel = (self.sel - 1) % len(items)
                self.app.snd.play("select")
            elif e.key in (pygame.K_DOWN, pygame.K_s):
                self.sel = (self.sel + 1) % len(items)
                self.app.snd.play("select")
            elif e.key in (pygame.K_LEFT, pygame.K_RIGHT) and items[self.sel][0] == "level":
                self.change_level(-1 if e.key == pygame.K_LEFT else 1)
            elif e.key in ENTER_KEYS or e.key == pygame.K_SPACE:
                self.activate(items[self.sel][0])
            elif e.key == pygame.K_ESCAPE:
                self.app.quit()
        elif e.type == pygame.MOUSEMOTION:
            self.version_hover = self.version_rect.collidepoint(e.pos)
            for i, r in enumerate(self.rects):
                if r.collidepoint(e.pos) and self.sel != i:
                    self.sel = i
                    self.app.snd.play("select")
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            if self.version_rect.collidepoint(e.pos):
                self.app.snd.play("confirm")
                self.app.go("whatsnew")
                return
            for i, r in enumerate(self.rects):
                if r.collidepoint(e.pos):
                    self.sel = i
                    if items[i][0] == "level":
                        self.change_level(-1 if e.pos[0] < r.right - 60 else 1)
                    else:
                        self.activate(items[i][0])
                    break

    # ---------------------------------------------------------------- update
    def update(self, dt):
        self.t += dt
        target = LIST_Y + self.sel * ROW_H
        self.sel_y += (target - self.sel_y) * min(1.0, dt * 16)
        for demo, view in zip(self.app.demos, self.app.demo_views):
            demo.update(dt)
            view.consume(demo.g, None, sounds=False)
            view.update(dt, demo.g.board)

        u = self.app.updater
        if self.awaiting_check and u.state != "checking":
            self.awaiting_check = False
            if u.state == "uptodate":
                self.set_message(f"You have the latest version ({__version__})", ui.GOOD)
            elif u.state == "error":
                self.set_message(f"Update check failed: {u.error}")
            elif u.state == "available":
                self.set_message(f"Version {u.latest} is available", ui.GOOD)
        if u.error and u.state == "available" and not self.message:
            self.set_message(u.error)
            u.error = ""

    # ---------------------------------------------------------------- draw
    def draw(self, surf):
        draw_backdrop(surf, self.app, "menu")
        self.draw_demos(surf)
        self.draw_brand(surf)
        self.draw_list(surf)
        self.draw_footer(surf)

    def draw_brand(self, surf):
        k = ui.ease_out(self.t / 0.7)
        best = self.app.settings["best"]
        ui.label(surf, "Hi-score", (W // 2, 50), ui.PINK, "center", size=12)
        ui.neon_text(surf, f"{best:07d}", 22, (W // 2, 66), ui.GOLD, "midtop", "display", 3.0,
                     core=(255, 240, 180), strength=0.7)
        cy = 252 - int((1 - k) * 18)
        word = "BLOCKFALL"
        outline = ui.render_text(word, 72, (26, 4, 40), "black", 4.0)
        r = outline.get_rect(center=(W // 2, cy))
        for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 4), (-2, -2), (2, 2), (-2, 3), (2, -2), (0, 6)):
            surf.blit(outline, r.move(dx, dy))
        ui.neon_text(surf, word, 72, (W // 2, cy), ui.PINK, "center", "black", 4.0, int(255 * k),
                     top=(255, 255, 255), core=(64, 222, 255), strength=1.0, spread=22)
        items = self.items()
        if self.message:
            msg, color = self.message, self.message_color
        else:
            msg, color = items[self.sel][2], ui.CYAN
        ui.neon_text(surf, msg.upper(), 13, (W // 2, 374), color, "center", "display", 2.0,
                     core=ui.shade(color, 1.4), strength=0.6, spread=6)

    def draw_list(self, surf):
        items = self.items()
        self.rects = []
        ui.card(surf, PANEL, 18, alpha=200, edge=ui.PURPLE)
        sel_rect = pygame.Rect(LEFT, int(self.sel_y), ROW_W, ROW_H - 4)
        g, pad = ui.glow_ring(sel_rect.size, 10, ui.PINK, 12, 110)
        surf.blit(g, (sel_rect.x - pad, sel_rect.y - pad), special_flags=pygame.BLEND_RGB_ADD)
        ui.pill(surf, sel_rect, ui.PINK, 54, 230)
        for i, (key, title, desc) in enumerate(items):
            k = ui.ease_out((self.t - 0.04 * i) / 0.4)
            y = LIST_Y + i * ROW_H
            r = pygame.Rect(LEFT, y, ROW_W, ROW_H - 4)
            self.rects.append(r)
            if k <= 0:
                continue
            selected = i == self.sel
            color = ui.TEXT if selected else ui.TEXT_2
            if key == "update" and self.app.updater.state in ("available", "downloading", "ready"):
                color = ui.GOOD
            if key == "quit" and selected:
                color = ui.shade(ui.BAD, 1.3)
            x = r.x + 34 + int((1 - k) * 24)
            if selected:
                ui.neon_text(surf, title.upper(), 15, (x, r.centery), ui.PINK, "midleft", "display", 2.0,
                             core=color, strength=0.8, spread=6)
                ax, ay = r.x + 16, r.centery
                pygame.draw.polygon(surf, ui.shade(ui.PINK, 1.4), [(ax - 4, ay - 6), (ax + 4, ay), (ax - 4, ay + 6)])
            else:
                text(surf, title.upper(), 15, (x, r.centery), color, "midleft", "display", tracking=2.0,
                     alpha=int(255 * k))
            self.draw_row_widget(surf, key, r, selected)

    def draw_row_widget(self, surf, key, r, selected):
        s = self.app.settings
        right = r.right - 12
        cy = r.centery
        if key == "level":
            box = pygame.Rect(0, 0, 96, 24)
            box.midright = (right, cy)
            ui.pill(surf, box, ui.CYAN, 30 if selected else 14, 160)
            text(surf, "<", 15, (box.x + 15, cy), ui.CYAN, "center", "display")
            text(surf, ">", 15, (box.right - 15, cy), ui.CYAN, "center", "display")
            text(surf, f"{s['start_level']:02d}", 15, box.center, ui.TEXT, "center", "display")
        elif key == "name":
            shown = self.name_buf if self.editing else s["name"]
            tw = ui.text_size(shown or " ", 15, "semibold")[0]
            box = pygame.Rect(0, 0, max(120, tw + 30), 24)
            box.midright = (right, cy)
            ui.pill(surf, box, ui.CYAN, 40 if self.editing else 14, 230 if self.editing else 120)
            tr = text(surf, shown, 15, (box.x + 14, cy), ui.TEXT, "midleft", "semibold")
            if self.editing and int(self.t * 2.4) % 2 == 0:
                pygame.draw.line(surf, ui.CYAN, (tr.right + 2, cy - 8), (tr.right + 2, cy + 8), 2)
        elif key == "update":
            u = self.app.updater
            if u.state == "downloading":
                bar = pygame.Rect(0, 0, 110, 6)
                bar.midright = (right, cy)
                ui.progress_bar(surf, bar, u.progress, ui.GOOD, ui.CYAN)
            elif u.state in ("available", "ready"):
                ui.badge(surf, "new" if u.state == "available" else "ready", (right, cy), ui.GOOD, "midright", 10)
            elif u.state == "checking":
                for i in range(3):
                    a = 0.5 + 0.5 * math.sin(self.t * 6 - i * 0.8)
                    pygame.draw.rect(surf, ui.mix(ui.TEXT_3, ui.CYAN, a), (right - 30 + i * 12, cy - 3, 6, 6))

    def draw_demos(self, surf):
        k = ui.ease_out((self.t - 0.1) / 0.8)
        if k <= 0:
            return
        for i, (demo, view) in enumerate(zip(self.app.demos, self.app.demo_views)):
            g = demo.g
            dx = int((1 - k) * 50) * (-1 if i == 0 else 1)
            bx, by = DEMO_X[i] + dx, DEMO_Y
            ui.label(surf, f"CPU {i + 1}", (bx - 4, by - 30), ui.CYAN, size=11)
            text(surf, f"{g.lines:03d}", 14, (bx + 10 * DEMO_CELL + 4, by - 24), ui.TEXT_2, "midright", "display",
                 tracking=1.5)
            p = g.current
            view.draw(surf, bx, by, g.board, p.cells() if p else (), p.kind if p else None, g.ghost_cells(),
                      dim=g.over)
            if g.over:
                ui.neon_text(surf, "GAME OVER", 16, (bx + 5 * DEMO_CELL, by + 10 * DEMO_CELL), ui.PINK, "center",
                             "black", 2.0)
            nx = bx + 10 * DEMO_CELL // 2
            for j, kind in enumerate(g.queue[:3]):
                ui.draw_mini(surf, kind, (nx - 60 + j * 60, by + 20 * DEMO_CELL + 34), 12)

    def draw_footer(self, surf):
        y = H - 20
        if self.editing:
            ui.hint_bar(surf, [(["Enter"], "Save name"), (["Esc"], "Cancel")], (24, y), "left")
        else:
            ui.hint_bar(surf, [(["Up", "Down"], "Navigate"), (["Enter"], "Select"), (["M"], "Mute"),
                               (["F11"], "Fullscreen")], (24, y), "left")
        label_s = f"V{__version__}  WHAT'S NEW"
        color = ui.CYAN if self.version_hover else ui.TEXT_2
        self.version_rect = text(surf, label_s, 12, (W - 40, y), color, "midright", "display", tracking=1.5)
        cx = self.version_rect.right + 12
        pygame.draw.lines(surf, color, False, [(cx - 3, y - 5), (cx + 2, y), (cx - 3, y + 5)], 2)
        self.version_rect.width += 18

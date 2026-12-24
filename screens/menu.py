"""Main menu with a live demo board."""
import math

import pygame

import bot
import game as G
import ui
import updater
from screens.common import PlayerView, Scene
from settings import ENTER_KEYS
from ui import H, W, text
from version import __version__

LEFT = 88
ROW_H = 56
LIST_Y = 216
ROW_W = 480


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
        if not hasattr(app, "demo"):
            app.demo = bot.DemoBot()
            app.demo_view = PlayerView(22)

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
                        self.change_level(-1 if e.pos[0] < r.right - 70 else 1)
                    else:
                        self.activate(items[i][0])
                    break

    # ---------------------------------------------------------------- update
    def update(self, dt):
        self.t += dt
        self.app.ambient.update(dt)
        target = LIST_Y + self.sel * ROW_H
        self.sel_y += (target - self.sel_y) * min(1.0, dt * 16)
        demo = self.app.demo
        demo.update(dt)
        self.app.demo_view.consume(demo.g, None, sounds=False)
        self.app.demo_view.update(dt, demo.g.board)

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
        surf.blit(self.app.background, (0, 0))
        self.app.ambient.draw(surf)
        self.draw_brand(surf)
        self.draw_list(surf)
        self.draw_demo(surf)
        self.draw_footer(surf)

    def draw_brand(self, surf):
        k = ui.ease_out(self.t / 0.6)
        y = 78 - int((1 - k) * 12)
        surf.blit(self.app.logo48, (LEFT, y + 6))
        word = ui.gradient_text("BLOCKFALL", 52, (255, 255, 255), (170, 182, 255), "black", 2.0)
        word = word.copy()
        word.set_alpha(int(255 * k))
        surf.blit(word, (LEFT + 64, y))
        text(surf, "Stack, clear and outplay your friends over LAN.", 16, (LEFT + 2, y + 76), ui.TEXT_2,
             alpha=int(255 * k))
        if self.message:
            ui.pill(surf, (LEFT, y + 104, ui.text_size(self.message, 13, "semibold")[0] + 24, 24),
                    self.message_color, 30, 80)
            text(surf, self.message, 13, (LEFT + 12, y + 116), ui.shade(self.message_color, 1.2), "midleft",
                 "semibold")

    def draw_list(self, surf):
        items = self.items()
        self.rects = []
        sel_rect = pygame.Rect(LEFT - 14, int(self.sel_y) - 4, ROW_W + 28, ROW_H - 4)
        ui.card(surf, sel_rect, 14, shadow=True, alpha=200, border=40, glow=ui.ACCENT)
        bar = pygame.Rect(sel_rect.x + 6, sel_rect.y + 12, 3, sel_rect.height - 24)
        pygame.draw.rect(surf, ui.ACCENT, bar, border_radius=2)
        for i, (key, title, desc) in enumerate(items):
            k = ui.ease_out((self.t - 0.05 * i) / 0.45)
            if k <= 0:
                self.rects.append(pygame.Rect(0, 0, 0, 0))
                continue
            y = LIST_Y + i * ROW_H
            x = LEFT + 6 + int((1 - k) * 30)
            alpha = int(255 * k)
            r = pygame.Rect(LEFT - 14, y - 4, ROW_W + 28, ROW_H - 4)
            self.rects.append(r)
            selected = i == self.sel
            title_color = ui.TEXT if selected else ui.TEXT_2
            if key == "update" and self.app.updater.state in ("available", "downloading", "ready"):
                title_color = ui.GOOD
            if key == "quit" and selected:
                title_color = ui.shade(ui.BAD, 1.15)
            text(surf, title, 19, (x + 8, y + 6), title_color, weight="semibold", alpha=alpha)
            text(surf, desc, 13, (x + 8, y + 30), ui.TEXT_3 if not selected else ui.TEXT_2, alpha=alpha)
            self.draw_row_widget(surf, key, r, selected)

    def draw_row_widget(self, surf, key, r, selected):
        s = self.app.settings
        right = r.right - 18
        cy = r.centery
        if key == "level":
            box = pygame.Rect(0, 0, 104, 32)
            box.midright = (right, cy)
            ui.pill(surf, box, ui.ACCENT if selected else (255, 255, 255), 30 if selected else 12, 70)
            text(surf, "<", 16, (box.x + 18, cy), ui.TEXT_2, "center", "bold")
            text(surf, ">", 16, (box.right - 18, cy), ui.TEXT_2, "center", "bold")
            text(surf, str(s["start_level"]), 17, box.center, ui.TEXT, "center", "bold")
        elif key == "name":
            shown = self.name_buf if self.editing else s["name"]
            tw = ui.text_size(shown or " ", 15, "semibold")[0]
            box = pygame.Rect(0, 0, max(120, tw + 34), 32)
            box.midright = (right, cy)
            ui.pill(surf, box, ui.ACCENT if self.editing else (255, 255, 255), 34 if self.editing else 12,
                    150 if self.editing else 60, radius=9)
            tr = text(surf, shown, 15, (box.x + 16, cy), ui.TEXT, "midleft", "semibold")
            if self.editing and int(self.t * 2.4) % 2 == 0:
                pygame.draw.line(surf, ui.ACCENT, (tr.right + 2, cy - 9), (tr.right + 2, cy + 9), 2)
        elif key == "update":
            u = self.app.updater
            if u.state == "downloading":
                bar = pygame.Rect(0, 0, 120, 6)
                bar.midright = (right, cy)
                ui.progress_bar(surf, bar, u.progress, ui.GOOD, ui.ACCENT)
            elif u.state in ("available", "ready"):
                ui.badge(surf, "new" if u.state == "available" else "ready", (right, cy), ui.GOOD, "midright")
            elif u.state == "checking":
                for i in range(3):
                    a = 0.5 + 0.5 * math.sin(self.t * 6 - i * 0.8)
                    pygame.draw.circle(surf, ui.mix(ui.TEXT_3, ui.ACCENT, a), (right - 24 + i * 12, cy), 3)
        elif selected:
            cx = right - 6
            pygame.draw.lines(surf, ui.ACCENT, False, [(cx - 5, cy - 6), (cx + 1, cy), (cx - 5, cy + 6)], 2)

    def draw_demo(self, surf):
        k = ui.ease_out((self.t - 0.15) / 0.7)
        if k <= 0:
            return
        dx = int((1 - k) * 40)
        box = pygame.Rect(640 + dx, 70, 472, 590)
        ui.card(surf, box, 22, alpha=150, border=24)
        ui.label(surf, "Live demo", (box.x + 28, box.y + 22), ui.TEXT_3)
        pulse = 0.5 + 0.5 * math.sin(self.t * 4)
        pygame.draw.circle(surf, ui.mix(ui.BAD, (255, 160, 170), pulse), (box.x + 110, box.y + 28), 4)
        demo, view = self.app.demo, self.app.demo_view
        g = demo.g
        cell = view.cell
        bx, by = box.x + 30, box.y + 66
        p = g.current
        view.draw(surf, bx, by, g.board, p.cells() if p else (), p.kind if p else None, g.ghost_cells(),
                  dim=g.over)
        sx = bx + G.COLS * cell + 26
        ui.label(surf, "Next", (sx, by))
        for i, kind in enumerate(g.queue[:4]):
            ui.draw_mini(surf, kind, (sx + 50, by + 44 + i * 52), 16 if i == 0 else 13)
        y = by + 270
        y = ui.stat(surf, sx, y, "Lines", f"{g.lines}")
        y = ui.stat(surf, sx, y, "Your best", f"{self.app.settings['best']:,}", color=ui.GOLD)
        text(surf, "A built-in bot", 12, (sx, box.bottom - 58), ui.TEXT_3)
        text(surf, "plays while you", 12, (sx, box.bottom - 42), ui.TEXT_3)
        text(surf, "decide.", 12, (sx, box.bottom - 26), ui.TEXT_3)

    def draw_footer(self, surf):
        y = H - 28
        if self.editing:
            ui.hint_bar(surf, [(["Enter"], "Save name"), (["Esc"], "Cancel")], (LEFT - 14, y), "left")
        else:
            ui.hint_bar(surf, [(["Up", "Down"], "Navigate"), (["Enter"], "Select"), (["M"], "Mute"),
                               (["F11"], "Fullscreen")], (LEFT - 14, y), "left")
        label_s = f"v{__version__}   What's new"
        color = ui.TEXT if self.version_hover else ui.TEXT_3
        self.version_rect = text(surf, label_s, 13, (W - 88, y), color, "midright", "medium")
        cx = self.version_rect.right + 10
        pygame.draw.lines(surf, color, False, [(cx - 3, y - 5), (cx + 2, y), (cx - 3, y + 5)], 2)
        self.version_rect.width += 16

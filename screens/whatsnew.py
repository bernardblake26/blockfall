"""Update log: shown after an update, or from the version link in the menu."""
import pygame

import changelog
import ui
import updater
from screens.common import BackButton, Scene, page_header
from settings import ENTER_KEYS
from ui import H, W, text
from version import __version__


class WhatsNewScene(Scene):
    def __init__(self, app, since=None, updated=False):
        super().__init__(app)
        entries = changelog.load()
        shown = changelog.entries_between(entries, since, __version__) if updated else \
            changelog.entries_between(entries, None, __version__)
        self.entries = shown or entries
        self.updated = updated
        self.scroll = 0.0
        self.scroll_target = 0.0
        self.content_h = 0
        self.view_h = 1
        self.button = pygame.Rect(0, 0, 220, 46)
        self.button.center = (W // 2, H - 70)
        self.hover = False
        self.back = BackButton()
        self.t = 0.0

    def close(self):
        self.app.snd.play("confirm")
        self.app.go("menu")

    def scroll_by(self, d):
        self.scroll_target = max(0.0, min(self.scroll_target + d, max(0, self.content_h - self.view_h)))

    def handle(self, e):
        if self.back.handle(e):
            self.close()
            return
        if e.type == pygame.KEYDOWN:
            if e.key in ENTER_KEYS or e.key in (pygame.K_ESCAPE, pygame.K_SPACE):
                self.close()
            elif e.key == pygame.K_DOWN:
                self.scroll_by(60)
            elif e.key == pygame.K_UP:
                self.scroll_by(-60)
            elif e.key == pygame.K_PAGEDOWN:
                self.scroll_by(self.view_h - 40)
            elif e.key == pygame.K_PAGEUP:
                self.scroll_by(-(self.view_h - 40))
        elif e.type == pygame.MOUSEWHEEL:
            self.scroll_by(-e.y * 60)
        elif e.type == pygame.MOUSEMOTION:
            self.hover = self.button.collidepoint(e.pos)
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and self.button.collidepoint(e.pos):
            self.close()

    def update(self, dt):
        self.t += dt
        self.app.ambient.update(dt)
        self.scroll += (self.scroll_target - self.scroll) * min(1.0, dt * 14)

    def draw(self, surf):
        surf.blit(self.app.background, (0, 0))
        self.app.ambient.draw(surf)
        if self.updated:
            page_header(surf, "Update installed", "What's New",
                        f"Blockfall has been updated to version {__version__}.")
        else:
            page_header(surf, "Update log", "What's New", f"You're on version {__version__}.")
        self.back.draw(surf)

        box = ui.card(surf, (W // 2 - 400, 152, 800, 440), 22)
        inner = pygame.Rect(box.x + 40, box.y + 28, box.width - 80, box.height - 56)
        self.view_h = inner.height
        surf.set_clip(inner)
        y = inner.y - int(self.scroll)
        if not self.entries:
            text(surf, "No update notes were found.", 18, (inner.centerx, inner.y + 40), ui.TEXT_2, "center")
            text(surf, f"See github.com/{updater.GITHUB_REPO}/releases", 14, (inner.centerx, inner.y + 70),
                 ui.TEXT_3, "center")
        line_x = inner.x + 7
        for i, (version, date, lines) in enumerate(self.entries):
            current = version == __version__
            top = y
            pygame.draw.circle(surf, ui.ACCENT if current else (70, 78, 116), (line_x, y + 14), 7)
            pygame.draw.circle(surf, ui.BG_BOTTOM, (line_x, y + 14), 3)
            head = text(surf, f"Version {version}", 22, (inner.x + 30, y), ui.TEXT, weight="display")
            if current:
                ui.badge(surf, "current", (head.right + 12, head.centery + 1), ui.GOOD, "midleft")
            if date:
                text(surf, date, 13, (inner.right, y + 8), ui.TEXT_3, "topright", "medium")
            y += 40
            for line in lines:
                stripped = line.strip()
                bullet = stripped[:2] in ("- ", "* ")
                content = (stripped[2:] if bullet else stripped).replace("**", "").replace("`", "")
                kind = None
                for prefix in ("New:", "Fixed:", "Improved:"):
                    if content.startswith(prefix):
                        kind, content = prefix[:-1], content[len(prefix):].strip()
                        content = content[:1].upper() + content[1:]
                x = inner.x + 30
                if kind:
                    color = {"New": ui.ACCENT, "Fixed": ui.WARN, "Improved": ui.GOOD}[kind]
                    br = ui.badge(surf, kind, (x, y + 2), color)
                    x = br.right + 10
                elif bullet:
                    pygame.draw.circle(surf, ui.TEXT_3, (x + 4, y + 11), 2)
                    x += 16
                for part in ui.wrap(content, 15, inner.right - x):
                    text(surf, part, 15, (x, y), ui.TEXT_2)
                    y += 23
                y += 6
            y += 22
            if i < len(self.entries) - 1:
                pygame.draw.line(surf, (46, 52, 84), (line_x, top + 24), (line_x, y + 6), 2)
        self.content_h = y + int(self.scroll) - inner.y
        surf.set_clip(None)

        if self.content_h > self.view_h:
            fade = ui.vertical_gradient((inner.width + 40, 36), (24, 28, 48, 0), (20, 23, 40, 230))
            surf.blit(fade, (inner.x - 20, box.bottom - 46))
            track = pygame.Rect(box.right - 16, inner.y, 4, inner.height)
            ui.pill(surf, track, (255, 255, 255), 14, 0)
            th = max(30, int(track.height * self.view_h / self.content_h))
            ty = track.y + int((track.height - th) * self.scroll / max(1, self.content_h - self.view_h))
            ui.pill(surf, (track.x, ty, track.width, th), ui.ACCENT, 160, 0)

        ui.button(surf, self.button, "Continue", hot=self.hover, primary=True)
        ui.hint_bar(surf, [(["Enter"], "Continue"), (["Up", "Down"], "Scroll")], (W // 2, H - 24))

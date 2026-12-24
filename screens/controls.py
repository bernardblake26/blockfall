"""Controls screen: rebind keys and tune auto-repeat."""
import math

import pygame

import ui
from screens.common import BackButton, Scene, page_header
from settings import (ACTIONS, DEFAULT_ARR, DEFAULT_CONTROLS, DEFAULT_DAS, ENTER_KEYS, RESERVED_KEYS,
                      key_label)
from ui import H, W, text

SLIDERS = {"das": (50, 300, 10), "arr": (0, 100, 5)}


class ControlsScene(Scene):
    """Rebind keys and tune auto-repeat. Settings are saved immediately."""

    def __init__(self, app):
        super().__init__(app)
        self.rows = [("action", a, label) for a, label in ACTIONS] + [
            ("das", None, "Auto-repeat delay"),
            ("arr", None, "Auto-repeat speed"),
            ("reset", None, "Reset to defaults"),
            ("back", None, "Back"),
        ]
        self.row = 0
        self.col = 0
        self.capture = None          # (action, slot) waiting for a key press
        self.msg = "Enter or click a slot, then press the key you want."
        self.msg_color = ui.DIM
        self.hits = []               # (rect, row, col)
        self.t = 0.0
        self.back = BackButton()
        self.tracks = {}             # slider kind -> track rect
        self.drag = None

    @property
    def text_entry(self):
        return self.capture is not None

    def label_of(self, action):
        return dict(ACTIONS).get(action, action)

    def set_msg(self, s, color=ui.DIM):
        self.msg, self.msg_color = s, color

    def assign(self, action, slot, key):
        controls = self.app.settings["controls"]
        moved = None
        for a, keys in controls.items():
            for i, k in enumerate(keys):
                if k == key and not (a == action and i == slot):
                    keys[i] = None
                    moved = a
        controls[action][slot] = key
        self.app.settings_changed()
        if moved:
            self.set_msg(f"{key_label(key)} now does '{self.label_of(action)}' "
                         f"(removed from '{self.label_of(moved)}')", ui.ACCENT)
        else:
            self.set_msg(f"'{self.label_of(action)}' set to {key_label(key)}", ui.GREEN)
        self.app.snd.play("confirm")

    def clear(self, action, slot):
        self.app.settings["controls"][action][slot] = None
        self.app.settings_changed()
        self.set_msg(f"Cleared a key from '{self.label_of(action)}'")
        if not any(self.app.settings["controls"][action]):
            self.set_msg(f"Warning: '{self.label_of(action)}' has no key now", ui.RED)

    def adjust(self, kind, d):
        s = self.app.settings
        if kind == "das":
            s["das"] = max(50, min(300, s["das"] + 10 * d))
        else:
            s["arr"] = max(0, min(100, s["arr"] + 5 * d))
        self.app.settings_changed()
        self.app.snd.play("select")

    def activate(self, row, col):
        kind, action, _ = self.rows[row]
        self.row, self.col = row, col
        if kind == "action":
            self.capture = (action, col)
            self.set_msg(f"Press a key for '{self.label_of(action)}'   (Esc cancels)", ui.ACCENT)
            self.app.snd.play("select")
        elif kind in ("das", "arr"):
            self.adjust(kind, 1)
        elif kind == "reset":
            s = self.app.settings
            s["controls"] = {a: list(k) for a, k in DEFAULT_CONTROLS.items()}
            s["das"], s["arr"] = DEFAULT_DAS, DEFAULT_ARR
            self.app.settings_changed()
            self.set_msg("Controls reset to defaults", ui.GREEN)
            self.app.snd.play("confirm")
        elif kind == "back":
            self.app.go("menu")

    def _handle(self, e):
        if self.capture:
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    self.set_msg("Cancelled")
                elif e.key in RESERVED_KEYS:
                    self.set_msg("Esc and F11 are reserved - choose another key", ui.RED)
                    return
                else:
                    self.assign(*self.capture, e.key)
                self.capture = None
            elif e.type == pygame.MOUSEBUTTONDOWN:
                self.capture = None
                self.set_msg("Cancelled")
            return

        if e.type == pygame.KEYDOWN:
            kind = self.rows[self.row][0]
            if e.key == pygame.K_ESCAPE:
                self.app.go("menu")
            elif e.key == pygame.K_UP:
                self.row = (self.row - 1) % len(self.rows)
            elif e.key == pygame.K_DOWN:
                self.row = (self.row + 1) % len(self.rows)
            elif e.key in (pygame.K_LEFT, pygame.K_RIGHT):
                d = -1 if e.key == pygame.K_LEFT else 1
                if kind == "action":
                    self.col = 0 if d < 0 else 1
                elif kind in ("das", "arr"):
                    self.adjust(kind, d)
            elif e.key in ENTER_KEYS:
                self.activate(self.row, self.col)
            elif e.key in (pygame.K_DELETE, pygame.K_BACKSPACE) and kind == "action":
                self.clear(self.rows[self.row][1], self.col)
        elif e.type == pygame.MOUSEMOTION:
            for rect, row, col in self.hits:
                if rect.collidepoint(e.pos):
                    self.row, self.col = row, col
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button in (1, 3):
            for rect, row, col in self.hits:
                if not rect.collidepoint(e.pos):
                    continue
                self.row, self.col = row, col
                kind, action, _ = self.rows[row]
                if kind == "action" and e.button == 3:
                    self.clear(action, col)
                elif kind in ("das", "arr"):
                    self.adjust(kind, -1 if e.pos[0] < rect.centerx or e.button == 3 else 1)
                elif e.button == 1:
                    self.activate(row, col)
                break


    def set_slider(self, kind, x):
        lo, hi, step = SLIDERS[kind]
        tr = self.tracks[kind]
        t = max(0.0, min(1.0, (x - tr.x) / tr.width))
        v = int(round((lo + t * (hi - lo)) / step) * step)
        if v != self.app.settings[kind]:
            self.app.settings[kind] = v
            self.app.settings_changed()

    def handle(self, e):
        if not self.capture:
            if self.back.handle(e):
                self.app.go("menu")
                return
            if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                for kind, tr in self.tracks.items():
                    if tr.inflate(16, 24).collidepoint(e.pos):
                        self.drag = kind
                        self.row = [r[0] for r in self.rows].index(kind)
                        self.set_slider(kind, e.pos[0])
                        return
            elif e.type == pygame.MOUSEMOTION and self.drag:
                self.set_slider(self.drag, e.pos[0])
                return
            elif e.type == pygame.MOUSEBUTTONUP and self.drag:
                self.drag = None
                self.app.snd.play("select")
                return
        self._handle(e)

    def update(self, dt):
        self.t += dt
        self.app.ambient.update(dt)

    # ---------------------------------------------------------------- draw
    def draw(self, surf):
        surf.blit(self.app.background, (0, 0))
        self.app.ambient.draw(surf)
        page_header(surf, "Settings", "Controls", "Click a slot, then press the key you want. Changes save instantly.")
        self.back.draw(surf)
        box = ui.card(surf, (W // 2 - 430, 150, 860, 506), 22)
        self.hits = []
        s = self.app.settings
        col_x = [box.x + 36, box.x + 470, box.x + 650]
        ui.label(surf, "Action", (col_x[0], box.y + 22))
        ui.label(surf, "Primary", (col_x[1], box.y + 22))
        ui.label(surf, "Secondary", (col_x[2], box.y + 22))
        y = box.y + 46
        for i, (kind, action, label) in enumerate(self.rows):
            selected = i == self.row
            if kind == "action":
                row_rect = pygame.Rect(box.x + 16, y, box.width - 32, 34)
                if selected:
                    ui.pill(surf, row_rect, ui.ACCENT, 22, 0, radius=10)
                text(surf, label, 16, (col_x[0], y + 17), ui.TEXT if selected else ui.TEXT_2, "midleft",
                     "medium")
                for slot in (0, 1):
                    r = pygame.Rect(col_x[slot + 1], y + 2, 164, 30)
                    self.draw_slot(surf, r, action, slot, selected and self.col == slot)
                    self.hits.append((r, i, slot))
                y += 36
            elif kind in SLIDERS:
                if kind == "das":
                    y += 10
                    pygame.draw.line(surf, (40, 45, 72), (box.x + 32, y - 4), (box.right - 32, y - 4))
                    y += 6
                self.draw_slider(surf, box, y, kind, label, selected)
                self.hits.append((pygame.Rect(box.x + 16, y, box.width - 32, 40), i, 0))
                y += 42
            elif kind == "reset":
                r = pygame.Rect(box.x + 36, box.bottom - 64, 200, 42)
                ui.button(surf, r, "Reset to defaults", hot=selected)
                self.hits.append((r, i, 0))
            elif kind == "back":
                r = pygame.Rect(box.right - 36 - 160, box.bottom - 64, 160, 42)
                ui.button(surf, r, "Done", hot=selected, primary=True)
                self.hits.append((r, i, 0))
        text(surf, self.msg, 13, (W // 2, box.bottom + 20), ui.shade(self.msg_color, 1.1), "center", "medium")
        ui.hint_bar(surf, [(["Up", "Down"], "Row"), (["Left", "Right"], "Slot / value"), (["Enter"], "Change"),
                           (["Del"], "Clear"), (["Esc"], "Back")], (W // 2, H - 24))

    def draw_slot(self, surf, r, action, slot, active):
        capturing = self.capture == (action, slot)
        k = self.app.settings["controls"][action][slot]
        if capturing:
            pulse = 0.5 + 0.5 * math.sin(self.t * 7)
            g, pad = ui.glow_ring(r.size, 9, ui.ACCENT, 10, int(80 + 80 * pulse))
            surf.blit(g, (r.x - pad, r.y - pad), special_flags=pygame.BLEND_RGB_ADD)
            ui.pill(surf, r, ui.ACCENT, 40, 200, radius=9)
            text(surf, "Press a key...", 13, r.center, ui.TEXT, "center", "semibold")
            return
        ui.pill(surf, r, ui.ACCENT if active else (255, 255, 255), 34 if active else 12,
                170 if active else 44, radius=9)
        pygame.draw.line(surf, (0, 0, 0), (r.x + 8, r.bottom), (r.right - 8, r.bottom))
        if k is None:
            text(surf, "Not set", 13, r.center, ui.TEXT_3, "center")
        else:
            text(surf, key_label(k), 14, r.center, ui.TEXT, "center", "semibold")

    def draw_slider(self, surf, box, y, kind, label, selected):
        lo, hi, _ = SLIDERS[kind]
        v = self.app.settings[kind]
        text(surf, label, 16, (box.x + 36, y + 12), ui.TEXT if selected else ui.TEXT_2, "midleft", "medium")
        hint = "Hold time before a piece starts sliding" if kind == "das" else "Time between slide steps"
        text(surf, hint, 12, (box.x + 36, y + 31), ui.TEXT_3, "midleft")
        tr = pygame.Rect(box.x + 470, y + 17, 270, 6)
        self.tracks[kind] = tr
        t = (v - lo) / (hi - lo)
        ui.progress_bar(surf, tr, t)
        kx = tr.x + int(tr.width * t)
        pygame.draw.circle(surf, (0, 0, 0), (kx, tr.centery + 2), 10)
        pygame.draw.circle(surf, ui.TEXT if selected or self.drag == kind else ui.TEXT_2, (kx, tr.centery), 9)
        pygame.draw.circle(surf, ui.ACCENT, (kx, tr.centery), 4)
        val = "instant" if kind == "arr" and v == 0 else f"{v} ms"
        text(surf, val, 14, (box.right - 36, tr.centery), ui.TEXT, "midright", "semibold")

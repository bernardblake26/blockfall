"""Blockfall: a falling-block puzzle game with single-player and LAN battle modes."""
import json
import math
import random
import sys
from pathlib import Path

import pygame

import game as G
import net
import ui
import changelog
import updater
from version import __version__
from sound import Sound
from ui import W, H, text

SETTINGS_PATH = Path.home() / ".blockfall.json"

ACTIONS = [
    ("left", "Move left"),
    ("right", "Move right"),
    ("soft", "Soft drop"),
    ("hard", "Hard drop"),
    ("cw", "Rotate clockwise"),
    ("ccw", "Rotate counter-clockwise"),
    ("180", "Rotate 180 degrees"),
    ("hold", "Hold piece"),
]
DEFAULT_CONTROLS = {
    "left": [pygame.K_LEFT, None],
    "right": [pygame.K_RIGHT, None],
    "soft": [pygame.K_DOWN, None],
    "hard": [pygame.K_SPACE, None],
    "cw": [pygame.K_UP, pygame.K_x],
    "ccw": [pygame.K_z, pygame.K_LCTRL],
    "180": [pygame.K_a, None],
    "hold": [pygame.K_c, pygame.K_LSHIFT],
}
RESERVED_KEYS = {pygame.K_ESCAPE, pygame.K_F11}   # always: back/pause and fullscreen
DEFAULT_DAS, DEFAULT_ARR = 160, 33                # milliseconds
ENTER_KEYS = (pygame.K_RETURN, pygame.K_KP_ENTER)
TITLE_H = 30


def load_settings():
    try:
        data = json.loads(SETTINGS_PATH.read_text("utf-8"))
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    data.setdefault("name", "Player")
    data.setdefault("best", 0)
    data.setdefault("start_level", 1)
    data.setdefault("muted", False)
    data.setdefault("last_ip", "")
    data.setdefault("auto_update", True)
    data["controls"] = _valid_controls(data.get("controls"))
    data["das"] = _clamp_int(data.get("das"), 50, 300, DEFAULT_DAS)
    data["arr"] = _clamp_int(data.get("arr"), 0, 100, DEFAULT_ARR)
    return data


def _clamp_int(v, lo, hi, default):
    return max(lo, min(hi, v)) if isinstance(v, int) and not isinstance(v, bool) else default


def _valid_controls(c):
    out = {a: list(keys) for a, keys in DEFAULT_CONTROLS.items()}
    if not isinstance(c, dict):
        return out
    for action in out:
        keys = c.get(action)
        if isinstance(keys, list) and len(keys) == 2 and \
                all(k is None or (isinstance(k, int) and k not in RESERVED_KEYS) for k in keys):
            out[action] = keys
    return out


def key_label(k):
    if k is None:
        return "-"
    name = pygame.key.name(k)
    return name.title() if name else f"Key {k}"


def save_settings(data):
    try:
        SETTINGS_PATH.write_text(json.dumps(data, indent=2), "utf-8")
    except OSError:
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


def play_game_events(g, snd, popups, flashes):
    names = [e[0] for e in g.events]
    for name, data in g.events:
        if name == "move":
            snd.play("move")
        elif name == "rotate":
            snd.play("rotate")
        elif name == "harddrop":
            snd.play("harddrop")
        elif name == "lock" and "harddrop" not in names:
            snd.play("lock")
        elif name == "hold":
            snd.play("hold")
        elif name == "clear":
            n = data["lines"]
            if data["perfect"]:
                snd.play("perfect")
            elif data["tspin"]:
                snd.play("tspin")
            elif n == 4:
                snd.play("quad")
            elif n:
                snd.play(f"clear{n}")
            color = ui.BLUE if data["tspin"] else (ui.GREEN if data["perfect"] else ui.ACCENT)
            popups.add(data["text"], color)
            flashes.add(data["rows"])
        elif name == "garbage":
            snd.play("garbage")
        elif name == "incoming":
            snd.play("incoming")
        elif name == "levelup":
            snd.play("levelup")
            popups.add([f"LEVEL {data}"], ui.GREEN)
    g.events.clear()


def draw_title(surf, s, y=60, size=56):
    text(surf, s, size, (W // 2 + 3, y + 3), (0, 0, 0), anchor="center", bold=True)
    text(surf, s, size, (W // 2, y), ui.ACCENT, anchor="center", bold=True)


def draw_center_box(surf, lines, rect=None):
    """lines: list of (text, size, color)."""
    full = rect is None
    rect = pygame.Rect(rect) if rect else surf.get_rect()
    ui.overlay(surf, rect)
    total = sum(s + 14 for _, s, _ in lines)
    y = rect.centery - total // 2
    if full:
        width = max(ui.font(size, True).size(s)[0] for s, size, _ in lines) + 100
        card = pygame.Rect(0, 0, max(width, 460), total + 50)
        card.center = rect.center
        ui.panel(surf, card)
    for s, size, color in lines:
        text(surf, s, size, (rect.centerx, y + size // 2), color, anchor="center", bold=True)
        y += size + 14


class FallingBackground:
    def __init__(self, n=18):
        self.items = [self._new(random.uniform(-H, H)) for _ in range(n)]

    def _new(self, y=None):
        return {"k": random.choice(G.KINDS), "x": random.uniform(0, W), "y": -120 if y is None else y,
                "v": random.uniform(25, 70), "r": random.randrange(4), "c": random.choice([18, 22, 26])}

    def update(self, dt):
        for i, it in enumerate(self.items):
            it["y"] += it["v"] * dt
            if it["y"] > H + 40:
                self.items[i] = self._new()

    def draw(self, surf):
        for it in self.items:
            color = ui._shade(ui.PIECE_COLORS[it["k"]], 0.28)
            for cx, cy in G.SHAPES[it["k"]][it["r"]]:
                ui.draw_cell(surf, it["x"] + cx * it["c"], it["y"] + cy * it["c"], it["c"], color)


# ---------------------------------------------------------------- scenes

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


class MenuScene(Scene):
    def __init__(self, app, message=None):
        super().__init__(app)
        self.sel = 0
        self.editing = False
        self.name_buf = ""
        self.message = message
        self.message_color = ui.RED
        self.rects = []
        self.bg = app.menu_bg
        self.awaiting_check = False
        self.version_rect = pygame.Rect(0, 0, 0, 0)
        self.version_hover = False

    @property
    def text_entry(self):
        return self.editing

    def items(self):
        s = self.app.settings
        name = self.name_buf + "_" if self.editing else s["name"]
        return [
            ("single", "Single Player"),
            ("level", f"Start Level   <  {s['start_level']}  >"),
            ("host", "Host LAN Battle"),
            ("join", "Join LAN Battle"),
            ("name", f"Name:  {name}"),
            ("controls", "Controls"),
            ("update", self.update_label()),
            ("quit", "Quit"),
        ]

    def update_label(self):
        u = self.app.updater
        if u.state == "checking":
            return "Checking for updates..."
        if u.state == "available":
            return f"Get update v{u.latest}" if updater.can_self_install() and u.asset_url \
                else f"Update v{u.latest} on GitHub"
        if u.state == "downloading":
            return f"Downloading update...  {int(u.progress * 100)}%"
        if u.state == "ready":
            return f"Restart to update to v{u.latest}"
        return "Check for updates"

    def set_message(self, msg, color=ui.RED):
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
                self.set_message("Running from source: use 'git pull' to update", ui.ACCENT)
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
            app.switch(SingleScene(app))
        elif key == "level":
            self.change_level(1)
        elif key == "host":
            app.switch(HostScene(app))
        elif key == "join":
            app.switch(JoinScene(app))
        elif key == "name":
            self.editing = True
            self.name_buf = app.settings["name"]
        elif key == "controls":
            app.switch(ControlsScene(app))
        elif key == "update":
            self.activate_update()
        elif key == "quit":
            app.quit()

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
                elif e.key == pygame.K_ESCAPE:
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
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            if self.version_rect.collidepoint(e.pos):
                self.app.snd.play("confirm")
                self.app.switch(WhatsNewScene(self.app))
                return
            for i, r in enumerate(self.rects):
                if r.collidepoint(e.pos):
                    self.sel = i
                    self.activate(items[i][0])
                    break

    def update(self, dt):
        self.bg.update(dt)
        u = self.app.updater
        if self.awaiting_check and u.state != "checking":
            self.awaiting_check = False
            if u.state == "uptodate":
                self.set_message(f"You have the latest version (v{__version__})", ui.GREEN)
            elif u.state == "error":
                self.set_message(f"Update check failed: {u.error}")
            elif u.state == "available":
                self.set_message(f"Version {u.latest} is available!", ui.GREEN)
        if u.error and u.state == "available" and not self.message:
            self.set_message(u.error)
            u.error = ""

    def draw(self, surf):
        surf.fill(ui.BG)
        self.bg.draw(surf)
        draw_title(surf, "BLOCKFALL", 120, 84)
        text(surf, "falling-block puzzle  -  solo & LAN battle", 18, (W // 2, 180), ui.DIM, anchor="center")
        self.rects = []
        y = 248
        for i, (key, label) in enumerate(self.items()):
            selected = i == self.sel
            r = pygame.Rect(0, 0, 440, 46)
            r.center = (W // 2, y)
            if selected:
                pygame.draw.rect(surf, ui.PANEL, r, border_radius=10)
                pygame.draw.rect(surf, ui.ACCENT, r, 2, border_radius=10)
            color = ui.TEXT if selected else ui.DIM
            if key == "update" and self.app.updater.state in ("available", "downloading", "ready"):
                color = ui.GREEN
            text(surf, label, 24, r.center, color, anchor="center", bold=selected)
            self.rects.append(r)
            y += 52
        hint = "Enter: confirm   Esc: cancel" if self.editing else \
            "Arrow keys / mouse to choose   Enter to select   M mute   F11 fullscreen"
        text(surf, hint, 15, (W // 2, H - 30), ui.DIM, anchor="center")
        text(surf, f"Best score: {self.app.settings['best']:,}", 16, (20, H - 30), ui.DIM, anchor="midleft")
        self.version_rect = text(surf, f"v{__version__}  -  What's new", 16, (W - 20, H - 30),
                                 ui.ACCENT if self.version_hover else ui.DIM, anchor="midright")
        if self.message:
            text(surf, self.message, 18, (W // 2, 212), self.message_color, anchor="center", bold=True)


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
            self.app.switch(MenuScene(self.app))

    def handle(self, e):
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
                self.app.switch(MenuScene(self.app))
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

    def update(self, dt):
        self.t += dt
        self.app.menu_bg.update(dt)

    def draw(self, surf):
        surf.fill(ui.BG)
        self.app.menu_bg.draw(surf)
        draw_title(surf, "CONTROLS", 74, 48)
        box = ui.panel(surf, (W // 2 - 400, 110, 800, 534))
        text(surf, "ACTION", 14, (box.x + 30, box.y + 12), ui.DIM, bold=True)
        text(surf, "KEY 1", 14, (box.x + 380, box.y + 12), ui.DIM, bold=True)
        text(surf, "KEY 2", 14, (box.x + 590, box.y + 12), ui.DIM, bold=True)
        self.hits = []
        s = self.app.settings
        y = box.y + 38
        for i, (kind, action, label) in enumerate(self.rows):
            if kind == "das":
                y += 10
                pygame.draw.line(surf, ui.PANEL_EDGE, (box.x + 20, y - 6), (box.right - 20, y - 6))
            if kind == "reset":
                y += 14
            selected = i == self.row
            if kind in ("reset", "back"):
                r = pygame.Rect(0, 0, 300, 32)
                r.center = (W // 2, y + 16)
                if selected:
                    pygame.draw.rect(surf, ui.BG, r, border_radius=8)
                    pygame.draw.rect(surf, ui.ACCENT, r, 2, border_radius=8)
                text(surf, label, 20, r.center, ui.TEXT if selected else ui.DIM, anchor="center", bold=selected)
                self.hits.append((r, i, 0))
                y += 38
                continue
            text(surf, label, 20, (box.x + 30, y + 16), ui.TEXT if selected else ui.DIM,
                 anchor="midleft", bold=selected)
            if kind == "action":
                for slot in (0, 1):
                    r = pygame.Rect(box.x + 370 + slot * 210, y, 190, 32)
                    active = selected and self.col == slot
                    capturing = self.capture == (action, slot)
                    pygame.draw.rect(surf, ui.WELL, r, border_radius=6)
                    pygame.draw.rect(surf, ui.ACCENT if active or capturing else ui.PANEL_EDGE, r,
                                     2 if active or capturing else 1, border_radius=6)
                    if capturing:
                        label_txt = "press a key..." if int(self.t * 3) % 2 == 0 else ""
                        color = ui.ACCENT
                    else:
                        k = s["controls"][action][slot]
                        label_txt, color = key_label(k), (ui.TEXT if k is not None else ui.DIM)
                    text(surf, label_txt, 18, r.center, color, anchor="center", bold=True)
                    self.hits.append((r, i, slot))
            else:
                v = s[kind]
                val = f"{v} ms" + (" (instant)" if kind == "arr" and v == 0 else "")
                r = pygame.Rect(box.x + 370, y, 400, 32)
                pygame.draw.rect(surf, ui.WELL, r, border_radius=6)
                pygame.draw.rect(surf, ui.ACCENT if selected else ui.PANEL_EDGE, r, 2 if selected else 1,
                                 border_radius=6)
                text(surf, "<", 20, (r.x + 20, r.centery), ui.ACCENT, anchor="center", bold=True)
                text(surf, ">", 20, (r.right - 20, r.centery), ui.ACCENT, anchor="center", bold=True)
                text(surf, val, 18, r.center, ui.TEXT, anchor="center", bold=True)
                self.hits.append((r, i, 0))
            y += 38
        text(surf, self.msg, 17, (W // 2, box.bottom + 20), self.msg_color, anchor="center", bold=True)
        text(surf, "Arrows: navigate   Enter / click: change   Delete / right-click: clear   Esc: back    "
                   "(Esc = pause, F11 = fullscreen, M = mute unless bound)",
             14, (W // 2, H - 22), ui.DIM, anchor="center")


class WhatsNewScene(Scene):
    """Update log. Shown automatically after an update, or from the version link in the menu."""

    def __init__(self, app, since=None, updated=False):
        super().__init__(app)
        entries = changelog.load()
        shown = changelog.entries_between(entries, since, __version__) if updated else \
            changelog.entries_between(entries, None, __version__)
        self.entries = shown or entries
        self.updated = updated
        self.scroll = 0.0
        self.content_h = 0
        self.view_h = 1
        self.button = pygame.Rect(0, 0, 240, 46)
        self.button.center = (W // 2, H - 62)
        self.hover = False

    def close(self):
        self.app.snd.play("confirm")
        self.app.switch(MenuScene(self.app))

    def scroll_by(self, d):
        self.scroll = max(0.0, min(self.scroll + d, max(0, self.content_h - self.view_h)))

    def handle(self, e):
        if e.type == pygame.KEYDOWN:
            if e.key in ENTER_KEYS or e.key in (pygame.K_ESCAPE, pygame.K_SPACE):
                self.close()
            elif e.key == pygame.K_DOWN:
                self.scroll_by(40)
            elif e.key == pygame.K_UP:
                self.scroll_by(-40)
            elif e.key == pygame.K_PAGEDOWN:
                self.scroll_by(self.view_h - 40)
            elif e.key == pygame.K_PAGEUP:
                self.scroll_by(-(self.view_h - 40))
        elif e.type == pygame.MOUSEWHEEL:
            self.scroll_by(-e.y * 48)
        elif e.type == pygame.MOUSEMOTION:
            self.hover = self.button.collidepoint(e.pos)
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and self.button.collidepoint(e.pos):
            self.close()

    def update(self, dt):
        self.app.menu_bg.update(dt)

    def draw(self, surf):
        surf.fill(ui.BG)
        self.app.menu_bg.draw(surf)
        draw_title(surf, "WHAT'S NEW", 76, 48)
        if self.updated:
            text(surf, f"Blockfall has been updated to v{__version__}", 20, (W // 2, 122), ui.GREEN,
                 anchor="center", bold=True)
        else:
            text(surf, f"Update log  -  you have v{__version__}", 18, (W // 2, 122), ui.DIM, anchor="center")

        box = ui.panel(surf, (W // 2 - 400, 146, 800, 460))
        inner = box.inflate(-56, -36)
        self.view_h = inner.height
        surf.set_clip(inner)
        y = inner.y - int(self.scroll)
        if not self.entries:
            text(surf, "No update notes were found.", 20, (inner.centerx, inner.y + 40), ui.DIM, anchor="center")
            text(surf, f"See github.com/{updater.GITHUB_REPO}/releases", 18, (inner.centerx, inner.y + 76),
                 ui.DIM, anchor="center")
        for i, (version, date, lines) in enumerate(self.entries):
            head = text(surf, f"Version {version}", 26, (inner.x, y), ui.ACCENT, bold=True)
            if version == __version__:
                text(surf, "CURRENT", 13, (head.right + 12, head.centery), ui.GREEN, anchor="midleft", bold=True)
            if date:
                text(surf, date, 16, (inner.right, y + 8), ui.DIM, anchor="topright")
            y += 44
            for line in lines:
                stripped = line.strip()
                bullet = stripped[:2] in ("- ", "* ")
                content = (stripped[2:] if bullet else stripped).replace("**", "").replace("`", "")
                indent = 22 if bullet else 0
                for j, part in enumerate(ui.wrap(content, 18, inner.width - indent)):
                    if bullet and j == 0:
                        pygame.draw.circle(surf, ui.ACCENT, (inner.x + 7, y + 13), 3)
                    text(surf, part, 18, (inner.x + indent, y), ui.TEXT)
                    y += 27
                y += 4
            y += 22
        self.content_h = y + int(self.scroll) - inner.y
        surf.set_clip(None)

        if self.content_h > self.view_h:
            track = pygame.Rect(box.right - 14, inner.y, 5, inner.height)
            pygame.draw.rect(surf, ui.WELL, track, border_radius=3)
            th = max(30, int(track.height * self.view_h / self.content_h))
            ty = track.y + int((track.height - th) * self.scroll / max(1, self.content_h - self.view_h))
            pygame.draw.rect(surf, ui.PANEL_EDGE, (track.x, ty, track.width, th), border_radius=3)

        pygame.draw.rect(surf, ui.PANEL, self.button, border_radius=10)
        pygame.draw.rect(surf, ui.ACCENT, self.button, 2, border_radius=10)
        text(surf, "Continue", 22, self.button.center, ui.TEXT if self.hover else ui.ACCENT,
             anchor="center", bold=True)
        text(surf, "Enter: continue    Up / Down or mouse wheel: scroll", 14, (W // 2, H - 20), ui.DIM,
             anchor="center")


def draw_local_player(surf, g, bx, by, cell, flashes, popups, hold_x, side_w, next_x, next_w):
    ui.draw_hold(surf, hold_x, by, side_w, g.hold, 22, g.hold_used)
    p = g.current
    ui.draw_board(surf, bx, by, cell, g.board,
                  p.cells() if p else (), p.kind if p else None,
                  g.ghost_cells(), flashes.list())
    qh = ui.draw_queue(surf, next_x, by, next_w, g.queue, 22)
    if not g.over:
        popups.draw(surf, bx + G.COLS * cell // 2, by + 230)
    return qh


class SingleScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.new_game()

    def new_game(self):
        self.g = G.Game(start_level=self.app.settings["start_level"])
        self.ctrl = self.app.make_controller()
        self.popups = ui.Popups()
        self.flashes = ui.Flashes()
        self.paused = False
        self.finished = False
        self.new_best = False

    def handle(self, e):
        app = self.app
        if e.type == pygame.WINDOWFOCUSLOST and not self.g.over:
            self.paused = True
            self.ctrl.reset()
        elif e.type == pygame.KEYDOWN:
            if self.g.over:
                if e.key in ENTER_KEYS or (e.key == pygame.K_r and e.key not in app.keymap):
                    self.new_game()
                elif e.key == pygame.K_ESCAPE:
                    app.switch(MenuScene(app))
            elif self.paused:
                if e.key in (pygame.K_ESCAPE, pygame.K_p) or e.key in ENTER_KEYS:
                    self.paused = False
                elif e.key == pygame.K_r:
                    self.new_game()
                elif e.key == pygame.K_q:
                    app.switch(MenuScene(app))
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
        if not self.paused and not g.over:
            self.ctrl.update(dt, g)
        play_game_events(g, self.app.snd, self.popups, self.flashes)
        self.popups.update(dt)
        self.flashes.update(dt)
        if g.over and not self.finished:
            self.finished = True
            self.app.snd.play("gameover")
            if g.score > self.app.settings["best"]:
                self.app.settings["best"] = g.score
                self.new_best = True
                self.app.save()

    def draw(self, surf):
        surf.fill(ui.BG)
        g = self.g
        cell = 30
        bx, by = (W - G.COLS * cell) // 2, 90
        hold_x, side_w = bx - 20 - 160, 160
        next_x = bx + G.COLS * cell + 20
        qh = draw_local_player(surf, g, bx, by, cell, self.flashes, self.popups, hold_x, side_w, next_x, side_w)

        sy = by + 22 * 2 + 50 + 16
        pps = g.pieces_placed / g.elapsed if g.elapsed > 1 else 0.0
        rows = [("SCORE", f"{g.score:,}"), ("LEVEL", g.level), ("LINES", g.lines),
                ("TIME", ui.fmt_time(g.elapsed)), ("PIECES / SEC", f"{pps:.2f}")]
        ui.panel(surf, (hold_x, sy, side_w, len(rows) * 52 + 14))
        ui.stat_lines(surf, hold_x + 16, sy + 4, rows)

        best_y = by + qh + 16
        ui.panel(surf, (next_x, best_y, side_w, 64))
        ui.stat_lines(surf, next_x + 16, best_y + 4, [("BEST", f"{max(self.app.settings['best'], g.score):,}")])
        text(surf, "Esc: pause", 15, (next_x + side_w // 2, best_y + 84), ui.DIM, anchor="center")

        if self.paused:
            draw_center_box(surf, [("PAUSED", 56, ui.ACCENT),
                                   ("Esc / P  resume      R  restart      Q  quit to menu", 20, ui.TEXT)])
        elif g.over:
            lines = [("GAME OVER", 60, ui.RED), (f"Score  {g.score:,}", 30, ui.TEXT),
                     (f"Lines {g.lines}    Level {g.level}    Time {ui.fmt_time(g.elapsed)}", 20, ui.DIM)]
            if self.new_best:
                lines.append(("NEW BEST SCORE!", 28, ui.ACCENT))
            lines.append(("Enter  play again        Esc  menu", 20, ui.TEXT))
            draw_center_box(surf, lines)


class HostScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.host = None
        self.error = None
        self.cand = None
        self.cand_t = 0.0
        self.done = False
        self.t = 0.0
        try:
            self.host = net.Host(app.settings["name"])
        except OSError as e:
            self.error = f"Could not open port {net.TCP_PORT}: {e.strerror or e}"
        self.ips = net.local_ips()

    def handle(self, e):
        if e.type == pygame.KEYDOWN and (e.key == pygame.K_ESCAPE or (self.error and e.key in ENTER_KEYS)):
            self.app.switch(MenuScene(self.app))

    def update(self, dt):
        self.t += dt
        self.app.menu_bg.update(dt)
        if not self.host:
            return
        if self.cand is None:
            self.cand = self.host.take_connection()
            self.cand_t = 0.0
            return
        extra = self.host.take_connection()
        if extra:
            extra.send({"t": "busy"})
            extra.close()
        self.cand_t += dt
        msgs = self.cand.poll()
        for i, m in enumerate(msgs):
            t = m.get("t")
            if t == "hello":
                if m.get("v") != net.PROTOCOL_VERSION:
                    self.cand.send({"t": "error", "msg": "Game version mismatch"})
                    self.cand.close()
                    self.cand = None
                    return
                self.cand.send({"t": "welcome", "v": net.PROTOCOL_VERSION, "name": self.app.settings["name"]})
                self.done = True
                self.host.close()
                self.app.snd.play("confirm")
                self.app.switch(BattleScene(self.app, self.cand, True, str(m.get("name", "?"))[:16], msgs[i + 1:]))
                return
            if t == "_closed":
                self.cand = None
                return
        if self.cand_t > 5:
            self.cand.close()
            self.cand = None

    def leave(self):
        if not self.done:
            if self.host:
                self.host.close()
            if self.cand:
                self.cand.close()

    def draw(self, surf):
        surf.fill(ui.BG)
        self.app.menu_bg.draw(surf)
        draw_title(surf, "HOST LAN BATTLE", 100, 52)
        box = ui.panel(surf, (W // 2 - 340, 170, 680, 380))
        if self.error:
            text(surf, self.error, 22, (W // 2, box.y + 120), ui.RED, anchor="center", bold=True)
            text(surf, "Is another Blockfall host already running on this computer?", 18,
                 (W // 2, box.y + 170), ui.DIM, anchor="center")
        else:
            dots = "." * (int(self.t * 2) % 4)
            text(surf, f"Waiting for an opponent{dots}", 30, (W // 2, box.y + 60), ui.TEXT, anchor="center", bold=True)
            text(surf, f"Hosting as  {self.app.settings['name']}", 20, (W // 2, box.y + 110), ui.ACCENT, anchor="center")
            text(surf, "Your opponent can pick this game from  Join LAN Battle,", 18,
                 (W // 2, box.y + 165), ui.DIM, anchor="center")
            text(surf, "or type one of these addresses:", 18, (W // 2, box.y + 190), ui.DIM, anchor="center")
            y = box.y + 235
            for ip in self.ips[:4]:
                text(surf, ip, 30, (W // 2, y), ui.TEXT, anchor="center", bold=True)
                y += 40
        text(surf, "Esc: back to menu", 16, (W // 2, H - 30), ui.DIM, anchor="center")
        text(surf, "If Windows Firewall asks, allow access on private networks.", 15,
             (W // 2, H - 56), ui.DIM, anchor="center")


class JoinScene(Scene):
    text_entry = True

    def __init__(self, app):
        super().__init__(app)
        self.browser = None
        try:
            self.browser = net.Browser()
        except OSError:
            pass
        self.hosts = []
        self.sel = 0
        self.ip = ""
        self.joiner = None
        self.conn = None
        self.wait_t = 0.0
        self.done = False
        self.t = 0.0
        self.rects = []
        self.status = "" if self.browser else "Automatic discovery unavailable - type the host's IP address."
        self.status_color = ui.DIM

    def set_status(self, s, color=ui.DIM):
        self.status, self.status_color = s, color

    def connect(self):
        if self.joiner or self.conn:
            return
        if self.ip.strip():
            target = self.ip.strip()
            host, _, port = target.partition(":")
            try:
                port = int(port) if port else net.TCP_PORT
            except ValueError:
                self.set_status("Port must be a number", ui.RED)
                return
            self.app.settings["last_ip"] = target
            self.app.save()
        elif self.hosts:
            h = self.hosts[self.sel]
            host, port = h["ip"], h["port"]
        else:
            self.set_status("No games found yet. Type the host's IP address and press Enter.", ui.RED)
            return
        self.joiner = net.Joiner(host, port)
        self.set_status(f"Connecting to {host}:{port} ...", ui.TEXT)
        self.app.snd.play("confirm")

    def cancel(self):
        if self.joiner:
            self.joiner.cancel()
            self.joiner = None
        if self.conn:
            self.conn.close()
            self.conn = None
        self.set_status("Cancelled")

    def handle(self, e):
        if e.type == pygame.TEXTINPUT:
            for ch in e.text:
                if (ch.isalnum() or ch in ".-:") and len(self.ip) < 40:
                    self.ip += ch
        elif e.type == pygame.KEYDOWN:
            if e.key == pygame.K_ESCAPE:
                if self.joiner or self.conn:
                    self.cancel()
                else:
                    self.app.switch(MenuScene(self.app))
            elif e.key == pygame.K_BACKSPACE:
                self.ip = self.ip[:-1]
            elif e.key == pygame.K_UP and self.hosts:
                self.sel = (self.sel - 1) % len(self.hosts)
                self.ip = ""
            elif e.key == pygame.K_DOWN and self.hosts:
                self.sel = (self.sel + 1) % len(self.hosts)
                self.ip = ""
            elif e.key == pygame.K_TAB and self.app.settings.get("last_ip"):
                self.ip = self.app.settings["last_ip"]
            elif e.key in ENTER_KEYS:
                self.connect()
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            for i, r in enumerate(self.rects):
                if r.collidepoint(e.pos):
                    self.sel = i
                    self.ip = ""
                    self.connect()

    def update(self, dt):
        self.t += dt
        self.app.menu_bg.update(dt)
        if self.browser:
            self.hosts = self.browser.list()
            if self.hosts:
                self.sel = min(self.sel, len(self.hosts) - 1)
        if self.joiner and self.joiner.done:
            if self.joiner.conn:
                self.conn = self.joiner.conn
                self.conn.send({"t": "hello", "v": net.PROTOCOL_VERSION, "name": self.app.settings["name"]})
                self.wait_t = 0.0
            else:
                self.set_status(f"Could not connect: {self.joiner.error}", ui.RED)
            self.joiner = None
        if self.conn:
            self.wait_t += dt
            msgs = self.conn.poll()
            for i, m in enumerate(msgs):
                t = m.get("t")
                if t == "welcome":
                    self.done = True
                    if self.browser:
                        self.browser.close()
                    self.app.switch(BattleScene(self.app, self.conn, False, str(m.get("name", "?"))[:16], msgs[i + 1:]))
                    return
                if t in ("busy", "error", "_closed"):
                    reason = {"busy": "That game already has two players.",
                              "error": str(m.get("msg", "Refused by host."))}.get(t, "Connection closed by host.")
                    self.set_status(reason, ui.RED)
                    self.conn.close()
                    self.conn = None
                    return
            if self.wait_t > 5:
                self.set_status("Host did not answer.", ui.RED)
                self.conn.close()
                self.conn = None

    def leave(self):
        if self.browser:
            self.browser.close()
        if not self.done:
            if self.joiner:
                self.joiner.cancel()
            if self.conn:
                self.conn.close()

    def draw(self, surf):
        surf.fill(ui.BG)
        self.app.menu_bg.draw(surf)
        draw_title(surf, "JOIN LAN BATTLE", 90, 52)
        box = ui.panel(surf, (W // 2 - 340, 150, 680, 330), "GAMES ON YOUR NETWORK")
        self.rects = []
        if not self.hosts:
            dots = "." * (int(self.t * 2) % 4)
            text(surf, f"Searching{dots}", 26, (W // 2, box.y + 130), ui.DIM, anchor="center", bold=True)
            text(surf, "Ask your friend to choose  Host LAN Battle.", 18, (W // 2, box.y + 175), ui.DIM, anchor="center")
        y = box.y + 40
        for i, h in enumerate(self.hosts[:6]):
            r = pygame.Rect(box.x + 16, y, box.width - 32, 42)
            selected = i == self.sel and not self.ip
            if selected:
                pygame.draw.rect(surf, ui.BG, r, border_radius=8)
                pygame.draw.rect(surf, ui.ACCENT, r, 2, border_radius=8)
            text(surf, h["name"], 22, (r.x + 16, r.centery), ui.TEXT, anchor="midleft", bold=True)
            status = "in a game" if h["busy"] else ("different version" if h["v"] != net.PROTOCOL_VERSION else "open")
            text(surf, f"{h['ip']}   {status}", 18, (r.right - 16, r.centery),
                 ui.DIM if h["busy"] else ui.GREEN, anchor="midright")
            self.rects.append(r)
            y += 48

        iy = box.bottom + 30
        text(surf, "Or type the host's IP address:", 18, (W // 2 - 340, iy), ui.DIM)
        field = pygame.Rect(W // 2 - 340, iy + 28, 680, 48)
        pygame.draw.rect(surf, ui.WELL, field, border_radius=8)
        pygame.draw.rect(surf, ui.ACCENT if self.ip else ui.PANEL_EDGE, field, 2, border_radius=8)
        cursor = "_" if int(self.t * 2) % 2 == 0 else " "
        shown = self.ip + cursor
        if not self.ip and self.app.settings.get("last_ip"):
            text(surf, f"(Tab: {self.app.settings['last_ip']})", 18, (field.right - 16, field.centery),
                 ui.DIM, anchor="midright")
        text(surf, shown, 24, (field.x + 16, field.centery), ui.TEXT, anchor="midleft", bold=True)
        if self.status:
            text(surf, self.status, 18, (W // 2, field.bottom + 30), self.status_color, anchor="center", bold=True)
        text(surf, "Up/Down select   Enter join   Esc back", 16, (W // 2, H - 30), ui.DIM, anchor="center")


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
        self.popups = ui.Popups()
        self.flashes = ui.Flashes()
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
        self.popups = ui.Popups()
        self.flashes = ui.Flashes()
        self.state = "countdown"
        self.countdown = 3.0
        self.result = None
        self.ready_self = self.ready_opp = False
        self.sent_dead = False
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
                    self.app.switch(MenuScene(self.app))
                else:
                    self.esc_t = 2.0
                return
            if self.disconnected:
                if e.key in ENTER_KEYS:
                    self.app.switch(MenuScene(self.app))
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

        self.popups.update(dt)
        self.flashes.update(dt)
        g = self.g
        if self.state == "countdown":
            before = math.ceil(self.countdown)
            self.countdown -= dt
            if self.countdown <= 0:
                self.state = "playing"
                self.app.snd.play("go")
            elif math.ceil(self.countdown) != before:
                self.app.snd.play("beep")
        elif self.state == "playing":
            if not g.over:
                self.ctrl.update(dt, g)
            for a in g.outgoing:
                self.conn.send({"t": "attack", "n": a})
            g.outgoing.clear()
            play_game_events(g, self.app.snd, self.popups, self.flashes)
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

    def draw(self, surf):
        surf.fill(ui.BG)
        cell, bx, by = 30, 230, 90
        hold_x, side_w = 50, 160
        next_x, next_w = bx + G.COLS * cell + 20, 140
        g = self.g
        bw, bh = G.COLS * cell, G.VISIBLE_ROWS * cell

        # ---- you
        if g:
            ui.draw_garbage_meter(surf, bx - 16, by, cell, g.pending_total)
            draw_local_player(surf, g, bx, by, cell, self.flashes, self.popups, hold_x, side_w, next_x, next_w)
            el = max(g.elapsed, 1.0)
            rows = [("SCORE", f"{g.score:,}"), ("LINES", g.lines), ("ATTACK", g.attack_sent),
                    ("ATTACK / MIN", f"{g.attack_sent * 60 / el:.1f}"),
                    ("PIECES / SEC", f"{g.pieces_placed / el:.2f}"), ("TIME", ui.fmt_time(g.elapsed))]
        else:
            ui.draw_board(surf, bx, by, cell, G.RemoteState().board)
            rows = []
        text(surf, self.app.settings["name"], 24, (hold_x, 62), ui.ACCENT, anchor="midleft", bold=True)
        sy = by + 22 * 2 + 50 + 16
        if rows:
            ui.panel(surf, (hold_x, sy, side_w, len(rows) * 52 + 14))
            ui.stat_lines(surf, hold_x + 16, sy + 4, rows)

        # ---- opponent
        r = self.remote
        oc, ox, oy = 24, 880, 150
        text(surf, self.opp_name, 24, (ox, oy - 2 * oc - 24), ui.TEXT, anchor="midleft", bold=True)
        ui.draw_garbage_meter(surf, ox - 16, oy, oc, r.garbage)
        ui.draw_board(surf, ox, oy, oc, r.board, r.piece_cells(), r.piece[0] if r.piece else None, dim=r.over)
        ui.draw_queue(surf, ox + G.COLS * oc + 12, oy, 62, r.queue, 13, count=3)
        el = max(r.elapsed, 1.0)
        text(surf, f"Score {r.score:,}    Lines {r.lines}    APM {r.attack * 60 / el:.1f}", 17,
             (ox, oy + G.VISIBLE_ROWS * oc + 14), ui.DIM)
        if r.over:
            text(surf, "KO", 64, (ox + G.COLS * oc // 2, oy + G.VISIBLE_ROWS * oc // 2), ui.RED,
                 anchor="center", bold=True)

        # ---- score tally
        cx = (next_x + next_w + ox - 16) // 2
        text(surf, "VS", 22, (cx, 250), ui.DIM, anchor="center", bold=True)
        text(surf, f"{self.wins} : {self.losses}", 48, (cx, 300), ui.ACCENT, anchor="center", bold=True)
        text(surf, "wins", 15, (cx, 340), ui.DIM, anchor="center")

        board_rect = (bx, by, bw, bh)
        if self.state == "waiting":
            draw_center_box(surf, [("Waiting for host...", 26, ui.TEXT)], board_rect)
        elif self.state == "countdown":
            n = math.ceil(self.countdown)
            draw_center_box(surf, [(str(n), 110, ui.ACCENT), ("GET READY", 24, ui.TEXT)], board_rect)
        elif self.state == "playing" and g and g.over:
            draw_center_box(surf, [("TOPPED OUT", 34, ui.RED)], board_rect)

        if self.state == "result" and not self.disconnected:
            won = self.result == "win"
            you = "READY" if self.ready_self else "Press Enter for a rematch"
            opp = "READY" if self.ready_opp else "thinking..."
            draw_center_box(surf, [
                ("YOU WIN!" if won else "YOU LOSE", 72, ui.GREEN if won else ui.RED),
                (f"{self.wins} : {self.losses}", 36, ui.ACCENT),
                (f"You: {you}", 22, ui.TEXT),
                (f"{self.opp_name}: {opp}", 22, ui.DIM),
                ("Esc twice to leave", 18, ui.DIM),
            ])
        if self.disconnected:
            draw_center_box(surf, [("OPPONENT DISCONNECTED", 44, ui.RED),
                                   (f"Final tally  {self.wins} : {self.losses}", 26, ui.TEXT),
                                   ("Enter / Esc  back to menu", 20, ui.DIM)])
        if self.esc_t > 0 and not self.disconnected:
            text(surf, "Press Esc again to leave the battle", 20, (W // 2, H - 18), ui.ACCENT,
                 anchor="center", bold=True)


# ---------------------------------------------------------------- app

class TitleBar:
    """Custom title bar for the borderless window: drag to move, double-click for fullscreen."""
    BTN_W = 46

    def __init__(self, app):
        self.app = app
        self.window = None
        try:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                self.window = pygame.Window.from_display_module()
        except Exception:
            self.window = None
        self.drag_offset = None
        self.pressed = None
        self.hover = None
        self.last_click = 0.0
        self.icon = ui.draw_logo(20)

    def buttons(self):
        x = W - self.BTN_W * 3
        return [(name, pygame.Rect(x + i * self.BTN_W, 0, self.BTN_W, TITLE_H))
                for i, name in enumerate(("min", "full", "close"))]

    def button_at(self, pos):
        for name, r in self.buttons():
            if r.collidepoint(pos):
                return name
        return None

    def press(self, name):
        if name == "min":
            pygame.display.iconify()
        elif name == "full":
            self.app.toggle_fullscreen()
        elif name == "close":
            self.app.quit()

    def handle(self, e):
        """Returns True when the event belonged to the title bar."""
        if e.type == pygame.MOUSEMOTION:
            self.hover = self.button_at(e.pos) if e.pos[1] < TITLE_H else None
            return self.drag_offset is not None
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and e.pos[1] < TITLE_H:
            btn = self.button_at(e.pos)
            if btn:
                self.pressed = btn
                return True
            now = pygame.time.get_ticks()
            if now - self.last_click < 350:
                self.last_click = 0
                self.app.toggle_fullscreen()
                return True
            self.last_click = now
            if self.window and not pygame.display.is_fullscreen():
                mx, my = pygame.mouse.get_pos(desktop=True)
                wx, wy = self.window.position
                self.drag_offset = (mx - wx, my - wy)
            return True
        if e.type == pygame.MOUSEBUTTONUP and e.button == 1:
            if self.pressed:
                if self.button_at(e.pos) == self.pressed:
                    self.press(self.pressed)
                self.pressed = None
                return True
            if self.drag_offset is not None:
                self.drag_offset = None
                return True
        if e.type in (pygame.WINDOWFOCUSLOST, pygame.WINDOWLEAVE) and self.drag_offset is not None \
                and e.type == pygame.WINDOWFOCUSLOST:
            self.drag_offset = None
        return False

    def update(self):
        if self.drag_offset is None or not self.window:
            return
        mx, my = pygame.mouse.get_pos(desktop=True)
        pos = (mx - self.drag_offset[0], my - self.drag_offset[1])
        if pos != tuple(self.window.position):
            self.window.position = pos

    def draw(self, surf):
        bar = pygame.Rect(0, 0, W, TITLE_H)
        pygame.draw.rect(surf, (17, 19, 33), bar)
        pygame.draw.line(surf, (34, 38, 62), (0, TITLE_H - 1), (W, TITLE_H - 1))
        surf.blit(self.icon, (10, (TITLE_H - 20) // 2))
        r = text(surf, "Blockfall", 15, (40, TITLE_H // 2), ui.TEXT, anchor="midleft", bold=True)
        text(surf, f"v{__version__}", 13, (r.right + 8, TITLE_H // 2), ui.DIM, anchor="midleft")
        if self.app.snd.muted:
            text(surf, "muted", 13, (W - self.BTN_W * 3 - 14, TITLE_H // 2), ui.RED, anchor="midright", bold=True)
        for name, r in self.buttons():
            hot = self.hover == name or self.pressed == name
            if hot:
                pygame.draw.rect(surf, (200, 52, 68) if name == "close" else (44, 48, 76), r)
            c = ui.TEXT if hot else ui.DIM
            cx, cy = r.center
            if name == "min":
                pygame.draw.line(surf, c, (cx - 6, cy), (cx + 5, cy), 2)
            elif name == "full":
                if pygame.display.is_fullscreen():
                    pygame.draw.rect(surf, c, (cx - 3, cy - 6, 9, 9), 1)
                    pygame.draw.rect(surf, (17, 19, 33) if not hot else (44, 48, 76), (cx - 6, cy - 3, 9, 9))
                    pygame.draw.rect(surf, c, (cx - 6, cy - 3, 9, 9), 1)
                else:
                    pygame.draw.rect(surf, c, (cx - 6, cy - 6, 12, 12), 1)
            else:
                pygame.draw.line(surf, c, (cx - 5, cy - 5), (cx + 5, cy + 5), 2)
                pygame.draw.line(surf, c, (cx - 5, cy + 5), (cx + 5, cy - 5), 2)
        # thin frame so the borderless window stays visible on dark desktops
        pygame.draw.rect(surf, (40, 44, 72), surf.get_rect(), 1)


def _set_windows_app_id():
    """Lets the Windows taskbar show Blockfall's own icon instead of Python's."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Blockfall.Game")
        except Exception:
            pass


class App:
    def __init__(self):
        _set_windows_app_id()
        pygame.mixer.pre_init(22050, -16, 1, 512)
        pygame.init()
        pygame.display.set_caption("Blockfall")
        pygame.display.set_icon(ui.draw_logo(64))
        self.screen = pygame.display.set_mode((W, H), pygame.SCALED | pygame.NOFRAME)
        pygame.key.start_text_input()
        self.clock = pygame.time.Clock()
        settings_existed = SETTINGS_PATH.exists()
        self.settings = load_settings()
        self.keymap = {}
        self.rebuild_keymap()
        self.snd = Sound(muted=self.settings["muted"])
        self.menu_bg = FallingBackground()
        self.titlebar = TitleBar(self)
        self.updater = updater.Updater()
        self.update_launched = False
        if self.settings["auto_update"]:
            self.updater.check()
        self.scene = self.first_scene(settings_existed)

    def first_scene(self, settings_existed):
        """After an update, open the update log for everything since the version that ran last."""
        last = self.settings.get("last_run_version")
        if last is None and settings_existed:
            last = "1.0.0"          # 1.0.0 did not record its version yet
        self.settings["last_run_version"] = __version__
        self.save()
        if last and updater.is_newer(__version__, last):
            return WhatsNewScene(self, since=last, updated=True)
        return MenuScene(self)

    def rebuild_keymap(self):
        self.keymap = {}
        for action, keys in self.settings["controls"].items():
            for k in keys:
                if k is not None:
                    self.keymap[k] = action

    def settings_changed(self):
        self.rebuild_keymap()
        self.save()

    def make_controller(self):
        return Controller(self.settings["das"], self.settings["arr"])

    def save(self):
        save_settings(self.settings)

    def toggle_fullscreen(self):
        pygame.display.toggle_fullscreen()

    def switch(self, scene):
        self.scene.leave()
        self.scene = scene

    def install_update_and_restart(self):
        if self.updater.launch_installer(relaunch=True):
            self.update_launched = True
            self.quit()

    def quit(self):
        self.scene.leave()
        self.save()
        # An update that finished downloading is installed quietly as the game closes.
        if not self.update_launched and self.updater.state == "ready" and updater.can_self_install():
            self.update_launched = self.updater.launch_installer(relaunch=False)
        pygame.quit()
        sys.exit(0)

    def run(self):
        while True:
            dt = min(self.clock.tick(120) / 1000.0, 0.1)
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    self.quit()
                if self.titlebar.handle(e):
                    continue
                if e.type == pygame.KEYDOWN:
                    if e.key == pygame.K_F11:
                        self.toggle_fullscreen()
                        continue
                    if e.key == pygame.K_m and not self.scene.text_entry and e.key not in self.keymap:
                        self.snd.muted = not self.snd.muted
                        self.settings["muted"] = self.snd.muted
                        self.save()
                        continue
                self.scene.handle(e)
            self.titlebar.update()
            u = self.updater
            if u.state == "available" and self.settings["auto_update"] and updater.can_self_install() \
                    and u.asset_url and u.attempts == 0:
                u.download()   # fetch new versions in the background
            self.scene.update(dt)
            self.scene.draw(self.screen)
            self.titlebar.draw(self.screen)
            pygame.display.flip()


if __name__ == "__main__":
    App().run()

"""Blockfall: a falling-block puzzle game with single-player and LAN battle modes."""
import sys
import time

import pygame

import fx
import settings
import ui
import updater
from screens.common import Controller
from settings import load_settings, save_settings
from sound import Sound
from ui import H, TITLE_H, W, text
from version import __version__

FADE_TIME = 0.22
FPS_CAP = 240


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
        self.icon = ui.draw_logo(18)
        self.strip = ui.vertical_gradient((W, TITLE_H), (8, 3, 20, 240), (12, 4, 28, 200))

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
        surf.blit(self.strip, (0, 0))
        pygame.draw.line(surf, (110, 40, 150), (0, TITLE_H - 1), (W, TITLE_H - 1))
        surf.blit(self.icon, (12, (TITLE_H - 18) // 2))
        r = text(surf, "BLOCKFALL", 12, (38, TITLE_H // 2), ui.TEXT_2, "midleft", "display", tracking=2)
        text(surf, __version__, 11, (r.right + 8, TITLE_H // 2 + 1), ui.TEXT_3, "midleft", "medium")
        if self.app.snd.muted:
            ui.badge(surf, "muted", (W - self.BTN_W * 3 - 12, TITLE_H // 2), ui.BAD, "midright", 9)
        for name, r in self.buttons():
            hot = self.hover == name or self.pressed == name
            if hot:
                hr = r.inflate(-8, -8)
                ui.pill(surf, hr, ui.BAD if name == "close" else (255, 255, 255),
                        200 if name == "close" else 22, 0, radius=7)
            c = ui.TEXT if hot else ui.TEXT_3
            cx, cy = r.center
            if name == "min":
                pygame.draw.line(surf, c, (cx - 5, cy), (cx + 5, cy), 1)
            elif name == "full":
                if pygame.display.is_fullscreen():
                    pygame.draw.rect(surf, c, (cx - 2, cy - 5, 8, 8), 1, border_radius=2)
                    pygame.draw.rect(surf, c, (cx - 5, cy - 2, 8, 8), 1, border_radius=2)
                else:
                    pygame.draw.rect(surf, c, (cx - 5, cy - 5, 10, 10), 1, border_radius=2)
            else:
                pygame.draw.aaline(surf, c, (cx - 5, cy - 5), (cx + 5, cy + 5))
                pygame.draw.aaline(surf, c, (cx - 5, cy + 5), (cx + 5, cy - 5))
        # hairline frame so the borderless window stays visible on dark desktops
        pygame.draw.rect(surf, (90, 34, 130), surf.get_rect(), 1)


def _set_windows_app_id():
    """Lets the Windows taskbar show Blockfall's own icon instead of Python's."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Blockfall.Game")
        except Exception:
            pass


def scene_class(name):
    from screens import battle, controls, lobby, menu, single, whatsnew
    return {
        "menu": menu.MenuScene, "single": single.SingleScene, "host": lobby.HostScene,
        "join": lobby.JoinScene, "battle": battle.BattleScene, "controls": controls.ControlsScene,
        "whatsnew": whatsnew.WhatsNewScene,
    }[name]


class App:
    def __init__(self):
        _set_windows_app_id()
        pygame.mixer.pre_init(22050, -16, 1, 512)
        pygame.init()
        pygame.display.set_caption("Blockfall")
        pygame.display.set_icon(ui.draw_logo(64))
        try:
            # vsync paces frames to the monitor, so movement is even and never tears
            self.screen = pygame.display.set_mode((W, H), pygame.SCALED | pygame.NOFRAME, vsync=1)
        except pygame.error:
            self.screen = pygame.display.set_mode((W, H), pygame.SCALED | pygame.NOFRAME)
        pygame.key.start_text_input()
        self.clock = pygame.time.Clock()
        settings_existed = settings.SETTINGS_PATH.exists()
        self.settings = load_settings()
        self.keymap = {}
        self.rebuild_keymap()
        self.snd = Sound(muted=self.settings["muted"])
        self.background = ui.make_background("menu")
        self.ambient = fx.Ambient()
        self.logo48 = ui.draw_logo(48)
        self.titlebar = TitleBar(self)
        self.updater = updater.Updater()
        self.update_launched = False
        self.fade = 0.0
        self.fade_from = None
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
            return scene_class("whatsnew")(self, since=last, updated=True)
        return scene_class("menu")(self)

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

    def go(self, name, *args, **kwargs):
        self.switch(scene_class(name)(self, *args, **kwargs))

    def switch(self, scene):
        self.scene.leave()
        self.fade_from = self.screen.copy()
        self.fade = 1.0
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

    def frame(self, dt):
        """Updates and draws one frame (also used by tests)."""
        self.titlebar.update()
        u = self.updater
        if u.state == "available" and self.settings["auto_update"] and updater.can_self_install() \
                and u.asset_url and u.attempts == 0:
            u.download()   # fetch new versions in the background
        self.ambient.update(dt)
        self.scene.update(dt)
        self.scene.draw(self.screen)
        if self.fade > 0 and self.fade_from is not None:
            self.fade_from.set_alpha(int(255 * ui.ease_out(self.fade)))
            self.screen.blit(self.fade_from, (0, 0))
            self.fade -= dt / FADE_TIME
        self.titlebar.draw(self.screen)

    def run(self):
        last = time.perf_counter()
        while True:
            self.clock.tick(FPS_CAP)   # only a safety cap: vsync normally sets the pace
            now = time.perf_counter()
            dt = min(now - last, 0.1)
            last = now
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
            self.frame(dt)
            pygame.display.flip()


if __name__ == "__main__":
    App().run()

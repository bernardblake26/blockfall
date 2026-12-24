"""LAN lobby screens: hosting a game and joining one."""
import math

import pygame

import net
import ui
from screens.common import BackButton, Scene, page_header
from settings import ENTER_KEYS
from ui import H, W, text


def radar(surf, center, t, color=ui.ACCENT, max_r=86):
    for i in range(3):
        k = ((t * 0.55) + i / 3) % 1.0
        r = int(18 + k * max_r)
        a = int(150 * (1 - k) ** 1.5)
        ring = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
        pygame.draw.circle(ring, tuple(color) + (a,), (r + 2, r + 2), r, 2)
        surf.blit(ring, (center[0] - r - 2, center[1] - r - 2))


def spinner(surf, center, t, color=ui.ACCENT):
    for i in range(3):
        a = 0.5 + 0.5 * math.sin(t * 6 - i * 0.8)
        pygame.draw.circle(surf, ui.mix(ui.TEXT_3, color, a), (center[0] + (i - 1) * 12, center[1]), 3)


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
        self.back = BackButton()

    def handle(self, e):
        if self.back.handle(e):
            self.app.go("menu")
            return
        if e.type == pygame.KEYDOWN and (e.key == pygame.K_ESCAPE or (self.error and e.key in ENTER_KEYS)):
            self.app.go("menu")

    def update(self, dt):
        self.t += dt
        self.app.ambient.update(dt)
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
                self.app.go("battle", self.cand, True, str(m.get("name", "?"))[:16], msgs[i + 1:])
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
        surf.blit(self.app.background, (0, 0))
        self.app.ambient.draw(surf)
        page_header(surf, "LAN battle", "Host a Game", "Your opponent will find this game under Join LAN Battle.")
        self.back.draw(surf)
        box = ui.card(surf, (W // 2 - 320, 160, 640, 420), 22)
        cx = box.centerx
        if self.error:
            pygame.draw.circle(surf, ui.shade(ui.BAD, 0.35), (cx, box.y + 96), 34)
            pygame.draw.circle(surf, ui.BAD, (cx, box.y + 96), 34, 2)
            text(surf, "!", 34, (cx, box.y + 96), ui.BAD, "center", "black")
            text(surf, "Couldn't start hosting", 22, (cx, box.y + 160), ui.TEXT, "midtop", "semibold")
            for i, line in enumerate(ui.wrap(self.error, 14, box.width - 120)):
                text(surf, line, 14, (cx, box.y + 198 + i * 20), ui.TEXT_2, "midtop")
            text(surf, "Is another Blockfall host already running on this computer?", 13,
                 (cx, box.y + 260), ui.TEXT_3, "midtop")
        else:
            center = (cx, box.y + 104)
            radar(surf, center, self.t)
            ui.avatar(surf, self.app.settings["name"], center, 26)
            dots = "." * (int(self.t * 2.5) % 4)
            tr = text(surf, "Waiting for an opponent", 22, (cx, box.y + 196), ui.TEXT, "midtop", "semibold")
            text(surf, dots, 22, (tr.right + 2, tr.y), ui.TEXT, weight="semibold")
            text(surf, f"Hosting as {self.app.settings['name']}", 14, (cx, box.y + 230), ui.TEXT_2, "midtop")
            pygame.draw.line(surf, (44, 50, 80), (box.x + 60, box.y + 272), (box.right - 60, box.y + 272))
            ui.label(surf, "Or connect directly to", (cx, box.y + 290), ui.TEXT_3, "midtop")
            ips = self.ips[:3]
            widths = [ui.text_size(ip, 17, "semibold")[0] + 40 for ip in ips]
            x = cx - (sum(widths) + 10 * (len(ips) - 1)) // 2
            for ip, w in zip(ips, widths):
                r = pygame.Rect(x, box.y + 318, w, 40)
                ui.pill(surf, r, ui.ACCENT, 26, 90, radius=12)
                text(surf, ip, 17, r.center, ui.TEXT, "center", "semibold")
                x += w + 10
            text(surf, f"Port {net.TCP_PORT}", 12, (cx, box.y + 372), ui.TEXT_3, "midtop")
        text(surf, "If Windows Firewall asks, allow Blockfall on private networks.", 13,
             (W // 2, box.bottom + 22), ui.TEXT_3, "midtop")
        ui.hint_bar(surf, [(["Esc"], "Back to menu")], (W // 2, H - 24))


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
        self.back = BackButton()
        self.join_btn = pygame.Rect(0, 0, 0, 0)
        self.join_hot = False
        self.hover = -1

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
        if self.back.handle(e):
            self.app.go("menu")
            return
        if e.type == pygame.MOUSEMOTION:
            self.join_hot = self.join_btn.collidepoint(e.pos)
            self.hover = next((i for i, r in enumerate(self.rects) if r.collidepoint(e.pos)), -1)
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and self.join_btn.collidepoint(e.pos):
            self.connect()
            return
        if e.type == pygame.TEXTINPUT:
            for ch in e.text:
                if (ch.isalnum() or ch in ".-:") and len(self.ip) < 40:
                    self.ip += ch
        elif e.type == pygame.KEYDOWN:
            if e.key == pygame.K_ESCAPE:
                if self.joiner or self.conn:
                    self.cancel()
                else:
                    self.app.go("menu")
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
        self.app.ambient.update(dt)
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
                    self.app.go("battle", self.conn, False, str(m.get("name", "?"))[:16], msgs[i + 1:])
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
        surf.blit(self.app.background, (0, 0))
        self.app.ambient.draw(surf)
        page_header(surf, "LAN battle", "Join a Game", "Games on your network appear here automatically.")
        self.back.draw(surf)
        box = ui.card(surf, (W // 2 - 340, 156, 680, 300), 22)
        ui.label(surf, "Games on your network", (box.x + 28, box.y + 22))
        spinner(surf, (box.right - 46, box.y + 28), self.t)
        self.rects = []
        if not self.hosts:
            center = (box.centerx, box.y + 132)
            radar(surf, center, self.t, ui.ACCENT, 60)
            pygame.draw.circle(surf, ui.shade(ui.ACCENT, 0.4), center, 14)
            pygame.draw.circle(surf, ui.ACCENT, center, 14, 2)
            text(surf, "Searching your network", 17, (box.centerx, box.y + 210), ui.TEXT, "midtop", "semibold")
            text(surf, "Ask your friend to choose Host LAN Battle.", 13, (box.centerx, box.y + 238),
                 ui.TEXT_3, "midtop")
        y = box.y + 52
        for i, h in enumerate(self.hosts[:4]):
            r = pygame.Rect(box.x + 16, y, box.width - 32, 54)
            selected = (i == self.sel and not self.ip) or i == self.hover
            if selected:
                ui.pill(surf, r, ui.ACCENT, 26, 110, radius=14)
            ui.avatar(surf, h["name"], (r.x + 32, r.centery), 17, ui.ACCENT if not h["busy"] else ui.TEXT_3)
            text(surf, h["name"], 17, (r.x + 62, r.y + 9), ui.TEXT, weight="semibold")
            text(surf, f"{h['ip']}:{h['port']}", 12, (r.x + 62, r.y + 32), ui.TEXT_3)
            if h["busy"]:
                ui.badge(surf, "in a game", (r.right - 16, r.centery), ui.WARN, "midright")
            elif h["v"] != net.PROTOCOL_VERSION:
                ui.badge(surf, "other version", (r.right - 16, r.centery), ui.BAD, "midright")
            elif selected:
                text(surf, "Join", 14, (r.right - 34, r.centery), ui.TEXT, "midright", "semibold")
                cx = r.right - 22
                pygame.draw.lines(surf, ui.TEXT, False, [(cx - 3, r.centery - 5), (cx + 2, r.centery),
                                                          (cx - 3, r.centery + 5)], 2)
            else:
                ui.badge(surf, "open", (r.right - 16, r.centery), ui.GOOD, "midright")
            self.rects.append(r)
            y += 60

        iy = box.bottom + 26
        ui.label(surf, "Or enter an address", (box.x + 4, iy))
        field = pygame.Rect(box.x, iy + 22, box.width - 160, 48)
        focused = bool(self.ip)
        ui.card(surf, field, 12, shadow=False, tone=(10, 12, 22), alpha=240, border=110 if focused else 36)
        if focused:
            g, pad = ui.glow_ring(field.size, 12, ui.ACCENT, 10, 70)
            surf.blit(g, (field.x - pad, field.y - pad), special_flags=pygame.BLEND_RGB_ADD)
        if self.ip:
            tr = text(surf, self.ip, 17, (field.x + 18, field.centery), ui.TEXT, "midleft", "semibold")
            if int(self.t * 2.4) % 2 == 0:
                pygame.draw.line(surf, ui.ACCENT, (tr.right + 3, field.centery - 10),
                                 (tr.right + 3, field.centery + 10), 2)
        else:
            text(surf, "e.g. 192.168.1.20", 16, (field.x + 18, field.centery), ui.TEXT_3, "midleft")
            last = self.app.settings.get("last_ip")
            if last:
                tr = text(surf, last, 12, (field.right - 16, field.centery), ui.TEXT_3, "midright")
                ui.keycap(surf, "Tab", (tr.x - 8, field.centery), "midright")
        busy = bool(self.joiner or self.conn)
        self.join_btn = pygame.Rect(field.right + 12, field.y, 148, 48)
        ui.button(surf, self.join_btn, "Connecting" if busy else "Join", hot=self.join_hot, primary=True)
        if self.status:
            sy = field.bottom + 22
            color = self.status_color
            tw = ui.text_size(self.status, 13, "medium")[0]
            pr = pygame.Rect(0, 0, tw + (52 if busy else 28), 28)
            pr.midtop = (W // 2, sy)
            ui.pill(surf, pr, color if color != ui.TEXT else ui.ACCENT, 26, 80)
            if busy:
                spinner(surf, (pr.x + 24, pr.centery), self.t)
                text(surf, self.status, 13, (pr.x + 42, pr.centery), ui.TEXT, "midleft", "medium")
            else:
                text(surf, self.status, 13, pr.center, ui.shade(color, 1.15), "center", "medium")
        ui.hint_bar(surf, [(["Up", "Down"], "Select"), (["Enter"], "Join"), (["Tab"], "Last address"),
                           (["Esc"], "Back")], (W // 2, H - 24))

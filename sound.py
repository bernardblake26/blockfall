"""Tiny synthesizer for sound effects, so the game needs no audio files."""
import array
import math
import random

import pygame


class Sound:
    def __init__(self, muted=False):
        self.muted = muted
        self.sounds = {}
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(22050, -16, 1, 512)
            self.rate, _, self.channels = pygame.mixer.get_init()
            pygame.mixer.set_num_channels(16)
            self._build()
        except Exception:
            self.sounds = {}

    def _synth(self, segments, vol=0.25):
        """segments: list of (start_freq, end_freq, seconds, wave)."""
        buf = array.array("h")
        rate = self.rate
        for f0, f1, dur, wave in segments:
            n = max(1, int(rate * dur))
            phase = 0.0
            attack = max(1, int(rate * 0.004))
            for i in range(n):
                f = f0 + (f1 - f0) * i / n
                phase += f / rate
                p = phase % 1.0
                if wave == "sq":
                    s = 1.0 if p < 0.5 else -1.0
                elif wave == "tri":
                    s = 4.0 * abs(p - 0.5) - 1.0
                elif wave == "noise":
                    s = random.uniform(-1.0, 1.0)
                else:
                    s = math.sin(2 * math.pi * p)
                env = min(1.0, i / attack) * (1.0 - i / n) ** 1.6
                v = int(max(-1.0, min(1.0, s * env * vol)) * 32767)
                for _ in range(self.channels):
                    buf.append(v)
        return pygame.mixer.Sound(buffer=buf.tobytes())

    def _build(self):
        s = self._synth
        self.sounds = {
            "move": s([(900, 900, 0.018, "tri")], 0.10),
            "rotate": s([(700, 1000, 0.04, "tri")], 0.16),
            "lock": s([(180, 120, 0.06, "sq")], 0.12),
            "harddrop": s([(260, 70, 0.09, "sq")], 0.18),
            "hold": s([(500, 750, 0.07, "tri")], 0.18),
            "clear1": s([(520, 780, 0.12, "sq")], 0.14),
            "clear2": s([(520, 780, 0.08, "sq"), (660, 990, 0.12, "sq")], 0.14),
            "clear3": s([(520, 780, 0.07, "sq"), (660, 990, 0.07, "sq"), (780, 1170, 0.12, "sq")], 0.14),
            "quad": s([(523, 523, 0.07, "sq"), (659, 659, 0.07, "sq"), (784, 784, 0.07, "sq"),
                       (1047, 1047, 0.25, "sq")], 0.16),
            "tspin": s([(400, 1200, 0.10, "tri"), (1200, 1600, 0.18, "sq")], 0.16),
            "perfect": s([(784, 784, 0.08, "sq"), (988, 988, 0.08, "sq"), (1175, 1175, 0.08, "sq"),
                          (1568, 1568, 0.35, "sq")], 0.18),
            "garbage": s([(140, 60, 0.18, "noise")], 0.22),
            "incoming": s([(330, 300, 0.08, "sq")], 0.12),
            "levelup": s([(660, 660, 0.06, "sq"), (880, 880, 0.12, "sq")], 0.14),
            "gameover": s([(440, 330, 0.2, "sq"), (330, 220, 0.2, "sq"), (220, 110, 0.45, "sq")], 0.16),
            "win": s([(523, 523, 0.1, "sq"), (659, 659, 0.1, "sq"), (784, 784, 0.1, "sq"),
                      (1047, 1047, 0.4, "sq")], 0.18),
            "beep": s([(660, 660, 0.1, "sq")], 0.14),
            "go": s([(990, 990, 0.25, "sq")], 0.16),
            "select": s([(600, 800, 0.04, "tri")], 0.14),
            "confirm": s([(700, 1050, 0.08, "tri")], 0.18),
        }

    def play(self, name):
        if self.muted:
            return
        snd = self.sounds.get(name)
        if snd:
            snd.play()

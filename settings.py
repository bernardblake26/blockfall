"""Settings file, default controls and key names."""
import json
from pathlib import Path

import pygame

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
DEFAULT_DAS, DEFAULT_ARR = 130, 0                 # milliseconds; ARR 0 slides straight to the wall
OLD_DEFAULT_DAS, OLD_DEFAULT_ARR = 160, 33        # defaults before 1.2.1
INPUT_REV = 2
ENTER_KEYS = (pygame.K_RETURN, pygame.K_KP_ENTER)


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
    if data.get("input_rev") != INPUT_REV:
        # move players who never changed the old, slower auto-repeat to the new defaults
        if (data["das"], data["arr"]) == (OLD_DEFAULT_DAS, OLD_DEFAULT_ARR):
            data["das"], data["arr"] = DEFAULT_DAS, DEFAULT_ARR
        data["input_rev"] = INPUT_REV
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

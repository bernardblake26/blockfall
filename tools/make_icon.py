"""Writes assets/blockfall.ico (used for the .exe) and assets/icon.png from ui.draw_logo()."""
import io
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

import ui  # noqa: E402

SIZES = [16, 24, 32, 48, 64, 128, 256]


def png_bytes(surf):
    buf = io.BytesIO()
    pygame.image.save(surf, buf, "icon.png")
    return buf.getvalue()


def main():
    pygame.init()
    images = [png_bytes(ui.draw_logo(s)) for s in SIZES]
    header = struct.pack("<HHH", 0, 1, len(SIZES))
    offset = 6 + 16 * len(SIZES)
    entries = b""
    for size, data in zip(SIZES, images):
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    os.makedirs(os.path.join(ROOT, "assets"), exist_ok=True)
    with open(os.path.join(ROOT, "assets", "blockfall.ico"), "wb") as f:
        f.write(header + entries + b"".join(images))
    pygame.image.save(ui.draw_logo(256), os.path.join(ROOT, "assets", "icon.png"))
    print("wrote assets/blockfall.ico and assets/icon.png")


if __name__ == "__main__":
    main()

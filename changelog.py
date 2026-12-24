"""Reads CHANGELOG.md. Used by the in-game "What's new" screen and by the release workflow.

CLI: python changelog.py 1.0.1   -> prints that version's notes (for the GitHub Release body)
"""
import os
import re
import sys

HEADER = re.compile(r"^##\s+v?(\d+\.\d+\.\d+)\s*(?:[-–]\s*(.+))?$")


def resource_path(name):
    """Works from source and inside a PyInstaller build (files bundled with --add-data)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def parse(text):
    """Returns [(version, date, [lines])] in file order (newest first)."""
    entries = []
    current = None
    for raw in text.splitlines():
        line = raw.rstrip()
        m = HEADER.match(line)
        if m:
            entries.append((m.group(1), (m.group(2) or "").strip(), []))
            current = entries[-1]
        elif line.startswith("#"):
            current = None          # e.g. "## Unreleased": not shown in the game
        elif current and line.strip():
            current[2].append(line)
    return entries


def load(path=None):
    try:
        with open(path or resource_path("CHANGELOG.md"), encoding="utf-8") as f:
            return parse(f.read())
    except OSError:
        return []


def _key(v):
    return tuple(int(x) for x in v.split("."))


def entries_between(entries, after, upto):
    """Entries newer than `after` (exclusive) up to `upto` (inclusive). after=None means all up to `upto`."""
    lo = _key(after) if after else (-1,)
    hi = _key(upto)
    return [e for e in entries if lo < _key(e[0]) <= hi]


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python changelog.py VERSION")
    want = sys.argv[1].lstrip("v")
    for version, date, lines in load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "CHANGELOG.md")):
        if version == want:
            print("\n".join(lines))
            break
    else:
        sys.exit(f"No CHANGELOG.md entry for {want}")

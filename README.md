# Blockfall

A falling-block puzzle game for the desktop (Python + pygame-ce), with:

- **Single player**: classic marathon. The speed rises every 10 lines; choose a starting level from 1 to 15. Your best score is saved.
- **LAN battle (1 vs 1)**: clearing lines sends garbage rows to your opponent. Both players get the same piece order. The last player standing wins the round, rematches are instant, and the window keeps a running tally.

## Install

Download **BlockfallSetup-x.y.z.exe** from the [latest release](https://github.com/bernardblake26/blockfall/releases/latest) and run it.
It installs for your user account only, so it needs no admin rights. It adds a Start-menu entry and, if you choose, a desktop icon.
`Blockfall-x.y.z-portable.exe` is the same game as a single file that runs without installing. It does not auto-update.

## Auto-update

The installed game checks GitHub for a newer release each time it starts. When it finds one, it downloads it in the background.

- The main menu then shows **Restart to update to vX.Y.Z**. Click it to update right away.
- Otherwise the update installs quietly when you close the game.
- **Check for updates** in the menu checks again on demand.
- After an update, the game opens a **What's New** screen listing the changes since the version you had before.
  To read the full update log any time, click the version number in the bottom-right corner of the main menu.

To turn off automatic checks, set `"auto_update": false` in `~/.blockfall.json`.
When you run from source, the menu tells you about new versions; update with `git pull`.

## Run from source

```
pip install -r requirements.txt
python main.py
```

or double-click `run.bat`.

## Playing over LAN

1. Player A chooses **Host LAN Battle**. The screen shows A's IP address(es).
2. Player B chooses **Join LAN Battle**. Games on the network appear automatically. Pick one and press Enter.
   If nothing shows up, type the host's IP and press Enter.
3. The round starts after a 3-second countdown.

Both computers must be on the same network. The first time you host, **Windows Firewall** may ask for permission:
allow **Private networks**. The game uses TCP port **50505** for play and UDP port **50506** for discovery.
If a VPN is on, the host screen may list several addresses. Use the one that belongs to your local network (often `192.168.x.x`).

## Controls

Every game key can be changed under **Controls** in the main menu. Each action takes up to two keys.

- To rebind, click a slot (or select it and press Enter), then press the new key.
- To clear a slot, press Delete or right-click it.
- If the key was already used by another action, it moves to the new one.
- **Auto-repeat delay** sets how long you hold a key before the piece starts sliding (default 130 ms).
- **Auto-repeat speed** sets how fast it slides; 0 ms (the default) slides it straight to the wall.

Your settings are saved right away.

Default keys: arrows move and soft drop, Space hard drops, Up or X rotates clockwise, Z or Left Ctrl rotates
counter-clockwise, A rotates 180 degrees, and C or Left Shift holds.

Fixed keys: Esc (pause or back; press it twice to leave a battle), F11 (fullscreen) and M (mute, unless you bind M to an action).

## Window

The window has no Windows frame. Use the title bar at the top instead:

- Drag it to move the window.
- Double-click it, or press F11, for fullscreen.
- The buttons on the right minimize, toggle fullscreen and close.

## Battle rules

| Clear | Garbage sent |
|---|---|
| Single / Double / Triple / Quad | 0 / 1 / 2 / 4 |
| T-spin Single / Double / Triple | 2 / 4 / 6 |
| Back-to-back (quad or T-spin) | +1 |
| Combo | +1 to +5, growing with the combo |
| Perfect clear | +10 |

Incoming garbage waits in the red meter beside your board. Clearing lines cancels it first. Anything left rises
the next time you place a piece without clearing a line. Gravity speeds up every 30 seconds.

## Project layout

| File | Purpose |
|---|---|
| `game.py` | Game rules: pieces, rotation and wall kicks, scoring, garbage. No pygame dependency |
| `net.py` | LAN networking: JSON lines over TCP, UDP broadcast discovery |
| `ui.py` | Neon synthwave design system: colours, fonts, panels, glowing text, buttons, blocks, backdrop |
| `fx.py` | Motion: scrolling neon grid, drop trails, line-clear beams, particles, shake, popups |
| `bot.py` | The small AI that plays the two demo boards on the main menu |
| `settings.py` | Saved settings and key bindings (`~/.blockfall.json`) |
| `sound.py` | Sound effects generated in code, so there are no sound files |
| `main.py` | Window, custom title bar, scene switching and crossfades |
| `screens/` | One file per screen: menu, controls, single player, LAN lobby, battle, What's new |
| `assets/fonts/` | Orbitron and Exo 2 typefaces (SIL Open Font License, see the `OFL-*.txt` files) |
| `updater.py` | Auto-update from GitHub Releases |
| `version.py` | The app version (single source of truth) |
| `changelog.py`, `CHANGELOG.md` | Update log shown in the game and used for release notes |
| `installer/blockfall.iss` | Inno Setup installer script |
| `tools/make_icon.py` | Regenerates `assets/blockfall.ico` (the .exe icon) from the logo drawing |
| `tests/` | Unit tests: `python -m unittest discover -s tests` |

Settings and your best score are stored in `~/.blockfall.json`.

## Making a release (maintainers)

1. Bump `__version__` in `version.py`, for example to `1.0.2`. Add a `## 1.0.2 - YYYY-MM-DD` section to
   `CHANGELOG.md`; the What's New screen and the GitHub release notes both come from it, and the tests fail
   without it. Commit.
2. Tag and push: `git tag v1.0.2 && git push origin main v1.0.2`.
3. GitHub Actions runs the tests, builds the installer with Inno Setup, and publishes the release.
   Installed copies pick it up on their next start.

To build locally, install Inno Setup 6 (`winget install JRSoftware.InnoSetup`) and run `build.bat`. The output goes to `release\`.

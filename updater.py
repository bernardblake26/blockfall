"""Auto-update: checks GitHub Releases for a newer Blockfall, downloads the installer and runs it."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request

from version import GITHUB_REPO, __version__

API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{GITHUB_REPO}/releases/latest"
ASSET_PATTERN = re.compile(r"^BlockfallSetup.*\.exe$", re.IGNORECASE)
USER_AGENT = "Blockfall-Updater"


def parse_version(s):
    """'v1.2.3' -> (1, 2, 3). Missing or non-numeric parts count as 0."""
    parts = re.findall(r"\d+", str(s).split("-")[0])
    nums = [int(p) for p in parts[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


def is_newer(latest, current):
    return parse_version(latest) > parse_version(current)


def can_self_install():
    """Only an installed Windows build can replace itself; running from source uses git pull."""
    return bool(getattr(sys, "frozen", False)) and sys.platform == "win32"


class Updater:
    """State machine driven from background threads; the UI just reads .state and .progress.

    States: idle, checking, uptodate, available, downloading, ready, error
    """

    def __init__(self, api_url=API_URL, current=__version__):
        self.api_url = api_url
        self.current = current
        self.state = "idle"
        self.latest = None
        self.asset_url = None
        self.asset_size = 0
        self.asset_sha256 = None
        self.page_url = RELEASES_URL
        self.progress = 0.0
        self.error = ""
        self.installer_path = None
        self.attempts = 0              # download attempts, so automatic retries stay limited
        self._lock = threading.Lock()

    # ---------- checking ----------
    def check(self):
        with self._lock:
            if self.state in ("checking", "downloading"):
                return
            self.state = "checking"
        threading.Thread(target=self._check, daemon=True).start()

    def _check(self):
        try:
            req = urllib.request.Request(self.api_url, headers={
                "User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=10) as r:
                data = json.load(r)
            tag = str(data.get("tag_name", ""))
            if data.get("draft") or data.get("prerelease") or not is_newer(tag, self.current):
                self.state = "uptodate"
                return
            asset = next((a for a in data.get("assets", [])
                          if ASSET_PATTERN.match(str(a.get("name", "")))
                          and a.get("state", "uploaded") == "uploaded"), None)
            if not asset:
                # The release exists but its installer is still uploading; try again next start.
                self.state = "uptodate"
                return
            self.latest = tag.lstrip("vV")
            self.page_url = str(data.get("html_url") or RELEASES_URL)
            self.asset_url = asset.get("browser_download_url")
            self.asset_size = int(asset.get("size", 0))
            digest = str(asset.get("digest") or "")
            self.asset_sha256 = digest.split(":", 1)[1].lower() if digest.startswith("sha256:") else None
            self.state = "available"
        except urllib.error.HTTPError as e:
            if e.code == 404:          # the repo has no releases yet
                self.state = "uptodate"
            else:
                self._fail(f"GitHub answered {e.code}")
        except Exception as e:         # offline, DNS, timeout, bad JSON...
            self._fail(str(getattr(e, "reason", e)))

    def _fail(self, msg):
        self.error = msg
        self.state = "error"

    # ---------- downloading ----------
    def download(self):
        with self._lock:
            if self.state != "available" or not self.asset_url:
                return False
            self.state = "downloading"
            self.progress = 0.0
            self.attempts += 1
        threading.Thread(target=self._download, daemon=True).start()
        return True

    def _download(self):
        folder = os.path.join(tempfile.gettempdir(), "BlockfallUpdate")
        os.makedirs(folder, exist_ok=True)
        dest = os.path.join(folder, f"BlockfallSetup-{self.latest}.exe")
        part = dest + ".part"
        try:
            req = urllib.request.Request(self.asset_url, headers={"User-Agent": USER_AGENT})
            sha = hashlib.sha256()
            with urllib.request.urlopen(req, timeout=30) as r, open(part, "wb") as f:
                total = int(r.headers.get("Content-Length") or self.asset_size or 0)
                done = 0
                while True:
                    chunk = r.read(64 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    sha.update(chunk)
                    done += len(chunk)
                    if total:
                        self.progress = min(1.0, done / total)
            expected = self.asset_size or total
            if expected and os.path.getsize(part) != expected:
                raise IOError("download was incomplete")
            if self.asset_sha256 and sha.hexdigest() != self.asset_sha256:
                raise IOError("download is corrupted (checksum mismatch)")
            os.replace(part, dest)
            self.installer_path = dest
            self.progress = 1.0
            self.state = "ready"
        except Exception as e:
            try:
                os.remove(part)
            except OSError:
                pass
            self.state = "available"   # allow a retry
            self.error = f"Download failed: {getattr(e, 'reason', e)}"

    # ---------- installing ----------
    def launch_installer(self, relaunch=True):
        """Start the installer detached. The caller should exit the app right after."""
        if not self.installer_path or not os.path.exists(self.installer_path):
            return False
        args = [self.installer_path, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                "/CLOSEAPPLICATIONS", f"/RELAUNCH={1 if relaunch else 0}"]
        flags = 0
        if sys.platform == "win32":
            flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        try:
            subprocess.Popen(args, close_fds=True, creationflags=flags)
            return True
        except OSError as e:
            self.error = f"Could not start installer: {e}"
            return False

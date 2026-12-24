import hashlib
import http.server
import json
import os
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import updater  # noqa: E402

PAYLOAD = b"fake installer bytes" * 1000


class FakeGitHub(http.server.BaseHTTPRequestHandler):
    release = {}

    def do_GET(self):
        if self.path == "/latest":
            body = json.dumps(self.release).encode()
            self.send_response(200)
        elif self.path == "/missing":
            body = b"{}"
            self.send_response(404)
        elif self.path == "/setup.exe":
            body = PAYLOAD
            self.send_response(200)
        else:
            body = b""
            self.send_response(500)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def wait_for(u, states, timeout=5):
    end = time.time() + timeout
    while u.state not in states and time.time() < end:
        time.sleep(0.02)
    return u.state


class TestVersions(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(updater.parse_version("v1.2.3"), (1, 2, 3))
        self.assertEqual(updater.parse_version("2.0"), (2, 0, 0))
        self.assertEqual(updater.parse_version("v1.4.0-beta"), (1, 4, 0))

    def test_newer(self):
        self.assertTrue(updater.is_newer("v1.0.1", "1.0.0"))
        self.assertTrue(updater.is_newer("v1.10.0", "1.9.9"))
        self.assertFalse(updater.is_newer("v1.0.0", "1.0.0"))
        self.assertFalse(updater.is_newer("v0.9.0", "1.0.0"))


class TestUpdater(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeGitHub)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def release(self, tag, assets=True, digest=None):
        digest = digest or "sha256:" + hashlib.sha256(PAYLOAD).hexdigest()
        FakeGitHub.release = {
            "tag_name": tag, "html_url": "https://example.invalid/r", "draft": False, "prerelease": False,
            "assets": [{"name": f"BlockfallSetup-{tag.lstrip('v')}.exe", "size": len(PAYLOAD),
                        "state": "uploaded", "digest": digest,
                        "browser_download_url": self.base + "/setup.exe"}] if assets else [],
        }

    def test_release_without_installer_yet_is_ignored(self):
        self.release("v2.0.0", assets=False)
        u = updater.Updater(self.base + "/latest", current="1.0.0")
        u.check()
        self.assertEqual(wait_for(u, ("uptodate", "available", "error")), "uptodate")

    def test_checksum_mismatch_rejected(self):
        self.release("v1.3.0", digest="sha256:" + "0" * 64)
        u = updater.Updater(self.base + "/latest", current="1.0.0")
        u.check()
        self.assertEqual(wait_for(u, ("uptodate", "available", "error")), "available")
        u.download()
        time.sleep(0.2)
        wait_for(u, ("available", "ready"))
        self.assertEqual(u.state, "available")
        self.assertIn("checksum", u.error)

    def test_up_to_date(self):
        self.release("v1.0.0")
        u = updater.Updater(self.base + "/latest", current="1.0.0")
        u.check()
        self.assertEqual(wait_for(u, ("uptodate", "available", "error")), "uptodate")

    def test_no_releases_yet(self):
        u = updater.Updater(self.base + "/missing", current="1.0.0")
        u.check()
        self.assertEqual(wait_for(u, ("uptodate", "available", "error")), "uptodate")

    def test_available_and_download(self):
        self.release("v1.2.0")
        u = updater.Updater(self.base + "/latest", current="1.0.0")
        u.check()
        self.assertEqual(wait_for(u, ("uptodate", "available", "error")), "available")
        self.assertEqual(u.latest, "1.2.0")
        self.assertTrue(u.download())
        self.assertEqual(wait_for(u, ("ready",)), "ready")
        with open(u.installer_path, "rb") as f:
            self.assertEqual(f.read(), PAYLOAD)
        os.remove(u.installer_path)

    def test_offline_is_error_not_crash(self):
        u = updater.Updater("http://127.0.0.1:9/latest", current="1.0.0")
        u.check()
        self.assertEqual(wait_for(u, ("uptodate", "available", "error")), "error")


if __name__ == "__main__":
    unittest.main()

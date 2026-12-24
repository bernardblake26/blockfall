import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

import changelog  # noqa: E402
from version import __version__  # noqa: E402

SAMPLE = """# Changelog
## 1.2.0 - 2027-01-05
- C
## 1.1.0
- B1
- B2
## 1.0.0 - 2026-12-23
- A
"""


class TestChangelog(unittest.TestCase):
    def test_parse(self):
        e = changelog.parse(SAMPLE)
        self.assertEqual([v for v, _, _ in e], ["1.2.0", "1.1.0", "1.0.0"])
        self.assertEqual(e[0][1], "2027-01-05")
        self.assertEqual(e[1][2], ["- B1", "- B2"])

    def test_between(self):
        e = changelog.parse(SAMPLE)
        self.assertEqual([v for v, _, _ in changelog.entries_between(e, "1.0.0", "1.2.0")], ["1.2.0", "1.1.0"])
        self.assertEqual([v for v, _, _ in changelog.entries_between(e, None, "1.1.0")], ["1.1.0", "1.0.0"])

    def test_current_version_has_notes(self):
        """Every release must document itself, or the update screen would be empty."""
        versions = [v for v, _, _ in changelog.load(os.path.join(ROOT, "CHANGELOG.md"))]
        self.assertIn(__version__, versions)


if __name__ == "__main__":
    unittest.main()

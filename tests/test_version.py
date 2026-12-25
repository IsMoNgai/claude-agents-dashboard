"""The version must be the same everywhere, or people cannot tell which one they have."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def first(pattern, name):
    found = re.search(pattern, (ROOT / name).read_text(encoding="utf-8"), re.M)
    return found and found[1]


class Version(unittest.TestCase):
    def test_same_everywhere(self):
        newest = first(r"^## (\d+\.\d+\.\d+) \(\d{4}-\d\d-\d\d\)$", "CHANGELOG.md")
        self.assertTrue(newest, "CHANGELOG.md should start with a version and its date")
        self.assertEqual(newest, first(r'^VERSION = "(.+)"$', "agent_monitor.py"))
        self.assertEqual(newest, first(r'const VERSION="(.+?)"', "index.html"))
        self.assertEqual(newest, first(r"Latest version: (\d+\.\d+\.\d+)\.", "README.md"))


if __name__ == "__main__":
    unittest.main()

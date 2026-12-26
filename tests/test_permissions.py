import json
import tempfile
import unittest
from pathlib import Path

from security.permissions import PermissionStore


class PermissionStoreTests(unittest.TestCase):
    def test_permissions_default_to_disabled(self):
        with tempfile.TemporaryDirectory() as folder:
            store = PermissionStore(Path(folder) / "permissions.json")
            self.assertFalse(store.get("screen_analysis"))
            self.assertFalse(store.get("auto_open_screen_video_search"))

    def test_permissions_persist_and_reload(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "permissions.json"
            store = PermissionStore(path)
            store.set_many({
                "screen_analysis": True,
                "auto_open_screen_video_search": False,
            })

            reloaded = PermissionStore(path)
            self.assertTrue(reloaded.get("screen_analysis"))
            self.assertFalse(reloaded.get("auto_open_screen_video_search"))

    def test_unknown_permissions_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            store = PermissionStore(Path(folder) / "permissions.json")
            with self.assertRaises(KeyError):
                store.get("run_terminal")

    def test_malformed_file_keeps_safe_defaults(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "permissions.json"
            path.write_text("{invalid", encoding="utf-8")
            store = PermissionStore(path)
            self.assertEqual(store.all(), PermissionStore.DEFAULTS)


if __name__ == "__main__":
    unittest.main()

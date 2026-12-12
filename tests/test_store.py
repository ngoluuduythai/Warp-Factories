import os
from pathlib import Path
import stat
import tempfile
import unittest

from software_factory.models import FactoryError
from software_factory import store


class StoreTests(unittest.TestCase):
    def test_predictable_temp_symlink_cannot_overwrite_unrelated_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "run.json"
            unrelated = root / "unrelated.txt"
            unrelated.write_text("preserve me")
            (root / f"run.json.{os.getpid()}.tmp").symlink_to(unrelated)
            store.save(target, {"schema_version": 1, "status": "blocked"})
            self.assertEqual(unrelated.read_text(), "preserve me")
            self.assertFalse(target.is_symlink())
            self.assertEqual(store.load(target)["status"], "blocked")
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)

    def test_state_and_lock_symlinks_are_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original = root / "original.json"
            store.save(original, {"schema_version": 1})
            linked = root / "run.json"
            linked.symlink_to(original)
            with self.assertRaises(FactoryError):
                store.save(linked, {"schema_version": 1, "changed": True})
            with self.assertRaises(FactoryError):
                store.load(linked)
            (root / ".lock").symlink_to(original)
            with self.assertRaises(FactoryError):
                with store.locked(root):
                    self.fail("symlink lock acquired")
            self.assertNotIn("changed", store.load(original))


if __name__ == "__main__":
    unittest.main()

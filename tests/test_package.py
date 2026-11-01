"""History-free distribution tests; synthetic private data never leaves temp."""
import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import package


class PackageCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.root = self.base / "source"
        self.root.mkdir()
        for name in package.FILES:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("synthetic public " + name)
        self.output = self.base / "ai-coach.zip"

    def test_exact_allowlist_excludes_private_files_history_and_media(self):
        for name in (".env", "profile.yaml", "plan.json", "record.json",
                     ".git/config", "private/token.json", "venv/secret",
                     "examples/opengym/data/state-one.json", "video.mp4",
                     "scripts/unreviewed.py"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("synthetic-secret")
        result = package.package(self.output, self.root)
        self.assertFalse(result["git_history_included"])
        self.assertEqual(self.output.stat().st_mode & 0o077, 0)
        with zipfile.ZipFile(self.output) as archive:
            self.assertIsNone(archive.testzip())
            expected = {"ai-coach/" + name for name in package.FILES} | {"ai-coach/MANIFEST.json"}
            self.assertEqual(set(archive.namelist()), expected)
            self.assertEqual(len(archive.namelist()), len(expected))
            wrapper = archive.getinfo("ai-coach/android/health-bridge/gradlew")
            self.assertEqual((wrapper.external_attr >> 16) & 0o777, 0o755)
            manifest = json.loads(archive.read("ai-coach/MANIFEST.json"))
            for name, digest in manifest["files"].items():
                content = archive.read("ai-coach/" + name)
                self.assertNotIn(b"synthetic-secret", content)
                self.assertEqual(hashlib.sha256(content).hexdigest(), digest)

    def test_existing_outputs_and_in_repo_paths_are_not_overwritten(self):
        self.output.write_bytes(b"preserve")
        with self.assertRaises(FileExistsError):
            package.package(self.output, self.root)
        self.assertEqual(self.output.read_bytes(), b"preserve")
        with self.assertRaises(ValueError):
            package.package(self.root / "share.zip", self.root)
        self.assertFalse((self.root / "share.zip").exists())

    def test_missing_or_symlinked_inputs_fail_before_any_output(self):
        path = self.root / package.FILES[0]
        path.unlink()
        with self.assertRaises(ValueError):
            package.package(self.output, self.root)
        self.assertFalse(self.output.exists())
        target = self.base / "private.txt"
        target.write_text("synthetic-secret")
        path.symlink_to(target)
        with self.assertRaises(ValueError):
            package.package(self.output, self.root)
        self.assertFalse(self.output.exists())

    def test_symlinked_output_and_parent_are_refused(self):
        target = self.base / "target.zip"
        target.write_bytes(b"preserve")
        self.output.symlink_to(target)
        with self.assertRaises(ValueError):
            package.package(self.output, self.root)
        self.assertEqual(target.read_bytes(), b"preserve")
        parent = self.base / "linked"
        parent.symlink_to(self.base, target_is_directory=True)
        with self.assertRaises(ValueError):
            package.package(parent / "other.zip", self.root)

    def test_empty_suffix_or_unsupported_output_is_refused(self):
        with self.assertRaises(ValueError):
            package.package(self.base / "share.tar", self.root)
        self.assertFalse((self.base / "share.tar").exists())


if __name__ == "__main__":
    unittest.main()

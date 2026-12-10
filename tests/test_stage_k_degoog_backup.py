"""Synthetic regression tests for Degoog in the existing encrypted K3 snapshot."""
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/stage-k"))
import k3_openwebui as k


class DegoogRecoveryTests(unittest.TestCase):
    def fixture(self, tree):
        base = tree / "rootfs" / k.DEGOOG_ROOT.relative_to("/")
        data = base / "data"
        data.mkdir(parents=True)
        for name in ("engines", "favicon", "store", "bus", "themes"):
            (data / name).mkdir()
        (base / "degoog.env").write_text("DEGOOG_SETTINGS_PASSWORDS=synthetic-secret\n")
        for name in k.DEGOOG_REQUIRED:
            content = {}
            if name == "default-engines.json":
                content = dict.fromkeys(k.DEGOOG_ENGINES, True)
            if name == "server-settings.json":
                content = {"settings": {"searxApiEnabled": True, "streamingAutoRetry": False}}
            (data / name).write_text(json.dumps(content))
        for name in ("engines", "favicon", "store"):
            (data / name / "example").write_text("fixture")
        (data / "bus" / "wake.ping").write_text("transient")
        paths = k.degoog_sources(tree / "rootfs")
        manifest = {"degoog_integration": k.degoog_spec("ghcr.io/degoog-org/degoog@sha256:" + "a" * 64),
                    "files": [{"path": p.relative_to(tree).as_posix(), "mode": "0o600"} for p in paths]}
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("create table config (key text,value text)")
        db.execute('create table "group" (name text,permissions text)')
        db.executemany("insert into config values (?,?)", [(a, json.dumps(b)) for a,b in {
            "web.search.engine": "searxng", "web.search.searxng_query_url": "http://127.0.0.1:18882/api/search",
            "web.search.enable": True, "web.search.confirmation.enable": True}.items()])
        db.execute('insert into "group" values (?,?)', ("Warsztat", json.dumps({"features":{"web_search":True,"automations":True}})))
        return base, data, manifest, db

    def test_scope_and_recipe(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            base, data, manifest, db = self.fixture(tree)
            paths = k.degoog_sources(tree / "rootfs")
            self.assertEqual(len(paths), 9)
            self.assertIn(base / "degoog.env", paths)
            self.assertNotIn(data / "bus" / "wake.ping", paths)
            result = k.validate_degoog(tree, manifest, db)
            self.assertTrue(result["recipe_validated"])
            self.assertTrue(result["environment_in_encrypted_bundle"])
            self.assertTrue(result["disk_bus_excluded"])
            self.assertNotIn("synthetic-secret", json.dumps(result))
            self.assertEqual(len(result["workshop_permission_sha256"]), 64)

    def test_legacy_and_absent_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            self.assertIsNone(k.validate_degoog(tree, {}, None))
            self.assertIsNone(k.validate_degoog(tree, {"degoog_integration": None}, None))
            base, data, manifest, db = self.fixture(tree)
            with self.assertRaises(RuntimeError):
                k.validate_degoog(tree, {"degoog_integration": None}, db)

    def test_partial_and_symlink_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            base, data, manifest, db = self.fixture(tree)
            (data / "server-settings.json").unlink()
            with self.assertRaises(FileNotFoundError):
                k.degoog_sources(tree / "rootfs")
            (data / "server-settings.json").symlink_to(base / "degoog.env")
            with self.assertRaises(RuntimeError):
                k.degoog_sources(tree / "rootfs")

    def test_wrong_recipe_and_environment_mode_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            base, data, manifest, db = self.fixture(tree)
            row = next(r for r in manifest["files"] if r["path"].endswith("degoog.env"))
            row["mode"] = "0o644"
            with self.assertRaisesRegex(RuntimeError, "environment mode"):
                k.validate_degoog(tree, manifest, db)
            row["mode"] = "0o600"
            manifest["degoog_integration"]["docker_run"].append("--privileged")
            with self.assertRaisesRegex(RuntimeError, "recipe"):
                k.validate_degoog(tree, manifest, db)

    def test_mismatch_and_unpinned_image_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            base, data, manifest, db = self.fixture(tree)
            db.execute("update config set value=? where key='web.search.searxng_query_url'", (json.dumps("http://elsewhere"),))
            with self.assertRaisesRegex(RuntimeError, "configuration mismatch"):
                k.validate_degoog(tree, manifest, db)
            with self.assertRaises(RuntimeError):
                k.degoog_spec("ghcr.io/degoog-org/degoog:latest")

if __name__ == "__main__":
    unittest.main()

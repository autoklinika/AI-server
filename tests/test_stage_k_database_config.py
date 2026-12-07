"""Regression: Stage K must not depend on AI Bridge being alive."""
from pathlib import Path
import importlib.util
import os
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "stage_k_db_config", ROOT / "deploy/stage-k/common.py"
)
assert spec and spec.loader
common = importlib.util.module_from_spec(spec)
spec.loader.exec_module(common)

URL = "postgresql+psycopg://backup:synthetic%40value@127.0.0.1:5432/ai_bridge"
PREFIX = "AI_BRIDGE_DATABASE_URL="


class StageKDatabaseConfigTests(unittest.TestCase):
    def config(self, root, text):
        p = Path(root) / "bridge.env"
        p.write_text(text)
        p.chmod(0o640)
        return p

    def protected(self, mode=0o640, uid=0):
        return patch.object(common.os, "fstat", return_value=SimpleNamespace(
            st_uid=uid, st_mode=stat.S_IFREG | mode,
        ))

    def test_backup_works_with_bridge_stopped(self):
        with tempfile.TemporaryDirectory() as td:
            p = self.config(td, "# comment\nOTHER=ignored\n"+PREFIX+URL+"\n")
            with self.protected(), patch.object(common, "AI_BRIDGE_ENV", p), patch.object(
                common.subprocess, "run", side_effect=AssertionError("must not query MainPID")
            ):
                pg = common.production_postgres_env()
            self.assertEqual(pg["PGDATABASE"], "ai_bridge")
            self.assertEqual(pg["PGHOST"], "127.0.0.1")
            self.assertEqual(pg["PGPASSWORD"], "synthetic@value")

    def test_missing_duplicate_or_ambiguous_assignments_fail_closed(self):
        for text in ("OTHER=x\n", PREFIX+URL+"\n"+PREFIX+URL+"\n",
                     PREFIX+URL+"\n "+PREFIX+URL+"\n", PREFIX+"\n",
                     PREFIX+chr(34)+URL+chr(34)+"\n", PREFIX+URL+chr(92)+"x\n"):
            with self.subTest(case=len(text)), tempfile.TemporaryDirectory() as td:
                p = self.config(td, text)
                with self.protected(), self.assertRaises(common.StageKError) as err:
                    common._database_url_from_config(p)
                self.assertNotIn(URL, str(err.exception))

    def test_unsafe_permissions_or_owner_fail_closed(self):
        for mode, uid in ((0o644, 0), (0o660, 0), (0o640, 1000)):
            with tempfile.TemporaryDirectory() as td:
                p = self.config(td, PREFIX+URL+"\n")
                with self.protected(mode, uid), self.assertRaises(common.StageKError):
                    common._database_url_from_config(p)

    def test_missing_or_symlink_config_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            p = self.config(td, PREFIX+URL+"\n")
            link = Path(td)/"link"
            link.symlink_to(p)
            for path in (link, Path(td)/"missing"):
                with self.assertRaises(common.StageKError):
                    common._database_url_from_config(path)

    def test_noncanonical_database_rejected(self):
        for url in (URL.replace("/ai_bridge", "/wrong"), URL.replace("127.0.0.1", "192.0.2.1")):
            with tempfile.TemporaryDirectory() as td:
                p = self.config(td, PREFIX+url+"\n")
                with self.protected(), patch.object(common,"AI_BRIDGE_ENV",p):
                    with self.assertRaisesRegex(common.StageKError, "not the local canonical"):
                        common.production_postgres_env()


if __name__ == "__main__":
    unittest.main()

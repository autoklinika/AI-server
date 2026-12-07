from pathlib import Path
import importlib.util
import json
import os
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
STAGE_K = ROOT / "deploy" / "stage-k"
sys.path.insert(0, str(STAGE_K))

def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, STAGE_K / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

retention = load("stage_k_retention_regression", "k5_retention.py")
monitor = load("stage_k_monitor_regression", "k5_monitor.py")

def evidence(root, name, stamp):
    item = root / name
    item.mkdir()
    (item / "PASS").write_text("test\n")
    (item / "source-backup.txt").write_text("/weekly/test\n")
    (item / "result.json").write_text('{"status":"PASS"}')
    os.utime(item, (stamp, stamp))
    return item

class RetentionRegression(unittest.TestCase):
    def test_normal_expired_evidence_deleted(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "restore-validation"
            root.mkdir()
            old = evidence(root, "old", 1)
            new = evidence(root, "new", 2)
            self.assertEqual(retention._prune_restore_evidence_root(root, 1),
                             (["old"], []))
            self.assertFalse(old.exists())
            self.assertTrue(new.is_dir())

    def test_unexpected_permissions_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "restore-validation"
            root.mkdir()
            old = evidence(root, "old", 1)
            evidence(root, "new", 2)
            blocked = old / "qdrant-storage" / "data"
            blocked.mkdir(parents=True)
            (blocked / "data").write_text("preserve")
            os.utime(old, (1, 1))
            real_stat = Path.stat
            def owned_stat(path, *args, **kwargs):
                if path == blocked:
                    return SimpleNamespace(st_uid=1000)
                return real_stat(path, *args, **kwargs)
            with patch.object(retention, "_unwritable_dirs", return_value=[blocked]), patch.object(Path, "stat", owned_stat):
                with self.assertRaisesRegex(RuntimeError, "unexpected evidence permissions"):
                    retention._prune_restore_evidence_root(root, 1)
            self.assertTrue((old / "PASS").is_file())
            self.assertTrue((blocked / "data").is_file())

    def test_legacy_qdrant_quarantined_without_deletion(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "restore-validation"
            root.mkdir()
            old = evidence(root, "old", 1)
            new = evidence(root, "new", 2)
            blocked = old / "qdrant-storage" / "data"
            blocked.mkdir(parents=True)
            (blocked / "data").write_text("preserve")
            os.utime(old, (1, 1))
            real_stat = Path.stat
            def root_stat(path, *args, **kwargs):
                if path == blocked:
                    return SimpleNamespace(st_uid=0)
                return real_stat(path, *args, **kwargs)
            with patch.object(retention, "_unwritable_dirs", return_value=[blocked]), patch.object(Path, "stat", root_stat):
                removed, archived = retention._prune_restore_evidence_root(root, 1)
            self.assertEqual(removed, [])
            self.assertEqual(len(archived), 1)
            archive = Path(archived[0])
            self.assertTrue((archive / "PASS").is_file())
            self.assertEqual((archive / "qdrant-storage/data/data").read_text(), "preserve")
            self.assertTrue(new.is_dir())
            self.assertFalse(old.exists())

class MonitorRegression(unittest.TestCase):
    def test_backup_restore_pass_retention_failure_reported_separately(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            marker = root / "marker.json"
            marker.write_text(json.dumps({"purpose":"ai-platform-stage-k","nas":"GlobalNAS","share":"AI_Platform"}))
            stamp = monitor.now().isoformat()
            for name in ("daily-backup", "weekly-restore"):
                (root / f"{name}.json").write_text(json.dumps({"status":"PASS","completed_at":stamp}))
            (root / "weekly.json").write_text(json.dumps({"status":"FAIL","phase":"retention"}))
            with patch.object(monitor, "STATUS_ROOT", root), patch.object(monitor, "MARKER", marker), patch.object(monitor, "mount_state", return_value=(True,"test")), patch.object(monitor, "notify"), patch.object(monitor.shutil, "disk_usage", return_value=SimpleNamespace(free=100*1024**3)):
                status = monitor.check()
            self.assertEqual(status["status"],"FAIL")
            self.assertEqual(status["phases"],{"backup":"PASS","restore":"PASS","retention":"FAIL"})
            self.assertEqual(status["issues"],["weekly cycle failed: retention"])

if __name__ == "__main__":
    unittest.main()

"""Regression tests for the existing K3 encrypted WebUI scope."""
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/stage-k"))
import k3_openwebui as webui
import k3_domains as domains
import k3_recipients as recipients


class WebUISnapshotTests(unittest.TestCase):
    def test_sqlite_online_backup_includes_wal_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            db = sqlite3.connect(p / "source.db")
            try:
                db.execute("PRAGMA journal_mode=WAL")
                db.execute("create table chats (id int)")
                db.execute("insert into chats values(42)")
                db.commit()
                webui.sqlite_copy(db, p / "frozen.db")
                with sqlite3.connect(p / "frozen.db") as dst:
                    self.assertEqual(dst.execute("select id from chats").fetchone()[0], 42)
                    self.assertEqual(dst.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                    self.assertEqual(dst.execute("PRAGMA journal_mode").fetchone()[0], "delete")
                self.assertFalse((p / "frozen.db-wal").exists())
            finally:
                db.close()

    def archive(self, entries):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w:gz") as tar:
            for name, kind in entries:
                member = tarfile.TarInfo(name)
                member.type = kind
                if kind == tarfile.REGTYPE:
                    member.size = 3
                    tar.addfile(member, io.BytesIO(b"abc"))
                else:
                    member.linkname = "/etc/passwd"
                    tar.addfile(member)
        stream.seek(0)
        return stream

    def test_recovery_extraction_accepts_only_regular_relative_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            webui.extract_stream(self.archive([("rootfs/example", tarfile.REGTYPE),
                                              ("recovery.json", tarfile.REGTYPE)]), root)
            self.assertEqual((root / "rootfs/example").read_bytes(), b"abc")

    def test_recovery_rejects_traversal_links_duplicates_and_unknown_roots(self):
        for entries in (
            [("rootfs/../bad", tarfile.REGTYPE)],
            [("/rootfs/bad", tarfile.REGTYPE)],
            [("rootfs/bad", tarfile.SYMTYPE)],
            [("outside.txt", tarfile.REGTYPE)],
            [("rootfs/a", tarfile.REGTYPE), ("rootfs/a", tarfile.REGTYPE)],
        ):
            with self.subTest(entries=entries), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(RuntimeError):
                    webui.extract_stream(self.archive(entries), Path(tmp))

    def test_file_fingerprint_detects_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "data"; p.write_bytes(b"a")
            old = webui.fingerprint([p])
            p.write_bytes(b"bigger")
            self.assertNotEqual(webui.fingerprint([p]), old)

    def test_external_backend_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "env"
            p.write_text(f"DATA_DIR={webui.ROOT}/data\nVECTOR_DB=qdrant\n")
            with self.assertRaisesRegex(RuntimeError, "unsupported WebUI backend"):
                webui.selected_env(p)


class MagazynIntegrationTests(unittest.TestCase):
    def fixture(self, tree):
        rootfs = tree / "rootfs"
        app = webui.MAG_ROOT / "releases/fixture/apps/magazyn"
        def write(path, content):
            dest = rootfs / path.relative_to("/")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content)
            return dest
        write(webui.MAG_UNIT, "[Service]\n")
        write(webui.MAG_DROP, "\n".join(("[Service]", f"WorkingDirectory={app}",
              f'Environment="PYTHONPATH={app}"', f"EnvironmentFile={webui.MAG_VERIFIER}")) + "\n")
        write(webui.MAG_DROP.parent / "99-existing.conf", "[Service]\n")
        key = "a" * 64  # synthetic only
        write(webui.MAG_VERIFIER, "MAGAZYN_OPENWEBUI_READ_TOKEN_SHA256=" +
              hashlib.sha256(key.encode()).hexdigest() + "\n")
        write(app / "magazyn/server.py", "# synthetic fixture\n")
        write(app / "requirements.txt", "fastapi\n")
        paths = webui.magazyn_sources(rootfs)
        manifest = {"magazyn_integration": True, "files": [
            {"path": p.relative_to(tree).as_posix(), "mode": "0o600"} for p in paths]}
        c = {"info": {"id": webui.MAG_ID}, "auth_type": "bearer",
             "url": "http://127.0.0.1:18765", "key": key, "forward_cookies": False,
             "config": {"enable": True, "access_grants": [{"permission": "read"}]}}
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("create table config (key text, value text)")
        db.execute("insert into config values (?,?)", ("tool_server.connections", json.dumps([c])))
        return db, manifest, c

    def test_scoped_files_and_credential_pair_are_validated_without_returning_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            db, manifest, c = self.fixture(tree)
            result = webui.validate_magazyn(tree, manifest, db)
            self.assertTrue(result["credential_pair_matches"])
            self.assertEqual(result["files"], 6)
            self.assertEqual(result["release_files"], 2)
            safe = dict(c); safe.pop("key")
            expected = hashlib.sha256(json.dumps([safe], sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
            self.assertEqual(result["connector_config_sha256_without_magazyn_key"], expected)
            self.assertNotIn(c["key"], json.dumps(result))
            self.assertNotIn(hashlib.sha256(c["key"].encode()).hexdigest(), json.dumps(result))
            self.assertIsNone(webui.validate_magazyn(tree, {}, db))  # legacy result unchanged

    def test_new_reva_scope_digest_excludes_custom_headers(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            db, manifest, c = self.fixture(tree)
            manifest["reva_integration"] = {"fixture": True}
            reva = {"info":{"id":"reva-ghidra"},"headers":{"X-API-Key":"c"*64}}
            def result():
                db.execute("update config set value=?",(json.dumps([c,reva]),))
                return webui.validate_magazyn(tree,manifest,db)
            first=result()
            reva["headers"]["X-API-Key"]="d"*64
            self.assertEqual(first,result())
            reva["info"]["name"]="changed nonsecret metadata"
            self.assertNotEqual(first,result())

    def test_mismatched_credential_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            db, manifest, c = self.fixture(tree)
            c["key"] = "b" * 64
            db.execute("update config set value=?", (json.dumps([c]),))
            with self.assertRaisesRegex(RuntimeError, "credential pair mismatch"):
                webui.validate_magazyn(tree, manifest, db)

    def test_partial_configuration_and_missing_release_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            db, manifest, _ = self.fixture(tree)
            (tree / "rootfs" / webui.MAG_VERIFIER.relative_to("/")).unlink()
            with self.assertRaisesRegex(RuntimeError, "partial Magazyn"):
                webui.validate_magazyn(tree, manifest, db)
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            db, manifest, _ = self.fixture(tree)
            (tree / "rootfs" / (webui.MAG_ROOT / "releases/fixture/apps/magazyn/magazyn/server.py").relative_to("/")).unlink()
            with self.assertRaisesRegex(RuntimeError, "release missing"):
                webui.validate_magazyn(tree, manifest, db)

    def test_missing_manifest_scope_and_unsafe_verifier_mode_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            db, manifest, _ = self.fixture(tree)
            with self.assertRaisesRegex(RuntimeError, "inconsistent"):
                webui.validate_magazyn(tree, {**manifest, "magazyn_integration": False}, db)
            for row in manifest["files"]:
                if row["path"].endswith("openwebui-read.env"):
                    row["mode"] = "0o644"
            with self.assertRaisesRegex(RuntimeError, "verifier recovery mode"):
                webui.validate_magazyn(tree, manifest, db)

    def test_no_integration_legacy_and_new(self):
        with tempfile.TemporaryDirectory() as tmp, sqlite3.connect(":memory:") as db:
            db.execute("create table config (key text, value text)")
            db.execute("insert into config values (?,?)", ("tool_server.connections", "[]"))
            self.assertEqual(webui.magazyn_sources(Path(tmp) / "rootfs"), [])
            self.assertIsNone(webui.validate_magazyn(Path(tmp), {"magazyn_integration": False}, db))


class EnvelopeTests(unittest.TestCase):
    def fixture(self, path):
        p = path / webui.PUBLIC
        p.write_text(recipients.ACTIVE_YUBIKEY_RECIPIENTS[0] + "\n")
        b = path / webui.BUNDLE
        b.write_bytes(b"age-encryption.org/v1\nsynthetic envelope fixture\n")
        (path / "config.tar.gz").write_bytes(b"synthetic config")
        return {"schema": 1, "encryption": {"format": "age", **recipients.yubikey_metadata(p)},
                "bundle": {"name": b.name, "bytes": b.stat().st_size, "sha256": webui.file_sha256(b)},
                "public_recipients": {"name": p.name, "sha256": webui.file_sha256(p)},
                "plaintext_written_to_nas": False, "plaintext_tar_created": False,
                "source_validation": {"status": "PASS"}, "external_decrypt_required": True}

    def test_envelope_checks_integrity_and_keeps_decrypt_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp); m = self.fixture(p)
            result = webui.verify_bundle(p, m)
            self.assertTrue(result["ciphertext_verified"])
            self.assertTrue(result["external_decrypt_required"])
            (p / webui.BUNDLE).write_bytes(b"corrupted")
            with self.assertRaisesRegex(RuntimeError, "integrity"):
                webui.verify_bundle(p, m)

    def test_envelope_refuses_unexpected_plaintext_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp); m = self.fixture(p)
            (p / "webui.db").write_bytes(b"synthetic only")
            with self.assertRaisesRegex(RuntimeError, "unexpected files"):
                webui.verify_bundle(p, m)

    def test_new_platform_schema_requires_webui_and_legacy_still_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "AI_Platform"; p.mkdir()
            snap = p / "Platform/config/snapshots/manual/test"; snap.mkdir(parents=True)
            meta = self.fixture(snap)
            md = p / "Platform/manifests/manual/test"
            archive = snap / "config.tar.gz"
            m = {"status": "COMPLETE", "backup_id": "test", "domain": "PlatformConfig",
                 "manifest_schema_version": 2, "secrets_included": False,
                 "snapshot": {"archive_path": archive.relative_to(p).as_posix(),
                              "bytes": archive.stat().st_size, "sha256": webui.file_sha256(archive)},
                 "files": [], "open_webui": meta}
            domains.write_manifest_set(md, m)
            self.assertTrue(domains.verify(md)["open_webui"]["external_decrypt_required"])
            def replace_manifest():
                f = md / "manifest.json"; f.write_text(json.dumps(m))
                (md / "manifest.sha256").write_text(webui.file_sha256(f) + "  manifest.json\n")
            del m["open_webui"]; replace_manifest()
            with self.assertRaisesRegex(RuntimeError, "encrypted WebUI scope missing"):
                domains.verify(md)
            m["manifest_schema_version"] = 1; replace_manifest()
            self.assertEqual(domains.verify(md)["status"], "PASS")


if __name__ == "__main__":
    unittest.main()

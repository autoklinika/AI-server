"""Synthetic regressions for Open Terminal in the existing encrypted Stage K."""
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/stage-k"))
import k3_openwebui as k


class OpenTerminalBackupTests(unittest.TestCase):
    def fixture(self, tree):
        base = tree / "rootfs" / k.OT_ROOT.relative_to("/")
        machines = []
        for i, (role, scope, port, machine) in enumerate(k.OT_ROLES):
            role_root = base / role
            (role_root / "workspace" / "empty").mkdir(parents=True, mode=0o700)
            role_root.chmod(0o700)
            (role_root / "workspace").chmod(0o700)
            key = chr(97+i)*64  # synthetic only
            env = role_root / "terminal.env"
            env.write_text("OPEN_TERMINAL_API_KEY="+key+"\n")
            env.chmod(0o600)
            (role_root / "workspace" / "result.csv").write_text("value\n20\n")
            grants = [] if role=="admin" else [{"principal_type":"group","principal_id":"synthetic-group","permission":"read"}]
            machines.append({"id":machine,"name":"Open Terminal - "+("Administrator" if role=="admin" else "Warsztat"),
                  "enabled":True,"url":f"http://127.0.0.1:{port}","path":"/openapi.json","key":key,
                  "auth_type":"bearer","forward_cookies":False,"server_type":"terminal",
                  "config":{"chat_uploads":"filesystem","working_directory_context":True,
                            "user_shell_tools":"auto","access_grants":grants}})
        files, dirs, counts = k.ot_inventory(tree/"rootfs")
        manifest = {"open_terminal_integration":{"recipe":k.ot_spec(),"directories":dirs},
                    "files":[{"path":f.relative_to(tree).as_posix(),"mode":oct(f.stat().st_mode&0o777)} for f in files]}
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("create table config (key text,value text)")
        db.execute('create table "group" (id text,name text)')
        db.execute('insert into "group" values (?,?)',("synthetic-group","Warsztat"))
        for key,val in {"machines.connections":machines,"code_interpreter.enable":False,
                        "code_execution.enable":False}.items():
            db.execute("insert into config values (?,?)",(key,json.dumps(val)))
        return base,manifest,db,machines

    def test_roundtrip_recipe_credentials_and_empty_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree=Path(tmp)
            base,m,db,ms=self.fixture(tree)
            (base/"admin/workspace/empty").rmdir()  # file-only archive
            res=k.validate_ot(tree,m,db)
            self.assertTrue((base/"admin/workspace/empty").is_dir())
            self.assertTrue(res["credential_pairs_match"] and res["native_acl_validated"])
            self.assertEqual(res["workspace"]["admin"]["workspace_files"],1)
            self.assertEqual(res["workspace"]["workshop"]["workspace_directories"],2)
            self.assertNotIn(ms[0]["key"],json.dumps(res))
            self.assertNotIn(ms[1]["key"],json.dumps(res))
            self.assertEqual(res["recovery_restart_policy"],"unless-stopped")

    def test_qemu_recipe_preserves_workshop_and_requires_exact_archive(self):
        old = k.ot_spec()
        new = k.ot_spec(True)
        self.assertEqual(new["instances"][1], old["instances"][1])
        self.assertEqual(new["instances"][0]["docker_run"][:-1], old["instances"][0]["docker_run"][:-1])
        self.assertEqual(new["instances"][0]["docker_run"][-1], k.OT_QEMU_IMAGE)
        self.assertEqual(new["admin_image_archive"], k.OT_QEMU_ARCHIVE.as_posix())
        self.assertNotIn("admin_image", old)
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            base, manifest, db, _ = self.fixture(tree)
            manifest["open_terminal_integration"]["recipe"] = new
            with self.assertRaises(RuntimeError):
                k.validate_ot(tree, manifest, db)
            archive = tree / k.OT_QEMU_ARCHIVE
            archive.parent.mkdir(parents=True)
            archive.write_bytes(b"synthetic archive; validated separately")
            manifest["files"].append({"path": k.OT_QEMU_ARCHIVE.as_posix(), "mode": "0o600"})
            with patch.object(k, "reva_validate_image") as validate:
                result = k.validate_ot(tree, manifest, db)
                validate.assert_called_once_with(archive, expected_image=k.OT_QEMU_IMAGE)
            self.assertTrue(result["admin_image_archive_validated"])
            self.assertEqual(result["admin_image"], k.OT_QEMU_IMAGE)
            with patch.object(k, "reva_validate_image", side_effect=RuntimeError("invalid digest")):
                with self.assertRaisesRegex(RuntimeError, "invalid digest"):
                    k.validate_ot(tree, manifest, db)
            manifest["files"][-1]["mode"] = "0o644"
            with self.assertRaises(RuntimeError):
                k.validate_ot(tree, manifest, db)

    def test_legacy_recipe_refuses_unrecorded_qemu_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            base, manifest, db, _ = self.fixture(tree)
            archive = tree / k.OT_QEMU_ARCHIVE
            archive.parent.mkdir(parents=True)
            archive.write_bytes(b"unexpected archive")
            with self.assertRaises(RuntimeError):
                k.validate_ot(tree, manifest, db)

    def test_qemu_capture_archives_only_custom_admin_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            with patch.object(k, "OT_ROOT", tree), patch.object(k, "ot_recipe", return_value=k.ot_spec()), \
                    patch.object(k.subprocess, "run") as run:
                k.ot_save_admin_image(tree)
                run.assert_not_called()
            with patch.object(k, "OT_ROOT", tree), patch.object(k, "ot_recipe", return_value=k.ot_spec(True)), \
                    patch.object(k, "ot_idle_gate"), patch.object(k.subprocess, "check_output", return_value="1"), \
                    patch.object(k.shutil, "disk_usage", return_value=MagicMock(free=2**40)), \
                    patch.object(k.subprocess, "run") as run:
                run.side_effect = lambda cmd, **kwargs: Path(cmd[-2]).write_bytes(b"fixture")
                k.ot_save_admin_image(tree)
                self.assertEqual(run.call_args.args[0],
                                 ["docker", "image", "save", "--output", str(tree/k.OT_QEMU_ARCHIVE), k.OT_QEMU_IMAGE])
                self.assertEqual((tree/k.OT_QEMU_ARCHIVE).stat().st_mode & 0o777, 0o600)

    def test_bad_key_or_acl_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree=Path(tmp)
            base,m,db,ms=self.fixture(tree)
            for change in ("key","acl"):
                with self.subTest(change=change):
                    bad=json.loads(json.dumps(ms))
                    if change=="key":bad[1]["key"]="c"*64
                    else:bad[0]["config"]["access_grants"]=[{"principal_type":"user","principal_id":"*","permission":"read"}]
                    db.execute("update config set value=? where key='machines.connections'",(json.dumps(bad),))
                    with self.assertRaises(RuntimeError):k.validate_ot(tree,m,db)

    def test_legacy_and_missing_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree=Path(tmp)
            self.assertIsNone(k.validate_ot(tree,{},None))
            base,m,db,ms=self.fixture(tree)
            with self.assertRaises(RuntimeError):k.validate_ot(tree,{},db)

    def test_symlink_hardlink_and_budget_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree=Path(tmp)
            base,m,db,ms=self.fixture(tree)
            ws=base/"workshop/workspace"
            link=ws/"unsafe"
            link.symlink_to(ws/"result.csv")
            with self.assertRaises(RuntimeError):k.ot_inventory(tree/"rootfs")
            link.unlink()
            link.hardlink_to(ws/"result.csv")
            with self.assertRaises(RuntimeError):k.ot_inventory(tree/"rootfs")
            link.unlink()
            with patch.object(k,"OT_MAX_BYTES",1):
                with self.assertRaises(RuntimeError):k.ot_inventory(tree/"rootfs")
            with patch.object(k,"OT_MAX_ENTRIES",1):
                with self.assertRaises(RuntimeError):k.ot_inventory(tree/"rootfs")

    def test_recipe_directory_and_mode_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree=Path(tmp)
            base,m,db,ms=self.fixture(tree)
            bad=json.loads(json.dumps(m))
            bad["open_terminal_integration"]["recipe"]["instances"][0]["docker_run"].append("--privileged")
            with self.assertRaises(RuntimeError):k.validate_ot(tree,bad,db)
            bad=json.loads(json.dumps(m))
            bad["open_terminal_integration"]["directories"]["admin/workspace/../../../escape"]="0o700"
            with self.assertRaises(RuntimeError):k.validate_ot(tree,bad,db)
            bad=json.loads(json.dumps(m))
            bad["files"][0]["mode"]="0o644"
            with self.assertRaises(RuntimeError):k.validate_ot(tree,bad,db)

    def test_stop_and_restart_on_capture_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            running={"ai-open-terminal-admin":True,"ai-open-terminal-workshop":False}
            cmds=[]
            def run(args,**kwargs):
                cmds.append(args[:])
                running[args[-1]]=args[1]=="start"
            opener=MagicMock()
            opener.open.return_value.__enter__.return_value.status=200
            with patch.object(k,"OT_ROOT",Path(tmp)),patch.object(k,"ot_inventory"),patch.object(k,"ot_recipe"),patch.object(k,"ot_idle_gate"),patch.object(k,"ot_inspect",side_effect=lambda n,f:running[n]),patch.object(k.subprocess,"run",side_effect=run),patch.object(k.urllib.request,"build_opener",return_value=opener):
                with self.assertRaisesRegex(RuntimeError,"synthetic capture failure"):
                    with k.ot_quiesced():
                        self.assertFalse(any(running.values()))
                        raise RuntimeError("synthetic capture failure")
                self.assertEqual(running,{"ai-open-terminal-admin":True,"ai-open-terminal-workshop":False})
                self.assertEqual([x[1] for x in cmds],["stop","start"])
                self.assertTrue(all(x[-1]=="ai-open-terminal-admin" for x in cmds))

    def test_busy_gate_no_stop(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(k,"OT_ROOT",Path(tmp)),patch.object(k,"ot_inventory"),patch.object(k,"ot_recipe"),patch.object(k,"ot_idle_gate",side_effect=RuntimeError("busy")),patch.object(k.subprocess,"run") as run:
                with self.assertRaisesRegex(RuntimeError,"busy"):
                    with k.ot_quiesced():pass
                run.assert_not_called()


if __name__=="__main__":
    unittest.main()

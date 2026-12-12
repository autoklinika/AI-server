import hashlib
import io
import json
from pathlib import Path
import sqlite3
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"deploy/stage-k"))
import k3_openwebui as k


class RevaBackupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tree = Path(self.tmp.name)
        self.base = self.tree/"rootfs"/k.REVA_ROOT.relative_to("/")
        for rel in ("runtime/python", "private", "workspace/project/ReVaTriCoreProbe.rep/user", "recovery"):
            (self.base/rel).mkdir(parents=True, mode=0o700)
        for rel in ("runtime","private","workspace"):
            (self.base/rel).chmod(0o700)
        self.fixture = "a"*64
        for rel, data in {"runtime/start-reva.py":"# fixture", "runtime/reva.properties":"fixture",
                          "workspace/project/ReVaTriCoreProbe.gpr":"fixture",
                          "private/api-key":self.fixture+"\n"}.items():
            (self.base/rel).write_text(data)
        (self.base/"private/api-key").chmod(0o600)
        layer = b"synthetic-image-layer"
        digest = hashlib.sha256(layer).hexdigest()
        config = json.dumps({"rootfs":{"diff_ids":["sha256:"+digest]}}).encode()
        def desc(data,kind):
            return {"mediaType":kind,"size":len(data),"digest":"sha256:"+hashlib.sha256(data).hexdigest()}
        layer_desc=desc(layer,"application/vnd.oci.image.layer.v1.tar")
        config_desc=desc(config,"application/vnd.oci.image.config.v1+json")
        oci=json.dumps({"schemaVersion":2,"config":config_desc,"layers":[layer_desc]}).encode()
        image_desc=desc(oci,"application/vnd.oci.image.manifest.v1+json")
        ident=image_desc["digest"]
        self.addCleanup(patch.stopall)
        patch.object(k,"REVA_IMAGE",ident).start()
        (self.base/"runtime/image.lock").write_text(k.REVA_IMAGE+"\n")
        self.image = self.base/"recovery/image.tar"
        self.layer_name="blobs/sha256/"+digest
        config_name="blobs/sha256/"+config_desc["digest"].split(":")[1]
        image_name="blobs/sha256/"+ident.split(":")[1]
        with tarfile.open(self.image,"w") as tar:
            for name,data in {"manifest.json":json.dumps([{"Config":config_name,"Layers":[self.layer_name]}]).encode(),
                              "oci-layout":b'{"imageLayoutVersion":"1.0.0"}',
                              "index.json":json.dumps({"schemaVersion":2,"manifests":[image_desc]}).encode(),
                              image_name:oci,config_name:config,self.layer_name:layer}.items():
                m=tarfile.TarInfo(name)
                m.size=len(data)
                tar.addfile(m,io.BytesIO(data))
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.execute("create table config(key text, value text)")
        self.connection = {"info":{"id":"reva-ghidra"}, "type":"mcp", "url":k.REVA_URL,
                           "auth_type":"none", "forward_cookies":False,
                           "headers":{"X-API-Key":self.fixture},
                           "config":{"enable":True,"access_grants":[],
                                     "function_name_filter_list":",".join(sorted(k.REVA_TOOLS))}}
        self.conn.execute("insert into config values(?,?)",("tool_server.connections",json.dumps([self.connection])))
        files,dirs,_=k.reva_inventory(self.tree/"rootfs")
        self.manifest={"reva_integration":{"recipe":k.reva_spec(),"directories":dirs},
                       "files":[{"path":f.relative_to(self.tree).as_posix(),"mode":"0o600"} for f in files+[self.image]]}

    def update(self):
        self.conn.execute("update config set value=?",(json.dumps([self.connection]),))

    def test_roundtrip_metadata(self):
        (self.base/"workspace/project/ReVaTriCoreProbe.rep/user").rmdir()
        result=k.validate_reva(self.tree,self.manifest,self.conn)
        self.assertTrue(result["image_archive_validated"] and result["native_acl_validated"])
        self.assertTrue((self.base/"workspace/project/ReVaTriCoreProbe.rep/user").is_dir())
        self.assertNotIn(self.fixture,json.dumps(result))

    def test_key_and_acl_mismatch(self):
        self.connection["headers"]["X-API-Key"]="b"*64
        self.update()
        with self.assertRaises(RuntimeError):
            k.validate_reva(self.tree,self.manifest,self.conn)
        self.connection["headers"]["X-API-Key"]=self.fixture
        self.connection["config"]["access_grants"]=[{"permission":"read"}]
        self.update()
        with self.assertRaises(RuntimeError):
            k.validate_reva(self.tree,self.manifest,self.conn)

    def test_filter_mismatch(self):
        self.connection["config"]["function_name_filter_list"]+=",rename-function"
        self.update()
        with self.assertRaises(RuntimeError):
            k.validate_reva(self.tree,self.manifest,self.conn)

    def test_lock_and_symlink_refused(self):
        lock=self.base/"workspace/project/ReVaTriCoreProbe.lock"
        lock.touch()
        with self.assertRaises(RuntimeError):
            k.reva_inventory(self.tree/"rootfs")
        lock.unlink()
        (self.base/"runtime/unsafe").symlink_to(self.base/"private")
        with self.assertRaises(RuntimeError):
            k.reva_inventory(self.tree/"rootfs")

    def test_image_wrong_id(self):
        with patch.object(k,"REVA_IMAGE","sha256:"+"f"*64):
            with self.assertRaises(RuntimeError):
                k.reva_validate_image(self.image)

    def test_native_image_validator_accepts_only_explicit_expected_id(self):
        k.reva_validate_image(self.image, expected_image=k.REVA_IMAGE)
        with self.assertRaises(RuntimeError):
            k.reva_validate_image(self.image, expected_image="sha256:"+"f"*64)

    def test_old_snapshot_unchanged(self):
        self.assertIsNone(k.validate_reva(self.tree,{},self.conn))

    def test_quiesce_restarts_after_capture_error(self):
        calls=[]
        state={"running":True}
        def inspect(name,field):
            return {".State.Running":state["running"],".State.ExitCode":0,".State.OOMKilled":False}[field]
        def run(cmd,**kwargs):
            calls.append(cmd[1])
            state["running"]=cmd[1]=="start"
        opener=MagicMock()
        opener.open.side_effect=k.urllib.error.HTTPError(k.REVA_URL,401,"unauthorized",None,None)
        with patch.object(k,"REVA_ROOT",self.base), patch.object(k,"reva_recipe"), \
             patch.object(k,"ot_idle_gate"), patch.object(k,"reva_inventory"), \
             patch.object(k,"ot_inspect",side_effect=inspect), patch.object(k.subprocess,"run",side_effect=run), \
             patch.object(k.urllib.request,"build_opener",return_value=opener):
            with self.assertRaisesRegex(RuntimeError,"fixture failure"):
                with k.reva_quiesced():
                    raise RuntimeError("fixture failure")
        self.assertEqual(calls,["stop","start"])
        self.assertTrue(state["running"])


if __name__=="__main__":
    unittest.main()


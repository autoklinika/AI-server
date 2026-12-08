"""Regression coverage for the native-runtime K3 configuration and encrypted manifest."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/stage-k"))
import k3_domains as domains
import k3_recipients as recipients
import k3_secrets_verify as secrets
import restore_validate as restore

OLD_SOURCES = (
    "/etc/ai-bridge/ai-bridge.env",
    "/etc/ai-gateway/ai-gateway.env",
    "/srv/ai-data/hermes/.env",
    "/srv/ai-data/hermes/auth.json",
    "/etc/ai-platform/stage-k/globalnas.credentials",
)
NEW_SOURCES = ("/etc/ai-gateway/direct-v2.env", "/etc/ai-platform/llama/native-api-key")


class NativeConfigTests(unittest.TestCase):
    def test_native_config_complete_and_no_secret_names(self):
        with tempfile.TemporaryDirectory() as td:
            paths=tuple(str(Path(td)/f"config{i}") for i in range(12))
            for p in paths: Path(p).write_text("synthetic\n")
            with patch.object(domains,"PLATFORM_CONFIG_PATHS",()), patch.object(domains,"NATIVE_CONFIG_PATHS",paths):
                self.assertEqual(set(domains.platform_config_sources()),{Path(p) for p in paths})
                Path(paths[3]).unlink()
                with self.assertRaisesRegex(RuntimeError,"required native config"):
                    domains.platform_config_sources()
                Path(paths[3]).symlink_to(paths[0])
                with self.assertRaisesRegex(RuntimeError,"required native config"):
                    domains.platform_config_sources()

    def test_legacy_config_without_native_installation(self):
        with tempfile.TemporaryDirectory() as td:
            paths=tuple(str(Path(td)/f"missing{i}") for i in range(12))
            with patch.object(domains,"PLATFORM_CONFIG_PATHS",()), patch.object(domains,"NATIVE_CONFIG_PATHS",paths):
                self.assertEqual(domains.platform_config_sources(),[])

    def test_secret_names_explicitly_excluded(self):
        for p in NEW_SOURCES:
            self.assertTrue(domains.is_secret_like(Path(p)))
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"native-api-key";p.write_text("synthetic")
            with patch.object(domains,"PLATFORM_CONFIG_PATHS",(str(p),)),patch.object(domains,"NATIVE_CONFIG_PATHS",()):
                with self.assertRaisesRegex(RuntimeError,"secret-like platform config refused"):
                    domains.platform_config_sources()


class NativeSecretManifestTests(unittest.TestCase):
    def verify_fixture(self,schema,paths,mode="0o600"):
        # Synthetic envelope tests verifier behavior only, not encryption.
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);bundle=p/"secrets.tar.gz.age"
            bundle.write_bytes(b"age-encryption.org/v1\nsynthetic test fixture\n")
            r=p/"recipients.txt";r.write_text(recipients.ACTIVE_YUBIKEY_RECIPIENTS[0]+"\n")
            m={"manifest_schema_version":schema,"status":"COMPLETE","domain":"PlatformSecrets","backup_id":"test",
               "encryption":{"format":"age",**recipients.yubikey_metadata(r,require_active=True),
                             "private_key_stored_on_ai_server":False,"private_key_stored_on_nas":False},
               "bundle":{"path":bundle.name,"bytes":bundle.stat().st_size,"sha256":secrets.sha256(bundle)},
               "sources":[{"path":x,"type":"file","mode":mode if x in NEW_SOURCES else "0o600","bytes":42} for x in paths],
               "plaintext_written_to_nas":False,"plaintext_temp_bundle_created":False}
            mp=p/"manifest.json";mp.write_text(json.dumps(m))
            (p/"manifest.sha256").write_text(secrets.sha256(mp)+"  manifest.json\n")
            (p/"COMPLETE").write_text("test\n")
            return secrets.verify(p)

    def test_historical_schema_two_compatible(self):
        self.assertEqual(self.verify_fixture(2,OLD_SOURCES)["status"],"PASS")

    def test_schema_three_complete(self):
        self.assertEqual(self.verify_fixture(3,OLD_SOURCES+NEW_SOURCES)["status"],"PASS")

    def test_schema_three_missing_or_duplicate_rejected(self):
        for paths in (OLD_SOURCES,OLD_SOURCES+NEW_SOURCES[:1],OLD_SOURCES+NEW_SOURCES+NEW_SOURCES[:1]):
            with self.assertRaisesRegex(RuntimeError,"native secret not represented"):
                self.verify_fixture(3,paths)

    def test_schema_three_unsafe_permissions_rejected(self):
        with self.assertRaisesRegex(RuntimeError,"invalid native secret metadata"):
            self.verify_fixture(3,OLD_SOURCES+NEW_SOURCES,mode="0o644")


class NativeRestoreRuntimeTests(unittest.TestCase):
    def test_selects_installed_native_runtime_and_model(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            src=p/"src"
            (src/"ai_bridge/ollama").mkdir(parents=True)
            (src/"ai_bridge/ollama/client.py").touch()
            registry=p/"models.json"
            registry.write_text(json.dumps({"schema_version":1,
                "models":{restore.DIRECT_V2_RESTORE_MODEL:{"enabled":True,
                "kind":"chat","native_id":"DIRECT-QWEN4"}}}))
            with patch.object(restore,"DIRECT_V2_SOURCE",src), patch.object(restore,"DIRECT_V2_MODELS",registry), patch.object(restore,"production_bge_acceptance",return_value="true"):
                env=restore.restore_env(port=54321,user="synthetic",database="isolated",
                    objects=p/"objects",qdrant_url="http://127.0.0.1:54322")
                self.assertEqual(env["PYTHONPATH"],str(src))
                self.assertEqual(env["AI_BRIDGE_OLLAMA_MODEL"],restore.DIRECT_V2_RESTORE_MODEL)
                self.assertEqual(env[restore.BGE_ACCEPTANCE_KEY],"true")
                self.assertEqual(env["AI_BRIDGE_GATEWAY_URL"],"http://127.0.0.1:11435")
                self.assertTrue(env["AI_BRIDGE_DATABASE_URL"].endswith(":54321/isolated"))
                self.assertEqual(env["AI_BRIDGE_KNOWLEDGE_QDRANT_URL"],"http://127.0.0.1:54322")

    def test_incomplete_or_unapproved_native_installation_fails(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            src=p/"src"
            registry=p/"models.json"
            (src/"ai_bridge/ollama").mkdir(parents=True)
            (src/"ai_bridge/ollama/client.py").touch()
            with patch.object(restore,"DIRECT_V2_SOURCE",src), patch.object(restore,"DIRECT_V2_MODELS",registry):
                with self.assertRaisesRegex(RuntimeError,"incomplete DIRECT-V2"):
                    restore.restore_runtime()
                registry.write_text(json.dumps({"schema_version":1,"models":{}}))
                with self.assertRaisesRegex(RuntimeError,"approved DIRECT-V2"):
                    restore.restore_runtime()

    def test_legacy_restore_unchanged_without_native_installation(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            with patch.object(restore,"DIRECT_V2_SOURCE",p/"missing"), patch.object(restore,"DIRECT_V2_MODELS",p/"models.json"), patch.object(restore,"active_release",lambda:p/"legacy"):
                self.assertEqual(restore.restore_runtime(),(p/"legacy/services/ai-bridge/src",None))


class NativeBGEAcceptanceTests(unittest.TestCase):
    def test_explicit_live_acceptance_and_no_other_environment_export(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            proc=root/"123"
            proc.mkdir()
            (proc/"environ").write_bytes(
                restore.BGE_ACCEPTANCE_KEY.encode()+b"=true\0OTHER=synthetic\0")
            with patch.object(restore,"GATEWAY_PROC_ROOT",root), patch.object(
                    restore,"gateway_identity",return_value=(123,"100")):
                self.assertEqual(restore.production_bge_acceptance(),"true")

    def test_missing_false_and_duplicate_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            proc=root/"123"
            proc.mkdir()
            key=restore.BGE_ACCEPTANCE_KEY.encode()
            with patch.object(restore,"GATEWAY_PROC_ROOT",root), patch.object(
                    restore,"gateway_identity",return_value=(123,"100")):
                for raw in (b"",key+b"=false\0",key+b"=true\0"+key+b"=true\0"):
                    (proc/"environ").write_bytes(raw)
                    with self.assertRaisesRegex(RuntimeError,"numerical acceptance not confirmed"):
                        restore.production_bge_acceptance()

    def test_gateway_restart_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            proc=root/"123"
            proc.mkdir()
            (proc/"environ").write_bytes(restore.BGE_ACCEPTANCE_KEY.encode()+b"=true\0")
            with patch.object(restore,"GATEWAY_PROC_ROOT",root), patch.object(
                    restore,"gateway_identity",side_effect=[(123,"100"),(123,"200")]):
                with self.assertRaisesRegex(RuntimeError,"Gateway changed"):
                    restore.production_bge_acceptance()

    def test_unavailable_gateway_rejected(self):
        with patch.object(restore,"run",return_value="ActiveState=inactive\nMainPID=0\nExecMainStartTimestampMonotonic=0\n"):
            with self.assertRaisesRegex(RuntimeError,"Gateway is not running"):
                restore.gateway_identity()

    def test_restore_does_not_invent_acceptance(self):
        with patch.object(restore,"restore_runtime",return_value=(Path("/synthetic/src"),"synthetic")), patch.object(
                restore,"production_bge_acceptance",side_effect=RuntimeError("not accepted")):
            with self.assertRaisesRegex(RuntimeError,"not accepted"):
                restore.restore_env(port=54321,user="synthetic",database="isolated",
                    objects=Path("/synthetic/objects"),qdrant_url="http://127.0.0.1:54322")


if __name__=="__main__":
    unittest.main()

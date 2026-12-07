import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import httpx
from ai_bridge.settings import Settings
from ai_bridge.gateway import app as gateway
from ai_bridge.gateway import residency as module
from ai_bridge.gateway import scheduler as sched
from ai_bridge.gateway.jobs import JobLifecycle
from ai_bridge.gateway.resource_leases import ResourceLeaseRegistry

Q="DIRECT-QWEN4"; E="DIRECT-BGE"; W="DIRECT-WVC"
PUBLIC="qwen4:35b-a3b-q4-k-m-64k"

class Rig:
    def __init__(self, path):
        self.path=path
        self.model=None
        self.events=[]
        self.child=(456,"first")
        self.slot=True
        self.slot_supported=True
        self.failed_inventory=False
        self.fail_unload=False
        self.power=False
        self.stream_mode="normal"

    async def transport(self, request):
        path=request.url.path
        body=json.loads(request.content) if request.content else {}
        if path=="/models":
            return httpx.Response(200,json={"data":[{"id":n,"status":{"value":"loaded" if self.model==n else "unloaded","failed":self.failed_inventory and n==Q}} for n in (Q,E,W)]})
        if path=="/models/load":
            assert self.model is None
            self.model=body["model"];self.events.append(("load",self.model))
            return httpx.Response(200)
        if path=="/models/unload":
            assert self.model==body["model"]
            self.events.append(("unload",self.model))
            if self.fail_unload:return httpx.Response(500)
            self.model=None
            return httpx.Response(200)
        if path=="/slots":
            assert request.url.params["model"]==self.model
            self.events.append(("slot",self.model))
            if not self.slot_supported:return httpx.Response(404)
            return httpx.Response(200,json=[{"id":0,"is_processing":not self.slot}])
        if path=="/v1/embeddings":
            assert self.model==body["model"]==E
            self.events.append(("request",E))
            if self.stream_mode=="http-error":return httpx.Response(500)
            n=len(body["input"]) if isinstance(body["input"],list) else 1
            rows=[{"index":i,"embedding":[0.25]*1024} for i in range(n)]
            if self.stream_mode=="malformed": rows[0]["embedding"]=[0.25]
            return httpx.Response(200,json={"model":E,"data":rows})
        if path=="/v1/chat/completions":
            assert self.model==body["model"]
            self.events.append(("request",self.model))
            if self.stream_mode=="http-error":return httpx.Response(500)
            if body.get("stream"):
                event={"model":self.model,"choices":[{"delta":{"content":"OK"},"finish_reason":"stop"}]}
                raw=("data: "+json.dumps(event)+"\n\n").encode()
                if self.stream_mode!="eof":raw+=b"data: [DONE]\n\n"
                return httpx.Response(200,content=raw,headers={"content-type":"text/event-stream"})
            return httpx.Response(200,json={"model":self.model,"choices":[{"message":{"role":"assistant","content":"OK"},"finish_reason":"stop"}]})
        raise AssertionError(path)

    async def prove_unloaded(self,*args):
        assert self.model is None and self.path.joinpath("blocked").exists()
        self.events.append(("proof",None))

    def identity(self,*args):
        assert self.model is None
        return 123,"parent"

    def loaded_identity(self,*args):
        assert self.model in (Q,E)
        return self.child

    async def finish(self, successful=True):
        await self.gpu.finish_native(successful=successful)

    def check_warm(self, model=Q):
        assert self.gpu.native_resident==model and not self.gpu.native_active
        assert self.gpu.marker.exists() and self.gpu.release_safe()
        assert self.gpu.snapshot()["native_warm"]
        assert self.gpu.cleanup_evidence["native_models_unloaded"] is False

    def check_cold(self):
        assert self.gpu.native_resident is None and not self.gpu.native_active
        assert not self.gpu.marker.exists() and self.gpu.release_safe()
        assert not self.gpu.snapshot()["native_warm"]

@asynccontextmanager
async def fixture(*,app=False,enabled=True,warm=Q):
    with tempfile.TemporaryDirectory() as td:
        p=Path(td); r=Rig(p)
        with patch.object(module,"router_identity",side_effect=r.identity), patch.object(module,"resident_identity",side_effect=r.loaded_identity), patch.object(module,"wait_unloaded",side_effect=r.prove_unloaded), patch.object(module,"power_failure_active",side_effect=lambda:r.power), patch.object(gateway,"power_failure_active",return_value=False), patch.object(sched,"power_failure_active",return_value=False):
            t=httpx.MockTransport(r.transport)
            if app:
                (p/"key").write_text("f"*32)
                (p/"models.json").write_text(json.dumps({"schema_version":1,"models":{PUBLIC:{"native_id":Q,"kind":"chat","enabled":True},"wvc": {"native_id":W,"kind":"chat","enabled":True},"bge-m3:latest":{"native_id":E,"kind":"embedding","enabled":True,"num_ctx":8192}}}))
                settings=Settings(_env_file=None,gateway_maintenance=False,gateway_native_key_file=p/"key",gateway_native_models=p/"models.json",gateway_gpu_marker=p/"blocked",gateway_gpu_transition_timeout=.3,gateway_vision_radio_enabled=False,gateway_native_keep_warm_model=warm if enabled else None)
                r.app=gateway.create_gateway_app(settings,upstream_transport=t,platform_provider=object())
                async with r.app.router.lifespan_context(r.app):
                    r.gpu=r.app.state.resource_leases.residency
                    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=r.app),base_url="http://fixture") as c:
                        r.client=c
                        yield r
                if r.gpu.state!="blocked":r.check_cold()
            else:
                async with httpx.AsyncClient(transport=t,base_url="http://fixture") as c:
                    r.gpu=module.GPUResidency(c,p/"blocked",timeout=.3,poll=.001,keep_warm_model=warm if enabled else None)
                    yield r

class WarmTests(unittest.IsolatedAsyncioTestCase):
    async def test_same_model_no_load_or_unload(self):
        async with fixture() as r:
            await r.gpu.load_native(Q)
            self.assertFalse(r.gpu.release_safe())
            await r.finish();r.check_warm()
            token=r.gpu.marker.read_bytes()
            await r.gpu.load_native(Q);self.assertFalse(r.gpu.release_safe())
            await r.finish();r.check_warm()
            self.assertEqual(r.gpu.marker.read_bytes(),token)
            self.assertEqual(r.events.count(("load",Q)),1)
            self.assertNotIn(("unload",Q),r.events)
            await r.gpu.unload_native();r.check_cold()

    async def test_switch_to_bge_unloads_first(self):
        async with fixture() as r:
            await r.gpu.load_native(Q);await r.finish();r.check_warm()
            await r.gpu.load_native(E)
            self.assertLess(r.events.index(("proof",None)),r.events.index(("load",E)))
            await r.finish();r.check_cold()

    async def test_vision_handoff(self):
        async with fixture() as r:
            await r.gpu.load_native(Q);await r.finish()
            await r.gpu.enter_vision()
            self.assertEqual(r.gpu.state,"vision")
            self.assertIsNone(r.model)
            self.assertTrue(r.gpu.marker.exists())
            self.assertIn(("proof",None),r.events)
            await r.gpu.leave_vision()
            r.check_cold()

    async def test_cancel_or_failed_request_unloads(self):
        async with fixture() as r:
            await r.gpu.load_native(Q);await r.finish(False);r.check_cold()
            self.assertNotIn(("slot",Q),r.events)

    async def test_missing_slots_falls_back_to_unload(self):
        async with fixture() as r:
            r.slot_supported=False
            await r.gpu.load_native(Q);await r.finish();r.check_cold()

    async def test_busy_slot_falls_back_to_unload(self):
        async with fixture() as r:
            r.slot=False
            await r.gpu.load_native(Q);await r.finish();r.check_cold()

    async def test_power_failure_does_not_keep_model(self):
        async with fixture() as r:
            await r.gpu.load_native(Q);r.power=True
            await r.finish();r.check_cold()

    async def test_changed_child_fails_closed(self):
        async with fixture() as r:
            await r.gpu.load_native(Q);await r.finish()
            r.child=(999,"changed")
            with self.assertRaises(module.ResidencyError):await r.gpu.load_native(Q)
            self.assertTrue(r.gpu.marker.exists());self.assertFalse(r.gpu.release_safe())
            self.assertEqual(r.gpu.state,"blocked")

    async def test_failed_inventory_fails_closed(self):
        async with fixture() as r:
            await r.gpu.load_native(Q);r.failed_inventory=True
            with self.assertRaises(ValueError):await r.finish()
            self.assertTrue(r.gpu.marker.exists());self.assertFalse(r.gpu.release_safe())

    async def test_failed_handoff_retains_fence(self):
        async with fixture() as r:
            await r.gpu.load_native(Q);await r.finish();r.fail_unload=True
            with self.assertRaises(httpx.HTTPStatusError):await r.gpu.enter_vision()
            self.assertTrue(r.gpu.marker.exists());self.assertFalse(r.gpu.release_safe())
            self.assertEqual(r.gpu.state,"blocked")

    async def test_http_and_sse_and_graceful_shutdown(self):
        async with fixture(app=True) as r:
            for stream in (False,True,True):
                resp=await r.client.post("/v1/chat/completions",json={"model":PUBLIC,"messages":[{"role":"user","content":"OK"}],"stream":stream})
                self.assertEqual(resp.status_code,200)
                if stream:self.assertIn("data: [DONE]",resp.text)
                r.check_warm()
                self.assertEqual((await r.app.state.scheduler.snapshot())["active_count"],0)
            self.assertEqual(r.events.count(("load",Q)),1)
            self.assertNotIn(("unload",Q),r.events)
        self.assertIn(("unload",Q),r.events)

    async def test_retired_media_admission_rejected(self):
        async with fixture(app=True) as r:
            for workload in ("media-image", "media-video"):
                response=await r.client.post("/resource/leases",json={"workload":workload,"source":"retirement-test"})
                self.assertEqual(response.status_code,400)
            lease=await r.client.post("/resource/leases",json={"source":"text-test"})
            self.assertEqual(lease.status_code,201)
            lid=lease.json()["lease_id"]
            response=await r.client.post(f"/resource/leases/{lid}/uses",json={"provider":"comfyui-local","capability":"image-generation"})
            self.assertEqual(response.status_code,400)
            self.assertEqual((await r.client.delete(f"/resource/leases/{lid}")).status_code,200)
            self.assertEqual((await r.app.state.scheduler.snapshot())["active_count"],0)

    async def test_warm_guard_rejects_missing_marker(self):
        async with fixture() as r:
            await r.gpu.load_native(Q);await r.finish()
            r.gpu.marker.unlink()
            self.assertFalse(r.gpu.release_safe())
            self.assertEqual(r.gpu.state,"blocked")

    async def test_http_error_unloads(self):
        async with fixture(app=True) as r:
            r.stream_mode="http-error"
            resp=await r.client.post("/v1/chat/completions",json={"model":PUBLIC,"messages":[],"stream":False})
            self.assertEqual(resp.status_code,500)
            r.check_cold()

    async def test_incomplete_stream_unloads(self):
        async with fixture(app=True) as r:
            r.stream_mode="eof"
            with self.assertRaises(Exception):
                await r.client.post("/v1/chat/completions",json={"model":PUBLIC,"messages":[],"stream":True})
            r.check_cold()

    async def test_disabled_default_unloads(self):
        async with fixture(app=True,enabled=False) as r:
            resp=await r.client.post("/v1/chat/completions",json={"model":PUBLIC,"messages":[],"stream":False})
            self.assertEqual(resp.status_code,200);r.check_cold()

    async def test_crash_fence_on_restart(self):
        async with fixture() as r:
            await r.gpu.load_native(Q);await r.finish()
            restarted=module.GPUResidency(None,r.gpu.marker,keep_warm_model=Q)
            self.assertEqual(restarted.state,"blocked");self.assertFalse(restarted.release_safe())

class BGEWarmTests(unittest.IsolatedAsyncioTestCase):
    async def test_batches_reuse_and_switch_back_to_chat(self):
        async with fixture(app=True,warm=Q+","+E) as r:
            for _ in range(3):
                res=await r.client.post("/v1/embeddings",json={"model":"bge-m3:latest","input":["one","two"]})
                self.assertEqual(res.status_code,200)
                self.assertEqual(len(res.json()["data"]),2)
                r.check_warm(E)
                self.assertEqual((await r.app.state.scheduler.snapshot())["active_count"],0)
            self.assertEqual(r.events.count(("load",E)),1)
            self.assertNotIn(("unload",E),r.events)
            res=await r.client.post("/v1/chat/completions",json={"model":PUBLIC,"messages":[{"role":"user","content":"OK"}]})
            self.assertEqual(res.status_code,200)
            r.check_warm()
            self.assertLess(r.events.index(("unload",E)),r.events.index(("load",Q)))
        self.assertIn(("unload",Q),r.events)

    async def test_invalid_embedding_terminal_unloads(self):
        async with fixture(app=True,warm=Q+","+E) as r:
            r.stream_mode="malformed"
            await r.client.post("/v1/embeddings",json={"model":"bge-m3:latest","input":["one"]})
            r.check_cold()

    async def test_embedding_http_error_unloads(self):
        async with fixture(app=True,warm=Q+","+E) as r:
            r.stream_mode="http-error"
            res=await r.client.post("/v1/embeddings",json={"model":"bge-m3:latest","input":["one"]})
            self.assertEqual(res.status_code,500)
            r.check_cold()

    async def test_embedding_missing_slots_unloads(self):
        async with fixture(app=True,warm=Q+","+E) as r:
            r.slot_supported=False
            res=await r.client.post("/v1/embeddings",json={"model":"bge-m3:latest","input":["one"]})
            self.assertEqual(res.status_code,200)
            r.check_cold()

    async def test_embedding_power_failure_unloads(self):
        async with fixture(warm=Q+","+E) as r:
            await r.gpu.load_native(E)
            r.power=True
            await r.finish()
            r.check_cold()

    async def test_embedding_vision_handoff(self):
        async with fixture(warm=Q+","+E) as r:
            await r.gpu.load_native(E);await r.finish();r.check_warm(E)
            await r.gpu.enter_vision()
            self.assertIsNone(r.model)
            self.assertIn(("unload",E),r.events)
            await r.gpu.leave_vision();r.check_cold()

if __name__=="__main__":unittest.main(verbosity=2)

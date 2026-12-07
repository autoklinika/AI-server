"""Existing RADIO lease semantics with a controlled, non-GPU test executor."""
import unittest
from test_warm_no_media import fixture
from ai_bridge.gateway.vision_lifecycle import VisionLifecycleAdapter,VisionOwner,VisionSession,VisionCleanup
from ai_bridge.gateway.engine_lifecycle import EngineLifecycleError

class Executor:
    resource_id="local-primary"
    def __init__(self,allow=True):self.allow=allow;self.owner=None;self.session=None
    def available(self):return True
    async def prepare(self,owner):
        self.owner=owner;self.session=VisionSession("fixture-gen","fixture-worker","local-primary")
        return self.session
    def verify(self,owner,session):return owner==self.owner and session==self.session
    async def inspect(self,owner,session,image_id):
        return {"image_id":image_id}
    async def cleanup(self,owner,session):
        return VisionCleanup(owner,session,True,True,True,self.allow)

class VisionTests(unittest.IsolatedAsyncioTestCase):
    async def test_native_vision_native(self):
        async with fixture() as r:
            await r.gpu.load_native("DIRECT-QWEN4");await r.finish();r.check_warm()
            owner=VisionOwner("fixture-lease","fixture-use",1)
            a=VisionLifecycleAdapter(Executor(),owner,lambda:True,timeout=2)
            await a.prepare(r.gpu)
            self.assertEqual(r.gpu.state,"vision")
            self.assertTrue(r.gpu.marker.exists())
            self.assertIsNone(r.model)
            await a.execute(r.gpu,"fixture-image")
            await a.release(r.gpu)
            r.check_cold()
            await r.gpu.load_native("DIRECT-QWEN4");await r.finish();r.check_warm()
            await r.gpu.unload_native()
    async def test_cleanup_without_supervisor_authority_retains_fence(self):
        async with fixture() as r:
            a=VisionLifecycleAdapter(Executor(False),VisionOwner("fixture-lease","fixture-use",1),lambda:True,timeout=2)
            await a.prepare(r.gpu)
            await a.execute(r.gpu,"fixture-image")
            with self.assertRaises(EngineLifecycleError):await a.release(r.gpu)
            self.assertTrue(r.gpu.marker.exists())
            self.assertEqual(r.gpu.state,"vision")
    async def test_router_identity_change_retains_fence(self):
        async with fixture() as r:
            await r.gpu.enter_vision()
            from unittest.mock import patch
            from ai_bridge.gateway import residency as m
            with patch.object(m,"router_identity",return_value=(789,"new")):
                with self.assertRaises(m.ResidencyError):await r.gpu.leave_vision()
            self.assertTrue(r.gpu.marker.exists())
            self.assertEqual(r.gpu.state,"blocked")
if __name__=="__main__":unittest.main(verbosity=2)

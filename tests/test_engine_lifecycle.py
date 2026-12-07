"""Native lifecycle guards through the real Gateway; no external GPU grants."""
import pytest

from ai_bridge.gateway.engine_lifecycle import NativeLifecycle, EngineLifecycleError, lifecycle_for
from native_gateway_fixture import make_app, api_client, body_for


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.parametrize("leased", [False, True])
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("state", ["llm","vision","blocked","draining_native","releasing_vision"])
async def test_native_contract_before_dispatch(tmp_path, monkeypatch, leased, stream, state):
    hooks=[]
    original=NativeLifecycle.prepare
    async def prepare(self,residency):
        hooks.append("prepare")
        await original(self,residency)
    monkeypatch.setattr(NativeLifecycle,"prepare",prepare)
    app=make_app(root=tmp_path)
    async with api_client(app) as client:
        leases=app.state.resource_leases
        assert leases.scheduler is app.state.scheduler
        headers={"x-ai-engine":"vision-local","x-ai-resource-state":"IDLE","x-ai-gpu-reuse-safe":"true"}
        if leased:
            lease=(await client.post("/resource/leases",json={"workload":"llm"})).json()
            headers.update({"x-ai-resource-lease":lease["lease_id"],"x-ai-resource-lease-release":"1"})
        leases.residency.state=state
        if state=="llm":
            response=await client.post("/api/chat",json=body_for(stream=stream),headers=headers)
            assert response.status_code==200
            assert hooks==["prepare"]
            assert app.state.test_native.lifecycle==[("load","DIRECT-QWEN4"),("unload","DIRECT-QWEN4")]
            status=await app.state.scheduler.snapshot()
            assert status["active_count"]==status["queued_count"]==0
            assert (await leases.snapshot())["lease_count"]==0
            assert not leases.residency.marker.exists()
        else:
            response=await client.post("/api/chat",json=body_for(stream=stream),headers=headers)
            assert response.status_code==503
            assert response.json()=={"error":"gpu_transition_failed_closed"}
            assert hooks==["prepare"] and not app.state.test_native.lifecycle
            status=await app.state.scheduler.snapshot()
            assert status["admission_blocked"] and status["active_count"]==1 and not status["queued_count"]
            assert leases.residency.state=="blocked" and leases.residency.marker.exists()
            assert (await leases.snapshot())["lease_count"]==(1 if leased else 0)


@pytest.mark.anyio
@pytest.mark.parametrize("provider",["vision-local","unknown-local","llama-cpp-local","comfyui-local"])
async def test_http_cannot_register_or_authorize_external_adapter(tmp_path,provider):
    app=make_app(root=tmp_path)
    async with api_client(app) as client:
        lease=(await client.post("/resource/leases",json={})).json()
        response=await client.post(f"/resource/leases/{lease['lease_id']}/uses",
            json={"provider":provider,"capability":"image-generation"},
            headers={"x-ai-engine-available":"true","x-ai-gpu-grant":"true"})
        assert response.status_code==400
        assert not (await app.state.resource_leases.snapshot())["leases"][0]["external_in_use"]
        assert not app.state.test_native.lifecycle
        await client.delete(f"/resource/leases/{lease['lease_id']}")


def test_fixed_stateless_contract_does_not_grant_new_engines():
    adapter=lifecycle_for("llama-cpp-local")
    assert not hasattr(adapter,"__dict__") and lifecycle_for("llama-cpp-local") is adapter
    with pytest.raises(EngineLifecycleError,match="DENIED_UNAVAILABLE"):
        lifecycle_for("vision-local")
    for p in ("future-local","comfyui-local"):
        with pytest.raises(EngineLifecycleError):
            lifecycle_for(p)
    with pytest.raises(EngineLifecycleError):
        lifecycle_for("llama-cpp-local",external=True)

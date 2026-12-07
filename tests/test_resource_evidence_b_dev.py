"""Read-only evidence contracts for the native router, not physical GPU proof."""
import asyncio
import json
from contextlib import asynccontextmanager
from datetime import datetime

import httpx
import pytest

from ai_bridge.gateway.jobs import JobLifecycle
from ai_bridge.gateway.residency import GPUResidency
from ai_bridge.gateway.scheduler import PriorityScheduler
from native_gateway_fixture import api_client, make_app


@pytest.fixture
def anyio_backend():
    return "asyncio"


def inventory(state="unloaded"):
    return {"data":[{"id":"PRIVATE_MODEL","status":{"value":state},"token":"PRIVATE_TOKEN"}]}


@asynccontextmanager
async def residency(tmp_path,handler):
    async with httpx.AsyncClient(base_url="http://fixture",transport=httpx.MockTransport(handler)) as client:
        yield GPUResidency(client,tmp_path/"marker",timeout=.1,poll=.001)


def observation(gpu):
    facts=gpu.evidence_snapshot()
    assert facts["JOB_TERMINAL"]["status"]=="NOT_OBSERVED"
    assert facts["JOB_TERMINAL"]["job_id"] is None
    assert facts["GPU_REUSE_SAFE"]["status"]=="NOT_VERIFIED"
    assert facts["GPU_REUSE_SAFE"]["device_id"] is facts["GPU_REUSE_SAFE"]["generation"] is None
    return facts["MODEL_UNLOADED"]["llama-cpp"]


@pytest.mark.anyio
@pytest.mark.parametrize("terminal",[JobLifecycle.COMPLETED,JobLifecycle.FAILED,JobLifecycle.CANCELLED])
async def test_terminal_job_does_not_prove_native_unload(tmp_path,terminal):
    scheduler=PriorityScheduler()
    async with residency(tmp_path,lambda _:httpx.Response(200,json=inventory("loaded"))) as gpu:
        ticket=await scheduler.acquire(priority=50,source="fixture")
        await scheduler.release_job(ticket.job_id,state=terminal)
        assert (await scheduler.snapshot())["active_count"]==0
        await gpu._json(gpu.native,"/models")
        assert observation(gpu)["models_unloaded"] is False


@pytest.mark.anyio
async def test_observation_is_point_in_time_and_does_not_expose_provider_payload(tmp_path):
    state=["unloaded"];calls=[]
    def handler(request):
        calls.append(request.url.path)
        return httpx.Response(200,json=inventory(state[0]))
    async with residency(tmp_path,handler) as gpu:
        await gpu._json(gpu.native,"/models")
        before=observation(gpu)
        assert before["models_unloaded"] is True and before["validity"]=="POINT_IN_TIME_ONLY"
        assert before["runtime_generation"] is None
        assert datetime.fromisoformat(before["observed_at"]).tzinfo is not None
        state[0]="loaded"
        assert observation(gpu)==before and calls==["/models"]
        assert "PRIVATE_" not in json.dumps(gpu.evidence_snapshot())
        before["status"]="FORGED"
        assert observation(gpu)["status"]=="OBSERVED"
        assert observation(GPUResidency(gpu.native,gpu.marker))["status"]=="NOT_OBSERVED"


@pytest.mark.anyio
@pytest.mark.parametrize("bad",[None,{},{"data":None},{"data":[None]},
    {"data":[{"id":"x","status":{"value":"unknown"}}]},
    {"data":[{"id":"x","status":{"value":"unloaded","failed":True}}]},
    {"data":[{"id":"x","status":{"value":"unloaded"}},{"id":"x","status":{"value":"unloaded"}}]}])
async def test_malformed_evidence_invalidates_prior_observation(tmp_path,bad):
    values=[inventory(),bad]
    async with residency(tmp_path,lambda _:httpx.Response(200,content=json.dumps(values.pop(0)))) as gpu:
        await gpu._json(gpu.native,"/models")
        assert observation(gpu)["models_unloaded"] is True
        await gpu._json(gpu.native,"/models")
        assert observation(gpu)["status"]=="UNKNOWN" and observation(gpu)["models_unloaded"] is None


@pytest.mark.anyio
@pytest.mark.parametrize("failure",["http","transport","json","cancel"])
async def test_lost_evidence_invalidates_prior_observation(tmp_path,failure):
    first=True
    def handler(request):
        nonlocal first
        if first:
            first=False
            return httpx.Response(200,json=inventory())
        if failure=="transport":raise httpx.ConnectError("fixture",request=request)
        if failure=="cancel":raise asyncio.CancelledError()
        return httpx.Response(500) if failure=="http" else httpx.Response(200,text="{")
    async with residency(tmp_path,handler) as gpu:
        await gpu._json(gpu.native,"/models")
        with pytest.raises((httpx.HTTPError,ValueError,asyncio.CancelledError)):
            await gpu._json(gpu.native,"/models")
        assert observation(gpu)["status"]=="UNKNOWN" and observation(gpu)["models_unloaded"] is None


@pytest.mark.anyio
async def test_older_response_cannot_overwrite_newer_failed_read(tmp_path):
    entered,finish=asyncio.Event(),asyncio.Event()
    calls=0
    async def handler(request):
        nonlocal calls
        calls+=1
        if calls==1:
            entered.set();await finish.wait()
            return httpx.Response(200,json=inventory())
        return httpx.Response(503)
    async with residency(tmp_path,handler) as gpu:
        older=asyncio.create_task(gpu._json(gpu.native,"/models"))
        await asyncio.wait_for(entered.wait(),1)
        with pytest.raises(httpx.HTTPStatusError):
            await gpu._json(gpu.native,"/models")
        finish.set();await older
        assert observation(gpu)["status"]=="UNKNOWN"


@pytest.mark.anyio
async def test_status_is_passive_and_health_does_not_grant_ownership(tmp_path):
    app=make_app(root=tmp_path)
    async with api_client(app) as client:
        gpu=app.state.resource_leases.residency
        backend=app.state.test_native
        before=list(backend.paths)
        status=(await client.get("/status")).json()
        assert backend.paths==before
        assert status["gpu_residency"]==gpu.snapshot()
        assert status["resource_evidence"]==gpu.evidence_snapshot()
        health=(await client.get("/health")).json()
        assert health["status"]=="ok" and health["llama_cpp"]=="ok"
        assert backend.paths==before+["/models"]
        assert observation(gpu)["status"]=="NOT_OBSERVED"
        assert not backend.lifecycle

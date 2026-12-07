"""Native process identity and unload proof. No reads of actual host GPU processes."""
import asyncio
from pathlib import Path

import httpx
import pytest

from ai_bridge.gateway import native
from ai_bridge.gateway.residency import GPUResidency
from native_gateway_fixture import make_app, api_client, body_for


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def process_tree(tmp_path,monkeypatch):
    proc=tmp_path/"proc"
    group=tmp_path/"group"
    group.mkdir()
    exe=tmp_path/"llama-server"
    def proc_path(s):
        return proc if str(s)=="/proc" else Path(s)
    monkeypatch.setattr(native,"Path",proc_path)
    def add(pid,parent,birth,executable=exe):
        p=proc/str(pid)
        p.mkdir(parents=True,exist_ok=True)
        (p/"cmdline").write_bytes(str(executable).encode()+b"\0--fixture\0")
        # Fields after comm start with state, parent PID, then fields 5..22.
        (p/"stat").write_text(f"{pid} (fixture (name)) S {parent} "+" ".join(["0"]*17)+f" {birth} 0")
    add(123,1,1000)
    add(456,123,2000)
    (group/"cgroup.procs").write_text("123\n")
    return group,exe,add


def test_router_identity_requires_exactly_one_process(process_tree):
    group,exe,add=process_tree
    assert native.router_identity(group,exe)==(123,"1000")
    child=group/"child";child.mkdir()
    (child/"cgroup.procs").write_text("456\n")
    with pytest.raises(ValueError,match="children have not exited"):
        native.router_identity(group,exe)


@pytest.mark.parametrize("defect",["wrong-executable","changed-birth","wrong-parent","third-process"])
def test_resident_identity_binds_router_and_child(process_tree,defect):
    group,exe,add=process_tree
    (group/"cgroup.procs").write_text("123\n456\n")
    assert native.resident_identity(group,exe,(123,"1000"))==(456,"2000")
    if defect=="wrong-executable":
        add(456,123,2000,Path("/fixture/other"))
    elif defect=="changed-birth":
        add(123,1,3000)
    elif defect=="wrong-parent":
        add(456,999,2000)
    else:
        add(789,123,3000)
        (group/"cgroup.procs").write_text("123\n456\n789\n")
    with pytest.raises(ValueError):
        native.resident_identity(group,exe,(123,"1000"))


@pytest.mark.anyio
async def test_unloaded_http_requires_child_exit_and_stable_router(process_tree):
    group,exe,add=process_tree
    (group/"cgroup.procs").write_text("123\n456\n")
    def handler(request):
        return httpx.Response(200,json={"data":[{"id":"fixture","status":{"value":"unloaded"}}]})
    async with httpx.AsyncClient(base_url="http://fixture",transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(TimeoutError):
            await native.wait_unloaded(client,group,exe,(123,"1000"),.015,.001)
        (group/"cgroup.procs").write_text("123\n")
        await native.wait_unloaded(client,group,exe,(123,"1000"),.1,.001)
        add(123,1,3000)
        with pytest.raises(ValueError,match="router restarted"):
            await native.wait_unloaded(client,group,exe,(123,"1000"),.1,.001)


@pytest.mark.anyio
@pytest.mark.parametrize("phase",["load","unload"])
async def test_failed_native_transition_pins_original_job(tmp_path,monkeypatch,phase):
    app=make_app(root=tmp_path)
    async with api_client(app) as client:
        gpu=app.state.resource_leases.residency
        method=getattr(gpu.native,"post")
        async def post(path,**kwargs):
            if path=="/models/"+phase:
                return httpx.Response(500,request=httpx.Request("POST","http://fixture"+path))
            return await method(path,**kwargs)
        monkeypatch.setattr(gpu.native,"post",post)
        lease=(await client.post("/resource/leases",json={"workload":"llm"})).json()
        response=await client.post("/api/chat",json=body_for(),headers={
            "X-AI-Resource-Lease":lease["lease_id"],"X-AI-Resource-Lease-Release":"1"})
        assert response.status_code==503
        assert response.json()=={"error":"gpu_transition_failed_closed"}
        status=(await client.get("/status")).json()
        assert status["active_count"]==1 and status["admission_blocked"]
        assert gpu.marker.exists() and gpu.state=="blocked" and not gpu.release_safe()
        assert (await client.post("/v1/chat/completions",json=body_for())).status_code==503
        assert (await app.state.resource_leases.snapshot())["lease_count"]==1
        assert GPUResidency(None,gpu.marker).state=="blocked"

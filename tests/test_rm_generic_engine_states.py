"""CPU-only derived diagnostics; no runtime or GPU grants."""
from dataclasses import FrozenInstanceError
import json

import httpx
import pytest

from ai_bridge.gateway.app import create_gateway_app
from ai_bridge.gateway.engine_state import (
    DEFAULT_ENGINES, EngineDescriptor, EngineRegistry, ResourceState,
    resource_manager_snapshot, engine_registry_with_vision,
)
from ai_bridge.gateway.jobs import JobMetadata
from ai_bridge.gateway.admission import external_workload
from ai_bridge.settings import Settings
from native_gateway_fixture import api_client, make_app


@pytest.fixture
def anyio_backend():
    return "asyncio"


def snapshots(state="llm", providers=()):
    active = [{"job": {"state": "admitted", "workload": [
        {"provider": provider, "node": "local", "capability": "chat"}
        for provider in providers]}}] if providers else []
    return ({"active_count": len(active), "active": active,
             "queued_count": 0, "admission_blocked": False},
            {"state": state, "recovery_required": state == "blocked"})


@pytest.mark.parametrize("legacy,providers,state,owner,target",[
    ("llm",(),"IDLE",None,None),
    ("llm",("llama-cpp-local",),"RUNNING","llama-cpp",None),
    ("llm",("llama-cpp-local","comfyui-local"),"BLOCKED",None,None),
    ("vision",(),"BLOCKED",None,None),
    ("vision",("llama-cpp-local",),"BLOCKED",None,None),
    ("draining_native",("llama-cpp-local",),"BLOCKED",None,None),
    ("releasing_vision",("vision-local",),"BLOCKED",None,None),
    ("media",(),"BLOCKED",None,None),
    ("blocked",(),"BLOCKED",None,None),
    ("future-state",(),"BLOCKED",None,None),
    ("llm",("vision-local",),"BLOCKED",None,None),
    ("llm",("unknown-local",),"BLOCKED",None,None),
])
def test_mapping(legacy, providers, state, owner, target):
    view = resource_manager_snapshot(*snapshots(legacy, providers))
    assert (view["state"], view["active_engine"], view["target_engine"]) == (state, owner, target)


@pytest.mark.parametrize("field,value", [
    ("active_count", True), ("active_count", -1), ("active_count", 2),
    ("active", None), ("active", [{}]), ("queued_count", None),
    ("admission_blocked", None), ("admission_blocked", True),
])
def test_invalid_scheduler_blocks(field, value):
    scheduler, residency = snapshots()
    scheduler[field] = value
    assert resource_manager_snapshot(scheduler, residency)["state"] == "BLOCKED"


def test_incomplete_and_multiple_owners_block():
    for scheduler, residency in [(None, {}), ({}, {}), ({}, None)]:
        assert resource_manager_snapshot(scheduler, residency)["state"] == "BLOCKED"
    scheduler, residency = snapshots("llm", ("llama-cpp-local",))
    for key in list(scheduler):
        assert resource_manager_snapshot({k: v for k, v in scheduler.items() if k != key}, residency)["state"] == "BLOCKED"
    for key in list(residency):
        assert resource_manager_snapshot(scheduler, {k: v for k, v in residency.items() if k != key})["state"] == "BLOCKED"
    scheduler["active"] *= 2
    scheduler["active_count"] = 2
    assert resource_manager_snapshot(scheduler, residency)["reason"] == "multiple_active_tickets"


@pytest.mark.parametrize("job", [None, {}, {"state": "completed", "workload": []},
    {"state": "running", "workload": []}, {"state": "running", "workload": [None]},
    {"state": "running", "workload": [{"provider": "llama-cpp-local"}]}])
def test_incomplete_active_metadata_blocks(job):
    scheduler, residency = snapshots("llm", ("llama-cpp-local",))
    scheduler["active"][0]["job"] = job
    assert resource_manager_snapshot(scheduler, residency)["state"] == "BLOCKED"


def test_in_process_tuple_workload_preserves_real_owner():
    # Dataclass asdict leaves workload tuple-shaped; HTTP serialization
    # later turns it into a list. Both inputs must have identical semantics.
    sched, resident = snapshots("llm", ("llama-cpp-local",))
    sched["active"][0]["job"]["workload"] = tuple(
        sched["active"][0]["job"]["workload"])
    view = resource_manager_snapshot(sched, resident)
    assert view["state"] == "RUNNING"
    assert view["active_engine"] == "llama-cpp"


def test_waiters_do_not_own_resource_and_private_data_is_ignored():
    scheduler, residency = snapshots()
    scheduler.update(queued_count=5, token="SECRET", lease_id="SECRET", source="SECRET")
    residency["cleanup_evidence"] = {"token": "SECRET"}
    view = resource_manager_snapshot(scheduler, residency)
    assert view["state"] == "IDLE"
    assert "SECRET" not in json.dumps(view)


def test_registry_extends_without_states_or_shared_mutation():
    extra = EngineDescriptor("future", "future-local", "not_installed", False)
    supplied = [*DEFAULT_ENGINES.engines, extra]
    registry = EngineRegistry(supplied)
    supplied.clear()
    view = resource_manager_snapshot(*snapshots(), registry)
    assert len(view["engines"]) == 3
    assert set(ResourceState) == {"IDLE", "RUNNING", "SWITCHING", "BLOCKED"}
    assert view["engines"][1] == {"id": "vision", "provider_id": "vision-local",
                                  "status": "not_installed", "execution_available": False}
    view["engines"][1]["execution_available"] = True
    view["engines"].clear()
    assert registry.snapshot()[1]["execution_available"] is False
    assert resource_manager_snapshot(*snapshots(), registry)["state"] == "IDLE"
    with pytest.raises(FrozenInstanceError):
        extra.status = "configured"


@pytest.mark.parametrize("args", [
    ("BAD", "local", "configured", True), ("ok", "bad/id", "configured", True),
    ("ok", "local", "ready", True), ("ok", "local", "configured", 1),
    ("ok", "local", "not_installed", True), (None, "local", "configured", True),
])
def test_invalid_descriptors(args):
    with pytest.raises(ValueError):
        EngineDescriptor(*args)


def test_duplicate_and_invalid_registries():
    first = DEFAULT_ENGINES.engines[0]
    for entries in [(), ({},), (first, first),
                    (first, EngineDescriptor("other", first.provider_id, "configured", True))]:
        with pytest.raises(ValueError):
            EngineRegistry(entries)


@pytest.mark.anyio
async def test_http_same_view_no_extra_io_and_no_admission_changes(tmp_path):
    app=make_app(root=tmp_path)
    providers=app.state.test_native
    async with api_client(app) as client:
        leases = app.state.resource_leases
        scheduler = leases.scheduler
        gpu = leases.residency
        for legacy in ("llm","vision","draining_native","releasing_vision","blocked"):
            lease = await leases.create(priority=50, source="PRIVATE", metadata=JobMetadata(
                capability="external-reservation", workload=external_workload(scheduler.registry)))
            gpu.state = legacy
            before = list(providers.paths)
            original = gpu.snapshot()
            status = (await client.get("/status", headers={"x-engine": "vision"})).json()
            assert providers.paths == before
            health = (await client.get("/health")).json()
            assert providers.paths == before + ["/models"]
            assert status["resource_manager"] == health["resource_manager"]
            assert status["resource_manager"] == resource_manager_snapshot(await scheduler.snapshot(), original)
            assert status["gpu_residency"] == health["gpu_residency"] == original
            assert "PRIVATE" not in json.dumps(status["resource_manager"])
            assert lease["lease_id"] not in json.dumps(status["resource_manager"])
            assert scheduler.admission_blocked is False
            assert gpu.evidence_snapshot()["GPU_REUSE_SAFE"]["status"] == "NOT_VERIFIED"
            gpu.state = "llm"
            await leases.release(lease["lease_id"])

@pytest.mark.parametrize("state,expected,owner,target",[
    ("RUNNING","RUNNING","vision",None),
    ("SWITCHING","SWITCHING",None,"vision"),
])
def test_vision_requires_matching_trusted_adapter_activity(state,expected,owner,target):
    scheduler,residency=snapshots("vision",("vision-local",))
    scheduler["active"][0]["job_id"]=11
    registry=engine_registry_with_vision(True)
    activity={"provider":"vision-local","job_id":11,"state":state}
    view=resource_manager_snapshot(scheduler,residency,registry,activity=activity)
    assert (view["state"],view["active_engine"],view["target_engine"])==(expected,owner,target)
    for wrong in (None,{**activity,"job_id":12},{**activity,"provider":"llama-cpp-local"}):
        assert resource_manager_snapshot(scheduler,residency,registry,activity=wrong)["state"]=="BLOCKED"

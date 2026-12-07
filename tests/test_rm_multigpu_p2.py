"""P2 CPU/mock evidence; no P3/P4 hardware or client acceptance."""
import asyncio
from dataclasses import replace

import pytest
import httpx

from ai_bridge.gateway.jobs import JobMetadata
from ai_bridge.gateway.residency import ResidencyError
from ai_bridge.gateway.scheduler import PriorityScheduler
from ai_bridge.gateway.resource_leases import ResourceLeaseRegistry
from native_gateway_fixture import make_app, api_client, body_for, success, MODEL, RTX_MODEL, OCR_MODEL


def meta(resource=None):
    return JobMetadata(resource_ids=(resource,) if resource else ())


def test_three_resources_priority_fifo_no_head_of_line_and_legacy_barrier():
    async def run():
        s = PriorityScheduler(resource_ids=("a", "b", "c"))
        a = await s.acquire(priority=50, source="a", metadata=meta("a"))
        low = await s.reserve(priority=100, source="low", metadata=meta("a"))
        first = await s.reserve(priority=10, source="first", metadata=meta("a"))
        second = await s.reserve(priority=10, source="second", metadata=meta("a"))
        b = await s.acquire(priority=50, source="b", metadata=meta("b"))
        c = await s.acquire(priority=50, source="c", metadata=meta("c"))
        assert (await s.snapshot())["active_count"] == 3
        await s.release(a)
        assert await s.active_ticket(first.job_id)
        await s.release_job(first.job_id)
        assert await s.active_ticket(second.job_id)
        await s.release_job(second.job_id)
        assert await s.active_ticket(low.job_id)
        legacy = await s.reserve(priority=200, source="not-a-device-selector")
        await s.release(b)
        later = await s.reserve(priority=-1000, source="later", metadata=meta("b"))
        assert await s.active_ticket(later.job_id) is None
        assert await s.active_ticket(legacy.job_id) is None
        await s.release(c)
        await s.release_job(low.job_id)
        assert (await s.active_ticket(legacy.job_id)).resource_ids == ("a", "b", "c")
        assert (await s.snapshot())["active_count"] == 1
        await s.release_job(legacy.job_id)
        assert await s.active_ticket(later.job_id)
        await s.release_job(later.job_id)
        with pytest.raises(ValueError):
            await s.acquire(priority=0, source="unknown", metadata=meta("unknown"))
    asyncio.run(run())


def test_resource_cancellation_guard_identity_and_expiry():
    async def run():
        s = PriorityScheduler(resource_ids=("a", "b"))
        t = await s.acquire(priority=1, source="a", metadata=meta("a"))
        task = asyncio.create_task(s.acquire(priority=1, source="a2", metadata=meta("a")))
        await asyncio.sleep(0)
        await s.release(t)
        task.cancel()  # grant/await window
        with pytest.raises(asyncio.CancelledError):
            await task
        assert (await s.snapshot())["active_count"] == 0
        t = await s.acquire(priority=1, source="a", metadata=meta("a"))
        with pytest.raises(ValueError):
            await s.release(replace(t, resource_ids=("b",)))
        s.resource_guard = lambda ticket: "a" not in ticket.resource_ids
        with pytest.raises(RuntimeError):
            await s.release(t)
        b = await s.acquire(priority=1, source="b", metadata=meta("b"))
        await s.release(b)
        assert await s.active_ticket(t.job_id) == t
        leases = ResourceLeaseRegistry(s, ttl_seconds=.001)
        lease = await leases.create(priority=1, source="ttl", metadata=meta("b"))
        await leases.heartbeat(lease["lease_id"])
        await asyncio.sleep(.005)
        assert await leases.reap_expired() == 1
        assert not await leases.release(lease["lease_id"])
    asyncio.run(run())


def test_http_parallel_warm_switch_embedding_and_status():
    async def run():
        entered, finish = asyncio.Event(), asyncio.Event()
        async def handler(request):
            if 'DIRECT-QWEN4"' in request.content.decode():
                entered.set()
                await finish.wait()
            return success(request)
        app = make_app(handler, multi=True, gateway_native_keep_warm_model="DIRECT-QWEN4-RTX-32K,DIRECT-BGE")
        async with api_client(app) as client:
            task = asyncio.create_task(client.post("/v1/chat/completions", json=body_for()))
            await asyncio.wait_for(entered.wait(), 1)
            b = app.state.test_natives["gpu-b"]
            result = await client.post("/v1/chat/completions", json=body_for(model=RTX_MODEL, stream=True))
            assert result.status_code == 200 and "[DONE]" in result.text
            assert b.resident == "DIRECT-QWEN4-RTX-32K"
            a = app.state.test_natives["gpu-a"]
            assert a.resident == "DIRECT-QWEN4"
            before = list(a.paths)
            result = await client.post("/v1/embeddings", json={"model": "bge-m3", "input": "fixture"})
            assert result.status_code == 200
            assert b.resident == "DIRECT-BGE" and a.paths == before
            status = (await client.get("/status")).json()
            assert status["active_count"] == 1
            assert status["resources"]["gpu-a"]["active_count"] == 1
            assert status["gpu_residency"]["resources"]["gpu-b"]["native_warm"]
            for private in ("native_url", "native_cgroup", "recovery_marker", "device_identity", "runtime_binding"):
                assert private not in str(status)
            finish.set()
            assert (await task).status_code == 200
            assert b.resident == "DIRECT-BGE"
        assert all(r.resident is None for r in app.state.test_natives.values())
    asyncio.run(run())


def test_bound_lease_rejects_other_model_and_legacy_stays_exclusive():
    async def run():
        app = make_app(multi=True)
        async with api_client(app) as client:
            lease = (await client.post("/resource/leases", json={"workload": "llm", "model": RTX_MODEL})).json()
            headers = {"x-ai-resource-lease": lease["lease_id"]}
            assert lease["job"]["resource_ids"] == ["gpu-b"]
            assert (await client.post("/v1/chat/completions", headers=headers, json=body_for())).status_code == 409
            assert (await client.post("/clients/magazyn-rtx/v1/chat/completions", headers=headers,
                                      json=body_for(model=OCR_MODEL))).status_code == 409
            assert (await client.post("/v1/chat/completions", headers=headers,
                                      json=body_for(model=RTX_MODEL))).status_code == 200
            assert (await app.state.scheduler.snapshot())["active_count"] == 1
            await client.delete("/resource/leases/" + lease["lease_id"])
            legacy = (await client.post("/resource/leases", json={"workload": "external", "source": "rtx"})).json()
            assert set(legacy["job"]["resource_ids"]) == {"gpu-a", "gpu-b"}
            for model in (MODEL, RTX_MODEL):
                assert (await client.post("/v1/chat/completions", headers={"x-ai-resource-lease": legacy["lease_id"]},
                                          json=body_for(model=model))).status_code == 200
            await client.delete("/resource/leases/" + legacy["lease_id"])
    asyncio.run(run())


@pytest.mark.parametrize("field,value", [("enabled", False), ("binding_verified", False)])
def test_disabled_unverified_model_rejected_before_grant(field, value):
    async def run():
        app = make_app(multi=True)
        async with api_client(app) as client:
            registry = app.state.accelerator_registry
            # Frozen trusted config is simulated, never client supplied.
            object.__setattr__(registry.accelerators[1], field, value)
            result = await client.post("/v1/chat/completions", json=body_for(model=RTX_MODEL))
            assert result.status_code == 400
            assert (await app.state.scheduler.snapshot())["active_count"] == 0
    asyncio.run(run())


def test_registry_rejects_overlap_unknown_and_nonlocal_bindings(tmp_path):
    from ai_bridge.providers.accelerators import AcceleratorRegistry
    from ai_bridge.gateway.native import NativeModels
    app = make_app(root=tmp_path, multi=True)
    async def run():
        async with api_client(app):
            registry = app.state.accelerator_registry.model_dump()
            for field in ("device_identity", "runtime_binding", "native_url", "native_cgroup", "recovery_marker", "native_models"):
                data = {**registry, "accelerators": [dict(a) for a in registry["accelerators"]]}
                data["accelerators"][1][field] = data["accelerators"][0][field]
                with pytest.raises(ValueError):
                    AcceleratorRegistry.model_validate(data)
            for endpoint in ("http://example.test:1234", "http://127.0.0.1:1234/path", "http://user@127.0.0.1:1234"):
                data = {**registry, "accelerators": [dict(a) for a in registry["accelerators"]]}
                data["accelerators"][1]["native_url"] = endpoint
                with pytest.raises(ValueError):
                    AcceleratorRegistry.model_validate(data)
            data = {**registry, "accelerators": [dict(a) for a in registry["accelerators"]]}
            data["accelerators"][1]["native_models"] = ("UNKNOWN",)
            with pytest.raises(ValueError):
                NativeModels(tmp_path / "models.json", AcceleratorRegistry.model_validate(data))
    asyncio.run(run())


def test_platform_benchmark_uses_one_bound_ticket(tmp_path):
    from test_stage_j4_knowledge_api import fixture_data, FakeRuntime, FakeProvider
    root, snapshot, results = fixture_data(tmp_path)
    async def run():
        app = None
        seen = []
        async def handler(request):
            status = await app.state.scheduler.snapshot()
            assert status["active_count"] == 1
            job = status["active"][0]["job"]
            assert job["resource_ids"] == (("gpu-b",) if request.url.port == 11438 else ("gpu-a",))
            seen.append(job["job_id"])
            return success(request, FakeProvider().content)
        app = make_app(handler, multi=True, benchmark_model_allowlist=RTX_MODEL,
                       knowledge_object_store_dir=root,
                       knowledge_runtime_factory=lambda: FakeRuntime(snapshot, results))
        async with api_client(app) as client:
            body = {"messages": [{"role": "user", "content": "fixture"}]}
            assert (await client.post("/api/v1/ai", json=body)).status_code == 200
            response = await client.post("/api/v1/benchmarks/ai", json={**body, "model": RTX_MODEL, "capability": "structured-generation", "response_schema": {"type": "object"}})
            assert response.status_code == 200, response.text
            status = await app.state.scheduler.snapshot()
            assert len(status["recent_jobs"]) == len(set(seen)) == 2
            assert status["active_count"] == 0
    asyncio.run(run())


def test_vision_drains_all_warm_models_and_holds_every_resource():
    from test_vision_engine_lifecycle import CPUContractExecutor, reserve, begin
    async def run():
        executor = CPUContractExecutor()
        app = make_app(multi=True, vision_executor=executor,
                       gateway_native_keep_warm_model="DIRECT-QWEN4-RTX-32K")
        async with api_client(app) as client:
            assert (await client.post("/v1/chat/completions", json=body_for(model=RTX_MODEL))).status_code == 200
            assert app.state.test_natives["gpu-b"].resident
            path = await reserve(client)
            use = await begin(client, path)
            assert all(r.resident is None for r in app.state.test_natives.values())
            status = await app.state.scheduler.snapshot()
            assert status["active_count"] == 1
            assert all(r["active_count"] == 1 for r in status["resources"].values())
            waiting = asyncio.create_task(client.post("/v1/chat/completions", json=body_for(model=RTX_MODEL)))
            await asyncio.sleep(.01)
            assert not waiting.done()
            assert (await client.post(use + "/inspect", json={"image_id": "pcb-calibration-1"})).status_code == 200
            assert (await client.delete(use)).status_code == 200
            await client.delete(path)
            assert (await asyncio.wait_for(waiting, 1)).status_code == 200
    asyncio.run(run())


def test_isolated_cleanup_failure_retains_ticket_but_other_gpu_runs():
    async def run():
        app = make_app(multi=True)
        async with api_client(app) as client:
            residency = app.state.resource_leases.residencies["gpu-a"]
            async def fail(**_):
                raise TimeoutError("mock local endpoint cleanup deadline")
            residency.finish_native = fail
            response = await client.post("/v1/chat/completions", json=body_for())
            assert response.status_code == 503
            assert residency.marker.exists()
            assert (await client.post("/v1/chat/completions", json=body_for())).status_code == 503
            assert (await app.state.scheduler.snapshot())["active_count"] == 1
            assert (await client.post("/v1/chat/completions", json=body_for(model=RTX_MODEL))).status_code == 200
            status = (await client.get("/status")).json()
            assert status["resource_manager"]["state"] == "BLOCKED"
            assert status["resources"]["gpu-a"]["admission_blocked"]
            assert not status["resources"]["gpu-b"]["admission_blocked"]
            assert (await client.get("/health")).json()["status"] == "degraded"
    asyncio.run(run())


def test_global_block_keeps_heartbeat_and_release_available():
    from unittest.mock import patch
    async def run():
        app = make_app(multi=True)
        async with api_client(app) as client:
            lease = (await client.post("/resource/leases", json={"model": RTX_MODEL, "workload": "llm"})).json()
            with patch("ai_bridge.gateway.scheduler.power_failure_active", return_value=True), \
                 patch("ai_bridge.gateway.app.power_failure_active", return_value=True):
                for model in (MODEL, RTX_MODEL):
                    assert (await client.post("/v1/chat/completions", json=body_for(model=model))).status_code == 503
                assert (await client.post("/resource/leases/" + lease["lease_id"] + "/heartbeat")).status_code == 200
                assert (await client.delete("/resource/leases/" + lease["lease_id"])).status_code == 200
            app.state.scheduler.admission_blocked = True
            assert (await client.post("/api/v1/ai", json={"messages": [{"role": "user", "content": "fixture"}]})).status_code == 429
    asyncio.run(run())


def test_knowledge_uses_bound_native_ticket(tmp_path):
    from test_stage_j4_knowledge_api import fixture_data, FakeRuntime, FakeProvider
    root, snapshot, results = fixture_data(tmp_path)
    async def run():
        async def handler(request):
            status = await app.state.scheduler.snapshot()
            assert status["active_count"] == 1
            assert status["active"][0]["job"]["resource_ids"] == ("gpu-b",)
            return success(request, FakeProvider().content)
        app = make_app(handler, multi=True, ollama_model=RTX_MODEL,
                       knowledge_object_store_dir=root,
                       knowledge_runtime_factory=lambda: FakeRuntime(snapshot, results))
        async with api_client(app) as client:
            response = await client.post("/api/v1/knowledge/ask", json={"query": "Co było przyczyną SPN 107 FMI 3?",
                "mode": "hybrid", "context": {"domain": "ecu-repair"}})
            assert response.status_code == 200, response.text
            status = await app.state.scheduler.snapshot()
            assert len(status["recent_jobs"]) == 1 and status["active_count"] == 0
    asyncio.run(run())


def test_third_configured_router_and_aggregate_running():
    async def run():
        entered, finish = asyncio.Event(), asyncio.Event()
        count = 0
        async def handler(request):
            nonlocal count
            count += 1
            if count == 3:
                entered.set()
            await finish.wait()
            return success(request)
        app = make_app(handler, multi=3)
        async with api_client(app) as client:
            lease = (await client.post("/resource/leases", json={"workload": "llm", "model": OCR_MODEL, "profile": "rtx"})).json()
            tasks = [asyncio.create_task(client.post(path, json=body_for(model=model),
                     headers={"x-ai-resource-lease": lease["lease_id"]} if "magazyn" in path else {}))
                     for path, model in (("/v1/chat/completions", MODEL),
                         ("/v1/chat/completions", RTX_MODEL),
                         ("/clients/magazyn-rtx/v1/chat/completions", OCR_MODEL))]
            await asyncio.wait_for(entered.wait(), 1)
            status = (await client.get("/status")).json()
            assert status["active_count"] == 3
            assert status["resource_manager"]["state"] == "RUNNING"
            assert all(row["active_count"] == 1 for row in status["accelerators"]["devices"])
            finish.set()
            assert all(r.status_code == 200 for r in await asyncio.gather(*tasks))
            await client.delete("/resource/leases/" + lease["lease_id"])
    asyncio.run(run())


def test_global_identity_uncertainty_and_recovery_marker():
    async def run():
        app = make_app(multi=True)
        async with api_client(app) as client:
            r = app.state.resource_leases.residencies["gpu-a"]
            r.cleanup_failed("identity", RuntimeError("mock unknown ownership domain"))
            assert r.marker.exists()
            for model in (MODEL, RTX_MODEL):
                assert (await client.post("/v1/chat/completions", json=body_for(model=model))).status_code == 503
            assert (await app.state.scheduler.snapshot())["admission_blocked"]
    asyncio.run(run())


def test_multi_queued_timeout_and_uncertain_expiry_do_not_orphan_or_block_other_expiry():
    async def run():
        s = PriorityScheduler(resource_ids=("a", "b"))
        leases = ResourceLeaseRegistry(s, ttl_seconds=.001)
        a = await leases.create(priority=1, source="a", metadata=meta("a"))
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(s.acquire(priority=0, source="queued", metadata=meta("a")), .001)
        assert (await s.snapshot())["queued_count"] == 0
        b = await leases.create(priority=1, source="b", metadata=meta("b"))
        s.resource_guard = lambda t: "a" not in t.resource_ids
        await asyncio.sleep(.005)
        assert await leases.reap_expired() == 1
        assert await s.active_ticket(a["job_id"])
        assert await s.active_ticket(b["job_id"]) is None
        assert (await leases.snapshot())["lease_count"] == 1
    asyncio.run(run())


def test_cancelled_grant_retains_uncertain_warm_ownership():
    async def run():
        s = PriorityScheduler(resource_ids=("a", "b"))
        first = await s.acquire(priority=1, source="first", metadata=meta("a"))
        task = asyncio.create_task(s.acquire(priority=1, source="cancelled", metadata=meta("a")))
        await asyncio.sleep(0)
        await s.release(first)
        s.resource_guard = lambda ticket: "a" not in ticket.resource_ids
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert (await s.snapshot())["active_count"] == 1
        b = await s.acquire(priority=1, source="b", metadata=meta("b"))
        await s.release(b)
    asyncio.run(run())


def test_lease_client_cannot_select_device_or_endpoint():
    async def run():
        app = make_app(multi=True)
        async with api_client(app) as client:
            for field in ("resource_ids", "native_url", "runtime_binding", "native_model"):
                response = await client.post("/resource/leases", json={"workload": "llm", field: "untrusted"})
                assert response.status_code == 400
            assert (await app.state.scheduler.snapshot())["active_count"] == 0
    asyncio.run(run())


@pytest.mark.parametrize("phase", ["prepare", "inference", "stream"])
def test_cancellation_keeps_cleanup_on_its_resource(phase):
    async def run():
        entered = asyncio.Event()
        class InterruptedStream(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b'data: {"choices":[{"delta":{"content":"partial"},"finish_reason":null}]}\n\n'
                entered.set()
                await asyncio.Event().wait()
        async def handler(request):
            if request.url.port == 11438:
                return success(request)
            if phase == "stream":
                return httpx.Response(200, stream=InterruptedStream(), headers={"content-type": "text/event-stream"})
            entered.set()
            await asyncio.Event().wait()
        app = make_app(handler, multi=True, gateway_native_keep_warm_model="DIRECT-QWEN4-RTX-32K")
        async with api_client(app) as client:
            assert (await client.post("/v1/chat/completions", json=body_for(model=RTX_MODEL))).status_code == 200
            b = app.state.test_natives["gpu-b"]
            b_paths = list(b.paths)
            if phase == "prepare":
                a = app.state.test_natives["gpu-a"]
                original = a.transport
                async def transport(request):
                    if request.url.path == "/models/load":
                        entered.set()
                        await asyncio.Event().wait()
                    return await original(request)
                a.transport = transport
            task = asyncio.create_task(client.post("/v1/chat/completions", json=body_for(stream=phase == "stream")))
            await asyncio.wait_for(entered.wait(), 1)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert b.paths == b_paths and b.resident == "DIRECT-QWEN4-RTX-32K"
            status = await app.state.scheduler.snapshot()
            assert status["active_count"] == (1 if phase == "prepare" else 0)
            assert app.state.resource_leases.residencies["gpu-a"].marker.exists() == (phase == "prepare")
            assert (await client.post("/v1/chat/completions", json=body_for(model=RTX_MODEL))).status_code == 200
    asyncio.run(run())


@pytest.mark.parametrize("failure", ["unknown", "timeout_before_proof", "vision", "warm_shutdown"])
def test_a01_global_fence_survives_application_restart(tmp_path, failure):
    async def run():
        app = make_app(multi=True, root=tmp_path,
                       gateway_native_keep_warm_model="DIRECT-QWEN4")
        async with api_client(app) as client:
            r = app.state.resource_leases.residencies["gpu-a"]
            if failure == "warm_shutdown":
                assert (await client.post("/v1/chat/completions", json=body_for())).status_code == 200
                app.state.test_natives["gpu-a"].child = (999, "changed")
            elif failure == "vision":
                app.state.resource_leases._block()
            else:
                r.cleanup_failed("audit", TimeoutError() if failure == "timeout_before_proof" else RuntimeError())
                assert (await client.get("/status")).json()["admission_blocked"]
        assert (tmp_path / "gpu.blocked").exists()
        original = (tmp_path / "gpu.blocked").read_bytes()
        restarted = make_app(multi=True, root=tmp_path)
        async with api_client(restarted) as client:
            assert (await client.get("/status")).json()["admission_blocked"]
            assert (await client.post("/v1/chat/completions", json=body_for(model=RTX_MODEL))).status_code == 503
        assert (tmp_path / "gpu.blocked").read_bytes() == original
    asyncio.run(run())


def test_a01_local_failure_and_crash_marker_survive_restart(tmp_path):
    async def run():
        app = make_app(multi=True, root=tmp_path)
        async with api_client(app):
            r = app.state.resource_leases.residencies["gpu-a"]
            await r.load_native("DIRECT-QWEN4")
            assert r.isolation_verified
            r.cleanup_failed("isolated_timeout", TimeoutError())
            marker = r.marker.read_bytes()
            assert marker.startswith(b"LOCAL-VERIFIED ")
        assert not (tmp_path / "gpu.blocked").exists()
        restarted = make_app(multi=True, root=tmp_path)
        async with api_client(restarted) as client:
            status = (await client.get("/status")).json()
            assert not status["admission_blocked"]
            assert status["resources"]["gpu-a"]["admission_blocked"]
            assert (await client.post("/v1/chat/completions", json=body_for(model=RTX_MODEL))).status_code == 200
        assert (tmp_path / "gpu-a.blocked").read_bytes() == marker
    asyncio.run(run())


def test_a01_unclassified_crash_marker_is_global(tmp_path):
    (tmp_path / "gpu-a.blocked").write_text("old or interrupted ownership\n")
    async def run():
        async with api_client(make_app(multi=True, root=tmp_path)) as client:
            assert (await client.get("/status")).json()["admission_blocked"]
            assert (await client.post("/v1/chat/completions", json=body_for(model=RTX_MODEL))).status_code == 503
    asyncio.run(run())


def test_a01_storage_failure_is_not_reported_as_durable(tmp_path):
    from unittest.mock import patch
    from ai_bridge.gateway.residency import GPUResidency
    async def run():
        app = make_app(multi=True, root=tmp_path)
        async with api_client(app) as client:
            r = app.state.resource_leases.residencies["gpu-a"]
            with patch.object(r, "_dirty", side_effect=OSError("storage")), \
                 patch.object(GPUResidency, "persist_fence", side_effect=OSError("storage")):
                r.cleanup_failed("storage", TimeoutError())
                assert r.snapshot()["fence_persisted"] is False
                assert (await client.get("/status")).json()["admission_blocked"]
                assert (await client.post("/v1/chat/completions", json=body_for(model=RTX_MODEL))).status_code == 503
            assert not (tmp_path / "gpu.blocked").exists()
    asyncio.run(run())


def test_a02_infeasible_legacy_does_not_fence_healthy_gpu_and_recovers():
    async def run():
        s = PriorityScheduler(resource_ids=("a", "b"))
        leases = ResourceLeaseRegistry(s)
        available = {"a": True, "b": True}
        s.resource_available = available.__getitem__
        owner = await s.acquire(priority=20, source="a", metadata=meta("a"))
        legacy = await leases.create(priority=100, source="legacy")
        available["a"] = False
        s.resource_guard = lambda t: "a" not in t.resource_ids
        await leases.heartbeat(legacy["lease_id"])
        later = await s.acquire(priority=10, source="b", metadata=meta("b"))
        assert await s.active_ticket(owner.job_id) == owner
        assert await s.active_ticket(legacy["job_id"]) is None
        with pytest.raises(RuntimeError):
            await s.release(owner)
        available["a"] = True  # Simulated verified operator recovery, never automatic.
        s.resource_guard = lambda t: True
        await s.release(owner)
        newest = await s.reserve(priority=0, source="a", metadata=meta("a"))
        assert await s.active_ticket(newest.job_id) is None
        await s.release(later)
        assert (await s.active_ticket(legacy["job_id"])).resource_ids == ("a", "b")
        await leases.release(legacy["lease_id"])
        assert await s.active_ticket(newest.job_id)
        await s.release_job(newest.job_id)
    asyncio.run(run())


@pytest.mark.parametrize("inactive", ["disabled", "unverified", "empty_disabled"])
def test_a03_inactive_third_resource_from_startup(inactive):
    def edit(data):
        third = data["accelerators"][2]
        third["enabled"] = inactive == "unverified"
        third["binding_verified"] = False
        if inactive == "empty_disabled":
            data["accelerators"][1]["native_models"] += third["native_models"]
            third["native_models"] = ()
    async def run():
        app = make_app(multi=3, registry_edit=edit)
        app.state.test_natives["gpu-c"].health_status = 503
        if inactive == "empty_disabled":
            app.state.test_natives["gpu-b"].native_ids |= {"DIRECT-OCR-RTX"}
        async with api_client(app) as client:
            for model in (MODEL, RTX_MODEL):
                assert (await client.post("/v1/chat/completions", json=body_for(model=model))).status_code == 200
            lease = await client.post("/resource/leases", json={"workload": "llm"})
            assert lease.status_code == 201
            ticket = await app.state.scheduler.active_ticket(lease.json()["job_id"])
            assert ticket.resource_ids == ("gpu-a", "gpu-b")
            await client.delete("/resource/leases/" + lease.json()["lease_id"])
            if inactive != "empty_disabled":
                assert (await client.post("/resource/leases", json={"workload": "llm", "model": OCR_MODEL, "profile": "rtx"})).status_code == 400
            health = (await client.get("/health")).json()
            assert health["status"] == "ok"
            assert set(health["scheduler"]["resources"]) == {"gpu-a", "gpu-b"}
            assert len(health["accelerators"]["devices"]) == 3
            assert health["scheduler"]["effective_capacity"] == 2
            assert not app.state.test_natives["gpu-c"].paths
            app.state.test_natives["gpu-a"].health_status = 503
            assert (await client.get("/health")).json()["status"] == "degraded"
    asyncio.run(run())


@pytest.mark.parametrize("inventory", ["foreign", "missing", "empty", "duplicate", "malformed"])
def test_a04_inventory_must_match_before_load(inventory):
    async def run():
        app = make_app(multi=True)
        async with api_client(app) as client:
            runtime = app.state.test_natives["gpu-a"]
            original = runtime.transport
            async def transport(request):
                response = await original(request)
                if request.url.path == "/models":
                    data = response.json()["data"]
                    if inventory == "foreign":
                        data.append({"id": "FOREIGN", "status": {"value": "unloaded"}})
                    elif inventory == "missing":
                        data.pop()
                    elif inventory == "empty":
                        data = []
                    elif inventory == "duplicate":
                        data.append(data[0])
                    else:
                        data[0]["status"] = {}
                    return httpx.Response(200, json={"data": data})
                return response
            runtime.transport = transport
            response = await client.post("/v1/chat/completions", json=body_for())
            assert response.status_code == 503
            assert not runtime.lifecycle
            assert (await client.get("/status")).json()["admission_blocked"]
    asyncio.run(run())


@pytest.mark.parametrize("phase", ["warm", "cleanup", "restart"])
def test_a04_inventory_drift_preserves_ownership(tmp_path, phase):
    async def run():
        app = make_app(multi=True, root=tmp_path,
                       gateway_native_keep_warm_model="DIRECT-QWEN4" if phase == "warm" else None)
        if phase == "restart":
            async with api_client(app) as client:
                assert (await client.post("/v1/chat/completions", json=body_for())).status_code == 200
            app = make_app(multi=True, root=tmp_path)
        async with api_client(app) as client:
            runtime = app.state.test_natives["gpu-a"]
            if phase == "warm":
                assert (await client.post("/v1/chat/completions", json=body_for())).status_code == 200
            if phase == "cleanup":
                def handler(request):
                    runtime.native_ids |= {"FOREIGN"}
                    return success(request)
                runtime.handler = handler
            else:
                runtime.native_ids |= {"FOREIGN"}
            response = await client.post("/v1/chat/completions", json=body_for())
            assert response.status_code == 503
            status = (await client.get("/status")).json()
            assert status["admission_blocked"]
            assert status["resources"]["gpu-a"]["active_count"] == 1
            assert (tmp_path / "gpu-a.blocked").exists()
            assert not any(action == "unload" for action, _ in runtime.lifecycle)
    asyncio.run(run())


@pytest.mark.parametrize("conflict", ["llm_profile", "vision_binding", "llm_binding"])
def test_a05_workload_conflicts_rejected_before_startup(conflict):
    def edit(data):
        if conflict == "llm_profile":
            data["accelerators"][1]["workload_classes"] = ["vision"]
        elif conflict == "vision_binding":
            data["accelerators"][0]["workload_classes"] = ["llm"]
            data["provider_bindings"] += ({"provider_id": "vision-local", "accelerator_ids": ("gpu-a",)},)
        else:
            third = data["accelerators"][2]
            data["accelerators"][1]["native_models"] += third["native_models"]
            third.update(native_models=(), enabled=False, binding_verified=False, workload_classes=["vision"])
    with pytest.raises(ValueError, match="workload"):
        make_app(multi=3, registry_edit=edit)


@pytest.mark.parametrize("count", [1, 2, 3])
def test_a06_public_capacity_contract(count):
    async def run():
        app = make_app(multi=False if count == 1 else count)
        async with api_client(app) as client:
            leases = []
            for model, profile in [(MODEL, None), (RTX_MODEL, None), (OCR_MODEL, "rtx")][:count]:
                body = {"workload": "llm", "model": model}
                if profile:
                    body["profile"] = profile
                response = await client.post("/resource/leases", json=body)
                assert response.status_code == 201
                leases.append(response.json()["lease_id"])
            status = (await client.get("/status")).json()
            assert status["active_count"] == count
            assert status["max_concurrency"] == status["effective_capacity"] == count
            assert status["per_gpu_max_concurrency"] == 1
            assert app.state.scheduler.max_concurrency == 1
            for lease in leases:
                await client.delete("/resource/leases/" + lease)
    asyncio.run(run())


def test_a01_global_write_failure_preserves_unknown_scope_in_card_marker(tmp_path):
    from unittest.mock import patch
    from ai_bridge.gateway.residency import GPUResidency
    async def run():
        app = make_app(multi=True, root=tmp_path)
        persist = GPUResidency.persist_fence
        def fail_global(marker, token):
            if marker == tmp_path / "gpu.blocked":
                raise OSError("global path unavailable")
            persist(marker, token)
        async with api_client(app):
            r = app.state.resource_leases.residencies["gpu-a"]
            await r.load_native("DIRECT-QWEN4")
            with patch.object(GPUResidency, "persist_fence", side_effect=fail_global):
                r.cleanup_failed("identity", RuntimeError("unknown ownership"))
            assert r.fence_persisted is False
            assert "GLOBAL-UNCERTAIN" in r.marker.read_text()
        assert not (tmp_path / "gpu.blocked").exists()
        async with api_client(make_app(multi=True, root=tmp_path)) as client:
            assert (await client.get("/status")).json()["admission_blocked"]
            assert (await client.post("/v1/chat/completions", json=body_for(model=RTX_MODEL))).status_code == 503
    asyncio.run(run())


@pytest.mark.parametrize("marker_name", ["gpu.blocked", "gpu-a.blocked"])
def test_a01_unreadable_fence_fails_closed(tmp_path, marker_name):
    from pathlib import Path
    from unittest.mock import patch
    original = Path.stat
    def stat(path, *args, **kwargs):
        if path == tmp_path / marker_name:
            raise PermissionError("fixture denied")
        return original(path, *args, **kwargs)
    async def run():
        app = make_app(multi=True, root=tmp_path)
        with patch.object(Path, "stat", stat):
            async with api_client(app) as client:
                assert (await client.get("/status")).json()["admission_blocked"]
                assert (await client.post("/v1/chat/completions", json=body_for(model=RTX_MODEL))).status_code == 503
    asyncio.run(run())


def test_a03_vision_legacy_ignores_disabled_future_router():
    from test_vision_engine_lifecycle import CPUContractExecutor, reserve, begin
    def edit(data):
        data["accelerators"][2].update(enabled=False, binding_verified=False)
    async def run():
        app = make_app(multi=3, registry_edit=edit, vision_executor=CPUContractExecutor())
        app.state.test_natives["gpu-c"].health_status = 503
        async with api_client(app) as client:
            path = await reserve(client)
            use = await begin(client, path)
            status = await app.state.scheduler.snapshot()
            assert status["active_count"] == 1
            assert all(row["active_count"] == 1 for row in status["resources"].values())
            assert not app.state.test_natives["gpu-c"].paths
            assert (await client.post(use + "/inspect", json={"image_id": "pcb-calibration-1"})).status_code == 200
            assert (await client.delete(use)).status_code == 200
            assert (await client.delete(path)).status_code == 200
    asyncio.run(run())


def test_a05_disabled_vision_binding_rejected_before_grant():
    from test_vision_engine_lifecycle import CPUContractExecutor
    def edit(data):
        data["accelerators"][0].update(enabled=False, binding_verified=False)
    async def run():
        app = make_app(multi=True, registry_edit=edit, vision_executor=CPUContractExecutor())
        async with api_client(app) as client:
            response = await client.post("/resource/leases", json={"workload": "vision-inspection"})
            assert response.status_code == 400
            assert (await client.get("/status")).json()["active_count"] == 0
            assert (await client.post("/v1/chat/completions", json=body_for(model=RTX_MODEL))).status_code == 200
            assert not app.state.test_natives["gpu-a"].paths
    asyncio.run(run())


def test_a04_wait_unloaded_rejects_inventory_drift_before_clean():
    async def run():
        app = make_app(multi=True)
        async with api_client(app) as client:
            runtime = app.state.test_natives["gpu-a"]
            original = runtime.transport
            async def transport(request):
                response = await original(request)
                if request.url.path == "/models/unload":
                    runtime.native_ids |= {"FOREIGN"}
                return response
            runtime.transport = transport
            with pytest.raises(ValueError, match="inventory binding mismatch"):
                await client.post("/v1/chat/completions", json=body_for())
            status = (await client.get("/status")).json()
            assert status["admission_blocked"]
            assert status["resources"]["gpu-a"]["active_count"] == 1
            assert app.state.resource_leases.residencies["gpu-a"].marker.exists()
    asyncio.run(run())


def test_a01_fsync_failure_does_not_claim_persistence():
    from unittest.mock import patch
    async def run():
        app = make_app(multi=True)
        async with api_client(app) as client:
            r = app.state.resource_leases.residencies["gpu-a"]
            await r.load_native("DIRECT-QWEN4")
            with patch("ai_bridge.gateway.residency.os.fsync", side_effect=OSError("fsync failed")):
                r.cleanup_failed("local_timeout", TimeoutError())
                assert r.snapshot()["fence_persisted"] is False
                assert (await client.get("/status")).json()["admission_blocked"]
                assert (await client.post("/v1/chat/completions", json=body_for(model=RTX_MODEL))).status_code == 503
    asyncio.run(run())

@pytest.mark.parametrize("target", ["single", "default", "other"])
@pytest.mark.parametrize("problem", ["foreign", "missing", "empty", "duplicate", "malformed", "invalid_json", "failed"])
def test_a07_readiness_rejects_invalid_inventory_without_gpu_work(target, problem):
    from importlib.util import spec_from_file_location, module_from_spec
    from unittest.mock import patch
    from native_gateway_fixture import ROOT
    spec = spec_from_file_location("wait_gateway_ready_a07", ROOT / "deploy/direct-v2/wait_gateway_ready.py")
    wait_ready = module_from_spec(spec)
    spec.loader.exec_module(wait_ready)

    async def run():
        app = make_app(multi=target != "single")
        resource = {"single": "local-primary", "default": "gpu-a", "other": "gpu-b"}[target]
        runtime = app.state.test_natives[resource]
        async with api_client(app) as client:
            # First verify the existing healthy contract, then inject a 200 response
            # whose inventory is wrong. Health probes must remain read-only.
            assert (await client.get("/health")).json()["status"] == "ok"
            assert (await client.get("/api/v1/health")).json()["readiness"]
            before = (await client.get("/status")).json()
            original = runtime.transport

            async def transport(request):
                response = await original(request)
                if request.url.path != "/models":
                    return response
                if problem == "invalid_json":
                    return httpx.Response(200, text="{")
                data = response.json()["data"]
                if problem == "foreign":
                    data.append({"id": "FOREIGN-PRIVATE", "status": {"value": "unloaded"}})
                elif problem == "missing":
                    data.pop()
                elif problem == "empty":
                    data = []
                elif problem == "duplicate":
                    data.append(data[0])
                elif problem == "malformed":
                    data[0] = None
                else:
                    data[0]["status"]["failed"] = True
                return httpx.Response(200, json={"data": data})

            runtime.transport = transport
            gateway = (await client.get("/health")).json()
            platform = (await client.get("/api/v1/health")).json()
            assert gateway["status"] == "degraded"
            assert gateway["llama_cpp"] == "invalid_inventory"
            assert platform["readiness"] is False
            assert platform["components"]["inference"]["status"] == "unavailable"
            with patch.object(wait_ready, "fetch", return_value=gateway):
                assert wait_ready.ready("gateway") is False
            after = (await client.get("/status")).json()
            for field in ("gpu_residency", "resource_evidence", "admission_blocked",
                          "active_count", "queued_count", "resource_leases"):
                assert after[field] == before[field]
            assert not any(app.state.test_root.glob("*.blocked"))
            assert all(not native.lifecycle and not native.calls for native in app.state.test_natives.values())
            assert "FOREIGN-PRIVATE" not in str(gateway) + str(platform)
            runtime.transport = original
            recovered = (await client.get("/health")).json()
            assert recovered["status"] == "ok"
            assert (await client.get("/api/v1/health")).json()["readiness"]
            with patch.object(wait_ready, "fetch", return_value=recovered):
                assert wait_ready.ready("gateway") is True
    asyncio.run(run())


@pytest.mark.parametrize("state", ["unloaded", "loading", "loaded"])
def test_a07_valid_inventory_is_ready_without_changing_ownership(state):
    async def run():
        app = make_app(multi=True)
        async with api_client(app) as client:
            runtime = app.state.test_natives["gpu-b"]
            original = runtime.transport
            async def transport(request):
                response = await original(request)
                if request.url.path == "/models":
                    data = response.json()["data"]
                    data[0]["status"]["value"] = state
                    return httpx.Response(200, json={"data": data})
                return response
            runtime.transport = transport
            before = (await client.get("/status")).json()
            assert (await client.get("/health")).json()["status"] == "ok"
            assert (await client.get("/api/v1/health")).json()["readiness"]
            assert (await client.get("/status")).json() == before
            assert not any(app.state.test_root.glob("*.blocked"))
            assert all(not native.lifecycle and not native.calls for native in app.state.test_natives.values())
    asyncio.run(run())


def test_a07_disabled_router_is_not_probed_by_platform_readiness():
    def edit(data):
        data["accelerators"][2].update(enabled=False, binding_verified=False)
    async def run():
        app = make_app(multi=3, registry_edit=edit)
        app.state.test_natives["gpu-c"].health_status = 503
        async with api_client(app) as client:
            assert (await client.get("/health")).json()["status"] == "ok"
            assert (await client.get("/api/v1/health")).json()["readiness"]
            assert not app.state.test_natives["gpu-c"].paths
            app.state.test_natives["gpu-b"].health_status = 503
            assert (await client.get("/health")).json()["llama_cpp"] == "http_503"
            assert not (await client.get("/api/v1/health")).json()["readiness"]
    asyncio.run(run())


def test_a07_rejected_inventory_is_not_positive_unload_evidence():
    async def run():
        app = make_app(multi=True)
        async with api_client(app) as client:
            runtime = app.state.test_natives["gpu-a"]
            runtime.native_ids |= {"FOREIGN"}
            response = await client.post("/v1/chat/completions", json=body_for())
            assert response.status_code == 503
            status = (await client.get("/status")).json()
            assert status["admission_blocked"]
            evidence = status["resource_evidence"]["resources"]["gpu-a"]["MODEL_UNLOADED"]["llama-cpp"]
            assert evidence["status"] == "UNKNOWN"
            assert evidence["models_unloaded"] is None
            assert not runtime.lifecycle
    asyncio.run(run())

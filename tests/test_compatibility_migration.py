"""D.5 offline client regressions; no product processes or network services."""
import argparse
import asyncio
from contextlib import asynccontextmanager
from concurrent.futures import Future
import importlib.util
import json
from pathlib import Path
import sys
import threading
from types import SimpleNamespace

import httpx
import pytest

from ai_bridge.gateway.app import create_gateway_app
from ai_bridge.settings import Settings
from native_gateway_fixture import make_app, api_client, body_for, success, MODEL, WVC_MODEL, REGISTRY

ROOT = Path(__file__).resolve().parents[1]
WVC_MODEL = "qwen3.8:27b-p4-64k-gpu-wvc-v1"


def load_tool(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


resource = load_tool("d5_resource", "tools/hermes_resource_queue.py")


@asynccontextmanager
async def gateway(handler=None):
    app=make_app(handler)
    async with api_client(app) as client:
        yield app,client


@pytest.mark.parametrize("path,priority,domain,capability",[
    ("/clients/ventilation/api/chat",10,"wvc","reasoning"),
    ("/clients/hermes/v1/chat/completions",50,"shared","chat"),
    ("/clients/hermes/v1/embeddings",50,"shared","embeddings"),
])
@pytest.mark.parametrize("status",[200,400,500])
def test_legacy_endpoints_preserve_wire_contract_and_v2_jobs(path,priority,domain,capability,status,caplog):
    async def run():
        def handler(request):
            return success(request) if status==200 else httpx.Response(status,json={"error":"fixture"})
        async with gateway(handler) as (app,client):
            response=await client.post(path,json=body_for(path,marker="PRIVATE-D5-PROMPT"))
            assert response.status_code==status
            assert response.headers["x-ai-job-id"].startswith("job_")
            assert response.headers["x-ai-request-id"].startswith("req_")
            assert response.headers["x-ai-gateway-priority"]==str(priority)
            snapshot=(await client.get("/status")).json()
            job=snapshot["recent_jobs"][-1]
            assert (job["domain"],job["capability"])==(domain,capability)
            assert job["assigned_provider"]=="llama-cpp-local"
            assert job["state"]==("completed" if status==200 else "failed")
            assert snapshot["active_count"]==snapshot["queued_count"]==0
            assert "PRIVATE-D5-PROMPT" not in json.dumps(snapshot)+caplog.text
    asyncio.run(run())


@pytest.mark.parametrize("path",["/api/tags","/clients/ventilation/api/tags",
    "/v1/models","/clients/hermes/v1/models","/clients/ventilation/v1/models"])
def test_inventory_aliases_remain_usable_while_busy(path):
    async def run():
        async with gateway() as (app,client):
            lease=(await client.post("/resource/leases",json={})).json()
            result=await asyncio.wait_for(client.get(path),1)
            assert result.status_code==200
            j=result.json()
            ids={m["id"] for m in j["data"]} if "data" in j else {m["name"] for m in j["models"]}
            assert ids==set(REGISTRY["models"])
            assert not app.state.test_native.calls and not app.state.test_native.lifecycle
            await client.delete("/resource/leases/"+lease["lease_id"])
    asyncio.run(run())


@pytest.mark.parametrize("use_gateway,base,expected", [
    (True, "http://gateway", "http://gateway/clients/ventilation"),
    (True, "http://gateway/clients/ventilation/", "http://gateway/clients/ventilation"),
    (False, "http://gateway", None),
])
def test_wvc_entrypoint_keeps_recovery_explicit(monkeypatch, use_gateway, base, expected):
    from ai_bridge.analysis import main as module
    settings = Settings(gateway_url=base, ollama_url="http://recovery", analysis_use_gateway=use_gateway,
                        gateway_priority_ventilation=17)
    monkeypatch.setattr(module, "get_settings", lambda: settings)
    monkeypatch.setattr(module, "build_parser", lambda: SimpleNamespace(parse_args=lambda: argparse.Namespace(
        log_level="INFO", end_at=None, window_minutes=15, source_id="wvc")))
    disposed = []
    monkeypatch.setattr(module, "Database", lambda url: SimpleNamespace(dispose=lambda: disposed.append(True)))
    monkeypatch.setattr(module, "VentilationAnalysisRepository", lambda db: object())
    captured = []
    def adapter(**kwargs):
        captured.append(kwargs)
        return object()
    monkeypatch.setattr(module.OllamaAdapter, "from_endpoint", adapter)
    class StopAfterConstruction(Exception):
        pass
    def service(**kwargs):
        raise StopAfterConstruction()
    monkeypatch.setattr(module, "VentilationAnalysisServiceV122", service)
    if not use_gateway:
        with pytest.raises(RuntimeError,match="direct inference bypass is disabled"):
            module.main()
        assert disposed == [True] and captured == []
        return
    with pytest.raises(StopAfterConstruction):
        module.main()
    assert disposed == [True]
    assert len(captured) == 1  # no direct-backend fallback
    assert captured[0]["base_url"] == expected
    assert captured[0]["request_priority"] == (17 if use_gateway else None)
    assert captured[0]["request_source"] == ("ventilation" if use_gateway else None)
    assert captured[0]["default_model"] == settings.ventilation_model


async def run_sync(function, **kwargs):
    # Test-only bridge: poll thread completion without relying on a sandboxed
    # event loop's cross-thread self-pipe or its default executor shutdown.
    result = Future()
    def worker():
        try:
            result.set_result(function(**kwargs))
        except BaseException as exc:
            result.set_exception(exc)
    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    async def wait():
        while not result.done():
            await asyncio.sleep(0.001)
        return result.result()
    try:
        return await asyncio.wait_for(wait(), 10)
    finally:
        thread.join(timeout=0.1)


def bridge_helper(monkeypatch, client):
    """Run the unchanged synchronous client against the real ASGI API in-process."""
    loop = asyncio.get_running_loop()
    async def request(method, path, payload):
        response = await client.request(method, path, json=payload)
        if response.is_error:
            raise resource.ResourceQueueError("admission rejected")
        return response.json()
    def sync_json(method, path, payload=None, timeout=5):
        return asyncio.run_coroutine_threadsafe(request(method, path, payload), loop).result(timeout)
    monkeypatch.setattr(resource, "_json", sync_json)
    monkeypatch.setattr(resource.ResourceLease, "start_heartbeat", lambda self: None)
    monkeypatch.setattr(resource, "_float_env", lambda name, default, low, high: 0 if "NOTICE" in name else 0.001)


async def wait_for_queue(app, count):
    async def wait():
        while (await app.state.scheduler.snapshot())["queued_count"] != count:
            await asyncio.sleep(0.001)
    await asyncio.wait_for(wait(), 3)


def test_telegram_multiuser_discord_voice_and_wvc_share_v2_queue(monkeypatch):
    async def run():
        notices, voice, upstream_calls = [], [], []
        def handler(request):
            upstream_calls.append(json.loads(request.content)["messages"][0]["content"])
            return success(request)
        async with gateway(handler) as (app, client):
            bridge_helper(monkeypatch, client)
            monkeypatch.setattr(resource, "_notify", lambda target, message: notices.append((target, message)))
            first = await run_sync(resource.acquire_resource, target="telegram:101", source="telegram-chat", queue_message="WAIT", start_message="START")
            assert notices == []
            tasks = []
            for index, (target, source) in enumerate((("telegram:202:7", "telegram-chat"), ("discord:303:9", "discord-chat")), 1):
                tasks.append(asyncio.create_task(run_sync(
                    resource.acquire_resource, target=target, source=source,
                    queue_message="WAIT", start_message="START",
                    status_callback=voice.append if source == "discord-chat" else None)))
                await wait_for_queue(app, index)
            wvc = asyncio.create_task(client.post("/clients/ventilation/api/chat", json=body_for("/clients/ventilation/api/chat",marker="WVC")))
            await wait_for_queue(app, 3)
            # Old caller receives legacy top-level fields and additive v2 metadata.
            status = (await client.get("/resource/leases/" + first.lease_id)).json()
            assert status["state"] == "active" and isinstance(status["job_id"], int)
            assert status["job"]["priority_class"] == "interactive"
            assert {binding["provider"] for binding in status["job"]["workload"]} == {"llama-cpp-local"}
            denied = await client.post(f"/resource/leases/{first.lease_id}/uses", json={"provider": "comfyui-local", "capability": "video-generation"})
            assert denied.status_code == 400
            response = await client.post("/clients/hermes/v1/chat/completions", json=body_for(marker="USER-101"), headers={"X-AI-Resource-Lease": first.lease_id, "X-AI-Resource-Lease-Release": "1"})
            assert response.status_code == 200
            assert (await asyncio.wait_for(wvc, 3)).status_code == 200
            handles = [first]
            for task, content in zip(tasks, ("USER-202", "USER-303")):
                handle = await asyncio.wait_for(task, 3)
                handles.append(handle)
                result = await client.post("/clients/hermes/v1/chat/completions", json=body_for(marker=content), headers={"X-AI-Resource-Lease": handle.lease_id, "X-AI-Resource-Lease-Release": "1"})
                assert result.status_code == 200
                assert int(result.headers["x-ai-gateway-job-id"]) == handle.job_id
            for handle in handles:
                await run_sync(handle.release)
            assert len({handle.lease_id for handle in handles}) == 3
            assert upstream_calls == ["USER-101", "WVC", "USER-202", "USER-303"]
            for target in ("telegram:202:7", "discord:303:9"):
                assert [message for recipient, message in notices if recipient == target] == ["WAIT", "START"]
            assert voice == ["queued", "active"]
            snapshot = (await client.get("/status")).json()
            assert snapshot["active_count"] == snapshot["queued_count"] == 0
            assert all(content not in json.dumps(snapshot) for content in upstream_calls)
    asyncio.run(run())


@pytest.mark.parametrize("source,explicit,providers", [
    ("telegram-chat", None, {"llama-cpp-local"}),
    ("discord-chat", None, {"llama-cpp-local"}),
    ("legacy-worker", None, {"llama-cpp-local"}),
    ("telegram-chat", "embeddings", {"llama-cpp-local"}),
])
def test_helper_adapts_known_callers_but_preserves_explicit_and_legacy_plans(monkeypatch, source, explicit, providers):
    async def run():
        async with gateway(lambda request: httpx.Response(200)) as (app, client):
            bridge_helper(monkeypatch, client)
            handle = await run_sync(resource.acquire_resource, target=None, source=source, workload=explicit, priority=73)
            result = (await client.get("/resource/leases/" + handle.lease_id)).json()
            assert result["priority"] == 73
            assert {binding["provider"] for binding in result["job"]["workload"]} == providers
            await run_sync(handle.release)
    asyncio.run(run())



def test_retired_media_workloads_are_not_admitted():
    async def run():
        async with gateway() as (app,client):
            for workload in ("media-image","media-video"):
                r=await client.post("/resource/leases",json={"workload":workload})
                assert r.status_code==400
            assert not app.state.test_native.lifecycle
    asyncio.run(run())

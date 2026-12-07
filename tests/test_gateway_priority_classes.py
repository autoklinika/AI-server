import asyncio
import json

import pytest

from ai_bridge.gateway.priority import PriorityClass, priority_for_class
from native_gateway_fixture import PATHS, WVC_MODEL, api_client, make_app, body_for, success

CLASSES = [
    ("infrastructure", 10), ("interactive-high", 25), ("interactive", 50),
    ("normal", 100), ("background", 200), ("maintenance", 300),
]


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.parametrize("name,number", CLASSES + [("critical", 10)])
def test_class_mapping(name, number):
    assert priority_for_class(name) == number
    assert [member.value for member in PriorityClass] == [name for name, _ in CLASSES]


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("name,number", CLASSES + [("critical", 10)])
@pytest.mark.anyio
async def test_all_scheduled_routes_consume_class_metadata(path, name, number):
    app = make_app()
    async with api_client(app) as client:
        body = body_for(path, priority_class=name)
        response = await client.post(path, json=body)
        assert response.status_code == 200, response.text
        assert response.headers["X-AI-Gateway-Priority"] == str(number)
        native_path, payload = app.state.test_native.calls[-1]
        assert "priority_class" not in payload
        if "ventilation" in path:
            assert payload["model"] == "DIRECT-WVC"
        assert native_path in {"/v1/chat/completions", "/v1/embeddings"}
        assert (await client.get("/status")).json()["active_count"] == 0


@pytest.mark.parametrize("path", [p for p in PATHS if not p.endswith(("/embed", "/embeddings"))])
@pytest.mark.anyio
async def test_streaming_routes_hold_priority_and_terminal(path):
    app = make_app()
    async with api_client(app) as client:
        r = await client.post(path, json=body_for(path, stream=True, priority_class="background"))
        assert r.status_code == 200 and r.headers["X-AI-Gateway-Priority"] == "200"
        if path.startswith("/api/") or "/api/chat" in path:
            assert json.loads(r.text.splitlines()[-1])["done"] is True
        else:
            assert "data: [DONE]" in r.text
        assert (await client.get("/status")).json()["active_count"] == 0


@pytest.mark.parametrize("number", [-1000, -5, 0, 10, 25, 50, 73, 100, 200, 300, 1000])
@pytest.mark.anyio
async def test_legacy_numbers_keep_exact_value_and_override_class(number):
    async with api_client(make_app()) as client:
        for extra in ({}, {"priority_class": "maintenance"}):
            response = await client.post("/api/chat", json=body_for(**extra), headers={"X-AI-Priority": str(number)})
            assert response.headers["X-AI-Gateway-Priority"] == str(number)
            lease = await client.post("/resource/leases", json={**extra, "priority": number})
            assert lease.status_code == 201
            assert lease.json()["priority"] == number
            await client.delete(f"/resource/leases/{lease.json()['lease_id']}")


@pytest.mark.parametrize("value", [None, "", "Interactive", " interactive", "unknown", "ventilation", 10, True, [], {}])
@pytest.mark.anyio
async def test_invalid_class_rejected_before_admission_even_with_numeric_override(value):
    app = make_app()
    async with api_client(app) as client:
        for path, body in (("/api/chat", body_for(priority_class=value)), ("/resource/leases", {"priority_class": value,"priority":10})):
            response = await client.post(path, json=body, headers={"X-AI-Priority": "10"})
            assert response.status_code == 400
            assert response.json() == {"detail": "invalid priority_class"}
        status = (await client.get("/status")).json()
        assert status["active_count"] == status["queued_count"] == 0
        assert status["resource_leases"]["lease_count"] == 0
        assert app.state.test_native.calls == [] and app.state.test_native.lifecycle == []


@pytest.mark.parametrize("value", ["bad", "-1001", "1001"])
@pytest.mark.anyio
async def test_invalid_legacy_numeric_still_rejected_with_class(value):
    async with api_client(make_app()) as client:
        assert (await client.post("/api/chat", json=body_for(priority_class="normal"),
                headers={"X-AI-Priority": value})).status_code == 400
        assert (await client.post("/resource/leases", json={"priority_class": "normal", "priority": value})).status_code == 400


@pytest.mark.anyio
async def test_defaults_and_native_wire():
    app = make_app(gateway_priority_ventilation=12, gateway_priority_interactive=55, gateway_priority_normal=101)
    async with api_client(app) as client:
        for path, expected in [("/clients/ventilation/api/chat", 12), ("/api/chat", 101), ("/v1/chat/completions", 55)]:
            body = body_for(path)
            response = await client.post(path, json=body)
            assert response.status_code == 200
            assert response.headers["X-AI-Gateway-Priority"] == str(expected)
            _, sent = app.state.test_native.calls[-1]
            assert sent["messages"] == body["messages"]
            assert sent["model"] == ("DIRECT-WVC" if "ventilation" in path else "DIRECT-QWEN4")
        lease = (await client.post("/resource/leases", json={})).json()
        assert lease["priority"] == 55
        await client.delete(f"/resource/leases/{lease['lease_id']}")


@pytest.mark.anyio
async def test_classes_and_legacy_requests_share_order_and_fifo_without_prompt_status(caplog):
    calls = []
    def handler(request):
        calls.append(json.loads(request.content)["messages"][0]["content"])
        return success(request)
    app = make_app(handler, gateway_max_queue_size=32)
    async with api_client(app) as client:
        blocker = await app.state.scheduler.acquire(priority=1000, source="block")
        tasks, expected = [], []
        try:
            for name, number in reversed(CLASSES):
                for suffix in ("a", "legacy", "b"):
                    marker = f"private-prompt-{name}-{suffix}"
                    body = body_for(marker=marker)
                    headers = {"X-AI-Priority": str(number)} if suffix == "legacy" else {}
                    if suffix != "legacy":
                        body["priority_class"] = name
                    tasks.append(asyncio.create_task(client.post("/api/chat", json=body, headers=headers)))
                    expected.append((number, marker))
                    await asyncio.sleep(0)
            for _ in range(1000):
                status = (await client.get("/status")).json()
                if status["queued_count"] == 18:
                    break
                await asyncio.sleep(.001)
            assert status["queued_count"] == 18
            assert "private-prompt" not in json.dumps(status)
            assert calls == []
        finally:
            await app.state.scheduler.release(blocker)
        responses = await asyncio.wait_for(asyncio.gather(*tasks), 5)
        assert all(r.status_code == 200 for r in responses)
        assert calls == [marker for _, marker in sorted(expected, key=lambda x:x[0])]
        assert (await client.get("/status")).json()["active_count"] == 0
    assert "private-prompt" not in caplog.text


@pytest.mark.anyio
async def test_class_leases_order_fifo_and_existing_lease_priority_wins():
    async with api_client(make_app(gateway_max_queue_size=32)) as client:
        blocker = (await client.post("/resource/leases", json={"priority":1000})).json()
        leases = []
        for name, number in reversed(CLASSES):
            for _ in range(2):
                response = await client.post("/resource/leases", json={"priority_class": name})
                assert response.status_code == 201
                lease = response.json()
                assert lease["priority"] == number and lease["state"] == "queued"
                leases.append(lease)
        await client.delete(f"/resource/leases/{blocker['lease_id']}")
        for lease in sorted(leases, key=lambda x:x["priority"]):
            assert (await client.get(f"/resource/leases/{lease['lease_id']}")).json()["state"] == "active"
            response = await client.post("/api/chat", json=body_for(priority_class="maintenance"),
                headers={"X-AI-Resource-Lease": lease["lease_id"], "X-AI-Priority":"-1000"})
            assert response.status_code == 200 and response.headers["X-AI-Gateway-Priority"] == str(lease["priority"])
            await client.delete(f"/resource/leases/{lease['lease_id']}")
        assert (await client.get("/status")).json()["active_count"] == 0

@pytest.mark.anyio
async def test_magazyn_rtx_requires_lease_and_preserves_its_priority():
    app = make_app()
    path = "/clients/magazyn-rtx/v1/chat/completions"
    async with api_client(app) as client:
        assert (await client.post(path, json=body_for(path))).status_code == 400
        assert not app.state.test_native.lifecycle
        lease = (await client.post("/resource/leases", json={"workload":"llm","priority":25})).json()
        try:
            response = await client.post(path, json=body_for(path,stream=True,priority_class="background"),
                headers={"X-AI-Resource-Lease":lease["lease_id"]})
            assert response.status_code == 200 and "data: [DONE]" in response.text
            assert response.headers["X-AI-Gateway-Priority"] == "25"
            assert app.state.test_native.calls[-1][1]["model"] == "DIRECT-OCR-RTX"
        finally:
            await client.delete(f"/resource/leases/{lease['lease_id']}")

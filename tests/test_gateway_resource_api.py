import asyncio

import pytest

from native_gateway_fixture import api_client, make_app, body_for


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_leased_hermes_request_can_release_slot_on_response():
    app = make_app()
    async with api_client(app) as client:
        lease = (await client.post("/resource/leases", json={"source": "telegram-chat","workload":"llm"})).json()
        response = await client.post("/clients/hermes/v1/chat/completions",
            json=body_for("/clients/hermes/v1/chat/completions"),
            headers={"X-AI-Resource-Lease": lease["lease_id"], "X-AI-Resource-Lease-Release":"1"})
        assert response.status_code == 200
        assert response.headers["X-AI-Job-Id"] == lease["job"]["job_id"]
        status = (await client.get("/status")).json()
        assert status["active_count"] == status["resource_leases"]["lease_count"] == 0
        assert app.state.test_native.lifecycle == [("load","DIRECT-QWEN4"),("unload","DIRECT-QWEN4")]


@pytest.mark.anyio
async def test_external_lease_survives_native_request_until_explicit_release():
    app = make_app()
    async with api_client(app) as client:
        lease = (await client.post("/resource/leases", json={"workload":"llm"})).json()
        path = "/resource/leases/" + lease["lease_id"]
        response = await client.post("/v1/chat/completions", json=body_for(),
            headers={"X-AI-Resource-Lease":lease["lease_id"]})
        assert response.status_code == 200
        pending = asyncio.create_task(client.post("/v1/embeddings",json=body_for("/v1/embeddings")))
        try:
            for _ in range(1000):
                status = (await client.get("/status")).json()
                if status["queued_count"] == 1:break
                await asyncio.sleep(.001)
            assert status["active_count"] == status["queued_count"] == 1
            assert not pending.done() and app.state.test_native.resident is None
        finally:
            await client.delete(path)
        assert (await asyncio.wait_for(pending,2)).status_code == 200
        assert (await client.get("/status")).json()["active_count"] == 0

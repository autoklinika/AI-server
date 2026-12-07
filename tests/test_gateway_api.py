"""Public and legacy wire contracts over the actual native Gateway."""
import asyncio
import json

import httpx
import pytest

from native_gateway_fixture import api_client, make_app, body_for, success, MODEL, WVC_MODEL


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.parametrize("path,priority,native_model",[
    ("/api/chat",100,"DIRECT-QWEN4"),
    ("/v1/chat/completions",50,"DIRECT-QWEN4"),
    ("/clients/ventilation/api/chat",10,"DIRECT-WVC"),
    ("/clients/ventilation/v1/chat/completions",10,"DIRECT-WVC"),
    ("/clients/hermes/v1/chat/completions",50,"DIRECT-QWEN4"),
    ("/clients/hermes/v1/embeddings",50,"DIRECT-BGE"),
])
@pytest.mark.anyio
async def test_client_defaults_and_native_mapping(path,priority,native_model):
    app=make_app()
    async with api_client(app) as client:
        response=await client.post(path,json=body_for(path))
        assert response.status_code==200,response.text
        assert response.headers["X-AI-Gateway-Priority"]==str(priority)
        assert app.state.test_native.calls[-1][1]["model"]==native_model
        if native_model=="DIRECT-WVC":
            assert response.json()["model"]==WVC_MODEL
        elif native_model=="DIRECT-QWEN4":
            assert response.json()["model"]==MODEL
        assert (await client.get("/status")).json()["active_count"]==0


@pytest.mark.anyio
async def test_stream_holds_slot_until_terminal():
    started,release=asyncio.Event(),asyncio.Event()
    calls=[]
    class Stream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'data: {"choices":[{"delta":{"content":"first"},"finish_reason":null}]}\n\n'
            started.set()
            await release.wait()
            yield b'data: {"choices":[{"delta":{"content":"last"},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n'
        async def aclose(self):
            pass
    def handler(request):
        calls.append(json.loads(request.content)["model"])
        return httpx.Response(200,stream=Stream()) if len(calls)==1 else success(request)
    app=make_app(handler)
    async with api_client(app) as client:
        first=asyncio.create_task(client.post("/v1/chat/completions",json=body_for(stream=True)))
        await asyncio.wait_for(started.wait(),2)
        second=asyncio.create_task(client.post("/v1/embeddings",json=body_for("/v1/embeddings")))
        try:
            for _ in range(1000):
                status=(await client.get("/status")).json()
                if status["queued_count"]==1:break
                await asyncio.sleep(.001)
            assert status["active_count"]==status["queued_count"]==1
            assert calls==["DIRECT-QWEN4"] and not second.done()
        finally:
            release.set()
        results=await asyncio.wait_for(asyncio.gather(first,second),3)
        assert all(r.status_code==200 for r in results)
        assert "data: [DONE]" in results[0].text
        assert calls==["DIRECT-QWEN4","DIRECT-BGE"]
        assert app.state.test_native.lifecycle==[
            ("load","DIRECT-QWEN4"),("unload","DIRECT-QWEN4"),
            ("load","DIRECT-BGE"),("unload","DIRECT-BGE")]


@pytest.mark.parametrize("path,body",[
    ("/api/generate",{"model":MODEL,"prompt":"fixture"}),
    ("/api/chat",{"model":"not-enabled","messages":[]}),
    ("/v1/chat/completions",{"model":MODEL,"messages":[],"device":"Vulkan0"}),
    ("/v1/chat/completions",{"model":MODEL,"messages":[],"lora":"fixture"}),
    ("/api/chat",{"model":MODEL,"messages":[],"options":{"num_ctx":123}}),
])
@pytest.mark.anyio
async def test_unsupported_runtime_controls_and_removed_route_do_not_admit(path,body):
    app=make_app()
    async with api_client(app) as client:
        response=await client.post(path,json=body)
        assert response.status_code==400
        assert not app.state.test_native.calls and not app.state.test_native.lifecycle
        status=(await client.get("/status")).json()
        assert status["active_count"]==status["queued_count"]==0 and not status["recent_jobs"]

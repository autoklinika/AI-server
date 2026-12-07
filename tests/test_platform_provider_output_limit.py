"""Native request translation and output budgets through admitted Platform API."""
import pytest

from native_gateway_fixture import make_app,api_client,MODEL,RTX_MODEL,REGISTRY


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_gateway_llm_adapter_forwards_output_token_limit():
    app=make_app(benchmark_model_allowlist=MODEL)
    async with api_client(app) as client:
        response=await client.post("/api/v1/benchmarks/ai",json={
            "model":MODEL,"capability":"structured-generation","messages":[{"role":"user","content":"fixture"}],
            "response_schema":{"type":"object"},"max_output_tokens":321,
            "num_ctx":65536,"num_gpu":REGISTRY["models"][MODEL]["num_gpu"]})
        assert response.status_code==200,response.text
        sent=app.state.test_native.calls[-1][1]
        assert sent["max_tokens"]==321 and sent["chat_template_kwargs"]["enable_thinking"] is False
        assert sent["response_format"]["json_schema"]["schema"]=={"type":"object"}
        assert response.json()["usage"]["output_tokens"]==1
        assert (await client.get("/status")).json()["active_count"]==0


@pytest.mark.anyio
async def test_rtx_profile_uses_its_fixed_context_and_thinking_control():
    app=make_app(benchmark_model_allowlist=RTX_MODEL)
    async with api_client(app) as client:
        response=await client.post("/api/v1/benchmarks/ai",json={
            "model":RTX_MODEL,"capability":"structured-generation","messages":[{"role":"user","content":"fixture"}],
            "response_schema":{"type":"object"},
            "num_ctx":32768,"num_gpu":REGISTRY["models"][RTX_MODEL]["num_gpu"]})
        assert response.status_code==200,response.text
        sent=app.state.test_native.calls[-1][1]
        assert sent["model"]=="DIRECT-QWEN4-RTX-32K"
        assert sent["chat_template_kwargs"]=={"enable_thinking":False}


@pytest.mark.anyio
async def test_allowlist_alone_cannot_enable_unregistered_model():
    app=make_app(benchmark_model_allowlist="gpt-oss:20b")
    async with api_client(app) as client:
        response=await client.post("/api/v1/benchmarks/ai",json={
            "model":"gpt-oss:20b","capability":"structured-generation",
            "response_schema":{"type":"object"},
            "messages":[{"role":"user","content":"fixture"}]})
        assert response.status_code==503
        assert response.json()["error"]["code"]=="provider_unavailable"
        assert not app.state.test_native.lifecycle
        assert (await client.get("/status")).json()["active_count"]==0

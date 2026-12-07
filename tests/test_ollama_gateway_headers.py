import httpx
import pytest

from ai_bridge.ollama.client import OllamaClient


def _success_response() -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "model": "qwen3.6:35b",
            "choices": [{"message": {"role": "assistant", "content": '{"status":"ok"}'}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_duration": 123},
        },
        request=httpx.Request("POST", "http://gateway/api/chat"),
    )


def test_gateway_metadata_is_sent_as_headers(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_post(url, *, json, headers, timeout):
        captured["url"] = url
        captured["headers"] = headers
        return _success_response()

    monkeypatch.setattr(httpx, "post", fake_post)
    client = OllamaClient(
        base_url="http://127.0.0.1:11435",
        request_source="ventilation",
        request_priority=10,
    )
    result = client.chat_structured(
        model="qwen3.6:35b",
        messages=[{"role": "user", "content": "test"}],
        response_schema={"type": "object"},
    )

    assert result.content == '{"status":"ok"}'
    assert captured["headers"] == {
        "X-AI-Source": "ventilation",
        "X-AI-Priority": "10",
    }


@pytest.mark.parametrize("url",["http://127.0.0.1:11434","http://127.0.0.1:11437","http://other.test:11435"])
def test_direct_backend_is_rejected_before_network(monkeypatch,url):
    monkeypatch.setattr(httpx,"post",lambda *a,**k:pytest.fail("direct backend call"))
    with pytest.raises(ValueError,match="existing Gateway"):
        OllamaClient(base_url=url)

def test_embedding_request_uses_gateway_headers_and_validates_vectors(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_post(url, *, json, headers, timeout):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        return httpx.Response(
            200,
            json={
                "model": "qwen3-embedding:0.6b",
                "data": [{"index":0,"embedding":[0.1,0.2,0.3]}],
                "usage": {"prompt_tokens":4,"total_duration":2_000_000},
            },
            request=httpx.Request("POST", "http://gateway/api/embed"),
        )

    monkeypatch.setattr(httpx, "post", fake_post)
    client = OllamaClient(
        base_url="http://127.0.0.1:11435",
        request_source="knowledge-embedding",
        request_priority=100,
    )
    result = client.embed(
        model="qwen3-embedding:0.6b",
        inputs=("SPN 107",),
        keep_alive="5m",
    )

    assert captured["url"] == "http://127.0.0.1:11435/v1/embeddings"
    assert captured["headers"] == {
        "X-AI-Source": "knowledge-embedding",
        "X-AI-Priority": "100",
    }
    assert captured["json"] == {
        "model": "qwen3-embedding:0.6b",
        "input": ["SPN 107"],
        "truncate": True,
    }
    assert result.embeddings == ((0.1, 0.2, 0.3),)

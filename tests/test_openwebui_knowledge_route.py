"""Regression: the existing local search stays intact, scoped callers cannot bypass retrieval."""
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
from ai_bridge.settings import Settings
from ai_bridge.platform import api
from ai_bridge.platform.openwebui_knowledge_scope import ScopeError


@pytest.mark.parametrize("role,namespace,types,endpoint,want", [
    ("admin", "ecu-repair", ["documentation"], "/knowledge/search/openwebui", 200),
    ("workshop", "ecu-repair", ["documentation"], "/knowledge/search/openwebui", 403),
    ("workshop", "automotive-electronics", ["vendor-datasheet"], "/knowledge/search/openwebui", 200),
    ("admin", "ecu-repair-legacy", ["documentation"], "/knowledge/search/openwebui", 403),
    ("invalid", "automotive-electronics", ["vendor-datasheet"], "/knowledge/search/openwebui", 401),
    (None, "ecu-repair", ["documentation"], "/knowledge/search", 200),
])
def test_scoped_route(monkeypatch, role, namespace, types, endpoint, want):
    calls = []

    class Runtime:
        def search(self, query, **kwargs):
            calls.append(query)
            return SimpleNamespace(backend="test", duration_ms=0, results=[])

        def close(self):
            pass

    async def auth(token, group):
        assert group == "test"
        if token in ("Bearer admin", "Bearer workshop"):
            return token.split()[1]
        raise ScopeError(401, "unauthorized")

    monkeypatch.setattr(api, "authenticate", auth)
    app = api.create_platform_app(
        None,
        Settings(_env_file=None, knowledge_openwebui_workshop_group_id="test"),
        policy=api.LocalServicePolicy(None),
        knowledge_runtime_factory=Runtime,
    )
    headers = {"Authorization": "Bearer " + role} if role else {}
    with TestClient(app, client=("127.0.0.1", 12345)) as c:
        r = c.post(endpoint, headers=headers, json={
            "query": "probe", "context": {"domain": "ecu-repair"},
            "namespaces": [namespace], "source_types": types,
            "mode": "hybrid", "limit": 5,
        })
    assert r.status_code == want, r.text
    assert len(calls) == (1 if want == 200 else 0)

"""Scoped service credential regression. Synthetic DEV data only."""
import hashlib
import re
import secrets

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from magazyn.server import create_app

ENV = "MAGAZYN_OPENWEBUI_READ_TOKEN_SHA256"
ALLOWED = {
    ("GET", "/api/items"),
    ("GET", "/api/items/{item_id}"),
    ("GET", "/api/locations"),
}
BASE_URL = "https://magazyn.example.invalid"
ADMIN_PASSWORD = "synthetic-admin-password-123"
WORKER_PASSWORD = "synthetic-worker-password-456"


def login(client, username, password):
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return {"X-CSRF-Token": response.json()["csrf"]}


def snapshot(store):
    with store.connect() as con:
        return list(con.iterdump())


@pytest.fixture
def scenario(tmp_path, monkeypatch):
    monkeypatch.setenv("MAGAZYN_ENV", "dev")
    token = secrets.token_hex(32)
    monkeypatch.setenv(ENV, hashlib.sha256(token.encode("ascii")).hexdigest())
    path = tmp_path / "synthetic.sqlite3"
    app = create_app(str(path), secure_cookie=True)
    store = app.state.store
    store.create_user("test-admin", ADMIN_PASSWORD, "admin")
    store.create_user("test-worker", WORKER_PASSWORD, "user")
    with TestClient(app, base_url=BASE_URL) as admin, TestClient(app, base_url=BASE_URL) as service:
        csrf = login(admin, "test-admin", ADMIN_PASSWORD)
        loc = admin.post("/api/locations", json={"code": "TEST-A"}, headers=csrf)
        assert loc.status_code == 201
        loc_id = loc.json()["id"]
        item = admin.post("/api/items", json={
            "kind": "part", "designation": "TEST-PART", "manufacturer": "Test",
            "primary_number": "TEST-123",
            "numbers": [{"number": "ALIAS-123", "number_type": "other"}],
        }, headers=csrf)
        assert item.status_code == 201
        item_id = item.json()["id"]
        stock = admin.post("/api/stock", json={
            "item_id": item_id, "location_id": loc_id, "quantity": 3,
            "action": "receive",
        }, headers=csrf)
        assert stock.status_code == 201
        empty = admin.post("/api/items", json={
            "kind": "part", "designation": "TEST-EMPTY",
        }, headers=csrf)
        assert empty.status_code == 201
        yield app, store, admin, service, token, item_id, loc_id, csrf


def test_read_contract_and_no_database_changes(scenario):
    app, store, admin, service, token, item, location, _ = scenario
    before = snapshot(store)
    auth = {"Authorization": f"Bearer {token}"}
    for path in ("/api/items?q=ALIAS123", f"/api/items?location_id={location}",
                 f"/api/items/{item}", "/api/locations", "/api/items?available=false"):
        expected = admin.get(path)
        actual = service.get(path, headers=auth)
        assert actual.status_code == expected.status_code == 200
        assert actual.json() == expected.json()
        assert token not in actual.text
        assert "set-cookie" not in actual.headers
    result = service.get("/api/items?q=TEST123", headers=auth).json()
    assert len(result) == 1 and result[0]["id"] == item and result[0]["total"] == 3
    detail = service.get(f"/api/items/{item}", headers=auth).json()
    assert detail["total"] == 3
    assert [(b["location_id"], b["quantity"]) for b in detail["balances"]] == [(location, 3)]
    assert service.get("/api/items?q=NOT-FOUND", headers=auth).json() == []
    assert service.get("/api/items/999999999", headers=auth).status_code == 404
    assert service.get("/api/items?limit=501", headers=auth).status_code == 422
    assert service.get("/api/items", headers={"Authorization": f"bEaReR {token}"}).status_code == 200
    assert not service.cookies
    assert snapshot(store) == before


def test_every_other_protected_route_rejects_token(scenario):
    app, store, _, service, token, item, location, csrf = scenario
    before = snapshot(store)
    discovered = {
        (method, route.path)
        for route in app.routes if isinstance(route, APIRoute)
        for method in route.methods
        if any(d.call.__name__ == "require_inventory_read" for d in route.dependant.dependencies)
    }
    assert discovered == ALLOWED
    denied = set()
    for route in app.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith("/api/"):
            continue
        if route.path == "/api/auth/login":  # public login still requires valid credentials
            continue
        for method in route.methods:
            if (method, route.path) in ALLOWED:
                continue
            def path_value(match):
                return {"item_id": str(item), "location_id": str(location),
                        "provider": "telegram", "supplier": "tme"}.get(match[1], "1")
            path = re.sub(r"\{([^}]+)\}", path_value, route.path)
            headers = {"Authorization": f"Bearer {token}", **csrf,
                       "X-User-Role": "admin", "X-User-Id": "1"}
            kwargs = {"json": {}} if method in {"POST", "PUT", "PATCH", "DELETE"} else {}
            response = service.request(method, path, headers=headers, **kwargs)
            assert response.status_code == 401, (method, route.path, response.status_code)
            denied.add((method, route.path))
    assert len(denied) >= 50
    assert service.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    assert snapshot(store) == before


def test_missing_invalid_duplicate_and_cookie_only_credentials(scenario):
    _, store, admin, service, token, item, _, _ = scenario
    before = snapshot(store)
    wrong = "0" * 64 if token != "0" * 64 else "1" * 64
    invalid = ["", "Bearer", f"Basic {token}", f"Bearer {wrong}", f"Bearer {token} extra",
               f"Bearer  {token}", f"Bearer {token.upper()}"]
    for path in ("/api/items", f"/api/items/{item}", "/api/locations"):
        assert service.get(path).status_code == 401
        for value in invalid:
            headers = {"Authorization": value}
            assert service.get(path, headers=headers).status_code == 401
            # A present but invalid Authorization header must never fall back to a real cookie.
            assert admin.get(path, headers=headers).status_code == 401
        duplicates = [("Authorization", f"Bearer {token}"), ("Authorization", f"Bearer {wrong}")]
        assert service.get(path, headers=duplicates).status_code == 401
        assert admin.get(path, headers=duplicates).status_code == 401
        assert service.get(path, headers={"Cookie": f"magazyn_session={token}"}).status_code == 401
        assert service.get(path, headers={"X-User-Id": "1", "X-User-Role": "admin",
                                           "X-Forwarded-For": "127.0.0.1"}).status_code == 401
    assert snapshot(store) == before


@pytest.mark.parametrize("configured", [None, "", "invalid", "0" * 63, "0" * 64, "A" * 64])
def test_disabled_or_mismatched_configuration_preserves_sessions(scenario, monkeypatch, configured):
    _, store, _, _, token, item, _, _ = scenario
    if configured is None:
        monkeypatch.delenv(ENV, raising=False)
    else:
        monkeypatch.setenv(ENV, configured)
    disabled = create_app(store.path, secure_cookie=True)
    with TestClient(disabled, base_url=BASE_URL) as c:
        for path in ("/api/items", f"/api/items/{item}", "/api/locations"):
            assert c.get(path, headers={"Authorization": f"Bearer {token}"}).status_code == 401
        login(c, "test-admin", ADMIN_PASSWORD)
        assert c.get("/api/items").status_code == 200
        assert c.get(f"/api/items/{item}").status_code == 200
        assert c.get("/api/locations").status_code == 200


def test_legacy_roles_csrf_logout_unchanged(scenario):
    app, _, admin, service, token, item, location, admin_csrf = scenario
    assert admin.get("/api/auth/me").json()["role"] == "admin"
    assert admin.post("/api/locations", json={"code": "TEST-B"}).status_code == 403
    assert admin.post("/api/locations", json={"code": "TEST-B"}, headers=admin_csrf).status_code == 201
    with TestClient(app, base_url=BASE_URL) as worker:
        csrf = login(worker, "test-worker", WORKER_PASSWORD)
        assert worker.get("/api/items").status_code == 200
        assert worker.get(f"/api/items/{item}").status_code == 200
        assert worker.get("/api/locations").status_code == 200
        assert worker.get("/api/auth/me").json()["role"] == "user"
        assert worker.get("/api/users").status_code == 403
        assert worker.post("/api/locations", json={"code": "TEST-C"}, headers=csrf).status_code == 403
        stock = {"item_id": item, "location_id": location, "quantity": 1, "action": "receive"}
        assert worker.post("/api/stock", json=stock).status_code == 403
        assert worker.post("/api/stock", json=stock, headers=csrf).status_code == 201
        assert worker.post("/api/auth/logout", headers=csrf).status_code == 200
        assert worker.get("/api/items").status_code == 401
    assert service.get(f"/api/items/{item}", headers={"Authorization": f"Bearer {token}"}).json()["total"] == 4

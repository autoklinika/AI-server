"""Regression coverage for the CM5 AUTO telemetry contract and batch replay."""

from copy import deepcopy
from hashlib import sha256
import json

import pytest
from sqlalchemy import select

from ai_bridge.domains.wvc.profiles.schemas import VentilationTelemetryBatch
from ai_bridge.domains.wvc.storage.models import TelemetryBatchRecord, TelemetrySampleRecord
from test_api import batch, sample


ENDPOINT = "/api/v1/ventilation/telemetry/batches"
AUTO_STATE = {
    "active": True,
    "enabled": True,
    "mode": "AUTO",
    "control_owner": "ventilation-core",
    "fault_latched": False,
    "hold": False,
    "zones": {},
    "last_action": None,
}


@pytest.mark.parametrize("mode", ["AUTO", "MANUAL"])
def test_accept_and_preserve_cm5_active_auto(client, mode):
    payload = batch("auto-batch", [sample("auto-sample", 1)])
    metrics = payload["samples"][0]["metrics"]
    metrics["mode"] = mode
    metrics["active_auto"] = deepcopy(AUTO_STATE)

    response = client.post(ENDPOINT, json=payload)
    assert response.status_code == 200, response.text
    assert response.json()["stored"] == 1
    assert response.json()["rejected"] == 0

    with client.app.state.database.session() as session:
        record = session.scalar(select(TelemetrySampleRecord))
        assert record.metrics["mode"] == mode
        assert record.metrics["active_auto"] == AUTO_STATE

    retry = client.post(ENDPOINT, json=payload)
    assert retry.status_code == 200, retry.text
    assert retry.json()["stored"] == 0
    assert retry.json()["duplicates"] == 1


@pytest.mark.parametrize("explicit_null", [False, True])
def test_pre_auto_batch_hash_replay_remains_idempotent(client, explicit_null):
    payload = batch("legacy-batch", [sample("legacy-sample", 1)])
    first = client.post(ENDPOINT, json=payload)
    assert first.status_code == 200, first.text

    # Reconstruct the exact pre-AUTO canonical JSON used in historical batch
    # hashes. Preserve all other model defaults and normalized timestamps.
    legacy = VentilationTelemetryBatch.model_validate(payload).model_dump(mode="json")
    for item in legacy["samples"]:
        item["metrics"].pop("active_auto", None)
    canonical = json.dumps(
        legacy, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    old_hash = sha256(canonical.encode("utf-8")).hexdigest()
    with client.app.state.database.session() as session:
        record = session.scalar(select(TelemetryBatchRecord))
        record.payload_hash = old_hash

    retry_payload = deepcopy(payload)
    if explicit_null:
        retry_payload["samples"][0]["metrics"]["active_auto"] = None
    retry = client.post(ENDPOINT, json=retry_payload)
    assert retry.status_code == 200, retry.text
    assert retry.json()["stored"] == 0
    assert retry.json()["duplicates"] == 1

    changed = deepcopy(payload)
    changed["samples"][0]["metrics"]["setpoints"]["supply_voltage"] = 7.0
    assert client.post(ENDPOINT, json=changed).status_code == 409

    changed = deepcopy(payload)
    changed["samples"][0]["metrics"]["active_auto"] = deepcopy(AUTO_STATE)
    assert client.post(ENDPOINT, json=changed).status_code == 409

    with client.app.state.database.session() as session:
        record = session.scalar(select(TelemetryBatchRecord))
        assert record.payload_hash == old_hash


def test_active_auto_wrong_type_and_unknown_extension_still_rejected(client):
    payload = batch("invalid-auto", [sample("invalid-auto-sample", 1)])
    metrics = payload["samples"][0]["metrics"]
    metrics["active_auto"] = ["not an object"]
    assert client.post(ENDPOINT, json=payload).status_code == 422
    metrics["active_auto"] = deepcopy(AUTO_STATE)
    metrics["unknown_extension"] = True
    assert client.post(ENDPOINT, json=payload).status_code == 422


def test_live_openapi_declares_auto_telemetry_without_control_endpoints(client):
    schema = client.get("/openapi.json").json()
    metrics = schema["components"]["schemas"]["VentilationMetrics"]["properties"]
    assert "AUTO" in metrics["mode"]["enum"]
    assert "active_auto" in metrics
    assert client.get("/health").json()["control_commands_supported"] is False
    forbidden = ("control", "command", "set-speed", "actuator")
    assert all(not any(word in path.lower() for word in forbidden) for path in schema["paths"])

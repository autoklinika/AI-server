import json
from pathlib import Path
import sys

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "deploy/stage-k"))
import crt_dr
import k5_retention
from ai_bridge.api.app import create_app
from ai_bridge.settings import Settings

TABLES = {"ventilation_ingest_batches", "ventilation_telemetry_raw", "ventilation_analysis_runs"}


def test_migration_removes_only_wvc_and_can_recreate_schema(monkeypatch, tmp_path):
    url = f"sqlite+pysqlite:///{tmp_path / 'db.sqlite'}"
    monkeypatch.setenv("AI_BRIDGE_DATABASE_URL", url)
    config = Config(str(ROOT / "alembic.ini"))
    command.upgrade(config, crt_dr.REVISION)
    engine = create_engine(url)
    original = set(inspect(engine).get_table_names())
    assert TABLES <= original
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO ventilation_ingest_batches(id,schema_version,source_id,batch_id,created_at,received_at,sample_count,payload_hash) VALUES(1,1,'test','test','2026-01-01','2026-01-01',0,'test')"))
    with pytest.raises(RuntimeError, match="verify the independent archive"):
        command.upgrade(config, "head")
    assert set(inspect(engine).get_table_names()) == original
    config.cmd_opts = type("Args", (), {"x": ["retire_wvc=verified", "wvc_counts=0,0,1"]})()
    command.upgrade(config, "head")
    assert set(inspect(engine).get_table_names()) == original - TABLES
    command.downgrade(config, crt_dr.REVISION)
    assert set(inspect(engine).get_table_names()) == original
    engine.dispose()


def test_disabled_adapter_does_not_install_routes():
    app = create_app(Settings(wvc_enabled=False))
    assert not hasattr(app.state, "ventilation_repository")
    assert not any(getattr(r, "path", "").startswith("/api/v1/ventilation/") for r in app.routes)


def test_stage_k_retention_supports_mixed_schema(tmp_path):
    root = tmp_path / "AI_Platform"
    ids = ("20260101T000000Z", "20260102T000000Z", "20260103T000000Z")
    for idx, ident in enumerate(ids):
        version = crt_dr.REVISION if idx == 0 else crt_dr.WVC_RETIRED_REVISION
        domains = ["Knowledge", "WVC"] if idx == 0 else ["Knowledge"]
        for domain in domains:
            d = root / domain / "manifests" / "daily" / ident
            d.mkdir(parents=True)
            (d / "manifest.json").write_text(json.dumps({"status":"COMPLETE","backup_id":ident,"postgres":{"schema_version":version,"table_counts":{}}}))
            (d / "COMPLETE").write_text(ident)
        d = root / "_Shared/PostgreSQL/ai_bridge/daily" / ident
        d.mkdir(parents=True)
        (d / "ai_bridge.dump").write_bytes(b"fixture")
    assert k5_retention.prune_k2(root, "daily", 1) == list(reversed(ids[:2]))
    assert (root / "Knowledge/manifests/daily" / ids[2]).exists()

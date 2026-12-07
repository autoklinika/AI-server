"""Deployment safety and production opt-in. CPU-only, no service mutations."""
import importlib.util
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from ai_bridge.gateway.app import create_gateway_app
from ai_bridge.settings import Settings
from test_gateway_priority_classes import api_client
from test_vision_engine_lifecycle import make

@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.mark.anyio
async def test_production_default_does_not_connect_to_radio(tmp_path, monkeypatch):
    import ai_bridge.gateway.vision_radio_client as client
    def unexpected(): raise AssertionError('default must not connect')
    monkeypatch.setattr(client, 'RadioExecutorClient', unexpected)
    app, _ = make(tmp_path)
    async with api_client(app) as connection:
        status = (await connection.get('/status')).json()
        assert next(e for e in status['resource_manager']['engines'] if e['id'] == 'vision')['execution_available'] is False
        assert app.state.resource_leases.vision_executor is None


@pytest.mark.anyio
async def test_explicit_opt_in_registers_only_the_fixed_radio_client(tmp_path, monkeypatch):
    import ai_bridge.gateway.vision_radio_client as client
    runtime = SimpleNamespace(available=lambda: True, resource_id='local-primary')
    monkeypatch.setattr(client, 'RadioExecutorClient', lambda: runtime)
    app, _ = make(tmp_path, gateway_vision_radio_enabled=True)
    async with api_client(app) as connection:
        status = (await connection.get('/status')).json()
        assert next(e for e in status['resource_manager']['engines'] if e['id'] == 'vision')['execution_available'] is True
        assert app.state.resource_leases.vision_executor is runtime


def test_explicit_opt_in_refuses_an_unavailable_supervisor(tmp_path, monkeypatch):
    import ai_bridge.gateway.vision_radio_client as client
    monkeypatch.setattr(client, 'RadioExecutorClient', lambda: SimpleNamespace(available=lambda: False))
    with pytest.raises(RuntimeError, match='supervisor unavailable'):
        create_gateway_app(Settings(_env_file=None, gateway_gpu_marker=tmp_path / 'marker',
                                    gateway_vision_radio_enabled=True))


def test_radio_opt_in_requires_the_existing_exclusive_slot():
    with pytest.raises(RuntimeError, match='single-slot RM'):
        create_gateway_app(Settings(_env_file=None, gateway_vision_radio_enabled=True,
                                    gateway_max_concurrency=2))

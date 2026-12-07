"""Offline regression; run directly with the installed Gateway venv (no pytest).

HERMES_BEFORE_APP may point to the incident's before-app.py to demonstrate the
same assertions failing before the fix. All provider I/O uses MockTransport;
router/child proof is fake, while response, middleware, RM and leases are real.
"""
import asyncio
from contextlib import asynccontextmanager
import importlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import anyio
import httpx
from starlette.requests import Request

from ai_bridge.settings import Settings
from ai_bridge.gateway import residency as residency_module
from ai_bridge.gateway import scheduler as scheduler_module


if os.environ.get("HERMES_BEFORE_APP"):
    spec = importlib.util.spec_from_file_location(
        "ai_bridge.gateway.hermes_before", os.environ["HERMES_BEFORE_APP"])
    gateway = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gateway)
    before_residency = Path(os.environ["HERMES_BEFORE_APP"]).with_name("before-residency.py")
    spec = importlib.util.spec_from_file_location("ai_bridge.gateway.hermes_before_residency", before_residency)
    residency_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(residency_module)
    gateway.GPUResidency = residency_module.GPUResidency
else:
    gateway = importlib.import_module("ai_bridge.gateway.app")


PUBLIC = "qwen3.8:27b-p4-64k-gpu-p511"
EVENT = {"model": "DIRECT-P511", "choices": [{"delta": {
    "content": "fixture", "reasoning_content": "reasoning fixture",
    "tool_calls": [{"index": 0, "id": "call_fixture", "type": "function",
                    "function": {"name": "fixture", "arguments": "{}"}}]},
    "finish_reason": "tool_calls"}]}
SSE = ("data: " + json.dumps(EVENT) + "\n\n").encode()


class FakeBody(httpx.AsyncByteStream):
    def __init__(self, rig):
        self.rig = rig

    async def __aiter__(self):
        r = self.rig
        r.events.append("iterate")
        if r.mode == "wait_first":
            r.waiting.set()
            await anyio.sleep_forever()
        if r.mode == "read_error":
            raise httpx.ReadError("fixture")
        yield SSE
        if r.mode == "eof":
            return
        if r.mode == "wait_next":
            r.waiting.set()
            await anyio.sleep_forever()
        yield b"data: [DONE]\n\n"

    async def aclose(self):
        r = self.rig
        r.events.append("close_start")
        r.closing.set()
        await anyio.lowlevel.checkpoint()
        if r.failure == "close":
            raise RuntimeError("fixture close failure")
        if r.failure == "close_timeout":
            await anyio.sleep_forever()
        r.events.append("close_done")


class Rig:
    def __init__(self, root, mode="full", failure=None):
        self.root, self.mode, self.failure = root, mode, failure
        self.events = []
        self.waiting, self.closing, self.proving = (anyio.Event() for _ in range(3))
        self.loaded = False
        self.app = None
        self.lease_id = None
        self.marker_token = None

    async def handle(self, request):
        path = request.url.path
        if path == "/models":
            return httpx.Response(200, json={"data": [{"id": "DIRECT-P511",
                "status": {"value": "loaded" if self.loaded else "unloaded"}}]})
        if path == "/models/load":
            self.events.append("load")
            self.evidence_at_load = self.gpu.cleanup_evidence
            self.loaded = True
            self.marker_token = self.gpu.marker.read_bytes()
            return httpx.Response(200)
        if path == "/models/unload":
            self.events.append("unload")
            await anyio.lowlevel.checkpoint()
            if self.failure == "unload":
                return httpx.Response(500)
            self.loaded = False
            return httpx.Response(200)
        assert path == "/v1/chat/completions", path
        self.events.append("request")
        if self.mode == "connect_error":
            raise httpx.ConnectError("fixture")
        if self.mode == "http_error":
            return httpx.Response(503, stream=FakeBody(self))
        if self.mode == "nonstream_wait":
            self.waiting.set()
            await anyio.sleep_forever()
        if self.mode == "nonstream":
            return httpx.Response(200, json={"model": "DIRECT-P511", "choices": []})
        return httpx.Response(200, stream=FakeBody(self))

    @property
    def gpu(self):
        return self.app.state.resource_leases.residency

    async def proof(self, *args):
        self.events.append("proof_start")
        self.proving.set()
        assert self.gpu.marker.exists()
        assert (await self.app.state.scheduler.snapshot())["active_count"] == 1
        if self.lease_id:
            rec = (await self.app.state.resource_leases.snapshot())["leases"][0]
            assert rec["in_use"] == 1
        await anyio.lowlevel.checkpoint()
        if self.failure == "proof":
            raise ValueError("fixture child still present")
        if self.failure in {"proof_timeout", "edge_cancel"}:
            await anyio.sleep_forever()
        assert not self.loaded
        self.events.append("proof_done")

    async def lease(self):
        value = await self.app.state.resource_leases.create(priority=50, source="telegram-chat")
        self.lease_id = value["lease_id"]

    def scope(self, spec="2.3", stream=True):
        headers = [(b"content-type", b"application/json")]
        if self.lease_id:
            headers.append((b"x-ai-resource-lease", self.lease_id.encode()))
        return {"type": "http", "asgi": {"version": "3.0", "spec_version": spec},
                "http_version": "1.1", "method": "POST", "scheme": "http",
                "path": "/v1/chat/completions", "raw_path": b"/v1/chat/completions",
                "query_string": b"", "root_path": "", "headers": headers,
                "client": ("fixture", 1), "server": ("fixture", 80), "app": self.app}

    async def request(self, *, spec="2.3", disconnect=None, middleware=True, stream=True,
                      path="/v1/chat/completions"):
        scope = self.scope(spec, stream)
        scope.update(path=path, raw_path=path.encode())
        sent = []
        body_sent = False
        disconnected = anyio.Event()

        async def receive():
            nonlocal body_sent
            if not body_sent:
                body_sent = True
                return {"type": "http.request", "body": json.dumps({
                    "model": PUBLIC, "messages": [], "stream": stream}).encode(), "more_body": False}
            if disconnect == "waiting":
                await self.waiting.wait()
            else:
                await disconnected.wait()
            return {"type": "http.disconnect"}

        async def send(message):
            sent.append(message)
            trigger = ((disconnect == "start" and message["type"] == "http.response.start")
                       or (disconnect == "terminal" and b"[DONE]" in message.get("body", b"")))
            if trigger:
                if self.lease_id:
                    await self.app.state.resource_leases.release(self.lease_id)
                if spec == "2.4":
                    raise OSError("fixture client disconnected")
                disconnected.set()
                # Deterministic suspended-yield cancellation, not GC timing.
                if middleware:
                    await anyio.lowlevel.checkpoint()
                else:
                    await anyio.sleep_forever()

        if middleware:
            await self.app(scope, receive, send)
        else:
            route = next(r for r in self.app.routes if getattr(r, "path", None) == scope["path"])
            response = await route.endpoint(Request(scope, receive))
            # Keep a reference: before code must not 'pass' by GC finalization.
            self.response = response
            await response(scope, receive, send)
        return sent


@asynccontextmanager
async def fixture(mode="full", failure=None, lease=False):
    with tempfile.TemporaryDirectory(prefix="hermes-sse-") as temp:
        root = Path(temp)
        (root / "key").write_text("f" * 32)
        (root / "models.json").write_text(json.dumps({"schema_version": 1, "models": {
            PUBLIC: {"native_id": "DIRECT-P511", "enabled": True, "kind": "chat"}}}))
        rig = Rig(root, mode, failure)
        settings = Settings(_env_file=None, gateway_maintenance=False,
            gateway_native_key_file=root / "key", gateway_native_models=root / "models.json",
            gateway_gpu_marker=root / "blocked", gateway_gpu_transition_timeout=.15,
            gateway_vision_radio_enabled=False)
        with patch.object(gateway, "power_failure_active", return_value=False), \
             patch.object(scheduler_module, "power_failure_active", return_value=False), \
             patch.object(residency_module, "router_identity", return_value=(123, "fixture")), \
             patch.object(residency_module, "wait_unloaded", rig.proof):
            transport = httpx.MockTransport(rig.handle)
            rig.app = gateway.create_gateway_app(settings, upstream_transport=transport,
                                                  platform_provider=object())
            async with rig.app.router.lifespan_context(rig.app):
                if lease:
                    await rig.lease()
                release_job = rig.app.state.scheduler.release_job
                end_use = rig.app.state.resource_leases.end_use

                async def checked_release(*args, **kwargs):
                    assert "proof_done" in rig.events, rig.events
                    assert not rig.gpu.marker.exists()
                    assert not rig.gpu.native_active
                    rig.events.append("release")
                    return await release_job(*args, **kwargs)

                async def checked_end_use(*args, **kwargs):
                    assert "proof_done" in rig.events, rig.events
                    rig.events.append("end_use")
                    return await end_use(*args, **kwargs)

                with patch.object(rig.app.state.scheduler, "release_job", checked_release), \
                     patch.object(rig.app.state.resource_leases, "end_use", checked_end_use):
                    yield rig


class HermesCleanupTests(unittest.IsolatedAsyncioTestCase):
    async def assert_clean(self, r, *, close=True):
        if close:
            self.assertEqual(r.events.count("close_start"), 1, r.events)
            self.assertEqual(r.events.count("close_done"), 1, r.events)
            self.assertLess(r.events.index("close_done"), r.events.index("unload"))
        self.assertEqual(r.events.count("unload"), 1, r.events)
        self.assertEqual(r.events.count("proof_done"), 1, r.events)
        self.assertEqual(r.events.count("release"), 1, r.events)
        self.assertEqual(r.events.count("end_use"), int(r.lease_id is not None), r.events)
        self.assertFalse(r.gpu.marker.exists())
        self.assertFalse(r.gpu.native_active)
        self.assertFalse(r.app.state.scheduler.admission_blocked)
        self.assertEqual((await r.app.state.scheduler.snapshot())["active_count"], 0)
        self.assertEqual((await r.app.state.resource_leases.snapshot())["lease_count"], 0)

    async def test_full_consumption_and_public_delta(self):
        async with fixture() as r:
            sent = await r.request()
            body = b"".join(m.get("body", b"") for m in sent)
            event = json.loads(body.split(b"\n\n")[0][6:])
            self.assertEqual(event, {**EVENT, "model": PUBLIC})
            self.assertIn(b"data: [DONE]\n\n", body)
            await self.assert_clean(r)

    async def test_legacy_stream_preserves_reasoning_and_tools(self):
        async with fixture() as r:
            sent = await r.request(path="/api/chat")
            rows = [json.loads(line) for line in b"".join(m.get("body", b"") for m in sent).splitlines()]
            self.assertEqual(rows[0]["message"]["thinking"], "reasoning fixture")
            self.assertTrue(rows[-1]["done"])
            self.assertEqual(rows[-1]["model"], PUBLIC)
            self.assertEqual(rows[-1]["message"]["tool_calls"][0]["function"],
                             {"name": "fixture", "arguments": {}})
            await self.assert_clean(r)

    async def test_existing_lease_remains_without_release_request(self):
        async with fixture(lease=True) as r:
            await r.request()
            rec = (await r.app.state.resource_leases.snapshot())["leases"][0]
            self.assertEqual(rec["in_use"], 0)
            self.assertFalse(rec["release_when_idle"])
            self.assertNotIn("release", r.events)
            self.assertEqual((await r.app.state.scheduler.snapshot())["active_count"], 1)
            await r.app.state.resource_leases.release(r.lease_id)
            await self.assert_clean(r)

    async def test_asgi24_send_failure_before_first_iteration(self):
        from starlette.requests import ClientDisconnect
        async with fixture() as r:
            with self.assertRaises(ClientDisconnect):
                await r.request(spec="2.4", disconnect="start", middleware=False)
            self.assertNotIn("iterate", r.events)
            await self.assert_clean(r)

    async def test_disconnect_suspended_terminal_and_before_iteration(self):
        for spec in ("2.3", "2.4"):
            for boundary in ("start", "terminal"):
                for middleware in (False, True):
                    with self.subTest(spec=spec, boundary=boundary, middleware=middleware):
                        async with fixture(lease=True) as r:
                            try:
                                with anyio.fail_after(2):
                                    await r.request(spec=spec, disconnect=boundary, middleware=middleware)
                            except OSError as exc:
                                self.assertIs(type(exc), OSError)  # Never hide a harness timeout.
                            except Exception as exc:
                                from starlette.requests import ClientDisconnect
                                if not isinstance(exc, ClientDisconnect):
                                    raise
                            await self.assert_clean(r)

    async def test_disconnect_waiting_and_existing_lease_release(self):
        for mode in ("wait_first", "wait_next"):
            with self.subTest(mode=mode):
                async with fixture(mode, lease=True) as r:
                    async def release_during_use():
                        await r.waiting.wait()
                        await r.app.state.resource_leases.release(r.lease_id)
                        rec = (await r.app.state.resource_leases.snapshot())["leases"][0]
                        self.assertEqual(rec["in_use"], 1)
                        self.assertTrue(rec["release_when_idle"])
                    async with anyio.create_task_group() as group:
                        group.start_soon(release_during_use)
                        with anyio.fail_after(2):
                            await r.request(disconnect="waiting")
                    await self.assert_clean(r)

    async def test_upstream_errors(self):
        for mode in ("connect_error", "http_error", "read_error", "eof"):
            with self.subTest(mode=mode):
                async with fixture(mode) as r:
                    try:
                        await r.request()
                    except RuntimeError as exc:
                        self.assertEqual(mode, "read_error")
                        self.assertIsInstance(exc.__cause__, httpx.ReadError)
                    except ValueError:
                        self.assertEqual(mode, "eof")
                    await self.assert_clean(r, close=mode != "connect_error")

    async def test_level_cancellation_during_close_and_exactly_once_finish(self):
        async with fixture() as r:
            async with anyio.create_task_group() as group:
                group.start_soon(lambda: r.request(spec="2.4", middleware=False))
                await r.closing.wait()
                group.cancel_scope.cancel()
            await r.response.finish()
            await r.response.finish()
            await self.assert_clean(r)

    async def test_raw_eof_close_failure_is_not_hidden_by_httpx_is_closed(self):
        for failure in ("close", "close_timeout"):
            with self.subTest(failure=failure):
                async with fixture("eof", failure=failure, lease=True) as r:
                    with self.assertRaises(Exception):
                        with anyio.fail_after(2):
                            await r.request()
                    self.assertEqual(r.events.count("close_start"), 1)
                    self.assertNotIn("unload", r.events)
                    self.assertNotIn("end_use", r.events)
                    self.assertEqual(r.gpu.state, "blocked")
                    self.assertEqual(r.gpu.marker.read_bytes(), r.marker_token)
                    self.assertEqual(r.gpu.cleanup_evidence["phase"], "upstream_close")

    async def test_nonstream_full_and_level_cancellation(self):
        async with fixture("nonstream") as r:
            await r.request(stream=False)
            await self.assert_clean(r, close=False)
        async with fixture("nonstream_wait") as r:
            async with anyio.create_task_group() as group:
                group.start_soon(lambda: r.request(stream=False))
                await r.waiting.wait()
                group.cancel_scope.cancel()
            await self.assert_clean(r, close=False)

    async def test_cleanup_failure_retains_marker_ticket_and_lease(self):
        for failure in ("close", "close_timeout", "unload", "proof", "proof_timeout"):
            with self.subTest(failure=failure):
                async with fixture(failure=failure, lease=True) as r:
                    r.gpu.cleanup_evidence = {"native_models_unloaded": True,
                                              "native_children_exited": True}
                    with self.assertRaises(Exception):
                        await r.request()
                    self.assertFalse((r.evidence_at_load or {}).get("native_children_exited"))
                    self.assertEqual(r.events.count("close_start"), 1)
                    self.assertEqual(r.events.count("unload"), 0 if failure.startswith("close") else 1)
                    self.assertNotIn("release", r.events)
                    self.assertNotIn("end_use", r.events)
                    self.assertTrue(r.app.state.scheduler.admission_blocked)
                    self.assertEqual(r.gpu.state, "blocked")
                    self.assertEqual(r.gpu.marker.read_bytes(), r.marker_token)
                    self.assertEqual(r.gpu.cleanup_evidence["status"], "UNVERIFIED")
                    self.assertNotIn("native_children_exited", r.gpu.cleanup_evidence)
                    self.assertEqual((await r.app.state.scheduler.snapshot())["active_count"], 1)
                    await r.app.state.resource_leases.release(r.lease_id)
                    rec = (await r.app.state.resource_leases.snapshot())["leases"][0]
                    self.assertEqual(rec["in_use"], 1)
                    self.assertTrue(rec["release_when_idle"])
                    restarted = residency_module.GPUResidency(None, r.gpu.marker)
                    self.assertEqual(restarted.state, "blocked")

    async def test_asyncio_edge_cancellation_and_second_cancel_fail_closed(self):
        # A first task.cancel during execution is delivered before the finalizer;
        # AnyIO shielding covers outer scopes, not a NEW direct task.cancel.
        async with fixture("wait_next") as r:
            task = asyncio.create_task(r.request(spec="2.4", middleware=False))
            await r.waiting.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            await self.assert_clean(r)
        async with fixture("wait_next", failure="edge_cancel", lease=True) as r:
            task = asyncio.create_task(r.request(spec="2.4", middleware=False))
            await r.waiting.wait()
            task.cancel()
            await r.proving.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual(r.gpu.state, "blocked")
            self.assertEqual(r.gpu.marker.read_bytes(), r.marker_token)
            self.assertEqual(r.gpu.cleanup_evidence["error_type"], "CancelledError")
            self.assertNotIn("end_use", r.events)
            self.assertNotIn("release", r.events)
            self.assertEqual(r.events.count("close_start"), 1)
            self.assertEqual(r.events.count("unload"), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

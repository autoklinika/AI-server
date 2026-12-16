from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, AsyncExitStack
from dataclasses import replace
import json
import logging
import math
import os

import anyio
import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from ai_bridge.settings import Settings, get_settings
from ai_bridge.providers.accelerators import accelerator_state_snapshot, local_accelerator_registry
from ai_bridge.providers.registry import local_descriptor_registry

from .admission import WorkloadBinding, DIRECT_READS, external_workload, http_workload
from .priority import PriorityClass, priority_for_class
from .jobs import JobLifecycle, JobMetadata
from .engine_state import DEFAULT_ENGINES, engine_registry_with_vision, resource_manager_snapshot
from .resource_leases import (
    ResourceLeaseNotActive,
    ResourceLeaseNotAllowed,
    ResourceLeaseNotFound,
    ResourceLeaseRegistry,
)
from .residency import GPUResidency, ResidencyError
from .native import NativeModels
from .native_contract import (translate, restore_model, legacy_result, stream_response,
                              prepare_embeddings, EmbeddingInputError)
from .engine_lifecycle import EngineLifecycleError, NativeLifecycle
from .scheduler import PriorityScheduler, SchedulerQueueFull, SchedulerTicket, power_failure_active


LOGGER = logging.getLogger(__name__)
_PRIORITY_HEADER = "x-ai-priority"
_SOURCE_HEADER = "x-ai-source"
_RESOURCE_LEASE_HEADER = "x-ai-resource-lease"
_RESOURCE_LEASE_RELEASE_HEADER = "x-ai-resource-lease-release"
_REQUEST_HEADER_ALLOWLIST = {"accept", "content-type"}
_RESPONSE_HEADER_ALLOWLIST = {
    "cache-control",
    "content-encoding",
    "content-type",
    "x-request-id",
}


class _FinalizingStreamingResponse(StreamingResponse):
    """Keep cleanup owned by the response, even if iteration never starts."""

    def __init__(self, *args, finish, **kwargs):
        super().__init__(*args, **kwargs)
        self.finish = finish

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            # Starlette has joined its disconnect/stream task group here. The
            # iterator may be suspended at yield or have never been entered.
            await self.finish()


class _CleanupStream(httpx.AsyncByteStream):
    """httpx also closes at raw EOF, before the response's finalizer runs."""

    def __init__(self, stream, timeout):
        self.stream, self.timeout = stream, timeout
        self.deadline = None
        self.error = None

    def __aiter__(self):
        return self.stream.__aiter__()

    def remaining(self):
        if self.deadline is None:
            self.deadline = anyio.current_time() + self.timeout
        return max(0, self.deadline - anyio.current_time())

    async def aclose(self):
        try:
            with anyio.fail_after(self.remaining(), shield=True):
                await self.stream.aclose()
        except BaseException as exc:
            # httpx sets is_closed BEFORE awaiting stream.aclose(). A later
            # context exit can be a no-op even though the close was interrupted.
            self.error = exc
            raise


def _parse_priority(request: Request, default: int) -> int:
    raw = request.headers.get(_PRIORITY_HEADER)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid X-AI-Priority header") from exc
    if not -1000 <= value <= 1000:
        raise HTTPException(
            status_code=400,
            detail="X-AI-Priority must be between -1000 and 1000",
        )
    return value


def _parse_source(request: Request, default: str) -> str:
    value = (request.headers.get(_SOURCE_HEADER) or default).strip()
    if not value:
        return default
    return value[:64]


def _class_priority(payload: dict, default: int) -> int:
    if "priority_class" not in payload:
        return default
    try:
        return priority_for_class(payload["priority_class"])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid priority_class") from exc


def _consume_priority_class(body: bytes, default: int) -> tuple[bytes, int, PriorityClass | None]:
    """Consume Gateway metadata while preserving legacy bodies byte-for-byte."""
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return body, default, None
    if not isinstance(payload, dict) or "priority_class" not in payload:
        return body, default, None
    priority = _class_priority(payload, default)
    semantic = PriorityClass("infrastructure" if payload["priority_class"] == "critical" else payload["priority_class"])
    del payload["priority_class"]
    return json.dumps(payload).encode("utf-8"), priority, semantic


def _force_model(body: bytes, model: str) -> bytes:
    """Force a domain-owned physical model without trusting the client body."""
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return body
    if not isinstance(payload, dict):
        return body
    payload["model"] = model
    return json.dumps(payload).encode("utf-8")


def _requests_stream(body: bytes) -> bool:
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return False
    return isinstance(payload, dict) and payload.get("stream") is True


def _forward_request_headers(request: Request) -> dict[str, str]:
    """Forward only upstream-safe headers; Resource Manager control stays local."""

    return {
        key: value
        for key, value in request.headers.items()
        if key.lower() in _REQUEST_HEADER_ALLOWLIST
    }


def _forward_response_headers(response: httpx.Response) -> dict[str, str]:
    return {
        key: value
        for key, value in response.headers.items()
        if key.lower() in _RESPONSE_HEADER_ALLOWLIST
    }


def _diagnostic_headers(ticket: SchedulerTicket) -> dict[str, str]:
    return {
        "X-AI-Request-Id": ticket.request_id,
        "X-AI-Job-Id": ticket.platform_job_id,
        "X-AI-Gateway-Job-Id": str(ticket.job_id),
        "X-AI-Gateway-Priority": str(ticket.priority),
        "X-AI-Gateway-Wait-Ms": f"{ticket.wait_ms:.3f}",
    }


def _truthy_header(request: Request, name: str) -> bool:
    return (request.headers.get(name) or "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def create_gateway_app(
    settings: Settings | None = None,
    *,
    upstream_transport: httpx.AsyncBaseTransport | None = None,
    platform_provider=None,
    platform_policy=None,
    knowledge_runtime_factory=None,
    vision_executor=None,
) -> FastAPI:
    resolved = settings or get_settings()
    if resolved.gateway_max_concurrency != 1:
        raise RuntimeError("native router requires the existing exclusive single-slot RM")
    if resolved.gateway_native_url != "http://127.0.0.1:11437":
        raise RuntimeError("native backend must use private loopback port 11437")
    models = None  # Read deployment configuration only during service startup.
    if vision_executor is None and resolved.gateway_vision_radio_enabled:
        if resolved.gateway_max_concurrency != 1:
            raise RuntimeError("RADIO requires the existing exclusive single-slot RM")
        from .vision_radio_client import RadioExecutorClient
        vision_executor = (RadioExecutorClient(scope=(resolved.gateway_accelerator_registry.vision_scope()
                            if resolved.gateway_vision_radio_per_resource else resolved.gateway_accelerator_registry.vision_global_scope()))
                           if resolved.gateway_accelerator_registry and resolved.gateway_accelerator_registry.multi_resource
                           else RadioExecutorClient())
        if not vision_executor.available():
            raise RuntimeError("configured RADIO supervisor unavailable")
    registry = resolved.gateway_registry or local_descriptor_registry(
        resolved.node_id, vision=vision_executor is not None)
    registry.validate_local_gateway(resolved.node_id, vision=vision_executor is not None)
    engines = (DEFAULT_ENGINES if vision_executor is None else
               engine_registry_with_vision(vision_executor.available() is True))
    accelerator_registry = (
        resolved.gateway_accelerator_registry
        or local_accelerator_registry(resolved.node_id, vision=vision_executor is not None)
    )
    accelerator_registry.validate_references(registry)
    if accelerator_registry.multi_resource and resolved.gateway_max_concurrency != 1:
        raise ValueError("native resources require one slot per GPU")
    vision_resource = None
    if accelerator_registry.multi_resource and vision_executor is not None:
        vision_binding = next((b for b in accelerator_registry.provider_bindings if b.provider_id == "vision-local"), None)
        if vision_binding is None or len(vision_binding.accelerator_ids) != 1:
            raise ValueError("Vision requires one explicit native resource binding")
        vision_resource = vision_binding.accelerator_ids[0]
    vision_scope = (accelerator_registry.vision_scope()
                    if resolved.gateway_vision_radio_per_resource else
                    (accelerator_registry.vision_global_scope() if accelerator_registry.multi_resource
                     and getattr(vision_executor, "scope", None) is not None else None))
    if vision_scope is not None and (vision_executor is None
            or getattr(vision_executor, "scope", None) != vision_scope
            or vision_executor.resource_id != vision_resource
            or vision_executor.available() is not True):
        raise ValueError("Vision root scope unavailable or inconsistent")
    upstream_provider = registry.provider("llama-cpp-local")
    scheduler = PriorityScheduler(
        max_concurrency=resolved.gateway_max_concurrency,
        max_queue_size=resolved.gateway_max_queue_size,
        registry=registry,
        resource_ids=tuple(a.accelerator_id for a in accelerator_registry.active_accelerators) if accelerator_registry.multi_resource else (),
    )
    resource_leases = ResourceLeaseRegistry(
        scheduler,
        ttl_seconds=resolved.gateway_external_lease_ttl_seconds,
        vision_executor=vision_executor,
        vision_scope=vision_scope,
        vision_scope_current=(accelerator_registry.vision_global_scope if vision_scope and vision_scope.get("mode") == "multi-global"
                              else accelerator_registry.vision_scope if vision_scope else None),
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        nonlocal models
        models = NativeModels(resolved.gateway_native_models, accelerator_registry)
        warm = resolved.gateway_native_keep_warm_model
        if warm is not None:
            allowed = {m.get("native_id") for m in models.models.values()
                       if m.get("kind") in {"chat", "embedding"} and m.get("enabled") is True}
            requested = set(warm.split(","))
            if resolved.gateway_max_concurrency != 1 or not requested <= allowed or "" in requested:
                raise RuntimeError("warm residency requires one admitted slot and enabled native models")
        key = resolved.gateway_native_key_file.read_text().strip()
        if len(key) < 32 or any(char.isspace() for char in key):
            raise RuntimeError("native API credential is invalid")
        timeout = httpx.Timeout(
            connect=resolved.gateway_connect_timeout_seconds,
            read=resolved.gateway_upstream_timeout_seconds,
            write=resolved.gateway_upstream_timeout_seconds,
            pool=resolved.gateway_connect_timeout_seconds,
        )
        async with AsyncExitStack() as stack:
            resources = accelerator_registry.active_accelerators if accelerator_registry.multi_resource else (None,)
            if not resources:
                raise ValueError("no admitted native resources")
            if accelerator_registry.multi_resource and any(
                    resolved.gateway_gpu_marker == a.recovery_marker
                    or resolved.gateway_gpu_marker in a.recovery_marker.parents
                    or a.recovery_marker in resolved.gateway_gpu_marker.parents
                    for a in accelerator_registry.accelerators):
                raise ValueError("global and resource fences must be separate")
            clients, residencies, lifecycles = {}, {}, {}
            def failure_fence(failed, exc, marker=None):
                if (failed is not None and failed.isolation_verified and failed.fence_persisted
                        and isinstance(exc, (TimeoutError, httpx.HTTPError, asyncio.CancelledError))):
                    return
                scheduler.admission_blocked = True
                # Preserve broader scope in the card fence too. If the global
                # path fails, a readable local marker must not imply isolation.
                try:
                    marker = failed.marker if failed is not None else marker
                    with marker.open("a") as stream:
                        stream.write("GLOBAL-UNCERTAIN\n")
                        stream.flush()
                        os.fsync(stream.fileno())
                    GPUResidency.persist_fence(marker, "GLOBAL-UNCERTAIN\n")
                except OSError:
                    LOGGER.error("Resource recovery scope persistence NOT CONFIRMED")
                try:
                    GPUResidency.persist_fence(resolved.gateway_gpu_marker, "GLOBAL ownership uncertain\n")
                    if failed is not None:
                        failed.fence_persisted = True
                except OSError:
                    if failed is not None:
                        failed.fence_persisted = False
                    LOGGER.error("Global recovery fence persistence NOT CONFIRMED")
            # Disabled declarations do not need a router, but their old unknown
            # ownership fences still carry global safety obligations.
            if accelerator_registry.multi_resource:
                for declared in accelerator_registry.accelerators:
                    if declared in resources:
                        continue
                    try:
                        token = declared.recovery_marker.read_text()
                    except FileNotFoundError:
                        continue
                    except OSError:
                        token = ""
                    if not token.startswith("LOCAL-VERIFIED ") or "GLOBAL-UNCERTAIN" in token:
                        failure_fence(None, ResidencyError("inactive ownership scope unknown"), declared.recovery_marker)
            for resource in resources:
                resource_id = resource.accelerator_id if resource else "local-primary"
                client = await stack.enter_async_context(httpx.AsyncClient(
                    base_url=resource.native_url if resource else resolved.gateway_native_url,
                    headers={"Authorization": "Bearer " + key}, timeout=timeout,
                    transport=upstream_transport, trust_env=False))
                residency = GPUResidency(client, resource.recovery_marker if resource else resolved.gateway_gpu_marker,
                    timeout=resolved.gateway_gpu_transition_timeout,
                    native_cgroup=resource.native_cgroup if resource else resolved.gateway_native_cgroup,
                    native_executable=resource.native_executable if resource else resolved.gateway_native_executable,
                    keep_warm_model=warm, failure_callback=failure_fence if resource else None,
                    expected_models=resource.native_models if resource else {
                        cfg["native_id"] for m in models.models.values()
                        for cfg in (m, *m.get("profiles", {}).values())})
                if resource and residency.state == "blocked":
                    try:
                        token = residency.marker.read_text()
                        local = token.startswith("LOCAL-VERIFIED ") and "GLOBAL-UNCERTAIN" not in token
                    except OSError:
                        local = False
                    if not local:
                        failure_fence(residency, ResidencyError("unknown persisted ownership scope"))
                clients[resource_id], residencies[resource_id] = client, residency
                lifecycles[resource_id] = NativeLifecycle()
            client, residency = next(iter(clients.values())), next(iter(residencies.values()))
            resource_leases.residency = residencies.get(vision_resource, residency)
            resource_leases.vision_resource_available = (
                not accelerator_registry.multi_resource or vision_resource in residencies)
            if accelerator_registry.multi_resource:
                if platform_provider is not None:
                    raise ValueError("unbound Platform provider requires single-resource compatibility mode")
                resource_leases.residencies = residencies
                scheduler.resource_available = lambda r: (
                    accelerator_registry.accelerator(r).enabled
                    and accelerator_registry.accelerator(r).binding_verified
                    and residencies[r].state != "blocked")
                scheduler.resource_guard = lambda ticket: all(residencies[r].release_safe() for r in ticket.resource_ids)
                try:
                    resolved.gateway_gpu_marker.stat()
                except FileNotFoundError:
                    global_fenced = False
                except OSError:
                    global_fenced = True
                else:
                    global_fenced = True
                scheduler.admission_blocked = scheduler.admission_blocked or global_fenced or resolved.gateway_maintenance
            else:
                scheduler.admission_blocked = residency.state == "blocked" or resolved.gateway_maintenance
                scheduler.release_guard = residency.release_safe
            from ai_bridge.platform.provider import GatewayLLMAdapter
            app.state.platform_provider = platform_provider or GatewayLLMAdapter(
                client, resolved.ollama_model, resolved.node_id, resolved.gateway_health_timeout_seconds,
                residency=residency, models=models, clients=clients, residencies=residencies
            )
            app.state.native_lifecycles = lifecycles
            app.state.upstreams = clients
            app.state.upstream = client
            app.state.scheduler = scheduler
            app.state.resource_leases = resource_leases
            app.state.descriptor_registry = registry
            app.state.accelerator_registry = accelerator_registry

            # External media workers heartbeat their reservation. Reap only idle
            # leases whose worker disappeared so a crash cannot wedge the single
            # global AI slot forever.
            stop_reaper = asyncio.Event()

            async def lease_reaper() -> None:
                interval = max(
                    1.0,
                    min(10.0, resolved.gateway_external_lease_ttl_seconds / 3.0),
                )
                while not stop_reaper.is_set():
                    try:
                        await asyncio.wait_for(stop_reaper.wait(), timeout=interval)
                    except asyncio.TimeoutError:
                        removed = await resource_leases.reap_expired()
                        if removed:
                            LOGGER.warning(
                                "Reaped %d expired external resource lease(s)",
                                removed,
                            )

            reaper_task = asyncio.create_task(lease_reaper())
            try:
                yield
            finally:
                stop_reaper.set()
                reaper_task.cancel()
                try:
                    await reaper_task
                except asyncio.CancelledError:
                    pass
                # Normal systemd stop must release a deliberately retained model.
                # A crash or uncertain cleanup retains the existing durable fence.
                scheduler.admission_blocked = True
                snapshot = await scheduler.snapshot()
                for resource_id, residency in residencies.items():
                    try:
                        if residency.state == "blocked":
                            continue  # Preserve the already recorded failure domain.
                        if residency.native_active:
                            raise ResidencyError("shutdown ownership uncertain")
                        if residency.native_resident is not None:
                            owned = any(resource_id in t["job"]["resource_ids"] for t in snapshot["active"])
                            if owned or (not scheduler.resource_ids and snapshot["active_count"]):
                                raise ResidencyError("shutdown ownership not idle")
                            with anyio.fail_after(min(30.0, resolved.gateway_gpu_transition_timeout), shield=True):
                                await residency.unload_native()
                    except BaseException as exc:
                        residency.cleanup_failed("warm_shutdown", exc)
                        LOGGER.error("Native shutdown blocked type=%s", type(exc).__name__)

    app = FastAPI(
        title="AI Gateway",
        version="2",
        description=(
            "Priority admission gateway and global local-AI resource manager."
        ),
        lifespan=lifespan,
    )

    # Reject new GPU/LLM admissions while UPS is unverified/on battery.
    # Keep reads, status, heartbeats and lease releases available.
    _UPS_REJECT_PATHS = {
        "/resource/leases", "/api/chat", "/api/generate",
        "/api/embed", "/api/embeddings", "/v1/chat/completions",
        "/v1/embeddings", "/clients/ventilation/api/chat",
        "/clients/ventilation/v1/chat/completions",
        "/clients/hermes/v1/chat/completions",
        "/clients/hermes/v1/embeddings",
        "/clients/magazyn-rtx/v1/chat/completions",
    }

    @app.middleware("http")
    async def ups_power_failure_gate(request: Request, call_next):
        if not resolved.wvc_enabled and request.url.path.startswith("/clients/ventilation/"):
            return JSONResponse(status_code=404, content={"error": "wvc_disabled"})
        if (resolved.gateway_maintenance and request.method == "POST"
                and not request.url.path.endswith("/heartbeat")):
            return JSONResponse(status_code=503, content={"error": "maintenance"})
        if (request.method == "POST" and
                request.url.path in _UPS_REJECT_PATHS and
                power_failure_active()):
            return JSONResponse(status_code=503,
                                headers={"Retry-After": "15"},
                                content={"error": "ups_power_failure"})
        return await call_next(request)

    async def queue_full_response() -> JSONResponse:
        snapshot = await scheduler.snapshot()
        return JSONResponse(
            status_code=429,
            headers={"Retry-After": "1"},
            content={
                "error": "ai_gateway_queue_full",
                "queued": snapshot["queued_count"],
                "max_queue_size": snapshot["max_queue_size"],
            },
        )

    async def proxy_direct(request: Request, upstream_path: str) -> Response:
        if (request.method, upstream_path) not in DIRECT_READS:
            raise HTTPException(status_code=400, detail="admission required")
        # Do not expose native management/status args or private canonical IDs.
        return JSONResponse(models.inventory(legacy=upstream_path == "/api/tags"))

    async def leased_ticket(
        request: Request, workload: WorkloadBinding, resource_ids=(), native_model=None,
    ) -> tuple[str | None, SchedulerTicket | None, bool, Response | None]:
        """Resolve an already-admitted external lease for this upstream request.

        The request must not enter the scheduler again: media workers deliberately
        keep one lease while first calling Qwen and then ComfyUI. Re-acquiring here
        with max_concurrency=1 would deadlock against the worker's own reservation.
        """

        lease_id = (request.headers.get(_RESOURCE_LEASE_HEADER) or "").strip()
        if not lease_id:
            return None, None, False, None

        release_after = _truthy_header(request, _RESOURCE_LEASE_RELEASE_HEADER)
        try:
            ticket = await resource_leases.begin_use(lease_id, workload=workload, resource_ids=resource_ids, native_model=native_model)
        except ResourceLeaseNotFound:
            return (
                lease_id,
                None,
                release_after,
                JSONResponse(
                    status_code=404,
                    content={"error": "resource_lease_not_found"},
                ),
            )
        except (ResourceLeaseNotActive, ResourceLeaseNotAllowed):
            return (
                lease_id,
                None,
                release_after,
                JSONResponse(
                    status_code=409,
                    content={"error": "resource_lease_not_active"},
                ),
            )
        return lease_id, ticket, release_after, None

    async def proxy_scheduled(
        request: Request,
        upstream_path: str,
        *,
        default_priority: int,
        default_source: str,
        native_profile: str | None = None,
    ) -> Response:
        if scheduler.admission_blocked:
            return JSONResponse(status_code=503, content={"error": "admission_blocked"})
        body = await request.body()
        body, class_priority, semantic = _consume_priority_class(body, default_priority)
        if default_source == "ventilation":
            body = _force_model(body, resolved.ventilation_model)
        priority = _parse_priority(request, class_priority)
        source = _parse_source(request, default_source)
        workload = http_workload(registry, upstream_path, ventilation=default_source == "ventilation")
        metadata = JobMetadata(
            domain="wvc" if default_source == "ventilation" else "shared",
            capability=workload.capability,
            priority_class=semantic,
            workload=(workload,),
        )
        client: httpx.AsyncClient = request.app.state.upstream
        original_path = upstream_path
        try:
            upstream_path, payload, public_model, legacy = translate(upstream_path, json.loads(body), models, profile=native_profile)
        except (ValueError, KeyError, TypeError):
            raise HTTPException(status_code=400, detail="unsupported model or request controls; see native model decisions") from None
        if payload.get("stream") is True and legacy:
            payload["stream_options"] = {"include_usage": True}
        body = json.dumps(payload).encode()
        resource_ids = models.resource_ids(payload["model"])
        if scheduler.resource_available and not all(scheduler.resource_available(r) for r in resource_ids):
            return JSONResponse(status_code=503, content={"error": "admission_blocked"})
        metadata = replace(metadata, resource_ids=resource_ids, native_model=payload["model"])
        lease_id, ticket, release_after, lease_error = await leased_ticket(
            request, workload, resource_ids, payload["model"])
        if lease_error is not None:
            return lease_error
        if ticket is None:
            try:
                ticket = await scheduler.acquire(priority=priority, source=source, metadata=metadata)
            except SchedulerQueueFull:
                return await queue_full_response()

        resource_id = resource_ids[0] if resource_ids else "local-primary"
        residency = resource_leases.residency_for(ticket, resource_id)
        client = request.app.state.upstreams[resource_id]
        cleanup_started = False
        stream_context = None
        cleanup_stream = None
        stream_open = False
        body_iterator = None
        upstream_terminal = False

        def terminal():
            nonlocal upstream_terminal
            upstream_terminal = True

        async def finish(state: JobLifecycle) -> None:
            nonlocal cleanup_started
            if cleanup_started:
                return
            cleanup_started = True
            phase = "iterator_close"
            try:
                # AnyIO disconnect uses level cancellation: asyncio.shield
                # alone would leave the caller cancelled and cleanup detached.
                # One deadline covers close, verified unload and RM release.
                timeout = (cleanup_stream.remaining() if cleanup_stream is not None
                           else resolved.gateway_gpu_transition_timeout)
                with anyio.fail_after(timeout, shield=True):
                    if body_iterator is not None:
                        await body_iterator.aclose()
                    phase = "upstream_close"
                    if stream_open:
                        await stream_context.__aexit__(None, None, None)
                        if cleanup_stream.error is not None:
                            raise cleanup_stream.error
                    phase = "native_cleanup"
                    await residency.finish_native(
                        successful=upstream_terminal and state in (JobLifecycle.COMPLETED, JobLifecycle.CANCELLED))
                    phase = "ownership_release"
                    if lease_id:
                        # The lease describes the reservation, not each provider call.
                        await resource_leases.end_use(lease_id, release=release_after)
                    else:
                        await scheduler.release(ticket, state=state)
            except BaseException as exc:
                if not scheduler.resource_ids or isinstance(exc, ValueError):
                    scheduler.admission_blocked = True
                residency.cleanup_failed(phase, exc)
                LOGGER.error("Native cleanup blocked phase=%s type=%s", phase, type(exc).__name__)
                raise

        def unavailable() -> Response:
            LOGGER.warning("AI Gateway upstream unavailable path=%s", upstream_path)
            return JSONResponse(status_code=502, content={"error": "native_unavailable"},
                                headers=_diagnostic_headers(ticket))

        # Uncertain preparation retains the scheduler ticket and prevents
        # another dispatch. Only supervised recovery may clear DIRTY.
        try:
            adapter = request.app.state.native_lifecycles[resource_id]
            await adapter.prepare(residency)
            await residency.load_native(payload["model"])
        except BaseException as exc:
            if not scheduler.resource_ids or isinstance(exc, ValueError):
                scheduler.admission_blocked = True
            residency.cleanup_failed("native_prepare", exc)
            raise

        state = JobLifecycle.COMPLETED
        if not _requests_stream(body):
            try:
                if not lease_id:
                    await scheduler.mark_running(ticket.job_id, provider=upstream_provider.provider_id,
                                                 node=upstream_provider.node_id)
                if upstream_path == "/v1/embeddings":
                    # Native tokenization must hold the same admitted BGE model
                    # and the same cleanup guard as inference, including errors.
                    payload = await prepare_embeddings(
                        client, payload, models.resolve(public_model, embeddings=True))
                    body = json.dumps(payload).encode()
                upstream = await client.request(
                    request.method, upstream_path, content=body,
                    headers=_forward_request_headers(request),
                )
                if upstream.is_error:
                    state = JobLifecycle.FAILED
                elif upstream_path == "/v1/embeddings":
                    # A complete, well-formed native embedding response is terminal.
                    # Retention additionally requires the existing native idle/identity proof.
                    try:
                        inputs = payload.get("input")
                        expected = (1 if isinstance(inputs, str) or
                                    (isinstance(inputs, list) and inputs and type(inputs[0]) is int)
                                    else len(inputs) if isinstance(inputs, list) else 0)
                        rows = upstream.json()["data"]
                        if (expected > 0 and isinstance(rows, list) and len(rows) == expected
                                and all(type(row.get("index")) is int
                                        and isinstance(row.get("embedding"), list)
                                        and len(row["embedding"]) == 1024
                                        and all(type(v) in (int, float) and math.isfinite(v)
                                                for v in row["embedding"]) for row in rows)
                                and {row["index"] for row in rows} == set(range(expected))):
                            terminal()
                    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError):
                        pass
                elif upstream_path == "/v1/chat/completions":
                    # Retain only after a syntactically terminal native response.
                    try:
                        choices = upstream.json()["choices"]
                        if len(choices) == 1 and isinstance(choices[0]["message"], dict) and choices[0].get("finish_reason"):
                            terminal()
                    except (ValueError, KeyError, TypeError, IndexError):
                        pass
            except EmbeddingInputError as exc:
                state = JobLifecycle.FAILED
                return JSONResponse(status_code=400, content={"error": str(exc)},
                                    headers=_diagnostic_headers(ticket))
            except httpx.HTTPStatusError:
                state = JobLifecycle.FAILED
                return unavailable()
            except asyncio.CancelledError:
                state = JobLifecycle.CANCELLED
                raise
            except httpx.RequestError:
                state = JobLifecycle.FAILED
                return unavailable()
            except BaseException:
                state = JobLifecycle.FAILED
                raise
            finally:
                await finish(state)
            headers = _forward_response_headers(upstream)
            headers.update(_diagnostic_headers(ticket))
            if upstream.is_error:
                return JSONResponse({"error": "native_request_failed"}, status_code=upstream.status_code, headers=_diagnostic_headers(ticket))
            data = upstream.json()
            data = (legacy_result(data, public_model, embedding=upstream_path == "/v1/embeddings",
                                  singular=original_path == "/api/embeddings") if legacy else restore_model(data, public_model))
            return JSONResponse(data, headers=_diagnostic_headers(ticket))

        stream_context = client.stream(
            request.method, upstream_path, content=body,
            headers=_forward_request_headers(request),
        )
        try:
            if not lease_id:
                await scheduler.mark_running(ticket.job_id, provider=upstream_provider.provider_id,
                                             node=upstream_provider.node_id)
            upstream = await stream_context.__aenter__()
            stream_open = True
            cleanup_stream = _CleanupStream(upstream.stream, resolved.gateway_gpu_transition_timeout)
            upstream.stream = cleanup_stream
        except asyncio.CancelledError:
            await finish(JobLifecycle.CANCELLED)
            raise
        except httpx.RequestError:
            await finish(JobLifecycle.FAILED)
            return unavailable()
        except BaseException:
            await finish(JobLifecycle.FAILED)
            raise

        if upstream.is_error:
            await finish(JobLifecycle.FAILED)
            return JSONResponse({"error": "native_request_failed"}, status_code=upstream.status_code,
                                headers=_diagnostic_headers(ticket))

        outcome = JobLifecycle.CANCELLED

        async def iterator():
            nonlocal outcome
            try:
                async for chunk in stream_response(upstream, public_model, legacy, on_terminal=terminal):
                    yield chunk
            except (asyncio.CancelledError, GeneratorExit):
                outcome = JobLifecycle.CANCELLED
                raise
            except BaseException:
                outcome = JobLifecycle.FAILED
                raise
            else:
                outcome = JobLifecycle.COMPLETED

        try:
            headers = _forward_response_headers(upstream)
            headers.update(_diagnostic_headers(ticket))
            headers.pop("content-encoding", None)
            headers["content-type"] = "application/x-ndjson" if legacy else "text/event-stream"
            body_iterator = iterator()
            return _FinalizingStreamingResponse(body_iterator, status_code=upstream.status_code,
                                               headers=headers, finish=lambda: finish(outcome))
        except BaseException:
            await finish(JobLifecycle.FAILED)
            raise

    @app.get("/health")
    async def health(request: Request) -> dict[str, object]:
        native = "ok"
        active_residencies = (resource_leases.residencies.values()
                              if resource_leases.residencies else (resource_leases.residency,))
        for gpu in active_residencies:
            result = await gpu.native_health(resolved.gateway_health_timeout_seconds)
            if result != "ok":
                native = result
        snapshot = await scheduler.snapshot()
        residency = resource_leases.residency_snapshot()
        accelerator_state = accelerator_state_snapshot(
            accelerator_registry, residency, scheduler=snapshot
        )
        return {
            "status": "ok" if native == "ok" and not scheduler.admission_blocked and not residency["recovery_required"] else "degraded",
            "gpu_residency": residency,
            "resource_manager": resource_manager_snapshot(snapshot, residency, engines,
                activity=resource_leases.engine_activity()),
            "accelerators": accelerator_state,
            "llama_cpp": native,
            "maintenance": resolved.gateway_maintenance,
            "scheduler": snapshot,
        }

    @app.get("/status")
    async def status() -> dict[str, object]:
        snapshot = await scheduler.snapshot()
        snapshot["resource_evidence"] = resource_leases.residency.evidence_snapshot()
        if resource_leases.residencies:
            snapshot["resource_evidence"]["resources"] = {
                r: v.evidence_snapshot() for r, v in resource_leases.residencies.items()}
        snapshot["gpu_residency"] = resource_leases.residency_snapshot()
        snapshot["resource_manager"] = resource_manager_snapshot(
            snapshot, snapshot["gpu_residency"], engines,
            activity=resource_leases.engine_activity()
        )
        snapshot["accelerators"] = accelerator_state_snapshot(
            accelerator_registry, resource_leases.residency_snapshot(), scheduler=snapshot
        )
        snapshot["resource_leases"] = await resource_leases.snapshot()
        snapshot["rtx_embedding_route"] = {"enabled": models.models["bge-m3:latest"]["enabled"],
                                           "model": "bge-m3", "runtime": "llama-cpp"}
        snapshot["registry"] = registry.snapshot()
        return snapshot

    # External Resource Manager API. It is intentionally served by the existing
    # localhost-only AI Gateway and contains no prompt or response content.
    @app.exception_handler(ResidencyError)
    @app.exception_handler(httpx.HTTPError)
    @app.exception_handler(TimeoutError)
    async def residency_failure(request: Request, exc: Exception):
        return JSONResponse(status_code=503, content={"error": "gpu_transition_failed_closed"})

    @app.post("/resource/leases")
    async def create_resource_lease(request: Request) -> Response:
        try:
            body = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail="invalid JSON") from exc
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="JSON object required")

        if set(body) & {"accelerator_id", "resource_id", "resource_ids", "device_identity",
                        "runtime_binding", "native_url", "native_cgroup", "recovery_marker",
                        "native_model", "native_executable", "backend", "device", "gpu", "url"}:
            raise HTTPException(status_code=400, detail="client resource selection is not supported")
        source = str(body.get("source") or "external").strip()[:64] or "external"
        class_priority = _class_priority(body, resolved.gateway_priority_interactive)
        try:
            priority = int(body.get("priority", class_priority))
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail="invalid priority") from exc
        if not -1000 <= priority <= 1000:
            raise HTTPException(
                status_code=400,
                detail="priority must be between -1000 and 1000",
            )

        try:
            workload = external_workload(registry, body.get("workload", "external"))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="invalid workload") from exc
        try:
            native_model = None
            resource_ids = ()
            if "model" in body:
                cfg = models.resolve(body["model"], embeddings=body.get("workload") == "embeddings",
                                     profile=body.get("profile"))
                native_model = cfg["native_id"]
                resource_ids = models.resource_ids(native_model)
                if any(w.provider != "llama-cpp-local" for w in workload):
                    raise ValueError("model outside workload")
            elif "profile" in body:
                raise ValueError("profile requires model")
        except (ValueError, TypeError):
            raise HTTPException(status_code=400, detail="invalid lease model binding") from None
        try:
            payload = await resource_leases.create(
                priority=priority,
                source=source,
                metadata=JobMetadata(capability="external-reservation", workload=workload,
                    resource_ids=resource_ids, native_model=native_model, priority_class=(
                    PriorityClass("infrastructure" if body["priority_class"] == "critical" else body["priority_class"])
                    if "priority_class" in body else None)),
            )
        except SchedulerQueueFull:
            return await queue_full_response()
        except ResourceLeaseNotAllowed:
            raise HTTPException(status_code=400, detail="workload resource unavailable") from None
        return JSONResponse(status_code=201, content=payload)

    @app.post("/resource/leases/{lease_id}/uses")
    async def begin_external_use(lease_id: str, request: Request) -> Response:
        try:
            body = await request.json()
            if not isinstance(body, dict) or set(body) != {"provider", "capability"}:
                raise ValueError()
            # Both the internal fixed adapter allowlist and the existing
            # provider/node/capability registry must allow the external use.
            await resource_leases.check_external_provider(body["provider"])
            provider = registry.provider(body["provider"])
            workload = WorkloadBinding(provider.provider_id, provider.node_id, body["capability"])
            workload.validate(registry)
        except (ValueError, TypeError, EngineLifecycleError, ResourceLeaseNotAllowed):
            raise HTTPException(status_code=400, detail="invalid external workload")
        try:
            use_id = await resource_leases.begin_external_use(lease_id, workload)
        except ResourceLeaseNotFound:
            return JSONResponse(status_code=404, content={"error": "resource_lease_not_found"})
        except (ResourceLeaseNotActive, ResourceLeaseNotAllowed):
            return JSONResponse(status_code=409, content={"error": "resource_lease_not_available"})
        return JSONResponse(status_code=201, content={"use_id": use_id})

    @app.post("/resource/leases/{lease_id}/uses/{use_id}/inspect")
    async def inspect_vision(lease_id: str, use_id: str, request: Request):
        # Same loopback/control-plane boundary as the existing lease API. There
        # is no LAN listener, remote shell, command, model or path parameter.
        try:
            body = await request.json()
            if not isinstance(body, dict) or set(body) != {"image_id"}:
                raise ValueError("image_id required")
            return await resource_leases.inspect_vision(lease_id, use_id, body["image_id"])
        except (ValueError, TypeError):
            raise HTTPException(status_code=400, detail="invalid registered image ID")
        except ResourceLeaseNotActive:
            raise HTTPException(status_code=409, detail="Vision ownership unavailable")

    @app.get("/resource/leases/{lease_id}/uses/{use_id}")
    async def verify_external_use(lease_id: str, use_id: str):
        workload = await resource_leases.verify_external_use(lease_id, use_id)
        if workload is None:
            raise HTTPException(status_code=409, detail="external GPU ownership unavailable")
        return {"provider": workload.provider, "capability": workload.capability}

    @app.delete("/resource/leases/{lease_id}/uses/{use_id}")
    async def end_external_use(lease_id: str, use_id: str) -> dict[str, bool]:
        try:
            return {"released": await resource_leases.end_external_use(lease_id, use_id)}
        except ResourceLeaseNotActive:
            raise HTTPException(status_code=409, detail="GPU transition in progress")

    @app.get("/resource/leases/{lease_id}")
    async def resource_lease_status(lease_id: str) -> dict[str, object]:
        try:
            return await resource_leases.describe(lease_id)
        except ResourceLeaseNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/resource/leases/{lease_id}/heartbeat")
    async def resource_lease_heartbeat(lease_id: str) -> dict[str, object]:
        try:
            return await resource_leases.heartbeat(lease_id)
        except ResourceLeaseNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.delete("/resource/leases/{lease_id}")
    async def release_resource_lease(lease_id: str) -> dict[str, bool]:
        return {"released": await resource_leases.release(lease_id)}

    @app.get("/api/tags")
    async def ollama_tags(request: Request) -> Response:
        return await proxy_direct(request, "/api/tags")

    @app.get("/clients/ventilation/api/tags")
    async def ventilation_ollama_tags(request: Request) -> Response:
        return await proxy_direct(request, "/api/tags")

    @app.get("/v1/models")
    async def openai_models(request: Request) -> Response:
        return await proxy_direct(request, "/v1/models")

    @app.get("/clients/hermes/v1/models")
    async def hermes_openai_models(request: Request) -> Response:
        return await proxy_direct(request, "/v1/models")

    @app.post("/api/chat")
    async def ollama_chat(request: Request) -> Response:
        return await proxy_scheduled(
            request,
            "/api/chat",
            default_priority=resolved.gateway_priority_normal,
            default_source="ollama-native",
        )

    @app.get("/clients/ventilation/v1/models")
    async def ventilation_models(request: Request) -> Response:
        return await proxy_direct(request, "/v1/models")

    @app.post("/clients/ventilation/v1/chat/completions")
    async def ventilation_native_chat(request: Request) -> Response:
        return await proxy_scheduled(request, "/v1/chat/completions",
                                     default_priority=resolved.gateway_priority_ventilation,
                                     default_source="ventilation")

    @app.post("/clients/magazyn-rtx/v1/chat/completions")
    async def magazyn_rtx_chat(request: Request) -> Response:
        # Same public OCR alias, explicitly bound to its RTX/4096 preset.
        # This UI already owns a reservation; never acquire a second ticket.
        if not (request.headers.get(_RESOURCE_LEASE_HEADER) or "").strip():
            raise HTTPException(status_code=400, detail="RTX OCR requires an existing RM lease")
        return await proxy_scheduled(request, "/v1/chat/completions",
                                     default_priority=resolved.gateway_priority_normal,
                                     default_source="magazyn-ecu-rtx-on-demand",
                                     native_profile="rtx")

    @app.post("/clients/ventilation/api/chat")
    async def ventilation_ollama_chat(request: Request) -> Response:
        return await proxy_scheduled(
            request,
            "/api/chat",
            default_priority=resolved.gateway_priority_ventilation,
            default_source="ventilation",
        )

    @app.post("/api/generate")
    async def ollama_generate(request: Request) -> Response:
        return await proxy_scheduled(
            request,
            "/api/generate",
            default_priority=resolved.gateway_priority_normal,
            default_source="ollama-native",
        )

    @app.post("/api/embed")
    async def ollama_embed(request: Request) -> Response:
        return await proxy_scheduled(
            request,
            "/api/embed",
            default_priority=resolved.gateway_priority_normal,
            default_source="embedding",
        )

    @app.post("/api/embeddings")
    async def ollama_embeddings(request: Request) -> Response:
        return await proxy_scheduled(
            request,
            "/api/embeddings",
            default_priority=resolved.gateway_priority_normal,
            default_source="embedding",
        )

    @app.post("/v1/chat/completions")
    async def openai_chat_completions(request: Request) -> Response:
        return await proxy_scheduled(
            request,
            "/v1/chat/completions",
            default_priority=resolved.gateway_priority_interactive,
            default_source="interactive",
        )

    @app.post("/clients/hermes/v1/chat/completions")
    async def hermes_openai_chat_completions(request: Request) -> Response:
        return await proxy_scheduled(
            request,
            "/v1/chat/completions",
            default_priority=resolved.gateway_priority_interactive,
            default_source="hermes",
        )

    @app.post("/v1/embeddings")
    async def openai_embeddings(request: Request) -> Response:
        return await proxy_scheduled(
            request,
            "/v1/embeddings",
            default_priority=resolved.gateway_priority_normal,
            default_source="embedding",
        )

    @app.post("/clients/hermes/v1/embeddings")
    async def hermes_openai_embeddings(request: Request) -> Response:
        return await proxy_scheduled(
            request,
            "/v1/embeddings",
            default_priority=resolved.gateway_priority_interactive,
            default_source="hermes",
        )

    from ai_bridge.control_center.app import create_control_center_app
    from ai_bridge.platform.api import create_platform_app
    app.mount(
        "/control",
        create_control_center_app(
            platform_base_url=resolved.gateway_url.rstrip("/") + "/api/v1",
            platform_api_token=resolved.platform_api_token,
        ),
    )
    app.mount(
        "/api/v1",
        create_platform_app(
            app,
            resolved,
            platform_policy,
            knowledge_runtime_factory=knowledge_runtime_factory,
        ),
    )
    return app


app = create_gateway_app()

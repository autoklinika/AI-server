"""Offline native router contract. Only HTTP and OS identity evidence are fixtures.

The real Gateway, scheduler, lease registry, translation and residency state
machine execute unchanged. No production config, credentials, processes or GPU.
"""
import inspect
import json
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx

from ai_bridge.gateway.app import create_gateway_app
from ai_bridge.gateway import app as gateway_module, native, residency, scheduler
from ai_bridge.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
MODEL = "qwen4:35b-a3b-q4-k-m-64k"
WVC_MODEL = "qwen3.8:27b-p4-64k-gpu-wvc-v1"
RTX_MODEL = "qwen4:35b-a3b-ud-iq2-xs-rtx-32k"
OCR_MODEL = "qwen3-vl:8b-instruct"
EMBED_MODEL = "bge-m3:latest"
REGISTRY = json.loads((ROOT / "deploy/direct-v2/models.json").read_text())
NATIVE_IDS = {p["native_id"] for v in REGISTRY["models"].values()
              for p in (v, *v.get("profiles", {}).values())}
PATHS = [
    "/api/chat", "/api/embed", "/api/embeddings",
    "/v1/chat/completions", "/v1/embeddings",
    "/clients/ventilation/api/chat", "/clients/ventilation/v1/chat/completions",
    "/clients/hermes/v1/chat/completions", "/clients/hermes/v1/embeddings",
]


def body_for(path="/api/chat", *, marker="fixture", stream=False, **extra):
    if path.endswith(("/embed", "/embeddings")):
        result = {"model": EMBED_MODEL, "input": marker}
        if stream:
            raise ValueError("embedding stream unsupported")
    else:
        result = {"model": OCR_MODEL if "magazyn-rtx" in path else MODEL,
                  "messages": [{"role": "user", "content": marker}], "stream": stream}
    result.update(extra)
    return result


def success(request, content="ok"):
    payload = json.loads(request.content)
    model = payload["model"]
    if request.url.path == "/v1/embeddings":
        values = payload["input"]
        n = len(values) if isinstance(values, list) and values and isinstance(values[0], str) else 1
        return httpx.Response(200, json={"model": model, "data": [
            {"index": i, "embedding": [0.25] * 1024} for i in range(n)],
            "usage": {"prompt_tokens": 4}})
    if payload.get("stream"):
        event = {"model": model, "choices": [{"index": 0, "delta": {"content": content},
                  "finish_reason": "stop"}], "usage": {"prompt_tokens": 4, "completion_tokens": 1}}
        return httpx.Response(200, content=("data: " + json.dumps(event) + "\n\ndata: [DONE]\n\n").encode(),
                              headers={"content-type": "text/event-stream"})
    return httpx.Response(200, json={"model": model, "choices": [
        {"message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 4, "completion_tokens": 1}})


class NativeRuntime:
    def __init__(self, handler=None, *, port=11437, native_ids=NATIVE_IDS):
        self.port, self.native_ids = port, native_ids
        self.handler = handler or success
        self.resident = None
        self.calls = []
        self.paths = []
        self.lifecycle = []
        self.health_status = 200
        self.router = (123, "fixture-router-birth")
        self.child = (456, "fixture-child-birth")

    def router_identity(self, *_):
        if self.resident is not None:
            raise ValueError("fixture child still resident")
        return self.router

    def resident_identity(self, cgroup, executable, router):
        assert self.resident is not None and router == self.router
        return self.child

    async def transport(self, request):
        path = request.url.path
        payload = json.loads(request.content) if request.content else {}
        assert request.url.host == "127.0.0.1" and request.url.port == self.port
        assert request.headers.get("authorization") == "Bearer " + "f" * 32
        self.paths.append(path)
        if path == "/models":
            return httpx.Response(self.health_status, json={"data": [
                {"id": n, "status": {"value": "loaded" if n == self.resident else "unloaded"}}
                for n in sorted(self.native_ids)]})
        if path == "/models/load":
            assert self.resident is None and payload["model"] in self.native_ids
            self.resident = payload["model"]
            self.lifecycle.append(("load", self.resident))
            return httpx.Response(200)
        if path == "/models/unload":
            assert self.resident == payload["model"]
            self.lifecycle.append(("unload", self.resident))
            self.resident = None
            return httpx.Response(200)
        if path == "/slots":
            assert request.url.params["model"] == self.resident
            return httpx.Response(200, json=[{"id": 0, "is_processing": False}])
        if path == "/tokenize":
            assert self.resident == payload["model"] == "DIRECT-BGE"
            return httpx.Response(200, json={"tokens": [0, 12, 2]})
        assert path in {"/v1/chat/completions", "/v1/embeddings"}, path
        assert self.resident == payload["model"] and self.resident in self.native_ids
        self.calls.append((path, payload))
        response = self.handler(request)
        return await response if inspect.isawaitable(response) else response


def make_app(handler=None, *, root=None, vision_executor=None, platform_provider=None,
             platform_policy=None, knowledge_runtime_factory=None, multi=False, registry_edit=None, **settings):
    owner = TemporaryDirectory(prefix="native-gateway-fixture-") if root is None else None
    root = Path(owner.name) if owner else Path(root)
    root.mkdir(parents=True, exist_ok=True)
    (root / "key").write_text("f" * 32)
    (root / "models.json").write_text(json.dumps(REGISTRY))
    opts = dict(gateway_native_key_file=root / "key", gateway_native_models=root / "models.json",
                gateway_gpu_marker=root / "gpu.blocked", gateway_maintenance=False,
                gateway_gpu_transition_timeout=.25, gateway_native_cgroup=root / "fixture-cgroup",
                gateway_native_executable=root / "fixture-llama-server", ollama_model=MODEL,
                gateway_vision_radio_enabled=False, knowledge_native_bge_accepted=True)
    opts.update(settings)
    runtime = NativeRuntime(handler)
    runtimes = {"local-primary": runtime}
    if multi:
        from ai_bridge.providers.accelerators import AcceleratorRegistry
        groups = {"gpu-a": {"DIRECT-QWEN4", "DIRECT-WVC", "DIRECT-OCR-4096", "DIRECT-OCR-LM0"},
                  "gpu-b": {"DIRECT-QWEN4-RTX-32K", "DIRECT-BGE", "DIRECT-OCR-RTX"}}
        if multi == 3:
            groups["gpu-b"].remove("DIRECT-OCR-RTX")
            groups["gpu-c"] = {"DIRECT-OCR-RTX"}
        runtimes = {r: NativeRuntime(handler, port=11437 + i, native_ids=ids)
                    for i, (r, ids) in enumerate(groups.items())}
        registry_data = dict(accelerators=tuple({
            "accelerator_id": r, "node_id": "ai-node-01", "kind": "discrete", "backend": "vulkan",
            "memory_class": "dedicated", "workload_classes": ["llm", "vision"],
            "device_identity": f"fixture-pci-{i}", "runtime_binding": f"Vulkan{i}",
            "binding_verified": True, "native_url": f"http://127.0.0.1:{11437 + i}",
            "native_cgroup": root / f"cgroup-{r}", "recovery_marker": root / f"{r}.blocked",
            "native_models": tuple(sorted(ids)), "native_executable": root / f"llama-{r}",
        } for i, (r, ids) in enumerate(groups.items())), provider_bindings=(
            {"provider_id": "llama-cpp-local", "accelerator_ids": tuple(groups)},) + (
            ({"provider_id": "vision-local", "accelerator_ids": ("gpu-a",)},) if vision_executor else ()))

        if registry_edit:
            registry_edit(registry_data)
        opts["gateway_accelerator_registry"] = AcceleratorRegistry(**registry_data)

    async def transport(request):
        target = next(r for r in runtimes.values() if r.port == request.url.port)
        return await target.transport(request)

    def identity(cgroup, executable, *args):
        expected = (app.state.accelerator_registry.accelerator(cgroup.name.removeprefix("cgroup-")).native_executable
                    if multi else opts["gateway_native_executable"])
        assert executable == expected
        target = runtimes[cgroup.name.removeprefix("cgroup-")] if multi else runtime
        return target.resident_identity(cgroup, executable, *args) if args else target.router_identity()

    app = create_gateway_app(Settings(_env_file=None, **opts), upstream_transport=httpx.MockTransport(transport),
        vision_executor=vision_executor, platform_provider=platform_provider,
        platform_policy=platform_policy, knowledge_runtime_factory=knowledge_runtime_factory)
    app.state.test_natives = runtimes
    app.state.test_native = runtime
    app.state.test_root = root
    original = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(a):
        # The real wait_unloaded runs against the fixture /models and router identity.
        with patch.object(residency, "router_identity", identity), \
             patch.object(native, "router_identity", identity), \
             patch.object(residency, "resident_identity", identity), \
             patch.object(residency, "power_failure_active", return_value=False), \
             patch.object(scheduler, "power_failure_active", return_value=False), \
             patch.object(gateway_module, "power_failure_active", return_value=False):
            try:
                async with original(a):
                    yield
            finally:
                if owner is not None:
                    owner.cleanup()

    app.router.lifespan_context = lifespan
    return app


@asynccontextmanager
async def api_client(app, peer="127.0.0.1"):
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=(peer, 123)),
                                     base_url="http://fixture") as client:
            yield client

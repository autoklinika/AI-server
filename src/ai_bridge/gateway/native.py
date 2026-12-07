"""Pinned native router contract. Admission and ownership remain in GPUResidency."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path


class NativeModels:
    def __init__(self, path: Path, accelerators=None):
        data = json.loads(path.read_text())
        self.models = data["models"]
        self.accelerators = accelerators if accelerators and accelerators.multi_resource else None
        if data["schema_version"] != 1 or not self.models:
            raise ValueError("invalid native model configuration")
        ids = [cfg["native_id"] for m in self.models.values()
               for cfg in [m, *m.get("profiles", {}).values()]]
        if len(set(ids)) != len(ids):
            raise ValueError("native IDs must be unique")
        if self.accelerators:
            declared = {m for a in self.accelerators.accelerators for m in a.native_models}
            if declared != set(ids):
                raise ValueError("native model registry binding mismatch")
            bound = next((b.accelerator_ids for b in self.accelerators.provider_bindings
                          if b.provider_id == "llama-cpp-local"), ())
            if not {a.accelerator_id for a in self.accelerators.accelerators if a.native_models} <= set(bound):
                raise ValueError("native provider resource mismatch")

    def resource_ids(self, native_id):
        if self.accelerators is None:
            return ()
        return (self.accelerators.resource_for_model(native_id),)

    def resolve(self, public: str, *, embeddings: bool = False, profile: str | None = None):
        # Only the recorded BGE default-tag spelling is an alias.
        canonical = "bge-m3:latest" if public == "bge-m3" else public
        model = self.models.get(canonical)
        if model is not None and profile is not None:
            model = model.get("profiles", {}).get(profile)
        if model is None or model.get("enabled") is not True:
            raise ValueError("model is not enabled; see DIRECT-V2 model decisions")
        if (model["kind"] == "embedding") != embeddings:
            raise ValueError("model does not support this route")
        self.resource_ids(model["native_id"])
        return model

    def inventory(self, *, legacy=False):
        names = [name for name, cfg in self.models.items()
                 if any(m.get("enabled") is True for m in [cfg, *cfg.get("profiles", {}).values()])]
        if legacy:
            return {"models": [{"name": name, "model": name} for name in names]}
        return {"object": "list", "data": [{"id": name, "object": "model", "owned_by": "ai-platform"} for name in names]}


def model_states(payload, expected=None):
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError("invalid native model inventory")
    result = {}
    for item in payload["data"]:
        name, status = item["id"], item["status"]["value"]
        if not isinstance(name, str) or not name or name in result:
            raise ValueError("invalid native model identity")
        if status not in {"unloaded", "loading", "loaded"} or item["status"].get("failed"):
            raise ValueError("native model state requires recovery")
        result[name] = status
    if expected is not None and set(result) != set(expected):
        raise ValueError("native model inventory binding mismatch")
    return result


def router_identity(cgroup: Path, executable: Path):
    """Ordinary systemd containment: only the router may remain after unload.

    The native child must exit, not merely report idle. The kernel then closes
    its device handles. Physical driver/resource return is a maintenance gate.
    No process launch, signalling, observer substitute, or PID ownership service.
    """
    pids = set()
    for path in [cgroup / "cgroup.procs", *cgroup.glob("**/cgroup.procs")]:
        pids.update(int(value) for value in path.read_text().split())
    if len(pids) != 1:
        raise ValueError("native model children have not exited")
    pid = pids.pop()
    proc = Path("/proc") / str(pid)
    # /proc/exe is ptrace-gated across service UIDs. The root-owned unit
    # pins ExecStart; compare its argv plus PID birth inside that unit cgroup.
    argv0 = (proc / "cmdline").read_bytes().split(b"\0", 1)[0].decode()
    if argv0 != str(executable):
        raise ValueError("native service router identity mismatch")
    birth = (proc / "stat").read_text().rsplit(")", 1)[1].split()[19]
    return pid, birth

def resident_identity(cgroup: Path, executable: Path, router):
    """Pin exactly one native model child and the original router generation."""
    pids = set()
    for path in [cgroup / "cgroup.procs", *cgroup.glob("**/cgroup.procs")]:
        pids.update(int(value) for value in path.read_text().split())
    if len(pids) != 2 or router[0] not in pids:
        raise ValueError("unexpected resident process inventory")
    records = {}
    for pid in pids:
        proc = Path("/proc") / str(pid)
        argv0 = (proc / "cmdline").read_bytes().split(b"\0", 1)[0].decode()
        if argv0 != str(executable):
            raise ValueError("unexpected resident executable")
        fields = (proc / "stat").read_text().rsplit(")", 1)[1].split()
        records[pid] = (int(fields[1]), fields[19])
    child = next(iter(pids - {router[0]}))
    if records[router[0]][1] != router[1] or records[child][0] != router[0]:
        raise ValueError("resident router or child generation mismatch")
    return child, records[child][1]


async def wait_unloaded(client, cgroup, executable, identity, timeout, poll, expected=None):
    async with asyncio.timeout(timeout):
        while True:
            response = await client.get("/models")
            response.raise_for_status()
            states = model_states(response.json(), expected)
            if all(state == "unloaded" for state in states.values()):
                try:
                    current = router_identity(cgroup, executable)
                except ValueError:
                    pass  # The native monitor may report unloaded before reap.
                else:
                    if current != identity:
                        raise ValueError("native router restarted during execution")
                    return
            await asyncio.sleep(poll)

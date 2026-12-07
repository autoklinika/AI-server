"""Pure diagnostics over trusted Gateway snapshots; never execution authority."""
from dataclasses import asdict, dataclass
from enum import StrEnum
import re


class ResourceState(StrEnum):
    IDLE = "IDLE"
    RUNNING = "RUNNING"
    SWITCHING = "SWITCHING"
    BLOCKED = "BLOCKED"


@dataclass(frozen=True, slots=True)
class EngineDescriptor:
    id: str
    provider_id: str
    status: str
    execution_available: bool

    def __post_init__(self):
        for value in (self.id, self.provider_id):
            if not isinstance(value, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", value):
                raise ValueError("invalid engine/provider id")
        if not isinstance(self.status, str) or self.status not in {
            "configured", "not_installed", "unavailable"
        }:
            raise ValueError("invalid engine status")
        if type(self.execution_available) is not bool:
            raise ValueError("execution_available must be boolean")
        if self.execution_available and self.status != "configured":
            raise ValueError("unavailable engine cannot offer execution")


@dataclass(frozen=True, slots=True)
class EngineRegistry:
    engines: tuple[EngineDescriptor, ...]

    def __post_init__(self):
        engines = tuple(self.engines)
        if not engines or any(type(engine) is not EngineDescriptor for engine in engines):
            raise ValueError("engine descriptors required")
        for field in ("id", "provider_id"):
            if len({getattr(engine, field) for engine in engines}) != len(engines):
                raise ValueError(f"duplicate engine {field}")
        object.__setattr__(self, "engines", engines)

    def snapshot(self):
        return [asdict(engine) for engine in self.engines]


DEFAULT_ENGINES = EngineRegistry((
    EngineDescriptor("llama-cpp", "llama-cpp-local", "configured", True),
    EngineDescriptor("vision", "vision-local", "not_installed", False),
))


def resource_manager_snapshot(scheduler, residency, registry=DEFAULT_ENGINES, *, activity=None):
    """Derive occupancy, not physical GPU use/readiness, without I/O or mutation.

    Call only with server-owned snapshots. Waiting jobs do not own the resource;
    multiple active tickets are inconsistent with this exclusive resource view.
    Configured execution availability describes an adapter, never a GPU grant.
    """
    result = {
        "schema_version": 1,
        "state": ResourceState.BLOCKED.value,
        "active_engine": None,
        "target_engine": None,
        "reason": "incomplete_or_invalid_snapshot",
        "engines": registry.snapshot(),
    }

    def view(state, reason, owner=None, target=None):
        result.update(state=state.value, reason=reason,
                      active_engine=owner, target_engine=target)
        return result

    if not isinstance(scheduler, dict) or not isinstance(residency, dict):
        return result
    if residency.get("resources"):
        rows = {}
        for resource_id, gpu in residency["resources"].items():
            active = [t for t in scheduler.get("active", []) if resource_id in t.get("job", {}).get("resource_ids", ())]
            queued = [t for t in scheduler.get("queued", []) if resource_id in t.get("job", {}).get("resource_ids", ())]
            local = {**scheduler, "active": active, "active_count": len(active),
                     "queued": queued, "queued_count": len(queued)}
            local["admission_blocked"] = scheduler.get("admission_blocked", True) or scheduler.get("resources", {}).get(resource_id, {}).get("admission_blocked", True)
            rows[resource_id] = resource_manager_snapshot(local, gpu, registry, activity=(
                activity if activity and any(t.get("job_id") == activity.get("job_id") for t in active) else None))
        states = {row["state"] for row in rows.values()}
        aggregate = next(state for state in ("BLOCKED", "SWITCHING", "RUNNING", "IDLE") if state in states)
        owners = {row["active_engine"] for row in rows.values()} - {None}
        result.update(state=aggregate, reason="per_resource_aggregate", resources=rows,
                      active_engine=next(iter(owners)) if len(owners) == 1 else None)
        return result
    count = scheduler.get("active_count")
    active = scheduler.get("active")
    queued = scheduler.get("queued_count")
    if (type(count) is not int or count < 0
            or not isinstance(active, list) or len(active) != count
            or type(queued) is not int or queued < 0
            or type(scheduler.get("admission_blocked")) is not bool
            or type(residency.get("recovery_required")) is not bool):
        return result
    if count > 1:
        return view(ResourceState.BLOCKED, "multiple_active_tickets")
    if scheduler["admission_blocked"] or residency["recovery_required"]:
        return view(ResourceState.BLOCKED, "recovery_or_admission_blocked")
    legacy = residency.get("state")
    if not isinstance(legacy, str) or legacy not in {
        "llm", "vision", "draining_native", "releasing_vision"
    }:
        return view(ResourceState.BLOCKED, "unknown_or_blocked_residency")
    providers = {engine.provider_id: engine for engine in registry.engines}
    engines = {engine.id: engine for engine in registry.engines}
    owners = set()
    if count:
        job = active[0].get("job") if isinstance(active[0], dict) else None
        if not isinstance(job, dict) or job.get("state") not in ("admitted", "running"):
            return result
        workload = job.get("workload")
        # JobState.snapshot() retains tuples until FastAPI JSON encoding.
        # The view consumes trusted in-process snapshots, not HTTP payloads.
        if not isinstance(workload, (tuple, list)) or not workload:
            return result
        for binding in workload:
            if not isinstance(binding, dict) or any(
                not isinstance(binding.get(key), str) or not binding[key]
                for key in ("provider", "node", "capability")
            ):
                return result
            engine = providers.get(binding["provider"])
            if engine is None or not engine.execution_available:
                return view(ResourceState.BLOCKED, "unknown_or_unavailable_engine")
            owners.add(engine.id)
    # Runtime adapters supply their own trusted activity view. Its owner must
    # match the active scheduler ticket and the configured provider binding.
    if activity is not None:
        if not isinstance(activity, dict) or count != 1:
            return view(ResourceState.BLOCKED, "invalid_engine_activity")
        engine = providers.get(activity.get("provider"))
        if (engine is None or not engine.execution_available or engine.id not in owners
                or activity.get("job_id") != active[0].get("job_id")
                or activity.get("state") not in ("RUNNING", "SWITCHING")):
            return view(ResourceState.BLOCKED, "inconsistent_engine_activity")
        return view(ResourceState(activity["state"]), "adapter_activity",
                    engine.id if activity["state"] == "RUNNING" else None,
                    engine.id if activity["state"] == "SWITCHING" else None)
    if legacy == "llm":
        if not count:
            return view(ResourceState.IDLE, "no_active_ticket")
        if "llama-cpp" not in owners:
            return view(ResourceState.BLOCKED, "inconsistent_workload")
        return view(ResourceState.RUNNING, "active_ticket",
                    "llama-cpp" if owners == {"llama-cpp"} else None)
    # Vision activity must come from the trusted lease lifecycle.
    return view(ResourceState.BLOCKED, "vision_without_verified_adapter_activity")


def engine_registry_with_vision(available: bool):
    return EngineRegistry(tuple(
        EngineDescriptor(e.id, e.provider_id, "configured" if available else "unavailable", available)
        if e.provider_id == "vision-local" else e for e in DEFAULT_ENGINES.engines))

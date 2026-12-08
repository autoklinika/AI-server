"""Static accelerator inventory and approved native model bindings.

Configuration is not live health or hardware discovery. Optional native bindings
select a resource; the existing scheduler and residency own admission and cleanup.
"""
from __future__ import annotations

from typing import Annotated, Literal, Self
from pathlib import Path
import re
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .registry import DescriptorId, DescriptorRegistry


AcceleratorKind = Literal["integrated", "discrete", "virtual"]
AcceleratorBackend = Literal["rocm", "cuda", "vulkan", "cpu", "unknown"]
MemoryClass = Literal["unified", "dedicated", "host"]
Locality = Literal["local", "remote"]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)


class AcceleratorDescriptor(_Model):
    accelerator_id: DescriptorId
    node_id: DescriptorId
    kind: AcceleratorKind
    backend: AcceleratorBackend
    memory_class: MemoryClass
    locality: Locality = "local"
    total_memory_bytes: int | None = Field(default=None, strict=True, gt=0)
    workload_classes: tuple[DescriptorId, ...] = Field(min_length=1)
    enabled: bool = True
    device_identity: str | None = None
    runtime_binding: str | None = None
    binding_verified: bool = Field(default=False, strict=True)
    native_executable: Path | None = None
    native_url: str | None = None
    native_cgroup: Path | None = None
    recovery_marker: Path | None = None
    native_models: tuple[str, ...] = ()

    def public_snapshot(self):
        return self.model_dump(mode="json", exclude={
            "device_identity", "runtime_binding", "native_url", "native_cgroup", "recovery_marker", "native_models", "native_executable"})


    @model_validator(mode="after")
    def validate_workload_classes(self) -> Self:
        if len(set(self.workload_classes)) != len(self.workload_classes):
            raise ValueError("duplicate accelerator workload class")
        return self


class ProviderAcceleratorBinding(_Model):
    provider_id: DescriptorId
    accelerator_ids: tuple[DescriptorId, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_accelerators(self) -> Self:
        if len(set(self.accelerator_ids)) != len(self.accelerator_ids):
            raise ValueError("duplicate provider accelerator binding")
        return self


class AcceleratorRequirements(_Model):
    backends: tuple[AcceleratorBackend, ...] = ()
    memory_classes: tuple[MemoryClass, ...] = ()
    min_memory_bytes: int | None = Field(default=None, strict=True, gt=0)
    locality: Locality | None = None

    @model_validator(mode="after")
    def unique_constraints(self) -> Self:
        if len(set(self.backends)) != len(self.backends):
            raise ValueError("duplicate accelerator backend requirement")
        if len(set(self.memory_classes)) != len(self.memory_classes):
            raise ValueError("duplicate accelerator memory-class requirement")
        return self


class AcceleratorRegistry(_Model):
    schema_version: int = Field(default=1, strict=True, ge=1, le=1)
    accelerators: tuple[AcceleratorDescriptor, ...] = Field(min_length=1)
    provider_bindings: tuple[ProviderAcceleratorBinding, ...] = ()

    @model_validator(mode="after")
    def unique_ids(self) -> Self:
        ids = [item.accelerator_id for item in self.accelerators]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate accelerator identifier")
        providers = [item.provider_id for item in self.provider_bindings]
        if len(set(providers)) != len(providers):
            raise ValueError("duplicate provider accelerator binding")
        if self.multi_resource:
            for field in ("device_identity", "runtime_binding", "native_url", "native_cgroup", "recovery_marker"):
                values = [getattr(item, field) for item in self.accelerators]
                if any(value is None for value in values) or len(set(values)) != len(values):
                    raise ValueError("missing or overlapping native resource binding")
            paths = [p for item in self.accelerators for p in (item.native_cgroup, item.recovery_marker)]
            if any(not p.is_absolute() or ".." in p.parts for p in paths):
                raise ValueError("resource paths must be absolute")
            if any(a == b or a in b.parents or b in a.parents
                   for i, a in enumerate(paths) for b in paths[i + 1:]):
                raise ValueError("overlapping resource paths")
            models = [m for item in self.accelerators for m in item.native_models]
            if len(set(models)) != len(models):
                raise ValueError("duplicate native model binding")
            for item in self.accelerators:
                prefix = {"vulkan": "Vulkan", "cuda": "CUDA", "rocm": "ROCm"}.get(item.backend)
                if (item.native_executable is None or not item.native_executable.is_absolute()
                        or ".." in item.native_executable.parts
                        or prefix is None or not re.fullmatch(prefix + r"[0-9]+", item.runtime_binding)):
                    raise ValueError("invalid native executable or backend binding")
                url = urlsplit(item.native_url)
                if (url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port
                        or item.native_url != f"http://127.0.0.1:{url.port}"
                        or url.username or url.password or url.path or url.query or url.fragment
                        or item.locality != "local" or not item.device_identity.strip()
                        or not item.runtime_binding.strip()
                        or (item.enabled and item.binding_verified and not item.native_models)):
                    raise ValueError("invalid local native resource binding")
        for item in self.accelerators:
            if item.native_models and "llm" not in item.workload_classes:
                raise ValueError("native profiles require llm workload class")
        for binding in self.provider_bindings:
            required = {"llama-cpp-local": "llm", "vision-local": "vision"}.get(binding.provider_id)
            for resource_id in binding.accelerator_ids:
                if required and required not in self.accelerator(resource_id).workload_classes:
                    raise ValueError("provider accelerator workload mismatch")
        return self

    @property
    def active_accelerators(self):
        return tuple(a for a in self.accelerators if a.enabled and a.binding_verified)

    @property
    def multi_resource(self):
        return any(item.native_url is not None or item.native_models or item.device_identity is not None
                   or item.runtime_binding is not None or item.binding_verified
                   or item.native_cgroup is not None or item.recovery_marker is not None
                   or item.native_executable is not None
                   for item in self.accelerators)

    def vision_scope(self) -> dict:
        """Private static contract, never hardware evidence or a public selector."""
        bindings = [b for b in self.provider_bindings if b.provider_id == "vision-local"]
        if not self.multi_resource or len(bindings) != 1 or len(bindings[0].accelerator_ids) != 1:
            raise ValueError("Vision requires one explicit native resource")
        item = self.accelerator(bindings[0].accelerator_ids[0])
        if not item.enabled or not item.binding_verified or "vision" not in item.workload_classes:
            raise ValueError("Vision resource disabled or unverified")
        return {key: str(getattr(item, key)) for key in (
            "accelerator_id", "device_identity", "runtime_binding", "native_url", "native_cgroup",
            "backend", "native_executable")}

    def vision_global_scope(self) -> dict:
        scope = self.vision_scope()
        keys = tuple(scope)
        return {**scope, "mode": "multi-global", "native_scopes": sorted(
            ({**{key: str(getattr(item, key)) for key in keys},
              "native_models": sorted(item.native_models)} for item in self.active_accelerators),
            key=lambda item: item["accelerator_id"])}

    def resource_for_model(self, native_id: str) -> str:
        matches = [item for item in self.accelerators if native_id in item.native_models]
        if len(matches) != 1 or not matches[0].enabled or not matches[0].binding_verified:
            raise ValueError("native resource is unknown, disabled or unverified")
        return matches[0].accelerator_id

    def accelerator(self, accelerator_id: str) -> AcceleratorDescriptor:
        for item in self.accelerators:
            if item.accelerator_id == accelerator_id:
                return item
        raise ValueError("unknown accelerator descriptor")

    def validate_references(self, providers: DescriptorRegistry) -> None:
        node_ids = {node.node_id for node in providers.nodes}
        for item in self.accelerators:
            if item.node_id not in node_ids:
                raise ValueError("accelerator node mismatch")
        for binding in self.provider_bindings:
            provider = providers.provider(binding.provider_id)
            for accelerator_id in binding.accelerator_ids:
                item = self.accelerator(accelerator_id)
                if self.multi_resource and item.node_id != provider.node_id:
                    raise ValueError("native provider node binding mismatch")
    def candidates(
        self,
        provider_id: str,
        requirements: AcceleratorRequirements | None = None,
    ) -> tuple[AcceleratorDescriptor, ...]:
        req = requirements or AcceleratorRequirements()
        binding = next(
            (item for item in self.provider_bindings if item.provider_id == provider_id),
            None,
        )
        if binding is None:
            return ()
        result = []
        for accelerator_id in binding.accelerator_ids:
            item = self.accelerator(accelerator_id)
            if not item.enabled:
                continue
            if req.backends and item.backend not in req.backends:
                continue
            if req.memory_classes and item.memory_class not in req.memory_classes:
                continue
            if req.locality is not None and item.locality != req.locality:
                continue
            if req.min_memory_bytes is not None:
                if item.total_memory_bytes is None or item.total_memory_bytes < req.min_memory_bytes:
                    continue
            result.append(item)
        return tuple(result)

    def snapshot(self) -> dict[str, object]:
        return {"schema_version": self.schema_version,
                "accelerators": [item.public_snapshot() for item in self.accelerators],
                "provider_bindings": [item.model_dump(mode="json") for item in self.provider_bindings]}


def accelerator_state_snapshot(
    registry: AcceleratorRegistry,
    primary_residency: dict[str, object],
    *,
    primary_accelerator_id: str = "local-primary",
    scheduler: dict | None = None,
) -> dict[str, object]:
    if registry.multi_resource and primary_accelerator_id not in {a.accelerator_id for a in registry.accelerators}:
        primary_accelerator_id = registry.accelerators[0].accelerator_id
    devices = []
    for item in registry.accelerators:
        row = item.public_snapshot()
        row["residency"] = (
            dict(primary_residency.get("resources", {}).get(item.accelerator_id, primary_residency))
            if item.accelerator_id == primary_accelerator_id or item.accelerator_id in primary_residency.get("resources", {})
            else {
                "state": "unmanaged",
                "recovery_required": False,
                "cleanup_evidence": None,
            }
        )
        if scheduler and item.accelerator_id in scheduler.get("resources", {}):
            row.update(scheduler["resources"][item.accelerator_id])
        elif registry.multi_resource and (not item.enabled or not item.binding_verified):
            row.update(admission_blocked=True, active_count=0, queued_count=0)
            row["residency"] = {"state": "disabled" if not item.enabled else "unverified",
                                "recovery_required": False, "cleanup_evidence": None}
        devices.append(row)
    return {
        "schema_version": registry.schema_version,
        "primary_accelerator_id": primary_accelerator_id,
        "devices": devices,
        "provider_bindings": [
            item.model_dump(mode="json") for item in registry.provider_bindings
        ],
    }


def local_accelerator_registry(node_id: str = "ai-node-01", *, vision: bool = False) -> AcceleratorRegistry:
    """N0 baseline: describe today's single shared local accelerator explicitly."""
    return AcceleratorRegistry(
        accelerators=(AcceleratorDescriptor(
            accelerator_id="local-primary",
            node_id=node_id,
            kind="integrated",
            backend="unknown",
            memory_class="unified",
            workload_classes=("llm",) + (("vision",) if vision else ()),
        ),),
        provider_bindings=(
            ProviderAcceleratorBinding(
                provider_id="llama-cpp-local",
                accelerator_ids=("local-primary",),
            ),
        ) + ((ProviderAcceleratorBinding(provider_id="vision-local",
                    accelerator_ids=("local-primary",)),) if vision else ()),
    )

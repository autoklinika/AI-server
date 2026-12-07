"""Stateless execution hooks; ownership stays with the Gateway scheduler/leases.

These checks describe legacy runtime occupancy, never physical GPU reuse safety.
Only server-owned provider bindings may select an adapter.
"""
from types import MappingProxyType
from typing import Protocol

from .residency import GPUResidency, ResidencyError


class EngineLifecycleError(ResidencyError):
    pass


class EngineLifecycle(Protocol):
    async def prepare(self, residency: GPUResidency | None) -> None: ...
    def verify_active(self, residency: GPUResidency | None) -> bool: ...
    async def release(self, residency: GPUResidency | None) -> None: ...


class NativeLifecycle:
    __slots__ = ()

    async def prepare(self, residency):
        if not self.verify_active(residency):
            raise EngineLifecycleError("llama.cpp requires LLM residency")

    def verify_active(self, residency):
        # None preserves standalone lease-registry users without residency.
        return residency is None or residency.state == "llm"

    async def release(self, residency):
        if residency is not None:
            await residency.unload_native()


_ADAPTERS = MappingProxyType({
    "llama-cpp-local": NativeLifecycle(),
})
# External execution is a separate, explicit permission, not adapter discovery.
_EXTERNAL_PROVIDERS = frozenset()


def lifecycle_for(provider: str, *, external: bool = False) -> EngineLifecycle:
    if provider == "vision-local":
        raise EngineLifecycleError("DENIED_UNAVAILABLE: vision-local")
    if provider not in _ADAPTERS or (external and provider not in _EXTERNAL_PROVIDERS):
        raise EngineLifecycleError("execution adapter unavailable for this path")
    return _ADAPTERS[provider]

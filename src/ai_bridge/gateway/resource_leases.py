from __future__ import annotations
import asyncio, secrets, logging
from dataclasses import asdict, dataclass, replace
from time import monotonic
from .admission import WorkloadBinding, external_workload
from .engine_lifecycle import EngineLifecycleError, lifecycle_for
from .vision_lifecycle import VisionLifecycleAdapter, VisionOwner, valid_image_id, executor_available
from .jobs import JobLifecycle, JobMetadata
from .scheduler import PriorityScheduler, SchedulerTicket

class ResourceLeaseError(RuntimeError): pass
class ResourceLeaseNotFound(ResourceLeaseError): pass
class ResourceLeaseNotActive(ResourceLeaseError): pass
class ResourceLeaseNotAllowed(ResourceLeaseError): pass

@dataclass
class _Lease:
    lease_id:str
    job_id:int
    priority:int
    source:str
    created_at:float
    last_heartbeat:float
    in_use:int=0
    release_when_idle:bool=False
    external_use_id: str | None = None
    ended_use_id: str | None = None
    external_workload: WorkloadBinding | None = None
    lifecycle: object | None = None
    vision_resource_id: str | None = None

class ResourceLeaseRegistry:
    def __init__(self,scheduler:PriorityScheduler,*,ttl_seconds:float=45.0, residency=None, vision_executor=None,
                 vision_scope=None, vision_scope_current=None)->None:
        if ttl_seconds<=0: raise ValueError("ttl_seconds must be > 0")
        self.residency = residency
        self.residencies = {}
        self.vision_executor = vision_executor
        self.vision_scope = dict(vision_scope) if vision_scope is not None else None
        self.vision_scope_current = vision_scope_current
        self.scheduler=scheduler; self.ttl_seconds=float(ttl_seconds)
        self._lock=asyncio.Lock(); self._leases={}

    def residency_for(self, ticket, resource_id):
        if self.residencies:
            if resource_id not in ticket.resource_ids:
                raise ResourceLeaseNotAllowed("resource outside admitted ticket")
            return self.residencies[resource_id]
        return self.residency

    def residency_snapshot(self):
        if not self.residencies:
            return self.residency.snapshot()
        rows = {r: v.snapshot() for r, v in self.residencies.items()}
        result = dict(next(iter(rows.values())))
        states = {v["state"] for v in rows.values()}
        result.update(state="blocked" if "blocked" in states else (next(iter(states)) if len(states) == 1 else "mixed"),
                      recovery_required=any(v["recovery_required"] for v in rows.values()),
                      native_model=None, native_inference_active=any(v["native_inference_active"] for v in rows.values()),
                      native_warm=any(v["native_warm"] for v in rows.values()),
                      cleanup_evidence=None, resources=rows)
        return result

    async def create(self,*,priority:int,source:str,metadata:JobMetadata|None=None)->dict[str,object]:
        metadata = metadata or JobMetadata(capability="external-reservation")
        if not metadata.workload:
            metadata = replace(metadata, workload=external_workload(self.scheduler.registry))
        for workload in metadata.workload:
            if (workload.provider == "vision-local"
                    and not getattr(self, "vision_resource_available", True)):
                raise ResourceLeaseNotAllowed("Vision resource not admitted")
        explicit_vision = (len(metadata.workload) == 1
                        and metadata.workload[0].provider == "vision-local"
                        and metadata.workload[0].capability == "pcb-inspection")
        local_vision = explicit_vision and self.vision_scope is not None and self.vision_scope.get("mode") != "multi-global"
        if explicit_vision and self.vision_scope is not None:
            await self.check_external_provider("vision-local")
        if local_vision:
            resource_id = self.vision_scope["accelerator_id"]
            if metadata.resource_ids and metadata.resource_ids != (resource_id,):
                raise ResourceLeaseNotAllowed("Vision reservation scope mismatch")
            metadata = replace(metadata, resource_ids=(resource_id,))
        # Acquire the registry lock first: cancellation waiting for it must not
        # leave a scheduler reservation without a lease/reaper owner.
        async with self._lock:
            reservation = await self.scheduler.reserve(priority=priority, source=source, metadata=metadata)
            now = monotonic()
            lease_id = secrets.token_urlsafe(24)
            rec = _Lease(lease_id, reservation.job_id, reservation.priority, reservation.source, now, now)
            rec.vision_resource_id = resource_id if local_vision else None
            self._leases[lease_id] = rec
        try:
            return await self.describe(lease_id)
        except BaseException:
            await asyncio.shield(self.release(lease_id))
            raise

    async def describe(self,lease_id:str)->dict[str,object]:
        rec=await self._record(lease_id); status=await self.scheduler.job_status(rec.job_id)
        if status is None:
            async with self._lock: self._leases.pop(lease_id,None)
            raise ResourceLeaseNotFound("resource lease no longer exists")
        return {"lease_id":lease_id,**status}

    async def heartbeat(self,lease_id:str)->dict[str,object]:
        async with self._lock:
            rec=self._leases.get(lease_id)
            if rec is None: raise ResourceLeaseNotFound("resource lease not found")
            rec.last_heartbeat=monotonic()
        return await self.describe(lease_id)

    async def begin_use(self, lease_id: str, *, workload: WorkloadBinding | None = None, resource_ids=(), native_model=None) -> SchedulerTicket:
        async with self._lock:
            rec = self._leases.get(lease_id)
            if rec is None:
                raise ResourceLeaseNotFound("resource lease not found")
            if self.scheduler.admission_blocked:
                raise ResourceLeaseNotActive("GPU admission blocked")
            ticket = await self.scheduler.active_ticket(rec.job_id)
            if ticket is None or rec.in_use or rec.external_use_id or rec.release_when_idle:
                raise ResourceLeaseNotActive("resource lease is not available")
            if workload is not None:
                workload.validate(self.scheduler.registry)
                status = await self.scheduler.job_status(rec.job_id)
                allowed = status["job"]["workload"]
                if {"provider": workload.provider, "node": workload.node, "capability": workload.capability} not in allowed:
                    raise ResourceLeaseNotAllowed("workload outside resource lease")
            if (not set(resource_ids) <= set(ticket.resource_ids)
                    or (ticket.native_model is not None
                        and ticket.native_model != native_model)
                    or (self.scheduler.resource_available and not all(
                        self.scheduler.resource_available(r) for r in ticket.resource_ids))):
                raise ResourceLeaseNotAllowed("model or resource outside resource lease")
            rec.in_use = 1
            rec.last_heartbeat = monotonic()
            return ticket

    async def begin_external_use(self, lease_id: str, workload: WorkloadBinding) -> str:
        async with self._lock:
            rec = self._leases.get(lease_id)
            if rec is None:
                raise ResourceLeaseNotFound("resource lease not found")
            if self.scheduler.admission_blocked:
                raise ResourceLeaseNotActive("GPU admission blocked")
            ticket = await self.scheduler.active_ticket(rec.job_id)
            if ticket is None or rec.in_use or rec.external_use_id or rec.release_when_idle:
                raise ResourceLeaseNotActive("resource lease is not available")
            workload.validate(self.scheduler.registry)
            status = await self.scheduler.job_status(rec.job_id)
            if asdict(workload) not in status["job"]["workload"]:
                raise ResourceLeaseNotAllowed("workload outside resource lease")
            self.require_external_provider(workload.provider)
            if workload.provider == "vision-local" and self.vision_scope is not None and self.vision_scope.get("mode") != "multi-global":
                if (rec.vision_resource_id != self.vision_scope["accelerator_id"]
                        or ticket.resource_ids != (rec.vision_resource_id,)):
                    raise ResourceLeaseNotAllowed("Vision ticket scope mismatch")
            # Pin before I/O, including cancellation/disconnect. Failure must
            # retain ownership even when the worker releases or stops heartbeats.
            rec.external_use_id = secrets.token_urlsafe(24)
            rec.external_workload = workload
            if workload.provider == "vision-local":
                owner = VisionOwner(lease_id, rec.external_use_id, rec.job_id)
                adapter = VisionLifecycleAdapter(self.vision_executor, owner,
                    lambda: (self._leases.get(lease_id) is rec
                             and rec.external_use_id == owner.use_id
                             and rec.job_id == owner.job_id
                             and not self.scheduler.admission_blocked
                             and self._vision_scope_valid()),
                    resource_id=self.vision_scope["accelerator_id"] if self.vision_scope else "local-primary")
            else:
                adapter = lifecycle_for(workload.provider, external=True)
            rec.lifecycle = adapter
            rec.in_use = 1
        async def current_owner():
            current = await self.scheduler.active_ticket(rec.job_id)
            return (current is ticket and self._leases.get(lease_id) is rec
                    and rec.external_use_id == owner.use_id
                    and not self.scheduler.admission_blocked and self._vision_scope_valid()
                    and (not self.scheduler.resource_available or all(
                        self.scheduler.resource_available(r) for r in ticket.resource_ids)))
        if isinstance(adapter, VisionLifecycleAdapter):
            adapter.current_owner = current_owner
        try:
            # Legacy observation covers all GPUs; only a pinned local lease
            # may enter its own residency without draining the other resources.
            if isinstance(adapter, VisionLifecycleAdapter) and rec.vision_resource_id is None:
                if self.residencies and set(ticket.resource_ids) != set(self.residencies):
                    raise ResourceLeaseNotAllowed("Vision requires global exclusivity")
                for residency in self.residencies.values():
                    await residency.unload_native()
                    await residency.native_idle()
            await adapter.prepare(self._vision_residency(rec))
        except BaseException as exc:
            self._block()
            if isinstance(adapter, VisionLifecycleAdapter) and isinstance(exc, Exception):
                raise EngineLifecycleError("Vision preparation failed closed") from exc
            raise
        finally:
            # No await: identity remains pinned throughout the transition.
            rec.in_use = 0
            rec.last_heartbeat = monotonic()
        return rec.external_use_id

    async def verify_external_use(self, lease_id: str, use_id: str):
        # Pin the use across root I/O without holding the registry lock. Native
        # requests and a second reservation must remain independently runnable.
        async with self._lock:
            rec = self._leases.get(lease_id)
            if (rec is None or rec.external_use_id != use_id or rec.in_use
                    or self.scheduler.admission_blocked or rec.external_workload is None):
                return None
            ticket = await self.scheduler.active_ticket(rec.job_id)
            if ticket is None:
                self._block()
                return None
            rec.in_use = 1
        try:
            if isinstance(rec.lifecycle, VisionLifecycleAdapter):
                verified = await rec.lifecycle.verify_current(self._vision_residency(rec))
            else:
                verified = rec.lifecycle.verify_active(self._vision_residency(rec))
            async with self._lock:
                verified = (verified and self._leases.get(lease_id) is rec
                            and rec.external_use_id == use_id
                            and await self.scheduler.active_ticket(rec.job_id) is ticket
                            and not self.scheduler.admission_blocked)
                if not verified:
                    self._block()
                return rec.external_workload if verified else None
        except BaseException:
            self._block()
            raise
        finally:
            rec.in_use = 0
            rec.last_heartbeat = monotonic()

    async def end_external_use(self, lease_id: str, use_id: str) -> bool:
        async with self._lock:
            rec = self._leases.get(lease_id)
            if rec is not None and rec.external_use_id is None and rec.ended_use_id == use_id:
                return True
            if rec is None or rec.external_use_id != use_id:
                return False
            if rec.in_use:
                raise ResourceLeaseNotActive("GPU transition already in progress")
            if await self.scheduler.active_ticket(rec.job_id) is None:
                self._block()
                raise ResourceLeaseNotActive("resource lease is no longer active")
            rec.in_use = 1
        try:
            await rec.lifecycle.release(self._vision_residency(rec))
        except BaseException as exc:
            self._block()
            rec.in_use = 0
            rec.last_heartbeat = monotonic()
            if isinstance(rec.lifecycle, VisionLifecycleAdapter) and isinstance(exc, Exception):
                raise EngineLifecycleError("Vision cleanup failed closed") from exc
            raise
        # Reacquiring can be cancelled. Keep external ownership in that case;
        # safe false-negative, never reopen admission on incomplete cleanup.
        try:
            async with self._lock:
                if rec.release_when_idle:
                    await self.scheduler.release_job(rec.job_id)
                rec.in_use = 0
                rec.last_heartbeat = monotonic()
                rec.ended_use_id = use_id
                rec.external_use_id = None
                rec.external_workload = None
                rec.lifecycle = None
                if rec.release_when_idle:
                    self._leases.pop(lease_id, None)
                return True
        except BaseException:
            self._block()
            raise

    def _vision_residency(self, rec):
        return self.residencies[rec.vision_resource_id] if rec.vision_resource_id else self.residency

    def _vision_scope_valid(self):
        if self.vision_scope is None:
            return True
        try:
            return (self.vision_scope_current() == self.vision_scope
                    and getattr(self.vision_executor, "scope", None) == self.vision_scope
                    and self.vision_executor.resource_id == self.vision_scope["accelerator_id"])
        except (ValueError, KeyError, TypeError, OSError):
            return False

    async def check_external_provider(self, provider):
        self.require_external_provider(provider)
        if provider == "vision-local":
            # A pinned current Vision use owns the serial root server. Admission
            # may queue behind it; availability is checked afresh at transfer.
            busy = any(r.external_use_id and isinstance(r.lifecycle, VisionLifecycleAdapter)
                       for r in self._leases.values())
            if not busy and await executor_available(self.vision_executor) is not True:
                raise ResourceLeaseNotAllowed("Vision executor NOT_ADMITTED")
            self.require_external_provider(provider)

    def require_external_provider(self, provider):
        if provider == "vision-local":
            runtime = self.vision_executor
            if self.vision_scope is not None:
                resource_id = self.vision_scope["accelerator_id"]
                if (not self._vision_scope_valid() or resource_id not in self.residencies
                        or not getattr(self, "vision_resource_available", False)
                        or (self.scheduler.resource_available and not self.scheduler.resource_available(resource_id))):
                    raise ResourceLeaseNotAllowed("Vision local scope NOT_ADMITTED")
                return
            if (not getattr(self, "vision_resource_available", True)
                    or runtime is None or runtime.resource_id != "local-primary"
                    or self.scheduler.max_concurrency != 1):
                raise ResourceLeaseNotAllowed("Vision executor NOT_ADMITTED")
            return
        try:
            lifecycle_for(provider, external=True)
        except EngineLifecycleError as exc:
            raise ResourceLeaseNotAllowed(str(exc)) from exc

    def _block(self):
        self.scheduler.admission_blocked = True
        if self.residency is not None:
            self.residency.cleanup_failed("vision", RuntimeError("global Vision ownership uncertain"))

    async def inspect_vision(self, lease_id: str, use_id: str, image_id: str):
        if not valid_image_id(image_id):
            raise ValueError("invalid registered image ID")
        async with self._lock:
            rec = self._leases.get(lease_id)
            if (rec is None or rec.external_use_id != use_id or rec.in_use
                    or rec.release_when_idle or self.scheduler.admission_blocked
                    or not isinstance(rec.lifecycle, VisionLifecycleAdapter)):
                raise ResourceLeaseNotActive("Vision ownership unavailable")
            if await self.scheduler.active_ticket(rec.job_id) is None:
                self._block()
                raise ResourceLeaseNotActive("Vision reservation not active")
            if rec.lifecycle.completed:
                raise ResourceLeaseNotActive("Vision use already executed")
            rec.in_use = 1
        try:
            return await rec.lifecycle.execute(self._vision_residency(rec), image_id)
        except BaseException as exc:
            self._block()
            if isinstance(exc, Exception):
                raise EngineLifecycleError("Vision inspection failed closed") from exc
            raise
        finally:
            rec.in_use = 0
            rec.last_heartbeat = monotonic()

    def engine_activity(self):
        """Trusted diagnostic view only; never used to grant GPU ownership."""
        for rec in self._leases.values():
            if isinstance(rec.lifecycle, VisionLifecycleAdapter) and rec.external_use_id:
                return {"job_id": rec.job_id, "provider": "vision-local",
                        "state": "SWITCHING" if rec.lifecycle.phase != "execute" else "RUNNING"}
        return None

    async def end_use(self,lease_id:str,*,release:bool=False)->None:
        async with self._lock:
            rec=self._leases.get(lease_id)
            if rec is None: return
            rec.in_use=max(0,rec.in_use-1); rec.last_heartbeat=monotonic()
            if release: rec.release_when_idle=True
            if rec.in_use==0 and not rec.external_use_id and rec.release_when_idle:
                await self.scheduler.release_job(rec.job_id)
                self._leases.pop(lease_id,None)

    async def release(self,lease_id:str)->bool:
        async with self._lock:
            rec=self._leases.get(lease_id)
            if rec is None: return False
            if rec.in_use or rec.external_use_id:
                rec.release_when_idle=True; return True
            await self.scheduler.release_job(rec.job_id)
            self._leases.pop(lease_id,None)
            return True

    async def reap_expired(self)->int:
        now=monotonic()
        async with self._lock:
            expired=[lid for lid,r in self._leases.items() if r.in_use==0 and not r.external_use_id and now-r.last_heartbeat>self.ttl_seconds]
            removed = 0
            for lid in expired:
                rec=self._leases[lid]
                try:
                    await self.scheduler.release_job(rec.job_id, state=JobLifecycle.EXPIRED)
                except RuntimeError:
                    logging.getLogger(__name__).error("Lease expiry retained uncertain ownership job=%s", rec.job_id)
                    continue
                self._leases.pop(lid)
                removed += 1
        return removed

    async def snapshot(self)->dict[str,object]:
        async with self._lock:
            leases = []
            for rec in sorted(self._leases.values(), key=lambda item: item.job_id):
                status = await self.scheduler.job_status(rec.job_id)
                leases.append({"job_id": rec.job_id, "priority": rec.priority,
                               "source": rec.source, "in_use": rec.in_use,
                               "release_when_idle": rec.release_when_idle,
                               "external_in_use": rec.external_use_id is not None,
                               "external_workload": asdict(rec.external_workload) if rec.external_workload else None,
                               "job": status["job"] if status else None})
            return {"lease_count": len(leases), "leases": leases}


    async def _record(self,lease_id:str)->_Lease:
        async with self._lock:
            rec=self._leases.get(str(lease_id))
            if rec is None: raise ResourceLeaseNotFound("resource lease not found")
            return rec

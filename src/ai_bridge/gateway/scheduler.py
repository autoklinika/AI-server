from __future__ import annotations

import asyncio
import heapq
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from itertools import count
from time import monotonic
from pathlib import Path
import os
from typing import AsyncIterator
from collections import OrderedDict

from ai_bridge.providers.registry import DescriptorRegistry, local_descriptor_registry

from .jobs import JobLifecycle, JobMetadata, JobState, TERMINAL_STATES


class SchedulerQueueFull(RuntimeError):
    """Raised when the waiting queue reached its configured limit."""


@dataclass(frozen=True)
class SchedulerTicket:
    job_id: int
    priority: int
    source: str
    queued_at_monotonic: float
    started_at_monotonic: float
    request_id: str
    platform_job_id: str
    resource_ids: tuple[str, ...] = ()
    native_model: str | None = None

    @property
    def wait_ms(self) -> float:
        return max(0.0, (self.started_at_monotonic - self.queued_at_monotonic) * 1000.0)


@dataclass(frozen=True)
class SchedulerReservation:
    """Identity returned for an externally managed job before it becomes active."""

    job_id: int
    priority: int
    source: str
    queued_at_monotonic: float


@dataclass
class _PendingJob:
    job_id: int
    priority: int
    sequence: int
    source: str
    queued_at_monotonic: float
    future: asyncio.Future[SchedulerTicket]


def power_failure_active() -> bool:
    """Volatile, independently supervised UPS gate; no GPU marker contamination."""
    return Path(os.environ.get("AI_UPS_RM_MARKER",
                               "/run/ai-ups-rm/power_failure")).is_file()


class PriorityScheduler:
    """Priority admission scheduler used before local AI work.

    Lower numeric priority wins. Jobs with the same priority are admitted FIFO.
    The scheduler deliberately does not preempt already-running work; it decides
    which waiting job receives the next free execution slot.

    ``acquire()`` is used by normal in-process HTTP requests. ``reserve()`` exposes
    the same queue to external workers (for example FLUX/LTX jobs) without making
    those workers hold an HTTP request open while waiting.
    """

    def __init__(self, *, max_concurrency: int = 1, max_queue_size: int = 128, history_limit: int = 128,
                 registry: DescriptorRegistry | None = None, resource_ids: tuple[str, ...] = ()) -> None:
        if max_concurrency < 1:
            raise ValueError("max_concurrency must be >= 1")
        if max_queue_size < 1:
            raise ValueError("max_queue_size must be >= 1")
        if history_limit < 0:
            raise ValueError("history_limit must be >= 0")
        self.history_limit = history_limit
        self.registry = registry or local_descriptor_registry()
        self._jobs: dict[int, JobState] = {}
        self._history: OrderedDict[int, JobState] = OrderedDict()
        self.max_concurrency = max_concurrency
        self.max_queue_size = max_queue_size
        self._lock = asyncio.Lock()
        self._sequence = count(1)
        self._heap: list[tuple[int, int, int]] = []
        self._pending: dict[int, _PendingJob] = {}
        self._active: dict[int, SchedulerTicket] = {}
        self._admission_blocked = False
        self.release_guard = None
        self.resource_ids = resource_ids
        if len(set(resource_ids)) != len(resource_ids):
            raise ValueError("duplicate scheduler resource")
        self.resource_guard = None
        self.resource_available = None

    @property
    def admission_blocked(self) -> bool:
        return self._admission_blocked or power_failure_active()

    @admission_blocked.setter
    def admission_blocked(self, value: bool) -> None:
        # Keep existing GPU residency/recovery blockers independent of UPS.
        self._admission_blocked = bool(value)

    async def _enqueue(self, *, priority: int, source: str, metadata: JobMetadata | None = None) -> _PendingJob:
        metadata = metadata or JobMetadata()
        if self.resource_ids:
            requested = metadata.resource_ids or self.resource_ids
            if len(set(requested)) != len(requested) or not set(requested) <= set(self.resource_ids):
                raise ValueError("unknown scheduler resource")
            metadata = replace(metadata, resource_ids=requested)
        elif metadata.resource_ids:
            raise ValueError("resource binding requires configured scheduler")
        self.registry.capability(metadata.capability)
        for workload in metadata.workload:
            workload.validate(self.registry)
        source = source.strip() or "unknown"
        loop = asyncio.get_running_loop()
        sequence = next(self._sequence)
        pending = _PendingJob(
            job_id=sequence,
            priority=int(priority),
            sequence=sequence,
            source=source,
            queued_at_monotonic=monotonic(),
            future=loop.create_future(),
        )

        async with self._lock:
            if self.admission_blocked:
                raise SchedulerQueueFull("ups_power_failure")
            if self.resource_available and not all(self.resource_available(r) for r in metadata.resource_ids):
                raise SchedulerQueueFull("resource admission blocked")
            self._purge_cancelled_locked()
            self._jobs[pending.job_id] = JobState.create(metadata, priority)
            if len(self._pending) >= self.max_queue_size:
                self._finish_locked(pending.job_id, JobLifecycle.FAILED)
                raise SchedulerQueueFull(
                    f"scheduler queue is full ({self.max_queue_size} waiting jobs)"
                )
            self._jobs[pending.job_id] = self._jobs[pending.job_id].transition(JobLifecycle.QUEUED)
            self._pending[pending.job_id] = pending
            heapq.heappush(
                self._heap,
                (pending.priority, pending.sequence, pending.job_id),
            )
            self._dispatch_locked()
        return pending

    async def reserve(self, *, priority: int, source: str, metadata: JobMetadata | None = None) -> SchedulerReservation:
        """Register an external job in the same queue and return immediately.

        The caller polls :meth:`job_status` until the reservation is active and
        later releases it with :meth:`release_job`. This is the primitive used by
        the Resource Lease API.
        """

        pending = await self._enqueue(priority=priority, source=source, metadata=metadata)
        return SchedulerReservation(
            job_id=pending.job_id,
            priority=pending.priority,
            source=pending.source,
            queued_at_monotonic=pending.queued_at_monotonic,
        )

    async def acquire(self, *, priority: int, source: str, metadata: JobMetadata | None = None) -> SchedulerTicket:
        pending = await self._enqueue(priority=priority, source=source, metadata=metadata)
        try:
            return await pending.future
        except asyncio.CancelledError:
            # Cancellation can happen while queued or in the narrow window after
            # _dispatch_locked() granted this job a slot but before this task
            # resumed from ``await future``. Clean up both states so an
            # abandoned admission can never leak an active slot.
            async with self._lock:
                self._pending.pop(pending.job_id, None)
                ticket = self._active.get(pending.job_id)
                if ticket is not None:
                    if self.resource_guard is not None and not self.resource_guard(ticket):
                        raise  # retain uncertain warm ownership even before await resumes
                    if self.release_guard is not None and not self.release_guard():
                        self._admission_blocked = True
                        raise
                self._active.pop(pending.job_id, None)
                self._finish_locked(pending.job_id, JobLifecycle.CANCELLED)
                self._dispatch_locked()
            raise

    async def release(self, ticket: SchedulerTicket, *, state: JobLifecycle | None = None) -> None:
        async with self._lock:
            active = self._active.get(ticket.job_id)
            if active is not None and active != ticket:
                raise ValueError("scheduler ticket identity mismatch")
        await self.release_job(ticket.job_id, state=state)

    async def release_job(self, job_id: int, *, state: JobLifecycle | None = None) -> bool:
        """Release either a queued reservation or an active execution slot."""

        if state is not None and state not in TERMINAL_STATES:
            raise ValueError("release requires terminal state")
        removed = False
        async with self._lock:
            job_id = int(job_id)
            if job_id in self._active and self.resource_guard is not None and not self.resource_guard(self._active[job_id]):
                raise RuntimeError("execution cleanup uncertain; retain RM ownership")
            if job_id in self._active and self.release_guard is not None and not self.release_guard():
                self._admission_blocked = True
                raise RuntimeError("execution cleanup uncertain; retain RM ownership")
            pending = self._pending.get(job_id)
            outcome = state or (JobLifecycle.CANCELLED if pending else JobLifecycle.COMPLETED)
            # Validate before removing ownership; invalid caller transitions must
            # not orphan a reservation or execution slot.
            if job_id in self._jobs:
                self._jobs[job_id].transition(outcome)
            pending = self._pending.pop(job_id, None)
            if pending is not None:
                removed = True
                if not pending.future.done():
                    pending.future.cancel()

            if self._active.pop(int(job_id), None) is not None:
                removed = True

            if removed:
                self._finish_locked(job_id, outcome)
                self._dispatch_locked()
        return removed

    async def active_ticket(self, job_id: int) -> SchedulerTicket | None:
        """Return an active ticket without changing scheduler ownership."""

        async with self._lock:
            return self._active.get(int(job_id))

    async def job_status(self, job_id: int) -> dict[str, object] | None:
        """Return queue/active status for one job without exposing request content."""

        async with self._lock:
            self._purge_cancelled_locked()
            job_id = int(job_id)

            active = self._active.get(job_id)
            if active is not None:
                return {
                    "job": self._jobs[job_id].snapshot(),
                    "job_id": active.job_id,
                    "state": "active",
                    "priority": active.priority,
                    "source": active.source,
                    "queue_position": 0,
                    "wait_ms": round(active.wait_ms, 3),
                }

            pending = self._pending.get(job_id)
            if pending is None:
                return None

            ordered = sorted(
                self._pending.values(),
                key=lambda item: (item.priority, item.sequence),
            )
            position = next(
                (
                    index
                    for index, item in enumerate(ordered, 1)
                    if item.job_id == job_id
                ),
                None,
            )
            return {
                "job": self._jobs[job_id].snapshot(),
                "job_id": pending.job_id,
                "state": "queued",
                "priority": pending.priority,
                "source": pending.source,
                "queue_position": position,
                "wait_ms": round(
                    max(0.0, (monotonic() - pending.queued_at_monotonic) * 1000.0),
                    3,
                ),
            }

    @asynccontextmanager
    async def slot(self, *, priority: int, source: str, metadata: JobMetadata | None = None) -> AsyncIterator[SchedulerTicket]:
        ticket = await self.acquire(priority=priority, source=source, metadata=metadata)
        state = JobLifecycle.COMPLETED
        try:
            await self.mark_running(ticket.job_id)
            yield ticket
        except asyncio.CancelledError:
            state = JobLifecycle.CANCELLED
            raise
        except BaseException:
            state = JobLifecycle.FAILED
            raise
        finally:
            await self.release(ticket, state=state)

    async def snapshot(self) -> dict[str, object]:
        async with self._lock:
            self._purge_cancelled_locked()
            queued = sorted(
                self._pending.values(),
                key=lambda job: (job.priority, job.sequence),
            )
            active = sorted(self._active.values(), key=lambda ticket: ticket.job_id)
            return {
                "admission_blocked": self.admission_blocked,
                "recent_jobs": [job.snapshot() for job in self._history.values()],
                "resources": {r: {
                    "admission_blocked": self.admission_blocked or bool(self.resource_available and not self.resource_available(r)),
                    "active_count": sum(r in t.resource_ids for t in active),
                    "queued_count": sum(r in self._jobs[t.job_id].resource_ids for t in queued),
                } for r in self.resource_ids},
                # Historical public maximum is scheduler-wide capacity.
                "max_concurrency": len(self.resource_ids) if self.resource_ids else self.max_concurrency,
                "effective_capacity": len(self.resource_ids) if self.resource_ids else self.max_concurrency,
                "per_gpu_max_concurrency": self.max_concurrency,
                "max_queue_size": self.max_queue_size,
                "active_count": len(active),
                "queued_count": len(queued),
                "active": [
                    {
                        "job": self._jobs[item.job_id].snapshot(),
                        "job_id": item.job_id,
                        "priority": item.priority,
                        "source": item.source,
                        "wait_ms": round(item.wait_ms, 3),
                    }
                    for item in active
                ],
                "queued": [
                    {
                        "job": self._jobs[item.job_id].snapshot(),
                        "job_id": item.job_id,
                        "priority": item.priority,
                        "source": item.source,
                    }
                    for item in queued
                ],
            }

    def _purge_cancelled_locked(self) -> None:
        cancelled = [
            job_id
            for job_id, pending in self._pending.items()
            if pending.future.cancelled()
        ]
        for job_id in cancelled:
            self._pending.pop(job_id, None)
            self._finish_locked(job_id, JobLifecycle.CANCELLED)

    def _dispatch_locked(self) -> None:
        self._purge_cancelled_locked()
        deferred = []
        occupied = {r for t in self._active.values() for r in t.resource_ids}
        # An older exclusive legacy reservation fences later arrivals, including
        # higher priorities, while existing owners drain. No partial grants.
        barriers = [p.sequence for p in self._pending.values()
                    if len(self._jobs[p.job_id].resource_ids) > 1
                    and (not self.resource_available or all(
                        self.resource_available(r) for r in self._jobs[p.job_id].resource_ids))]
        barrier = min(barriers) if barriers else None
        while not self.admission_blocked and self._heap:
            if not self.resource_ids and len(self._active) >= self.max_concurrency:
                break
            entry = heapq.heappop(self._heap)
            _priority, _sequence, job_id = entry
            pending = self._pending.get(job_id)
            if pending is None:
                continue
            resources = self._jobs[job_id].resource_ids
            if self.resource_ids and (occupied.intersection(resources)
                    or (barrier is not None and pending.sequence > barrier)
                    or (self.resource_available and not all(self.resource_available(r) for r in resources))):
                deferred.append(entry)
                continue
            self._pending.pop(job_id, None)
            if pending is None or pending.future.cancelled():
                continue
            ticket = SchedulerTicket(
                job_id=pending.job_id,
                priority=pending.priority,
                source=pending.source,
                queued_at_monotonic=pending.queued_at_monotonic,
                started_at_monotonic=monotonic(),
                request_id=self._jobs[job_id].request_id,
                platform_job_id=self._jobs[job_id].job_id,
                resource_ids=resources,
                native_model=self._jobs[job_id].native_model,
            )
            self._jobs[job_id] = self._jobs[job_id].transition(JobLifecycle.ADMITTED)
            self._active[job_id] = ticket
            occupied.update(resources)
            if not pending.future.done():
                pending.future.set_result(ticket)

        for entry in deferred:
            heapq.heappush(self._heap, entry)

    async def mark_running(self, job_id: int, *, provider: str | None = None,
                           node: str | None = None) -> None:
        async with self._lock:
            job = self._jobs[job_id]
            if job.state != JobLifecycle.RUNNING:
                job = job.transition(JobLifecycle.RUNNING)
            if (provider is None) != (node is None):
                raise ValueError("provider and node assignment must be supplied together")
            if provider is not None:
                self.registry.validate_assignment(provider, node, job.capability)
                if job.workload and not any(
                    item.provider == provider and item.node == node and item.capability == job.capability
                    for item in job.workload
                ):
                    raise ValueError("execution outside admitted workload")
            self._jobs[job_id] = replace(job, assigned_provider=provider, assigned_node=node)

    def _finish_locked(self, job_id: int, state: JobLifecycle) -> None:
        job = self._jobs.get(job_id)
        if job is None:
            return
        finished = job.transition(state)
        self._jobs.pop(job_id)
        self._history[job_id] = finished
        while len(self._history) > self.history_limit:
            self._history.popitem(last=False)

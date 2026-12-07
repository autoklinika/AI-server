"""Verified shared-GPU residency transitions. Queue ownership outlives failures."""
from __future__ import annotations

import asyncio
import logging
import os
import uuid

from .native import model_states, router_identity, resident_identity, wait_unloaded
from .scheduler import power_failure_active
from pathlib import Path

import httpx
from datetime import datetime, timezone


class ResidencyError(RuntimeError):
    pass


class GPUResidency:
    def __init__(self, native: httpx.AsyncClient,
                 marker: Path, *, timeout: float = 90, poll: float = .25,
                 native_cgroup=None, native_executable=None,
                 keep_warm_model: str | None = None, failure_callback=None, expected_models=None):
        self.failure_callback = failure_callback
        self.expected_models = expected_models
        self.isolation_verified = False
        self.fence_persisted = None
        self.native = native
        self.marker, self.timeout, self.poll = marker, timeout, poll
        self._model_observations = {"llama-cpp": None}
        try:
            marker.stat()
        except FileNotFoundError:
            self.state = "llm"
        except OSError:
            self.state = "blocked"
        else:
            self.state = "blocked"
        self.cleanup_evidence = None
        self.native_cgroup, self.native_executable = native_cgroup, native_executable
        self.native_active = False
        self._marker_token = None
        self._router_identity = None
        self.keep_warm_models = frozenset(keep_warm_model.split(",")) if keep_warm_model else frozenset()
        self.native_resident = None
        self._resident_identity = None

    @staticmethod
    def persist_fence(marker, token):
        """Confirm file and directory durability, including an existing fence."""
        marker.parent.mkdir(parents=True, exist_ok=True)
        try:
            stream = marker.open("x")
        except FileExistsError:
            stream = marker.open("r")
        with stream:
            if stream.writable():
                stream.write(token)
                stream.flush()
            os.fsync(stream.fileno())
        fd = os.open(marker.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def snapshot(self):
        return {"state": self.state, "recovery_required": self.state == "blocked",
                "fence_persisted": self.fence_persisted,
                "cleanup_evidence": self.cleanup_evidence,
                "native_model": self.native_resident,
                "native_inference_active": self.native_active,
                "native_warm": self.state == "llm" and self.native_resident is not None and not self.native_active}

    def evidence_snapshot(self):
        """Diagnostic facts only; never consumed by admission or release.

        Runtime observations describe an earlier response, not current residency
        or a runtime incarnation. No job, device or generation is inferred here.
        """
        return {
            "schema_version": 1,
            "JOB_TERMINAL": {
                "status": "NOT_OBSERVED", "scope": "individual_job",
                "job_id": None, "observed_at": None, "source": None,
                "reason": "global_status_has_no_selected_job",
            },
            "MODEL_UNLOADED": {
                runtime: {
                    "scope": "all_models_reported_by_configured_runtime",
                    "source": source, "runtime_generation": None,
                    "validity": "POINT_IN_TIME_ONLY",
                    **(observation or {
                        "status": "NOT_OBSERVED", "observed_at": None,
                        "models_unloaded": None, "cleanup_pending": None,
                    }),
                }
                for runtime, source in (
                    ("llama-cpp", "llama-cpp:/models"),
                )
                for observation in (self._model_observations[runtime],)
            },
            "GPU_REUSE_SAFE": {
                "status": "NOT_VERIFIED", "scope": "device_and_generation",
                "device_id": None, "generation": None,
                "observed_at": None, "source": None,
                "reason": "complete_trusted_E_safe_not_deployed",
            },
        }

    async def native_health(self, timeout: float) -> str:
        """Read-only readiness; validate inventory without changing ownership."""
        try:
            response = await self.native.get("/models", timeout=timeout)
            if not response.is_success:
                return f"http_{response.status_code}"
            model_states(response.json(), self.expected_models)
        except httpx.RequestError:
            return "unavailable"
        except (ValueError, KeyError, TypeError):
            return "invalid_inventory"
        return "ok"

    def _observe_models(self, runtime, payload, observation):
        # Allowlist scalar facts only: no names, URLs, tokens or raw payloads.
        observation["observed_at"] = datetime.now(timezone.utc).isoformat()
        if not isinstance(payload, dict):
            return
        if runtime != "llama-cpp":
            return
        try:
            unloaded = all(value == "unloaded" for value in model_states(payload, self.expected_models).values())
        except (KeyError, TypeError, ValueError):
            return
        observation.update(status="OBSERVED", models_unloaded=unloaded)

    def _dirty(self):
        # Never overwrite an earlier fence (including the exact P06 marker).
        if self._marker_token is not None:
            if self.marker.read_text() != self._marker_token:
                raise ResidencyError("residency marker changed")
            self.persist_fence(self.marker, self._marker_token)
            return
        self.marker.parent.mkdir(parents=True, exist_ok=True)
        scope = "LOCAL-VERIFIED " if self.isolation_verified else ""
        token = scope + "GPU ownership uncertain; DIRECT-V2 " + uuid.uuid4().hex + "\n"
        with self.marker.open("x") as stream:
            stream.write(token)
            stream.flush()
            os.fsync(stream.fileno())
        self._sync_marker_directory()
        self._marker_token = token

    def _sync_marker_directory(self):
        fd = os.open(self.marker.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def _clean(self):
        if self._marker_token is None or self.marker.read_text() != self._marker_token:
            raise ResidencyError("residency recovery requires supervisor")
        self.marker.unlink()
        self._sync_marker_directory()
        self._marker_token = None

    def release_safe(self):
        if self.state == "blocked" or self.native_active:
            return False
        if self.native_resident is not None:
            # A warm resident is known ownership, not a free GPU. The same
            # crash fence must persist until verified physical unload.
            try:
                if self._marker_token is None or self.marker.read_text() != self._marker_token:
                    raise ResidencyError("warm ownership fence changed")
            except (OSError, ResidencyError) as exc:
                self.cleanup_failed("warm_release_guard", exc)
                return False
        return True

    def cleanup_failed(self, phase, exc):
        """Synchronous failure fence; never preserve an older success as proof."""
        self.state = "blocked"
        self.cleanup_evidence = {"status": "UNVERIFIED", "phase": phase,
                                 "error_type": type(exc).__name__}
        try:
            self._dirty()
            self.fence_persisted = True
        except (OSError, ResidencyError):
            self.fence_persisted = False
        if self.failure_callback is not None:
            self.failure_callback(self, exc)

    async def native_idle(self):
        self.isolation_verified = False
        states = await self._native_states()
        if not all(value == "unloaded" for value in states.values()):
            raise ResidencyError("native residency outside RM execution")
        identity = router_identity(self.native_cgroup, self.native_executable)
        self.isolation_verified = self.expected_models is not None
        return identity

    async def _native_states(self):
        try:
            return model_states(await self._json(self.native, "/models"), self.expected_models)
        except (ValueError, KeyError, TypeError) as exc:
            if self.expected_models is None:
                raise
            raise ResidencyError("native inventory requires recovery") from exc

    async def _verify_resident(self):
        if self._marker_token is None or self.marker.read_text() != self._marker_token:
            raise ResidencyError("resident ownership fence changed")
        states = await self._native_states()
        if self.native_resident is None or states.get(self.native_resident) != "loaded" or any(
                n != self.native_resident and v != "unloaded" for n, v in states.items()):
            raise ResidencyError("unexpected resident model")
        identity = resident_identity(self.native_cgroup, self.native_executable, self._router_identity)
        if identity != self._resident_identity:
            raise ResidencyError("resident child generation changed")

    async def _slot_idle(self):
        # Native monitoring only, never a second task or slot manager.
        # Missing/unsupported slot evidence falls back to verified native unload.
        await self._verify_resident()
        deadline = asyncio.get_running_loop().time() + min(3.0, self.timeout / 2)
        while True:
            try:
                response = await self.native.get("/slots", params={"model": self.native_resident},
                                                 timeout=min(2.0, self.timeout / 2))
                response.raise_for_status()
                slots = response.json()
            except (httpx.HTTPError, ValueError):
                return False
            if (not isinstance(slots, list) or len(slots) != 1
                    or not isinstance(slots[0], dict) or type(slots[0].get("is_processing")) is not bool):
                return False
            if slots[0]["is_processing"] is False:
                await self._verify_resident()
                return True
            if asyncio.get_running_loop().time() >= deadline:
                return False
            await asyncio.sleep(self.poll)

    async def finish_native(self, *, successful=False):
        """End inference, not residency, only with native idle/identity proof."""
        if (successful and self.native_active
                and self.native_resident in self.keep_warm_models and not power_failure_active()):
            try:
                if await self._slot_idle():
                    self.native_active = False
                    self.cleanup_evidence = {"native_models_unloaded": False,
                        "native_children_exited": False, "native_slot_idle": True,
                        "native_model_resident": self.native_resident}
                    return
            except BaseException as exc:
                self.cleanup_failed("native_warm_verify", exc)
                raise
        await self.unload_native()

    async def load_native(self, model):
        if self.state != "llm" or self.native_active:
            raise ResidencyError("native load requires exclusive LLM admission")
        self.cleanup_evidence = None
        try:
            if self.native_resident is not None:
                await self._verify_resident()
                if self.native_resident == model and not power_failure_active():
                    if await self._slot_idle():
                        self.native_active = True
                        self.cleanup_evidence = None
                        return
                await self.unload_native()
            self._router_identity = await self.native_idle()
            self._dirty()
            self.native_active = True
            response = await self.native.post("/models/load", json={"model": model})
            response.raise_for_status()
            async with asyncio.timeout(self.timeout):
                while True:
                    states = await self._native_states()
                    if model not in states or any(name != model and state != "unloaded" for name, state in states.items()):
                        raise ResidencyError("unexpected native residency")
                    if states[model] == "loaded":
                        self.native_resident = model
                        if model in self.keep_warm_models:
                            self._resident_identity = resident_identity(
                                self.native_cgroup, self.native_executable, self._router_identity)
                        return
                    if states[model] != "loading":
                        raise ResidencyError("native model did not load")
                    await asyncio.sleep(self.poll)
        except BaseException as exc:
            self.cleanup_failed("native_transition", exc)
            raise

    async def unload_native(self):
        if not self.native_active and self.native_resident is None:
            return
        self.cleanup_evidence = None
        try:
            if not self.native_active:
                await self._verify_resident()
            states = await self._native_states()
            for name, state in states.items():
                if state in {"loaded", "loading"}:
                    response = await self.native.post("/models/unload", json={"model": name})
                    response.raise_for_status()
            await wait_unloaded(self.native, self.native_cgroup, self.native_executable,
                                self._router_identity, self.timeout, self.poll, self.expected_models)
            self._clean()
            self.native_active = False
            self.native_resident = None
            self._resident_identity = None
            self.state = "llm"
            self.cleanup_evidence = {"native_models_unloaded": True, "native_children_exited": True}
        except BaseException as exc:
            self.cleanup_failed("native_transition", exc)
            raise

    async def _json(self, client, path):
        runtime = "llama-cpp" if client is self.native and path == "/models" else None
        if runtime is not None:
            # Invalidate before awaiting: failures/cancellation cannot retain a
            # previous positive observation. Concurrent older reads cannot win.
            observation = {"status": "UNKNOWN", "observed_at": None,
                           "models_unloaded": None, "cleanup_pending": None}
            self._model_observations[runtime] = observation
        response = await client.get(path)
        response.raise_for_status()
        payload = response.json()
        if runtime is not None and self._model_observations[runtime] is observation:
            self._observe_models(runtime, payload, observation)
        return payload

    async def enter_vision(self):
        """Transfer the existing exclusive lease to the independently verified RADIO executor."""
        if self.state != "llm":
            raise ResidencyError("GPU residency requires recovery")
        try:
            if self.native_active:
                raise ResidencyError("native inference still active")
            await self.unload_native()
            self.isolation_verified = False  # Vision still has a global ownership domain.
            self._dirty()
            self.state = "draining_native"
            async with asyncio.timeout(self.timeout):
                self._router_identity = await self.native_idle()
            self.isolation_verified = False
            self.state = "vision"
        except BaseException as exc:
            self.cleanup_failed("native_transition", exc)
            raise

    async def leave_vision(self):
        """Called only after VisionLifecycleAdapter validates the trusted cleanup."""
        if self.state != "vision":
            raise ResidencyError("GPU residency requires recovery")
        try:
            self.state = "releasing_vision"
            async with asyncio.timeout(self.timeout):
                if await self.native_idle() != self._router_identity:
                    raise ResidencyError("native router changed during Vision ownership")
            self._clean()
            self.state = "llm"
        except BaseException as exc:
            self.cleanup_failed("native_transition", exc)
            raise

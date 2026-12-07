"""Existing opt-in RTX OCR UI, using the existing Gateway and RM lease.

Each request loads/uses/unloads the explicit RTX/4096 native preset. Ready means
an admitted reservation after an image probe, not privately held warm residency.
Gateway alone verifies native cleanup; the client never accesses a backend.
"""
from __future__ import annotations

import base64
import json
import os
import secrets
import struct
import subprocess
import threading
import time
import zlib
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from . import ecu_ai
from . import ecu_smart_extract
from .store import Problem

RM_URL = "http://127.0.0.1:11435"
RTX_CHAT = RM_URL + "/clients/magazyn-rtx/v1/chat/completions"
MODEL = "qwen3-vl:8b-instruct"
REQUIRED_FREE_MIB = 8300  # inherited preflight floor; native capacity is a maintenance gate
IDLE_SECONDS = 120
_HTTP_MAX_RESPONSE = 100_000


class Busy(RuntimeError):
    pass


def _json(method: str, url: str, payload: dict | None = None, *, timeout: int = 6,
          headers: dict | None = None) -> dict:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    req = Request(url, data=body, method=method,
                  headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urlopen(req, timeout=timeout) as response:
            data = response.read(_HTTP_MAX_RESPONSE + 1)
            if len(data) > _HTTP_MAX_RESPONSE:
                raise RuntimeError("Oversized response")
            return json.loads(data) if data else {}
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
        raise RuntimeError("Internal AI service unavailable") from exc


def _gpu() -> tuple[int, int]:
    try:
        device = os.environ.get("MAGAZYN_ECU_RTX_DEVICE", "")
        if not device.startswith("GPU-"):
            raise ValueError("Maintenance-verified RTX UUID required")
        check = subprocess.run(
            ["nvidia-smi", "-i", device, "--query-gpu=name,memory.free,memory.total",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, check=True, timeout=5,
        )
        lines = check.stdout.strip().splitlines()
        if len(lines) != 1:
            raise ValueError("Unexpected GPU enumeration")
        name, free, total = [x.strip() for x in lines[0].split(",", 2)]
        if "RTX 5060 Ti" not in name:
            raise ValueError("Unexpected GPU")
        return int(free), int(total)
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        raise Busy("Nie można bezpiecznie sprawdzić pamięci RTX; użyj OCR.") from exc


def _warmup_png() -> str:
    # Valid 96x32 RGB PNG using only stdlib; warms the VLM image encoder.
    def chunk(name: bytes, value: bytes) -> bytes:
        return (struct.pack(">I", len(value)) + name + value +
                struct.pack(">I", zlib.crc32(name + value) & 0xffffffff))
    rows = []
    for y in range(32):
        pixels = bytearray()
        for x in range(96):
            shade = 20 if (8 <= y <= 13 or 20 <= y <= 24) and 8 < x < 86 else 255
            pixels.extend((shade, shade, shade))
        rows.append(b"\x00" + bytes(pixels))
    raw = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", 96, 32, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(b"".join(rows))) +
           chunk(b"IEND", b""))
    return base64.b64encode(raw).decode("ascii")


def _status_resources(rm: dict) -> dict:
    """Validate the public P2 view; an empty legacy view is not multi mode."""
    if not isinstance(rm, dict) or type(rm.get("admission_blocked")) is not bool:
        raise RuntimeError("Malformed RM admission")
    if rm["admission_blocked"]:
        raise Busy("Resource Manager blokuje zadania; aparat użyje OCR telefonu.")
    residency = rm.get("gpu_residency")
    resources = rm.get("resources", {})
    if not isinstance(residency, dict) or not isinstance(resources, dict):
        raise RuntimeError("Malformed RM status")
    rows = residency.get("resources", {})
    if not isinstance(rows, dict) or set(rows) != set(resources):
        raise RuntimeError("Inconsistent RM resources")
    for row in [rm, *resources.values()]:
        if not isinstance(row, dict) or type(row.get("admission_blocked")) is not bool:
            raise RuntimeError("Malformed RM admission")
        for field in ("active_count", "queued_count"):
            if type(row.get(field)) is not int or row[field] < 0:
                raise RuntimeError("Malformed RM counters")
    for row in [residency, *rows.values()]:
        if (not isinstance(row, dict) or not isinstance(row.get("state"), str) or not row["state"]
                or type(row.get("recovery_required")) is not bool):
            raise RuntimeError("Malformed RM residency")
    if not resources:
        # A partial multi snapshot must never be treated as rollback/single.
        if (rm.get("effective_capacity", 1) != 1 or rm.get("max_concurrency", 1) != 1
                or any(item.get("job", {}).get("resource_ids")
                       for field in ("active", "queued") for item in rm.get(field, []))):
            raise RuntimeError("Contradictory legacy RM status")
        if residency.get("state") != "llm" or residency.get("recovery_required") is not False:
            raise Busy("Resource Manager nie jest gotowy; aparat użyje OCR telefonu.")
    return resources


def _reservation_binding(status: dict) -> tuple[int, str, tuple[str, ...]]:
    if not isinstance(status, dict) or status.get("state") != "active":
        raise Busy("Resource Manager ma zajęte zasoby. Aparat użyje OCR.")
    job = status.get("job")
    if (not isinstance(job, dict) or type(status.get("job_id")) is not int
            or status["job_id"] <= 0 or not isinstance(job.get("job_id"), str)
            or not job["job_id"]):
        raise RuntimeError("Invalid RM job")
    ids = job.get("resource_ids", [])
    if (not isinstance(ids, list) or len(ids) > 1
            or any(not isinstance(value, str) or not value for value in ids)):
        raise RuntimeError("Ambiguous RM reservation")
    return status["job_id"], job["job_id"], tuple(ids)


class RtxSession:
    def __init__(self, *, idle_seconds: int = IDLE_SECONDS):
        self._lock = threading.RLock()
        self._idle_seconds = idle_seconds
        self._owner: int | None = None
        self._sid = ""
        self._phase = "off"
        self._progress = 0
        self._message = "AI wyłączone. Aparat korzysta z OCR telefonu."
        self._lease = ""
        self._binding = None
        self._deadline = 0.0
        self._free_mib: int | None = None
        self._shutdown = threading.Event()

    def _update(self, sid: str, phase: str, progress: int, message: str) -> bool:
        with self._lock:
            if self._sid != sid or self._phase in ("closing", "off"):
                return False
            self._phase, self._progress, self._message = phase, progress, message
            return True

    def status(self, user_id: int) -> dict:
        with self._lock:
            if self._owner is not None and self._owner != user_id:
                return {
                    "enabled": True, "phase": "busy", "ready": False,
                    "progress": 0, "session_id": "",
                    "message": "Tryb AI jest używany przez innego pracownika. Aparat: OCR telefonu.",
                    "expires_in": 0,
                }
            return {
                "enabled": True,
                "phase": self._phase,
                "ready": self._phase == "ready" and time.monotonic() < self._deadline,
                "progress": self._progress,
                "session_id": self._sid if self._owner == user_id else "",
                "message": self._message,
                "expires_in": max(0, int(self._deadline - time.monotonic()))
                              if self._phase == "ready" else 0,
                "free_mib": self._free_mib,
            }

    def activate(self, user_id: int) -> dict:
        with self._lock:
            if self._owner is not None and self._owner != user_id:
                raise Problem(409, "RTX jest aktualnie zajęty przez innego użytkownika. Aparat: OCR.")
            if self._phase in ("checking", "reserving", "loading", "warming", "scanning", "closing"):
                return self.status(user_id)
            if self._phase == "ready":
                # Do not overwrite a still-owned RM lease while watchdog retires it.
                return self.status(user_id)
            self._sid = secrets.token_urlsafe(22)
            self._owner = user_id
            self._phase, self._progress = "checking", 5
            self._message = "Sprawdzanie Resource Managera i dostępnej pamięci RTX…"
            self._lease = ""
            self._binding = None
            self._deadline = 0
            self._free_mib = None
            self._shutdown = threading.Event()
            sid = self._sid
        threading.Thread(target=self._prepare, args=(sid,), daemon=True,
                         name="magazyn-ecu-rtx-prepare").start()
        return self.status(user_id)

    def _preflight(self) -> int:
        rm = _json("GET", RM_URL + "/status")
        resources = _status_resources(rm)
        if not resources and (rm["active_count"] or rm["queued_count"]):
            raise Busy("Resource Manager jest zajęty; aparat użyje OCR telefonu.")
        return self._preflight_after_lease()

    def _check_lease(self, lease: str) -> None:
        status = _json("GET", RM_URL + "/resource/leases/" + lease)
        rm = _json("GET", RM_URL + "/status")
        resources = _status_resources(rm)
        binding = _reservation_binding(status)
        if status.get("lease_id") != lease or self._binding != binding:
            raise RuntimeError("RM reservation changed")
        job_id, platform_job_id, ids = binding
        if resources:
            if len(ids) != 1 or ids[0] not in resources:
                raise RuntimeError("Missing RM resource assignment")
            resource = resources[ids[0]]
            residency = rm["gpu_residency"]["resources"][ids[0]]
            if (resource["admission_blocked"] or resource["active_count"] != 1
                    or residency["state"] != "llm" or residency["recovery_required"]):
                raise Busy("Przydzielony zasób nie jest gotowy; aparat użyje OCR.")
            active = rm.get("active")
            if not isinstance(active, list):
                raise RuntimeError("Missing RM active jobs")
            matches = [item for item in active if item.get("job_id") == job_id]
            if (len(matches) != 1 or matches[0].get("job", {}).get("resource_ids") != list(ids)
                    or matches[0]["job"].get("job_id") != platform_job_id):
                raise RuntimeError("Inconsistent RM active assignment")
        elif ids:
            raise RuntimeError("Multi reservation with legacy RM status")

    def _chat(self, lease: str, messages: list[dict], max_tokens: int,
              *, structured: bool = False, timeout: int = 110) -> dict:
        self._check_lease(lease)
        payload = {"model": MODEL, "stream": False, "temperature": 0,
                   "max_tokens": max_tokens, "messages": messages,
                   "priority_class": "background"}
        if structured:
            payload["response_format"] = {"type": "json_object"}
        # Context 4096 and RTX are fixed by this Gateway route. No override or
        # implicit fallback. A 200 response includes verified unload/child exit.
        answer = _json("POST", RTX_CHAT, payload, timeout=timeout, headers={
            "X-AI-Resource-Lease": lease,
            "X-AI-Source": "magazyn-ecu-rtx-on-demand",
        })
        self._check_lease(lease)
        choice = answer["choices"][0]
        if choice.get("finish_reason") != "stop":
            # Native context exhaustion and output cap both report "length".
            # Never present a partial transcript/JSON as a successful AI scan.
            raise RuntimeError("OCR response incomplete")
        return choice["message"]

    def _prepare(self, sid: str) -> None:
        lease = ""
        try:
            free = self._preflight()
            with self._lock:
                if self._sid != sid: return
                self._free_mib = free
            self._update(sid, "reserving", 30, "Rezerwacja zasobów przez Resource Manager…")
            reserved = _json("POST", RM_URL + "/resource/leases", {
                "source": "magazyn-ecu-rtx-on-demand",
                "priority_class": "background",
                "workload": "llm",
                "model": MODEL,
                "profile": "rtx",
            })
            lease = str(reserved.get("lease_id") or "")
            if not lease:
                raise Busy("Nie uzyskano rezerwacji RM. Aparat użyje OCR.")
            if reserved.get("state") != "active":
                raise Busy("Resource Manager ma zajęte zasoby. Aparat użyje OCR.")
            with self._lock:
                if self._sid != sid:
                    _json("DELETE", RM_URL + "/resource/leases/" + lease)
                    return
                self._lease = lease
                self._binding = _reservation_binding(reserved)
            self._check_lease(lease)
            # Re-check AFTER RM admission. VRAM can change while RM is granting.
            free = self._preflight_after_lease()
            with self._lock:
                self._free_mib = free
            threading.Thread(target=self._keepalive, args=(sid, lease), daemon=True,
                             name="magazyn-ecu-rtx-rm-keepalive").start()
            self._update(sid, "loading", 55, "Ładowanie Qwen3-VL 8B do pamięci RTX…")
            self._update(sid, "warming", 85, "Sprawdzanie modelu i enkodera obrazu…")
            warm = self._chat(lease, [{"role": "user", "content": [
                {"type": "text", "text": "Read any visible text, without guessing."},
                {"type": "image_url", "image_url": {
                    "url": "data:image/png;base64," + _warmup_png()}},
            ]}], 32)
            if not isinstance(warm, dict):
                raise RuntimeError("Model image probe failed")
            with self._lock:
                if self._sid != sid: return
                self._phase, self._progress = "ready", 100
                self._message = "AI gotowe na RTX. Zrób zdjęcie etykiety ECU."
                self._deadline = time.monotonic() + self._idle_seconds
        except Busy as exc:
            self._stop(sid, "busy", str(exc))
        except Exception:
            self._stop(sid, "error", "Nie udało się przygotować RTX. Aparat korzysta z OCR.")
        finally:
            if lease:
                with self._lock:
                    owned = self._sid == sid and self._lease == lease
                if not owned:
                    try: _json("DELETE", RM_URL + "/resource/leases/" + lease)
                    except RuntimeError: pass

    def _preflight_after_lease(self) -> int:
        free, _total = _gpu()
        if free < REQUIRED_FREE_MIB:
            raise Busy(f"Za mało wolnej VRAM ({free} MiB). Aparat: OCR.")
        return free

    def _keepalive(self, sid: str, lease: str) -> None:
        fails = 0
        while not self._shutdown.wait(6):
            with self._lock:
                if sid != self._sid or lease != self._lease: return
                phase, deadline = self._phase, self._deadline
                if phase in ("closing", "off", "error", "busy"): return
            if phase == "ready" and time.monotonic() > deadline:
                self._stop(sid, "off", "Sesja AI wygasła; aparat korzysta z OCR.")
                return
            try:
                _json("POST", RM_URL + "/resource/leases/" + lease + "/heartbeat", {})
                fails = 0
            except RuntimeError:
                fails += 1
                if fails >= 2:
                    with self._lock:
                        if self._phase == "scanning":
                            # Gateway retains an uncertain active use; expiration
                            # must never force-release native execution.
                            continue
                    self._stop(sid, "error", "Utracono rezerwację RM. Aparat: OCR.")
                    return

    def scan(self, user_id: int, session_id: str, photo_base64: str,
             local_text: str, barcodes: list[str]) -> dict:
        ecu_ai._image_bytes(photo_base64)
        with self._lock:
            if not (self._owner == user_id and self._sid == session_id and
                    self._phase == "ready" and time.monotonic() < self._deadline
                    and bool(self._lease)):
                raise Problem(409, "AI nie jest gotowe; użyj OCR lub włącz AI ponownie.")
            lease = self._lease
            self._phase = "scanning"
            self._message = "Analizowanie zdjęcia na RTX…"
        try:
            answer = self._chat(lease, [{"role": "user", "content": [
                {"type": "text", "text": ecu_ai._OCR_PROMPT},
                {"type": "image_url", "image_url": {
                    "url": "data:image/jpeg;base64," + photo_base64}},
            ]}], 850)
            transcript = answer.get("content", "")
            if not isinstance(transcript, str) or not transcript.strip():
                raise RuntimeError("No model text")
            # Second pass uses the same Qwen3-VL preset and RM reservation.
            # Gateway unloads after each pass; the lease is held across both.
            # Native overflow/HTTP/length errors propagate to the existing
            # visible Android failure path. Only complete text reaches enrich.
            classified = self._chat(lease, [{
                "role": "user",
                "content": ecu_smart_extract.PROMPT + transcript +
                           "\n\nOCR TELEFONU (pomocniczy):\n" + local_text,
            }], 800, structured=True, timeout=110)
            structured_text = classified.get("content", "")
            self._check_lease(lease)
            result = ecu_smart_extract.enrich(
                transcript, local_text, barcodes, structured_text
            )
            result["gpu"] = "RTX 5060 Ti"
            with self._lock:
                if self._sid != session_id or self._phase != "scanning":
                    raise RuntimeError("AI session changed")
                self._phase = "ready"
                self._deadline = time.monotonic() + self._idle_seconds
                self._message = "AI gotowe na RTX. Możesz skanować kolejną etykietę."
            return result
        except Exception as exc:
            self._stop(session_id, "error",
                       "Błąd analizy na RTX. Aparat korzysta z OCR telefonu.")
            raise Problem(503, "AI jest chwilowo niedostępne; użyj OCR telefonu") from exc

    def deactivate(self, user_id: int, session_id: str) -> dict:
        with self._lock:
            if self._owner != user_id or self._sid != session_id:
                raise Problem(409, "Nieprawidłowa sesja AI.")
            if self._phase in ("checking", "reserving", "loading", "warming", "scanning"):
                raise Problem(409, "Trwa przygotowanie lub analiza. Spróbuj ponownie po zakończeniu.")
        self._stop(session_id, "off", "AI wyłączone. Aparat korzysta z OCR telefonu.")
        return self.status(user_id)

    def _stop(self, sid: str, final_phase: str, message: str) -> None:
        with self._lock:
            if sid != self._sid or self._phase == "closing": return
            self._phase = "closing"
            lease = self._lease
            self._lease = ""
            self._deadline = 0
            self._shutdown.set()
        if lease:
            try: _json("DELETE", RM_URL + "/resource/leases/" + lease)
            except RuntimeError: pass
        with self._lock:
            if sid == self._sid:
                self._phase, self._progress, self._message = final_phase, 0, message
                self._owner = None
                self._sid = ""
                self._free_mib = None

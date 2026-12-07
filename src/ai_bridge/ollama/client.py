from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import math
from typing import Any

import httpx


_SCHEMA_METADATA_KEYS = {
    "$schema",
    "title",
    "description",
    "default",
    "examples",
}

# These constraints are still enforced by the final Pydantic validation. They are
# intentionally omitted from the sampler grammar because large repetitions and
# nested refs can make llama.cpp/Ollama reject otherwise valid schemas.
_SCHEMA_REPETITION_KEYS = {
    "minLength",
    "maxLength",
    "minItems",
    "maxItems",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
}


def compact_schema_for_ollama(schema: dict[str, Any]) -> dict[str, Any]:
    """Return a grammar-friendly structural schema without weakening final validation.

    Pydantic emits $defs/$ref for nested models and may include large repetition
    constraints. Ollama converts the schema to a sampler grammar; on some runner
    versions that combination can exceed grammar complexity limits. We inline local
    refs and keep structural constraints (types, required fields, enums,
    additionalProperties) while leaving length/range enforcement to Pydantic after
    generation.

    JSON Schema metadata keywords such as ``title`` and ``description`` are removed
    only when they are schema keywords. Property names are preserved verbatim even
    when a domain field itself is named ``title`` or ``description``.
    """

    source = deepcopy(schema)
    definitions = source.get("$defs", {})

    def resolve(node: Any, stack: tuple[str, ...] = ()) -> Any:
        if isinstance(node, list):
            return [resolve(item, stack) for item in node]
        if not isinstance(node, dict):
            return node

        if "$ref" in node:
            ref = node["$ref"]
            prefix = "#/$defs/"
            if not isinstance(ref, str) or not ref.startswith(prefix):
                raise ValueError(f"Unsupported JSON Schema reference for Ollama: {ref!r}")
            name = ref[len(prefix) :]
            if name in stack:
                raise ValueError(f"Recursive JSON Schema reference is not supported: {ref}")
            target = definitions.get(name)
            if not isinstance(target, dict):
                raise ValueError(f"JSON Schema reference not found: {ref}")
            merged = deepcopy(target)
            for key, value in node.items():
                if key != "$ref":
                    merged[key] = value
            return resolve(merged, (*stack, name))

        compact: dict[str, Any] = {}
        for key, value in node.items():
            if key == "$defs" or key in _SCHEMA_METADATA_KEYS or key in _SCHEMA_REPETITION_KEYS:
                continue
            if key == "const":
                compact["enum"] = [value]
                continue
            if key == "properties":
                if not isinstance(value, dict):
                    raise ValueError("JSON Schema properties must be an object")
                # Property names are domain data, not schema metadata. Do not run
                # names such as 'title' or 'description' through metadata filtering.
                compact["properties"] = {
                    property_name: resolve(property_schema, stack)
                    for property_name, property_schema in value.items()
                }
                continue
            compact[key] = resolve(value, stack)
        return compact

    resolved = resolve(source)
    if not isinstance(resolved, dict):
        raise ValueError("Root JSON Schema must be an object")
    return resolved


@dataclass(frozen=True)
class OllamaChatResult:
    content: str
    model: str
    prompt_eval_count: int | None
    eval_count: int | None
    total_duration_ns: int | None


@dataclass(frozen=True)
class OllamaEmbeddingResult:
    embeddings: tuple[tuple[float, ...], ...]
    model: str
    prompt_eval_count: int | None
    total_duration_ns: int | None


@dataclass(frozen=True)
class OllamaClient:
    """Historical Python interface; production wire uses native /v1 via RM."""
    base_url: str
    timeout_seconds: float = 300.0
    availability_timeout_seconds: float = 2.0
    request_source: str | None = None
    request_priority: int | None = None

    def __post_init__(self):
        from urllib.parse import urlsplit
        endpoint = urlsplit(self.base_url)
        if (endpoint.scheme != "http" or endpoint.hostname != "127.0.0.1" or endpoint.port != 11435
                or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment):
            raise ValueError("production inference clients must use the existing Gateway on 127.0.0.1:11435")

    def _gateway_headers(self) -> dict[str, str] | None:
        headers: dict[str, str] = {}
        if self.request_source:
            headers["X-AI-Source"] = self.request_source
        if self.request_priority is not None:
            headers["X-AI-Priority"] = str(self.request_priority)
        return headers or None

    def is_available(self) -> bool:
        try:
            response = httpx.get(
                f"{self.base_url.rstrip('/')}/v1/models",
                timeout=self.availability_timeout_seconds,
            )
            return response.is_success
        except httpx.HTTPError:
            return False

    def chat_structured(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        response_schema: dict[str, Any],
        think: bool = False,
        temperature: float = 0.0,
        max_output_tokens: int | None = None,
    ) -> OllamaChatResult:
        if max_output_tokens is not None and max_output_tokens <= 0:
            raise ValueError("max_output_tokens must be positive")
        payload = {
            "model": model, "messages": messages, "stream": False,
            "response_format": {"type": "json_schema", "json_schema": {"name": "response", "schema": response_schema}},
            "chat_template_kwargs": {"enable_thinking": think},
            "temperature": temperature,
            **({"max_tokens": max_output_tokens} if max_output_tokens is not None else {}),
        }
        request_kwargs: dict[str, Any] = {
            "json": payload,
            "timeout": self.timeout_seconds,
        }
        gateway_headers = self._gateway_headers()
        if gateway_headers is not None:
            request_kwargs["headers"] = gateway_headers
        try:
            response = httpx.post(
                f"{self.base_url.rstrip('/')}/v1/chat/completions",
                **request_kwargs,
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"Gateway returned HTTP {exc.response.status_code}"
            ) from exc
        except httpx.HTTPError as exc:
            raise RuntimeError("Gateway unavailable") from exc

        data = response.json()
        message = data["choices"][0]["message"]
        if not isinstance(message, dict):
            raise RuntimeError("Native response does not contain message object")
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("Native response does not contain structured content")

        def optional_int(name: str) -> int | None:
            value = data.get("usage", {}).get({"prompt_eval_count": "prompt_tokens", "eval_count": "completion_tokens"}.get(name, name))
            return value if isinstance(value, int) else None

        return OllamaChatResult(
            content=content,
            model=str(data.get("model", model)),
            prompt_eval_count=optional_int("prompt_eval_count"),
            eval_count=optional_int("eval_count"),
            total_duration_ns=optional_int("total_duration"),
        )


    def embed(
        self,
        *,
        model: str,
        inputs: tuple[str, ...],
        keep_alive: str = "5m",
    ) -> OllamaEmbeddingResult:
        if not model.strip():
            raise ValueError("embedding model is required")
        if not inputs or any(not value.strip() for value in inputs):
            raise ValueError("embedding inputs must be non-empty strings")
        if not keep_alive.strip():
            raise ValueError("keep_alive is required")

        payload = {
            "model": model,
            "input": list(inputs),
            # Preserve the old caller contract until its explicit owner decision.
            "truncate": True,
        }
        request_kwargs: dict[str, Any] = {
            "json": payload,
            "timeout": self.timeout_seconds,
        }
        gateway_headers = self._gateway_headers()
        if gateway_headers is not None:
            request_kwargs["headers"] = gateway_headers

        try:
            response = httpx.post(
                f"{self.base_url.rstrip('/')}/v1/embeddings",
                **request_kwargs,
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"Gateway returned HTTP {exc.response.status_code}"
            ) from exc
        except httpx.HTTPError as exc:
            raise RuntimeError("Gateway unavailable") from exc

        data = response.json()
        raw_vectors = [item["embedding"] for item in sorted(data["data"], key=lambda item: item["index"])]
        if not isinstance(raw_vectors, list) or len(raw_vectors) != len(inputs):
            raise RuntimeError("Native response contains an invalid embedding set")

        vectors: list[tuple[float, ...]] = []
        dimensions: int | None = None
        for raw_vector in raw_vectors:
            if not isinstance(raw_vector, list) or not raw_vector:
                raise RuntimeError("Native response contains an invalid embedding vector")
            vector: list[float] = []
            for value in raw_vector:
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise RuntimeError("Native embedding vector contains a non-numeric value")
                converted = float(value)
                if not math.isfinite(converted):
                    raise RuntimeError("Native embedding vector contains a non-finite value")
                vector.append(converted)
            if dimensions is None:
                dimensions = len(vector)
            elif len(vector) != dimensions:
                raise RuntimeError("Native embedding vectors have inconsistent dimensions")
            vectors.append(tuple(vector))

        def optional_int(name: str) -> int | None:
            value = data.get("usage", {}).get({"prompt_eval_count": "prompt_tokens", "eval_count": "completion_tokens"}.get(name, name))
            return value if isinstance(value, int) and not isinstance(value, bool) else None

        return OllamaEmbeddingResult(
            embeddings=tuple(vectors),
            model=str(data.get("model", model)),
            prompt_eval_count=optional_int("prompt_eval_count"),
            total_duration_ns=optional_int("total_duration"),
        )

"""Native execution within the Platform API's existing admitted RM ticket."""
from typing import Protocol
from dataclasses import replace

import httpx

from ai_bridge.providers.contracts import LLMRequest, LLMResponse, LLMUsage
from ai_bridge.gateway.native_contract import translate


class PlatformProvider(Protocol):
    provider_id: str
    node_id: str

    async def generate(self, request: LLMRequest) -> LLMResponse: ...
    async def ready(self) -> bool: ...


class GatewayLLMAdapter:
    provider_id = "llama-cpp-local"

    def __init__(self, client: httpx.AsyncClient, model: str, node_id: str, health_timeout: float,
                 *, residency, models, clients=None, residencies=None, ticket=None):
        self.client, self.model, self.node_id = client, model, node_id
        self.health_timeout, self.residency, self.models = health_timeout, residency, models
        self.clients, self.residencies, self.ticket = clients, residencies, ticket

    def admission_metadata(self, metadata, model=None):
        cfg = self.models.resolve(model or self.model)
        return replace(metadata, resource_ids=self.models.resource_ids(cfg["native_id"]),
                       native_model=cfg["native_id"])

    def for_ticket(self, ticket, model=None):
        cfg = self.models.resolve(model or self.model)
        resources = self.models.resource_ids(cfg["native_id"])
        if (not set(resources) <= set(ticket.resource_ids)
                or (ticket.native_model is not None and ticket.native_model != cfg["native_id"])):
            raise ValueError("Platform model outside admitted resource")
        resource = resources[0] if resources else "local-primary"
        return GatewayLLMAdapter(self.clients[resource] if self.clients else self.client,
            model or self.model, self.node_id, self.health_timeout,
            residency=self.residencies[resource] if self.residencies else self.residency,
            models=self.models, ticket=ticket)

    async def _generate_model(self, request: LLMRequest, model: str, *, num_ctx=None, num_gpu=None) -> LLMResponse:
        options = {"temperature": request.temperature}
        if num_ctx is not None:
            options["num_ctx"] = num_ctx
        if num_gpu is not None:
            options["num_gpu"] = num_gpu
        if request.max_output_tokens is not None:
            if request.max_output_tokens <= 0:
                raise ValueError("max_output_tokens must be positive")
            options["num_predict"] = request.max_output_tokens
        payload = {"model": model, "messages": request.messages, "stream": False,
                   "think": request.reasoning_enabled, "options": options}
        if request.tools:
            payload["tools"] = request.tools
        if request.response_schema is not None:
            payload["format"] = request.response_schema
        path, payload, _, _ = translate("/api/chat", payload, self.models)
        resources = self.models.resource_ids(payload["model"])
        if resources and (self.ticket is None or not set(resources) <= set(self.ticket.resource_ids)
                or (self.ticket.native_model is not None and self.ticket.native_model != payload["model"])):
            raise ValueError("native execution requires matching Platform ticket")
        # Platform API already owns admission; never reacquire through Gateway HTTP.
        await self.residency.load_native(payload["model"])
        successful = False
        try:
            response = await self.client.post(path, json=payload)
            response.raise_for_status()
            data = response.json()
            choice = data["choices"][0]
            content = choice["message"]["content"]
            if not isinstance(content, str) or choice.get("finish_reason") is None:
                raise ValueError("invalid native provider response")
            usage = data.get("usage", {})
            result = LLMResponse(request_id=request.request_id, content=content,
                               usage=LLMUsage(usage.get("prompt_tokens"), usage.get("completion_tokens")),
                               finish_reason=choice["finish_reason"],
                               tool_calls=tuple(choice["message"].get("tool_calls", ())))
            successful = True
            return result
        finally:
            # Cancellation/failed cleanup leaves the durable fence and active
            # ticket; scheduler.release_guard also covers the API's finally.
            await self.residency.finish_native(successful=successful)

    async def generate(self, request: LLMRequest) -> LLMResponse:
        return await self._generate_model(request, self.model)

    async def generate_for_model(self, request: LLMRequest, model: str, *, num_ctx=None, num_gpu=None) -> LLMResponse:
        return await self._generate_model(request, model, num_ctx=num_ctx, num_gpu=num_gpu)

    async def ready(self) -> bool:
        try:
            self.models.resolve(self.model)
            active_residencies = self.residencies.values() if self.residencies else (self.residency,)
            for residency in active_residencies:
                if residency.state == "blocked" or await residency.native_health(self.health_timeout) != "ok":
                    return False
            return True
        except Exception:
            return False

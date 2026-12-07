"""Small legacy boundary for recorded external chat clients, not an emulator."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

LOGGER = logging.getLogger(__name__)


def image_url(value):
    import base64
    raw = base64.b64decode(value, validate=True)
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    elif raw.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    elif raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        mime = "image/webp"
    else:
        raise ValueError("unsupported legacy image encoding")
    return "data:" + mime + ";base64," + value


def translate(path, payload, models, *, profile=None):
    if not isinstance(payload, dict):
        raise ValueError("request must be an object")
    public = payload.get("model")
    embeddings = path in {"/api/embed", "/api/embeddings", "/v1/embeddings"}
    # Only the recorded OCR context may select the separate LM0 profile.
    options = payload.get("options", {})
    if (profile is None and public == "qwen3-vl:8b-instruct"
            and path == "/api/chat" and isinstance(options, dict)
            and options.get("num_ctx") == 262144):
        profile = "lm0"
    cfg = models.resolve(public, embeddings=embeddings, profile=profile)
    legacy = path.startswith("/api/")
    if not legacy:
        result = dict(payload)
        # Expose only client controls, never native runtime/adapter overrides.
        allowed = {"model", "messages", "input", "stream", "stream_options", "temperature", "top_p", "top_k",
                   "min_p", "repeat_penalty", "presence_penalty", "frequency_penalty", "seed", "stop",
                   "max_tokens", "max_completion_tokens", "response_format", "tools", "tool_choice",
                   "parallel_tool_calls", "reasoning_effort", "reasoning_format", "chat_template_kwargs",
                   "logprobs", "top_logprobs", "user", "dimensions", "encoding_format"}
        if embeddings:
            allowed.add("truncate")  # Gateway decision only; never forwarded to native.
        if set(result) - allowed:
            raise ValueError("unsupported native request control")
    elif path == "/api/chat":
        allowed = {"model", "messages", "stream", "think", "format", "options", "tools", "tool_choice", "keep_alive"}
        if set(payload) - allowed:
            raise ValueError("unsupported legacy chat field")
        keep_alive = payload.get("keep_alive")
        if keep_alive is not None and not (type(keep_alive) in (int, float) and keep_alive == 0):
            raise ValueError("keep_alive is controlled by Resource Manager")
        result = {key: payload[key] for key in ("messages", "tools", "tool_choice") if key in payload}
        result["stream"] = payload.get("stream", True)
        messages = []
        for original in result.get("messages", []):
            msg = dict(original)
            images = msg.pop("images", [])
            if images:
                msg["content"] = [{"type": "text", "text": msg.get("content", "")}] + [
                    {"type": "image_url", "image_url": {"url": image_url(value)}} for value in images]
            # Native tool results require IDs; never invent associations.
            if msg.get("tool_calls"):
                for call in msg["tool_calls"]:
                    if not call.get("id"):
                        raise ValueError("tool history requires native tool call IDs; use /v1/chat/completions")
            messages.append(msg)
        result["messages"] = messages
        names = {"temperature": "temperature", "top_k": "top_k", "top_p": "top_p", "min_p": "min_p",
                 "repeat_penalty": "repeat_penalty", "presence_penalty": "presence_penalty", "seed": "seed",
                 "stop": "stop", "num_predict": "max_tokens"}
        options = payload.get("options", {})
        if not isinstance(options, dict) or set(options) - names.keys() - {"num_ctx", "num_gpu"}:
            raise ValueError("unsupported legacy option")
        for key in ("num_ctx", "num_gpu"):
            if key in options and options[key] != cfg[key]:
                raise ValueError("request conflicts with fixed native preset")
        result.update({names[key]: value for key, value in options.items() if key in names})
        if "think" in payload:
            if type(payload["think"]) is not bool:
                raise ValueError("only boolean think is supported")
            if cfg.get("thinking_control") == "enable_thinking":
                result["chat_template_kwargs"] = {"enable_thinking": payload["think"]}
            elif payload["think"] or cfg.get("thinking_control") != "nonthinking":
                raise ValueError("thinking semantics have not been accepted for this model")
        fmt = payload.get("format")
        if fmt == "json":
            result["response_format"] = {"type": "json_object"}
        elif isinstance(fmt, dict):
            result["response_format"] = {"type": "json_schema", "json_schema": {"name": "response", "schema": fmt}}
        elif fmt is not None:
            raise ValueError("unsupported legacy format")
        path = "/v1/chat/completions"
    elif embeddings:
        if set(payload) - {"model", "input", "prompt", "truncate"}:
            raise ValueError("unsupported legacy embedding field")
        result = {"input": payload.get("input", payload.get("prompt")),
                  "truncate": payload.get("truncate", False)}
        path = "/v1/embeddings"
    else:
        raise ValueError("legacy generate is not in the production contract; use /v1/chat/completions")
    if embeddings:
        truncate = result.get("truncate", False)
        if type(truncate) is not bool:
            raise ValueError("truncate must be boolean")
        if result.pop("stream", False):
            raise ValueError("embedding streaming is unsupported")
        result["truncate"] = truncate
        if result.get("dimensions", 1024) != 1024 or result.get("encoding_format", "float") != "float":
            raise ValueError("BGE requires 1024 float dimensions")
        result.pop("dimensions", None)
    result["model"] = cfg["native_id"]
    return path, result, public, legacy



class EmbeddingInputError(ValueError):
    """Safe client error, raised only after admission and native model load."""


async def prepare_embeddings(client, payload, cfg):
    """Pinned BGE tokenizer only, inside the existing RM execution/cleanup scope.

    Strings within budget remain byte-for-byte unchanged. Oversized strings may
    use a BOS + prefix + EOS token array only after the recorded policy decision.
    Raw token arrays already bypass native special-token insertion; never decode
    and re-tokenize a prefix. No detokenize call is needed.
    """
    result = dict(payload)
    if not result.pop("truncate", False):
        return result
    values = result.get("input")
    single = isinstance(values, str)
    texts = [values] if single else values
    if not isinstance(texts, list) or not texts or not all(isinstance(t, str) and t for t in texts):
        raise EmbeddingInputError("truncate_requires_nonempty_strings")
    if cfg["native_id"] != "DIRECT-BGE" or cfg["num_ctx"] != 8192:
        raise RuntimeError("BGE tokenizer profile mismatch")
    prepared = []
    for index, value in enumerate(texts):
        response = await client.post("/tokenize", json={
            "model": result["model"], "content": value,
            "add_special": True, "parse_special": True,
        })
        response.raise_for_status()
        tokens = response.json().get("tokens")
        if (not isinstance(tokens, list) or len(tokens) < 2
                or any(type(t) is not int or t < 0 for t in tokens)
                or tokens[0] != 0 or tokens[-1] != 2):
            raise RuntimeError("native BGE BOS/EOS token contract mismatch")
        # Counts only: never log input, token IDs, vectors or credentials.
        LOGGER.info("Native BGE input index=%d tokens=%d", index, len(tokens))
        if len(tokens) <= 8192:
            prepared.append(value)
        elif cfg.get("long_input_policy") == "native_prefix_8192_owner_accepted":
            prepared.append(tokens[:8191] + [2])
        else:
            raise EmbeddingInputError("bge_oversized_input_pending_acceptance")
    result["input"] = prepared[0] if single else prepared
    return result


def restore_model(data, public):
    if isinstance(data, dict) and "model" in data:
        data["model"] = public
    return data


def legacy_result(data, public, *, embedding=False, singular=False):
    if embedding:
        vectors = [item["embedding"] for item in sorted(data["data"], key=lambda item: item["index"])]
        return {"embedding": vectors[0]} if singular else {"model": public, "embeddings": vectors,
                "prompt_eval_count": data.get("usage", {}).get("prompt_tokens", 0)}
    choice = data["choices"][0]
    message = dict(choice["message"])
    message["content"] = message.get("content") or ""
    if "reasoning_content" in message:
        message["thinking"] = message.pop("reasoning_content")
    for call in message.get("tool_calls", []):
        args = call["function"].get("arguments", "{}")
        if isinstance(args, str):
            call["function"]["arguments"] = json.loads(args)
    return {"model": public, "created_at": datetime.now(timezone.utc).isoformat(),
            "message": message, "done": True, "done_reason": choice["finish_reason"],
            "prompt_eval_count": data.get("usage", {}).get("prompt_tokens", 0),
            "eval_count": data.get("usage", {}).get("completion_tokens", 0)}


async def stream_response(upstream, public, legacy, *, on_terminal=None):
    """Native SSE stays SSE; external legacy chat receives NDJSON and final usage."""
    calls, finish, usage = {}, None, {}
    async for line in upstream.aiter_lines():
        if not line.startswith("data:"):
            continue
        value = line[5:].strip()
        if value == "[DONE]":
            if legacy:
                if finish is None:
                    raise ValueError("native stream ended without finish_reason")
                message = {"role": "assistant", "content": ""}
                if calls:
                    message["tool_calls"] = list(calls.values())
                    for call in message["tool_calls"]:
                        call["function"]["arguments"] = json.loads(call["function"]["arguments"])
                if on_terminal is not None:
                    on_terminal()
                yield (json.dumps({"model": public, "message": message, "done": True,
                       "done_reason": finish, "prompt_eval_count": usage.get("prompt_tokens", 0),
                       "eval_count": usage.get("completion_tokens", 0)}) + "\n").encode()
            else:
                if finish is not None and on_terminal is not None:
                    on_terminal()
                yield b"data: [DONE]\n\n"
            return
        data = json.loads(value)
        if not legacy:
            for choice in data.get("choices", []):
                finish = choice.get("finish_reason") or finish
            yield ("data: " + json.dumps(restore_model(data, public)) + "\n\n").encode()
            continue
        usage = data.get("usage") or usage
        for choice in data.get("choices", []):
            delta = choice.get("delta", {})
            finish = choice.get("finish_reason") or finish
            for part in delta.get("tool_calls", []):
                call = calls.setdefault(part["index"], {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                call["id"] += part.get("id", "")
                for key in ("name", "arguments"):
                    call["function"][key] += part.get("function", {}).get(key, "")
            msg = {"role": "assistant", "content": delta.get("content") or ""}
            if delta.get("reasoning_content"):
                msg["thinking"] = delta["reasoning_content"]
            if msg["content"] or "thinking" in msg:
                yield (json.dumps({"model": public, "message": msg, "done": False}) + "\n").encode()
    raise ValueError("native stream ended without terminal event")

"""Centralised AgentRouter (DeepSeek) client.

Verified against the live gateway:
  * OpenAI-compatible: POST {base}/chat/completions  (non-streaming, JSON mode OK)
  * Anthropic-compatible: POST {base}/messages        (real token streaming)

AgentRouter's edge rejects requests whose client fingerprint is unknown, so a
known client User-Agent is always sent. That is a gateway requirement, not a
workaround for auth: the bearer key is still the only credential.

No mock fallback exists in this module. If the provider is unreachable the
caller receives an AIError and the API surfaces it to the UI.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Iterable

import httpx

from app.config import Settings, get_settings

try:  # tolerant JSON repair for reasoning-model output
    from json_repair import repair_json as _repair_json
except ImportError:  # pragma: no cover
    _repair_json = None

logger = logging.getLogger("app.ai")


class AIError(RuntimeError):
    def __init__(self, message: str, *, status: int | None = None, retriable: bool = False,
                 detail: Any = None):
        super().__init__(message)
        self.status = status
        self.retriable = retriable
        self.detail = detail

    def to_dict(self) -> dict:
        return {"message": str(self), "status": self.status, "retriable": self.retriable,
                "detail": self.detail}


@dataclass
class AIResult:
    text: str
    model: str
    latency_ms: int
    usage: dict = field(default_factory=dict)
    attempts: int = 1

    def json(self) -> dict:
        return parse_json_loose(self.text)


# ---------------------------------------------------------------------------
# JSON extraction helpers
# ---------------------------------------------------------------------------
_FENCE = re.compile(r"```(?:json|JSON)?\s*(.*?)```", re.S)


def strip_fences(text: str) -> str:
    m = _FENCE.search(text or "")
    if m:
        return m.group(1).strip()
    return (text or "").strip()


def parse_json_loose(text: str) -> dict:
    """Parse model output into a dict, tolerating fences, prose and trailing commas."""
    raw = strip_fences(text)
    candidates = [raw]
    start, end = raw.find("{"), raw.rfind("}")
    if start != -1 and end > start:
        candidates.append(raw[start:end + 1])
    start, end = raw.find("["), raw.rfind("]")
    if start != -1 and end > start:
        candidates.append(raw[start:end + 1])
    for cand in candidates:
        for attempt in (cand, re.sub(r",\s*([}\]])", r"\1", cand)):
            try:
                val = json.loads(attempt)
                if isinstance(val, list):
                    return {"items": val}
                if isinstance(val, dict):
                    return val
            except json.JSONDecodeError:
                continue
    if _repair_json is not None:
        for cand in candidates:
            try:
                val = _repair_json(cand, return_objects=True, skip_json_loads=True)
                if isinstance(val, list):
                    return {"items": val}
                if isinstance(val, dict) and val:
                    return val
            except Exception:  # noqa: BLE001
                continue
    logger.error("non-JSON model output: %s", raw[:600])
    raise AIError("Model returned non-JSON output", detail={"preview": raw[:400]})


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------
class AIClient:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self._sem = asyncio.Semaphore(self.settings.agentrouter_max_concurrency)
        self._client: httpx.AsyncClient | None = None
        self._key_index = 0

    # -- lifecycle ---------------------------------------------------------
    def _current_key(self) -> str:
        keys = self.settings.api_keys
        if not keys:
            return ""
        return keys[self._key_index % len(keys)]

    def _rotate_key(self) -> bool:
        keys = self.settings.api_keys
        if len(keys) < 2:
            return False
        self._key_index = (self._key_index + 1) % len(keys)
        logger.warning("rotating AgentRouter key to slot %d/%d", self._key_index + 1, len(keys))
        return True

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._current_key()}",
            "Content-Type": "application/json",
            "User-Agent": self.settings.agentrouter_user_agent,
            "Accept": "application/json",
        }

    async def _http(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.settings.agentrouter_base_url.rstrip("/"),
                timeout=httpx.Timeout(self.settings.agentrouter_timeout_s, connect=20.0),
            )
        return self._client

    async def aclose(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    # -- health ------------------------------------------------------------
    async def health(self) -> dict:
        if not self.settings.api_keys:
            return {"configured": False, "connected": False, "model": self.settings.agentrouter_model,
                    "error": "AGENTROUTER_API_KEY is not set on the backend."}
        started = time.perf_counter()
        try:
            res = await self.complete(
                [{"role": "user", "content": 'Reply with exactly this JSON and nothing else: {"status":"ok"}'}],
                json_mode=True, max_tokens=128, temperature=0.0, purpose="health",
            )
            payload = res.json()
            return {
                "configured": True, "connected": True,
                "model": res.model, "latency_ms": res.latency_ms,
                "base_url": self.settings.agentrouter_base_url,
                "reply": payload.get("status", "ok"),
                "keys_configured": len(self.settings.api_keys),
                "usage": res.usage,
            }
        except AIError as exc:
            logger.warning("AI health check failed: %s", exc)
            return {"configured": True, "connected": False, "model": self.settings.agentrouter_model,
                    "latency_ms": int((time.perf_counter() - started) * 1000),
                    "base_url": self.settings.agentrouter_base_url, "error": str(exc),
                    "status": exc.status}

    # -- core request ------------------------------------------------------
    async def _post_with_retries(self, path: str, payload: dict, purpose: str) -> httpx.Response:
        client = await self._http()
        last: Exception | None = None
        attempts = max(1, self.settings.agentrouter_max_retries)
        for attempt in range(1, attempts + 1):
            started = time.perf_counter()
            try:
                resp = await client.post(path, json=payload, headers=self._headers())
                elapsed = int((time.perf_counter() - started) * 1000)
                if resp.status_code < 400:
                    logger.info("ai call ok purpose=%s attempt=%d status=%d ms=%d model=%s",
                                purpose, attempt, resp.status_code, elapsed, payload.get("model"))
                    return resp
                body = resp.text[:800]
                retriable = resp.status_code in (408, 409, 425, 429, 500, 502, 503, 504, 529)
                logger.warning("ai call failed purpose=%s attempt=%d status=%d body=%s",
                               purpose, attempt, resp.status_code, body[:300])
                if resp.status_code in (401, 402, 403, 429) and self._rotate_key():
                    # Another key may have quota/access; retry without consuming the budget.
                    last = AIError("key rotated", status=resp.status_code)
                    await asyncio.sleep(min(2.0, self.settings.agentrouter_retry_base_delay))
                    continue
                if not retriable or attempt == attempts:
                    raise AIError(
                        _humanise_status(resp.status_code, body),
                        status=resp.status_code, retriable=retriable, detail=body,
                    )
                last = AIError("retriable", status=resp.status_code)
                delay = _retry_delay(resp.headers.get("retry-after"), self.settings.agentrouter_retry_base_delay, attempt)
                await asyncio.sleep(delay)
            except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError) as exc:
                last = exc
                logger.warning("ai transport error purpose=%s attempt=%d: %r", purpose, attempt, exc)
                if attempt == attempts:
                    raise AIError(f"Could not reach AgentRouter: {exc.__class__.__name__}",
                                  retriable=True, detail=repr(exc)[:300]) from exc
                await asyncio.sleep(self.settings.agentrouter_retry_base_delay * (2 ** (attempt - 1)))
        raise AIError(f"AgentRouter request failed: {last}")

    async def complete(
        self,
        messages: Iterable[dict],
        *,
        system: str | None = None,
        json_mode: bool = False,
        max_tokens: int = 4096,
        temperature: float = 0.2,
        purpose: str = "completion",
    ) -> AIResult:
        """Non-streaming chat completion. Raises AIError on failure."""
        if not self.settings.api_keys:
            raise AIError("AgentRouter API key is not configured.", status=401)
        msgs = ([{"role": "system", "content": system}] if system else []) + list(messages)
        payload: dict[str, Any] = {
            "model": self.settings.agentrouter_model,
            "messages": msgs,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        if self.settings.agentrouter_reasoning_effort:
            payload["reasoning_effort"] = self.settings.agentrouter_reasoning_effort
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        async with self._sem:
            started = time.perf_counter()
            r = await self._post_with_retries("/chat/completions", payload, purpose)
            data = r.json()
        try:
            choice = data["choices"][0]
            text = choice["message"].get("content") or ""
        except (KeyError, IndexError) as exc:
            raise AIError("Unexpected response shape from AgentRouter", detail=str(data)[:400]) from exc
        if not text.strip():
            # The reasoning model occasionally burns the whole budget on hidden
            # reasoning and returns empty content. Retry once with reduced
            # reasoning effort and a larger budget before surfacing the failure.
            finish = choice.get("finish_reason")
            usage = data.get("usage") or {}
            logger.warning("empty completion purpose=%s finish=%s usage=%s — retrying",
                           purpose, finish, usage)
            retry_payload = {**payload, "max_tokens": min(16000, int(payload["max_tokens"] * 1.6)),
                             "reasoning_effort": "low"}
            r2 = await self._post_with_retries("/chat/completions", retry_payload, purpose + "-empty-retry")
            data = r2.json()
            choice = data["choices"][0]
            text = choice["message"].get("content") or ""
            if not text.strip():
                raise AIError("AgentRouter returned an empty completion",
                              detail={"finish_reason": choice.get("finish_reason"),
                                      "usage": data.get("usage"),
                                      "reasoning_chars": len(choice["message"].get("reasoning_content") or "")})
        return AIResult(text=text, model=data.get("model", payload["model"]),
                        latency_ms=int((time.perf_counter() - started) * 1000),
                        usage=data.get("usage", {}) or {})

    async def complete_json(
        self,
        messages: Iterable[dict],
        *,
        system: str | None = None,
        schema_hint: str = "",
        max_tokens: int = 4096,
        temperature: float = 0.1,
        purpose: str = "structured",
    ) -> dict:
        """JSON-mode completion with one automatic repair pass on malformed output."""
        base = list(messages)
        if schema_hint:
            base = base + [{"role": "user", "content": f"Return ONLY valid JSON matching this shape:\n{schema_hint}"}]
        res = await self.complete(base, system=system, json_mode=True, max_tokens=max_tokens,
                                  temperature=temperature, purpose=purpose)
        try:
            return res.json()
        except AIError as exc:
            logger.warning("json parse failed purpose=%s, requesting repair", purpose)
            repair = await self.complete(
                [
                    {"role": "user", "content": "The following model output was supposed to be JSON but failed to parse. "
                                               "Repair it into valid minified JSON. Output JSON only, no prose.\n\n"
                                               f"{res.text[:12000]}"},
                ],
                json_mode=True, max_tokens=max_tokens, temperature=0.0, purpose=f"{purpose}-repair",
            )
            try:
                return repair.json()
            except AIError:
                raise exc

    # -- streaming (Anthropic-compatible protocol, verified working) --------
    async def stream(
        self,
        messages: Iterable[dict],
        *,
        system: str | None = None,
        max_tokens: int = 4096,
        temperature: float = 0.2,
        purpose: str = "stream",
    ) -> AsyncIterator[str]:
        if not self.settings.api_keys:
            raise AIError("AgentRouter API key is not configured.", status=401)
        payload: dict[str, Any] = {
            "model": self.settings.agentrouter_model,
            "messages": list(messages),
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True,
        }
        if system:
            payload["system"] = system
        attempts = max(1, len(self.settings.api_keys))
        last_error: AIError | None = None
        for _ in range(attempts):
            try:
                async for chunk in self._stream_once(payload):
                    yield chunk
                return
            except AIError as exc:
                last_error = exc
                if exc.status in (401, 402, 403, 429) and self._rotate_key():
                    continue
                raise
        if last_error:
            raise last_error

    async def _stream_once(self, payload: dict) -> AsyncIterator[str]:
        client = await self._http()
        headers = {**self._headers(), "anthropic-version": "2023-06-01",
                   "Accept": "text/event-stream"}
        async with self._sem:
            try:
                async with client.stream("POST", "/messages", json=payload, headers=headers) as resp:
                    if resp.status_code >= 400:
                        body = (await resp.aread()).decode(errors="replace")[:600]
                        raise AIError(_humanise_status(resp.status_code, body),
                                      status=resp.status_code, detail=body)
                    async for line in resp.aiter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        chunk = line[5:].strip()
                        if not chunk or chunk == "[DONE]":
                            continue
                        try:
                            evt = json.loads(chunk)
                        except json.JSONDecodeError:
                            continue
                        if evt.get("type") == "content_block_delta":
                            delta = evt.get("delta") or {}
                            if delta.get("type") == "text_delta" and delta.get("text"):
                                yield delta["text"]
                        elif evt.get("type") == "message_stop":
                            break
            except httpx.HTTPError as exc:
                raise AIError(f"Streaming failed: {exc.__class__.__name__}", retriable=True) from exc


def _retry_delay(retry_after: str | None, base: float, attempt: int) -> float:
    if retry_after:
        try:
            return min(30.0, float(retry_after))
        except ValueError:
            pass
    return min(30.0, base * (2 ** (attempt - 1)))


def _humanise_status(status: int, body: str) -> str:
    mapping = {
        401: "AgentRouter rejected the credentials (401). Check AGENTROUTER_API_KEY.",
        402: "AgentRouter reports insufficient credits (402).",
        403: "AgentRouter denied access (403).",
        404: "AgentRouter endpoint or model not found (404).",
        429: "AgentRouter rate limit hit (429). Retry shortly.",
        500: "AgentRouter internal error (500).",
        502: "AgentRouter bad gateway (502).",
        503: "AgentRouter unavailable (503).",
    }
    msg = mapping.get(status, f"AgentRouter error {status}.")
    if "unauthorized client" in body:
        msg += " The gateway rejected the client fingerprint; check AGENTROUTER_USER_AGENT."
    return msg


_client_singleton: AIClient | None = None


def get_ai_client() -> AIClient:
    global _client_singleton
    if _client_singleton is None:
        _client_singleton = AIClient()
    return _client_singleton

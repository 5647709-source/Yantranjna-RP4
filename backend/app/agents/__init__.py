"""Agent pipeline helpers: multi-provider invocation, 429 retries, and Ollama fallback."""

from __future__ import annotations

import logging
import re
import time
from typing import TypeVar

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel

from app.config import settings
from app.llm_factory import (
    get_ollama_structured_llm,
    get_structured_agent_llm,
    resolve_agent_route,
)

logger = logging.getLogger("verity.agents")

T = TypeVar("T", bound=BaseModel)

MAX_RATE_LIMIT_RETRIES = 2
_sleep = time.sleep


class AgentError(Exception):
    """Raised when an agent cannot produce a trustworthy result. Never replaced with fake data."""

    def __init__(self, agent: str, message: str, unavailable: bool = False) -> None:
        super().__init__(f"{agent}: {message}")
        self.agent = agent
        self.message = message
        self.unavailable = unavailable


def _extract_status_code(exc: BaseException) -> int | None:
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        return status
    code = getattr(exc, "code", None)
    if isinstance(code, int):
        return code
    response = getattr(exc, "response", None)
    if response is not None:
        resp_status = getattr(response, "status_code", None)
        if isinstance(resp_status, int):
            return resp_status
    return None


def _is_auth_error(exc: BaseException) -> bool:
    code = _extract_status_code(exc)
    if code in (401, 403):
        return True
    name = exc.__class__.__name__
    return any(
        marker in name
        for marker in ("AuthenticationError", "PermissionDenied", "Unauthenticated")
    )


def _is_rate_limit(exc: BaseException) -> bool:
    if _extract_status_code(exc) == 429:
        return True
    name = exc.__class__.__name__
    if "RateLimit" in name or "ResourceExhausted" in name:
        return True
    msg = str(exc).lower()
    return "429" in msg or "rate limit" in msg or "too many requests" in msg


def _is_fallback_eligible(exc: BaseException) -> bool:
    if _is_auth_error(exc):
        return False
    code = _extract_status_code(exc)
    if code is not None and 500 <= code <= 599:
        return True
    name = exc.__class__.__name__
    if any(
        marker in name
        for marker in (
            "Connect",
            "Connection",
            "Timeout",
            "ServiceUnavailable",
            "InternalServerError",
            "APIConnectionError",
            "APITimeoutError",
        )
    ):
        return True
    msg = str(exc).lower()
    return any(
        marker in msg
        for marker in ("connection refused", "unreachable", "getaddrinfo", "timed out")
    )


def _retry_delay(exc: BaseException, attempt: int) -> float:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None) if response is not None else None
    if headers:
        raw = headers.get("Retry-After") or headers.get("retry-after")
        if raw is not None:
            try:
                value = float(str(raw).strip())
                return max(0.5, min(20.0, value))
            except ValueError:
                pass
    return float(2**attempt)


def _raise_ollama_error(agent: str, exc: BaseException) -> None:
    name = exc.__class__.__name__
    msg = str(exc).lower()
    if any(m in name for m in ("Connect", "Connection", "Timeout")) or "refused" in msg:
        raise AgentError(
            agent,
            f"Ollama is unreachable at {settings.ollama_base_url}. "
            f"Start it with `ollama serve` and pull `{settings.ollama_model}`.",
            unavailable=True,
        ) from exc
    if "not found" in msg:
        raise AgentError(
            agent,
            f"Ollama model `{settings.ollama_model}` is not available. "
            f"Run `ollama pull {settings.ollama_model}`.",
            unavailable=True,
        ) from exc
    raise AgentError(agent, f"ollama returned an invalid structured response ({name}).") from exc


def invoke_structured(
    agent_name: str,
    prompt: ChatPromptTemplate,
    schema: type[T],
    variables: dict,
) -> T:
    route = resolve_agent_route(agent_name, warn=False)
    structured_llm = get_structured_agent_llm(agent_name, schema)
    chain = prompt | structured_llm

    last_exc: BaseException | None = None
    for attempt in range(MAX_RATE_LIMIT_RETRIES + 1):
        try:
            result = chain.invoke(variables)
            if result is None:
                raise AgentError(agent_name, f"{route.provider} returned an empty structured response.")
            return result
        except AgentError:
            raise
        except Exception as exc:
            last_exc = exc
            if route.provider != "ollama" and _is_rate_limit(exc) and attempt < MAX_RATE_LIMIT_RETRIES:
                delay = _retry_delay(exc, attempt)
                logger.warning(
                    "%s (%s/%s): HTTP 429 rate limit hit; retrying in %.1fs (attempt %d/%d).",
                    agent_name,
                    route.provider,
                    route.model,
                    delay,
                    attempt + 1,
                    MAX_RATE_LIMIT_RETRIES,
                )
                _sleep(delay)
                continue
            break

    assert last_exc is not None
    if route.provider == "ollama":
        _raise_ollama_error(agent_name, last_exc)

    if _is_auth_error(last_exc):
        code = _extract_status_code(last_exc)
        raise AgentError(
            agent_name,
            f"{route.provider} authentication failed (HTTP {code or 'auth'}). "
            "Check your API key in backend/.env.",
            unavailable=False,
        ) from last_exc

    if _is_fallback_eligible(last_exc) and settings.llm_fallback_on_error:
        logger.warning(
            "%s (%s/%s) failed with %s; falling back to local Ollama model '%s'.",
            agent_name,
            route.provider,
            route.model,
            last_exc.__class__.__name__,
            settings.ollama_model,
        )
        try:
            fallback_chain = prompt | get_ollama_structured_llm(schema)
            result = fallback_chain.invoke(variables)
        except Exception as fb_exc:
            raise AgentError(
                agent_name,
                f"{route.provider} failed ({last_exc.__class__.__name__}) and local Ollama "
                f"fallback also failed ({fb_exc.__class__.__name__}).",
                unavailable=True,
            ) from fb_exc
        if result is None:
            raise AgentError(agent_name, "local Ollama fallback returned an empty structured response.")
        return result

    if _is_rate_limit(last_exc):
        raise AgentError(
            agent_name,
            f"{route.provider} rate limit exceeded after {MAX_RATE_LIMIT_RETRIES} retries.",
            unavailable=True,
        ) from last_exc

    raise AgentError(
        agent_name,
        f"{route.provider} returned an invalid structured response ({last_exc.__class__.__name__}).",
        unavailable=False,
    ) from last_exc


_WS = re.compile(r"\s+")


def clean_list(items: list[str], limit: int) -> list[str]:
    """Strip, drop empties, and dedupe case-insensitively while preserving order."""
    seen: set[str] = set()
    out: list[str] = []
    for item in items or []:
        value = _WS.sub(" ", str(item)).strip(" .,-")
        if value and value.lower() not in seen:
            seen.add(value.lower())
            out.append(value)
        if len(out) >= limit:
            break
    return out

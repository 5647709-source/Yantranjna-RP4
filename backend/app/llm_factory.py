"""Central multi-provider LLM router with automatic local Ollama fallback.

Routing table (when LLM_MODE=cloud and the provider API key is configured):
  - agent1 (resume_agent):      Groq (openai/gpt-oss-20b), strict json_schema, low reasoning
  - agent2 (certificate_agent): Groq (qwen/qwen3.8-27b), json_schema, reasoning hidden/none
  - agent3 (github_agent):      NVIDIA NIM via ChatOpenAI (nvidia/nemotron-3.5-lightning-30b-a3b)
  - agent4 (assessment_agent):  NVIDIA NIM via ChatOpenAI (nvidia/nemotron-3.5-super-vl-120b-a12b), thinking off
  - agent5 (scoring_agent):     Groq (openai/gpt-oss-120b), strict json_schema, low reasoning

Sentinel (security/sentinel.py) stays 100% deterministic Python and never calls this module.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from langchain_groq import ChatGroq
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from app.config import Settings, settings

logger = logging.getLogger("verity.llm")

NVIDIA_NIM_BASE_URL = "https://integrate.api.nvidia.com/v1"
DEFAULT_TIMEOUT_SECONDS = 60

_AGENT_ORDER = ("agent1", "agent2", "agent3", "agent4", "agent5")

_AGENT_ALIASES: dict[str, str] = {
    "agent1": "agent1",
    "resume_agent": "agent1",
    "resume agent": "agent1",
    "agent2": "agent2",
    "certificate_agent": "agent2",
    "certificate agent": "agent2",
    "agent3": "agent3",
    "github_agent": "agent3",
    "github agent": "agent3",
    "agent4": "agent4",
    "assessment_agent": "agent4",
    "assessment agent": "agent4",
    "agent5": "agent5",
    "scoring_agent": "agent5",
    "scoring agent": "agent5",
}

_AGENT_SPECS: dict[str, dict[str, Any]] = {
    "agent1": {
        "name": "resume_agent",
        "provider": "groq",
        "model_attr": "agent1_model",
        "key_attr": "groq_api_key",
        "key_env": "GROQ_API_KEY",
        "structured_kwargs": {"method": "json_schema", "strict": True},
    },
    "agent2": {
        "name": "certificate_agent",
        "provider": "groq",
        "model_attr": "agent2_model",
        "key_attr": "groq_api_key",
        "key_env": "GROQ_API_KEY",
        "structured_kwargs": {"method": "json_schema"},
    },
    "agent3": {
        "name": "github_agent",
        "provider": "nvidia_nim",
        "model_attr": "agent3_model",
        "key_attr": "nvidia_api_key",
        "key_env": "NVIDIA_API_KEY",
        "structured_kwargs": {"method": "function_calling"},
    },
    "agent4": {
        "name": "assessment_agent",
        "provider": "nvidia_nim",
        "model_attr": "agent4_model",
        "key_attr": "nvidia_api_key",
        "key_env": "NVIDIA_API_KEY",
        "structured_kwargs": {"method": "function_calling"},
    },
    "agent5": {
        "name": "scoring_agent",
        "provider": "groq",
        "model_attr": "agent5_model",
        "key_attr": "groq_api_key",
        "key_env": "GROQ_API_KEY",
        "structured_kwargs": {"method": "json_schema", "strict": True},
    },
}


@dataclass(frozen=True)
class AgentRoute:
    agent_key: str
    agent_name: str
    provider: str
    model: str
    fallback: bool = False
    fallback_reason: str | None = None


def _normalize_agent_key(agent_name: str) -> str:
    key = _AGENT_ALIASES.get((agent_name or "").strip().lower())
    if key is None:
        raise ValueError(f"Unknown agent name: {agent_name!r}")
    return key


def resolve_agent_route(
    agent_name: str,
    cfg: Settings | None = None,
    warn: bool = False,
) -> AgentRoute:
    """Resolve which provider and model an agent will use (never exposes API keys)."""
    cfg = cfg or settings
    agent_key = _normalize_agent_key(agent_name)
    spec = _AGENT_SPECS[agent_key]

    if cfg.llm_mode == "ollama":
        return AgentRoute(
            agent_key=agent_key,
            agent_name=spec["name"],
            provider="ollama",
            model=cfg.ollama_model,
            fallback=False,
        )

    api_key = getattr(cfg, spec["key_attr"], "")
    if not api_key:
        reason = f"missing {spec['key_env']}"
        if warn:
            logger.warning(
                "%s (%s): %s; falling back to local Ollama model '%s'.",
                agent_key,
                spec["name"],
                reason,
                cfg.ollama_model,
            )
        return AgentRoute(
            agent_key=agent_key,
            agent_name=spec["name"],
            provider="ollama",
            model=cfg.ollama_model,
            fallback=True,
            fallback_reason=reason,
        )

    return AgentRoute(
        agent_key=agent_key,
        agent_name=spec["name"],
        provider=spec["provider"],
        model=getattr(cfg, spec["model_attr"]),
        fallback=False,
    )


def get_ollama_llm(cfg: Settings | None = None) -> ChatOllama:
    cfg = cfg or settings
    return ChatOllama(
        model=cfg.ollama_model,
        base_url=cfg.ollama_base_url,
        temperature=0,
    )


def get_ollama_structured_llm(schema: type[BaseModel], cfg: Settings | None = None):
    return get_ollama_llm(cfg).with_structured_output(schema)


def get_agent_llm(agent_name: str, cfg: Settings | None = None):
    """Instantiate the chat model configured for the given agent (with Ollama fallback)."""
    cfg = cfg or settings
    route = resolve_agent_route(agent_name, cfg=cfg, warn=True)
    if route.provider == "ollama":
        return get_ollama_llm(cfg)

    agent_key = route.agent_key
    if route.provider == "groq":
        if agent_key == "agent2":
            return ChatGroq(
                model=route.model,
                api_key=cfg.groq_api_key,
                temperature=0,
                max_retries=0,
                request_timeout=DEFAULT_TIMEOUT_SECONDS,
                reasoning_format="hidden",
                reasoning_effort="none",
            )
        return ChatGroq(
            model=route.model,
            api_key=cfg.groq_api_key,
            temperature=0,
            max_retries=0,
            request_timeout=DEFAULT_TIMEOUT_SECONDS,
            reasoning_effort="low",
        )

    if route.provider == "nvidia_nim":
        kwargs: dict[str, Any] = {
            "model": route.model,
            "api_key": cfg.nvidia_api_key,
            "base_url": NVIDIA_NIM_BASE_URL,
            "temperature": 0,
            "max_retries": 0,
            "request_timeout": DEFAULT_TIMEOUT_SECONDS,
        }
        if agent_key == "agent4":
            # Disable reasoning traces so structured 10-MCQ JSON output parses cleanly.
            kwargs["extra_body"] = {"chat_template_kwargs": {"enable_thinking": False}}
        return ChatOpenAI(**kwargs)

    raise ValueError(f"Unsupported provider: {route.provider!r}")


def get_structured_agent_llm(
    agent_name: str,
    schema: type[BaseModel],
    cfg: Settings | None = None,
):
    """Return a structured-output runnable wired to the agent's resolved provider."""
    cfg = cfg or settings
    route = resolve_agent_route(agent_name, cfg=cfg, warn=False)
    llm = get_agent_llm(agent_name, cfg=cfg)
    if route.provider == "ollama":
        return llm.with_structured_output(schema)

    structured_kwargs = _AGENT_SPECS[route.agent_key]["structured_kwargs"]
    if structured_kwargs:
        return llm.with_structured_output(schema, **structured_kwargs)
    return llm.with_structured_output(schema)


def describe_routing(cfg: Settings | None = None) -> dict[str, Any]:
    """Return safe, secret-free routing info for /health."""
    cfg = cfg or settings
    agents: dict[str, dict[str, Any]] = {}
    for agent_key in _AGENT_ORDER:
        route = resolve_agent_route(agent_key, cfg=cfg, warn=False)
        entry: dict[str, Any] = {
            "name": route.agent_name,
            "provider": route.provider,
            "model": route.model,
            "fallback": route.fallback,
        }
        if route.fallback and route.fallback_reason:
            entry["fallback_reason"] = route.fallback_reason
        agents[agent_key] = entry
    return {
        "llm_mode": cfg.llm_mode,
        "fallback_on_error": cfg.llm_fallback_on_error,
        "agents": agents,
    }

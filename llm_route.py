"""Which way gco reaches its LLM: Ollama Cloud directly, or a LiteLLM gateway in the same cluster.

LiteLLM is used only when a ``LITELLM_API_KEY`` setting exists. Streamlit Community Cloud's secrets
never have one, so there gco takes today's direct path without any network or DNS lookup. With a key,
the gateway's address is ``LITELLM_BASE_URL``, or the in-cluster default when running in Kubernetes,
and it must answer its health check (1 s); otherwise the route is direct ("LiteLLM unavailable").
The decision is cached for 60 s.
"""
from __future__ import annotations

import os
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Sequence

DEFAULT_LITELLM_BASE_URL: str = "http://litellm.llm.svc.cluster.local:4000"
LITELLM_UNAVAILABLE: str = "LiteLLM unavailable"
_CACHE_TTL_SECONDS: float = 60.0
_HEALTH_PATH: str = "/health/liveliness"
_HEALTH_TIMEOUT_SECONDS: float = 1.0
_MODEL_SETTINGS: dict[str, tuple[str, str]] = {
    "scorecard": ("LITELLM_SCORECARD_MODEL", "scorecard-vision"),
    "summary": ("LITELLM_SUMMARY_MODEL", "summary"),
}


@dataclass(frozen=True)
class LlmRoute:
    kind: str  # "direct" or "litellm"
    base_url: str | None = None
    api_key: str | None = None
    reason: str = ""


_cached_route: LlmRoute | None = None
_cached_at: float | None = None


def _secrets() -> Any:
    """Streamlit secrets, imported lazily (like league_scorecard) so plain imports stay light."""
    import streamlit as st

    return st.secrets


def _configured_value(names: Sequence[str]) -> str | None:
    """First non-blank value among ``names``: environment variables, then Streamlit secrets."""
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    try:
        secrets = _secrets()
        for name in names:
            value = str(secrets.get(name, "") or "").strip()
            if value:
                return value
    except Exception:
        pass
    return None


def _resolve_base_url() -> str | None:
    """The gateway's address; the in-cluster default only inside Kubernetes. No network here."""
    configured = _configured_value(["LITELLM_BASE_URL"])
    if configured:
        return configured.rstrip("/")
    # Kubernetes sets this in every pod; it is an environment fact, never a secret.
    if os.environ.get("KUBERNETES_SERVICE_HOST", "").strip():
        return DEFAULT_LITELLM_BASE_URL
    return None


def _health_check(base_url: str) -> bool:
    request = urllib.request.Request(base_url.rstrip("/") + _HEALTH_PATH, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=_HEALTH_TIMEOUT_SECONDS) as response:
            return int(getattr(response, "status", 200)) == 200
    except (urllib.error.URLError, TimeoutError, socket.timeout, OSError, ValueError):
        return False


def current_route() -> LlmRoute:
    """The route for this process, decided at most once a minute."""
    global _cached_route, _cached_at
    now = time.monotonic()
    if _cached_route is not None and _cached_at is not None and now - _cached_at < _CACHE_TTL_SECONDS:
        return _cached_route
    api_key = _configured_value(["LITELLM_API_KEY"])
    if not api_key:
        route = LlmRoute(kind="direct")
    else:
        base_url = _resolve_base_url()
        if base_url is None:
            route = LlmRoute(kind="direct")
        elif _health_check(base_url):
            route = LlmRoute(kind="litellm", base_url=base_url, api_key=api_key)
        else:
            route = LlmRoute(kind="direct", reason=LITELLM_UNAVAILABLE)
    _cached_route, _cached_at = route, time.monotonic()
    return route


def reset_route_cache() -> None:
    global _cached_route, _cached_at
    _cached_route, _cached_at = None, None


def litellm_model(kind: str) -> str:
    """The LiteLLM model alias for "scorecard" or "summary" reads."""
    if kind not in _MODEL_SETTINGS:
        raise ValueError(f"unknown LiteLLM model kind: {kind}")
    name, default = _MODEL_SETTINGS[kind]
    return _configured_value([name]) or default

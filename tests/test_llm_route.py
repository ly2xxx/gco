"""llm_route: the direct / LiteLLM decision, its health check and cache. No network."""
import urllib.error
from unittest.mock import Mock

import pytest

import llm_route
from llm_route import LlmRoute

SETTINGS = ("LITELLM_API_KEY", "LITELLM_BASE_URL", "KUBERNETES_SERVICE_HOST", "LITELLM_SCORECARD_MODEL",
            "LITELLM_SUMMARY_MODEL")


class FakeResponse:
    def __init__(self, status):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for name in SETTINGS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(llm_route, "_secrets", lambda: {})
    llm_route.reset_route_cache()
    yield
    llm_route.reset_route_cache()


@pytest.fixture
def network(monkeypatch):
    urlopen, getaddrinfo = Mock(return_value=FakeResponse(200)), Mock()
    monkeypatch.setattr(llm_route.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(llm_route.socket, "getaddrinfo", getaddrinfo)
    return urlopen, getaddrinfo


def test_no_key_returns_direct_without_network_or_dns(network):
    route = llm_route.current_route()
    assert route == LlmRoute(kind="direct")
    assert network[0].call_count == network[1].call_count == 0


def test_blank_key_returns_direct_without_http_or_dns(monkeypatch, network):
    monkeypatch.setenv("LITELLM_API_KEY", "   ")
    assert llm_route.current_route().kind == "direct"
    assert network[0].call_count == network[1].call_count == 0


def test_configured_base_url_and_health_200_select_litellm(monkeypatch, network):
    monkeypatch.setenv("LITELLM_API_KEY", "sk-test")
    monkeypatch.setenv("LITELLM_BASE_URL", "http://litellm.example:4000/")
    route = llm_route.current_route()
    assert route == LlmRoute(kind="litellm", base_url="http://litellm.example:4000", api_key="sk-test", reason="")
    request, = network[0].call_args.args
    assert (request.full_url, request.get_method()) == ("http://litellm.example:4000/health/liveliness", "GET")
    assert network[0].call_args.kwargs["timeout"] == 1.0


def test_key_from_streamlit_secrets(monkeypatch, network):
    monkeypatch.setattr(llm_route, "_secrets", lambda: {"LITELLM_API_KEY": "sk-secret"})
    monkeypatch.setenv("LITELLM_BASE_URL", "http://litellm:4000")
    assert llm_route.current_route().api_key == "sk-secret"


def test_kubernetes_default_base_url_used_when_base_url_missing(monkeypatch, network):
    monkeypatch.setenv("LITELLM_API_KEY", "sk-test")
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")
    assert llm_route.current_route().base_url == llm_route.DEFAULT_LITELLM_BASE_URL


def test_key_without_base_url_or_kubernetes_returns_direct_without_http(monkeypatch, network):
    monkeypatch.setenv("LITELLM_API_KEY", "sk-test")
    assert llm_route.current_route() == LlmRoute(kind="direct")
    assert network[0].call_count == 0


def test_health_non_200_returns_direct_unavailable(monkeypatch, network):
    monkeypatch.setenv("LITELLM_API_KEY", "sk-test")
    monkeypatch.setenv("LITELLM_BASE_URL", "http://litellm:4000")
    network[0].return_value = FakeResponse(503)
    assert llm_route.current_route() == LlmRoute(kind="direct", reason="LiteLLM unavailable")


@pytest.mark.parametrize("error", [TimeoutError("slow"), urllib.error.URLError("down"), ConnectionError("refused"),
                                   urllib.error.HTTPError("http://x", 500, "boom", {}, None)])
def test_health_timeout_and_url_error_return_direct_unavailable(monkeypatch, network, error):
    monkeypatch.setenv("LITELLM_API_KEY", "sk-test")
    monkeypatch.setenv("LITELLM_BASE_URL", "http://litellm:4000")
    network[0].side_effect = error
    assert llm_route.current_route() == LlmRoute(kind="direct", reason="LiteLLM unavailable")


def test_route_cache_60_seconds_and_reset(monkeypatch, network):
    monkeypatch.setenv("LITELLM_API_KEY", "sk-test")
    monkeypatch.setenv("LITELLM_BASE_URL", "http://litellm:4000")
    clock = [1000.0]
    monkeypatch.setattr(llm_route.time, "monotonic", lambda: clock[0])
    first = llm_route.current_route()
    clock[0] += 59.9
    assert llm_route.current_route() is first and network[0].call_count == 1
    clock[0] += 0.1
    llm_route.current_route()
    assert network[0].call_count == 2
    llm_route.reset_route_cache()
    llm_route.current_route()
    assert network[0].call_count == 3


def test_litellm_model_aliases(monkeypatch):
    assert (llm_route.litellm_model("scorecard"), llm_route.litellm_model("summary")) == ("scorecard-vision", "summary")
    monkeypatch.setenv("LITELLM_SCORECARD_MODEL", "vision-x")
    monkeypatch.setenv("LITELLM_SUMMARY_MODEL", "chat-y")
    assert (llm_route.litellm_model("scorecard"), llm_route.litellm_model("summary")) == ("vision-x", "chat-y")
    with pytest.raises(ValueError):
        llm_route.litellm_model("other")

"""Season summary and follow-up chat on the LiteLLM route, and the unchanged direct route. No network."""
import json
from unittest.mock import Mock

import pytest

import ai_summary
from ai_summary import AISummaryError
from llm_route import LlmRoute

LITELLM = LlmRoute(kind="litellm", base_url="http://litellm:4000", api_key="sk-test")


class FakeResponse:
    def __init__(self, body, status=200):
        self.body, self.status = body, status

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def on_route(monkeypatch, route, body, status=200):
    monkeypatch.setattr(ai_summary, "current_route", lambda: route)
    urlopen = Mock(return_value=FakeResponse(json.dumps(body).encode(), status))
    monkeypatch.setattr(ai_summary.urllib.request, "urlopen", urlopen)
    return urlopen


def test_get_ai_config_litellm_returns_route_key_and_summary_alias(monkeypatch):
    monkeypatch.setattr(ai_summary, "current_route", lambda: LITELLM)
    monkeypatch.setattr(ai_summary, "litellm_model", lambda kind: kind)
    assert ai_summary.get_ai_config() == ("sk-test", "summary")
    assert ai_summary.is_ai_configured() is True


def test_get_ai_config_direct_uses_ollama_secrets(monkeypatch):
    monkeypatch.setattr(ai_summary, "current_route", lambda: LlmRoute(kind="direct"))
    monkeypatch.setattr(ai_summary.st, "secrets", {"OLLAMA_API_KEY": "ollama-key", "OLLAMA_MODEL": "ollama-model"})
    assert ai_summary.get_ai_config() == ("ollama-key", "ollama-model")


def test_call_litellm_chat_request_and_reply(monkeypatch):
    urlopen = on_route(monkeypatch, LITELLM, {"choices": [{"message": {"content": "  summary text  "}}]})
    assert ai_summary._call_ollama_chat("sk-test", "summary", "prompt", system_message="system") == "summary text"
    request = urlopen.call_args.args[0]
    assert (request.full_url, request.get_method()) == ("http://litellm:4000/v1/chat/completions", "POST")
    assert request.get_header("Authorization") == "Bearer sk-test"
    assert urlopen.call_args.kwargs["timeout"] == ai_summary.REQUEST_TIMEOUT_SECONDS
    assert json.loads(request.data) == {"model": "summary", "stream": False, "messages": [
        {"role": "system", "content": "system"}, {"role": "user", "content": "prompt"}]}


def test_call_direct_chat_unchanged(monkeypatch):
    urlopen = on_route(monkeypatch, LlmRoute(kind="direct"), {"message": {"content": "  direct text  "}})
    assert ai_summary._call_ollama_chat("ollama-key", "ollama-model", "prompt") == "direct text"
    request = urlopen.call_args.args[0]
    assert request.full_url == ai_summary.OLLAMA_CHAT_URL
    assert json.loads(request.data) == {"model": "ollama-model", "stream": False, "messages": [
        {"role": "system", "content": ai_summary.SYSTEM_MESSAGE}, {"role": "user", "content": "prompt"}]}


@pytest.mark.parametrize("body, status, detail", [
    ({}, 500, "HTTP 500"),
    ({"choices": []}, 200, "响应格式无法解析"),
    ({"choices": [{"message": {"content": "  "}}]}, 200, None),
])
def test_call_litellm_chat_errors_raise_aisummaryerror(monkeypatch, body, status, detail):
    on_route(monkeypatch, LITELLM, body, status)
    with pytest.raises(AISummaryError) as error:
        ai_summary._call_ollama_chat("sk-test", "summary", "prompt")
    assert (detail or ai_summary.EMPTY_RESPONSE_MESSAGE) in str(error.value)

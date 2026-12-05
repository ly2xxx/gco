"""Scorecard reads on the LiteLLM route (OpenAI chat format) and the unchanged direct route. No network."""
import base64
import json
import urllib.error
from unittest.mock import Mock

import pytest

import league_scorecard
from league_scorecard import ScorecardReadTrace, ScorecardRequestError
from llm_route import LlmRoute

LITELLM = LlmRoute(kind="litellm", base_url="http://litellm:4000", api_key="sk-test")
PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
       b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\r\xefF\xb8\x00\x00\x00\x00IEND\xaeB`\x82")


class FakeResponse:
    def __init__(self, body, status=200):
        self.body, self.status = body, status

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def chat_reply(content):
    return json.dumps({"choices": [{"message": {"content": content}}]}).encode()


@pytest.fixture
def litellm(monkeypatch):
    monkeypatch.setattr(league_scorecard, "current_route", lambda: LITELLM)
    urlopen = Mock(return_value=FakeResponse(chat_reply('{"players": []}')))
    monkeypatch.setattr(league_scorecard.urllib.request, "urlopen", urlopen)
    return urlopen


def sent(urlopen):
    request = urlopen.call_args.args[0]
    return request, json.loads(request.data)


def payload(image, fmt):
    return {"model": "scorecard-vision", "prompt": "read this", "images": [base64.b64encode(image).decode("ascii")],
            "stream": False, "format": fmt}


def test_scorecard_model_uses_litellm_alias(monkeypatch):
    monkeypatch.setattr(league_scorecard, "current_route", lambda: LITELLM)
    monkeypatch.setattr(league_scorecard, "litellm_model", lambda kind: f"{kind}-alias")
    assert league_scorecard._scorecard_model() == "scorecard-alias"


def test_scorecard_model_direct_unchanged(monkeypatch):
    monkeypatch.setattr(league_scorecard, "current_route", lambda: LlmRoute(kind="direct"))
    monkeypatch.setenv("OLLAMA_SCORECARD_MODEL", "direct-model")
    assert league_scorecard._scorecard_model() == "direct-model"


def test_litellm_json_request_and_reply_mapping(litellm):
    body = league_scorecard._post_ollama_generate(payload(PNG, "json"), 7.5)
    assert body == json.dumps({"response": '{"players": []}', "done": True})
    request, sent_body = sent(litellm)
    assert (request.full_url, request.get_method()) == ("http://litellm:4000/v1/chat/completions", "POST")
    assert request.get_header("Authorization") == "Bearer sk-test" and litellm.call_args.kwargs["timeout"] == 7.5
    assert sent_body["model"] == "scorecard-vision" and sent_body["stream"] is False
    message, = sent_body["messages"]
    text, image = message["content"]
    assert message["role"] == "user" and text == {"type": "text", "text": "read this"}
    assert image["image_url"]["url"].startswith("data:image/png;base64,")  # sniffed from the bytes
    assert sent_body["response_format"] == {"type": "json_object"}


def test_litellm_schema_request_uses_json_schema(litellm):
    schema = {"type": "object", "properties": {}}
    league_scorecard._post_ollama_generate(payload(b"not an image", schema), 1.0)
    _, sent_body = sent(litellm)
    assert sent_body["response_format"] == {"type": "json_schema",
                                            "json_schema": {"name": "scorecard_players", "schema": schema}}
    assert sent_body["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_litellm_reply_is_read_like_an_ollama_reply(litellm):
    litellm.return_value = FakeResponse(chat_reply(json.dumps({"players": [{"label": "Neo", "fields": {"net": 2}}]})))
    result = league_scorecard._players_result_from_body(league_scorecard._post_ollama_generate(payload(PNG, "json"), 1))
    assert [p.label for p in result.players] == ["Neo"]


@pytest.mark.parametrize("effect, message", [
    (FakeResponse(b"", status=500), "http 500"),
    (urllib.error.HTTPError("http://litellm:4000", 401, "no", {}, None), "http 401"),
    (TimeoutError("slow"), "timeout"),
    (urllib.error.URLError(TimeoutError("slow")), "timeout"),
    (urllib.error.URLError("down"), "network error"),
    (FakeResponse(b"not json"), "network error"),
    (FakeResponse(chat_reply(None)), "network error"),
])
def test_litellm_error_messages(litellm, effect, message):
    if isinstance(effect, FakeResponse):
        litellm.return_value = effect
    else:
        litellm.side_effect = effect
    with pytest.raises(ScorecardRequestError, match=f"^{message}$"):
        league_scorecard._post_ollama_generate(payload(PNG, "json"), 1.0)


def test_unavailable_litellm_without_ollama_key_raises_unavailable(monkeypatch):
    monkeypatch.setattr(league_scorecard, "current_route", lambda: LlmRoute(kind="direct", reason="LiteLLM unavailable"))
    monkeypatch.setattr(league_scorecard, "_ollama_api_key", lambda: None)
    with pytest.raises(ScorecardRequestError, match="^LiteLLM unavailable$"):
        league_scorecard._post_ollama_generate({"model": "m"}, 1.0)


def test_direct_post_unchanged_without_key(monkeypatch):
    monkeypatch.setattr(league_scorecard, "current_route", lambda: LlmRoute(kind="direct"))
    monkeypatch.setattr(league_scorecard, "_ollama_api_key", lambda: None)
    urlopen = Mock(return_value=FakeResponse(b"raw-response"))
    monkeypatch.setattr(league_scorecard.urllib.request, "urlopen", urlopen)
    sent_payload = {"model": "m", "prompt": "p"}
    assert league_scorecard._post_ollama_generate(sent_payload, 2.5) == "raw-response"
    request = urlopen.call_args.args[0]
    assert request.full_url == league_scorecard.OLLAMA_GENERATE_URL and json.loads(request.data) == sent_payload
    assert request.get_header("Authorization") is None


def test_trace_route_defaults_direct_and_accepts_litellm():
    args = dict(model="m", response_format="json", image_bytes=1, elapsed_seconds=0.1, raw_body="{}", result=None)
    assert ScorecardReadTrace(**args).route == "direct"
    assert ScorecardReadTrace(**args, route="litellm").route == "litellm"


def test_trace_scorecard_read_records_litellm_route(monkeypatch):
    monkeypatch.setattr(league_scorecard, "current_route", lambda: LITELLM)
    monkeypatch.setattr(league_scorecard, "_post_ollama_generate",
                        lambda payload, timeout: json.dumps({"response": '{"players": []}', "done": True}))
    trace = league_scorecard.trace_scorecard_read(PNG, "image/png", response_format="json")
    assert trace.route == "litellm" and trace.model == "scorecard-vision"

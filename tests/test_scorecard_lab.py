"""Scorecard Lab (piece 1): the trace API and the admin-only Lab page. No real network."""
import base64
import json

import pytest

import league_scorecard

JPEG = b"\xff\xd8\xff" + b"\x00" * 32
PLAYERS_BODY = json.dumps({"response": json.dumps({"players": [{"label": "Neo", "fields": {"net": 2}}]})})
NO_PLAYERS_BODY = json.dumps({"response": json.dumps({"players": []})})


@pytest.mark.parametrize("body", [PLAYERS_BODY, "not json", NO_PLAYERS_BODY])
def test_players_result_from_body_matches_read(monkeypatch, body):
    monkeypatch.setattr(league_scorecard, "_post_ollama_generate", lambda payload, timeout_seconds: body)
    result = league_scorecard.read_league_scorecard_players(JPEG, "image/jpeg")
    assert league_scorecard._players_result_from_body(body) == result


@pytest.fixture
def ollama_stub(monkeypatch):
    calls = {"payloads": [], "timeouts": [], "body": PLAYERS_BODY}

    def _fake(payload, timeout_seconds):
        calls["payloads"].append(payload)
        calls["timeouts"].append(timeout_seconds)
        if isinstance(calls["body"], BaseException):
            raise calls["body"]
        return str(calls["body"])

    monkeypatch.setattr(league_scorecard, "_post_ollama_generate", _fake)
    return calls


def test_trace_read_success_records_payload_and_trace(monkeypatch, ollama_stub):
    monkeypatch.setattr(league_scorecard, "_scorecard_model", lambda: "configured:model")
    trace = league_scorecard.trace_scorecard_read(JPEG, "image/jpeg", timeout_seconds=7.5)
    assert (trace.model, trace.response_format, trace.image_bytes) == ("configured:model", "json", len(JPEG))
    assert trace.elapsed_seconds >= 0.0
    assert trace.raw_body == PLAYERS_BODY
    assert trace.result.unavailable_reason is None
    assert ollama_stub["payloads"] == [{
        "model": "configured:model",
        "prompt": league_scorecard.SCORECARD_PLAYERS_PROMPT,
        "images": [base64.b64encode(JPEG).decode("ascii")],
        "stream": False,
        "format": "json",
        "options": {"temperature": 0},
    }]
    assert ollama_stub["timeouts"] == [7.5]


def test_trace_read_uses_custom_model(ollama_stub):
    trace = league_scorecard.trace_scorecard_read(JPEG, "image/jpeg", model="custom:cloud")
    assert trace.model == ollama_stub["payloads"][0]["model"] == "custom:cloud"


def test_trace_read_sniffs_png(ollama_stub):
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
    league_scorecard.trace_scorecard_read(png, None)
    assert ollama_stub["payloads"][0]["images"] == [base64.b64encode(png).decode("ascii")]


def test_trace_read_empty_and_unsupported_make_no_request(ollama_stub):
    empty = league_scorecard.trace_scorecard_read(b"", "image/jpeg")
    assert (empty.result.players, empty.result.unavailable_reason) == ([], "empty image")
    assert (empty.raw_body, empty.image_bytes) == ("", 0)
    text = league_scorecard.trace_scorecard_read(b"not an image", "text/plain")
    assert (text.result.unavailable_reason, text.raw_body) == ("unsupported file type", "")
    assert ollama_stub["payloads"] == []


@pytest.mark.parametrize("error, reason", [
    (league_scorecard.ScorecardRequestError("timeout"), "timeout"),
    (league_scorecard.ScorecardRequestError("http 500"), "http 500"),
    (RuntimeError("boom"), "service error"),
])
def test_trace_read_reports_request_errors(ollama_stub, error, reason):
    ollama_stub["body"] = error
    trace = league_scorecard.trace_scorecard_read(JPEG, "image/jpeg")
    assert (trace.result.players, trace.result.unavailable_reason, trace.raw_body) == ([], reason, "")


@pytest.mark.parametrize("body, reason", [
    ("not json", "unparseable response"),
    (NO_PLAYERS_BODY, "no readable players"),
])
def test_trace_read_keeps_raw_body_for_parse_failures(ollama_stub, body, reason):
    ollama_stub["body"] = body
    trace = league_scorecard.trace_scorecard_read(JPEG, "image/jpeg")
    assert (trace.result.unavailable_reason, trace.raw_body) == (reason, body)


def _no_network(monkeypatch):
    def _fail(payload, timeout_seconds):
        raise AssertionError("no request expected")

    monkeypatch.setattr(league_scorecard, "_post_ollama_generate", _fail)


def test_trace_reply_accepts_ollama_body_and_wraps_players_json(monkeypatch):
    _no_network(monkeypatch)
    whole = league_scorecard.trace_scorecard_reply(PLAYERS_BODY)
    assert (whole.model, whole.elapsed_seconds, whole.response_format, whole.image_bytes) == ("pasted", 0.0, "json", 0)
    assert whole.raw_body == PLAYERS_BODY
    assert whole.result == league_scorecard._players_result_from_body(PLAYERS_BODY)

    text = json.dumps({"players": [{"label": "Neo", "fields": {"net": 2}}]})
    own = league_scorecard.trace_scorecard_reply(text)
    wrapped = league_scorecard._players_result_from_body('{"response": ' + json.dumps(text) + '}')
    assert own.result.players == wrapped.players
    assert (own.raw_body, own.model, own.elapsed_seconds) == (text, "pasted", 0.0)


def test_trace_reply_empty_is_unparseable(monkeypatch):
    _no_network(monkeypatch)
    trace = league_scorecard.trace_scorecard_reply("")
    assert (trace.result.players, trace.result.unavailable_reason, trace.raw_body) == ([], "unparseable response", "")

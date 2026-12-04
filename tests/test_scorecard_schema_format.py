"""Scorecard Lab piece 3: the players request can send a JSON schema as Ollama's format. No real network."""
import json
import pathlib

import pytest

import league_scorecard
from league_scorecard import (
    LEAGUE_SCORECARD_FIELD_KEYS,
    ScorecardPlayersReply,
    _scorecard_format,
    build_scorecard_players_payload,
    read_league_scorecard_players,
    scorecard_players_schema,
    trace_scorecard_read,
    trace_scorecard_reply,
)

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


def test_schema_top_level_and_holes():
    schema = scorecard_players_schema()
    assert schema["required"] == ["players"]
    assert set(schema["properties"]) == {"pars", "players"}
    pars = schema["properties"]["pars"]
    assert pars["type"] == "object"
    assert list(pars["properties"]) == [str(i) for i in range(1, 19)]
    assert all(value == {"type": "integer"} for value in pars["properties"].values())


def test_schema_player_items():
    players = scorecard_players_schema()["properties"]["players"]
    item = players["items"]
    assert players["type"] == "array"
    assert item["required"] == ["label"]
    assert item["properties"]["label"] == {"type": "string"}
    fields = item["properties"]["fields"]["properties"]
    assert len(LEAGUE_SCORECARD_FIELD_KEYS) == 10
    assert set(fields) == set(LEAGUE_SCORECARD_FIELD_KEYS)
    for key, value in fields.items():
        assert value == {"type": "string" if key in ("date", "venue") else "integer"}
    assert item["properties"]["hole_scores"] == scorecard_players_schema()["properties"]["pars"]


def test_replies_valid_under_the_schema_validate_as_scorecard_players_reply():
    full_fields = {key: "2026-01-01" if key == "date" else "GCO" if key == "venue" else 72
                   for key in LEAGUE_SCORECARD_FIELD_KEYS}
    for reply in (
        {"players": [{"label": "Alice"}]},
        {"pars": {"1": 4, "18": 5}, "players": [{"label": "Alice", "fields": full_fields, "hole_scores": {"1": 5}}]},
    ):
        assert ScorecardPlayersReply.model_validate(reply).players[0].label == "Alice"


def test_payload_format_per_response_format():
    default = build_scorecard_players_payload(PNG, model="m")
    as_json = build_scorecard_players_payload(PNG, model="m", response_format="json")
    as_schema = build_scorecard_players_payload(PNG, model="m", response_format="schema")
    assert default["format"] == as_json["format"] == "json"
    assert as_schema["format"] == scorecard_players_schema()
    for key in ("model", "prompt", "images", "stream", "options"):
        assert default[key] == as_json[key] == as_schema[key]
    assert (as_json["model"], as_json["stream"], as_json["options"]) == ("m", False, {"temperature": 0})
    assert isinstance(as_json["images"], list) and len(as_json["images"]) == 1


# ---------------------------------------------------------------- the format setting

ALICE_BODY = json.dumps({"response": json.dumps({"players": [{"label": "Alice"}]})})


@pytest.fixture
def ollama_calls(monkeypatch):
    calls: list[dict] = []

    def _fake(payload, timeout_seconds):
        calls.append(payload)
        return ALICE_BODY

    monkeypatch.setattr(league_scorecard, "_post_ollama_generate", _fake)
    return calls


@pytest.fixture
def no_setting(monkeypatch):
    monkeypatch.delenv("OLLAMA_SCORECARD_FORMAT", raising=False)
    return monkeypatch


def test_scorecard_format_defaults_to_schema(no_setting):
    assert _scorecard_format() == "schema"


@pytest.mark.parametrize("value", ["json", "JSON", "Json", "jSoN"])
def test_scorecard_format_accepts_json_in_any_case(no_setting, value):
    no_setting.setenv("OLLAMA_SCORECARD_FORMAT", value)
    assert _scorecard_format() == "json"


@pytest.mark.parametrize("value", ["", "yaml", "jsons", "schema "])
def test_scorecard_format_maps_other_values_to_schema(no_setting, value):
    no_setting.setenv("OLLAMA_SCORECARD_FORMAT", value)
    assert _scorecard_format() == "schema"


def test_read_uses_the_resolved_setting(ollama_calls, no_setting):
    read_league_scorecard_players(PNG, "image/png")
    assert ollama_calls[-1]["format"] == scorecard_players_schema()
    no_setting.setenv("OLLAMA_SCORECARD_FORMAT", "json")
    read_league_scorecard_players(PNG, "image/png")
    assert ollama_calls[-1]["format"] == "json"
    assert ollama_calls[0]["prompt"]
    assert ollama_calls[0]["images"] == ollama_calls[1]["images"]


def test_trace_records_the_requested_format(ollama_calls, no_setting):
    for requested, sent, recorded in (
        ("json", "json", "json"),
        ("schema", scorecard_players_schema(), "schema"),
        (None, scorecard_players_schema(), "schema"),
    ):
        trace = trace_scorecard_read(PNG, "image/png", response_format=requested)
        assert (ollama_calls[-1]["format"], trace.response_format) == (sent, recorded)


def test_trace_reply_still_records_json(monkeypatch):
    monkeypatch.setenv("OLLAMA_SCORECARD_FORMAT", "schema")
    trace = trace_scorecard_reply('{"players": [{"label": "Alice"}]}')
    assert (trace.response_format, trace.model) == ("json", "pasted")


@pytest.mark.parametrize("response_format", ["json", "schema"])
def test_empty_image_and_unsupported_mime_make_no_request_for_each_format(ollama_calls, response_format):
    for image, mime, reason in ((b"", "image/png", "empty image"), (b"not an image", "text/plain", "unsupported file type")):
        assert read_league_scorecard_players(image, mime, timeout_seconds=1.0).unavailable_reason == reason
        trace = trace_scorecard_read(image, mime, timeout_seconds=1.0, response_format=response_format)
        assert (trace.result.unavailable_reason, trace.raw_body) == (reason, "")
    assert ollama_calls == []


def test_trace_scorecard_read_has_pep8_blank_lines():
    source = (pathlib.Path(__file__).resolve().parents[1] / "league_scorecard.py").read_text(encoding="utf-8")
    prefix = source[: source.index("\ndef trace_scorecard_read(") + 1]
    assert prefix.endswith("\n\n\n") and not prefix.endswith("\n\n\n\n")
    assert "\n\n\n\n" not in source

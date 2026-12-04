"""Scorecard Lab piece 3: the players request can send a JSON schema as Ollama's format. No real network."""
from league_scorecard import (
    LEAGUE_SCORECARD_FIELD_KEYS,
    ScorecardPlayersReply,
    build_scorecard_players_payload,
    scorecard_players_schema,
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

"""Scorecard Lab (piece 1): the trace API and the admin-only Lab page. No real network."""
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

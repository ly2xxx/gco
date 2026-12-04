"""Scorecard Lab piece 2: pydantic reply models keep today's values and note what they drop."""
import json
import pathlib
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import league_scorecard  # noqa: E402
from league_scorecard import LeagueScorecardPlayersResult, ScorecardPlayersReply  # noqa: E402

JPEG = b"\xff\xd8\xff" + b"\x00" * 32
ALICE = {"player": "Alice", "name": "Alice", "label": "Alice", "player_name": "Alice"}


def _alice(**members):
    return {**ALICE, **members}


def test_typed_reply_keeps_values_and_has_no_notes():
    reply = ScorecardPlayersReply.model_validate(
        {"pars": {"1": 4}, "players": [_alice(fields={}, hole_scores={"1": 4})]}
    )
    assert reply.pars == {1: 4}
    assert len(reply.players) == 1
    player = reply.players[0]
    assert (player.label, player.fields, player.hole_scores) == ("Alice", {}, {1: 4})
    assert reply.notes == []


def test_dropped_pars_are_noted_in_reply_order():
    raw = {"pars": {"bad-hole": 4, "1": 4, "also-bad": 5}, "players": []}
    reply = ScorecardPlayersReply.model_validate(raw)
    assert reply.pars == league_scorecard.coerce_par_values(raw["pars"])
    assert reply.players == []
    assert reply.notes == ["pars.bad-hole: 4 dropped", "pars.also-bad: 5 dropped"]


def test_unlabeled_player_is_skipped_with_only_a_skip_note():
    reply = ScorecardPlayersReply.model_validate({"players": [{}, _alice(fields={}, hole_scores={"1": 4})]})
    assert [p.label for p in reply.players] == ["Alice"]
    assert reply.notes == ["players[0]: no label, skipped"]


def test_unknown_field_is_noted_and_kept_fields_match():
    reply = ScorecardPlayersReply.model_validate(
        {"players": [_alice(fields={"definitely_unknown_field": "zzz"}, hole_scores={})]}
    )
    assert reply.players[0].fields == {}
    assert reply.notes == ["players[0].fields.definitely_unknown_field: 'zzz' dropped"]


def test_bad_hole_scores_are_noted_and_kept_hole_scores_match():
    reply = ScorecardPlayersReply.model_validate({"players": [_alice(fields={}, hole_scores={"bad-hole": 4, "1": 4})]})
    assert reply.players[0].hole_scores == {1: 4}
    assert reply.notes == ["players[0].hole_scores.bad-hole: 4 dropped"]


def test_notes_are_ordered_pars_then_players_fields_then_holes():
    reply = ScorecardPlayersReply.model_validate({
        "pars": {"bad-par": 3},
        "players": [{}, _alice(fields={"unknown": "x"}, hole_scores={"bad-hole": 4})],
    })
    assert reply.notes == [
        "pars.bad-par: 3 dropped",
        "players[0]: no label, skipped",
        "players[1].fields.unknown: 'x' dropped",
        "players[1].hole_scores.bad-hole: 4 dropped",
    ]


def test_missing_members_default_without_notes():
    empty = ScorecardPlayersReply.model_validate({})
    assert (empty.pars, empty.players, empty.notes) == ({}, [], [])
    reply = ScorecardPlayersReply.model_validate({"players": [dict(ALICE)]})
    assert (reply.players[0].fields, reply.players[0].hole_scores, reply.notes) == ({}, {}, [])


def test_kept_values_equal_todays_helpers():
    raw = {
        "pars": {"1": 4, "2": "x"},
        "players": [_alice(fields={"net": 2, "unknown": 1}, hole_scores={"1": 5, "2": 99})],
    }
    reply = ScorecardPlayersReply.model_validate(raw)
    assert reply.pars == league_scorecard.coerce_par_values(raw["pars"])
    kept = league_scorecard.scorecard_player_entries(raw)
    assert len(reply.players) == len(kept)
    for player, entry in zip(reply.players, kept):
        assert (player.label, player.fields, player.hole_scores) == (entry.label, entry.found_fields, entry.hole_scores)


def test_result_notes_default_is_empty_and_not_shared():
    a = LeagueScorecardPlayersResult(players=[])
    b = LeagueScorecardPlayersResult(players=[])
    assert a.notes == b.notes == []
    assert a.notes is not b.notes


# ---------------------------------------------------------------- the read result

TWO_PLAYERS = {
    "pars": {"1": 4, "bad": 3},
    "players": [_alice(fields={"net": 2, "unknown": "x"}, hole_scores={"1": 5, "bad-hole": 4}),
                {"label": "Bob", "fields": {"gross": 80}}],
}
TWO_PLAYERS_NOTES = [
    "pars.bad: 3 dropped",
    "players[0].fields.unknown: 'x' dropped",
    "players[0].hole_scores.bad-hole: 4 dropped",
]


def _body(parsed: dict) -> str:
    return json.dumps({"response": json.dumps(parsed)})


def _stub(monkeypatch, outcome):
    calls = []

    def _fake(payload, timeout_seconds):
        calls.append(payload)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    monkeypatch.setattr(league_scorecard, "_post_ollama_generate", _fake)
    return calls


def test_players_result_from_body_reindexes_and_carries_notes():
    result = league_scorecard._players_result_from_body(_body(TWO_PLAYERS))
    assert [player.index for player in result.players] == [0, 1]
    assert result.unavailable_reason is None
    assert result.pars == league_scorecard.coerce_par_values(TWO_PLAYERS["pars"])
    assert result.notes == TWO_PLAYERS_NOTES
    assert result.players == league_scorecard.scorecard_player_entries(TWO_PLAYERS)


def test_players_result_from_body_no_readable_players_keeps_skip_notes():
    result = league_scorecard._players_result_from_body(_body({"pars": {"1": 4}, "players": [{}]}))
    assert (result.players, result.unavailable_reason) == ([], "no readable players")
    assert result.notes == ["players[0]: no label, skipped"]


def test_players_result_from_body_unparseable_clears_notes():
    result = league_scorecard._players_result_from_body("not json")
    assert (result.players, result.pars, result.notes) == ([], {}, [])
    assert result.unavailable_reason == "unparseable response"


def test_read_league_scorecard_players_matches_players_result_from_body(monkeypatch):
    calls = _stub(monkeypatch, _body(TWO_PLAYERS))
    result = league_scorecard.read_league_scorecard_players(b"\x89PNG\r\n\x1a\n", "image/png")
    assert result == league_scorecard._players_result_from_body(_body(TWO_PLAYERS))
    assert result.notes == TWO_PLAYERS_NOTES
    assert len(calls) == 1


@pytest.mark.parametrize("error, reason", [
    (league_scorecard.ScorecardRequestError("timeout"), "timeout"),
    (RuntimeError("boom"), "service error"),
])
def test_read_league_scorecard_players_failures_have_empty_notes(monkeypatch, error, reason):
    _stub(monkeypatch, error)
    result = league_scorecard.read_league_scorecard_players(JPEG, "image/jpeg")
    assert (result.players, result.notes, result.unavailable_reason) == ([], [], reason)


def test_empty_and_unsupported_reads_have_empty_notes(monkeypatch):
    calls = _stub(monkeypatch, AssertionError("no request expected"))
    empty = league_scorecard.read_league_scorecard_players(b"", None)
    assert (empty.players, empty.notes, empty.unavailable_reason) == ([], [], "empty image")
    text = league_scorecard.read_league_scorecard_players(b"not an image", "text/plain")
    assert (text.players, text.notes, text.unavailable_reason) == ([], [], "unsupported file type")
    assert calls == []

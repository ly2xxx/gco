"""Scorecard approval, piece 1: the workflow module (no Postgres, no network)."""
import re
from datetime import datetime, timedelta, timezone

import pytest

import data
import league_scorecard
import scorecard_workflow as sw

TOURNAMENT = "2026个人联赛"


def _settings(monkeypatch, values: dict[str, str]) -> None:
    monkeypatch.setattr(league_scorecard, "_configured_value",
                        lambda names: next((values[n] for n in names if values.get(n)), None))


@pytest.fixture
def league(monkeypatch):
    monkeypatch.setattr(data, "PLAYERS", ["Neo", "Jacky"])
    monkeypatch.setattr(data, "LEAGUE_TOURNAMENTS", {TOURNAMENT: {"games": 6}})
    monkeypatch.setattr(league_scorecard, "normalize_mime_type", lambda mime, image: "image/jpeg")


def _submit(store, app=None, **overrides):
    kwargs = dict(player="Neo", tournament=TOURNAMENT, game=1, image_bytes=b"jpeg", mime_type="image/jpeg",
                  file_name="card.jpg")
    kwargs.update(overrides)
    return sw.submit_scorecard(app, store, **kwargs)


@pytest.mark.parametrize("values, enabled", [
    ({"GCO_CHECKPOINT_DB_URL": "postgresql://x", "LEAGUE_UPLOAD_CODE": "code"}, True),
    ({"GCO_CHECKPOINT_DB_URL": "postgresql://x"}, False),
    ({"LEAGUE_UPLOAD_CODE": "code"}, False),
    ({"GCO_CHECKPOINT_DB_URL": "", "LEAGUE_UPLOAD_CODE": "code"}, False),
    ({}, False),
])
def test_workflow_enabled_requires_both_settings(monkeypatch, values, enabled):
    _settings(monkeypatch, values)
    assert sw.workflow_enabled() is enabled


def test_setting_passes_a_sequence_of_names(monkeypatch):
    seen = []
    monkeypatch.setattr(league_scorecard, "_configured_value", lambda names: seen.append(names) or "v")
    assert sw._setting("LEAGUE_UPLOAD_CODE") == "v"
    assert seen == [("LEAGUE_UPLOAD_CODE",)]


def test_upload_code_matches_uses_hmac_compare_digest(monkeypatch):
    code = "-".join(("league", "code"))
    _settings(monkeypatch, {"LEAGUE_UPLOAD_CODE": code})
    assert sw.upload_code_matches(code) is True
    assert sw.upload_code_matches(code + "x") is False
    assert sw.upload_code_matches("") is False
    _settings(monkeypatch, {})
    assert sw.upload_code_matches("") is False and sw.upload_code_matches(code) is False


def test_submit_valid_scorecard_stores_pending_submission_and_image(league):
    store = sw.InMemorySubmissionStore()
    submission = _submit(store)
    assert re.fullmatch(r"\d{14}-[0-9a-f]{8}", submission.id)
    stored = store.get(submission.id)
    assert stored.status == "pending" and stored.player == "Neo" and stored.game == 1
    assert stored.mime_type == "image/jpeg" and stored.file_name == "card.jpg"
    assert store.image(submission.id) == b"jpeg"


@pytest.mark.parametrize("overrides", [
    {"player": "Nobody"},
    {"tournament": "No such cup"},
    {"game": 0},
    {"game": 7},
    {"image_bytes": b""},
    {"image_bytes": b"x" * (sw.MAX_IMAGE_BYTES + 1)},
])
def test_submit_rejects_invalid_inputs_without_adding(league, overrides):
    store = sw.InMemorySubmissionStore()
    with pytest.raises(ValueError):
        _submit(store, **overrides)
    assert store.list() == []


def test_submit_rejects_non_image(league, monkeypatch):
    monkeypatch.setattr(league_scorecard, "normalize_mime_type", lambda mime, image: "application/pdf")
    store = sw.InMemorySubmissionStore()
    with pytest.raises(ValueError):
        _submit(store, mime_type="application/pdf")
    assert store.list() == []


def _submission(id_, created_at, status="pending", player="Neo"):
    return sw.Submission(id=id_, player=player, tournament=TOURNAMENT, game=1, mime_type="image/jpeg",
                         file_name="c.jpg", status=status, created_at=created_at)


def test_in_memory_store_lists_newest_first_and_decides_only_pending():
    store = sw.InMemorySubmissionStore()
    now = datetime.now(timezone.utc)
    store.add(_submission("old", now - timedelta(hours=1)), b"a")
    store.add(_submission("new", now, player="Jacky"), b"b")
    assert [s.id for s in store.list()] == ["new", "old"]
    assert [s.id for s in store.list(player="Neo")] == ["old"]
    assert store.decide("old", "approved", "Admin", "") is True
    assert store.decide("old", "rejected", "Admin", "again") is False
    assert store.decide("new", "pending", "Admin", "") is False
    decided = store.get("old")
    assert (decided.status, decided.decided_by, decided.reason) == ("approved", "Admin", "")
    assert decided.decided_at is not None
    assert [s.id for s in store.list(status="pending")] == ["new"]
    with pytest.raises(ValueError):
        store.add(_submission("new", now), b"c")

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


# ---------------------------------------------------------------- the graph: read, check, wait

from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402

import pandas as pd  # noqa: E402


class FakeRead:
    def __init__(self, *results):
        self.results, self.call_count, self.images = list(results), 0, []

    def __call__(self, image, mime):
        self.call_count += 1
        self.images.append(image)
        return self.results[min(self.call_count, len(self.results)) - 1]


def _readable(gross=36, holes=None):
    holes = {1: 4, 2: 5} if holes is None else holes
    return league_scorecard.LeagueScorecardPlayersResult(
        players=[league_scorecard.ScorecardPlayerEntry(index=0, label="Neo", found_fields={"gross": gross},
                                                       hole_scores=holes)],
        pars={1: 4, 2: 5})


def _blur():
    return league_scorecard.LeagueScorecardPlayersResult(players=[], unavailable_reason="blur")


@pytest.fixture
def no_scores(monkeypatch):
    monkeypatch.setattr(data, "load_scores", lambda: pd.DataFrame())


def _app(store, read):
    return sw.build_graph(store, checkpointer=InMemorySaver(), read=read, write=lambda *args: None)


def test_graph_pauses_at_request_approval_with_exact_payload(league, no_scores):
    store = sw.InMemorySubmissionStore()
    app = _app(store, FakeRead(_readable(gross=9)))
    submission = _submit(store, app)
    assert app.get_state(sw._thread_config(submission.id)).next == ("request_approval",)
    payload = sw.review(app, submission.id)
    assert set(payload) == {"submission_id", "read", "checks"}
    assert payload["submission_id"] == submission.id and payload["checks"] == []
    assert payload["read"]["players"][0]["fields"] == {"gross": 9}


def test_unreadable_retries_once_then_pauses(league, no_scores):
    store = sw.InMemorySubmissionStore()
    read = FakeRead(_blur(), _readable(gross=9))
    app = _app(store, read)
    submission = _submit(store, app)
    assert read.call_count == 2
    assert app.get_state(sw._thread_config(submission.id)).next == ("request_approval",)
    assert not any(c["type"] == "unreadable_card" for c in sw.review(app, submission.id)["checks"])


def test_unreadable_twice_pauses_with_unreadable_check(league, no_scores):
    store = sw.InMemorySubmissionStore()
    read = FakeRead(_blur())
    app = _app(store, read)
    submission = _submit(store, app)
    assert read.call_count == 2
    checks = sw.review(app, submission.id)["checks"]
    assert {"type": "unreadable_card", "message": "blur"} in checks
    assert any(c["type"] == "no_players" for c in checks)


def test_reader_exception_becomes_an_unreadable_check(league, no_scores):
    def boom(image, mime):
        raise TimeoutError("slow")
    store = sw.InMemorySubmissionStore()
    app = _app(store, boom)
    submission = _submit(store, app)
    assert any(c["type"] == "unreadable_card" and "slow" in c["message"] for c in sw.review(app, submission.id)["checks"])


def test_checks_include_hole_mismatch_and_existing_score(league, monkeypatch):
    monkeypatch.setattr(data, "load_scores", lambda: pd.DataFrame(
        [{"Player": "Neo", "Tournament": TOURNAMENT, "Game": "Game 1", "Gross_Score": 80}]))
    store = sw.InMemorySubmissionStore()
    app = _app(store, FakeRead(_readable(gross=10, holes={1: 4, 2: 5})))
    submission = _submit(store, app)
    checks = sw.review(app, submission.id)["checks"]
    assert {"type": "hole_total_mismatch", "player": "Neo", "holes": 9, "gross": 10} in checks
    assert any(c["type"] == "existing_score" and c["player"] == "Neo" for c in checks)


def test_placeholder_round_is_not_an_existing_score(league, monkeypatch):
    monkeypatch.setattr(data, "load_scores", lambda: pd.DataFrame(
        [{"Player": "Neo", "Tournament": TOURNAMENT, "Game": "Game 1", "Gross_Score": 0}]))
    store = sw.InMemorySubmissionStore()
    app = _app(store, FakeRead(_readable(gross=9)))
    submission = _submit(store, app)
    assert sw.review(app, submission.id)["checks"] == []


def _walk(value):
    yield value
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _walk(k)
            yield from _walk(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _walk(v)


def test_checkpoint_values_do_not_contain_image_bytes(league, no_scores):
    store = sw.InMemorySubmissionStore()
    image = b"unique-image-bytes"
    read = FakeRead(_readable(gross=9))
    app = _app(store, read)
    submission = _submit(store, app, image_bytes=image)
    assert read.images == [image]
    values = app.get_state(sw._thread_config(submission.id)).values
    assert not any(isinstance(v, (bytes, bytearray)) for v in _walk(values))
    assert "unique-image-bytes" not in repr(values)


def test_review_returns_none_when_not_waiting_or_unknown(league, no_scores):
    store = sw.InMemorySubmissionStore()
    app = _app(store, FakeRead(_readable()))
    never_invoked = _submit(store, None)
    assert sw.review(app, "unknown") is None
    assert sw.review(app, never_invoked.id) is None

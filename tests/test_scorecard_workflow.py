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
    app = _app(store, FakeRead(_readable(gross=10, holes={hole: 4 for hole in range(1, 19)})))
    submission = _submit(store, app)
    checks = sw.review(app, submission.id)["checks"]
    assert [c for c in checks if c["type"] == "hole_total_mismatch"] == [
        {"type": "hole_total_mismatch", "player": "Neo", "holes": 72, "gross": 10}]
    assert any(c["type"] == "existing_score" and c["player"] == "Neo" for c in checks)


# Data safety piece 3: a full card's counts replace the reader's; the hole check needs 18 holes and a gross.
READER_COUNTS = {"eagles": 1, "birdies": 2, "pars": 3, "bogeys": 4, "double_bogeys_or_worse": 5}
ALL_PARS = {hole: 4 for hole in range(1, 19)}


def _card(holes, pars=ALL_PARS, found=None):
    found = {"gross": sum(holes.values()), **READER_COUNTS} if found is None else found
    return league_scorecard.LeagueScorecardPlayersResult(
        players=[league_scorecard.ScorecardPlayerEntry(index=0, label="Neo", found_fields=found, hole_scores=holes)],
        pars=pars)


def _reviewed(card):
    store = sw.InMemorySubmissionStore()
    app = _app(store, FakeRead(card))
    payload = sw.review(app, _submit(store, app).id)
    return payload["read"]["players"][0]["fields"], payload["checks"]


def _counts(fields):
    return [fields[key] for key in league_scorecard.COUNT_FIELD_KEYS]


def _mismatches(checks):
    return [c for c in checks if c["type"] == "hole_total_mismatch"]


def test_full_card_counts_replace_reader_counts(league, no_scores):
    fields, checks = _reviewed(_card({hole: 4 for hole in range(1, 19)}))
    assert _counts(fields) == [0, 0, 18, 0, 0]
    assert fields["gross"] == 72 and _mismatches(checks) == []


def test_full_card_counts_cover_every_score_type(league, no_scores):
    holes = {**{hole: 5 for hole in range(1, 19)}, 1: 2, 2: 3, 3: 4, 4: 6}
    fields, _ = _reviewed(_card(holes))
    assert _counts(fields) == [1, 1, 1, 14, 1]


def test_incomplete_pars_keep_reader_counts(league, no_scores):
    pars = {hole: 4 for hole in range(1, 18)}
    fields, _ = _reviewed(_card({hole: 4 for hole in range(1, 19)}, pars=pars))
    assert _counts(fields) == list(READER_COUNTS.values())


def test_fewer_than_18_holes_keep_reader_counts(league, no_scores):
    fields, _ = _reviewed(_card({hole: 4 for hole in range(1, 18)}))
    assert _counts(fields) == list(READER_COUNTS.values())


def test_17_holes_with_gross_have_no_hole_total_mismatch(league, no_scores):
    found = {"gross": 90, **READER_COUNTS}
    fields, checks = _reviewed(_card({hole: 4 for hole in range(1, 18)}, found=found))
    assert fields["gross"] == 90 and _mismatches(checks) == []


def test_18_holes_without_gross_have_no_hole_total_mismatch(league, no_scores):
    fields, checks = _reviewed(_card({hole: 4 for hole in range(1, 19)}, found=dict(READER_COUNTS)))
    assert "gross" not in fields and _mismatches(checks) == []


def test_18_holes_with_matching_gross_have_no_hole_total_mismatch(league, no_scores):
    fields, checks = _reviewed(_card({hole: 5 for hole in range(1, 19)}, found={"gross": 90}))
    assert fields["gross"] == 90 and _mismatches(checks) == []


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


# ---------------------------------------------------------------- decisions and the Save-equivalent write-back

from datetime import date  # noqa: E402

FIELDS = {"date": date(2026, 6, 23), "venue": "  Course A  ", "net": 2, "gross": 90, "stableford": 33,
          "eagles": 0, "birdies": 2, "pars": 8, "bogeys": 6, "double_bogeys_or_worse": 2}


def _waiting(league_fixture, writes):
    store = sw.InMemorySubmissionStore()
    app = sw.build_graph(store, checkpointer=InMemorySaver(), read=FakeRead(_readable(gross=9)),
                         write=lambda *args: writes.append(args))
    return store, app, _submit(store, app)


@pytest.mark.parametrize("fields", [
    {k: v for k, v in FIELDS.items() if k != "venue"},
    {**FIELDS, "bogeys": 7},           # counts total 19
    {**FIELDS, "pars": "many"},
])
def test_decide_approve_requires_all_ten_fields_and_counts_at_most_18(league, no_scores, fields):
    writes = []
    store, app, submission = _waiting(league, writes)
    assert sw.decide(app, store, submission.id, action="approve", fields=fields, admin="Admin") == "invalid"
    assert writes == [] and store.get(submission.id).status == "pending"
    assert sw.review(app, submission.id) is not None


def test_decide_approve_writes_and_marks_approved(league, no_scores):
    writes = []
    store, app, submission = _waiting(league, writes)
    assert sw.decide(app, store, submission.id, action="approve", fields=FIELDS, admin="Admin") == "approved"
    assert len(writes) == 1
    written_submission, written_fields, image, admin = writes[0]
    assert written_submission.id == submission.id and image == b"jpeg" and admin == "Admin"
    assert written_fields["gross"] == 90
    assert store.get(submission.id).status == "approved"
    assert sw.review(app, submission.id) is None


def test_decide_reject_records_admin_time_and_reason(league, no_scores):
    writes = []
    store, app, submission = _waiting(league, writes)
    assert sw.decide(app, store, submission.id, action="reject", fields=None, admin="Admin", reason="blurry") == "rejected"
    decided = store.get(submission.id)
    assert (decided.status, decided.decided_by, decided.reason) == ("rejected", "Admin", "blurry")
    assert decided.decided_at is not None and writes == []


def test_decide_refuses_non_waiting_submission(league, no_scores):
    writes = []
    store, app, submission = _waiting(league, writes)
    never_invoked = _submit(store, None)
    assert sw.decide(app, store, never_invoked.id, action="approve", fields=FIELDS, admin="A") == "not_waiting"
    assert sw.decide(app, store, submission.id, action="approve", fields=FIELDS, admin="A") == "approved"
    assert sw.decide(app, store, submission.id, action="reject", fields=None, admin="B", reason="x") == "not_waiting"
    assert sw.decide(app, store, "unknown", action="reject", fields=None, admin="B") == "not_waiting"
    assert store.get(submission.id).status == "approved" and len(writes) == 1


def test_decide_rejects_unknown_action(league, no_scores):
    store, app, submission = _waiting(league, [])
    assert sw.decide(app, store, submission.id, action="maybe", fields=FIELDS, admin="A") == "invalid"


def _fixed_submission(game=3, created_at=datetime(2026, 6, 23, 10, 11, 12, tzinfo=timezone.utc), file_name="card.JPG"):
    return sw.Submission(id="20260623101112-abcdef12", player="Neo", tournament=TOURNAMENT, game=game,
                         mime_type="image/jpeg", file_name=file_name, status="pending", created_at=created_at)


def test_score_row_matches_save_mapping():
    row = sw.score_row(_fixed_submission(), FIELDS, "Admin")
    assert list(row) == ["Player", "Tournament", "Game", "Game_No", "Date", "Venue", "Net_Score", "Gross_Score",
                         "Stableford", "Eagles", "Birdies", "Pars", "Bogeys", "Double_Bogeys", "Updated_At",
                         "Updated_By"]
    assert row["Game"] == "Game 3" and row["Game_No"] == 3 and row["Date"] == "2026-06-23"
    assert row["Venue"] == "Course A" and row["Gross_Score"] == 90 and row["Double_Bogeys"] == 2
    assert row["Updated_By"] == "Admin" and re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", row["Updated_At"])
    assert sw.score_row(_fixed_submission(), {**FIELDS, "date": "2026-06-24"}, "A")["Date"] == "2026-06-24"


def test_write_approved_score_replaces_existing_row_and_is_idempotent(monkeypatch):
    other = {"Player": "Jacky", "Tournament": TOURNAMENT, "Game": "Game 1", "Gross_Score": 85}
    old = {"Player": "Neo", "Tournament": TOURNAMENT, "Game": "Game 1", "Gross_Score": 99}
    saved, uploads = [], []
    monkeypatch.setattr(data, "load_scores", lambda: saved[-1] if saved else pd.DataFrame([other, old]))
    monkeypatch.setattr(data, "save_scores", lambda df: saved.append(df.copy()))
    monkeypatch.setattr(data, "github_upload_image", lambda image, name: uploads.append((image, name)) or True)
    submission = _fixed_submission(game=1)
    sw.write_approved_score(submission, FIELDS, b"img", "Admin")
    sw.write_approved_score(submission, FIELDS, b"img", "Admin")
    final = saved[-1]
    neo = final[(final["Player"] == "Neo") & (final["Game"] == "Game 1")]
    assert len(neo) == 1 and int(neo.iloc[0]["Gross_Score"]) == 90
    assert len(final[final["Player"] == "Jacky"]) == 1
    assert uploads[0] == uploads[1] == (b"img", "league_2026个人联赛_Game_1_Neo_20260623101112.jpg")


def test_upload_name_matches_saved_card_lookup(tmp_path):
    name = sw._upload_name(_fixed_submission(game=5))
    (tmp_path / name).write_bytes(b"x")
    found = league_scorecard.find_saved_scorecard(TOURNAMENT, "Game 5", "Neo", directory=str(tmp_path))
    assert found is not None and found.filename == name


# ---------------------------------------------------------------- open_workflow (fakes; real Postgres in the _postgres module)

ENABLED = {"GCO_CHECKPOINT_DB_URL": "postgresql://db", "LEAGUE_UPLOAD_CODE": "-".join(("c", "d"))}


@pytest.mark.parametrize("values", [{}, {"LEAGUE_UPLOAD_CODE": "c"}, {"GCO_CHECKPOINT_DB_URL": "postgresql://db"}])
def test_open_workflow_returns_none_and_makes_no_connection_when_disabled(monkeypatch, values):
    _settings(monkeypatch, values)

    def no_pool(*args, **kwargs):
        raise AssertionError("must not connect")
    monkeypatch.setattr(sw, "ConnectionPool", no_pool)
    assert sw.open_workflow() is None


def test_open_workflow_builds_postgres_workflow_when_enabled(monkeypatch):
    _settings(monkeypatch, ENABLED)
    calls = []

    class Pool:
        def __init__(self, url, **kwargs):
            calls.append(("pool", url, kwargs["min_size"], kwargs["max_size"], kwargs["kwargs"]["prepare_threshold"]))

    class Saver:
        def __init__(self, pool):
            calls.append(("saver", type(pool).__name__))

        def setup(self):
            calls.append(("saver.setup",))

    class Store:
        def __init__(self, pool):
            calls.append(("store", type(pool).__name__))

        def setup(self):
            calls.append(("store.setup",))

    sentinel = object()
    monkeypatch.setattr(sw, "ConnectionPool", Pool)
    monkeypatch.setattr(sw, "PostgresSaver", Saver)
    monkeypatch.setattr(sw, "PostgresSubmissionStore", Store)
    monkeypatch.setattr(sw, "build_graph", lambda store, checkpointer: sentinel)
    workflow = sw.open_workflow()
    assert workflow.app is sentinel and isinstance(workflow.store, Store) and workflow.unavailable_reason == ""
    assert calls[0] == ("pool", "postgresql://db", 1, 2, 0)
    assert ("saver.setup",) in calls and ("store.setup",) in calls


def test_open_workflow_returns_unavailable_reason_on_connection_failure(monkeypatch):
    _settings(monkeypatch, ENABLED)

    def down(*args, **kwargs):
        raise RuntimeError("down")
    monkeypatch.setattr(sw, "ConnectionPool", down)
    workflow = sw.open_workflow()
    assert workflow.app is None and workflow.store is None and "down" in workflow.unavailable_reason


def test_open_workflow_closes_pool_when_setup_fails(monkeypatch):
    _settings(monkeypatch, ENABLED)
    closed = []

    class Pool:
        def __init__(self, *args, **kwargs):
            pass

        def close(self):
            closed.append(True)

    class Saver:
        def __init__(self, pool):
            pass

        def setup(self):
            raise RuntimeError("no permission")

    monkeypatch.setattr(sw, "ConnectionPool", Pool)
    monkeypatch.setattr(sw, "PostgresSaver", Saver)
    workflow = sw.open_workflow()
    assert "no permission" in workflow.unavailable_reason and closed == [True]


# ---------------------------------------------------------------- review follow-up: a failed write never loses scores

def test_write_approved_score_does_not_save_when_scores_cannot_be_read(monkeypatch):
    saved = []

    def broken():
        raise OSError("scores.csv unreadable")
    monkeypatch.setattr(data, "load_scores", broken)
    monkeypatch.setattr(data, "save_scores", lambda df: saved.append(df))
    monkeypatch.setattr(data, "github_upload_image", lambda *a: saved.append("upload"))
    with pytest.raises(OSError):
        sw.write_approved_score(_fixed_submission(game=1), FIELDS, b"img", "Admin")
    assert saved == []


def test_failed_write_keeps_pending_and_approve_again_retries(league, no_scores):
    attempts = []

    def flaky_write(submission, fields, image, admin):
        attempts.append(fields["gross"])
        if len(attempts) == 1:
            raise OSError("GitHub down")
    store = sw.InMemorySubmissionStore()
    app = sw.build_graph(store, checkpointer=InMemorySaver(), read=FakeRead(_readable(gross=9)), write=flaky_write)
    submission = _submit(store, app)
    assert sw.decide(app, store, submission.id, action="approve", fields=FIELDS, admin="A") == "failed"
    assert store.get(submission.id).status == "pending"
    payload = sw.review(app, submission.id)
    assert any(c["type"] == "write_failed" for c in payload["checks"])
    assert sw.decide(app, store, submission.id, action="approve", fields={**FIELDS, "gross": 91}, admin="B") == "approved"
    assert attempts == [90, 91]
    assert (store.get(submission.id).status, store.get(submission.id).decided_by) == ("approved", "B")
    assert sw.review(app, submission.id) is None


def test_failed_write_can_still_be_rejected(league, no_scores):
    def failing_write(*args):
        raise OSError("GitHub down")
    store = sw.InMemorySubmissionStore()
    app = sw.build_graph(store, checkpointer=InMemorySaver(), read=FakeRead(_readable(gross=9)), write=failing_write)
    submission = _submit(store, app)
    assert sw.decide(app, store, submission.id, action="approve", fields=FIELDS, admin="A") == "failed"
    assert sw.decide(app, store, submission.id, action="reject", fields=None, admin="A", reason="give up") == "rejected"
    assert store.get(submission.id).reason == "give up"


def test_write_back_skips_a_submission_already_decided(league, no_scores):
    writes = []
    store = sw.InMemorySubmissionStore()
    app = sw.build_graph(store, checkpointer=InMemorySaver(), read=FakeRead(_readable(gross=9)),
                         write=lambda *a: writes.append(a))
    submission = _submit(store, app)
    store.decide(submission.id, "rejected", "Other admin", "dup")   # decided elsewhere meanwhile
    from langgraph.types import Command
    app.invoke(Command(resume={"action": "approve", "fields": FIELDS, "admin": "A", "reason": ""}),
               sw._thread_config(submission.id))
    assert writes == [] and store.get(submission.id).status == "rejected"

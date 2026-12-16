"""Scorecard approval, piece 3: admins review submitted scorecards on the League page (AppTest, no database)."""
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

import scorecard_workflow

PAGE_PATH = Path(__file__).resolve().parent.parent / "pages" / "3_🏆_League.py"
ADMIN_TOKEN = "-".join(("review", "admin"))
TOURNAMENT = "2026个人联赛"
PNG = (  # a real 1x1 PNG, as in tests/test_scorecard_lab.py
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\r\xefF\xb8\x00\x00\x00\x00IEND\xaeB`\x82"
)


class FakeStore:
    def __init__(self, submissions=(), images=None):
        self.submissions = {s.id: s for s in submissions}
        self.images = dict(images or {})

    def list(self, status=None, player=None):
        found = [s for s in self.submissions.values()
                 if (status is None or s.status == status) and (player is None or s.player == player)]
        return sorted(found, key=lambda s: s.created_at, reverse=True)

    def get(self, id):
        return self.submissions.get(id)

    def image(self, id):
        return self.images.get(id)

    def set(self, id, **changes):
        from dataclasses import replace
        self.submissions[id] = replace(self.submissions[id], **changes)


def _submission(id_="s1", player="Neo", game=3, status="pending", decided_by=None, reason=""):
    return scorecard_workflow.Submission(
        id=id_, player=player, tournament=TOURNAMENT, game=game, mime_type="image/png", file_name="c.png",
        status=status, created_at=datetime(2026, 6, 23, 10, 11, 12, tzinfo=timezone.utc),
        decided_by=decided_by, reason=reason)


def _review(players=None, checks=None, submission_id="s1"):
    if players is None:
        players = [{"index": 0, "label": "Neo", "found_fields": {}, "hole_scores": {1: 4, 2: 5},
                    "fields": {"gross": 36}}]
    return {"submission_id": submission_id, "read": {"players": players, "pars": {1: 4, 2: 4}},
            "checks": checks if checks is not None else []}


@pytest.fixture
def review_page(monkeypatch):
    """The League page as an admin, with the workflow and the check renderer patched per test."""
    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    import streamlit
    from streamlit.runtime.pages_manager import PagesManager

    import data
    import scorecard_check

    monkeypatch.setattr(PagesManager, "uses_pages_directory", None)  # as in the other League page tests
    monkeypatch.setattr(data, "PLAYERS", ["Neo", "Trinity"])
    calls = {"checks": [], "images": [], "decide": []}
    original_check = scorecard_check.render_scorecard_check
    monkeypatch.setattr(scorecard_check, "render_scorecard_check",
                        lambda st, *args: calls["checks"].append(args) or original_check(st, *args))
    original_image = streamlit.image
    monkeypatch.setattr(streamlit, "image", lambda image, *a, **k: calls["images"].append(image) or original_image(image, *a, **k))
    streamlit.cache_resource.clear()

    def start(enabled=True, workflow=None, review=None, session=None):
        monkeypatch.setattr(scorecard_workflow, "workflow_enabled", lambda: enabled)
        if workflow is None:
            def no_open():
                raise AssertionError("open_workflow must not be called")
            monkeypatch.setattr(scorecard_workflow, "open_workflow", no_open)
        else:
            monkeypatch.setattr(scorecard_workflow, "open_workflow", lambda: workflow)
        monkeypatch.setattr(scorecard_workflow, "review", lambda app, submission_id: review)
        at = AppTest.from_file(str(PAGE_PATH), default_timeout=60)
        at.secrets["ADMIN_TOKEN"] = ADMIN_TOKEN
        at.query_params["admin"] = ADMIN_TOKEN
        for key, value in (session or {}).items():
            at.session_state[key] = value
        return at.run()

    start.calls = calls
    yield start
    streamlit.cache_resource.clear()


def _workflow(store, reason=""):
    return SimpleNamespace(app=object(), store=store, unavailable_reason=reason)


def _expander_labels(at):
    return [e.label for e in at.expander]


def _keys(at, kind):
    return {w.key for w in getattr(at, kind)}


def test_feature_off_does_not_open_workflow_or_render_review_expander(review_page):
    at = review_page(enabled=False)
    assert not at.exception
    assert not [label for label in _expander_labels(at) if "Pending scorecards" in label]
    assert any("Record / Edit Scores" in label for label in _expander_labels(at))


def test_unavailable_workflow_renders_one_info_and_keeps_admin_score_expander(review_page):
    at = review_page(workflow=_workflow(FakeStore(), reason="database paused"))
    assert not at.exception
    assert len([i for i in at.info if "database paused" in i.value]) == 1
    assert not [label for label in _expander_labels(at) if "Pending scorecards" in label]
    assert any("Record / Edit Scores" in label for label in _expander_labels(at))


def test_empty_pending_queue_renders_zero_expander_and_empty_state(review_page):
    at = review_page(workflow=_workflow(FakeStore()))
    assert not at.exception
    assert "🗂️ 待审核计分卡 Pending scorecards (0)" in _expander_labels(at)
    assert any("No pending scorecards" in c.value for c in at.caption)
    assert "_gco_review_submission" not in _keys(at, "selectbox")


def test_pending_queue_renders_picker_image_check_and_warnings(review_page):
    store = FakeStore([_submission()], {"s1": PNG})
    at = review_page(workflow=_workflow(store),
                     review=_review(checks=[{"type": "existing_score", "message": "Approval will replace the existing score"}]))
    assert not at.exception
    labels = _expander_labels(at)
    assert "🗂️ 待审核计分卡 Pending scorecards (1)" in labels
    assert labels.index("🗂️ 待审核计分卡 Pending scorecards (1)") < next(
        i for i, label in enumerate(labels) if "Record / Edit Scores" in label)
    picker = at.selectbox(key="_gco_review_submission")
    assert picker.options == ["Neo · 2026个人联赛 · Game 3 · 2026-06-23 10:11"] and picker.value == "s1"
    assert PNG in review_page.calls["images"]
    assert review_page.calls["checks"][-1] == ("Neo", {"Par": {1: 4, 2: 4}}, {"Score": {1: 4, 2: 5}}, {"Score": 36})
    assert any("replace the existing score" in w.value for w in at.warning)


def test_picker_picks_nobody_when_no_label_matches_then_admin_chooses(review_page):
    players = [{"index": 0, "label": "王", "hole_scores": {1: 5}, "fields": {"gross": 93}},
               {"index": 1, "label": "李杨", "hole_scores": {1: 4}, "fields": {"gross": 88}}]
    at = review_page(workflow=_workflow(FakeStore([_submission(player="Trinity")], {"s1": PNG})),
                     review=_review(players=players))
    picker = at.selectbox(key="_gco_review_card_player_s1")
    assert picker.value is None and review_page.calls["checks"] == []
    assert at.number_input(key="_gco_review_gross_s1_none").value == 72  # nobody else's scores prefilled
    picker.set_value(1).run()
    assert not at.exception and review_page.calls["checks"][-1][0] == "李杨"
    assert at.number_input(key="_gco_review_gross_s1_1").value == 88


def test_same_round_twice_in_one_minute_are_both_offered(review_page):
    store = FakeStore([_submission("s1"), _submission("s2")])
    at = review_page(workflow=_workflow(store), review=_review(players=[]))
    assert not at.exception
    assert len(at.selectbox(key="_gco_review_submission").options) == 2
    assert "🗂️ 待审核计分卡 Pending scorecards (2)" in _expander_labels(at)


def test_pending_submission_without_image_still_renders_check_and_warnings(review_page):
    at = review_page(workflow=_workflow(FakeStore([_submission()])),
                     review=_review(checks=[{"type": "hole_total_mismatch", "player": "Neo", "holes": 9, "gross": 10}]))
    assert not at.exception
    assert PNG not in review_page.calls["images"]
    assert len(review_page.calls["checks"]) >= 1
    assert any("holes add up to 9" in w.value for w in at.warning)


# ---------------------------------------------------------------- the review form's prefill

from datetime import date  # noqa: E402


def _with_scores(monkeypatch, *rows, player="Neo"):
    import data
    base = data.load_scores()
    extra = pd.DataFrame([{"Tournament": TOURNAMENT, "Player": player, "Game": "Game 3", "Game_No": 3, **row}
                          for row in rows])
    monkeypatch.setattr(data, "load_scores", lambda: pd.concat([base, extra], ignore_index=True))


def _form(at, field, suffix="s1_0"):
    kind = "date_input" if field == "date" else "text_input" if field == "venue" else "number_input"
    return getattr(at, kind)(key=f"_gco_review_{field}_{suffix}").value


COUNTS = ("eagles", "birdies", "pars", "bogeys", "double_bogeys_or_worse")


def test_form_defaults_fill_net_gross_stableford_and_zero_counts(review_page):
    # Trinity has no saved rounds (the real scores have Neo's Game 3).
    at = review_page(workflow=_workflow(FakeStore([_submission(player="Trinity")])), review=_review(players=[]))
    assert not at.exception
    suffix = "s1_none"
    assert _form(at, "date", suffix) == date.today() and _form(at, "venue", suffix) == ""
    assert (_form(at, "net", suffix), _form(at, "gross", suffix), _form(at, "stableford", suffix)) == (0, 72, 36)
    assert all(_form(at, key, suffix) == 0 for key in COUNTS)


def test_read_fields_override_existing_score(review_page, monkeypatch):
    _with_scores(monkeypatch, {"Gross_Score": 80, "Net_Score": 70, "Stableford": 40, "Eagles": 1, "Birdies": 2,
                               "Pars": 9, "Bogeys": 5, "Double_Bogeys": 1, "Date": "2026-05-01", "Venue": "Old Course"})
    players = [{"index": 0, "label": "Neo", "hole_scores": {}, "fields": {"gross": 41, "net": 33, "date": "2026-06-21"}}]
    at = review_page(workflow=_workflow(FakeStore([_submission()])), review=_review(players=players))
    assert not at.exception
    assert (_form(at, "gross"), _form(at, "net"), _form(at, "stableford")) == (41, 33, 40)
    assert _form(at, "date") == date(2026, 6, 21) and _form(at, "venue") == "Old Course"
    assert (_form(at, "eagles"), _form(at, "pars")) == (1, 9)


def test_existing_score_maps_to_form_fields(review_page, monkeypatch):
    _with_scores(monkeypatch, {"Date": "2026-06-23", "Venue": "Test Course", "Net_Score": 34, "Gross_Score": 70,
                               "Stableford": 38, "Eagles": 1, "Birdies": 2, "Pars": 10, "Bogeys": 4, "Double_Bogeys": 1})
    at = review_page(workflow=_workflow(FakeStore([_submission()])), review=_review(players=[]))
    s = "s1_none"
    assert _form(at, "date", s) == date(2026, 6, 23) and _form(at, "venue", s) == "Test Course"
    assert [_form(at, k, s) for k in ("net", "gross", "stableford", *COUNTS)] == [34, 70, 38, 1, 2, 10, 4, 1]


def test_placeholder_existing_score_is_ignored_and_defaults_used(review_page, monkeypatch):
    _with_scores(monkeypatch, {"Gross_Score": 0, "Net_Score": 5, "Stableford": 9, "Venue": "Placeholder"},
                 player="Trinity")
    at = review_page(workflow=_workflow(FakeStore([_submission(player="Trinity")])), review=_review(players=[]))
    s = "s1_none"
    assert (_form(at, "net", s), _form(at, "gross", s), _form(at, "stableford", s)) == (0, 72, 36)
    assert _form(at, "venue", s) == ""


# Data safety piece 3: the five counts prefill as one group, from the card if it has any, else the saved round.
SAVED_COUNT_COLUMNS = ("Eagles", "Birdies", "Pars", "Bogeys", "Double_Bogeys")


def _saved_round(counts, **extra):
    return {"Gross_Score": 90, "Net_Score": 20, "Stableford": 30, **dict(zip(SAVED_COUNT_COLUMNS, counts)), **extra}


def _picked(fields, label="Neo"):
    return _review(players=[{"index": 0, "label": label, "hole_scores": {}, "fields": fields}])


def _form_counts(at, suffix="s1_0"):
    return [_form(at, key, suffix) for key in COUNTS]


def test_review_form_prefills_picked_counts_as_a_group(review_page, monkeypatch):
    _with_scores(monkeypatch, _saved_round([0, 0, 0, 18, 0]))
    card = {"gross": 90, "birdies": None, "pars": 10, "double_bogeys_or_worse": 8}
    at = review_page(workflow=_workflow(FakeStore([_submission()])), review=_picked(card))
    assert not at.exception
    assert _form_counts(at) == [0, 0, 10, 0, 8] and sum(_form_counts(at)) == 18


def test_review_form_prefills_saved_counts_when_card_has_no_counts(review_page, monkeypatch):
    _with_scores(monkeypatch, _saved_round([1, None, 3, 4, 5]))
    at = review_page(workflow=_workflow(FakeStore([_submission()])), review=_picked({"gross": 41}))
    assert not at.exception
    assert _form_counts(at) == [1, 0, 3, 4, 5] and _form(at, "gross") == 41


def test_review_form_defaults_counts_to_zero_when_neither_has_them(review_page):
    # Trinity has no saved rounds (the real scores have Neo's Game 3).
    at = review_page(workflow=_workflow(FakeStore([_submission(player="Trinity")])),
                     review=_picked({"gross": 41}, label="Trinity"))
    assert not at.exception
    assert _form_counts(at) == [0, 0, 0, 0, 0]


def test_review_form_picked_zero_count_still_uses_picked_group(review_page, monkeypatch):
    _with_scores(monkeypatch, _saved_round([1, 2, 3, 4, 5]))
    at = review_page(workflow=_workflow(FakeStore([_submission()])), review=_picked({"pars": 0}))
    assert not at.exception
    assert _form_counts(at) == [0, 0, 0, 0, 0]


def test_review_form_non_count_fields_keep_field_by_field_order(review_page, monkeypatch):
    saved = _saved_round([0, 0, 0, 18, 0], Venue="Old Course", Net_Score=33, Stableford=None, Gross_Score=80)
    _with_scores(monkeypatch, saved)
    at = review_page(workflow=_workflow(FakeStore([_submission()])),
                     review=_picked({"date": "2026-06-21", "pars": 18}))
    assert not at.exception
    assert _form(at, "date") == date(2026, 6, 21) and _form(at, "venue") == "Old Course"
    assert (_form(at, "net"), _form(at, "gross"), _form(at, "stableford")) == (33, 80, 36)
    assert _form_counts(at) == [0, 0, 18, 0, 0]


def test_no_image_still_renders_form_with_warnings(review_page):
    at = review_page(workflow=_workflow(FakeStore([_submission()])),
                     review=_review(checks=[{"type": "no_players", "message": "No players were read"}]))
    assert not at.exception
    assert len([w for w in at.warning if "No players were read" in w.value]) == 1
    assert _form(at, "gross") == 36
    assert any("Approve" in b.label for b in at.button) and any("Reject" in b.label for b in at.button)


# ---------------------------------------------------------------- approve and reject

def _decide_recorder(monkeypatch, store, outcomes):
    """Patch scorecard_workflow.decide: record each call, apply the next outcome to the store, return it."""
    calls = []

    def fake(app, store_, submission_id, *, action, fields, admin, reason=""):
        calls.append({"id": submission_id, "action": action, "fields": fields, "admin": admin, "reason": reason})
        outcome, changes = outcomes[min(len(calls), len(outcomes)) - 1]
        if changes:
            store.set(submission_id, **changes)
        return outcome
    monkeypatch.setattr(scorecard_workflow, "decide", fake)
    return calls


def _click(at, label):
    """Click a form button; values set on the form's widgets beforehand go with this submit (one run)."""
    next(b for b in at.button if label in b.label).click().run()


def _buttons(at):
    return [b.label for b in at.button]


def test_approve_calls_decide_with_form_values_and_flashes_outcome(review_page, monkeypatch):
    import auth
    monkeypatch.setattr(auth, "get_admin_name", lambda: "Alice")
    store = FakeStore([_submission()])
    calls = _decide_recorder(monkeypatch, store, [("approved", {"status": "approved", "decided_by": "Alice"})])
    at = review_page(workflow=_workflow(store), review=_review())
    at.number_input(key="_gco_review_gross_s1_0").set_value(41)
    _click(at, "Approve")
    assert not at.exception
    assert len(calls) == 1 and calls[0]["action"] == "approve" and calls[0]["fields"]["gross"] == 41
    assert set(calls[0]["fields"]) == {"date", "venue", "net", "gross", "stableford", "eagles", "birdies", "pars",
                                       "bogeys", "double_bogeys_or_worse"}
    assert calls[0]["admin"] == "Alice" and calls[0]["reason"] == ""
    assert any("Approved" in s.value for s in at.success)
    assert "🗂️ 待审核计分卡 Pending scorecards (0)" in _expander_labels(at)


def test_approve_does_not_call_page_score_writes_or_upload(review_page, monkeypatch):
    import data

    def forbidden(*args, **kwargs):
        raise AssertionError("the page must leave writing to scorecard_workflow.decide")
    store = FakeStore([_submission()])
    _decide_recorder(monkeypatch, store, [("approved", {"status": "approved"})])
    at = review_page(workflow=_workflow(store), review=_review())
    for name in ("save_scores", "github_upload_image"):
        monkeypatch.setattr(data, name, forbidden)
    for name in ("score_row", "upsert_score", "write_approved_score"):
        monkeypatch.setattr(scorecard_workflow, name, forbidden)
    _click(at, "Approve")
    assert not at.exception and any("Approved" in s.value for s in at.success)


def test_failed_approval_keeps_pending_and_second_approve_retries(review_page, monkeypatch):
    store = FakeStore([_submission()])
    calls = _decide_recorder(monkeypatch, store, [("failed", None), ("approved", {"status": "approved"})])
    at = review_page(workflow=_workflow(store), review=_review())
    _click(at, "Approve")
    assert not at.exception and any("could not be saved" in e.value for e in at.error)
    assert store.get("s1").status == "pending" and any("Approve" in label for label in _buttons(at))
    _click(at, "Approve")
    assert [c["id"] for c in calls] == ["s1", "s1"] and store.get("s1").status == "approved"
    assert any("Approved" in s.value for s in at.success)


def test_invalid_outcome_flashes_warning_and_keeps_pending(review_page, monkeypatch):
    store = FakeStore([_submission()])
    _decide_recorder(monkeypatch, store, [("invalid", None)])
    at = review_page(workflow=_workflow(store), review=_review())
    _click(at, "Approve")
    assert not at.exception
    assert any("invalid" in w.value for w in at.warning)
    assert store.get("s1").status == "pending" and any("Approve" in label for label in _buttons(at))


def test_reject_requires_non_blank_reason_without_calling_decide(review_page, monkeypatch):
    store = FakeStore([_submission()])
    calls = _decide_recorder(monkeypatch, store, [("rejected", {"status": "rejected"})])
    at = review_page(workflow=_workflow(store), review=_review())
    at.text_input(key="_gco_review_reason_s1").input("   ")
    _click(at, "Reject")
    assert calls == [] and store.get("s1").status == "pending"
    assert any("reason to reject" in e.value for e in at.error)


def test_reject_calls_decide_with_trimmed_reason_and_empty_fields(review_page, monkeypatch):
    import auth
    monkeypatch.setattr(auth, "get_admin_name", lambda: "Alice")
    store = FakeStore([_submission()])
    calls = _decide_recorder(monkeypatch, store, [("rejected", {"status": "rejected", "decided_by": "Alice",
                                                                "reason": "bad card"})])
    at = review_page(workflow=_workflow(store), review=_review())
    at.text_input(key="_gco_review_reason_s1").input("  bad card  ")
    _click(at, "Reject")
    assert not at.exception
    assert calls == [{"id": "s1", "action": "reject", "fields": {}, "admin": "Alice", "reason": "bad card"}]
    assert any("Rejected" in s.value for s in at.success)
    assert "🗂️ 待审核计分卡 Pending scorecards (0)" in _expander_labels(at)
    assert any("bad card" in m.value and "rejected" in m.value for m in at.markdown)


def test_not_waiting_shows_existing_decision_and_no_controls(review_page, monkeypatch):
    store = FakeStore([_submission()])
    _decide_recorder(monkeypatch, store, [("not_waiting", {"status": "approved", "decided_by": "Bob",
                                                           "reason": "already done"})])
    at = review_page(workflow=_workflow(store), review=_review())
    _click(at, "Approve")
    assert not at.exception and not at.error
    assert any("already decided" in i.value for i in at.info)
    assert any("approved" in m.value and "Bob" in m.value and "already done" in m.value for m in at.markdown)
    assert not any("Approve" in label or "Reject" in label for label in _buttons(at))


def test_already_decided_submission_shows_status_and_no_controls(review_page):
    store = FakeStore([_submission(status="approved", decided_by="Bob", reason="already done")])
    at = review_page(workflow=_workflow(store), review=_review(), session={"_gco_review_last_id": "s1"})
    assert not at.exception
    assert any("approved" in m.value and "Bob" in m.value for m in at.markdown)
    assert not any("No pending scorecards" in c.value for c in at.caption)
    assert not any("Approve" in label or "Reject" in label for label in _buttons(at))


# ---------------------------------------------------------------- the README

def test_readme_documents_scorecard_submissions():
    readme = (PAGE_PATH.parent.parent / "README.md").read_text(encoding="utf-8")
    section = readme.split("## Scorecard submissions", 1)[1].split("\n## ", 1)[0]
    for part in ("GCO_CHECKPOINT_DB_URL", "LEAGUE_UPLOAD_CODE", "session pooler", "Players", "Admins", "paused",
                 "only disables this feature", "Approve", "Reject"):
        assert part in section, part


# ---------------------------------------------------------------- end to end: the page through the real workflow

def test_approve_through_the_real_workflow_writes_the_save_row(review_page, monkeypatch):
    """No stub for decide: the real LangGraph graph (in-memory) and write-back, with GitHub calls recorded."""
    import data
    import league_scorecard
    from langgraph.checkpoint.memory import InMemorySaver

    monkeypatch.setattr(league_scorecard, "normalize_mime_type", lambda mime, image: "image/png")
    store = scorecard_workflow.InMemorySubmissionStore()
    read = lambda image, mime: league_scorecard.LeagueScorecardPlayersResult(  # noqa: E731
        players=[league_scorecard.ScorecardPlayerEntry(0, "Trinity", {"gross": 9, "date": "2026-06-21"}, {1: 4, 2: 5})],
        pars={1: 4, 2: 4})
    app = scorecard_workflow.build_graph(store, checkpointer=InMemorySaver(), read=read)
    submission = scorecard_workflow.submit_scorecard(app, store, player="Trinity", tournament=TOURNAMENT, game=2,
                                                     image_bytes=PNG, mime_type="image/png", file_name="card.png")
    saved, uploads = [], []
    monkeypatch.setattr(data, "save_scores", lambda df: saved.append(df.copy()))
    monkeypatch.setattr(data, "github_upload_image", lambda image, name: uploads.append(name) or True)

    real_review = scorecard_workflow.review
    at = review_page(workflow=SimpleNamespace(app=app, store=store, unavailable_reason=""))
    monkeypatch.setattr(scorecard_workflow, "review", real_review)
    at.run()
    suffix = f"{submission.id}_0"
    assert at.number_input(key=f"_gco_review_gross_{suffix}").value == 9
    at.number_input(key=f"_gco_review_gross_{suffix}").set_value(90)
    at.text_input(key=f"_gco_review_venue_{suffix}").input("Test Course")
    _click(at, "Approve")
    assert not at.exception
    assert store.get(submission.id).status == "approved"
    row = saved[-1][(saved[-1]["Player"] == "Trinity") & (saved[-1]["Game"] == "Game 2")].iloc[0]
    assert (row["Gross_Score"], row["Date"], row["Venue"], row["Game_No"]) == (90, "2026-06-21", "Test Course", 2)
    assert uploads == [f"league_2026个人联赛_Game_2_Trinity_{submission.created_at:%Y%m%d%H%M%S}.png"]
    assert any("Approved" in s.value for s in at.success)

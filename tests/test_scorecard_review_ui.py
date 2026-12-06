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
    assert at.selectbox(key="_gco_review_submission").options == ["Neo · 2026个人联赛 · Game 3 · 2026-06-23 10:11"]
    assert PNG in review_page.calls["images"]
    assert review_page.calls["checks"][-1] == ("Neo", {"Par": {1: 4, 2: 4}}, {"Score": {1: 4, 2: 5}}, {"Score": 36})
    assert any("replace the existing score" in w.value for w in at.warning)


def test_picker_defaults_to_first_column_when_no_label_matches_and_can_switch(review_page):
    players = [{"index": 0, "label": "王", "hole_scores": {1: 5}, "fields": {"gross": 93}},
               {"index": 1, "label": "李杨", "hole_scores": {1: 4}, "fields": {"gross": 88}}]
    at = review_page(workflow=_workflow(FakeStore([_submission()], {"s1": PNG})), review=_review(players=players))
    picker = at.selectbox(key="_gco_review_card_player_s1")
    assert picker.value == 0 and review_page.calls["checks"][-1][0] == "王"
    picker.set_value(1).run()
    assert not at.exception and review_page.calls["checks"][-1][0] == "李杨"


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


def test_no_image_still_renders_form_with_warnings(review_page):
    at = review_page(workflow=_workflow(FakeStore([_submission()])),
                     review=_review(checks=[{"type": "no_players", "message": "No players were read"}]))
    assert not at.exception
    assert len([w for w in at.warning if "No players were read" in w.value]) == 1
    assert _form(at, "gross") == 36
    assert any("Approve" in b.label for b in at.button) and any("Reject" in b.label for b in at.button)

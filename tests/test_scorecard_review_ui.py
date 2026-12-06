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

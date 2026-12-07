"""Scorecard approval, piece 2: players submit a scorecard on the League page (AppTest, no database)."""
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

import scorecard_workflow

PAGE_PATH = Path(__file__).resolve().parent.parent / "pages" / "3_🏆_League.py"
SUBMIT_HEADING = "提交记分卡 Submit your scorecard"


class FakeStore:
    def __init__(self, submissions=None):
        self.submissions = list(submissions or [])
        self.list_calls = []

    def list(self, status=None, player=None):
        self.list_calls.append((status, player))
        return [s for s in self.submissions if player is None or s.player == player]


def _available(store=None):
    return SimpleNamespace(app=object(), store=store or FakeStore(), unavailable_reason="")


@pytest.fixture
def league_page(monkeypatch):
    """Run the League page as a visitor, with the workflow's entry points patched per test."""
    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    import streamlit
    from streamlit.runtime.pages_manager import PagesManager

    monkeypatch.setattr(PagesManager, "uses_pages_directory", None)  # as in the other League page tests
    streamlit.cache_resource.clear()

    def start(enabled=True, workflow=None, code_ok=None, session=None):
        monkeypatch.setattr(scorecard_workflow, "workflow_enabled", lambda: enabled)
        if workflow is None:
            def no_open():
                raise AssertionError("open_workflow must not be called")
            monkeypatch.setattr(scorecard_workflow, "open_workflow", no_open)
        else:
            monkeypatch.setattr(scorecard_workflow, "open_workflow", workflow if callable(workflow) else lambda: workflow)
        if code_ok is not None:
            monkeypatch.setattr(scorecard_workflow, "upload_code_matches", lambda code: code_ok)
        at = AppTest.from_file(str(PAGE_PATH), default_timeout=60)
        for key, value in (session or {}).items():
            at.session_state[key] = value
        return at.run()

    yield start
    streamlit.cache_resource.clear()


def _headings(at):
    return [m.value for m in at.markdown if SUBMIT_HEADING in m.value]


def _keys(at, kind):
    return {w.key for w in getattr(at, kind)}


def test_feature_off_renders_no_section_and_does_not_open_workflow(league_page):
    at = league_page(enabled=False)
    assert not at.exception
    assert _headings(at) == []
    assert "_gco_upload_code" not in _keys(at, "text_input")
    assert "_gco_submit_scorecard" not in _keys(at, "button")


def test_unavailable_workflow_renders_only_one_info_and_no_controls(league_page):
    at = league_page(workflow=SimpleNamespace(app=None, store=None, unavailable_reason="database paused"))
    assert not at.exception
    infos = [i.value for i in at.info if "database paused" in i.value]
    assert len(infos) == 1
    assert _headings(at) == []
    assert "_gco_upload_code" not in _keys(at, "text_input")


def test_wrong_code_shows_error_and_hides_form(league_page):
    at = league_page(workflow=_available(), code_ok=False)
    assert _headings(at)
    at.text_input(key="_gco_upload_code").input("bad-code").run()
    assert not at.exception
    assert [e.value for e in at.error if "league code" in e.value]
    assert "_gco_submit_player" not in _keys(at, "selectbox")
    assert "_gco_submit_scorecard" not in _keys(at, "button")


def test_correct_code_sets_session_state_and_hides_the_code_box(league_page):
    at = league_page(workflow=_available(), code_ok=True)
    at.text_input(key="_gco_upload_code").input("secret").run()
    assert not at.exception
    assert at.session_state["_gco_upload_code_ok"] is True
    assert "_gco_upload_code" not in _keys(at, "text_input")


def test_open_workflow_cached_across_reruns(league_page):
    calls = []

    def counting():
        calls.append(1)
        return _available()
    at = league_page(workflow=counting)
    at.run()
    assert not at.exception and len(calls) == 1


# ---------------------------------------------------------------- the form and My submissions

TOURNAMENT = "2026个人联赛"
OK = {"_gco_upload_code_ok": True}


class FakeUpload:
    name, type = "card.jpg", "image/jpeg"

    def getvalue(self):
        return b"card-bytes"


@pytest.fixture
def small_league(monkeypatch):
    import data
    monkeypatch.setattr(data, "PLAYERS", ["Neo", "Trinity"])
    assert list(data.LEAGUE_TOURNAMENTS) == [TOURNAMENT] and data.LEAGUE_TOURNAMENTS[TOURNAMENT]["games"] == 6


def _submission(status, decided_by=None, reason="", player="Neo"):
    return scorecard_workflow.Submission(
        id=f"20260623101100-{status[:8]:0<8}", player=player, tournament=TOURNAMENT, game=1, mime_type="image/jpeg",
        file_name="c.jpg", status=status, created_at=datetime(2026, 6, 23, 10, 11, tzinfo=timezone.utc),
        decided_by=decided_by, reason=reason)


def test_correct_code_reveals_form_options(league_page, small_league):
    at = league_page(workflow=_available(), code_ok=True)
    at.text_input(key="_gco_upload_code").input("secret").run()
    assert not at.exception
    assert at.selectbox(key="_gco_submit_player").options == ["Neo", "Trinity"]
    assert at.selectbox(key="_gco_submit_tournament").options == [TOURNAMENT]
    assert at.selectbox(key="_gco_submit_game").options == [f"Game {n}" for n in range(1, 7)]
    assert "Submit" in at.button(key="_gco_submit_scorecard").label


def test_submit_calls_submit_scorecard_with_upload_and_flashes(league_page, small_league, monkeypatch):
    import streamlit
    calls = []
    monkeypatch.setattr(streamlit, "file_uploader", lambda *a, **k: FakeUpload() if k.get("key") == "_gco_submit_card" else None)
    monkeypatch.setattr(scorecard_workflow, "submit_scorecard",
                        lambda app, store, **kwargs: calls.append((app, store, kwargs)) or _submission("pending"))
    workflow = _available()
    at = league_page(workflow=workflow, session=OK)
    at.selectbox(key="_gco_submit_game").set_value(3).run()
    at.button(key="_gco_submit_scorecard").click().run()
    assert not at.exception
    assert len(calls) == 1
    app, store, kwargs = calls[0]
    assert app is workflow.app and store is workflow.store
    assert kwargs == {"player": "Neo", "tournament": TOURNAMENT, "game": 3, "image_bytes": b"card-bytes",
                      "mime_type": "image/jpeg", "file_name": "card.jpg"}
    shown = [s.value for s in at.success] + [t.value for t in at.toast]
    assert any("Submitted — waiting for admin approval" in value for value in shown)


def test_submit_shows_the_reason_when_the_card_is_refused(league_page, small_league, monkeypatch):
    import streamlit
    monkeypatch.setattr(streamlit, "file_uploader", lambda *a, **k: FakeUpload() if k.get("key") == "_gco_submit_card" else None)

    def refuse(app, store, **kwargs):
        raise ValueError("the scorecard must be an image")
    monkeypatch.setattr(scorecard_workflow, "submit_scorecard", refuse)
    at = league_page(workflow=_available(), session=OK)
    at.button(key="_gco_submit_scorecard").click().run()
    assert not at.exception
    assert [e.value for e in at.error if "must be an image" in e.value]


def test_submit_without_a_photo_asks_for_one(league_page, small_league, monkeypatch):
    called = []
    monkeypatch.setattr(scorecard_workflow, "submit_scorecard", lambda *a, **k: called.append(1))
    at = league_page(workflow=_available(), session=OK)
    at.button(key="_gco_submit_scorecard").click().run()
    assert not at.exception and called == []
    assert [e.value for e in at.error if "scorecard photo" in e.value]


def test_my_submissions_lists_status_details(league_page, small_league):
    store = FakeStore([_submission("pending"), _submission("rejected", decided_by="Admin", reason="blurry"),
                       _submission("approved", player="Trinity")])
    at = league_page(workflow=_available(store), session=OK)
    assert not at.exception
    assert any("My submissions" in s.value for s in at.subheader)
    rows = [m.value for m in at.markdown if m.value.startswith("- `")]
    assert rows == ["- `pending` · 2026个人联赛 · Game 1 · 2026-06-23 10:11",
                    "- `rejected` · 2026个人联赛 · Game 1 · 2026-06-23 10:11 · Decided by: Admin · Reason: blurry"]
    assert (None, "Neo") in store.list_calls


def test_my_submissions_empty_list_has_no_rows_or_error(league_page, small_league):
    at = league_page(workflow=_available(FakeStore()), session=OK)
    assert not at.exception and not at.error
    assert not [m.value for m in at.markdown if m.value.startswith("- `")]
    assert any("No submissions yet" in c.value for c in at.caption)


# ---------------------------------------------------------------- review follow-ups

ADMIN_TOKEN = "-".join(("admin", "token"))


def test_unavailable_workflow_keeps_the_admin_score_form(league_page):
    """Spec behaviour 7: a database that can't be reached never takes the admin form away."""
    from streamlit.testing.v1 import AppTest
    import streamlit
    league_page(workflow=SimpleNamespace(app=None, store=None, unavailable_reason="database paused"))  # patches
    streamlit.cache_resource.clear()
    at = AppTest.from_file(str(PAGE_PATH), default_timeout=60)
    at.secrets["ADMIN_TOKEN"] = ADMIN_TOKEN
    at.query_params["admin"] = ADMIN_TOKEN
    at.run()
    assert not at.exception
    assert [i.value for i in at.info if "database paused" in i.value]
    assert any("Record / Edit Scores" in e.label for e in at.expander)
    assert "_gco_upload_code" not in _keys(at, "text_input")


RELOAD_SCENARIO = r'''
import sys
sys.path.insert(0, ".")
from streamlit.testing.v1 import AppTest
import scorecard_workflow

# What a running app holds after a redeploy: the module from before a name existed.
del scorecard_workflow.workflow_enabled
scorecard_workflow.LOADED_FROM_MTIME = -1.0

at = AppTest.from_file("pages/3_\U0001f3c6_League.py", default_timeout=60).run()
print("EXCEPTIONS:", [e.value for e in at.exception])
print("RELOADED:", hasattr(scorecard_workflow, "workflow_enabled"))
sys.exit(1 if at.exception else 0)
'''


def test_page_reloads_a_stale_scorecard_workflow_module():
    import subprocess
    import sys
    proc = subprocess.run([sys.executable, "-c", RELOAD_SCENARIO], cwd=PAGE_PATH.parent.parent,
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "RELOADED: True" in proc.stdout

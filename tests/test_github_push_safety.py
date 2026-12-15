"""Data safety piece 1: GitHub pushes run one at a time and never push missing (default) sections.

No network, no secrets, no real data/: every path comes from tmp_path and urlopen is patched.
"""
import base64
import json
import pathlib
import threading
import time
import urllib.error

import pandas as pd

import pytest
import streamlit

import data

STATE_URL = "https://api.github.com/repos/owner/repo/contents/gco_state_live.json"


class _Response:
    def __init__(self, status=200, body=b"{}"):
        self.status, self._body = status, body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


LIVE_FILES = {
    "SCORES_FILE": "scores.csv",
    "EVENTS_FILE": "events.json",
    "ANNOUNCEMENTS_FILE": "announcements.json",
    "CUP_FILE": "cup.json",
    "OUTING_FILE": "outing.json",
}


@pytest.fixture
def data_root(tmp_path, monkeypatch):
    """data/, backup/ and the sync status in tmp_path; no live file exists yet."""
    monkeypatch.setattr(data, "DATA_DIR", tmp_path)
    (tmp_path / "backup").mkdir()
    monkeypatch.setattr(data, "BACKUP_DIR", tmp_path / "backup")
    monkeypatch.setattr(data, "SYNC_STATUS_FILE", tmp_path / "sync_status.json")
    for name, file_name in LIVE_FILES.items():
        monkeypatch.setattr(data, name, tmp_path / file_name)
    return tmp_path


def _touch_live_files():
    for name in LIVE_FILES:
        pathlib.Path(getattr(data, name)).write_text("", encoding="utf-8")


@pytest.fixture
def github(monkeypatch):
    """GitHub configured; records every request; backup PUTs are stubbed out."""
    calls = []
    monkeypatch.setattr(streamlit, "secrets", {
        "GITHUB_TOKEN": "t", "GITHUB_REPO": "owner/repo", "GITHUB_DATA_PATH": "gco_state_live.json",
    })
    monkeypatch.setattr(data, "_gh_headers", lambda: {"Authorization": "token t"})
    monkeypatch.setattr(data, "_gh_api_url", lambda: STATE_URL)
    monkeypatch.setattr(data, "github_push_backup", lambda state: True)

    def fake_urlopen(request, timeout=None):
        calls.append((request.get_method(), request.full_url, request.data))
        return _Response(200, json.dumps({"sha": "abc"}).encode())

    monkeypatch.setattr(data.urllib.request, "urlopen", fake_urlopen)
    return calls


def _puts(calls):
    return [(url, json.loads(body)) for method, url, body in calls if method == "PUT"]


# ── Phase 1: the safe push and its status ─────────────────────────────────────

def test_missing_state_sections_lists_missing_files_in_order(data_root):
    assert data.missing_state_sections() == ["scores", "events", "announcements", "cup", "outing"]
    _touch_live_files()
    assert data.missing_state_sections() == []
    pathlib.Path(data.SCORES_FILE).unlink()
    pathlib.Path(data.CUP_FILE).unlink()
    assert data.missing_state_sections() == ["scores", "cup"]


def test_record_sync_status_writes_detail_and_get_sync_status_reads_it(data_root):
    data._record_sync_status("blocked", "scores, cup")
    status = data.get_sync_status()
    assert status["status"] == "blocked"
    assert "time" in status
    assert status["detail"] == "scores, cup"


def test_push_state_now_is_disabled_without_github_and_makes_no_request(data_root, monkeypatch):
    monkeypatch.setattr(data, "_gh_headers", lambda: None)
    monkeypatch.setattr(data, "_gh_api_url", lambda: None)
    monkeypatch.setattr(data.urllib.request, "urlopen", lambda *a, **k: pytest.fail("no request expected"))
    assert data.push_state_now() == "disabled"
    assert data.get_sync_status()["status"] == "disabled"


def test_push_state_now_pushes_live_state_and_records_ok(data_root, github, monkeypatch):
    calls = github
    _touch_live_files()
    monkeypatch.setattr(data, "export_app_state", lambda: {"scores": [], "cup": {}})
    assert data.push_state_now() == "ok"
    puts = _puts(calls)
    assert len(puts) == 1 and puts[0][0] == STATE_URL
    assert data.get_sync_status()["status"] == "ok"


def test_push_state_now_records_failed_when_push_returns_false(data_root, github, monkeypatch):
    _touch_live_files()
    monkeypatch.setattr(data, "export_app_state", lambda: {})
    monkeypatch.setattr(data, "github_push_state", lambda state: False)
    assert data.push_state_now() == "failed"
    assert data.get_sync_status()["status"] == "failed"


def test_push_state_now_blocks_when_github_cannot_refill_missing_sections(data_root, github, monkeypatch):
    calls = github
    _touch_live_files()
    pathlib.Path(data.EVENTS_FILE).unlink()
    pathlib.Path(data.CUP_FILE).unlink()
    monkeypatch.setattr(data, "github_load_state", lambda: None)
    monkeypatch.setattr(data, "export_app_state", lambda: pytest.fail("must not export"))
    assert data.push_state_now() == "blocked"
    assert data.get_sync_status()["detail"] == "events, cup"
    assert _puts(calls) == []


def test_push_state_now_refills_missing_section_from_github_then_pushes(data_root, github, monkeypatch):
    calls = github
    _touch_live_files()
    state = {"scores": [], "events": [], "announcements": [], "cup": {}, "outing": {}}
    pathlib.Path(data.SCORES_FILE).unlink()
    real_sync = data._sync_github_to_local
    synced = []
    monkeypatch.setattr(data, "_sync_github_to_local", lambda gh: (synced.append(gh), real_sync(gh)))
    monkeypatch.setattr(data, "github_load_state", lambda: state)
    monkeypatch.setattr(data, "export_app_state", lambda: state)
    assert data.push_state_now() == "ok"
    assert synced == [state]
    assert pathlib.Path(data.SCORES_FILE).exists()
    assert len(_puts(calls)) == 1


def _conflicting_urlopen(calls, conflicts):
    """PUTs raise 409 `conflicts` times; every other request returns a sha."""
    remaining = {"conflicts": conflicts}

    def fake_urlopen(request, timeout=None):
        method = request.get_method()
        calls.append((method, request.full_url))
        if method == "PUT" and remaining["conflicts"] > 0:
            remaining["conflicts"] -= 1
            raise urllib.error.HTTPError(request.full_url, 409, "conflict", {}, None)
        return _Response(200, b'{"sha": "abc"}')

    return fake_urlopen


def test_github_push_state_retries_once_after_a_409(data_root, github, monkeypatch):
    calls = []
    monkeypatch.setattr(data.urllib.request, "urlopen", _conflicting_urlopen(calls, conflicts=1))
    assert data.github_push_state({"scores": []}) is True
    assert sum(1 for m, u in calls if m == "PUT") == 2
    assert sum(1 for m, u in calls if m == "GET") == 2


def test_github_push_state_returns_false_when_the_409_retry_also_fails(data_root, github, monkeypatch):
    calls = []
    monkeypatch.setattr(data.urllib.request, "urlopen", _conflicting_urlopen(calls, conflicts=99))
    assert data.github_push_state({"scores": []}) is False
    assert sum(1 for m, u in calls if m == "PUT") == 2


# ── Phase 2: one coalescing worker, and saves that opt out of pushing ─────────

@pytest.fixture(autouse=True)
def drain_after_test(monkeypatch):
    """Let any background push finish while this test's stubs are still in place."""
    yield
    data._PUSH_PENDING.clear()
    data.wait_for_github_push(timeout=5)


def _save_live_sections() -> None:
    data.save_events([], push=False)
    data.save_announcements([], push=False)
    data.save_cup({}, push=False)
    data.save_outing({}, push=False)
    data.save_scores(pd.DataFrame(columns=["Player", "Game", "Gross_Score"]), push=False)


def _enable_github(monkeypatch):
    monkeypatch.setattr(data, "_gh_headers", lambda: {"Authorization": "token t"})
    monkeypatch.setattr(data, "_gh_api_url", lambda: STATE_URL)


def _without_export_date(state):
    """export_app_state() stamps the time of each export; compare the data, not the stamp."""
    return {k: v for k, v in state.items() if k != "export_date"}


def _blocking_push(monkeypatch):
    started, release = threading.Event(), threading.Event()

    def slow(state):
        started.set()
        release.wait(5)
        return True

    monkeypatch.setattr(data, "github_push_state", slow)
    return started, release


def test_wait_for_github_push_times_out_while_a_push_runs_then_returns_true(data_root, monkeypatch):
    _save_live_sections()
    _enable_github(monkeypatch)
    started, release = _blocking_push(monkeypatch)
    data._schedule_github_push()
    assert started.wait(5)
    assert data.wait_for_github_push(timeout=0.05) is False
    release.set()
    assert data.wait_for_github_push(timeout=5) is True


def test_scheduled_pushes_never_overlap_and_the_last_push_holds_the_latest_state(data_root, monkeypatch):
    _save_live_sections()
    _enable_github(monkeypatch)
    calls = []

    def record(state):
        calls.append({"start": time.monotonic(), "state": state})
        time.sleep(0.02)
        calls[-1]["end"] = time.monotonic()
        return True

    monkeypatch.setattr(data, "github_push_state", record)
    threads = [threading.Thread(target=data._schedule_github_push) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    data.save_announcements([{"id": 99}], push=True)
    assert data.wait_for_github_push(timeout=5) is True
    assert calls
    ordered = sorted(calls, key=lambda c: c["start"])
    for prev, cur in zip(ordered, ordered[1:]):
        assert prev["end"] <= cur["start"] + 1e-9
    assert _without_export_date(calls[-1]["state"]) == _without_export_date(data.export_app_state())
    assert calls[-1]["state"]["announcements"] == [{"id": 99}]
    assert len(calls) <= 11


def test_second_schedule_reuses_the_running_worker(data_root, monkeypatch):
    _save_live_sections()
    _enable_github(monkeypatch)
    started, release = _blocking_push(monkeypatch)
    data._schedule_github_push()
    assert started.wait(5)
    worker = data._PUSH_WORKER
    data._schedule_github_push()
    assert data._PUSH_WORKER is worker
    release.set()
    assert data.wait_for_github_push(timeout=5) is True


SAVE_NAMES = ("save_scores", "save_events", "save_announcements", "save_cup", "save_outing")


def test_save_functions_with_push_false_write_without_scheduling(data_root, monkeypatch):
    scheduled = []
    monkeypatch.setattr(data, "_schedule_github_push", lambda: scheduled.append(1))
    _save_live_sections()
    assert all(pathlib.Path(getattr(data, name)).exists() for name in LIVE_FILES)
    assert scheduled == []


def test_save_functions_by_default_write_and_schedule_once(data_root, monkeypatch):
    scheduled = []
    monkeypatch.setattr(data, "_schedule_github_push", lambda: scheduled.append(1))
    data.save_events([])
    data.save_announcements([])
    data.save_cup({})
    data.save_outing({})
    data.save_scores(pd.DataFrame(columns=["Player", "Game", "Gross_Score"]))
    assert all(pathlib.Path(getattr(data, name)).exists() for name in LIVE_FILES)
    assert len(scheduled) == 5


def test_import_app_state_saves_without_push_and_schedules_one_push(data_root, monkeypatch):
    _save_live_sections()
    state = data.export_app_state()
    save_calls, scheduled = [], []
    for name in SAVE_NAMES:
        monkeypatch.setattr(data, name, lambda *args, _n=name, **kwargs: save_calls.append((_n, kwargs)))
    monkeypatch.setattr(data, "_schedule_github_push", lambda: scheduled.append(1))
    data.import_app_state(state)
    assert set((n, tuple(sorted(k.items()))) for n, k in save_calls) == {(n, (("push", False),)) for n in SAVE_NAMES}
    assert len(save_calls) == 5
    assert len(scheduled) == 1


def test_restore_pushes_the_imported_state_once(data_root, github):
    calls = github
    _save_live_sections()
    # One score row: a restore of zero rows writes a header-less scores.csv that pandas cannot read back.
    data.save_scores(pd.DataFrame([{"Player": "李扬", "Game": "Game 1", "Gross_Score": 95}]), push=False)
    state = data.export_app_state()
    data.import_app_state(state)
    assert data.wait_for_github_push(timeout=5) is True
    puts = _puts(calls)
    assert len(puts) == 1
    pushed = json.loads(base64.b64decode(puts[0][1]["content"]))
    assert _without_export_date(pushed) == _without_export_date(state)


# ── Phase 3: what admins see ──────────────────────────────────────────────────
from streamlit.testing.v1 import AppTest  # noqa: E402

import theme  # noqa: E402,F401

API_DATA_PAGE = str(pathlib.Path(__file__).resolve().parent.parent / "pages" / "6_💾_API_Data.py")
ADMIN_TOKEN = "-".join(("push", "admin"))
BLOCKED_STATUS = {"status": "blocked", "time": "2026-01-01 00:00:00", "detail": "scores, cup"}


def _page_text(at):
    return "\n".join(str(e.value) for group in (at.success, at.warning, at.error, at.info, at.markdown)
                     for e in group)


@pytest.fixture
def api_data_page(monkeypatch, data_root):
    """The API Data page as an admin with GitHub configured; push_state_now and the status are stubbed."""
    # The page links to the Scorecard Lab with a path relative to the app's entrypoint, which AppTest
    # cannot resolve when the page itself is the entrypoint; the link is not under test.
    monkeypatch.setattr(streamlit, "page_link", lambda *args, **kwargs: None)
    calls = []

    def start(push_outcome="ok", status=None):
        monkeypatch.setattr(data, "push_state_now", lambda: calls.append("push_state_now") or push_outcome)
        monkeypatch.setattr(data, "get_sync_status", lambda: status if status is not None else
                            {"status": "ok", "time": "2026-01-01 00:00:00", "detail": ""})
        monkeypatch.setattr(data, "github_push_state", lambda state: pytest.fail("the page must not call github_push_state"))
        monkeypatch.setattr(data, "github_load_state", lambda: None)
        monkeypatch.setattr(data, "list_backups", lambda: [])
        at = AppTest.from_file(API_DATA_PAGE, default_timeout=30)
        at.secrets["ADMIN_TOKEN"] = ADMIN_TOKEN
        at.secrets["GITHUB_TOKEN"] = "t"
        at.secrets["GITHUB_REPO"] = "owner/repo"
        at.query_params["admin"] = ADMIN_TOKEN
        at.run()
        assert not at.exception
        return at, calls

    return start


def _click_push(at):
    button = next((b for b in at.button if "Push to GitHub Now" in b.label), None)
    assert button is not None, "page 6 did not render the Push to GitHub Now button; check the admin-gate session setup"
    button.click()
    at.run()
    assert not at.exception


def test_blocked_sync_status_warning_is_bilingual_and_names_missing_sections(monkeypatch):
    monkeypatch.setattr(data, "get_sync_status", lambda: dict(BLOCKED_STATUS))
    at = AppTest.from_string("import streamlit as st\nimport theme\ntheme.sync_status(st)\n").run()
    assert not at.exception
    text = _page_text(at)
    assert "scores" in text and "cup" in text
    assert "已阻止推送" in text and "Push blocked" in text
    assert text.index("已阻止推送") < text.index("Push blocked")
    assert "Nothing was pushed" in text
    assert at.warning


def test_push_button_reports_ok(api_data_page):
    at, calls = api_data_page("ok")
    _click_push(at)
    assert calls == ["push_state_now"]
    assert "Pushed to GitHub" in _page_text(at)


def test_push_button_reports_blocked_with_the_bilingual_warning(api_data_page):
    at, calls = api_data_page("blocked", dict(BLOCKED_STATUS))
    _click_push(at)
    assert calls == ["push_state_now"]
    text = _page_text(at)
    assert "scores" in text and "cup" in text
    assert "Nothing was pushed" in text
    assert text.index("已阻止推送") < text.index("Push blocked")


@pytest.mark.parametrize("outcome, expected", [
    ("failed", "Push to GitHub failed"),
    ("disabled", "GitHub is not configured"),
])
def test_push_button_reports_failed_and_disabled(api_data_page, outcome, expected):
    at, calls = api_data_page(outcome)
    _click_push(at)
    assert calls == ["push_state_now"]
    assert expected in _page_text(at)

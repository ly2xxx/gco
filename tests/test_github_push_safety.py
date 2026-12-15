"""Data safety piece 1: GitHub pushes run one at a time and never push missing (default) sections.

No network, no secrets, no real data/: every path comes from tmp_path and urlopen is patched.
"""
import json
import pathlib
import urllib.error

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

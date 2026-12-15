"""Data safety piece 2: a restart never replaces live data with a backup, and previewed uploads stay apart.

No network, no real data/ or backup/: every path is redirected into tmp_path.
"""
import io
import json
import os
import pathlib

import pandas as pd
import pytest
import streamlit

import data

_LIVE_FILE_KEYS = ("SCORES_FILE", "EVENTS_FILE", "ANNOUNCEMENTS_FILE", "CUP_FILE", "OUTING_FILE")
_SCORES_BACKUP = {"scores": [{"Player": "Backup", "Tournament": "Game 1", "Net_Score": 70}]}


@pytest.fixture
def data_paths(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    backup_dir = tmp_path / "backup"
    data_dir.mkdir()
    backup_dir.mkdir()
    real_names = {key: getattr(data, key).name for key in _LIVE_FILE_KEYS}
    monkeypatch.setattr(data, "DATA_DIR", data_dir)
    monkeypatch.setattr(data, "BACKUP_DIR", backup_dir)
    for key, name in real_names.items():
        monkeypatch.setattr(data, key, data_dir / name)
    monkeypatch.setattr(data, "SYNC_STATUS_FILE", tmp_path / "sync_status.json")
    monkeypatch.setattr(data, "_schedule_github_push", lambda: None)
    return data_dir, backup_dir


def _write_json(path: pathlib.Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


# ── Phase 1: startup restore, upload naming and the backup list ───────────────

def test_existing_live_file_is_never_replaced_by_a_newer_backup(data_paths, monkeypatch):
    _, backup_dir = data_paths
    pd.DataFrame([{"Player": "Live", "Tournament": "Game 1", "Net_Score": 80}]).to_csv(data.SCORES_FILE, index=False)
    os.utime(data.SCORES_FILE, (1_600_000_000, 1_600_000_000))
    before = data.SCORES_FILE.read_bytes()
    backup = backup_dir / "gco_backup_20270101_000000.json"
    _write_json(backup, _SCORES_BACKUP)
    os.utime(backup, (1_700_000_000, 1_700_000_000))
    monkeypatch.setattr(data, "_GLOBAL_BACKUP", _SCORES_BACKUP)
    monkeypatch.setattr(data, "_LATEST_BACKUP_PATH", backup)

    data._sync_backup_to_local()

    assert data.SCORES_FILE.read_bytes() == before
    assert data.SCORES_FILE.stat().st_mtime == 1_600_000_000


def test_missing_live_file_is_written_from_the_backup(data_paths, monkeypatch):
    _, backup_dir = data_paths
    backup = backup_dir / "gco_backup_20270101_000000.json"
    _write_json(backup, _SCORES_BACKUP)
    monkeypatch.setattr(data, "_GLOBAL_BACKUP", _SCORES_BACKUP)
    monkeypatch.setattr(data, "_LATEST_BACKUP_PATH", backup)
    assert not data.SCORES_FILE.exists()

    data._sync_backup_to_local()

    assert data.SCORES_FILE.exists()
    # scores.csv is CSV (the plan read it as JSON): check it through pandas and load_scores().
    assert pd.read_csv(data.SCORES_FILE)["Player"].tolist() == ["Backup"]
    assert data.load_scores()["Player"].tolist() == ["Backup"]


def test_missing_sections_absent_from_the_backup_create_no_file(data_paths, monkeypatch):
    monkeypatch.setattr(data, "_GLOBAL_BACKUP", {"scores": _SCORES_BACKUP["scores"]})

    data._sync_backup_to_local()

    assert data.SCORES_FILE.exists()
    for key in ("EVENTS_FILE", "ANNOUNCEMENTS_FILE", "CUP_FILE", "OUTING_FILE"):
        assert not getattr(data, key).exists(), key


def test_load_latest_backup_ignores_a_backup_dir_with_only_uploads(data_paths):
    _, backup_dir = data_paths
    _write_json(backup_dir / "gco_upload_20260330_214142.json", {"scores": []})
    assert data._load_latest_backup() == (None, None)


def test_load_latest_backup_ignores_a_newer_upload(data_paths):
    _, backup_dir = data_paths
    _write_json(backup_dir / "gco_backup_20260330_214142.json", _SCORES_BACKUP)
    _write_json(backup_dir / "gco_upload_20260401_000000.json", {"scores": [{"Player": "Upload"}]})
    loaded, path = data._load_latest_backup()
    assert path.name == "gco_backup_20260330_214142.json"
    assert loaded == _SCORES_BACKUP


def test_list_backups_returns_both_kinds_newest_timestamp_first(data_paths):
    _, backup_dir = data_paths
    _write_json(backup_dir / "gco_backup_20250101_000000.json", {"export_date": "2025-01-01T00:00:00", "scores": []})
    _write_json(backup_dir / "gco_upload_20260101_000000.json",
                {"export_date": "2026-01-01T00:00:00", "scores": [{"Player": "Backup"}]})
    entries = data.list_backups()
    # By full name the backup would sort first; by timestamp the newer upload does.
    assert [e["filename"] for e in entries] == ["gco_upload_20260101_000000.json", "gco_backup_20250101_000000.json"]
    assert [e["kind"] for e in entries] == ["upload", "backup"]
    for entry in entries:
        assert {"filename", "path", "date", "data", "kind"} <= set(entry)


def test_list_backups_returns_empty_list(data_paths):
    assert data.list_backups() == []


@pytest.mark.parametrize("original_name", ["gco_backup_20260330_214142.json", "gco_upload_20260330_214142.json"])
def test_upload_backup_name_keeps_the_timestamp_from_a_backup_or_upload_name(original_name):
    assert data.upload_backup_name(original_name, "2026-05-05T05:05:05") == "gco_upload_20260330_214142.json"


@pytest.mark.parametrize("original_name,export_date", [
    ("round.json", "2026-03-30 21:41:42"),
    ("", "20260330_214142"),
    ("export_20260330_214142.json", "20260330_214142"),
])
def test_upload_backup_name_falls_back_to_export_date(original_name, export_date):
    assert data.upload_backup_name(original_name, export_date) == "gco_upload_20260330_214142.json"


# ── Phase 2: the API Data page ────────────────────────────────────────────────
UPLOAD_PREVIEW_MESSAGE = (
    "已保存为预览备份；仅可通过 Restore 恢复。\n"
    "Saved for preview only; it restores only through Restore."
)
API_DATA_PAGE = pathlib.Path(__file__).resolve().parent.parent / "pages" / "6_💾_API_Data.py"
ADMIN_TOKEN = "-".join(("restore", "admin"))


class _FakeUpload(io.BytesIO):
    def __init__(self, name: str, payload: bytes) -> None:
        super().__init__(payload)
        self.name = name

    def read(self, *args, **kwargs):
        self.seek(0)
        return super().read(*args, **kwargs)


@pytest.fixture
def api_data_page(monkeypatch, data_paths):
    """The API Data page as an admin, with GitHub configured but never called."""
    from streamlit.testing.v1 import AppTest

    # The page's Lab link is relative to the app entrypoint, which AppTest can't resolve (see piece 1).
    monkeypatch.setattr(streamlit, "page_link", lambda *args, **kwargs: None)
    monkeypatch.setattr(data, "github_load_state", lambda: None)

    def run(upload=None):
        monkeypatch.setattr(streamlit, "file_uploader", lambda *args, **kwargs: upload)
        at = AppTest.from_file(str(API_DATA_PAGE), default_timeout=30)
        at.secrets["ADMIN_TOKEN"] = ADMIN_TOKEN
        at.secrets["GITHUB_TOKEN"] = "t"
        at.secrets["GITHUB_REPO"] = "owner/repo"
        at.query_params["admin"] = ADMIN_TOKEN
        at.run()
        return at

    return run


def test_upload_on_api_data_page_writes_an_upload_and_shows_the_preview_message(api_data_page, data_paths):
    _, backup_dir = data_paths
    # The page rejects a JSON without export_date, so the upload carries one.
    payload = json.dumps({"export_date": "2026-05-05T05:05:05", "scores": []}).encode("utf-8")
    at = api_data_page(_FakeUpload("gco_backup_20260330_214142.json", payload))
    assert not at.exception
    if not (backup_dir / "gco_upload_20260330_214142.json").exists():
        button = next(b for b in at.button if "上传" in b.label or "Upload" in b.label)
        at = button.click().run()
    assert (backup_dir / "gco_upload_20260330_214142.json").exists()
    assert not (backup_dir / "gco_backup_20260330_214142.json").exists()
    assert UPLOAD_PREVIEW_MESSAGE in [element.value for element in at.success]


def test_restore_picker_labels_uploads_with_the_upload_marker(api_data_page, data_paths):
    _, backup_dir = data_paths
    _write_json(backup_dir / "gco_backup_20250101_000000.json", {"export_date": "2025-01-01T00:00:00", "scores": []})
    _write_json(backup_dir / "gco_upload_20260101_000000.json", {"export_date": "2026-01-01T00:00:00", "scores": []})
    at = api_data_page()
    assert not at.exception
    options = [str(option) for widget in list(at.selectbox) + list(at.radio)
               for option in list(getattr(widget, "options", None) or widget.proto.options)]
    uploads = [o for o in options if "gco_upload_20260101_000000.json" in o]
    backups = [o for o in options if "gco_backup_20250101_000000.json" in o]
    assert uploads and all("· upload" in o for o in uploads)
    assert backups and not any("· upload" in o for o in backups)


def test_api_data_page_saves_uploads_through_upload_backup_name():
    source = API_DATA_PAGE.read_text(encoding="utf-8")
    assert "upload_backup_name(" in source
    assert "UPLOAD_PREVIEW_MESSAGE" in source
    assert "· upload" in source

<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/data-safety.md#rules-for-every-piece,docs/data-safety.md#facts-the-plan-must-not-guess,docs/data-safety.md#done,docs/data-safety.md#piece-2@1931578 -->
## Approach
Remove only the startup mtime overwrite in `_sync_backup_to_local()`, add `data.upload_backup_name()` for deterministic `gco_upload_<YYYYMMDD_HHMMSS>.json` names, give `list_backups()` a `"kind"` field and timestamp ordering over both `gco_backup_*`/`gco_upload_*` files, and wire the API Data page to that name, a fixed bilingual preview-only success message and a `· upload` Restore label — proved by one new pytest file (`tests/test_startup_backup_restore.py`) extended across two review gates.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| A `data/` section whose file already exists is left exactly as it is at startup, even when the newest backup is newer; a section whose file is missing is still written from the newest backup. | 1, 2, 3 | Phase 1 |
| Uploads on the API Data page are saved as `backup/gco_upload_<YYYYMMDD_HHMMSS>.json`, named by the new `data.upload_backup_name(original_name, export_date) -> str` (timestamp taken from a `gco_backup_`/`gco_upload_` name when it has one, else from `export_date`), and the success message says it is saved for preview and restores only through Restore. | 9, 10, 11, 12, 13 | Phase 1 (9–11: the naming function and its cases) and Phase 2 (12–13: the page save and the message) |
| `_load_latest_backup()` still reads only `gco_backup_*.json`, so an upload never becomes `_GLOBAL_BACKUP`. | 4, 5 | Phase 1 |
| `list_backups()` lists both kinds newest timestamp first (not by full name), each entry carrying `"kind": "backup" \| "upload"`, and the Restore picker label shows `· upload` for uploads. | 6, 7, 8 | Phase 1 (6–7: listing and ordering) and Phase 2 (8: the picker label) |
| `tests/test_startup_backup_restore.py` covers: an existing `data/` file older than the newest backup is left as it is, a missing one is written, an upload is excluded from `_load_latest_backup()` but listed by `list_backups()` in timestamp order, and the `upload_backup_name` cases. | 14 | Phase 1 (the four data cases and the `upload_backup_name` cases) and Phase 2 (the page cases added to the same file) |
| The existing tests still pass. | 14 | Phase 1 and Phase 2 — each Verify block re-runs `python -m pytest -q` for the whole existing pytest suite; the full `pytest && behave` run happens at final verification per "How verification runs". |

## Phase 1: Data-layer restore safety, upload naming, and listing
<!-- phase: 1 -->
<!-- targets: data.py, tests/test_startup_backup_restore.py -->
<!-- frozen: pages/6_💾_API_Data.py, features/**, tests/test_github_push_safety.py, tests/test_state_backup_on_save.py -->

**Goal:** Startup sync never touches an existing `data/` file, `upload_backup_name()` always yields `gco_upload_<YYYYMMDD_HHMMSS>.json`, and `list_backups()` returns both kinds newest timestamp first with a `"kind"` field.

**Changes:**
- `data.py`: ensure `import re` is in the top-level import block (add it if absent; a duplicate `import re` is harmless, `pathlib` is already imported).
- `data.py`: add these two module-level functions (place them next to `save_to_backup`):

```python
def _upload_stamp(export_date: object) -> str:
    if hasattr(export_date, "strftime"):
        return export_date.strftime("%Y%m%d_%H%M%S")
    raw = str(export_date or "").strip()
    if re.fullmatch(r"\d{8}_\d{6}", raw):
        return raw
    from datetime import datetime
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        parsed = None
    if parsed is not None:
        return parsed.strftime("%Y%m%d_%H%M%S")
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def upload_backup_name(original_name: str, export_date: str) -> str:
    """Name an uploaded JSON as a preview upload file, never as a startup backup."""
    name = pathlib.Path(original_name or "").name
    match = re.fullmatch(r"gco_(?:backup|upload)_(\d{8}_\d{6})\.json", name)
    stamp = match.group(1) if match else _upload_stamp(export_date)
    return f"gco_upload_{stamp}.json"
```

  The local `from datetime import datetime` inside `_upload_stamp` is deliberate: it does not depend on how `data.py` already imports `datetime`.
- `data.py`: in `_sync_backup_to_local() -> None`, delete the nested `def is_backup_newer(file_name)` and remove the mtime comparison entirely. The per-section write condition becomes only the missing-file half (e.g. `if not target.exists():`, using the same `pathlib.Path` the loop already builds for each section). Leave the section→file mapping, the write itself, and any logging/`continue` branches exactly as they are.
- `data.py`: leave `_load_latest_backup() -> tuple[dict | None, pathlib.Path | None]` globbing only `BACKUP_DIR / "gco_backup_*.json"` — no change. If it currently globs anything else, reduce it to that one pattern.
- `data.py`: rewrite the glob/sort part of `list_backups() -> list[dict]` to this shape while keeping the existing entry construction (the existing `"filename"`, `"path"`, `"date"`, `"data"` values and the existing JSON-error handling) verbatim:

```python
def list_backups() -> list[dict]:
    records: list[tuple[int, str, dict]] = []
    paths = sorted(BACKUP_DIR.glob("gco_backup_*.json")) + sorted(BACKUP_DIR.glob("gco_upload_*.json"))
    for path in paths:
        match = re.fullmatch(r"gco_(backup|upload)_(\d{8})_(\d{6})\.json", path.name)
        if match is None:
            continue
        kind = match.group(1)
        stamp = int(match.group(2) + match.group(3))
        entry = {  # keep the existing body that builds filename/path/date/data
            "filename": path.name,
            "path": path,
            "date": ...,
            "data": ...,
        }
        entry["kind"] = kind
        records.append((stamp, path.name, entry))
    records.sort(key=lambda item: (-item[0], item[1]))
    return [entry for _, _, entry in records]
```

  Sorting is descending by the parsed `YYYYMMDD_HHMMSS` number, then ascending by filename on equal timestamps — never by full filename.
- `tests/test_startup_backup_restore.py` (new file): start it with this header and fixture, then add the tests listed below:

```python
import io
import json
import os
import pathlib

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
```

  `real_names` is read before patching so the patched `*_FILE` paths keep the repository's real filenames and stay consistent with anything that rebuilds a path from `DATA_DIR`. Patching `_schedule_github_push` to a no-op guarantees the startup/save paths never start a push thread or reach the network during tests; `monkeypatch` restores every module constant automatically, so no extra teardown is needed.

**Definition of done:**
- [ ] `tests/test_startup_backup_restore.py`, `test_existing_live_file_is_never_replaced_by_a_newer_backup`: proves spec 1. Write a live scores row to `data.SCORES_FILE` (`[{"Player": "Live", "Tournament": "Game 1", "Net_Score": 80}]`) and pin `os.utime(data.SCORES_FILE, (1_600_000_000, 1_600_000_000))`; write `_SCORES_BACKUP` to `backup_dir / "gco_backup_20270101_000000.json"` and pin its mtime to `1_700_000_000` (newer); `monkeypatch.setattr(data, "_GLOBAL_BACKUP", _SCORES_BACKUP)`; call `data._sync_backup_to_local()`; assert the file text is byte-identical to what was written and `data.SCORES_FILE.stat().st_mtime == 1_600_000_000`.
- [ ] `tests/test_startup_backup_restore.py`, `test_missing_live_file_is_written_from_the_backup`: proves spec 2. Write `_SCORES_BACKUP` to `backup_dir / "gco_backup_20270101_000000.json"`, set `_GLOBAL_BACKUP = _SCORES_BACKUP`, assert `data.SCORES_FILE` does not exist, call `data._sync_backup_to_local()`, then assert `data.SCORES_FILE.exists()`, `json.loads(data.SCORES_FILE.read_text(encoding="utf-8"))[0]["Player"] == "Backup"`, and `data.load_scores()["Player"].tolist() == ["Backup"]`.
- [ ] `tests/test_startup_backup_restore.py`, `test_missing_sections_absent_from_the_backup_create_no_file`: proves spec 3. With `_GLOBAL_BACKUP = {"scores": _SCORES_BACKUP["scores"]}` only, call `data._sync_backup_to_local()`, assert `data.SCORES_FILE.exists()` and that none of `data.EVENTS_FILE`, `data.ANNOUNCEMENTS_FILE`, `data.CUP_FILE`, `data.OUTING_FILE` exist.
- [ ] `tests/test_startup_backup_restore.py`, `test_load_latest_backup_ignores_a_backup_dir_with_only_uploads`: proves spec 4. Write only `gco_upload_20260330_214142.json` (`{"scores": []}`) under `backup_dir`; assert `data._load_latest_backup() == (None, None)`.
- [ ] `tests/test_startup_backup_restore.py`, `test_load_latest_backup_ignores_a_newer_upload`: proves spec 5. Write `gco_backup_20260330_214142.json` = `_SCORES_BACKUP` and `gco_upload_20260401_000000.json` = `{"scores": [{"Player": "Upload"}]}`; `loaded, path = data._load_latest_backup()`; assert `path.name == "gco_backup_20260330_214142.json"` and `loaded == _SCORES_BACKUP`.
- [ ] `tests/test_startup_backup_restore.py`, `test_list_backups_returns_both_kinds_newest_timestamp_first`: proves spec 6. Write `gco_backup_20250101_000000.json` = `{"export_date": "2025-01-01T00:00:00", "scores": []}` and `gco_upload_20260101_000000.json` = `{"export_date": "2026-01-01T00:00:00", "scores": [{"Player": "Backup"}]}`; `entries = data.list_backups()`; assert `[e["filename"] for e in entries] == ["gco_upload_20260101_000000.json", "gco_backup_20250101_000000.json"]` (this order is the opposite of full-name order, so it proves timestamp sorting), `[e["kind"] for e in entries] == ["upload", "backup"]`, and for every entry `{"filename", "path", "date", "data", "kind"} <= set(entry)`. Do not assert the `"date"` value.
- [ ] `tests/test_startup_backup_restore.py`, `test_list_backups_returns_empty_list`: proves spec 7. With the freshly created empty `backup_dir`, assert `data.list_backups() == []`.
- [ ] `tests/test_startup_backup_restore.py`, `test_upload_backup_name_keeps_the_timestamp_from_a_backup_or_upload_name`: proves specs 9 and 10. `@pytest.mark.parametrize("original_name", ["gco_backup_20260330_214142.json", "gco_upload_20260330_214142.json"])`; assert `data.upload_backup_name(original_name, "2026-05-05T05:05:05") == "gco_upload_20260330_214142.json"` for both.
- [ ] `tests/test_startup_backup_restore.py`, `test_upload_backup_name_falls_back_to_export_date`: proves spec 11. `@pytest.mark.parametrize("original_name,export_date", [("round.json", "2026-03-30 21:41:42"), ("", "20260330_214142"), ("export_20260330_214142.json", "20260330_214142")])`; assert every call returns exactly `"gco_upload_20260330_214142.json"`.
- [ ] No background threads, servers, real `data/` files or network are used: the fixture redirects `DATA_DIR`, `BACKUP_DIR`, all five `*_FILE` paths and `SYNC_STATUS_FILE`, and stubs `_schedule_github_push`. `monkeypatch` restores everything automatically, so no teardown fixture is added.

**Verify:**
```bash
python -m pytest tests/test_startup_backup_restore.py -v
python -m pytest -q
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: API Data upload path, preview message and Restore label
<!-- phase: 2 -->
<!-- targets: pages/6_💾_API_Data.py, tests/test_startup_backup_restore.py -->
<!-- frozen: data.py, features/**, tests/test_github_push_safety.py, tests/test_state_backup_on_save.py -->

**Goal:** An upload on the API Data page lands as `backup/gco_upload_<timestamp>.json` (never a `gco_backup_*.json`), shows the fixed bilingual preview-only message, and the Restore picker marks uploads with `· upload`.

**Changes:**
- `pages/6_💾_API_Data.py`: add this module-level constant next to the page's other constants:

```python
UPLOAD_PREVIEW_MESSAGE = (
    "已保存为预览备份；仅可通过 Restore 恢复。\n"
    "Saved for preview only; it restores only through Restore."
)
```

- `pages/6_💾_API_Data.py`: inside the existing upload block (where `uploaded_file` and `export_date` are already in scope), delete the branch that keeps an incoming `gco_backup_\d{8}_\d{6}\.json` name or builds `f"gco_backup_{export_date}.json"`, and replace the name computation with exactly:

```python
uploaded_name = getattr(uploaded_file, "name", "") or ""
dest_name = data.upload_backup_name(uploaded_name, export_date)
```

  Keep the existing `export_date` computation and the existing write to `BACKUP_DIR / dest_name` unchanged. `upload_backup_name` accepts a `datetime` or an already-`YYYYMMDD_HHMMSS` string, so this works without changing how `export_date` is produced. After this change the upload path must not produce any `gco_backup_*` filename.
- `pages/6_💾_API_Data.py`: replace the upload success call with exactly `st.success(UPLOAD_PREVIEW_MESSAGE)`.
- `pages/6_💾_API_Data.py`: wherever the Restore picker currently builds its option label `f"{entry['filename']} ({entry['date']})"`, keep that text and append the marker for uploads, using the page's existing mechanism (plain option string or its existing `format_func`):

```python
label = f"{entry['filename']} ({entry['date']})"
if entry.get("kind") == "upload":
    label += " · upload"
```

  Do not change the picker's ordering, selection state or Restore action.
- `tests/test_startup_backup_restore.py`: extend the file with the page fixtures and tests below (keep the Phase 1 imports and add `pathlib`/`streamlit.testing.v1` where needed):

```python
UPLOAD_PREVIEW_MESSAGE = (
    "已保存为预览备份；仅可通过 Restore 恢复。\n"
    "Saved for preview only; it restores only through Restore."
)


class _FakeUpload(io.BytesIO):
    def __init__(self, name: str, payload: bytes) -> None:
        super().__init__(payload)
        self.name = name

    def read(self, *args, **kwargs):
        self.seek(0)
        return super().read(*args, **kwargs)


@pytest.fixture
def api_data_page(monkeypatch, data_paths):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(streamlit, "page_link", lambda *args, **kwargs: None)
    monkeypatch.setattr(streamlit, "secrets", {"GITHUB_TOKEN": "t", "GITHUB_REPO": "owner/repo"})

    def run(upload=None):
        monkeypatch.setattr(streamlit, "file_uploader", lambda *args, **kwargs: upload)
        at = AppTest.from_file("pages/6_💾_API_Data.py", default_timeout=30)
        at.run()
        return at

    return run
```

  `data_paths` (Phase 1) already points `data.BACKUP_DIR` at `tmp_path / "backup"`; because the page imports `data` names while it runs, those patched values are what the page sees. The `page_link`/`secrets` stubs follow the existing `tests/test_github_push_safety.py` facts. `AppTest` runs the page in-process, so no server or thread is started and `monkeypatch` restores everything.

**Definition of done:**
- [ ] `tests/test_startup_backup_restore.py`, `test_upload_on_api_data_page_writes_an_upload_and_shows_the_preview_message`: proves specs 12 and 13. Run the page with `_FakeUpload("gco_backup_20260330_214142.json", b'{"scores": []}')`; assert `not at.exception`; if `backup_dir / "gco_upload_20260330_214142.json"` does not exist yet, click the first button whose label contains `"上传"` or `"Upload"` via `at = button.click().run()` (this only covers a page that confirms the upload in a second step; when the page saves on upload the branch is skipped). Then assert `(backup_dir / "gco_upload_20260330_214142.json").exists()`, assert `not (backup_dir / "gco_backup_20260330_214142.json").exists()` and assert `UPLOAD_PREVIEW_MESSAGE in [element.value for element in at.success]` (Chinese line first, English second, containing `Restore`).
- [ ] `tests/test_startup_backup_restore.py`, `test_restore_picker_labels_uploads_with_the_upload_marker`: proves spec 8. Write `gco_backup_20250101_000000.json` = `{"export_date": "2025-01-01T00:00:00", "scores": []}` and `gco_upload_20260101_000000.json` = `{"export_date": "2026-01-01T00:00:00", "scores": []}` under `backup_dir`, run the page with no upload, assert `not at.exception`, collect `options` from every `at.selectbox` and `at.radio` widget via `list(getattr(widget, "options", None) or widget.proto.options)`; assert at least one option contains `gco_upload_20260101_000000.json` and every such option contains `· upload`, and at least one option contains `gco_backup_20250101_000000.json` and none of those contains `· upload`.
- [ ] `tests/test_startup_backup_restore.py`, `test_api_data_page_saves_uploads_through_upload_backup_name`: static guard for spec 12. `source = pathlib.Path("pages/6_💾_API_Data.py").read_text(encoding="utf-8")`; assert `"upload_backup_name("` in source, `"UPLOAD_PREVIEW_MESSAGE"` in source, and `"· upload"` in source.
- [ ] No server, port, secret file or network is required: the page runs through in-process `AppTest` with patched `streamlit` attributes and patched data paths; `monkeypatch` undoes all of it.

**Verify:**
```bash
python -m pytest tests/test_startup_backup_restore.py -v
python -m pytest -q
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Removing the mtime comparison in `_sync_backup_to_local()` stops a corrupt-but-present `data/` file from being refreshed from `backup/`: intentional per spec, pinned by Phase 1's `test_existing_live_file_is_never_replaced_by_a_newer_backup` and `test_missing_sections_absent_from_the_backup_create_no_file`.
- `list_backups()` gains a `"kind"` key and timestamp sorting; anything assuming full-name order or an exact key set would break. Phase 1's two `list_backups` tests and `python -m pytest -q` catch pytest consumers; `features/03_backup_management.feature` sorts by name, which agrees with timestamp order for `gco_backup_*` names, and is re-run by the final `behave` pass.
- The page test depends on the page writing the upload on the first run or behind a button whose label contains `上传`/`Upload`. If neither holds, `test_upload_on_api_data_page_writes_an_upload_and_shows_the_preview_message` fails and Phase 2 must be revised to click the page's actual confirm control.
- The Restore-label test assumes the picker options are strings built by the page (not entries rendered through a `format_func` mapping filenames). If the page uses `format_func`, only the static guard in `test_api_data_page_saves_uploads_through_upload_backup_name` passes and the phase must be revised — it will not be silently dropped.
- Phase 1's `test_missing_live_file_is_written_from_the_backup` asserts the written scores file via `load_scores()` and the first record's `"Player"`; it does not assume `_sync_backup_to_local()` re-serialises the section byte-for-byte.
- Both phases run `python -m pytest -q`, so a pre-existing flaky or environment-dependent test (for example one that shells out) can fail a phase for reasons unrelated to this change; the failures are visible in the phase check rather than being hidden.

## Open questions
- Whether the page's upload is written immediately or behind a confirm button. Assumption: Phase 2's test first relies on the immediate write and falls back to clicking a button labelled `上传`/`Upload`; if the real control has a different label the phase is revised rather than weakened.
- Whether the Restore picker's options are the rendered label strings. Assumption: yes, as the facts describe the picker showing `f"{filename} ({date})"`; the static guard covers the case where it is a `format_func`.
- The `"date"` value `list_backups()` derives and the exact backup JSON shape. Assumption: backups carry an export timestamp; Phase 1's tests write `{"export_date": ..., "scores": ...}` fixtures and assert only the presence of `"date"`, never its value.
- Whether `behave` can run in this environment. Assumption: yes, as it is the repository's existing full-suite command and is run only at final verification per "How verification runs"; no phase's Verify block runs it.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/030-data-safety-piece-2-startup-restore/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/030-data-safety-piece-2-startup-restore`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.


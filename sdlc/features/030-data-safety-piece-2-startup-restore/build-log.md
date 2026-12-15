# Build log: 030-data-safety-piece-2-startup-restore

## Phase 1: Data-layer restore safety, upload naming, and listing

Status: passed. Files changed: `data.py`, `tests/test_startup_backup_restore.py` (new).

`_sync_backup_to_local()` now writes a backup section only into a missing data/ file (the mtime comparison is gone), and `upload_backup_name()` names uploads `gco_upload_<YYYYMMDD_HHMMSS>.json` from the uploaded name's timestamp or else `export_date`. `list_backups()` lists `gco_backup_*` and `gco_upload_*` newest timestamp first with a `"kind"`; `_load_latest_backup()` is unchanged and still reads only `gco_backup_*`.

Commands:
- `sdlc_stage.py verify --feature 030-data-safety-piece-2-startup-restore --phase 1` → passed first time (`tests/test_startup_backup_restore.py`: 12 passed; `python -m pytest -q`: 602 passed, 2 skipped).

Deviations:
- `test_missing_live_file_is_written_from_the_backup`: `scores.csv` is CSV, not JSON, so the plan's `json.loads(...)[0]["Player"]` check is done with `pd.read_csv(...)["Player"]`, alongside the plan's `load_scores()` check.
- `list_backups()` keeps `"path": str(path)` as the existing body had it (the plan's sketch showed `path`); a missing `export_date` falls back to the file's own timestamp for either kind.
- `_sync_backup_to_local()` returns early only when there is no backup (`_LATEST_BACKUP_PATH` is no longer needed without the mtime check; the name is kept because `_load_latest_backup()` still returns it). The per-section writes are unchanged.
- The two startup tests also patch `_LATEST_BACKUP_PATH` to the test backup, so they don't depend on the repository's backup/.

## Phase 2: API Data upload path, preview message and Restore label

Status: passed. Files changed: `pages/6_💾_API_Data.py`, `tests/test_startup_backup_restore.py`.

An upload is now saved as `backup/` + `data.upload_backup_name(uploaded name, export_date)`, so never as a `gco_backup_*.json`, and the page shows `UPLOAD_PREVIEW_MESSAGE` (Chinese first: saved for preview only, restores only through Restore). The Restore picker's option text is unchanged except that uploads end in ` · upload`.

Commands:
- `sdlc_stage.py verify --feature 030-data-safety-piece-2-startup-restore --phase 2 --full` → passed first time: whole suite (`python -m pytest -q`: 605 passed, 2 skipped; `behave`: 17 scenarios passed) and the Verify blocks of phases 1 and 2 (15 passed).

Deviations:
- The page's upload block had no `export_date` variable; the name is built from `uploaded_state["export_date"]`, which the block already validates.
- The page fixture follows the code and piece 1's `api_data_page`: the admin gate needs `ADMIN_TOKEN` in `at.secrets` and the `admin` query parameter, secrets are set through `at.secrets` (not by patching `streamlit.secrets`), `data.github_load_state` is stubbed so the page never calls GitHub, and the page path is absolute (a relative `AppTest.from_file` path resolves against the test file).
- The upload test's JSON carries an `export_date`: the page rejects one without it, so the plan's `{"scores": []}` would never be saved. The page saves on upload, so the confirm-button branch is not taken.

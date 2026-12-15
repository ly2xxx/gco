<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/data-safety.md#rules-for-every-piece,docs/data-safety.md#facts-the-plan-must-not-guess,docs/data-safety.md#done,docs/data-safety.md#piece-2@2ceb287 -->
## Summary
Changes startup restore in `data.py` so an existing `data/` file is never replaced by a backup, while a missing section is still filled from the newest `gco_backup_*.json`. Changes API Data uploads to use `gco_upload_*.json` files that are excluded from automatic startup fallback, listed with backups for manual Restore, and described to admins as preview-only until restored.

## Behaviour
1. Given a `data/` section file exists and the newest `backup/gco_backup_*.json` contains different data for that section with a newer file mtime, when `_sync_backup_to_local()` runs, then that `data/` file’s content and mtime are unchanged.
2. Given a section’s `data/` file is missing and the newest `backup/gco_backup_*.json` contains that section, when `_sync_backup_to_local()` runs, then the file is created with that backup section’s data and the matching `load_*()` returns it.
3. Given a section’s `data/` file is missing and the newest `backup/gco_backup_*.json` does not contain that section, when `_sync_backup_to_local()` runs, then no `data/` file is created for that section.
4. Given `backup/` contains only `gco_upload_*.json` files, when `_load_latest_backup()` is called, then it returns `(None, None)`.
5. Given `backup/` contains both `gco_backup_*.json` and a newer-timestamped `gco_upload_*.json`, when `_load_latest_backup()` is called, then it returns the newest `gco_backup_*.json` and ignores the upload.
6. Given `backup/` contains one `gco_backup_*.json` and one `gco_upload_*.json`, when `list_backups()` is called, then both entries are returned newest parsed `YYYYMMDD_HHMMSS` timestamp first, not sorted by full filename, and each entry’s `"kind"` is exactly `"backup"` or `"upload"`.
7. Given `backup/` contains no `gco_backup_*.json` or `gco_upload_*.json` files, when `list_backups()` is called, then it returns an empty list.
8. Given `list_backups()` returns an upload entry, when the API Data Restore picker is rendered, then that option’s label contains `· upload`; a backup entry’s label does not.
9. Given `upload_backup_name("gco_backup_20260330_214142.json", export_date)` is called with a different `export_date`, when it returns, then the result is `"gco_upload_20260330_214142.json"`.
10. Given `upload_backup_name("gco_upload_20260330_214142.json", export_date)` is called with a different `export_date`, when it returns, then the result is `"gco_upload_20260330_214142.json"`.
11. Given `upload_backup_name(original_name, export_date)` is called with an original name that does not match `gco_backup_<YYYYMMDD_HHMMSS>.json` or `gco_upload_<YYYYMMDD_HHMMSS>.json`, including an empty name, when `export_date` formats to `20260330_214142`, then the result is `"gco_upload_20260330_214142.json"`.
12. Given an admin uploads a JSON on the API Data page, when the upload is accepted, then the file is written under `backup/` with the name returned by `data.upload_backup_name(original_name, export_date)` and no new `gco_backup_*.json` file is created for that upload.
13. Given an admin upload on the API Data page is accepted, when the success message is shown, then it is bilingual with Chinese before English and states that the upload is saved for preview and restores only through Restore.
14. Given the completed change, when `python -m pytest -q && behave --format progress` runs, then the existing suite and the new `tests/test_startup_backup_restore.py` tests pass.

## Interfaces
### `data.py`
```python
def upload_backup_name(original_name: str, export_date: str) -> str
```
New function. Returns the upload filename only, in the form `gco_upload_<YYYYMMDD_HHMMSS>.json`. The timestamp comes from a full filename match against `gco_backup_<YYYYMMDD_HHMMSS>.json` or `gco_upload_<YYYYMMDD_HHMMSS>.json` when present; otherwise it comes from `export_date` formatted as `YYYYMMDD_HHMMSS`.

### `data.py`
```python
def _sync_backup_to_local() -> None
```
Existing signature unchanged. Writes a backup section to the matching `data/` file only when that file is missing; the nested `is_backup_newer(file_name)` mtime comparison is removed.

### `data.py`
```python
def _load_latest_backup() -> tuple[dict | None, pathlib.Path | None]
```
Existing signature unchanged. It continues to consider only `backup/gco_backup_*.json`, so `gco_upload_*.json` can never become `_GLOBAL_BACKUP`.

### `data.py`
```python
def list_backups() -> list[dict]
```
Existing signature unchanged. Each returned entry keeps the existing `"filename"`, `"path"`, `"date"`, and `"data"` fields and adds `"kind"` with the string value `"backup"` or `"upload"`. Entries are sorted newest parsed timestamp first from the `YYYYMMDD_HHMMSS` part of the filename, not by full filename.

### `pages/6_💾_API_Data.py`
No public function names or signatures are added or changed. The existing upload path must call `data.upload_backup_name(original_name, export_date)` and save under `backup/` with that returned filename. The existing Restore picker label for entries whose `"kind"` is `"upload"` must include `· upload`.

## Out of scope
- Anything already delivered by piece 1: the push lock, `push_state_now`, `missing_state_sections`, coalescing worker statuses.
- Piece 3 and the scorecard reader, `scorecard_workflow`/`league_scorecard` changes, and the round-restore review form.
- Migrating or renaming existing files in `backup/`, including uploads previously stored under a `gco_backup_` name.
- A database for app state, any change to the `gco_state.json` format, the player submit flow, and visual restyling.
- Changing the creation or naming of automatic `gco_backup_*.json` files produced by existing backup/push paths.

## Open questions
- Should uploads already sitting in `backup/` under a `gco_backup_` name be reclassified? Assumption: no migration; they keep behaving as backups, and only new uploads use the `gco_upload_` prefix.
- Exact wording of the new success message beyond its required meaning. Assumption: bilingual, Chinese first then English, matching `theme.sync_status`, and containing the required preview/Restore meaning.
- Whether upload entries keep the same `"date"` field as backups. Assumption: yes, derived the same way; only the sort key and `"kind"` field differ.
- When a backup and an upload share the same timestamp, their relative order is unspecified. Assumption: use a deterministic filename-based tie-break only after timestamp sorting.

<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/data-safety.md#rules-for-every-piece,docs/data-safety.md#facts-the-plan-must-not-guess,docs/data-safety.md#done,docs/data-safety.md#piece-2@365bfc5 -->
# Intent: Startup restore never overwrites live data

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Admins keep the live state in the `data/` files and rely on `backup/` only as a fallback. Today a restart writes a backup section over a live `data/` file whenever the backup is newer, so live edits made after the last backup silently disappear. Separately, a JSON uploaded to the API Data page merely to preview it is stored under a backup name, so it can become the newest backup and be loaded by itself at startup or used as the global fallback — an unreviewed file replaces real data.

## Outcome
A restart fills only genuinely missing sections from `backup/` and never replaces an existing `data/` file, and an upload never becomes a startup fallback — it is stored apart, listed for Restore, and loads only when an admin picks it. The persistence work belongs in `data.py`; the API Data page calls `data` functions for the naming and listing, and its success message tells the admin the upload is for preview and restores only through Restore.

## Done when
- A `data/` section whose file already exists is left exactly as it is at startup, even when the newest backup is newer; a section whose file is missing is still written from the newest backup.
- Uploads on the API Data page are saved as `backup/gco_upload_<YYYYMMDD_HHMMSS>.json`, named by the new `data.upload_backup_name(original_name, export_date) -> str` (timestamp taken from a `gco_backup_`/`gco_upload_` name when it has one, else from `export_date`), and the success message says it is saved for preview and restores only through Restore.
- `_load_latest_backup()` still reads only `gco_backup_*.json`, so an upload never becomes `_GLOBAL_BACKUP`.
- `list_backups()` lists both kinds newest timestamp first (not by full name), each entry carrying `"kind": "backup" | "upload"`, and the Restore picker label shows `· upload` for uploads.
- `tests/test_startup_backup_restore.py` covers: an existing `data/` file older than the newest backup is left as it is, a missing one is written, an upload is excluded from `_load_latest_backup()` but listed by `list_backups()` in timestamp order, and the `upload_backup_name` cases.
- The existing tests still pass.

## Not in scope
- Anything already delivered by piece 1 (the push lock, `push_state_now`, `missing_state_sections`, coalescing worker statuses).
- Piece 3 and the scorecard reader, `scorecard_workflow`/`league_scorecard` changes and the round-restore review form.
- Migrating or renaming backup files that already exist in `backup/`, including uploads previously stored under a `gco_backup_` name.
- A database for app state, any change to the `gco_state.json` format, the player submit flow, and visual restyling.

## Open questions
- Should uploads already sitting in `backup/` under a `gco_backup_` name be reclassified? Assumption: no migration — they keep behaving as backups; only new uploads use the `gco_upload_` prefix.
- Exact wording of the new success message beyond its required meaning. Assumption: bilingual, Chinese first then English, matching `theme.sync_status`.
- Whether upload entries keep the same `"date"` field as backups. Assumption: yes, derived the same way, only the sort key and the `"kind"` field differ.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/data-safety.md#rules-for-every-piece`
- `docs/data-safety.md#facts-the-plan-must-not-guess`
- `docs/data-safety.md#done`
- `docs/data-safety.md#piece-2`


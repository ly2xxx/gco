# Build log: 029-data-safety-piece-1-safe-github

## Phase 1: Safe push core and status detail

Status: passed. Files changed: `data.py`, `tests/test_github_push_safety.py` (new).

Added `_PUSH_LOCK`, `missing_state_sections()` and `push_state_now()` (disabled / refill once from GitHub / blocked with the missing sections / export inside the lock / ok or failed), `_record_sync_status(status, detail="")`, and a single 409 retry in `github_push_state` through nested `_get_sha()` and `_put()` helpers. Nine tests prove behaviours 1-9 and 19 with a fake `urlopen`, patched paths in `tmp_path` and no secrets.

Commands:
- `sdlc_stage.py verify --feature 029-data-safety-piece-1-safe-github --phase 1` → passed (`python -m pytest tests/test_github_push_safety.py -v`: 9 passed).
- `python -m pytest tests/test_state_backup_on_save.py -q` → 4 passed (the plan's observable check).

Deviations:
- `data.py` did not import `threading` at module level (the plan assumed it did; the old `_schedule_github_push` imported it inside the function). Added `import threading` after the existing import line, as the plan's lock needs it.
- `_put()` returns the PUT's success instead of `None`, so the existing check `resp.status in (200, 201)` is kept rather than assuming success; behaviour is unchanged.
- The retry tests build their 409 `urlopen` with one shared helper (`_conflicting_urlopen`) instead of two copies; the assertions are the plan's.

## Phase 2: Coalesced scheduling and opt-out saves

Status: passed. Files changed: `data.py`, `tests/test_github_push_safety.py`.

`_schedule_github_push()` now sets `_PUSH_PENDING` and starts one daemon `_push_worker` only when none is alive; the worker calls `push_state_now()` while a push is pending, and `wait_for_github_push(timeout)` returns True once nothing is pending or running. The five `save_*` take a keyword-only `push=True`, and `import_app_state` saves every section with `push=False`, then schedules one push.

Commands:
- `sdlc_stage.py verify --feature 029-data-safety-piece-1-safe-github --phase 2` → attempt 1 failed (`test_restore_pushes_the_imported_state_once`: 0 PUTs), attempt 2 passed (16 passed).
- `python -m pytest tests/test_github_push_safety.py -q` five times in a row → 16 passed each time (the threaded tests are not flaky).

Deviations:
- `export_app_state()` stamps `export_date` with the time of each export, so the two tests that compare a pushed state with a fresh export compare everything except `export_date` (`_without_export_date`); the burst test also checks the last push carries the latest announcement.
- `test_restore_pushes_the_imported_state_once` saves one score row before exporting. Attempt 1 failed because the plan's `_save_live_sections()` exports `"scores": []`; restoring that writes a header-less `scores.csv` that `load_scores()` cannot read (`pandas.errors.EmptyDataError`), so the push raised before any request. The push code was right; the test data was not.
- The import test compares the five save calls as a set (the plan allows this): `import_app_state` keeps its existing order.

Follow-up outside this plan: restoring a backup with zero score rows makes `load_scores()` raise `EmptyDataError` (a pre-existing bug in `import_app_state`/`save_scores`, reproducible on main). Not fixed here.

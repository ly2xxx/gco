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

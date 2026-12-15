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

## Phase 3: Admin-facing push outcomes

Status: passed. Files changed: `theme.py`, `pages/6_💾_API_Data.py`, `tests/test_github_push_safety.py`.

`theme.sync_status` shows a bilingual warning (Chinese first) for a `blocked` status, naming the missing sections and saying nothing was pushed so GitHub still holds the last good state. "Push to GitHub Now" calls `data.push_state_now()` and reports ok, failed, disabled or (through `sync_status`) blocked; the page no longer imports or calls `github_push_state` or `_record_sync_status`.

Commands:
- `sdlc_stage.py verify --feature 029-data-safety-piece-1-safe-github --phase 3` → attempts 1 and 2 failed (the four page tests: `StreamlitPageNotFoundError` from the page's `st.page_link`), attempt 3 run with `--full` passed: whole suite (`python -m pytest -q`: 590 passed, 2 skipped; `behave`: 6 features, 17 scenarios passed) and the Verify blocks of phases 1, 2 and 3 (24 passed).

Deviations:
- `theme.sync_status(st_module)` takes the Streamlit module and reads the status itself through `data.get_sync_status()`; the plan's snippets passed a status dict instead. Followed the code: the blocked branch reads `s.get("detail")`, the page's blocked branch calls `sync_status(st)` (the status `push_state_now()` just recorded), and `test_blocked_sync_status_warning_is_bilingual_and_names_missing_sections` stubs `data.get_sync_status` and runs `theme.sync_status(st)`. Same test names and assertions.
- The page fixture also sets `GITHUB_TOKEN` and `GITHUB_REPO` secrets (the push button renders only when GitHub sync is configured), stubs `data.github_load_state` (the page reads it in an expander) and stubs `streamlit.page_link`: the page links to `pages/7_🧪_Scorecard_Lab.py` relative to the app's entrypoint, which AppTest cannot resolve when the page itself is the entrypoint (patching `PagesManager.uses_pages_directory`, as the League tests do, was not enough). No existing test ran this page.
- The admin gate is `auth.is_admin_user()`: the fixture sets `ADMIN_TOKEN` in secrets and the `admin` query parameter, as `tests/test_scorecard_review_ui.py` does.

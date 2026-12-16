# Data safety: status

Design: [`docs/data-safety.md`](../../docs/data-safety.md) · Base branch: `main` · State: complete

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: Safe GitHub saves | 029-data-safety-piece-1-safe-github | #171 | #175 (phases #172-#174) | merged |
| 2: Startup restore never overwrites | 030-data-safety-piece-2-startup-restore | #177 | #180 (phases #178-#179) | merged |
| 3: Review counts that add up | 031-data-safety-piece-3-review-counts | #182 | #185 (phases #183-#184) | merged |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged`.

## Decisions

- The user chose: a push with missing sections first refills them from GitHub, then is blocked if any are
  still missing; startup restores only missing data/ files and previewed uploads are kept apart as
  `gco_upload_*.json`; the five review counts are one group, counted from 18 read holes when possible, and
  the hole-total warning only compares complete cards; Claude merges each piece's pull request when green
  (the design pull request is the user's).
- Made here: one push worker with a lock instead of a thread per save; one retry on a 409; `save_*` get a
  keyword-only `push=True` so a restore pushes once.
- Found while verifying (2026-12-15): the reported "submitting Game 1 twice gives 36 holes" is the review
  form, not the scores table: two approvals of the same round still leave one row.

## Next

Nothing: all three pieces are merged. On main (`5f5c338`): `python -m pytest -q` 617 passed, 2 skipped;
`behave` 17 scenarios passed.

## Deviations and follow-ups

- Piece 1: built as planned except where the code differed: `threading`/`time` were not imported at module
  level (added); `theme.sync_status` takes the Streamlit module and reads the status itself, so the page's
  blocked branch calls `sync_status(st)`; tests compare pushed states without `export_date`; the page test
  stubs `streamlit.page_link`. Verify passed (590 passed, 2 skipped; behave 17 scenarios); CI green.
- Follow-up (pre-existing, not fixed): restoring a backup with zero score rows writes a header-less
  `scores.csv`, and `load_scores()` then raises `EmptyDataError`.
- Follow-up (Ollama review, advisory): `push_state_now()` lets an `export_app_state()` exception escape
  rather than returning `failed`; only the manual push button is exposed, and the API Data page already
  calls `export_app_state()` on load, so it fails earlier in that case. `import_app_state({})` now schedules
  a push of unchanged state (harmless).
- Piece 2: built as planned except where the code differed: `scores.csv` is CSV (the plan's test read it as
  JSON); the page's upload test carries an `export_date` (the page rejects one without it); the page fixture
  reuses piece 1's admin gate, secrets and `github_load_state` stub. Verify passed first time (605 passed,
  2 skipped; behave 17 scenarios); CI green.
- Follow-up (Ollama review, advisory): `list_backups()` skips a `gco_backup_*.json` without a
  `YYYYMMDD_HHMMSS` stamp in its name. All 10 files in `backup/` on main match, and every writer creates that
  form, so nothing is hidden today. `upload_backup_name` uses the current time when `export_date` cannot be
  read (the page validates it first).
- Piece 3: built as planned except where the code differed: the hole total is summed only once all 18
  holes are present (the plan's sum would raise KeyError on 17); the mismatch entry's `holes` stays the
  hole total, as before; the UI tests use the file's AppTest fixture (there is no page-module helper);
  the count group is chosen before the existing int conversion; the design's `double_bogeys` is
  `double_bogeys_or_worse`. Verify passed first time (617 passed, 2 skipped; behave 17 scenarios); CI green
  on the push run (the bot-opened pull request's own CI run waits for approval, as on piece 2).
- Follow-up (Ollama review, advisory): the card's count group is chosen by a non-blank count, not by key
  presence, so a card whose only count is `None` uses the saved round. `scorecard_field_updates` never
  emits `None` or an empty `gross`, so neither this nor its second concern (an empty-string `gross`) can
  reach `validate` or the form from the reader.

# Data safety

A QA run on 2026-12-15 found four ways the app can lose or garble league data: overlapping GitHub
pushes, a push of built-in defaults over the real state, a previewed upload restored at startup, and
a review form that mixes a new card's counts with the old round's. This epic fixes all four so
admins can save, restore and approve without losing data. It is built in 3 pieces, one SDLC feature
each, in order. Each piece builds on the code the earlier ones merged: extend those files, never
redesign them.

## Rules for every piece

- **Where the code goes**: `data.py` holds all persistence (data/ files, backup/, GitHub). Pages call
  `data` functions; they never call `urllib` or write data/ files themselves. Keep every public name
  in `data.py` and its signature working: other pages, `features/steps/data_layer_steps.py` and the
  tests import them.
- **The data/ files are the live state.** `SCORES_FILE`, `EVENTS_FILE`, `ANNOUNCEMENTS_FILE`,
  `CUP_FILE`, `OUTING_FILE`. A section whose file is missing is not real data: `load_*` then falls
  back to the newest backup, then to `DEFAULT_*` / `_sample_scores()`.
- **Messages to admins** are bilingual, Chinese first then English, as in `theme.sync_status`.
- **Tests**: pytest files in `tests/`, one new file per piece unless the piece says otherwise. No
  network, no secrets, no real data/: patch `data.urllib.request.urlopen`, `streamlit.secrets`,
  `data.DATA_DIR` and the `*_FILE` paths with `monkeypatch` and `tmp_path`, as
  `tests/test_state_backup_on_save.py` does. Page behaviour is tested with
  `streamlit.testing.v1.AppTest`, as `tests/test_scorecard_review_ui.py` does. The whole suite
  (`python -m pytest -q && behave --format progress`) must still pass.
- **Never in scope**: a database for app state, changing the gco_state.json format, the scorecard
  reader or its model prompt, the player submit flow, visual restyling.

## Facts the plan must not guess

Read from the code on 2026-12-15 (main at 37a8bbe). Use these exactly.

- `data.py` before piece 1 (see Done for now): `_schedule_github_push()` started a new daemon thread per call; each thread runs
  `export_app_state()` then `github_push_state(state)` then `_record_sync_status("ok"|"failed")`, or
  `_record_sync_status("disabled")` when `_gh_headers()` or `_gh_api_url()` is None. Every `save_*`
  (`save_scores(df)`, `save_events(list)`, `save_announcements(list)`, `save_cup(dict)`,
  `save_outing(dict)`) writes its file then calls `_schedule_github_push()`.
- `data.py`: `import_app_state(state)` calls up to five `save_*` in a row (so up to five pushes).
  It is called by the Restore button in `pages/6_💾_API_Data.py` and by the BDD steps.
- `data.py`: `github_push_state(state) -> bool` GETs the file's `sha`, then PUTs with it, and on
  success calls `github_push_backup(state)`. It returns False on any error, a 409 included.
- `data.py`: `github_load_state() -> dict | None` (None on any error); `_sync_github_to_local(state)`
  writes each section to its data/ file only when that file is missing.
- `data.py`: `_record_sync_status(status)` writes `{"status", "time"}` to `SYNC_STATUS_FILE`;
  `get_sync_status()` reads it. `theme.sync_status(st)` shows `ok`, `disabled`, and a warning for
  anything else.
- `pages/6_💾_API_Data.py`: "Push to GitHub Now" calls `github_push_state(export_app_state())`
  directly and then `_record_sync_status`.
- `data.py`: `_load_latest_backup()` returns the newest `backup/gco_backup_*.json` (sorted by name)
  as `(dict, path)`; `_GLOBAL_BACKUP` holds it. Before piece 2, `_sync_backup_to_local()` also replaced
  data/ files older (mtime) than the backup file; see Done.
- `pages/6_💾_API_Data.py`: an uploaded JSON is written to `BACKUP_DIR / dest_name`, where
  `dest_name` is the upload's own name if it matches `gco_backup_\d{8}_\d{6}\.json`, else
  `gco_backup_<export_date as YYYYMMDD_HHMMSS>.json`. `list_backups()` returns
  `[{"filename", "path", "date", "data"}]`, newest name first; the Restore picker shows
  `f"{filename} ({date})"`.
- `scorecard_workflow.py`: `validate` sets each read player's `fields` to
  `league_scorecard.scorecard_field_updates(found_fields, known_venues=...)` (only fields the reader
  found) and adds `{"type": "hole_total_mismatch", "player", "holes", "gross"}` whenever any
  `hole_scores` were read and their sum differs from `fields.get("gross") or 0`.
- `league_scorecard.py`: `scorecard_score_type_counts(pars, hole_scores)` returns the five counts
  (`COUNT_FIELD_KEYS`) or None unless both have all holes 1-18; `coerce_par_values(raw)` and
  `coerce_hole_scores(raw)` return `dict[int, int]` from int or str keys; `HOLE_NUMBERS` is 1..18.
  `selected_player_scorecard_updates` is how admin Save uses them.
- `pages/3_🏆_League.py`: `_review_form_values(submission, picked)` fills each field from
  `picked["fields"]`, else from the saved round (`_review_existing_row`, mapped by
  `REVIEW_SCORE_COLUMNS`), else `REVIEW_DEFAULTS` — field by field, which mixes counts.
- `scorecard_workflow.decide` returns `"invalid"` when the five counts total more than 18.
- Tests that pin today's behaviour and must change on purpose:
  `tests/test_scorecard_workflow.py::test_checks_include_hole_mismatch_and_existing_score` (2 holes
  read, expects a mismatch: piece 3 makes it 18 holes).

## Done

- **Piece 1** (#175): `data.py` has `push_state_now() -> "ok"|"failed"|"disabled"|"blocked"` (holds
  `_PUSH_LOCK`; refills missing sections from GitHub once, else blocks), `missing_state_sections()`,
  `wait_for_github_push(timeout=10) -> bool`, `_record_sync_status(status, detail="")`, and a single 409
  retry in `github_push_state`. `_schedule_github_push()` runs one coalescing worker. `save_*(...,
  *, push=True)`; `import_app_state` saves with `push=False` and schedules one push. `theme.sync_status`
  shows `blocked`; API Data "Push to GitHub Now" calls `data.push_state_now()`. Tests:
  `tests/test_github_push_safety.py` (fixtures `data_root`, `github`; autouse `drain_after_test`).
- **Piece 2** (#180): `_sync_backup_to_local()` fills only missing data/ files. Uploads are saved as
  `backup/gco_upload_<YYYYMMDD_HHMMSS>.json` via `data.upload_backup_name(original_name, export_date)`,
  with `UPLOAD_PREVIEW_MESSAGE` on the page. `list_backups()` returns both kinds newest timestamp first,
  each with `"kind": "backup"|"upload"`; the Restore picker marks uploads ` · upload`.
  `_load_latest_backup()` still reads only `gco_backup_*`. Tests: `tests/test_startup_backup_restore.py`.
- **Piece 3** (#185): `scorecard_workflow` `validate` replaces the reader's five counts with
  `scorecard_score_type_counts(...)` when the card has all 18 pars and hole scores, and adds
  `hole_total_mismatch` only with all 18 holes and a `gross`. `_review_form_values` on the League page
  fills the five counts as one group: from the card if it has any non-blank count, else from the saved
  round, a missing one 0. Tests: `tests/test_scorecard_workflow.py`, `tests/test_scorecard_review_ui.py`.
- Test fact: a test that runs `pages/6_💾_API_Data.py` in `AppTest` must stub `streamlit.page_link`
  (its Lab link is relative to the app entrypoint) and set `GITHUB_TOKEN`/`GITHUB_REPO` secrets for the
  push section to render; see `api_data_page` in `tests/test_github_push_safety.py`.

## Piece 1: Safe GitHub saves

Saves reach GitHub one at a time, a restore pushes once, and default or sample data never
overwrites the real state on GitHub.

- `data.push_state_now() -> str`: holds a module lock `_PUSH_LOCK` for its whole run and returns one
  of `"ok"`, `"failed"`, `"disabled"`, `"blocked"`. Order: `"disabled"` when GitHub is not
  configured; `missing_state_sections()`; if any are missing, `github_load_state()` and
  `_sync_github_to_local(...)` once, then check again; still missing: `"blocked"` with no PUT; else
  `export_app_state()` (read now, inside the lock) and `github_push_state(...)`. It records the result
  with `_record_sync_status(status, detail)`; `detail` names the missing sections when blocked.
- `data.missing_state_sections() -> list[str]`: of `["scores", "events", "announcements", "cup",
  "outing"]`, those whose data/ file does not exist.
- `_record_sync_status(status: str, detail: str = "")` also writes `"detail"`.
- `_schedule_github_push()` no longer starts a thread per call: it sets a pending flag and starts one
  daemon worker only if none is alive; the worker calls `push_state_now()` while the flag is set
  (clearing it first), so a burst of saves ends in one or two pushes holding the latest state.
  `data.wait_for_github_push(timeout: float = 10) -> bool` waits until no push is pending or running.
- `github_push_state`: on HTTP 409 from the PUT, GET the sha again and PUT once more.
- `save_*(..., *, push: bool = True)`: `push=False` writes the file without scheduling a push.
  `import_app_state` saves every section with `push=False`, then calls `_schedule_github_push()` once.
- `theme.sync_status`: status `"blocked"` shows a warning that names the sections and says nothing
  was pushed so GitHub still holds the last good state.
- API Data "Push to GitHub Now" calls `push_state_now()` and shows its outcome (blocked included).
- Tests in `tests/test_github_push_safety.py`: concurrent `_schedule_github_push()` calls never
  overlap PUTs and the last push holds the latest save; a restore makes one PUT to the state file;
  a missing section that GitHub can refill is pushed; one it can't is `"blocked"` with no PUT; a 409
  is retried once; `"disabled"` without secrets.

## Piece 2: Startup restore never overwrites

A restart never replaces live data with a backup, and an upload made only to preview is never
loaded by itself.

- `_sync_backup_to_local()` writes a backup section to data/ only when that file is missing; the
  mtime comparison is removed.
- Uploads on the API Data page are saved as `backup/gco_upload_<YYYYMMDD_HHMMSS>.json`, through a new
  `data.upload_backup_name(original_name: str, export_date: str) -> str` (timestamp from a
  `gco_backup_`/`gco_upload_` name when it has one, else from `export_date`). The success message
  says it is saved for preview and restores only through Restore.
- `_load_latest_backup()` still reads only `gco_backup_*.json`, so uploads never become
  `_GLOBAL_BACKUP`.
- `list_backups()` lists both kinds, newest timestamp first (not by full name), each with
  `"kind": "backup" | "upload"`; the Restore picker label shows `· upload` for uploads.
- Tests in `tests/test_startup_backup_restore.py`: an existing data/ file older than the newest
  backup is left as it is; a missing one is written; an upload is excluded from
  `_load_latest_backup()` but listed by `list_backups()` in timestamp order; `upload_backup_name`
  cases.

## Piece 3: Review counts that add up

An admin reviewing a re-submitted round sees the new card's counts, never a mix with the old
round's, and no false "holes don't add up" warning.

- `scorecard_workflow` `validate`: after `scorecard_field_updates`, when
  `scorecard_score_type_counts(coerce_par_values(read["pars"]), coerce_hole_scores(hole_scores))`
  is not None, its five counts replace the reader's (as admin Save does). `hole_total_mismatch` is
  added only when all 18 holes were read and `fields` has `gross`.
- `_review_form_values`: the five counts are one group. If `picked["fields"]` has any count, all
  five come from it, a missing one as 0. Only if it has none do all five come from the saved round,
  else 0. Date, venue, net, gross and stableford keep today's field-by-field rule.
- Tests: in `tests/test_scorecard_workflow.py`, 18 read holes replace the reader's counts; fewer
  holes keep them; no mismatch with 17 holes or without gross; update
  `test_checks_include_hole_mismatch_and_existing_score` to 18 holes. In
  `tests/test_scorecard_review_ui.py`: saved round 18 bogeys, card `pars 10, double_bogeys 8`
  prefills `0, 0, 10, 0, 8`; a card with no counts still prefills the saved round's five.

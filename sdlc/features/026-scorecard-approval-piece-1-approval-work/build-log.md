# Build log: 026-scorecard-approval-piece-1-approval-work

## Phase 1: Configuration, dependencies, submissions and in-memory store

- Files: `requirements.txt`, `pyproject.toml`, `uv.lock`, `scorecard_workflow.py`, `tests/test_scorecard_workflow.py` (PR #146).
- Verify: `python -m pytest tests/test_scorecard_workflow.py tests/test_dependency_floors.py -v` — passed (22).
- Deviations:
  - `_setting` calls `league_scorecard._configured_value((name,))`: it takes a sequence of names, and the
    plan's bare string would have been read one character at a time. A test pins the call.
  - `upload_code_matches` compares UTF-8 bytes (`hmac.compare_digest` rejects non-ASCII `str`).
  - `uv lock` added only the new packages (langgraph 1.2.25, langgraph-checkpoint-postgres 3.2.1, psycopg 3.3.9,
    psycopg-pool 3.3.3 and their dependencies); no locked version changed.

## Phase 2: Read, validate, pause and review

- Files: `scorecard_workflow.py`, `tests/test_scorecard_workflow.py` (PR #147).
- Verify: `python -m pytest tests/test_scorecard_workflow.py -v` — passed (24).
- Deviations: `validate` stores each read player's normalised fields as `player["fields"]` in the read (the
  admin form in piece 3 prefills from them); a reader exception becomes an `unreadable_card` check. Extra
  tests: the exception path, and a placeholder round (Gross 0) is not an existing score.

## Phase 3: Decisions and Save-equivalent write-back

- Files: `scorecard_workflow.py`, `tests/test_scorecard_workflow.py` (PR #148).
- Verify: `python -m pytest tests/test_scorecard_workflow.py -v` — passed (34).
- Deviations: `decide` returns `"invalid"` for an unknown action or bad fields (non-numeric or negative
  counts too). Extra test: the upload name is found by `find_saved_scorecard`, so approved cards show in the
  League form's saved-scorecard preview like saved ones.

## Phase 4: Postgres store, durable resume and CI

- Files: `scorecard_workflow.py`, `tests/test_scorecard_workflow.py`, `tests/test_scorecard_workflow_postgres.py`,
  `.github/workflows/ci.yml` (PR #149; one CI line fixed on the feature branch afterwards).
- Verify: `python -m pytest tests/test_scorecard_workflow.py tests/test_scorecard_workflow_postgres.py -v` —
  passed (40, 2 skipped without a database). With `GCO_TEST_DB_URL` pointing at a local Postgres 16, the two
  Postgres tests passed; the CI job `postgres` (Postgres 17) passed on the feature branch.
- Deviations:
  - The CI job copies `ci.yml`'s style (`uv python install`, `uv sync --all-extras --dev`) and runs
    `uv run python -m pytest …`: `uv run pytest` does not put the repo root on `sys.path` (`import data` failed).
  - `open_workflow` gives the pool `timeout=10`, so an unreachable database reports after 10 s instead of 30 s,
    and closes the pool when setup fails (extra test).
- Not testable here: Supabase's session pooler, and a paused Supabase project. A dead URL was checked by hand:
  `open_workflow()` returns `unavailable_reason` "couldn't get a connection after 10.00 sec".

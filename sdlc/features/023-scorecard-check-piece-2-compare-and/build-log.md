# Build log: 023-scorecard-check-piece-2-compare-and

## Phase 1: Compare reads through one check table

- Files: `pages/7_🧪_Scorecard_Lab.py`, `tests/test_scorecard_lab.py`, `tests/test_scorecard_schema_format.py`. PR #114.
- Verify: `python -m pytest tests/test_scorecard_lab.py tests/test_scorecard_schema_format.py tests/test_scorecard_check.py tests/test_scorecard_check_shared_wiring.py tests/test_league_verification_table_wiring.py -v` → passed (69 in the two Lab files).
- Deviations:
  - Since piece 1 the buttons only choose the `traces` list and the page renders once, so there is one `_render_reads(traces)` call, not three call sites; `test_lab_page_renders_traces_through_one_function` checks that single call.
  - `_render_reads` is annotated (`traces: list[league_scorecard.ScorecardReadTrace]`), so the source test looks for `def _render_reads(`.
  - The equal-reads, shading and two-par-row tests use a local `_replies` fake (one reply per format) rather than reusing the existing body literal. Added `test_compare_both_player_missing_from_one_read_gets_a_dash_row` for the spec's missing-player assumption.
  - `test_compare_both_prefixes_fields_captions` uses the `ollama_stub` and `one_image` fixtures from `tests/test_scorecard_lab.py`; `LAB_PAGE` already existed there, so no `LAB_PATH` was added.
  - The `"Compare both"` source assertion in `test_lab_page_renders_traces_through_one_function` follows the button's new multi-line call.

## Phase 2: Newest-first picker and saved-card download

- Files: `pages/7_🧪_Scorecard_Lab.py`, `tests/test_scorecard_lab.py`. PR #115.
- Verify: the phase's pytest command → passed (71 in the two Lab files); `python -m pytest -q` → 434 passed. Full feature verification against `main` (pytest and `behave --format progress`): PASSED, 17 scenarios.
- Deviations:
  - The page keeps `import pathlib` (already used) instead of adding `from pathlib import Path`; undated names sort last with key `(1, name)` (dated keys are negative), same order as the plan's `-1`.
  - The picked name variable is `picked` (was `selected`), initialised to `None` with the other source values, so the download only appears for a picked card.
  - Tests use the existing real 1×1 `PNG` constant instead of a PIL helper. AppTest's download-button proto has no file name or MIME field: the test checks the media URL ends in `.jpg` (from the guessed MIME) and that the page passes `file_name=picked, mime=mimetypes.guess_type(picked)[0]`.
  - `test_lab_source_has_no_writers_or_session_state` still forbids `open(` as well (the page reads with `read_bytes`).

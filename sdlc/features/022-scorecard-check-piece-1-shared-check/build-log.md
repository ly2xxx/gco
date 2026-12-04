# Build log: 022-scorecard-check-piece-1-shared-check

## Phase 1: Shared renderer

- Files: `scorecard_check.py` (new), `tests/test_scorecard_check.py` (new). PR #107.
- Verify: `python -m pytest tests/test_scorecard_check.py -v` → 8 passed.
- Deviations:
  - Column config uses `column_config.Column(width=42)`, as the League page does today, not `TextColumn`, so the League tables look exactly the same.
  - Shading is a column-wise `Styler.apply` (axis 0) rather than row-wise; the shaded cells are the same.
  - `SCORECARD_CHECK_INCOMPLETE` is split over two adjacent string literals (same value) to stay under the 127-character line limit.
  - Styler tests read the selectors from the `<style>` block of `to_html()`; the cell ids alone list every cell.

## Phase 2: League page uses the shared renderer

- Files: `pages/3_🏆_League.py`, `tests/test_league_verification_table_wiring.py`. PR #108.
- Verify: `python -m pytest tests/test_league_verification_table_wiring.py -v` → 9 passed (the `admin_page` tests unchanged).
- Deviations: `_picked = scorecard_read_result.players[selected_player_index]` stays before the call (the call uses `_picked`). `VERIFICATION_ROW_LABELS` was also removed from the imports, now unused.

## Phase 3: Lab preview and consolidated trace

- Files: `pages/7_🧪_Scorecard_Lab.py`, `tests/test_scorecard_lab.py`, `tests/test_scorecard_schema_format.py`. PR #109.
- Verify: `python -m pytest tests/test_scorecard_lab.py tests/test_scorecard_schema_format.py -v` → 59 passed.
- Deviations:
  - The plan's `_render_trace` used fields the trace doesn't have (`trace.fmt`, `trace.elapsed`, `trace.failure_reason`, `trace.players`, `trace.notes`, `trace.pars`); the code uses `trace.response_format`, `trace.elapsed_seconds` and `trace.result.*`.
  - A pasted reply is not encoded as image bytes (it would show "Cannot preview this file" on every paste); `test_admin_preview_warns_for_non_image_bytes` picks the non-image `JPEG` file instead.
  - The `real_png` fixture points `SCORECARD_IMAGES_DIR` at `tmp_path` like `one_image`, without patching `_scorecard_image_names` or `chdir`.
  - Images are found with `at.get("imgs") + at.get("image")` (streamlit 1.68 reports `image`).
  - `test_compare_both_runs_two_traces_on_one_image` and `test_compare_both_is_inert_for_paste_source` looked for `st.subheader`; they now look for the check captions.

## Phase 4: Cross-page invariants and full pytest regression

- Files: `tests/test_scorecard_check_shared_wiring.py` (new). PR #110.
- Verify: `python -m pytest -q` → 422 passed. Full feature verification against `main` (pytest and `behave --format progress`): PASSED, 17 scenarios.
- Deviations: `league_scorecard.py` imports streamlit lazily inside `_configured_value` (to read secrets), so the invariant checks module-level imports only.

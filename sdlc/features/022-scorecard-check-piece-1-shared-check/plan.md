<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/scorecard-check.md#rules-for-every-piece,docs/scorecard-check.md#facts-the-plan-must-not-guess,docs/scorecard-check.md#piece-1@f5aa87b -->
## Approach
Add one shared `scorecard_check.py` renderer that moves the League constants and warning text unchanged, then wire the League page and the Scorecard Lab to it. Keep the League page visually identical, add the Lab’s left-hand card preview and consolidated trace, and prove each step with focused pytest files before a final full-suite regression gate.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The League page and the Scorecard Lab draw the hole-by-hole check through the same shared check module; the League page keeps its caption, columns, cells, "-" for unread holes, incomplete caption and mismatch warning text. | 1, 2, 3, 4, 5, 6, 22 | 1 (renderer), 2 (League), 3 (Lab) |
| The Lab shows the chosen card image in a left column as soon as a file is chosen, before any button; when the bytes are not an image it shows the warning `Cannot preview this file: <error>` and the page does not fail. | 13, 14, 15 | 3 |
| The Lab read result shows one summary caption, an error for a failure reason, note captions or `No notes`, the raw reply in an expander, the shared check per player, and one fields/counts caption, with no `st.subheader` or `st.table` trace layout. | 16, 17, 18, 19, 20, 21, 22, 23, 24 | 3 |
| The shared check renders par rows then score rows, uses "-" for unread holes, shows the incomplete caption once, and shades differing score-row cells and prefixes mismatch warnings only when two or more score rows are present. | 4, 5, 6, 7, 8, 9, 10, 11, 12 | 1 |
| The Lab remains admin-only and writes nothing; `league_scorecard.py` is not edited and remains free of pandas and Streamlit. | 25, 26, 27 | 3 (Lab), 4 (source invariants) |
| The existing tests still pass. | 28 | 4 |

## Phase 1: Shared renderer

<!-- phase: 1 -->
<!-- targets: scorecard_check.py, tests/test_scorecard_check.py -->
<!-- frozen: league_scorecard.py, pages/3_🏆_League.py, pages/7_🧪_Scorecard_Lab.py, tests/test_league_verification_table_wiring.py, tests/test_scorecard_lab.py, tests/test_scorecard_schema_format.py -->

**Goal:** `scorecard_check.render_scorecard_check` renders the shared hole-by-hole check exactly as specified, with unit tests proving rows, dashes, totals, shading, incomplete captions and mismatch warnings.

**Changes:**
- `scorecard_check.py`: create the module with:
  - imports: `from collections.abc import Mapping`, `import pandas as pd`, `import league_scorecard`.
  - constants:
    - `SCORECARD_CHECK_LABEL: str = "逐洞核对 Hole-by-hole check"`
    - `SCORECARD_CHECK_COLUMN_WIDTH: int = 42`
    - `SCORECARD_CHECK_INCOMPLETE: str` — copy the exact existing assignment from `pages/3_🏆_League.py` verbatim; do not retype the string.
    - `SCORECARD_CHECK_DISAGREE_STYLE: str = "background-color: rgba(220, 80, 60, 0.35)"`
  - exact signature:
    ```python
    def render_scorecard_check(
        st_module,
        label: str,
        pars: dict[str, Mapping[int, int]],
        scores: dict[str, Mapping[int, int]],
        gross: dict[str, object],
    ) -> None:
    ```
  - build one frame for `list(pars.items()) + list(scores.items())`: for each row call `league_scorecard.scorecard_verification_row(holes)`, zip the returned `list[int | None]` with `league_scorecard.VERIFICATION_TABLE_COLUMNS`, and convert every `None` cell to `"-"` and every other cell to `str(value)`; index order is par rows first, then score rows.
  - front columns: `league_scorecard.VERIFICATION_TABLE_COLUMNS[:9] + ["Out"]`; back columns: `league_scorecard.VERIFICATION_TABLE_COLUMNS[9:18] + ["In", "Total"]`.
  - column config: `{column: st_module.column_config.TextColumn(width=SCORECARD_CHECK_COLUMN_WIDTH) for column in league_scorecard.VERIFICATION_TABLE_COLUMNS}`.
  - emit exactly one `st_module.caption(f"{SCORECARD_CHECK_LABEL} · {label}")`.
  - render `st_module.dataframe(front_table, column_config=narrow)` then `st_module.dataframe(back_table, column_config=narrow)`.
  - when `len(scores) >= 2`, wrap each rendered front/back table in a pandas `Styler` whose `apply(axis=1)` returns `SCORECARD_CHECK_DISAGREE_STYLE` only for score-row cells in columns where the score rows’ text values are not all equal; par-row cells and equal score-row columns get `""`. When `len(scores) < 2`, pass plain DataFrames, never a Styler.
  - incomplete caption: compute `any(league_scorecard.scorecard_verification_row(holes)[-1] is None for holes in scores.values())`; if true, emit `st_module.caption(SCORECARD_CHECK_INCOMPLETE)` exactly once after the two tables.
  - mismatch warnings: iterate `scores.items()`; read `total = league_scorecard.scorecard_verification_row(holes)[-1]` and `gross_value = gross.get(row_name)`. Skip when `total is None`, `gross_value is None`, or `total == gross_value`. Otherwise use the existing bilingual `st.warning` f-string copied verbatim from `pages/3_🏆_League.py`, substituting `total` and `gross_value` in the same positions. When `len(scores) >= 2`, prefix that warning with `f"{row_name}: "`; otherwise emit it without a prefix.
- `tests/test_scorecard_check.py`: add an in-process fake Streamlit recorder:
  - `FakeSt.caption(text)` appends to `captions`.
  - `FakeSt.warning(text)` appends to `warnings`.
  - `FakeSt.dataframe(data, column_config=None)` appends `(data, column_config)` to `dataframes`.
  - `FakeSt.column_config.TextColumn(width)` returns a small marker such as `("TextColumn", width)`.
  - use `table.data if hasattr(table, "data") else table` to inspect plain data; for Styler assertions use `styler.to_html()` and assert `row<r>_col<c>` selectors are present or absent.
  - no fixtures need teardown; use plain function-local fake objects.

**Definition of done:**
- [ ] `tests/test_scorecard_check.py`, `test_render_scorecard_check_draws_caption_front_and_back_text_tables`: proves spec behaviours 2, 3 and 4. Assert one caption equals `"逐洞核对 Hole-by-hole check · 王"`; assert front columns `["1".."9", "Out"]` and back columns `["10".."18", "In", "Total"]`; assert index order is `["Par", "Score"]`; assert every cell is a string and `PAR`/`SCORE` values match; assert every `column_config` value has width `42`.
- [ ] `tests/test_scorecard_check.py`, `test_render_scorecard_check_uses_dash_and_no_partial_totals`: proves spec behaviours 4, 5 and 6. Use one score row missing hole 9; assert front score cells are `["6"] * 8 + ["-", "-"]`, back score cells are `["6"] * 9 + ["54", "-"]`, and `SCORECARD_CHECK_INCOMPLETE` appears exactly once.
- [ ] `tests/test_scorecard_check.py`, `test_render_scorecard_check_single_score_row_never_shades`: proves spec behaviour 7. Capture both rendered tables and assert neither is a Styler and neither HTML contains `SCORECARD_CHECK_DISAGREE_STYLE`.
- [ ] `tests/test_scorecard_check.py`, `test_render_scorecard_check_shades_only_differing_score_cells_with_two_score_rows`: proves spec behaviour 8. Use one par row and two score rows that differ in hole 1 only; assert front HTML contains `row1_col0` and `row2_col0`, does not contain `row1_col1`/`row2_col1`; assert back HTML contains the differing `Total` cell selector and not the equal `In` cell selector.
- [ ] `tests/test_scorecard_check.py`, `test_render_scorecard_check_warns_without_prefix_for_one_score_row`: proves spec behaviours 9 and 12. Total `90`, gross `93`: assert one warning contains `"add up to 90"` and `"93"` and does not start with `"Score: "`. With gross `None`, assert no warning.
- [ ] `tests/test_scorecard_check.py`, `test_render_scorecard_check_prefixes_warnings_with_two_score_rows`: proves spec behaviour 10. Two mismatching score rows `"A"` and `"B"`: assert warnings start with `"A: "` and `"B: "` and still contain the copied bilingual mismatch text.
- [ ] `tests/test_scorecard_check.py`, `test_render_scorecard_check_incomplete_caption_once_and_no_incomplete_warning`: proves spec behaviour 11. Two score rows, one with `Total is None` and a present gross: assert `SCORECARD_CHECK_INCOMPLETE` appears once and no warning mentions that incomplete row.
- [ ] `tests/test_scorecard_check.py`, `test_render_scorecard_check_empty_rows_still_render`: proves spec behaviour 6. One empty par row and one empty score row: assert both tables contain `"Par"` and `"Score"` rows filled with `"-"`, and the incomplete caption appears once.

**Verify:**
```bash
python -m pytest tests/test_scorecard_check.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: League page uses the shared renderer

<!-- phase: 2 -->
<!-- targets: pages/3_🏆_League.py, tests/test_league_verification_table_wiring.py -->
<!-- frozen: scorecard_check.py, league_scorecard.py, pages/7_🧪_Scorecard_Lab.py, tests/test_scorecard_check.py -->

**Goal:** The League selected-player check is one `render_scorecard_check(...)` call and the existing admin page tests still show the same caption, tables, dashes and warnings.

**Changes:**
- `pages/3_🏆_League.py`:
  - add `from scorecard_check import render_scorecard_check`.
  - remove the local `SCORECARD_CHECK_LABEL`, `SCORECARD_CHECK_COLUMN_WIDTH` and `SCORECARD_CHECK_INCOMPLETE` assignments; they now live only in `scorecard_check.py`.
  - remove `scorecard_verification_table` and `VERIFICATION_TABLE_COLUMNS` from the `league_scorecard` import list if they become unreferenced; keep `selected_player_hole_scores`, `st`, `data`, and all other existing imports.
  - inside `if valid_player_selected:` and within the existing `with scorecard_table_column:` block, replace the inline table-building body with exactly:
    ```python
    render_scorecard_check(
        st,
        _picked.label,
        {"Par": scorecard_read_result.pars},
        {"Score": selected_player_hole_scores(scorecard_read_result, selected_player_index)},
        {"Score": _picked.found_fields.get("gross")},
    )
    ```
  - do not change the surrounding `st.columns(...)`, image column, image rendering, player selector, form, save logic, or any other League page behavior.
- `tests/test_league_verification_table_wiring.py`: update only the three named source tests:
  - `test_read_result_is_stored_and_rendered_beside_image_before_save`: keep the one `st.columns(` assertion, image/table column names, `st.image(` before `render_scorecard_check(`, and form-before-Save assertion. Replace old `st.dataframe(`/`scorecard_verification_table(` assertions with assertions that `render_scorecard_check(` is present and no `st.dataframe(` appears in `_block()`.
  - `test_invalid_selection_keeps_image_and_skips_dataframe`: keep `st.image(` before `if valid_player_selected:`; assert `render_scorecard_check(` is inside that guard and no `st.dataframe(` appears in `_block()`; keep the existing `any(...)` assertion.
  - `test_table_uses_stored_result_not_score_form_keys`: extract the `render_scorecard_check(` call from `_block()` and assert it contains `_picked.label`, `scorecard_read_result.pars`, `selected_player_hole_scores(scorecard_read_result, selected_player_index)`, and `_picked.found_fields.get("gross")`; assert no `st.session_state`, no score-form keys and no `LEAGUE_SCORECARD_WIDGET_KEYS` in that call.
  - leave all `admin_page` tests unchanged; they are the behaviour proof.

**Definition of done:**
- [ ] `tests/test_league_verification_table_wiring.py::test_read_result_is_stored_and_rendered_beside_image_before_save`: proves spec behaviour 1. Assert the shared call is present, the image renders first, and no inline table builder remains in the check block.
- [ ] `tests/test_league_verification_table_wiring.py::test_invalid_selection_keeps_image_and_skips_dataframe`: proves the image stays when no valid player is selected and the shared check call is guarded by `if valid_player_selected:`.
- [ ] `tests/test_league_verification_table_wiring.py::test_table_uses_stored_result_not_score_form_keys`: proves the shared call uses the stored read result, not form/session score keys.
- [ ] Unchanged admin tests in `tests/test_league_verification_table_wiring.py` pass: `test_picked_players_pars_and_scores_are_shown_front_and_back_nine`, `test_unread_hole_shows_a_dash_and_no_partial_totals`, `test_switching_the_card_player_switches_the_table`, `test_table_keeps_the_read_values_when_the_form_is_edited_and_saved`, `test_card_without_hole_data_still_fills_the_form`. These prove the League caption, columns, cells, `"-"`, incomplete caption and one-row mismatch warning stay the same.
- [ ] No teardown needed beyond pytest’s `monkeypatch` restoring the page module/data stubs; no servers or threads are started.

**Verify:**
```bash
python -m pytest tests/test_league_verification_table_wiring.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Lab preview and consolidated trace

<!-- phase: 3 -->
<!-- targets: pages/7_🧪_Scorecard_Lab.py, tests/test_scorecard_lab.py, tests/test_scorecard_schema_format.py -->
<!-- frozen: scorecard_check.py, pages/3_🏆_League.py, league_scorecard.py, tests/test_scorecard_check.py, tests/test_league_verification_table_wiring.py -->

**Goal:** The Scorecard Lab shows the selected card in a left preview column without button clicks, and renders each trace with the new summary, notes, raw expander, shared per-player check and one fields/counts caption.

**Changes:**
- `pages/7_🧪_Scorecard_Lab.py`:
  - add `from scorecard_check import render_scorecard_check`; keep `scorecard_score_type_counts` imported from `league_scorecard`.
  - ensure `image_bytes` is resolved on every rerun before the preview block, not only inside a button branch. Reuse the existing pure selection logic: picker `Path(...).read_bytes()`, uploader `.getvalue()`, paste `.encode("utf-8")`. Pass that same variable into `_read`.
  - after the existing `"Read scorecard"` and `"Compare both"` button definitions, add:
    ```python
    if image_bytes:
        image_column, results = st.columns([1, 2])
        with image_column:
            try:
                st.image(image_bytes)
            except Exception as exc:
                st.warning(f"Cannot preview this file: {exc}")
    else:
        results = st.container()
    ```
  - collect traces into a local `traces` list from the button handlers instead of rendering immediately, then render under the results area:
    ```python
    with results:
        for trace in traces:
            _render_trace(trace)
    ```
  - replace `_render_trace(trace) -> None` with:
    ```python
    def _render_trace(trace) -> None:
        fmt = trace.fmt
        st.caption(f"**{fmt}** · {trace.model} · {trace.image_bytes:,} bytes · {trace.elapsed:.1f} s")
        if trace.failure_reason:
            st.error(trace.failure_reason)
        players = trace.players or []
        if players:
            notes = trace.notes or []
            if notes:
                for note in notes:
                    st.caption(note)
            else:
                st.caption("No notes")
        with st.expander(f"Raw reply ({fmt})"):
            st.code(trace.raw_body)
        pars = trace.pars or {}
        for player in players:
            holes = player.hole_scores or {}
            found = player.found_fields or {}
            render_scorecard_check(
                st,
                player.label,
                {"Par": pars},
                {"Score": holes},
                {"Score": found.get("gross")},
            )
            counts = scorecard_score_type_counts(pars, holes) or {}
            parts = [f"{key} {value}" for key, value in found.items()]
            parts.extend(f"{key} {value}" for key, value in counts.items())
            st.caption(" · ".join(parts))
    ```
  - remove all Lab `st.subheader(...)`, `st.table(...)` and `**Model:**` / `**Response format:**` / `**Image size:**` / `**Elapsed:**` / `**Failure reason:**` trace markdown lines.
  - keep the admin gate unchanged, keep action labels `"Read scorecard"` and `"Compare both"` with key `"lab_compare_both"`, and add no `st.session_state`, no writes, no `save_scores`, and no `github_upload_image`.
- `tests/test_scorecard_lab.py`:
  - update the named layout-pinning tests to the new structure: `test_picker_missing_directory_renders_without_picker`, `test_admin_paste_run_renders_players_without_network`, `test_admin_paste_run_handles_none_score_counts`, `test_admin_picker_file_read_uses_file_bytes`, `test_admin_page_shows_failure_reason`, `test_admin_page_before_button_renders_no_trace`, both note-caption tests, and `test_admin_lab_defaults_and_source_choices`.
  - update `test_admin_page_shows_failure_reason` to assert `at.error` contains the reason and the summary caption is still present.
  - update `test_admin_page_before_button_renders_no_trace` to assert no summary caption / raw expander / check table is present before any click, while a selected preview may render if bytes are selected.
  - add `real_png_image` fixture by copying `one_image` but writing the real 1×1 `PNG` constant from `tests/test_league_verification_table_wiring.py` under `tmp_path / league_scorecard.SCORECARD_IMAGES_DIR`, monkeypatching the Lab `_scorecard_image_names` to return that filename, and `monkeypatch.chdir(tmp_path)`.
  - add `test_admin_picked_real_png_shows_preview_before_button`: run `_lab()`, select the real PNG with `_pick(at)`, assert `len(at.get("imgs")) == 1`, assert no trace summary yet, and assert `at.exception == []`.
  - add `test_admin_preview_warns_for_non_image_bytes`: use `_lab()` and `_paste(at, "not an image")`, assert a warning starts with `"Cannot preview this file:"` and `at.exception == []`.
  - add `test_admin_no_bytes_has_no_preview_or_warning`: with `_lab()`, assert `at.get("imgs") == []` and no warning starts with `"Cannot preview this file:"`.
  - add `test_lab_no_note_caption_without_players`: submit a reply with no players and assert no note caption and no `No notes` caption appear.
  - add `test_lab_trace_layout_has_no_legacy_markdown_or_tables`: read `LAB_PAGE` source and assert `"st.subheader(" not in source`, `"st.table(" not in source`, `"**Model:**" not in source`, `'st.expander(f"Raw reply ({fmt})")' in source`, and `"render_scorecard_check(" in source`.
  - assert fields/counts caption format in the paste-run test: one caption equals `" · ".join([...found_fields...] + [...counts...])` with `"key value"` items.
  - cleanup is automatic: `monkeypatch` restores patched names, `tmp_path` removes files, and no server/thread fixtures are used.
- `tests/test_scorecard_schema_format.py`: update `test_lab_page_renders_traces_through_one_function` to assert the Lab source contains `render_scorecard_check(`, no `st.subheader(`, no `st.table(`, and no `**Model:**`; keep its existing one-function/consolidated-trace intent.

**Definition of done:**
- [ ] `tests/test_scorecard_lab.py::test_admin_picked_real_png_shows_preview_before_button`: proves spec behaviour 13. Real 1×1 PNG selected from the picker shows exactly one `st.image` before any button click.
- [ ] `tests/test_scorecard_lab.py::test_admin_preview_warns_for_non_image_bytes`: proves spec behaviour 14. Non-image bytes show `st.warning("Cannot preview this file: ...")` and no uncaught exception.
- [ ] `tests/test_scorecard_lab.py::test_admin_no_bytes_has_no_preview_or_warning`: proves spec behaviour 15. No bytes means no preview image and no preview warning.
- [ ] `tests/test_scorecard_lab.py::test_admin_paste_run_renders_players_without_network`: proves spec behaviours 16, 18 and 22. Assert the summary caption format, raw reply `st.code`, one shared check table per player, and one fields/counts caption.
- [ ] `tests/test_scorecard_lab.py::test_admin_page_shows_failure_reason`: proves spec behaviour 17. Assert `st.error(reason)` and the summary caption.
- [ ] `tests/test_scorecard_lab.py::test_admin_paste_run_shows_one_caption_per_note`: proves spec behaviour 19. Each note is a caption and `"No notes"` is absent.
- [ ] `tests/test_scorecard_lab.py::test_admin_paste_run_shows_no_notes_caption_when_no_notes`: proves spec behaviour 20. Exactly one `"No notes"` caption appears when players exist and notes are empty.
- [ ] `tests/test_scorecard_lab.py::test_lab_no_note_caption_without_players`: proves spec behaviour 21. No note caption and no `"No notes"` caption appear when no players were read.
- [ ] `tests/test_scorecard_lab.py::test_admin_paste_run_handles_none_score_counts`: proves spec behaviour 23. When `scorecard_score_type_counts` returns `None`, the fields/counts caption still renders from `found_fields` and the page does not raise.
- [ ] `tests/test_scorecard_lab.py::test_lab_trace_layout_has_no_legacy_markdown_or_tables`: proves spec behaviour 24. No trace `st.subheader`, `st.table`, or `**Model:**` lines remain; raw reply expander and shared renderer are present.
- [ ] `tests/test_scorecard_lab.py::test_non_admin_lab_shows_only_the_api_data_error` and `tests/test_scorecard_lab.py::test_lab_source_has_no_writers_or_session_state` still pass unchanged, proving spec behaviours 25 and 26.
- [ ] `tests/test_scorecard_schema_format.py::test_lab_page_renders_traces_through_one_function` proves the Lab renders through the one shared trace path and the one shared check renderer.

**Verify:**
```bash
python -m pytest tests/test_scorecard_lab.py tests/test_scorecard_schema_format.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Cross-page invariants and full pytest regression

<!-- phase: 4 -->
<!-- targets: tests/test_scorecard_check_shared_wiring.py -->
<!-- frozen: scorecard_check.py, pages/3_🏆_League.py, pages/7_🧪_Scorecard_Lab.py, league_scorecard.py, tests/test_scorecard_check.py, tests/test_league_verification_table_wiring.py, tests/test_scorecard_lab.py, tests/test_scorecard_schema_format.py -->

**Goal:** Both pages visibly use the shared check, the Lab has no write/session-state or legacy trace layout, `league_scorecard.py` has no pandas/Streamlit imports, and the full pytest suite passes.

**Changes:**
- `tests/test_scorecard_check_shared_wiring.py`: add source-invariant tests using `REPO_ROOT = Path(__file__).resolve().parents[1]` and `read_text(encoding="utf-8")`:
  - `test_both_pages_call_the_shared_renderer`: assert `"render_scorecard_check("` is in both `pages/3_🏆_League.py` and `pages/7_🧪_Scorecard_Lab.py`; assert `"scorecard_verification_table("` is not in the League source; assert `"st.subheader("`, `"st.table("`, and `"**Model:**"` are not in the Lab source.
  - `test_lab_has_no_writers_or_session_state`: assert `"save_scores"`, `"github_upload_image"`, and `"st.session_state"` are not in the Lab source.
  - `test_league_scorecard_imports_are_pandas_and_streamlit_free`: assert `"import pandas"`, `"from pandas"`, `"import streamlit"`, and `"from streamlit"` are not in `league_scorecard.py`.
  - `test_lab_admin_gate_text_is_present`: assert `"Unauthorized: You need admin privileges to access this page."` is in the Lab source.
- No production files change in this phase.

**Definition of done:**
- [ ] `tests/test_scorecard_check_shared_wiring.py::test_both_pages_call_the_shared_renderer`: proves the two pages are wired to `scorecard_check.render_scorecard_check` and the League/Lab legacy table layouts are gone.
- [ ] `tests/test_scorecard_check_shared_wiring.py::test_lab_has_no_writers_or_session_state`: proves spec behaviour 26 at source level.
- [ ] `tests/test_scorecard_check_shared_wiring.py::test_league_scorecard_imports_are_pandas_and_streamlit_free`: proves spec behaviour 27.
- [ ] `tests/test_scorecard_check_shared_wiring.py::test_lab_admin_gate_text_is_present`: proves the admin gate text was not removed while adding the preview/trace layout.
- [ ] `python -m pytest -q` exits zero and collects tests, proving spec behaviour 28 for the pytest suite; the pipeline’s final verification additionally runs `behave --format progress`. No network, secrets, servers, or manual steps are used.

**Verify:**
```bash
python -m pytest -q
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The shared renderer could shade the wrong cells or shade when only one score row exists; Phase 1’s Styler/HTML tests catch this.
- The incomplete caption could be emitted more than once or a partial segment total could leak through; Phase 1’s dash/total tests and Phase 2’s League admin tests catch this.
- The bilingual League mismatch warning text or prefixing could drift; Phase 1 warning tests and Phase 2’s unchanged admin tests catch this.
- The League page could stop showing the image before the check or reintroduce inline table construction; Phase 2 source and admin tests catch this.
- The Lab preview could be gated behind a button, throw on non-image bytes, or render before/without the left column; Phase 3 preview tests catch this.
- The Lab trace could keep old `st.subheader`/`st.table`/markdown layout, lose the raw expander, or skip the fields caption when counts are `None`; Phase 3 trace and source tests catch this.
- A page could accidentally add session-state or write calls, or `league_scorecard.py` could acquire pandas/Streamlit imports; Phase 3’s existing no-writer test and Phase 4 source invariants catch this.
- Existing tests outside the touched files could regress from import or layout changes; Phase 4’s full `python -m pytest -q` catches pytest regressions, and the pipeline’s final `behave --format progress` catches BDD regressions.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/022-scorecard-check-piece-1-shared-check/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/022-scorecard-check-piece-1-shared-check`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.


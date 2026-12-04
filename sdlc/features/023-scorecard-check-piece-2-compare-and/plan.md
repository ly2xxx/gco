<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/scorecard-check.md#rules-for-every-piece,docs/scorecard-check.md#facts-the-plan-must-not-guess,docs/scorecard-check.md#done,docs/scorecard-check.md#piece-2@8edda13 -->
## Approach
Refactor the Lab’s one-trace renderer into `_render_reads(traces)` so Compare both draws one shared `render_scorecard_check` table per player with `Par`, `json`, and `schema` rows and exact disagreeing-cell shading, while single reads keep one `Score` row. Then filter and sort saved scorecard images newest first, relabel the picker, and add a download button only in the saved-card preview branch. `scorecard_check.py`, `league_scorecard.py`, and the League page stay unchanged.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| Compare both reads the chosen card once in each format and shows each player once in one check table with a Par row and one score row per format; a single read or a pasted reply still shows its one read. | 1, 2, 7, 8, 9, 10, 11, 16 | 1 |
| Disagreeing holes are shaded exactly, equal reads have no shaded score cells, and differing pars appear as separate json and schema par rows while equal pars appear once. | 3, 4, 5, 6 | 1 |
| Saved cards are listed newest first by timestamp, non-image files are omitted, and the picker is labelled "Scorecard file (newest first)". | 12, 13 | 2 |
| A picked saved card shows exactly one download button carrying its file name and MIME type; an uploaded image shows no download button. | 14, 15 | 2 |
| The League page and shared hole-by-hole check behave as before, and the scorecard read module remains free of pandas and Streamlit. | 17, 18, 19 | 1, 2 |
| The existing tests still pass. | 20 | 1, 2 |

## Phase 1: Compare reads through one check table
<!-- phase: 1 -->
<!-- targets: pages/7_🧪_Scorecard_Lab.py, tests/test_scorecard_lab.py, tests/test_scorecard_schema_format.py -->
<!-- frozen: scorecard_check.py, league_scorecard.py, pages/3_🏆_League.py, tests/test_scorecard_check.py, tests/test_league_verification_table_wiring.py, tests/test_scorecard_check_shared_wiring.py -->

**Goal:** Compare both renders one check table per player with `Par`, `json`, and `schema` rows, while Read scorecard and pasted replies still render one table with `Par` and `Score`.

**Changes:**
- `pages/7_🧪_Scorecard_Lab.py`: remove `_render_trace(trace)` and add `def _render_reads(traces) -> None:`. `traces` is a `list[league_scorecard.ScorecardReadTrace]` containing one trace for Read scorecard/paste and `[json_trace, schema_trace]` for Compare both.
- In `_render_reads`, first loop over `traces` in order and move the existing per-trace header code from `_render_trace` unchanged before any player table. That block is the one that already emits the summary caption, `st.error(reason)` when a reason exists, notes captions or `"No notes"`, and `with st.expander(f"Raw reply ({trace.response_format})")` containing the existing raw-reply `st.code(...)`. Do not re-derive any of those strings.
- After all trace headers, compute `player_count = max(<the exact trace player-list length expression used by the old `_render_trace`> for trace in traces)`. For each `index in range(player_count)`, build `entries = [(trace, <the exact player entry at index expression used by the old `_render_trace`> if index < <the exact trace player-list length expression> else None) for trace in traces]`.
- Build `labels` from distinct non-`None` `entry.label` values in trace order, then set `label = " / ".join(labels)`.
- Build `pars_by_trace` using the exact card-level pars expression that the old `_render_trace` passed as `{"Par": pars}`. For two traces, if `pars_by_trace[0] != pars_by_trace[1]`, set `par_rows = {f"Par ({traces[0].response_format})": pars_by_trace[0], f"Par ({traces[1].response_format})": pars_by_trace[1]}`. Otherwise set `par_rows = {"Par": pars_by_trace[0]}`. With one trace, use `{"Par": pars_by_trace[0]}`.
- Build `scores` and `gross` in trace order. The score row name is `"Score"` when `len(traces) == 1`, else `trace.response_format`. For a missing player entry, put `{}` in `scores` and `None` in `gross`; otherwise use the exact `entry.hole_scores` and `entry.found_fields.get("gross")` expressions used by the old `_render_trace`.
- Call `render_scorecard_check(st, label, par_rows, scores, gross)` once per player index. Then for each non-`None` entry in trace order, compute `counts = league_scorecard.scorecard_score_type_counts(<the exact card-level pars expression>, entry.hole_scores) or {}` and render the existing `"key value · ..."` caption built from `{**entry.found_fields, **counts}`. When there are two traces, prefix that caption with `f"**{trace.response_format}** · "`.
- Change Read scorecard and pasted-reply call sites to `_render_reads([trace])`; change Compare both to `_render_reads([json_trace, schema_trace])`. Keep the existing paste-source guard so Compare both in paste source performs no `_read` call and leaves the pasted trace as the only rendered trace.
- Add `help=` to the existing Compare both button while keeping label `"Compare both"` and key `"lab_compare_both"`: `help="Reads the card in both formats and shades the holes they disagree on."`.
- Do not introduce `st.subheader(`, `st.table(`, or `**Model:**` anywhere in the Lab.
- `tests/test_scorecard_schema_format.py`: update `test_compare_both_runs_two_traces_on_one_image` to assert exactly two recorded payloads, one with `format == "json"` and one with `format == scorecard_players_schema()`, and each rendered `at.dataframe[i].value.index` is `["Par", "json", "schema"]` for one player.
- `tests/test_scorecard_schema_format.py`: update `test_lab_page_renders_traces_through_one_function` so it asserts `LAB_PATH` source defines `def _render_reads(traces)`, does not contain `_render_trace`, and contains at least three `_render_reads(` call sites covering Read scorecard, pasted reply, and Compare both.
- `tests/test_scorecard_schema_format.py`: add a local fake for Compare both that returns a valid players-reply body for `payload["format"] == "json"` and a copy of that body for the schema format; reuse the same valid body literal already used by the existing compare test.
- `tests/test_scorecard_lab.py`: add `LAB_PATH = Path(__file__).resolve().parents[1] / "pages" / "7_🧪_Scorecard_Lab.py"` if not already present, and add source-order assertions for `_render_reads`.

**Definition of done:**
- [ ] `tests/test_scorecard_schema_format.py`, test `test_compare_both_runs_two_traces_on_one_image`: start the Lab with `one_image`, click `Compare both` via the existing `_button` helper, assert exactly two calls recorded and the payload `format` values are `"json"` and `scorecard_players_schema()`, then assert every rendered dataframe value has index `["Par", "json", "schema"]` and there are two dataframes for the one player.
- [ ] `tests/test_scorecard_schema_format.py`, test `test_compare_both_equal_reads_have_one_par_row_and_no_shading`: return the same valid players-reply body for both formats, click `Compare both`, assert row index `["Par", "json", "schema"]`, and assert `SCORECARD_CHECK_DISAGREE_STYLE` is absent from the joined `getattr(getattr(frame.proto.arrow_data, "styler", None), "styles", "")` values.
- [ ] `tests/test_scorecard_schema_format.py`, test `test_compare_both_shades_exactly_disagreeing_score_cells`: return json scores of 5 on every hole and schema scores of 4 on hole 1 and 5 elsewhere with equal pars, click `Compare both`, join the Styler CSS, and assert the front table contains `row1_col0`, `row2_col0`, `row1_col9`, `row2_col9`; assert the back table contains `row1_col10`, `row2_col10`; assert the joined CSS contains no `row0_col`, no front `_col1`, and no back `_col9`.
- [ ] `tests/test_scorecard_schema_format.py`, test `test_compare_both_different_pars_render_two_par_rows`: return json pars all 4 and schema pars all 5, click `Compare both`, assert front and back dataframe indices are `["Par (json)", "Par (schema)", "json", "schema"]`, assert `list(front.loc["Par (json)"])` are all `"4"`, and assert `list(front.loc["Par (schema)"])` are all `"5"`.
- [ ] `tests/test_scorecard_schema_format.py`, test `test_read_scorecard_renders_one_score_row_without_shading`: click `Read scorecard` with the existing format fixture, assert every rendered dataframe index is `["Par", "Score"]`, and assert `SCORECARD_CHECK_DISAGREE_STYLE` is absent from all Styler CSS strings.
- [ ] `tests/test_scorecard_schema_format.py`, test `test_lab_page_renders_traces_through_one_function`: read `LAB_PATH`, assert `def _render_reads(traces)` appears exactly once, assert `_render_trace` does not appear, and assert `_render_reads(` appears at least three times.
- [ ] `tests/test_scorecard_lab.py`, test `test_admin_paste_run_renders_one_score_row_without_shading`: use the existing `body` fixture and `_paste(at, body)`, then assert `at.dataframe` rows are `["Par", "Score"]` and no Styler CSS contains `SCORECARD_CHECK_DISAGREE_STYLE`.
- [ ] `tests/test_scorecard_lab.py`, test `test_compare_both_prefixes_fields_captions`: after Compare both, assert `_captions(at)` contains one caption starting with `"**json** · "` and one starting with `"**schema** · "`.
- [ ] `tests/test_scorecard_lab.py`, test `test_render_reads_renders_headers_before_player_tables`: inspect the `_render_reads` source block and assert the first `for trace in traces:` header loop index is before the `for index in range(player_count):` player-table loop.
- [ ] `tests/test_scorecard_lab.py`, test `test_render_reads_loops_to_max_player_count_and_joins_labels`: inspect the `_render_reads` source block and assert it uses `max(`, `range(player_count)`, `" / ".join(labels)`, and calls `render_scorecard_check(` inside that loop.
- [ ] `tests/test_scorecard_lab.py`, test `test_lab_compare_both_help_mentions_both_formats_and_shading`: read `LAB_PATH`, locate the `"Compare both"` button block, and assert it contains `help=`, `"both formats"`, and both `"shad"` and `"disagree"`.
- [ ] `tests/test_scorecard_check_shared_wiring.py` remains unchanged and passes: Lab still calls `render_scorecard_check(`, contains no `st.subheader(`, `st.table(`, or `**Model:**`, contains no `save_scores`, `github_upload_image`, or `st.session_state`, and `league_scorecard.py` has no module-level pandas/streamlit import.
- [ ] `tests/test_scorecard_check.py` and `tests/test_league_verification_table_wiring.py` remain unchanged and pass, proving the shared renderer and League page still behave as before.

**Verify:**
```bash
python -m pytest tests/test_scorecard_lab.py tests/test_scorecard_schema_format.py tests/test_scorecard_check.py tests/test_scorecard_check_shared_wiring.py tests/test_league_verification_table_wiring.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Newest-first picker and saved-card download
<!-- phase: 2 -->
<!-- targets: pages/7_🧪_Scorecard_Lab.py, tests/test_scorecard_lab.py -->
<!-- frozen: scorecard_check.py, league_scorecard.py, pages/3_🏆_League.py, tests/test_scorecard_check.py, tests/test_league_verification_table_wiring.py, tests/test_scorecard_check_shared_wiring.py, tests/test_scorecard_schema_format.py -->

**Goal:** Saved scorecard images are listed newest first, non-images are excluded, the picker label is exact, and only a picked saved card gets one download button.

**Changes:**
- `pages/7_🧪_Scorecard_Lab.py`: ensure `import mimetypes`, `import re`, and `from pathlib import Path` are present; add only the missing ones.
- Replace `_scorecard_image_names()` with:
  ```python
  _TIMESTAMP_RE = re.compile(r"(?<!\d)(\d{14})(?!\d)")

  def _scorecard_image_names() -> list[str]:
      folder = Path(league_scorecard.SCORECARD_IMAGES_DIR)
      if not folder.is_dir():
          return []
      names = [
          path.name
          for path in folder.iterdir()
          if path.is_file()
          and path.suffix.lower() in league_scorecard.SCORECARD_IMAGE_SUFFIXES
      ]

      def key(name: str) -> tuple[int, str]:
          stamps = _TIMESTAMP_RE.findall(name)
          stamp = int(stamps[-1]) if stamps else -1
          return (-stamp, name)

      return sorted(names, key=key)
  ```
- Change only the picker label to exactly `"Scorecard file (newest first)"`; preserve the existing options, key, branch for a missing directory, and no-picker behaviour when the list is empty.
- In the picked saved-card preview branch, keep the existing preview bytes variable and selected saved-file name variable. After the existing image preview, add exactly:
  ```python
  st.download_button(
      "⬇️ Download",
      image_bytes,
      file_name=<picked name>,
      mime=mimetypes.guess_type(<picked name>)[0],
  )
  ```
  Do not add `st.download_button` to the uploaded-image preview branch.
- `tests/test_scorecard_lab.py`: add a local `_png_bytes() -> bytes` helper using `io.BytesIO` and `PIL.Image.new("RGB", (1, 1), "white").save(buffer, format="PNG")`.
- Update `test_picker_lists_files_sorted` to patch `league_scorecard.SCORECARD_IMAGES_DIR` to `str(tmp_path)`, write real PNG bytes to `new_20260101000000.png`, `upper_20250701000000.PNG`, `same_a_20250601000000.jpg`, `same_b_20250601000000.jpg`, `old_20250101000000.png`, and `no_stamp.webp`, and write `notes.txt` as a non-image. Run `_lab()` and assert `at.selectbox[0].label == "Scorecard file (newest first)"` and `list(at.selectbox[0].options) == ["new_20260101000000.png", "upper_20250701000000.PNG", "same_a_20250601000000.jpg", "same_b_20250601000000.jpg", "old_20250101000000.png", "no_stamp.webp"]`.
- Add `test_admin_picked_png_has_one_download_button`: patch `SCORECARD_IMAGES_DIR` to a `tmp_path` containing `card_20260101000000.jpg` with real PNG bytes, run `_lab()`, call the existing `_pick(at)` helper, then assert `len(at.get("download_button")) == 1`; assert its `proto.label == "⬇️ Download"`, `proto.file_name == "card_20260101000000.jpg"`, and `proto.mime == mimetypes.guess_type("card_20260101000000.jpg")[0]`.
- Add `test_admin_uploaded_png_has_no_download_button`: run `_lab()`, select the existing upload source by choosing the option from `at.radio[0].options` whose lowercased text contains `"upload"`, upload real PNG bytes through `at.get("file_uploader")[0].set_value([("card.png", _png_bytes(), "image/png")]).run()`, then assert `at.get("download_button") == []`.
- Update `test_lab_source_has_no_writers_or_session_state`: change the forbidden list to exactly `("save_scores", "github_upload_image", "st.session_state")` and assert those are absent, allowing `st.download_button`.

**Definition of done:**
- [ ] `tests/test_scorecard_lab.py`, test `test_picker_lists_files_sorted`: proves case-insensitive suffix filtering, omission of `notes.txt`, newest-first ordering by the last exact 14-digit run, missing-timestamp names last, and filename-ascending tie breaks after the timestamp.
- [ ] `tests/test_scorecard_lab.py`, test `test_admin_picked_png_has_one_download_button`: proves a picked saved image renders exactly one download button with label `"⬇️ Download"`, the picked file name, and `mimetypes.guess_type(<picked name>)[0]`.
- [ ] `tests/test_scorecard_lab.py`, test `test_admin_uploaded_png_has_no_download_button`: proves an uploaded image preview renders no download button.
- [ ] `tests/test_scorecard_lab.py`, test `test_lab_source_has_no_writers_or_session_state`: proves the Lab still contains no `save_scores`, `github_upload_image`, or `st.session_state` while allowing `download_button`.
- [ ] `tests/test_scorecard_lab.py`, test `test_picker_missing_directory_renders_without_picker`: existing test still passes and proves `_scorecard_image_names()` returns `[]` for a missing directory.
- [ ] `tests/test_scorecard_check_shared_wiring.py`, `tests/test_scorecard_check.py`, `tests/test_league_verification_table_wiring.py`, and `tests/test_scorecard_schema_format.py` pass unchanged, proving the shared renderer, League page, Compare both, and schema-format paths still behave as before.

**Verify:**
```bash
python -m pytest tests/test_scorecard_lab.py tests/test_scorecard_schema_format.py tests/test_scorecard_check.py tests/test_scorecard_check_shared_wiring.py tests/test_league_verification_table_wiring.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The refactor of `_render_trace` could drop trace header details or use a guessed player/pars/gross accessor. Phase 1’s source-order tests and final suite catch this because the code must reuse the existing expressions.
- Compare both could accidentally render two separate trace tables instead of one merged table. Phase 1’s updated compare test asserts one row index per player.
- Shading could include Par-row cells or equal score cells. Phase 1’s Styler-CSS test checks exact front/back cell selectors.
- Missing-player or missing-gross handling could raise or render the wrong row. Phase 1’s merged-row tests and final suite catch regressions.
- AppTest image previews raise `PIL.UnidentifiedImageError` on fake bytes; Phase 2’s picker/download tests write real 1×1 PNG bytes.
- Timestamp parsing or tie sorting could be wrong. Phase 2’s picker test checks newest first, missing timestamps last, and filename-ascending tie breaks.
- The download button could leak into the upload branch. Phase 2’s upload test asserts no download button after an uploaded image.
- Adding `st.download_button` could trip an over-broad Lab source test. Phase 2 explicitly narrows the forbidden list while keeping the no-writer/no-session-state guarantee.

## Open questions
None. The spec’s assumptions are adopted: the Compare both help text uses the Phase 1 wording, a player missing from one read contributes an empty hole mapping and no gross so its score row shows `-`, and timestamp ties sort by file name ascending.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/023-scorecard-check-piece-2-compare-and/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/023-scorecard-check-piece-2-compare-and`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.


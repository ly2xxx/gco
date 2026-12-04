# Scorecard check: one hole-by-hole view for the League page and the Lab

Admins can't judge a scorecard read without the card beside it. The Scorecard Lab
shows tables but no image, its hole tables run down the page instead of across like
the League page's, and Compare both puts two long stacks side by side with nothing
to say where they differ. This epic gives both pages one hole-by-hole renderer, puts
the card beside every read in the Lab, turns Compare both into one table per player
with the disagreeing holes shaded, and lets admins pick, preview and download saved
cards newest first. It is built in 2 pieces, one SDLC feature each, in order. Each
piece builds on the code the earlier ones merged: extend those files, never
redesign them.

## Rules for every piece

- **One renderer**: the hole-by-hole check is drawn only by
  `scorecard_check.render_scorecard_check` (new file `scorecard_check.py`, piece 1).
  Neither page builds the check tables itself.
- **League page looks and behaves the same**: `pages/3_🏆_League.py` changes only
  where piece 1 says. Same caption, columns, cells, "-" for unread holes, incomplete
  caption and mismatch warning text. Its AppTest tests in
  `tests/test_league_verification_table_wiring.py` (the `admin_page` ones) pass
  unchanged; only the three source tests named in piece 1 change.
- **The Lab** is `pages/7_🧪_Scorecard_Lab.py`, admin only (gate unchanged). It still
  writes nothing: no `save_scores`, `github_upload_image`, file writes or
  `st.session_state` keys. A download button is allowed (piece 2).
- **`league_scorecard.py` is not edited.** It stays free of pandas and streamlit.
- **Tests**: pytest under `tests/`, no network, no secrets, no files written outside
  `tmp_path`. Mock Ollama by monkeypatching `league_scorecard._post_ollama_generate`.
  Page tests use the helpers in `tests/test_scorecard_lab.py` (`_lab`, `_paste`,
  `_pick`, `one_image`). Every existing test keeps passing unchanged unless a piece
  names it.
- **Never in scope**: changes to the read itself (prompt, payload, schema, models),
  saving or uploading from the Lab, a gallery of all cards, the AI summary.

## Facts the plan must not guess

Read from the code on 2026-12-04. Use these exactly.

- `pages/3_🏆_League.py` defined (piece 1 moved them to `scorecard_check.py`): `SCORECARD_CHECK_LABEL = "逐洞核对 Hole-by-hole check"`,
  `SCORECARD_CHECK_COLUMN_WIDTH = 42`, and `SCORECARD_CHECK_INCOMPLETE` (copy the
  string exactly). Inside `if valid_player_selected:` it builds a text frame from
  `scorecard_verification_table(scorecard_read_result.pars,
  selected_player_hole_scores(scorecard_read_result, selected_player_index))`,
  captions `f"{SCORECARD_CHECK_LABEL} · {_picked.label}"`, shows
  `VERIFICATION_TABLE_COLUMNS[:9] + ["Out"]` then `[9:18] + ["In", "Total"]` with
  `st.dataframe(..., column_config=_narrow)`, then the incomplete caption when the
  Score total is None, else the bilingual `st.warning` when it differs from
  `_picked.found_fields.get("gross")`. Copy that warning text exactly.
- `league_scorecard.py`: `VERIFICATION_TABLE_COLUMNS` is "1".."18", "Out", "In",
  "Total"; `scorecard_verification_row(values) -> list[int | None]` gives those 21
  cells, totals None unless every hole of the segment is present.
  `scorecard_score_type_counts(pars, hole_scores) -> dict[str, int] | None`.
  `ScorecardPlayerEntry(index, label, found_fields, hole_scores)`.
  `SCORECARD_IMAGES_DIR = "scorecard_images"`,
  `SCORECARD_IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".gif")`.
  Saved names end in a 14-digit timestamp: `cup_F_P4_vs_P11_20260816222355.jpg`.
- The Lab today: `_render_trace(trace)` writes `**Model:**`, `**Response format:**`,
  `**Image size:**`, `**Elapsed:**`, `**Failure reason:**` markdown lines,
  `st.code(raw_body)`, then per player `st.subheader`, `st.table`s and note captions;
  `_scorecard_image_names()` sorts by name; buttons "Read scorecard" and
  "Compare both" (`key="lab_compare_both"`); `_read(response_format)` traces the image.
- `league_scorecard.py` has no module-level pandas or streamlit import; `_configured_value`
  imports streamlit lazily to read secrets.
- AppTest (streamlit 1.68): images are `at.get("image")` (`imgs` on older versions), download buttons
  `at.get("download_button")`, file uploaders `at.get("file_uploader")`.
  `at.dataframe[i].value` is the plain DataFrame even when a Styler was passed; the
  CSS is in `at.dataframe[i].proto.arrow_data.styler.styles`, one rule listing every
  shaded cell as `#T_<id>_row<r>_col<c>`. `st.image` raises
  `PIL.UnidentifiedImageError` on bytes that aren't an image, and the test `JPEG`
  constant in `tests/test_scorecard_lab.py` is not a real image; a real 1×1 PNG is
  `PNG` in `tests/test_league_verification_table_wiring.py`.

## Done

- Piece 1 (#111): `scorecard_check.py` holds `SCORECARD_CHECK_LABEL`, `SCORECARD_CHECK_COLUMN_WIDTH`,
  `SCORECARD_CHECK_INCOMPLETE`, `SCORECARD_CHECK_DISAGREE_STYLE` and
  `render_scorecard_check(st_module, label, pars, scores, gross)` (columns use
  `column_config.Column(width=42)`; shading is a column-wise `Styler.apply`). The League page
  calls it inside `if valid_player_selected:`. The Lab's `_render_trace(trace)` writes the summary
  caption, `st.error(reason)`, notes or "No notes", `st.expander("Raw reply (<fmt>)")`, then per
  player `render_scorecard_check(..., {"Par": pars}, {"Score": holes}, {"Score": gross})` and a
  `"key value · ..."` caption of `{**found_fields, **counts}`. Buttons build a `traces` list;
  Compare both currently renders the json and schema traces one after the other. The card shows in
  `st.columns([1, 2])` as soon as it is chosen. Tests: `tests/test_scorecard_check.py`,
  `tests/test_scorecard_check_shared_wiring.py`; Lab tests use `_captions(at)` and `_images(at)`
  and the `real_png` fixture in `tests/test_scorecard_lab.py`.
- Piece 2 (#116): `_render_reads(traces)` replaces `_render_trace`: per-trace headers, then one
  check per player index with a score row per read (`"Score"` alone, `"json"`/`"schema"` when
  comparing; a player one read missed gets an all-"-" row), `"Par (json)"`/`"Par (schema)"` when
  the pars differ, and fields captions prefixed `**<fmt>** · ` when comparing. Compare both has a
  `help=` tooltip. `_scorecard_image_names()` keeps image suffixes only, newest first by the last
  14-digit run (undated last); the picker is "Scorecard file (newest first)" and a picked card has
  a "⬇️ Download" button (`file_name=picked`). Tests in `tests/test_scorecard_schema_format.py`
  (`_replies`, `_compare`, `_styles`) and `tests/test_scorecard_lab.py`.

## Piece 1: Shared check and card beside the read

The League page and the Lab draw the hole-by-hole check with one function, and the
Lab shows the card on the left of every read, like the League page.

- New `scorecard_check.py` (imports pandas and `league_scorecard`; takes the
  streamlit module as a parameter, like `theme.hero`): the three moved constants,
  `SCORECARD_CHECK_DISAGREE_STYLE = "background-color: rgba(220, 80, 60, 0.35)"`, and
  `render_scorecard_check(st_module, label, pars, scores, gross) -> None` where
  `pars` and `scores` are `dict[str, Mapping[int, int]]` (row name → holes) and
  `gross` is `dict[str, object]` (score row name → gross read). It draws: the
  caption; front and back tables of text cells ("-" for None), rows = par rows then
  score rows, narrow columns; when there are 2+ score rows, a Styler that shades the
  score-row cells of each column where the score rows differ; the incomplete caption
  once if any score row's Total is None; per score row with a Total and a gross that
  differ, the League warning, prefixed `"<row>: "` only when there are 2+ score rows.
- League page: the body of `if valid_player_selected:` becomes one call,
  `render_scorecard_check(st, _picked.label, {"Par": scorecard_read_result.pars},
  {"Score": selected_player_hole_scores(scorecard_read_result,
  selected_player_index)}, {"Score": _picked.found_fields.get("gross")})`; remove
  the moved constants and now-unused imports. Update the source tests
  `test_read_result_is_stored_and_rendered_beside_image_before_save`,
  `test_invalid_selection_keeps_image_and_skips_dataframe` and
  `test_table_uses_stored_result_not_score_form_keys` to look for that call instead
  of `st.dataframe(` / `scorecard_verification_table(`.
- Lab: after the two buttons, when there are image bytes,
  `image_column, results = st.columns([1, 2])` with `st.image(image_bytes)` on the
  left (in try/except: on failure `st.warning(f"Cannot preview this file: {exc}")`);
  otherwise `results = st.container()`. The image shows as soon as a file is chosen,
  before any button. The trace renders in `results`: one caption
  `f"**{fmt}** · {model} · {image_bytes:,} bytes · {elapsed:.1f} s"`, `st.error(reason)`
  on failure, the note captions (or "No notes") when players were read, the raw
  reply in `st.expander(f"Raw reply ({fmt})")` with `st.code`, then per player
  `render_scorecard_check(st, player.label, {"Par": pars}, {"Score": holes},
  {"Score": gross})` and one caption of `found_fields` and counts as
  `"key value · key value"`. No `st.subheader`, `st.table` or `**Model:**` lines.
- Tests: new `tests/test_scorecard_check.py` for the renderer (rows, "-", shading
  only with 2+ score rows, prefixed warnings, incomplete caption once). Update the
  Lab tests that pin the old layout in `tests/test_scorecard_lab.py`
  (`test_picker_missing_directory_renders_without_picker`,
  `test_admin_paste_run_renders_players_without_network`,
  `test_admin_paste_run_handles_none_score_counts`,
  `test_admin_picker_file_read_uses_file_bytes`,
  `test_admin_page_shows_failure_reason`,
  `test_admin_page_before_button_renders_no_trace`, both note-caption tests,
  `test_admin_lab_defaults_and_source_choices`) and
  `test_lab_page_renders_traces_through_one_function` in
  `tests/test_scorecard_schema_format.py`. Add: a picked real PNG shows one image
  before any button.

## Piece 2: Compare table and newest-first picker

Compare both reads the card once per format and shows each player once, with a row
per format and the disagreeing holes shaded; saved cards are listed newest first
and can be downloaded.

- Replace `_render_trace` with `_render_reads(traces)`: the per-trace caption,
  error, notes and raw-reply expander for each trace, then for each player index
  (up to the most players any read has) one
  `render_scorecard_check(st, label, par_rows, scores, gross)`: `label` is the
  distinct labels joined with `" / "`; with one trace the score row is `"Score"`,
  with two it is each trace's `response_format` (`"json"`, `"schema"`); `par_rows`
  is `{"Par": pars}` when every read's pars are equal, else `{"Par (json)": …,
  "Par (schema)": …}`. One fields-and-counts caption per read, prefixed
  `f"**{row}** · "` when there are two. Read scorecard renders `[trace]`, Compare
  both `[json trace, schema trace]`, a pasted reply `[its trace]`.
- `_scorecard_image_names()`: only files whose lowercase suffix is in
  `SCORECARD_IMAGE_SUFFIXES`, newest first by the last 14-digit run in the name,
  names without one last. The selectbox label becomes
  `"Scorecard file (newest first)"`.
- Under the picked card's image: `st.download_button("⬇️ Download", image_bytes,
  file_name=<name>, mime=mimetypes.guess_type(<name>)[0])`; none for uploads.
  The Compare both button gets `help=` text saying it reads the card in both formats
  and shades the holes they disagree on.
- Tests: update `test_picker_lists_files_sorted` (newest first, non-images
  dropped), `test_lab_source_has_no_writers_or_session_state` (allow
  `download_button`) and, in `tests/test_scorecard_schema_format.py`,
  `test_compare_both_runs_two_traces_on_one_image` (one table with rows Par, json,
  schema). Add: compare shades exactly the disagreeing cells (styler CSS);
  differing pars give two par rows; a picked file has one download button with its
  name; an upload has none.

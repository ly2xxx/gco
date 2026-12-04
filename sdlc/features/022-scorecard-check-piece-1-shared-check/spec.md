<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/scorecard-check.md#rules-for-every-piece,docs/scorecard-check.md#facts-the-plan-must-not-guess,docs/scorecard-check.md#piece-1@c1238fb -->
## Summary
Adds a single shared hole-by-hole check renderer in `scorecard_check.py` and switches both the League admin scorecard page and the Scorecard Lab to use it. The League page keeps its existing check appearance and text, while the Lab gains a card preview beside each read and a consolidated trace layout.

## Behaviour
1. Given `pages/3_🏆_League.py` renders with a stored scorecard read result and a valid selected player, when the page reaches the selected-player check block, then it calls `render_scorecard_check(st, _picked.label, {"Par": scorecard_read_result.pars}, {"Score": selected_player_hole_scores(scorecard_read_result, selected_player_index)}, {"Score": _picked.found_fields.get("gross")})` and does not build the check with an inline `scorecard_verification_table(` or `st.dataframe(` call.
2. Given `render_scorecard_check` receives a label, pars, scores, and gross values, when it renders, then it emits exactly one caption equal to `f"{SCORECARD_CHECK_LABEL} · {label}"`.
3. Given `render_scorecard_check` renders any pars and scores, when it draws the tables, then the front table has columns `VERIFICATION_TABLE_COLUMNS[:9] + ["Out"]` and the back table has columns `VERIFICATION_TABLE_COLUMNS[9:18] + ["In", "Total"]`, with text cells and column width `SCORECARD_CHECK_COLUMN_WIDTH`.
4. Given `render_scorecard_check` receives pars and scores with row entries, when it draws the tables, then par rows appear before score rows and each cell is the row's value as text, or `"-"` when the corresponding `scorecard_verification_row` value is `None`.
5. Given a score row is missing any hole in a segment, when that row's total is rendered, then the segment total is `"-"` rather than a partial sum.
6. Given `render_scorecard_check` receives empty hole mappings for one par row and one score row, when it draws, then both tables still contain those par and score rows filled with `"-"` and the incomplete caption appears once.
7. Given `render_scorecard_check` receives exactly one score row, when it renders, then no `SCORECARD_CHECK_DISAGREE_STYLE` shading is applied.
8. Given `render_scorecard_check` receives two or more score rows, when score-row cells differ in a column, then only those differing score-row cells are shaded with `SCORECARD_CHECK_DISAGREE_STYLE`.
9. Given exactly one score row has a present Total and a present gross that differ, when `render_scorecard_check` renders, then the existing bilingual League mismatch warning is shown without a row-name prefix.
10. Given two or more score rows have present Totals and present grosses that differ, when `render_scorecard_check` renders, then each mismatch warning is prefixed with `"<row>: "` using that score row's key.
11. Given any score row has `Total` equal to `None`, when `render_scorecard_check` renders, then `SCORECARD_CHECK_INCOMPLETE` appears exactly once for the whole check and no mismatch warning is emitted for that incomplete row.
12. Given a score row has a present Total but no gross value, when `render_scorecard_check` renders, then no mismatch warning is emitted for that row.
13. Given the Lab is rendered as admin with selected image bytes, when the page reruns before "Read scorecard" or "Compare both" is clicked, then one `st.image` for those bytes renders in the left column of `st.columns([1, 2])` and the results area is to its right.
14. Given the Lab has selected bytes that are not an image, when the page reruns, then it shows `st.warning(f"Cannot preview this file: {exc}")` and no uncaught exception escapes the page.
15. Given the Lab has no image bytes, when it renders, then no preview image and no preview warning are shown, and the results area uses `st.container()`.
16. Given a Lab trace has `fmt`, `model`, `image_bytes`, and `elapsed`, when its result renders, then exactly one summary caption equals `f"**{fmt}** · {model} · {image_bytes:,} bytes · {elapsed:.1f} s"`.
17. Given a Lab trace has a failure reason, when its result renders, then `st.error(reason)` is shown.
18. Given a Lab trace is rendered, when the result is inspected, then the raw reply appears in `st.expander(f"Raw reply ({fmt})")` with `st.code` containing the raw reply body.
19. Given players were read and the trace has one or more notes, when the Lab renders, then each note appears as a caption and no `No notes` caption appears.
20. Given players were read and the trace has no notes, when the Lab renders, then exactly one `No notes` caption appears.
21. Given no players were read, when the Lab renders a trace, then no note caption and no `No notes` caption appear.
22. Given a Lab trace contains players, when each player is rendered, then `render_scorecard_check(st, player.label, {"Par": pars}, {"Score": holes}, {"Score": gross})` is called for that player and exactly one fields/counts caption follows, formatted from `found_fields` and score-type counts as `"key value · key value"`.
23. Given `scorecard_score_type_counts` returns `None` for a player, when that player is rendered in the Lab, then the fields/counts caption still renders from `found_fields` without raising an exception.
24. Given the Lab page source is inspected, when checking the trace layout, then there are no trace `st.subheader`, trace `st.table`, or `**Model:**` markdown lines.
25. Given the Lab is opened without admin access, when the page runs, then it shows only `Unauthorized: You need admin privileges to access this page.` and renders no Lab radio, text input, number input, selectbox, button, code, table, or file uploader.
26. Given the Lab page source is inspected, when checking for writes, then it contains no `save_scores`, `github_upload_image`, file-write calls, or `st.session_state` keys.
27. Given `league_scorecard.py` is imported by the test suite, when its imports are checked, then it imports neither pandas nor Streamlit.
28. Given the full pytest suite is run without network access, secrets, or manual steps, when the change is complete, then all existing tests pass and the updated source/Lab tests assert the shared renderer and consolidated trace layout.

## Interfaces
In new file `scorecard_check.py`:

```python
SCORECARD_CHECK_LABEL: str = "逐洞核对 Hole-by-hole check"
SCORECARD_CHECK_COLUMN_WIDTH: int = 42
SCORECARD_CHECK_INCOMPLETE: str  # move the exact existing string from pages/3_🏆_League.py unchanged
SCORECARD_CHECK_DISAGREE_STYLE: str = "background-color: rgba(220, 80, 60, 0.35)"

def render_scorecard_check(
    st_module,
    label: str,
    pars: dict[str, Mapping[int, int]],
    scores: dict[str, Mapping[int, int]],
    gross: dict[str, object],
) -> None
```

In `pages/3_🏆_League.py`:
- Replace the selected-player inline check body with the exact `render_scorecard_check(...)` call from criterion 1.
- Remove the moved `SCORECARD_CHECK_LABEL`, `SCORECARD_CHECK_COLUMN_WIDTH`, and `SCORECARD_CHECK_INCOMPLETE` definitions and now-unused imports.
- No other League page interface changes.

In `pages/7_🧪_Scorecard_Lab.py`:
- Use `render_scorecard_check(st, player.label, {"Par": pars}, {"Score": holes}, {"Score": gross})` for each player check.
- Keep the existing admin gate and existing public action labels `"Read scorecard"` and `"Compare both"` with key `"lab_compare_both"`.
- No new public Lab function signature is required beyond the shared renderer.

## Out of scope
- Changes to the scorecard read itself: prompt, payload, schema, or models.
- Saving or uploading from the Lab, including the Lab download button planned for piece 2.
- A gallery of all cards or the AI summary.
- League page changes beyond replacing its inline check with the shared call.
- Changes to the Lab admin gate.
- Editing `league_scorecard.py`; it stays free of pandas and Streamlit.

## Open questions
None.

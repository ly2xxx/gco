<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/scorecard-check.md#rules-for-every-piece,docs/scorecard-check.md#facts-the-plan-must-not-guess,docs/scorecard-check.md#done,docs/scorecard-check.md#piece-2@788cc5c -->
## Summary

This change makes the Scorecard Lab's Compare both render one shared hole-by-hole check per player, with a Par row and one score row per read, shading only the cells where the reads disagree. It also sorts saved scorecard images newest first and adds a download button for a picked saved card. The League page, the shared renderer, and the scorecard read module keep their current behaviour and interfaces.

## Behaviour

1. Given a chosen card in the Lab and an Ollama recorder, when the admin clicks Compare both, then exactly two Ollama payloads are posted for the same image bytes, one with `format == "json"` and one with `format == scorecard_players_schema()`.
2. Given the two Compare both traces are rendered, when `_render_reads([json_trace, schema_trace])` runs for a player whose reads have equal pars, then exactly one check table is drawn for that player with index rows `"Par"`, `"json"`, `"schema"` in that order.
3. Given two traces whose pars are equal for a player, when rendered, then that player's table has one par row named `"Par"`.
4. Given two traces whose pars differ for a player, when rendered, then that player's table has two par rows named `"Par (json)"` and `"Par (schema)"` before the `"json"` and `"schema"` score rows.
5. Given two traces whose score rows differ in at least one cell for a player, when rendered, then exactly the score-row cells whose values differ carry `SCORECARD_CHECK_DISAGREE_STYLE` in the generated Styler CSS and no Par-row cell carries it.
6. Given two traces whose score rows are equal for a player, when rendered, then no score-row cell carries `SCORECARD_CHECK_DISAGREE_STYLE`.
7. Given one trace from Read scorecard or a pasted reply, when `_render_reads([trace])` renders a player, then the table has rows `"Par"` and `"Score"` and no score-row cell is shaded.
8. Given the paste source is selected, when Compare both is clicked, then no scorecard read is performed and the pasted trace remains the only trace rendered with one `"Score"` row.
9. Given two traces, when `_render_reads` renders them, then each trace's summary caption, `st.error(reason)` when present, notes or `"No notes"`, and `"Raw reply (<response_format>)"` expander appear before any player table.
10. Given two traces, when a player's fields-and-counts captions are rendered, then there is one caption per trace and it starts with `**json** · ` or `**schema** · ` respectively; with one trace it has no such prefix.
11. Given multiple player indices, when `_render_reads` renders, then it draws one check table per index from 0 through the largest player count in the traces minus one, with the table label made from the distinct labels at that index joined by `" / "`.
12. Given `scorecard_images` contains both image and non-image files, when `_scorecard_image_names()` is called, then it returns only names whose lowercase suffix is in `SCORECARD_IMAGE_SUFFIXES`, ordered newest first by the last 14-digit run in the name and with names lacking a 14-digit run last.
13. Given saved card files exist, when the Lab picker renders, then its selectbox label is exactly `Scorecard file (newest first)` and its options are the names from `_scorecard_image_names()`.
14. Given a saved image is picked, when its preview is rendered, then exactly one `st.download_button` labelled `⬇️ Download` appears under the image with `file_name` equal to the picked name and `mime` equal to `mimetypes.guess_type(picked_name)[0]`.
15. Given an uploaded image is shown, when its preview is rendered, then no download button appears.
16. Given the Compare both button is rendered, when its widget is inspected, then its `help` text says the card is read in both formats and the holes they disagree on are shaded.
17. Given the Lab page source, when inspected, then it calls `render_scorecard_check` and contains no `st.subheader(`, `st.table(`, or `**Model:**` legacy trace markup.
18. Given the Lab page source, when inspected, then it contains none of `save_scores`, `github_upload_image`, or `st.session_state`.
19. Given `league_scorecard.py`, when its module-level imports are inspected, then it contains no pandas or streamlit import.
20. Given `tests/test_scorecard_check.py`, `tests/test_league_verification_table_wiring.py`, and all other existing tests, when pytest runs without network access, secrets, or writes outside `tmp_path`, then they pass; only the named Lab and schema-format tests are updated by this piece.

## Interfaces

### `pages/7_🧪_Scorecard_Lab.py`

Remove `_render_trace(trace)` and add:

```python
def _render_reads(traces) -> None
```

`traces` is the list of `league_scorecard.ScorecardReadTrace` objects. It is called with `[trace]` for Read scorecard and pasted replies, and with `[json_trace, schema_trace]` for Compare both.

Change the existing saved-image helper to:

```python
def _scorecard_image_names() -> list[str]
```

It returns names from `league_scorecard.SCORECARD_IMAGES_DIR` whose lowercase suffix is in `league_scorecard.SCORECARD_IMAGE_SUFFIXES`, newest first by the last 14-digit run in the name, with names lacking a 14-digit run last.

Change the picker label to exactly:

```python
"Scorecard file (newest first)"
```

Keep the Compare both button label `"Compare both"` and key `"lab_compare_both"`, and give it `help=` text saying the card is read in both formats and the holes they disagree on are shaded.

Under a picked saved card's image, add exactly:

```python
st.download_button(
    "⬇️ Download",
    image_bytes,
    file_name=<picked name>,
    mime=mimetypes.guess_type(<picked name>)[0],
)
```

Do not add a download button for uploaded images.

### `scorecard_check.py`

No signature change. Continue to use:

```python
def render_scorecard_check(
    st_module,
    label: str,
    pars: dict[str, Mapping[int, int]],
    scores: dict[str, Mapping[int, int]],
    gross: dict[str, object],
) -> None
```

The Lab calls it with `par_rows` and the score rows described in Behaviour.

### `league_scorecard.py`

No interface changes. Use the existing `ScorecardReadTrace`, `SCORECARD_IMAGES_DIR = "scorecard_images"`, and `SCORECARD_IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".gif")`.

### `pages/3_🏆_League.py`

No interface or behaviour changes.

## Out of scope

- Changes to the scorecard read itself: prompt, payload, schema, models, or `league_scorecard.py` behaviour.
- Saving or uploading from the Scorecard Lab.
- A gallery of all saved cards.
- The AI summary.
- Changes to League page behaviour.
- Changes to `scorecard_check.render_scorecard_check`, other than using it as already specified.
- Download buttons for uploaded images.
- New image cleanup, retention, or sorting rules beyond the newest-first picker described above.

## Open questions

- The exact wording of the Compare both `help` text is not specified; assumption: any text that says the card is read in both formats and the holes they disagree on are shaded satisfies the design.
- The design does not define one read's score or gross for a player index that exists only in the other read; assumption: the missing read contributes an empty hole mapping and no gross, so its score row shows `-`.
- Ties between saved names with identical timestamps, or between names without a 14-digit run, are not specified; assumption: sort by file name ascending after the timestamp key.

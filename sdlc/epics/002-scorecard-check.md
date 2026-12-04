# Scorecard check: status

Design: [`docs/scorecard-check.md`](../../docs/scorecard-check.md) · Base branch: `main` · State: complete

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: Shared check and card beside the read | 022-scorecard-check-piece-1-shared-check | #106 | #111 | merged |
| 2: Compare table and newest-first picker | 023-scorecard-check-piece-2-compare-and | #113 | #116 | merged |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged`.

## Next

Epic complete. On `main` after #116: `python -m pytest -q` 434 passed, `behave` 17 scenarios passed.

## Closing checklist (what the pipeline's checks couldn't do)

1. Live run with a real `OLLAMA_API_KEY`: in the Lab pick `cup_F_P4_vs_P11_20260816222355.jpg`
   and press **Compare both**. Check the shaded holes against the card on the left. Nothing here
   could reach ollama.com; Compare both was checked by eye with the two reads from your
   screenshot replayed (json every hole par, schema close to the card).
2. League page: upload a card, pick a player, and confirm the hole-by-hole check looks as before
   (it now comes from `scorecard_check.py`; the page tests pass unchanged).
3. Download a picked card and check it opens with its own file name (AppTest can't see the name).
4. Optional follow-ups from the reviews: guard a score row named like a par row; a found field
   named like a count is replaced by the computed count in the Lab caption; tighter shading
   tests (assert every other cell unstyled).
5. Tidy-up (on your yes): close issues #106, #113; delete merged `phase/022-*`, `phase/023-*`,
   `feature/022-*`, `feature/023-*` branches.

## Deviations and follow-ups

- Piece 1: `column_config.Column` instead of the plan's `TextColumn` (the League page's own
  mechanism); the plan's `_render_trace` named trace fields that don't exist, the code uses
  `response_format`, `elapsed_seconds` and `result.*`; the non-image preview test picks the fake
  `JPEG` file instead of encoding a pasted reply as image bytes; the two compare tests in
  `tests/test_scorecard_schema_format.py` that looked for `st.subheader` now look for check
  captions; the league_scorecard invariant checks module-level imports only (lazy streamlit
  import in `_configured_value`).
- Piece 1, Ollama review (advisory): `render_scorecard_check` doesn't guard a score row named
  like a par row; a found field named like a count is replaced by the computed count in the Lab
  caption; no test for the empty-container branch or for a stray preview warning on paste.
- Piece 1, checked by hand in the real app: picking a card shows it at once; a pasted reply renders
  the League-style check with the bilingual gross warning.
- Piece 2: one `_render_reads(traces)` call instead of the plan's three call sites (the buttons
  only choose the traces since piece 1); added a test for a player missing from one read; the
  download test checks the media URL suffix and the source, as AppTest exposes no file name or
  MIME; tests reuse the real `PNG` constant.
- Piece 2, Ollama review (advisory): notes are hidden for a read with no players (piece 1's
  behaviour 21, kept on purpose); shading and download tests prove some points indirectly.
- Piece 2, checked by eye in the real app with the two reads replayed: Compare both shows the card
  left, both summaries, then one table with Par (json)/Par (schema)/json/schema rows and the
  disagreeing holes shaded.

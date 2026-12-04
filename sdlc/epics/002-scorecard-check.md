# Scorecard check: status

Design: [`docs/scorecard-check.md`](../../docs/scorecard-check.md) · Base branch: `main` · State: in progress

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: Shared check and card beside the read | 022-scorecard-check-piece-1-shared-check | #106 | #111 | merged |
| 2: Compare table and newest-first picker | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged`.

## Next

Start piece 2.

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

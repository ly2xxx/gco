<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/scorecard-lab.md#rules-for-every-piece,docs/scorecard-lab.md#facts-the-plan-must-not-guess,docs/scorecard-lab.md#done,docs/scorecard-lab.md#piece-2@1572412 -->
# Intent: Scorecard Lab piece 2 — typed reply models

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Admins testing multi-player scorecards in the Scorecard Lab can see the players the reader kept, but not what the model's reply contained that the reader threw away. Today the read silently coerces or skips malformed pars, unlabeled players, unknown fields and bad hole scores, so a bad reply looks like a thin result and costs the admin time diagnosing whether the model or the parser is at fault.

## Outcome
The multi-player scorecard read in `league_scorecard.py` validates the model's reply against typed reply models and reports every dropped item as a note; the Lab shows those notes under the players. The kept players, fields, pars and hole scores stay equal to today's output, the League page keeps receiving the same result values, and `pydantic>=2` is declared as a dependency.

## Done when
- `pydantic>=2` is declared in `pyproject.toml` and `requirements.txt`, and `uv.lock` is updated.
- The multi-player read validates replies through `PlayerRead` / `ScorecardPlayersReply` and keeps exactly the players, fields, pars and hole scores that today's `scorecard_player_entries` and `coerce_par_values` keep for the same input.
- Every dropped par, unlabeled player, unknown field and bad hole score produces a note in reply order in the approved format; a field is dropped when `normalize_field_name(key)` is not one of the kept fields.
- `LeagueScorecardPlayersResult` carries the notes (empty by default), players are re-indexed from 0, and the Lab shows one caption per note under the players or "No notes".
- `tests/test_scorecard_reply_models.py` covers each note kind and asserts the kept values equal `scorecard_player_entries` / `coerce_par_values` on the same input.
- The existing tests still pass.

## Not in scope
- The AI season summary and `ai_summary.py`.
- The single-player `read_league_scorecard` / `build_scorecard_payload` read.
- Any change to `pages/3_🏆_League.py` or to public names and signatures in `league_scorecard.py`.
- Saving, uploading, file writes or League-page session-state keys from the Lab; the Lab stays read-only and admin-only.
- A `st.navigation` refactor, retries, model fallbacks, or adding rules to `THEME_CSS`.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/scorecard-lab.md#rules-for-every-piece`
- `docs/scorecard-lab.md#facts-the-plan-must-not-guess`
- `docs/scorecard-lab.md#done`
- `docs/scorecard-lab.md#piece-2`


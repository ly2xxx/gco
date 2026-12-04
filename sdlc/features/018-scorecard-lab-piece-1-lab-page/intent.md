<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/scorecard-lab.md#rules-for-every-piece,docs/scorecard-lab.md#facts-the-plan-must-not-guess,docs/scorecard-lab.md#piece-1@ce93d26 -->
# Intent: Scorecard Lab read inspector

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
League admins can currently run the multi-player scorecard reader only through the League score form, where they see the final fill-in but not the model's raw reply or how it was interpreted. When a card is misread or a request fails, they cannot tell whether the image, the Ollama request, the response parsing or player extraction was at fault, and they cannot replay a known reply without a network call. This makes diagnosis slow and makes changes to the reader risky to validate.

## Outcome
Admins get a hidden, read-only Scorecard Lab that runs the current multi-player scorecard reader on an uploaded image or a stored image from `SCORECARD_IMAGES_DIR` and shows the full trace and the resulting player data. The same Lab can trace a pasted Ollama reply without a network call. `league_scorecard.py` gains the trace capability, `pages/7_🧪_Scorecard_Lab.py` is the page, and `theme.py` plus the API Data page provide the hidden-sidebar and entry-point wiring. The League page keeps its current behavior and public reader signatures, and the Lab remains admin-only.

## Done when
- `league_scorecard.py` exposes image and pasted-reply traces that return a `ScorecardReadTrace` with model, response format, image byte count, elapsed seconds, raw body and player result; image traces reuse the reader's checks, payload and failure reasons, never raise, and keep `""` when no request was made.
- Pasted replies are traced in both forms—a whole Ollama body or the model's own JSON (`{"players": ...}`)—with model `"pasted"` and 0.0 seconds, without network access.
- The admin-only Scorecard Lab page offers an uploaded image, a sorted file from `SCORECARD_IMAGES_DIR`, and pasted JSON; takes model (default `_scorecard_model()`) and timeout (default 120) inputs; a "Read scorecard" button runs the trace; and it shows model, format, image size, elapsed seconds, reason if any, the raw body in a code block, then each player's label, fields, verification table and score-type counts.
- The Lab is reachable from an API Data page link, its sidebar link is hidden by the theme CSS, non-admins see only the same error as the API Data page, the League page still receives the same `LeagueScorecardPlayersResult` / `ScorecardPlayerEntry` values from unchanged public signatures, and the Lab performs no saves, uploads, file writes or League-page session-state changes.
- The new `tests/test_scorecard_lab.py` checks trace success, each failure reason, raw-body retention, both paste forms, the non-admin error, an admin paste run showing players, and the source checks for no `save_scores` / `github_upload_image`, the CSS rule and the link; the page tests use `AppTest` or page source, with no network, secrets or file writes.
- The existing tests still pass.

## Not in scope
- Changing `pages/3_🏆_League.py`, the single-player scorecard read, `build_scorecard_payload` or `ai_summary.py`.
- Persisting or uploading anything from the Lab, retries, model fallbacks, or a `st.navigation` refactor.
- The AI season summary or any other AI feature.

## Open questions
- Which source should be selected when the Lab first opens, and what should the stored-image choice say when `SCORECARD_IMAGES_DIR` has no files? **Assumption:** the upload source is selected first; an empty stored-image choice is shown as unavailable rather than treated as an error.
- How should stored scorecard files be labelled in the picker? **Assumption:** list the sorted filenames from `SCORECARD_IMAGES_DIR` as the choices.
- What should a pasted reply that matches neither accepted form show? **Assumption:** it uses the reader's existing `"unparseable response"` reason.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/scorecard-lab.md#rules-for-every-piece`
- `docs/scorecard-lab.md#facts-the-plan-must-not-guess`
- `docs/scorecard-lab.md#piece-1`


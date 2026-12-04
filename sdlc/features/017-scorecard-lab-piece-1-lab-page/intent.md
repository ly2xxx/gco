<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/scorecard-lab.md#rules-for-every-piece,docs/scorecard-lab.md#facts-the-plan-must-not-guess,docs/scorecard-lab.md#piece-1@ce93d26 -->
# Intent: Scorecard Lab page (piece 1)

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Admins debugging the multi-player scorecard reader in `league_scorecard.py` currently can only see what the League page renders, and only for a real League save: the raw Ollama reply, the timing, the failure reason and the parsed per-player fields are all invisible. That costs admins the ability to tell a bad image from a bad model reply or a bad prompt, so fixes are guesswork.

## Outcome
Admins get a hidden, read-only Lab page (`pages/7_🧪_Scorecard_Lab.py`) that runs the current reader on a chosen scorecard and shows the full trace of the reply: model, format, image size, elapsed seconds, failure reason, raw body, and per player the label, fields, verification table and score-type counts. The trace logic lives in `league_scorecard.py` as two non-raising entry points — one that performs a real read, one that parses pasted reply text without any network — and the existing League page, its public names and its behaviour are untouched.

## Done when
- `league_scorecard.py` has the frozen `ScorecardReadTrace` dataclass, `_players_result_from_body` (with the existing players read calling it and returning the same results and reasons as today), `trace_scorecard_read(...)` covering all current reasons while never raising and keeping the raw body (`""` when no request was made), and `trace_scorecard_reply(...)` accepting both a whole Ollama body and the model's own JSON with model `"pasted"` and elapsed `0.0`.
- `pages/7_🧪_Scorecard_Lab.py` exists, calls config and `inject_theme(st)`, applies the API Data admin gate so non-admins see only that error and nothing else, and offers the three sources (image upload, file picked from `SCORECARD_IMAGES_DIR` sorted, pasted reply JSON) with model defaulting to `_scorecard_model()` and timeout defaulting to 120.
- The Lab's read button shows the trace exactly as listed: model, format, image size, seconds, reason if any, raw body in `st.code`, then per player the label, its fields and `scorecard_verification_table` rendered as a table plus `scorecard_score_type_counts`.
- The Lab is read-only: it never calls `save_scores`, `github_upload_image` or any other `data.py` writer, writes no file, and sets no `st.session_state` key the League page uses; `pages/3_🏆_League.py` is not edited and `league_scorecard.py`'s public names keep their signatures.
- `theme.py`'s `THEME_CSS` carries the sidebar-hiding rule for the `Scorecard_Lab` link, `pages/6_💾_API_Data.py` shows the `st.page_link(..., label="Scorecard Lab", icon="🧪")` after its gate, and `tests/test_scorecard_lab.py` covers the trace success and each failure reason, the kept raw body, both paste forms, the non-admin and admin AppTest runs, and the page source checks.
- The existing tests still pass.

## Not in scope
The AI season summary and `ai_summary.py`, the single-player `read_league_scorecard` / `build_scorecard_payload`, a `st.navigation` refactor, saving or uploading anything from the Lab, retries or model fallbacks, any change to the League page's behaviour, and adding pydantic or other new dependencies.

## Open questions
- The idea names only "piece 1", so later Scorecard Lab pieces are assumed to be separate intents; nothing beyond the Lab page and its trace functions is included here.
- The design hides the Lab's sidebar link by CSS while `pages/6_💾_API_Data.py` links to it — the assumption is that the admin-only gate, not link visibility, is the actual access control.
- The Lab's inputs are assumed to be plain widgets rather than a form, since the design says a button "runs the trace" and lists no submit behaviour beyond that.
- Nothing is said about what the model and timeout inputs do on the paste path; the assumption is they are ignored there, since pasted traces report model `"pasted"` and zero elapsed time.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/scorecard-lab.md#rules-for-every-piece`
- `docs/scorecard-lab.md#facts-the-plan-must-not-guess`
- `docs/scorecard-lab.md#piece-1`


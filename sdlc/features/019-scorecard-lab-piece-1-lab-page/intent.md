<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/scorecard-lab.md#rules-for-every-piece,docs/scorecard-lab.md#facts-the-plan-must-not-guess,docs/scorecard-lab.md#piece-1@ce93d26 -->
# Intent: Scorecard Lab page

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Admins can already have a scorecard image read by the model on the League score form, but they only see the fields that were filled in. When a read comes back wrong or reports a reason such as "unparseable response" or "no readable players", there is nothing to look at: not the model's raw reply, not the parsed players, not the timing. Diagnosing a bad read therefore means guessing, re-uploading the same image and paying for another model call each time.

## Outcome
Admins have a hidden, read-only Lab page where the current multi-player scorecard reader can be run on an image, on a file already sitting in `scorecard_images/`, or on a reply pasted in as text, and the whole trace of that read — request settings, timing, raw reply and parsed players — is visible. The tracing lives beside the existing reader in `league_scorecard.py`; the page is `pages/7_🧪_Scorecard_Lab.py`. The League page keeps reading scorecards exactly as it does today.

## Done when
- An admin can open the Lab page and run a read from three sources — an uploaded image, a file picked from `scorecard_images/` (sorted), or a pasted reply — with model (defaulting to the configured scorecard model) and timeout (defaulting to 120) inputs, and sees the model, response format, image size, elapsed seconds, any failure reason, the raw body in `st.code`, and for each player the label, the found fields, the verification table and the score-type counts.
- Someone who is not an admin sees only the same error the API Data page shows and nothing else, the Lab never appears in the sidebar navigation, and the API Data page offers a link to it.
- A traced image read never raises: it reports the same reasons as the current read (`empty image`, `unsupported file type`, the transport error text, `service error`, `unparseable response`, `no readable players`), keeps the raw body, and leaves it empty when no request was made.
- A pasted reply traces with no network at all, accepting either a whole Ollama body or the model's own `{"players": ...}` JSON, and records it as model `pasted` with 0.0 seconds.
- `read_league_scorecard_players` keeps its signature and returns the same `LeagueScorecardPlayersResult` values as today (the request still asks for `"format": "json"`), `pages/3_🏆_League.py` is not edited, and the Lab page calls no `data.py` writer, writes no file and sets no League session-state key.
- The existing tests still pass.

## Not in scope
- The AI season summary, in any form.
- A `st.navigation` refactor or any other rework of how pages are registered.
- Saving or uploading anything from the Lab, including saving a pasted or read scorecard to the league scores or to GitHub.
- Retries, model fallbacks or any change to the prompt, payload or timeout policy of the reader.
- Any change to the single-player scorecard read, `build_scorecard_payload`, or the reader's public names and signatures.
- New dependencies (pydantic stays out).

## Open questions
- The idea hides the Lab from the sidebar but says nothing about direct URLs. Assumption: only the sidebar entry is hidden; reaching the page by its own URL still works and is still gated by admin.
- The trace shape records a response format and an image size, but a pasted reply has neither an image nor a request. Assumption: a pasted trace reports 0 image bytes and the same format the read would have asked for.
- The idea gives the timeout input but not whether it applies to pasting. Assumption: it is shown and ignored for pasted replies, which make no request.
- The idea does not say how a read survives interaction. Assumption: a single press of the read button renders the trace for that run only; nothing is stored across reruns.
- What changed: this is a first intent for this piece — nothing was revised, since no earlier intent document was supplied.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/scorecard-lab.md#rules-for-every-piece`
- `docs/scorecard-lab.md#facts-the-plan-must-not-guess`
- `docs/scorecard-lab.md#piece-1`


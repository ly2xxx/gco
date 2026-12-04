<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/scorecard-check.md#rules-for-every-piece,docs/scorecard-check.md#facts-the-plan-must-not-guess,docs/scorecard-check.md#piece-1@2bd0bdb -->
# Intent: Shared scorecard check for League and Lab

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
League admins reviewing a scorecard read see a hole-by-hole check on the League page and a separate trace in the Scorecard Lab. Because the League page assembles the check itself and the Lab has no shared renderer, the two views can drift, and the Lab cannot show the card beside the read. This costs admins a consistent, trustworthy comparison and adds duplicated maintenance.

## Outcome
A single shared hole-by-hole check renderer in `scorecard_check.py` is used by both the League page and the Scorecard Lab. The League page keeps its current look and behavior, and the Lab shows the selected card beside every read and renders its trace and per-player check consistently, without changing the scorecard read itself.

## Done when
- The League page and the Scorecard Lab draw the hole-by-hole check through the same shared check module; the League page keeps its caption, columns, cells, "-" for unread holes, incomplete caption and mismatch warning text.
- The Lab shows the chosen card image in a left column as soon as a file is chosen, before any button; when the bytes are not an image it shows the warning `Cannot preview this file: <error>` and the page does not fail.
- The Lab read result shows one summary caption, an error for a failure reason, note captions or `No notes`, the raw reply in an expander, the shared check per player, and one fields/counts caption, with no `st.subheader` or `st.table` trace layout.
- The shared check renders par rows then score rows, uses "-" for unread holes, shows the incomplete caption once, and shades differing score-row cells and prefixes mismatch warnings only when two or more score rows are present.
- The Lab remains admin-only and writes nothing; `league_scorecard.py` is not edited and remains free of pandas and Streamlit.
- The existing tests still pass.

## Not in scope
- Changes to the scorecard read itself: prompt, payload, schema or models.
- Saving or uploading from the Lab, including the Lab download button planned for piece 2.
- A gallery of all cards or the AI summary.
- League page changes beyond replacing its inline check with the shared call.
- Changes to the Lab admin gate.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/scorecard-check.md#rules-for-every-piece`
- `docs/scorecard-check.md#facts-the-plan-must-not-guess`
- `docs/scorecard-check.md#piece-1`


<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/scorecard-check.md#rules-for-every-piece,docs/scorecard-check.md#facts-the-plan-must-not-guess,docs/scorecard-check.md#done,docs/scorecard-check.md#piece-2@cc8d39a -->
# Intent: Scorecard Check Piece 2: Compare and Picker

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem

Admins using the Scorecard Lab need to compare the JSON and schema reads of a card before trusting the extracted scores. Today the two reads are presented in sequence, making differences hard to spot, and saved cards are not ordered newest first or downloadable. This slows review and makes it easier to miss a misread hole.

## Outcome

In the Scorecard Lab, Compare both presents each player once, with a Par row and one score row per response format, and shades exactly the holes where the formats disagree. Saved scorecard images are listed newest first, and a selected saved card can be downloaded. The existing shared hole-by-hole check remains the only renderer, and the League page and scorecard read stay unchanged.

## Done when

- Compare both reads the chosen card once in each format and shows each player once in one check table with a Par row and one score row per format; a single read or a pasted reply still shows its one read.
- Disagreeing holes are shaded exactly, equal reads have no shaded score cells, and differing pars appear as separate json and schema par rows while equal pars appear once.
- Saved cards are listed newest first by timestamp, non-image files are omitted, and the picker is labelled "Scorecard file (newest first)".
- A picked saved card shows exactly one download button carrying its file name and MIME type; an uploaded image shows no download button.
- The League page and shared hole-by-hole check behave as before, and the scorecard read module remains free of pandas and Streamlit.
- The existing tests still pass.

## Not in scope

Changes to the scorecard read itself (prompt, payload, schema, or models), saving or uploading from the Lab, a gallery of all cards, the AI summary, and changes to League page behavior.

## Open questions

None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/scorecard-check.md#rules-for-every-piece`
- `docs/scorecard-check.md#facts-the-plan-must-not-guess`
- `docs/scorecard-check.md#done`
- `docs/scorecard-check.md#piece-2`


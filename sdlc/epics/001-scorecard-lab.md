# Scorecard Lab and typed scorecard replies: status

Design: [`docs/scorecard-lab.md`](../../docs/scorecard-lab.md) · Base branch: `main` · State: complete

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: Scorecard Lab page | 019-scorecard-lab-piece-1-lab-page | #84 | #88 | merged |
| 2: Typed reply models | 020-scorecard-lab-piece-2-typed-reply | #90 | #95 | merged |
| 3: JSON schema format | 021-scorecard-lab-piece-3-json-schema | #97, #99 | #103 | merged |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged`.

## Next

Epic complete. On `main` after #103, from a clean install: `python -m pytest -q` 405 passed,
`behave` 17 scenarios passed.

## Closing checklist (what the pipeline's checks couldn't do)

1. Live run in the Lab with a real `OLLAMA_API_KEY`: open 💾 API Data → Scorecard Lab, pick a few
   saved cards, press **Compare both**. Nothing here could reach ollama.com (the real app showed
   "network error" for both), so whether `glm-5.3-flash:cloud` honours a schema `format`
   together with an image is unverified.
2. If the schema side fails or reads worse, set `OLLAMA_SCORECARD_FORMAT = "json"` in the app's
   secrets: the League page read goes back to exactly today's request.
3. Look at the notes under each player in the Lab on real replies; they show what validation dropped.
4. Optional follow-ups: note duplicate hole keys that collapse (`"1"`/`"01"`); rename
   `test_compare_both_is_inert_for_paste_source` (it checks the pasted trace still shows);
   the older E305 at `league_scorecard.py:61`.
5. Tidy-up (on your yes): close issues #83, #84, #90, #97, #99; delete merged `phase/*`, `feature/019..021-*`
   and the orphan `feature/017-*`, `feature/018-*` branches.

## Deviations and follow-ups

- Piece 1: the first run (#83) failed while `ly2xxx/.github` was private; two more runs
  were cancelled while GitHub was slow to start them (orphan branches `feature/017-*`,
  `feature/018-*`). The built run is #84.
- Piece 1, phase 3: the sidebar rule is `theme.HIDDEN_PAGES_CSS`, written by `inject_theme`,
  not a `THEME_CSS` rule, because `tests/test_theme_button_styles.py` pins `THEME_CSS`'s rule
  count (spec criterion 26 taken as "every page gets the rule").
- Piece 1, extras: a `hero` banner on the Lab; the API Data link sits under its banner;
  AppTests use the absolute page path and a 30 s timeout.
- Piece 1, Ollama review (advisory, not fixed): `trace()` relies on the result being truthy
  (`result or ...`); the pasted-wrapping test compares players only.
- Piece 2: `LeagueScorecardPlayersResult.pars` kept `field(default_factory=dict)` (the plan's `= {}`
  is an invalid dataclass default); "no readable players" keeps empty `pars`, as
  `tests/test_league_scorecard_hole_read.py` pins (the plan passed `reply.pars`); a non-list
  `players` / non-object player is skipped as today; Lab captions sit in a new
  `if trace.result.players:` block.
- Piece 2, Ollama review (advisory, not fixed): two raw keys that collapse to the same hole
  with the same value (`"1"`, `"01"`) produce no note; the note-caption test checks the last two only.
- Piece 1, checked by hand in the real app: the Lab's sidebar entry is hidden, the API Data link opens it.
- Piece 3: the first plan froze `tests/test_scorecard_lab.py`, which pins a `"json"` default
  trace; the design was fixed (#98) and the feature re-planned (#99). Deviations: unsupported-MIME
  test uses non-image bytes (the reader sniffs PNGs); no `_selected_image` helper (the page reads
  the image once, both buttons share `_read`); in paste mode either button shows the one pasted
  trace; page tests import `_lab`/`_paste` from `tests/test_scorecard_lab.py`; one extra blank
  line fixed an E302 from piece 1.
- Piece 3, Ollama review (advisory): the schema-validity test samples two replies; the paste
  test's name says "inert".
- Piece 3, checked by hand in the real app: the format radio defaults to `schema`, Compare both
  renders json and schema side by side.

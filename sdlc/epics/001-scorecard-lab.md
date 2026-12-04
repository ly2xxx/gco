# Scorecard Lab and typed scorecard replies: status

Design: [`docs/scorecard-lab.md`](../../docs/scorecard-lab.md) · Base branch: `main` · State: in progress

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: Scorecard Lab page | 019-scorecard-lab-piece-1-lab-page | #84 | #88 | merged |
| 2: Typed reply models | 020-scorecard-lab-piece-2-typed-reply | #90 | #95 | merged |
| 3: JSON schema format | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged`.

## Next

Start piece 3 (the user asked Claude to merge every pull request once green).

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

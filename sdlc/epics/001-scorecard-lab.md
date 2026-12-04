# Scorecard Lab and typed scorecard replies: status

Design: [`docs/scorecard-lab.md`](../../docs/scorecard-lab.md) · Base branch: `main` · State: in progress

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: Scorecard Lab page | 019-scorecard-lab-piece-1-lab-page | #84 | #88 | merged |
| 2: Typed reply models | | | | planned |
| 3: JSON schema format | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged`.

## Next

Start piece 2 (the user asked Claude to merge every pull request once green).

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
- Checked by hand in the real app: the Lab's sidebar entry is hidden, the API Data link opens it.

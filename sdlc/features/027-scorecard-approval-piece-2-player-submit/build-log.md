# Build log: 027-scorecard-approval-piece-2-player-submit

## Phase 1: Configured section, cached workflow, and league-code gate

- Files: `pages/3_🏆_League.py`, `tests/test_scorecard_submit_ui.py` (PR #154).
- Verify: `python -m pytest tests/test_scorecard_submit_ui.py -v` — passed (5).
- Deviations:
  - The page imports `section` and `flash` from `theme` and calls them as `section(st, icon, title)` and
    `flash(st, message)` (the plan's `theme.section("…")` doesn't match their signatures); tests look for the
    heading in the rendered markdown instead of patching `theme.section`.
  - The unavailable line reads `📤 记分卡提交暂不可用 Scorecard submission is unavailable right now: <reason>`; a
    correct code reruns the page so the code box disappears; labels are bilingual like the rest of the page.
  - Phase 1 imported `scorecard_workflow` before the page's stale-module reload of `league_scorecard`, which broke
    `tests/test_league_page_reloads_stale_scorecard_module.py` (seen in a wider League test run; the phase check
    only runs this phase's tests). Phase 2 moved the import below the reload block.

## Phase 2: Submit form and My submissions list

- Files: `pages/3_🏆_League.py`, `tests/test_scorecard_submit_ui.py` (PR #155).
- Verify: `python -m pytest tests/test_scorecard_submit_ui.py -v` — passed (13); all League tests pass (178).
- Deviations:
  - Controls have their own labels (`提交人 Your name`, `提交赛事 Tournament`, `提交轮次 Game` shown as `Game N`,
    `记分卡照片 Scorecard photo`, `📤 提交 Submit`) so they never clash with the admin form's widgets that existing
    tests find by label; the uploader accepts any type (`submit_scorecard` refuses non-images with a message).
  - A `ValueError` from `submit_scorecard` is shown as an error; Submit without a photo asks for one; success
    flashes and reruns (the flash shows on the next run, as Save's do).
  - `My submissions` omits "Decided by"/"Reason" while they are empty.
  - Tests use the real `LEAGUE_TOURNAMENTS` (the page's leaderboard needs its `period`) and patch only `PLAYERS`.
- Not testable here: the real upload widget in a browser and a read through a real model.

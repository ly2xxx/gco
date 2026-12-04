# Build log: 019-scorecard-lab-piece-1-lab-page

## Phase 1: Extract the parse helper

Status: done. Files: `league_scorecard.py`, `tests/test_scorecard_lab.py`.

The parse half of `_read_league_scorecard_players` moved unchanged into
`_players_result_from_body(body)`, which the read now returns. The new test checks the
helper equals the read for a players body, `"not json"` and an empty players list.

Commands:
- `sdlc_stage.py verify --test-command "python -m pytest -q && behave --format progress" --feature 019-scorecard-lab-piece-1-lab-page --phase 1`: exit 0, 42 passed.

Deviations: none.

## Phase 2: Trace API for reads and pasted replies

Status: done. Files: `league_scorecard.py`, `tests/test_scorecard_lab.py`.

Added the frozen `ScorecardReadTrace` and `trace_scorecard_read` / `trace_scorecard_reply`,
which share `_players_result_from_body` with the read. The tests cover the payload, the
model choice, PNG sniffing, every failure reason and both pasted forms, with no network.

Commands:
- `sdlc_stage.py verify --test-command "python -m pytest -q && behave --format progress" --feature 019-scorecard-lab-piece-1-lab-page --phase 2`: exit 0, 50 passed.

Deviations:
- `trace_scorecard_read` builds each trace through one small local `trace(...)` helper instead of
  repeating the six fields per branch; a request error with empty text falls back to
  `"service error"`, as the read does. Same values as the plan's branches.
- `trace_scorecard_reply` wraps the model's own JSON with `json.dumps({"response": text})`,
  which is the same string as the plan's `'{"response": ' + json.dumps(text) + '}'`.

## Phase 3: Lab page, sidebar hiding and API Data link

Status: done. Files: `pages/7_🧪_Scorecard_Lab.py`, `theme.py`, `pages/6_💾_API_Data.py`, `tests/test_scorecard_lab.py`.

Added the admin-only, read-only Lab page (three sources, model and timeout inputs, the
trace rendered only in the run the button is pressed), the CSS rule that hides its
sidebar link on every page, and the link on the API Data page after its gate.

Commands:
- `sdlc_stage.py verify --test-command "python -m pytest -q && behave --format progress" --feature 019-scorecard-lab-piece-1-lab-page --phase 3 --full`: exit 0; whole suite 360 passed, 17 scenarios passed; phases 1-3 passed.

Deviations:
- The CSS rule is not inside `THEME_CSS`. The frozen `tests/test_theme_button_styles.py::test_non_button_rules_are_unchanged`
  pins the number of `THEME_CSS` rules to feature 008's and failed with the rule added (44 != 43).
  The rule is the `theme.HIDDEN_PAGES_CSS` `<style>` string, which `inject_theme` writes with
  `THEME_CSS` in its one `markdown` call, so every page still hides the link.
  `test_theme_css_hides_lab_sidebar_link` checks `inject_theme`'s output instead of `THEME_CSS`.
- The page also shows the shared `hero` banner after the gate, like the API Data page.
- The API Data link sits under that page's banner (still after the gate).
- AppTests use the absolute page path (`AppTest.from_file` resolves relative paths from the
  test file's folder), `default_timeout=30` instead of 5 for a cold runner, and
  `at.get("file_uploader")`, since this Streamlit's AppTest has no `file_uploader` attribute.

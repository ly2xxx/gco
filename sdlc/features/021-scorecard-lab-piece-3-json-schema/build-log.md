# Build log: 021-scorecard-lab-piece-3-json-schema

## Phase 1: Schema and request format switch

Status: done. Files: `league_scorecard.py`, `tests/test_scorecard_schema_format.py`.

Added `_hole_schema()` and `scorecard_players_schema()`, and a `response_format` argument
(default `"json"`) to `build_scorecard_players_payload`, which sends the schema for `"schema"`.

Commands:
- `sdlc_stage.py verify --test-command "python -m pytest -q && behave --format progress" --feature 021-scorecard-lab-piece-3-json-schema --phase 1`: exit 0, 4 passed.

Deviations: none.

## Phase 2: Format setting and trace wiring

Status: done. Files: `league_scorecard.py`, `tests/test_league_scorecard_players_read.py`, `tests/test_scorecard_schema_format.py`, `tests/test_scorecard_lab.py`.

Added `_scorecard_format()` (OLLAMA_SCORECARD_FORMAT: `json` in any case, else `schema`); the
players read sends it, and `trace_scorecard_read(..., response_format=None)` resolves and records
it. Fixed the E302/E303 blank lines around the piece 1 trace functions.

Commands:
- `sdlc_stage.py verify --test-command "python -m pytest -q && behave --format progress" --feature 021-scorecard-lab-piece-3-json-schema --phase 2`: exit 0, 72 passed (first run: 2 failed, see below).
- `python -m pytest -q`: 399 passed.

Deviations:
- The unsupported-MIME case uses `b"not an image"` with `"text/plain"`, not the plan's PNG bytes:
  the reader sniffs the bytes and accepts a real PNG whatever MIME is claimed, so the plan's pair
  made a request (first run failed). Same as `tests/test_league_scorecard_players_read.py`.
- `trace_scorecard_read` builds its own payload (it never called `_read_league_scorecard_players`),
  so `response_format` goes straight to `build_scorecard_players_payload`.
- The read passes `_scorecard_format()` from `read_league_scorecard_players` into the private
  helper's new `response_format` keyword; the empty/unsupported guards still return before any request.
- Also restored the blank line before the `session state` section comment (E302 on
  `apply_scorecard_updates`, from piece 1's insertion). The E305 on line 61 predates the epic.
- The setting tests share a `no_setting` fixture; the trace test loops over the three formats.

## Phase 3: Lab format radio and Compare both

Status: done. Files: `pages/7_🧪_Scorecard_Lab.py`, `tests/test_scorecard_schema_format.py`.

The Lab has a `Response format` radio (default the setting) and a `Compare both` button that
runs a `json` and a `schema` trace on the same image side by side; every trace renders through
one page-local `_render_trace`.

Commands:
- `sdlc_stage.py verify --test-command "python -m pytest -q && behave --format progress" --feature 021-scorecard-lab-piece-3-json-schema --phase 3 --full`: exit 0; whole suite 405 passed, 17 scenarios passed; phases 1-3 passed.
- `flake8 --max-line-length=127` on the changed page and tests: clean.

Deviations:
- No `_selected_image` helper: the page already reads the image bytes and MIME once, before the
  buttons, and both buttons use them through a small local `_read(response_format)`. With no image
  selected, a trace reports "empty image" (no request), as the Read path always has; the page
  never had a separate "no image selected" message.
- With `Paste reply JSON`, either button renders the one pasted trace with no request (spec 24:
  the paste flow stays single-trace). This is what makes the plan's paste-then-Compare test
  still show `Alice`.
- `tests/test_scorecard_lab.py` needed no change: the `Source` radio is still `at.radio[0]`.
- The page tests import `LAB_PAGE`, `_lab` and `_paste` from `tests/test_scorecard_lab.py` instead
  of copying them, and use a local `one_image` fixture (a PNG) and a `format_calls` stub.

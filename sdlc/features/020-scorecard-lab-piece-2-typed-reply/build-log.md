# Build log: 020-scorecard-lab-piece-2-typed-reply

## Phase 1: Declare pydantic dependency

Status: done. Files: `pyproject.toml`, `requirements.txt`, `uv.lock`, `tests/test_pydantic_dependency.py`.

Declared `pydantic>=2` in both dependency files and ran `uv lock`, which added only
pydantic 2.14.4, pydantic-core 2.50.5, annotated-types 0.8.0 and typing-inspection 0.4.5.

Commands:
- `uv lock`: resolved 93 packages, 4 added, none changed.
- `sdlc_stage.py verify --test-command "python -m pytest -q && behave --format progress" --feature 020-scorecard-lab-piece-2-typed-reply --phase 1`: exit 0, 2 passed.

Deviations: the lock test reads `packages["pydantic"]` directly (a missing entry fails with
`KeyError`) instead of a separate `"pydantic" in packages` assert.

## Phase 2: Typed reply models and notes

Status: done. Files: `league_scorecard.py`, `tests/test_scorecard_reply_models.py`.

Added `PlayerRead` and `ScorecardPlayersReply`, whose before-validator keeps exactly what
`coerce_par_values`, `_player_label`, `_player_fields` and `coerce_hole_scores` keep and notes
each dropped item in reply order; `LeagueScorecardPlayersResult` gained `notes`.

Commands:
- `sdlc_stage.py verify --test-command "python -m pytest -q && behave --format progress" --feature 020-scorecard-lab-piece-2-typed-reply --phase 2`: exit 0, 9 passed.

Deviations:
- `LeagueScorecardPlayersResult.pars` keeps `field(default_factory=dict)`: the plan's `= {}`
  is a mutable dataclass default, which Python rejects.
- The par and hole-score "is it dropped" check is one helper, `_dropped_hole_notes`, used for both.
- As `scorecard_player_entries` does, a `players` value that is not a list counts as no
  players, and a player record that is not an object is skipped (noted as "no label, skipped")
  instead of raising.
- The tests share an `_alice(**members)` record builder.

## Phase 3: Wire validated replies into the read result

Status: done. Files: `league_scorecard.py`, `tests/test_scorecard_reply_models.py`.

`_players_result_from_body` now builds the result from `ScorecardPlayersReply.model_validate`,
re-indexing players from 0 and carrying `notes`; the read already returns that helper's result.

Commands:
- `sdlc_stage.py verify ... --phase 3`: exit 0, 16 passed.
- `sdlc_stage.py verify ... --phase 3 --full`: exit 0; whole suite 378 passed, 17 scenarios passed.

Deviations:
- A "no readable players" result keeps empty `pars` (the plan passed `reply.pars`): the existing
  `tests/test_league_scorecard_hole_read.py::test_reply_without_players_returns_no_readable_players_and_empty_pars`
  pins it, and the first `--full` run failed on it. It still carries the skip notes.
- `model_validate` stays inside the existing `try` (a failure is "unparseable response"), so the
  read still never raises; the existing log lines are kept.
- The integration tests share one two-player reply (`TWO_PLAYERS`) and a `_stub` helper; the
  failure test is parametrized over the two errors.

## Phase 4: Show notes in the Scorecard Lab

Status: done. Files: `pages/7_🧪_Scorecard_Lab.py`, `tests/test_scorecard_lab.py`.

Under the player tables the Lab shows one caption per note, or one "No notes" caption,
whenever the read kept at least one player.

Commands:
- `sdlc_stage.py verify --test-command "python -m pytest -q && behave --format progress" --feature 020-scorecard-lab-piece-2-typed-reply --phase 4 --full`: exit 0; whole suite 380 passed, 17 scenarios passed; phases 1-4 passed.

Deviations:
- The page had no `if result.players:` branch (the plan assumed one): the captions sit in a new
  `if trace.result.players:` block after the player loop, written as
  `for note in trace.result.notes or ["No notes"]`.

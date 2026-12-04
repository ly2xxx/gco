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

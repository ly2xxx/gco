<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/scorecard-lab.md#rules-for-every-piece,docs/scorecard-lab.md#facts-the-plan-must-not-guess,docs/scorecard-lab.md#done,docs/scorecard-lab.md#piece-2@8c0b3aa -->
## Approach
Add the pydantic dependency, introduce `PlayerRead` / `ScorecardPlayersReply` with one before-validator that reuses the existing coercion helpers to produce the same kept values plus exact drop notes, add `notes` to `LeagueScorecardPlayersResult`, wire `_players_result_from_body` to the validated model with zero-based player indexes, and render the notes as Lab captions. Existing public names, the League page, the single-player read and all existing tests stay unchanged.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `pydantic>=2` is declared in `pyproject.toml` and `requirements.txt`, and `uv.lock` is updated. | 1 | Phase 1 |
| The multi-player read validates replies through `PlayerRead` / `ScorecardPlayersReply` and keeps exactly the players, fields, pars and hole scores that today's `scorecard_player_entries` and `coerce_par_values` keep for the same input. | 2, 3, 4, 5, 6, 7, 8, 9, 10, 15 | Phase 2, Phase 3 |
| Every dropped par, unlabeled player, unknown field and bad hole score produces a note in reply order in the approved format; a field is dropped when `normalize_field_name(key)` is not one of the kept fields. | 3, 4, 5, 6, 7, 8 | Phase 2 |
| `LeagueScorecardPlayersResult` carries the notes (empty by default), players are re-indexed from 0, and the Lab shows one caption per note under the players or "No notes". | 9, 11, 16, 17, 18 | Phase 2, Phase 3, Phase 4 |
| `tests/test_scorecard_reply_models.py` covers each note kind and asserts the kept values equal `scorecard_player_entries` / `coerce_par_values` on the same input. | 2, 3, 4, 5, 6, 7, 8, 15, 19 | Phase 2, Phase 3 |
| The existing tests still pass. | 19 | All phases, final whole-suite verification |

## Phase 1: Declare pydantic dependency

<!-- phase: 1 -->
<!-- targets: pyproject.toml, requirements.txt, uv.lock, tests/test_pydantic_dependency.py -->
<!-- frozen: tests/test_dependency_floors.py, tests/test_theme_button_styles.py -->

**Goal:** `pyproject.toml`, `requirements.txt` and `uv.lock` declare a resolvable pydantic 2.x dependency.

**Changes:**
- `pyproject.toml`: add the exact string `"pydantic>=2"` to `[project].dependencies`. Do not add it to optional dependency groups.
- `requirements.txt`: add the exact line `pydantic>=2`.
- `uv.lock`: regenerate after editing `pyproject.toml` by running `uv lock` from the repository root, then commit the regenerated lock. The lock must contain a `[[package]]` entry with `name = "pydantic"` and a `version` whose major component is at least `2`; include the transitive packages the resolver adds.
- `tests/test_pydantic_dependency.py`: new test module using only `pathlib`, `tomllib` and `pytest`; no imports from `league_scorecard` in this phase.
  - `test_pydantic_declared_in_pyproject_and_requirements`:
    - parse `pyproject.toml` with `tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())`
    - assert `"pydantic>=2" in data["project"]["dependencies"]`
    - read `requirements.txt` lines, strip whitespace, skip blank/comment lines, and assert `"pydantic>=2" in lines`
  - `test_lockfile_contains_pydantic_v2`:
    - parse `uv.lock` with `tomllib.loads((REPO_ROOT / "uv.lock").read_text())`
    - build `{package["name"]: package for package in data["package"]}`
    - assert `"pydantic" in packages`
    - assert `int(packages["pydantic"]["version"].split(".")[0]) >= 2`

**Definition of done:**
- [ ] `tests/test_pydantic_dependency.py`, test `test_pydantic_declared_in_pyproject_and_requirements`: proves spec behaviour 1 for both declaration files, with exact string assertions.
- [ ] `tests/test_pydantic_dependency.py`, test `test_lockfile_contains_pydantic_v2`: proves spec behaviour 1 for `uv.lock`, with exact TOML parsing and a major-version assertion.
- [ ] No production module imports pydantic yet; the repository still installs and imports as before.

**Verify:**
```bash
python -m pytest tests/test_pydantic_dependency.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Typed reply models and notes

<!-- phase: 2 -->
<!-- targets: league_scorecard.py, tests/test_scorecard_reply_models.py -->
<!-- frozen: tests/test_league_scorecard_*.py, tests/test_scorecard_lab.py, tests/test_theme_button_styles.py, tests/test_dependency_floors.py, tests/test_pydantic_dependency.py -->

**Goal:** `ScorecardPlayersReply.model_validate(reply)` returns today’s kept pars, players, fields and hole scores plus exact notes for every dropped item, and `LeagueScorecardPlayersResult` has a fresh empty `notes` list by default.

**Changes:**
- `league_scorecard.py`: add `from pydantic import BaseModel, model_validator` and ensure `field` is imported from `dataclasses` as `from dataclasses import dataclass, field`.
- `league_scorecard.py`: add exactly these models near the existing result dataclasses:
  ```python
  class PlayerRead(BaseModel):
      label: str
      fields: dict[str, str | int] = {}
      hole_scores: dict[int, int] = {}


  class ScorecardPlayersReply(BaseModel):
      pars: dict[int, int] = {}
      players: list[PlayerRead] = []
      notes: list[str] = []

      @model_validator(mode="before")
      @classmethod
      def _normalize_reply(cls, data: object) -> object:
          ...
  ```
- `league_scorecard.py`: implement `ScorecardPlayersReply._normalize_reply` exactly as follows:
  - If `data` is not a `Mapping`, return `data` unchanged so pydantic reports the normal validation error.
  - Set `raw = dict(data)`.
  - Set `raw_pars = raw.get("pars", {}) or {}`; set `pars = coerce_par_values(raw_pars)`.
  - If `raw_pars` is a `Mapping`, iterate `raw_pars.items()` in insertion order. For each `(key, value)`, call `single = coerce_par_values({key: value})`; if `not single` or any `pars.get(single_key) != single_value` for `(single_key, single_value)` in `single.items()`, append `f"pars.{key}: {value!r} dropped"` to the local `notes` list. If `raw_pars` is not a `Mapping`, append no par notes.
  - Set `raw_players = raw.get("players", []) or []`; set `players: list[dict[str, object]] = []`.
  - Iterate `enumerate(raw_players)` as `(i, record)`. For each record:
    - call `label = _player_label(record)`; if `label is None`, append `f"players[{i}]: no label, skipped"` and continue without producing field or hole-score notes.
    - call `kept_fields = _player_fields(record)`; set `raw_fields = record.get("fields", {}) or {}`. If `raw_fields` is a `Mapping`, iterate `raw_fields.items()` in insertion order; for each `(key, value)`, if `normalize_field_name(key) not in kept_fields`, append `f"players[{i}].fields.{key}: {value!r} dropped"`.
    - set `raw_hole_scores = record.get("hole_scores", {}) or {}`; set `kept_hole_scores = coerce_hole_scores(raw_hole_scores)`. If `raw_hole_scores` is a `Mapping`, iterate `raw_hole_scores.items()` in insertion order. For each `(key, value)`, call `single = coerce_hole_scores({key: value})`; if `not single` or any `kept_hole_scores.get(single_key) != single_value` for `(single_key, single_value)` in `single.items()`, append `f"players[{i}].hole_scores.{key}: {value!r} dropped"`.
    - append `{"label": label, "fields": kept_fields, "hole_scores": kept_hole_scores}` to `players`.
  - Return `{"pars": pars, "players": players, "notes": notes}`. Ignore any incoming `raw["notes"]`.
- `league_scorecard.py`: change `LeagueScorecardPlayersResult` to:
  ```python
  @dataclass(frozen=True)
  class LeagueScorecardPlayersResult:
      players: list[ScorecardPlayerEntry]
      unavailable_reason: str | None = None
      pars: dict[int, int] = {}
      notes: list[str] = field(default_factory=list)
  ```
- `league_scorecard.py`: do not change `scorecard_player_entries`, `coerce_par_values`, `_player_fields`, `_player_label`, `coerce_hole_scores`, `read_league_scorecard_players` or `_players_result_from_body` in this phase.
- `tests/test_scorecard_reply_models.py`: new module. Add the repository root to `sys.path` exactly as the existing scorecard tests do, then import `league_scorecard`. Use labeled records containing all of `"player"`, `"name"`, `"label"` and `"player_name"` set to the same non-empty string so `_player_label(record)` is deterministically non-empty without guessing which key it reads.
  - `test_typed_reply_keeps_values_and_has_no_notes`: raw reply `{"pars": {"1": 4}, "players": [{"player": "Alice", "name": "Alice", "label": "Alice", "player_name": "Alice", "fields": {}, "hole_scores": {"1": 4}}]}`. Assert `reply.pars == {1: 4}`, `len(reply.players) == 1`, `reply.players[0].label == "Alice"`, `reply.players[0].fields == {}`, `reply.players[0].hole_scores == {1: 4}`, `reply.notes == []`.
  - `test_dropped_pars_are_noted_in_reply_order`: raw `{"pars": {"bad-hole": 4, "1": 4, "also-bad": 5}, "players": []}`. Assert `reply.pars == league_scorecard.coerce_par_values(raw["pars"])`, `reply.players == []`, and `reply.notes == ["pars.bad-hole: 4 dropped", "pars.also-bad: 5 dropped"]`.
  - `test_unlabeled_player_is_skipped_with_only_a_skip_note`: raw `{"players": [{}, {"player": "Alice", "name": "Alice", "label": "Alice", "player_name": "Alice", "fields": {}, "hole_scores": {"1": 4}}]}`. Assert `len(reply.players) == 1`, `reply.players[0].label == "Alice"`, and `reply.notes == ["players[0]: no label, skipped"]`.
  - `test_unknown_field_is_noted_and_kept_fields_match`: raw `{"players": [{"player": "Alice", "name": "Alice", "label": "Alice", "player_name": "Alice", "fields": {"definitely_unknown_field": "zzz"}, "hole_scores": {}}]}`. Assert `reply.players[0].fields == {}` and `reply.notes == ["players[0].fields.definitely_unknown_field: 'zzz' dropped"]`.
  - `test_bad_hole_scores_are_noted_and_kept_hole_scores_match`: raw `{"players": [{"player": "Alice", "name": "Alice", "label": "Alice", "player_name": "Alice", "fields": {}, "hole_scores": {"bad-hole": 4, "1": 4}}]}`. Assert `reply.players[0].hole_scores == {1: 4}` and `reply.notes == ["players[0].hole_scores.bad-hole: 4 dropped"]`.
  - `test_notes_are_ordered_pars_then_players_fields_then_holes`: raw `{"pars": {"bad-par": 3}, "players": [{}, {"player": "Alice", "name": "Alice", "label": "Alice", "player_name": "Alice", "fields": {"unknown": "x"}, "hole_scores": {"bad-hole": 4}}]}`. Assert `reply.notes == ["pars.bad-par: 3 dropped", "players[0]: no label, skipped", "players[1].fields.unknown: 'x' dropped", "players[1].hole_scores.bad-hole: 4 dropped"]`.
  - `test_missing_members_default_without_notes`: assert `ScorecardPlayersReply.model_validate({})` gives `pars == {}`, `players == []`, `notes == []`; assert a reply with `{"players": [{"player": "Alice", "name": "Alice", "label": "Alice", "player_name": "Alice"}]}` gives one player with `fields == {}`, `hole_scores == {}`, `notes == []`.
  - `test_kept_values_equal_todays_helpers`: raw with one labeled player, one unknown field, one bad hole score, and one bad par. Assert `reply.pars == league_scorecard.coerce_par_values(raw["pars"])`, and for `kept = league_scorecard.scorecard_player_entries(raw)` compare `len(reply.players) == len(kept)` and each `reply.players[i].label == kept[i].label`, `.fields == kept[i].found_fields`, `.hole_scores == kept[i].hole_scores`.
  - `test_result_notes_default_is_empty_and_not_shared`: `a = LeagueScorecardPlayersResult(players=[])`; `b = LeagueScorecardPlayersResult(players=[])`; assert `a.notes == []`, `b.notes == []`, `a.notes is not b.notes`.

**Definition of done:**
- [ ] `tests/test_scorecard_reply_models.py` tests above prove spec behaviours 2–8 and 15 for the typed model, including each note kind, exact note order and exact kept-value equality against `scorecard_player_entries` / `coerce_par_values`.
- [ ] `tests/test_scorecard_reply_models.py::test_result_notes_default_is_empty_and_not_shared` proves spec behaviour 16.
- [ ] Existing scorecard, Lab and theme tests remain unchanged and are frozen for this phase.

**Verify:**
```bash
python -m pytest tests/test_scorecard_reply_models.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Wire validated replies into the read result

<!-- phase: 3 -->
<!-- targets: league_scorecard.py, tests/test_scorecard_reply_models.py -->
<!-- frozen: tests/test_league_scorecard_*.py, tests/test_scorecard_lab.py, tests/test_theme_button_styles.py, tests/test_dependency_floors.py, tests/test_pydantic_dependency.py -->

**Goal:** `_players_result_from_body` and `read_league_scorecard_players` return `LeagueScorecardPlayersResult` values built from the validated model, with zero-based player indexes and notes, while failure paths keep empty notes.

**Changes:**
- `league_scorecard.py`: replace the body of `_players_result_from_body(body: str) -> LeagueScorecardPlayersResult` with:
  - `parsed = parse_ollama_response(body)`.
  - If `parsed is None`, return `LeagueScorecardPlayersResult(players=[], unavailable_reason="unparseable response")` so `players == []`, `pars == {}`, `notes == []`.
  - `reply = ScorecardPlayersReply.model_validate(parsed)`.
  - If `not reply.players`, return `LeagueScorecardPlayersResult(players=[], unavailable_reason="no readable players", pars=reply.pars, notes=reply.notes)`.
  - Otherwise build `players = [ScorecardPlayerEntry(index=index, label=player.label, found_fields=player.fields, hole_scores=player.hole_scores) for index, player in enumerate(reply.players)]`.
  - Return `LeagueScorecardPlayersResult(players=players, pars=reply.pars, notes=reply.notes)`.
- `league_scorecard.py`: keep `read_league_scorecard_players` and `_read_league_scorecard_players` signatures unchanged. For a parseable body, `_read_league_scorecard_players` must return the `_players_result_from_body(body)` result so notes survive; if it already delegates, leave that call in place. For empty image, unsupported file type, `ScorecardRequestError`, and unexpected exceptions, return the existing reason with `players=[]` and the default empty `notes` list.
- `league_scorecard.py`: do not change `scorecard_player_entries`, `coerce_par_values`, `coerce_hole_scores`, `build_scorecard_players_payload`, `_post_ollama_generate`, `parse_ollama_response`, or any public signature.
- `tests/test_scorecard_reply_models.py`: append integration tests. Use `import json` and a helper `def _body(parsed: dict) -> str: return json.dumps({"response": json.dumps(parsed)})`.
  - `test_players_result_from_body_reindexes_and_carries_notes`: parsed reply with two labeled players, one dropped par, one unknown field and one bad hole score. Call `league_scorecard._players_result_from_body(_body(parsed))`. Assert `[player.index for player in result.players] == [0, 1]`, `result.unavailable_reason is None`, `result.pars == league_scorecard.coerce_par_values(parsed["pars"])`, `result.notes` equals the exact ordered note list, and each player’s `index`, `label`, `found_fields`, `hole_scores` equal `scorecard_player_entries(parsed)`.
  - `test_players_result_from_body_no_readable_players_keeps_skip_notes`: parsed `{"pars": {"1": 4}, "players": [{}]}`. Assert `result.players == []`, `result.unavailable_reason == "no readable players"`, and `result.notes == ["players[0]: no label, skipped"]`.
  - `test_players_result_from_body_unparseable_clears_notes`: call with `"not json"`. Assert `result.players == []`, `result.pars == {}`, `result.notes == []`, `result.unavailable_reason == "unparseable response"`.
  - `test_read_league_scorecard_players_matches_players_result_from_body`: monkeypatch `league_scorecard._post_ollama_generate` with a function accepting `(payload, timeout_seconds)` that returns `_body(parsed)` and records one call. Call `read_league_scorecard_players(b"\x89PNG\r\n\x1a\n", "image/png")`. Assert the result equals `_players_result_from_body(_body(parsed))`, including `notes`, and that exactly one call was made.
  - `test_read_league_scorecard_players_failures_have_empty_notes`: monkeypatch `_post_ollama_generate` to raise `league_scorecard.ScorecardRequestError("timeout")`; assert `players == []`, `notes == []`, `unavailable_reason == "timeout"`. Repeat with a plain `RuntimeError("boom")`; assert `players == []`, `notes == []`, `unavailable_reason == "service error"`.
  - `test_empty_and_unsupported_reads_have_empty_notes`: monkeypatch `_post_ollama_generate` with a function that raises `AssertionError` if called. Assert `read_league_scorecard_players(b"", None)` gives `players == []`, `notes == []`, `unavailable_reason == "empty image"`; assert an unsupported MIME type gives the existing `"unsupported file type"` reason with empty notes.

**Definition of done:**
- [ ] The appended `tests/test_scorecard_reply_models.py` tests prove spec behaviours 9, 10, 11, 12, 13, 14 and 15 through `_players_result_from_body` and `read_league_scorecard_players`.
- [ ] `test_players_result_from_body_reindexes_and_carries_notes` proves zero-based re-indexing and notes survive the read result.
- [ ] Existing `tests/test_league_scorecard_players_read.py`, `tests/test_league_scorecard_read.py` and `tests/test_league_scorecard_wiring.py` remain frozen and unchanged.

**Verify:**
```bash
python -m pytest tests/test_scorecard_reply_models.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Show notes in the Scorecard Lab

<!-- phase: 4 -->
<!-- targets: pages/7_🧪_Scorecard_Lab.py, tests/test_scorecard_lab.py -->
<!-- frozen: tests/test_scorecard_reply_models.py, tests/test_pydantic_dependency.py, tests/test_league_scorecard_*.py, tests/test_theme_button_styles.py, tests/test_dependency_floors.py -->

**Goal:** Every read-button result with at least one player renders one caption per note under the player tables, or exactly one `"No notes"` caption when there are no notes.

**Changes:**
- `pages/7_🧪_Scorecard_Lab.py`: inside the existing read-button result block, immediately after the existing per-player `st.subheader(label)` / `st.table` rendering loop and still inside the `if result.players:` branch, add:
  ```python
  if result.notes:
      for note in result.notes:
          st.caption(note)
  else:
      st.caption("No notes")
  ```
  Do not change the admin gate, the source radio, the button label, the failure-reason display, or any writer/session-state behaviour. Do not add captions when `result.players` is empty.
- `tests/test_scorecard_lab.py`: add two tests using the file’s existing `_lab()`, `_paste()`, `stub_tables` helpers and the same paste-then-click sequence as `test_admin_paste_run_renders_players_without_network`.
  - `test_admin_paste_run_shows_one_caption_per_note`: payload `{"pars": {"1": 4}, "players": [{"player": "Alice", "name": "Alice", "label": "Alice", "player_name": "Alice", "fields": {"definitely_unknown_field": "x"}, "hole_scores": {"bad-hole": 4}}]}`. After paste and clicking the button labelled `Read scorecard`, assert `[caption.value for caption in at.caption][-2:] == ["players[0].fields.definitely_unknown_field: 'x' dropped", "players[0].hole_scores.bad-hole: 4 dropped"]` and `"No notes" not in [caption.value for caption in at.caption]`.
  - `test_admin_paste_run_shows_no_notes_caption_when_no_notes`: payload `{"pars": {"1": 4}, "players": [{"player": "Alice", "name": "Alice", "label": "Alice", "player_name": "Alice", "fields": {}, "hole_scores": {"1": 4}}]}`. After paste and clicking the button labelled `Read scorecard`, assert `[caption.value for caption in at.caption][-1] == "No notes"` and `[caption.value for caption in at.caption].count("No notes") == 1`.
  - Keep `at.secrets["ADMIN_TOKEN"] = "..."` and `at.query_params["admin"] = "..."` exactly as the existing `_lab()` helper does; use the absolute page path from `_lab()`.

**Definition of done:**
- [ ] `tests/test_scorecard_lab.py::test_admin_paste_run_shows_one_caption_per_note` proves spec behaviour 17 with exact caption order and absence of `"No notes"`.
- [ ] `tests/test_scorecard_lab.py::test_admin_paste_run_shows_no_notes_caption_when_no_notes` proves spec behaviour 18 with exactly one `"No notes"` caption.
- [ ] The Lab remains read-only: no writer call, no file write and no League-page session-state key is added.

**Verify:**
```bash
python -m pytest tests/test_scorecard_lab.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Pydantic is not resolved in `uv.lock` or the exact declaration string drifts: Phase 1’s TOML and requirements assertions catch both declaration and lock major version.
- The before-validator changes a kept value relative to today’s helpers: Phase 2’s exact equality test against `scorecard_player_entries` and `coerce_par_values` catches parser drift.
- A note string, key text, value repr or ordering is wrong: Phase 2’s exact list assertions catch par, skip, field and hole notes and cross-kind order.
- The model drops or reorders players differently from the old read: Phase 3’s re-index and equality tests catch player order and index drift.
- `_players_result_from_body` loses notes on the no-readable-player path or leaks notes on parse failures: Phase 3’s no-player, unparseable and transport-error tests catch both.
- The Lab renders notes for failed or no-player reads, or omits `"No notes"`: Phase 4’s two AppTest caption tests catch the player-present cases; the existing Lab failure tests remain frozen.
- `LeagueScorecardPlayersResult` shares a mutable default notes list: Phase 2’s distinct-list identity test catches it.
- Existing pinned behaviour breaks, especially `"format": "json"` tests and `THEME_CSS` rule counts: no phase edits those paths; the final whole-suite run and the frozen lists catch accidental edits.

## Open questions
- The approved design does not name the `@model_validator(mode="before")` method. Assumption: it is private and named `_normalize_reply`; no public name changes.
- The approved design does not spell out interleaving across note kinds. Assumption: notes follow spec behaviour 7 exactly: all dropped pars first, then each player in reply order, with fields before hole scores inside a labeled player.
- The approved design does not say whether incoming reply `notes` are preserved. Assumption: incoming `notes` are ignored and only generated notes are returned.
- The approved design does not say whether the Lab shows `"No notes"` for failed or no-player reads. Assumption: the caption block is only rendered when `result.players` is non-empty; failure and no-player rendering keep the existing failure-reason display.
- The exact pydantic version written into `uv.lock` is resolver output. Assumption: the build environment can run `uv lock` once after the dependency edit; the test only requires a pydantic major version at least `2`.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/020-scorecard-lab-piece-2-typed-reply/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/020-scorecard-lab-piece-2-typed-reply`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.


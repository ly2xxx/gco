<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/scorecard-lab.md#rules-for-every-piece,docs/scorecard-lab.md#facts-the-plan-must-not-guess,docs/scorecard-lab.md#done,docs/scorecard-lab.md#piece-2@e9a4abb -->
## Summary
The multi-player scorecard read validates the model reply through new `PlayerRead` and `ScorecardPlayersReply` models, keeping today’s players, fields, pars and hole scores while collecting every dropped item as a note. `LeagueScorecardPlayersResult` carries those notes, the Scorecard Lab shows them under the players, and `pydantic>=2` becomes a declared dependency. The League page and single-player read keep their existing public behaviour.

## Behaviour
1. Given `pyproject.toml`, `requirements.txt` and `uv.lock`, when inspected, then `pyproject.toml` and `requirements.txt` each declare `pydantic>=2`, and `uv.lock` contains a pydantic version satisfying `>=2`.

2. Given a parsed reply mapping with `pars`, `players`, player `fields` and player `hole_scores`, when `ScorecardPlayersReply.model_validate(reply)` is called, then `pars` equals `coerce_par_values(raw_pars)`, every kept player is a `PlayerRead` in reply order with `label` equal to `_player_label(record)`, `fields` equal to `_player_fields(record)`, `hole_scores` equal to `coerce_hole_scores(raw_hole_scores)`, and `notes` is empty when nothing is dropped.

3. Given a raw `pars` mapping containing entries that `coerce_par_values` drops, when `ScorecardPlayersReply.model_validate(reply)` is called, then `pars` equals `coerce_par_values(raw_pars)`, and `notes` contains one `"pars.<key>: <value!r> dropped"` per dropped entry in reply order, using the original key as text and the raw value’s repr.

4. Given a raw player record for which `_player_label(record)` is `None`, when `ScorecardPlayersReply.model_validate(reply)` is called, then that player is absent from `players`, its note is `"players[<i>]: no label, skipped"` with `<i>` being its zero-based position in the raw reply, and it contributes no field or hole-score notes.

5. Given a labeled raw player record whose `fields` contains a key for which `normalize_field_name(key)` is not a key of `_player_fields(record)`, when `ScorecardPlayersReply.model_validate(reply)` is called, then that player’s `fields` equal `_player_fields(record)`, and `notes` contains `"players[<i>].fields.<key>: <value!r> dropped"` with the original key, raw value repr, and field reply order.

6. Given a labeled raw player record whose `hole_scores` contains entries that `coerce_hole_scores` drops, when `ScorecardPlayersReply.model_validate(reply)` is called, then that player’s `hole_scores` equal `coerce_hole_scores(raw_hole_scores)`, and `notes` contains one `"players[<i>].hole_scores.<key>: <value!r> dropped"` per dropped entry in hole-score reply order.

7. Given a reply containing multiple note kinds, when `ScorecardPlayersReply.model_validate(reply)` is called, then notes appear in this order: dropped `pars` entries in reply order, then each player in reply order, where a skipped unlabeled player contributes only its skip note and a labeled player contributes its unknown-field notes in field reply order followed by its bad-hole-score notes in hole-score reply order.

8. Given a reply with missing `pars`, missing `players`, or a player with missing `fields` or `hole_scores`, when `ScorecardPlayersReply.model_validate(reply)` is called, then missing members default to `{}` or `[]` and the absence itself produces no note.

9. Given a parseable body that yields a parsed reply, when `_players_result_from_body(body)` is called, then it returns a `LeagueScorecardPlayersResult` built from `ScorecardPlayersReply.model_validate(parsed)`, with `players` re-indexed from 0 in reply order and with `pars` and `notes` equal to the validated model’s.

10. Given a supported image and a body yielding a parsed reply, when `read_league_scorecard_players(image_bytes, mime_type)` returns, then its result equals `_players_result_from_body(body)`, including `notes`.

11. Given a parseable body whose reply yields no kept players, when `_players_result_from_body(body)` is called, then `players == []`, `unavailable_reason == "no readable players"`, and `notes` contains any generated unlabeled-player notes.

12. Given a body that cannot be parsed, when `_players_result_from_body(body)` is called, then `players == []`, `pars == {}`, `notes == []`, and `unavailable_reason == "unparseable response"`.

13. Given an empty image or an unsupported file type, when `read_league_scorecard_players` is called, then no `_post_ollama_generate` call is made, `players == []`, `notes == []`, and `unavailable_reason` is the existing `"empty image"` or `"unsupported file type"`.

14. Given a request that raises `ScorecardRequestError` or an unexpected exception, when `read_league_scorecard_players` is called, then `players == []`, `notes == []`, and `unavailable_reason` is the existing `ScorecardRequestError` text or `"service error"`.

15. Given a parseable reply, when the resulting `players`, `unavailable_reason` and `pars` are compared with `scorecard_player_entries(parsed)` and `coerce_par_values(parsed.get("pars"))`, then the kept `index`, `label`, `found_fields`, `hole_scores` and `pars` values are equal and only `notes` is new.

16. Given `LeagueScorecardPlayersResult(players=[])` constructed without `notes`, when inspected, then `notes == []`, and constructing two such results produces distinct `notes` lists.

17. Given an admin Scorecard Lab run whose result has at least one player and `notes == [note1, note2]`, when the read button block renders, then under the player tables there is one `st.caption` per note in that order and no `"No notes"` caption.

18. Given an admin Scorecard Lab run whose result has at least one player and `notes == []`, when the read button block renders, then under the player tables there is exactly one `st.caption` with text `"No notes"`.

19. Given the full pytest suite, when run without network, secrets or manual steps, then all pre-existing tests pass unchanged and `tests/test_scorecard_reply_models.py` covers each note kind and asserts kept values equal `scorecard_player_entries` / `coerce_par_values` on the same input.

## Interfaces

### `pyproject.toml`
- Add `"pydantic>=2"` to `[project].dependencies`.

### `requirements.txt`
- Add `pydantic>=2`.

### `uv.lock`
- Update the lock so it resolves a pydantic version satisfying `>=2`.

### `league_scorecard.py`
Add these models:

```python
class PlayerRead(BaseModel):
    label: str
    fields: dict[str, str | int] = {}
    hole_scores: dict[int, int] = {}


class ScorecardPlayersReply(BaseModel):
    pars: dict[int, int] = {}
    players: list[PlayerRead] = []
    notes: list[str] = []
```

- `ScorecardPlayersReply` has one `@model_validator(mode="before")` classmethod. Its method name is not specified by the approved design; see Open questions. It reuses `coerce_par_values`, `_player_label`, `_player_fields` and `coerce_hole_scores` and appends the notes defined in Behaviour.

Change this existing dataclass:

```python
@dataclass(frozen=True)
class LeagueScorecardPlayersResult:
    players: list[ScorecardPlayerEntry]
    unavailable_reason: str | None = None
    pars: dict[int, int] = {}
    notes: list[str] = field(default_factory=list)
```

Keep these signatures unchanged:

```python
def _players_result_from_body(body: str) -> LeagueScorecardPlayersResult
def read_league_scorecard_players(
    image_bytes: bytes,
    mime_type: str | None,
    *,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
) -> LeagueScorecardPlayersResult
def scorecard_player_entries(parsed: Mapping[str, object]) -> list[ScorecardPlayerEntry]
```

`_players_result_from_body` now validates through `ScorecardPlayersReply.model_validate` and re-indexes kept players from 0. `scorecard_player_entries` keeps its current signature and output.

### `pages/7_🧪_Scorecard_Lab.py`
- In the existing read-button result block, under the rendered player tables, render one `st.caption(note)` per entry in `result.notes`, or exactly one `st.caption("No notes")` when `result.notes` is empty and at least one player is shown.
- The existing admin gate and read-only behaviour are unchanged.

### `tests/test_scorecard_reply_models.py`
- Add this test module. It must run without network access, secrets or manual steps and must cover each note kind plus kept-value equality against `scorecard_player_entries` / `coerce_par_values`.

## Out of scope
- The AI season summary and `ai_summary.py`.
- The single-player `read_league_scorecard` / `build_scorecard_payload` read.
- Any change to `pages/3_🏆_League.py`, or renaming/changing public names and signatures in `league_scorecard.py`.
- Saving, uploading, file writes, or League-page session-state keys from the Lab; the Lab stays read-only and admin-only.
- A `st.navigation` refactor, retries, model fallbacks, or adding rules to `THEME_CSS`.
- Changing the prompt, request payload, response format, model selection, timeout defaults, or HTTP error handling.

## Open questions
- The approved design does not name the `@model_validator(mode="before")` method on `ScorecardPlayersReply`. Assumption: it is a private classmethod and not part of the public interface.
- The approved design says notes are appended “in reply order” but does not spell out interleaving across note kinds. Assumption: the order is the one written in Behaviour criterion 7.
- The approved design does not say whether a raw `notes` field in the reply is preserved. Assumption: incoming `notes` is ignored and `notes` is generated only from dropped items.
- The approved design does not say whether the Lab shows `"No notes"` when a read fails or yields no players. Assumption: the notes caption block is only specified here for results with at least one player; failure and no-player rendering keep the existing failure-reason display.

<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/scorecard-lab.md#rules-for-every-piece,docs/scorecard-lab.md#facts-the-plan-must-not-guess,docs/scorecard-lab.md#piece-1@c6393f0 -->
## Summary
Adds a hidden admin-only Scorecard Lab page and read-trace helpers in `league_scorecard.py`. Admins can inspect image and pasted-reply traces, while the League page keeps its current reader behavior and public result shapes.

## Behaviour
1. Given a non-empty JPEG image and `_post_ollama_generate` stubbed to return a valid players body, when `trace_scorecard_read` is called, then the returned trace has `result.unavailable_reason is None`.
2. Given the same image trace, when inspected, then `trace.result.players` contains the `ScorecardPlayerEntry` values parsed from the stubbed body.
3. Given the same image trace, when inspected, then `trace.raw_body` equals the body returned by `_post_ollama_generate`.
4. Given the same image trace, when inspected, then `trace.model` equals the model passed to `trace_scorecard_read`.
5. Given the same image trace, when inspected, then `trace.response_format` equals `"json"`.
6. Given the same image trace, when inspected, then `trace.image_bytes` equals `len(image_bytes)`.
7. Given the same image trace, when inspected, then `trace.elapsed_seconds` is a float greater than or equal to `0.0`.
8. Given a JPEG image, an explicit model and a timeout, when `trace_scorecard_read` runs, then `_post_ollama_generate` receives `build_scorecard_players_payload(image_bytes, model=<model>)` and the passed timeout.
9. Given empty image bytes, when `trace_scorecard_read` is called, then the trace has `result.unavailable_reason == "empty image"`, `raw_body == ""`, and `_post_ollama_generate` is not called.
10. Given bytes for an unsupported file type, when `trace_scorecard_read` is called, then the trace has `result.unavailable_reason == "unsupported file type"`, `raw_body == ""`, and `_post_ollama_generate` is not called.
11. Given `_post_ollama_generate` raises `ScorecardRequestError("http 500")`, when `trace_scorecard_read` is called, then the trace has `result.unavailable_reason == "http 500"`.
12. Given `_post_ollama_generate` raises `ScorecardRequestError("timeout")`, when `trace_scorecard_read` is called, then the trace has `result.unavailable_reason == "timeout"`.
13. Given `_post_ollama_generate` raises `ScorecardRequestError("network error")`, when `trace_scorecard_read` is called, then the trace has `result.unavailable_reason == "network error"`.
14. Given `_post_ollama_generate` raises an unexpected exception, when `trace_scorecard_read` is called, then the trace has `result.unavailable_reason == "service error"` and no exception is raised.
15. Given `_post_ollama_generate` returns a body that is not parseable, when `trace_scorecard_read` is called, then the trace has `result.unavailable_reason == "unparseable response"` and `raw_body` equals that returned body.
16. Given `_post_ollama_generate` returns a parseable body with no readable players, when `trace_scorecard_read` is called, then the trace has `result.unavailable_reason == "no readable players"`.
17. Given a whole Ollama body containing a players response, when `trace_scorecard_reply` is called, then the trace has `model == "pasted"`, `elapsed_seconds == 0.0`, and the parsed `ScorecardPlayerEntry` values.
18. Given the model’s own JSON shape `{"players": ...}`, when `trace_scorecard_reply` is called, then the trace has `model == "pasted"`, `elapsed_seconds == 0.0`, and the parsed `ScorecardPlayerEntry` values.
19. Given pasted text that matches neither accepted paste form, when `trace_scorecard_reply` is called, then the trace has `result.unavailable_reason == "unparseable response"`.
20. Given a valid pasted reply and `_post_ollama_generate` monkeypatched to fail if called, when `trace_scorecard_reply` is called, then the trace returns without raising and `_post_ollama_generate` is not called.
21. Given a non-admin visitor, when `pages/7_🧪_Scorecard_Lab.py` is loaded through `AppTest`, then the page shows exactly the API Data error `Unauthorized: You need admin privileges to access this page.` and renders no `Read scorecard` button.
22. Given an admin opens the Lab, when the page renders, then the source radio offers `upload an image`, `pick a file in SCORECARD_IMAGES_DIR`, and `paste reply JSON`, with `upload an image` selected first.
23. Given files in `SCORECARD_IMAGES_DIR`, when the stored-image source is used, then the picker options are the sorted filenames from that directory.
24. Given `SCORECARD_IMAGES_DIR` has no files, when the stored-image source is used, then the choice is shown as unavailable and the page does not error.
25. Given an admin opens the Lab, when the inputs render, then the model input defaults to `_scorecard_model()` and the timeout input defaults to `120.0`.
26. Given an admin submits a valid pasted reply and clicks `Read scorecard`, when the trace completes, then the page displays the trace model, response format, image byte count, elapsed seconds, raw body in `st.code`, and the players’ labels.
27. Given an admin submits a valid pasted reply and clicks `Read scorecard`, when a player is rendered, then the page displays the player’s fields, `scorecard_verification_table(...)` as a table, and `scorecard_score_type_counts(...)`.
28. Given an admin submits an invalid pasted reply and clicks `Read scorecard`, when the trace completes, then the page displays `unparseable response` as the reason.
29. Given `theme.THEME_CSS`, when read, then it contains the rule `[data-testid="stSidebarNav"] li:has(a[href*="Scorecard_Lab"]) { display: none; }`.
30. Given `pages/6_💾_API_Data.py`, when its source is inspected after the admin gate, then it contains `st.page_link("pages/7_🧪_Scorecard_Lab.py", label="Scorecard Lab", icon="🧪")`.
31. Given `pages/7_🧪_Scorecard_Lab.py`, when its source is inspected, then it contains no `save_scores` or `github_upload_image` call.
32. Given the existing public reader API, when the change is applied, then `read_league_scorecard_players(image_bytes, mime_type, *, timeout_seconds=DEFAULT_TIMEOUT_SECONDS) -> LeagueScorecardPlayersResult` remains callable with the same signature and `LeagueScorecardPlayersResult` / `ScorecardPlayerEntry` field names and values are unchanged.
33. Given the repository test suite, when `pytest` runs without network access, secrets or file writes, then the new `tests/test_scorecard_lab.py` and all existing tests pass.

## Interfaces
### `league_scorecard.py`
```python
@dataclass(frozen=True)
class ScorecardReadTrace:
    model: str
    response_format: str
    image_bytes: int
    elapsed_seconds: float
    raw_body: str
    result: LeagueScorecardPlayersResult


def _players_result_from_body(body: str) -> LeagueScorecardPlayersResult: ...


def trace_scorecard_read(
    image_bytes: bytes,
    mime_type: str | None,
    *,
    model: str | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
) -> ScorecardReadTrace: ...


def trace_scorecard_reply(text: str) -> ScorecardReadTrace: ...
```
`_read_league_scorecard_players` keeps its current signature and now uses `_players_result_from_body` for the parse half. `DEFAULT_TIMEOUT_SECONDS`, `SCORECARD_IMAGES_DIR`, `_scorecard_model()`, `build_scorecard_players_payload`, `scorecard_verification_table` and `scorecard_score_type_counts` are used as they exist today.

### `pages/7_🧪_Scorecard_Lab.py`
New Streamlit page. It uses `st.set_page_config(...)`, calls `inject_theme(st)`, then applies the API Data admin gate exactly:
```python
if not is_admin_user():
    st.error("Unauthorized: You need admin privileges to access this page.")
    st.stop()
```
It provides the source radio (`upload an image`, `pick a file in SCORECARD_IMAGES_DIR`, `paste reply JSON`), model input defaulting to `_scorecard_model()`, timeout input defaulting to `120.0`, the `Read scorecard` button, and the trace/player displays described above.

### `theme.py`
`THEME_CSS: str` gains this exact appended rule:
```css
[data-testid="stSidebarNav"] li:has(a[href*="Scorecard_Lab"]) { display: none; }
```

### `pages/6_💾_API_Data.py`
After the existing admin gate, add:
```python
st.page_link("pages/7_🧪_Scorecard_Lab.py", label="Scorecard Lab", icon="🧪")
```

### Unchanged public API
```python
def read_league_scorecard_players(
    image_bytes: bytes,
    mime_type: str | None,
    *,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
) -> LeagueScorecardPlayersResult: ...
```
`LeagueScorecardPlayersResult(players, unavailable_reason=None, pars={})` and `ScorecardPlayerEntry(index, label, found_fields, hole_scores={})` keep their existing fields.

## Out of scope
- Changing `pages/3_🏆_League.py`, the single-player scorecard read, `build_scorecard_payload`, or `ai_summary.py`.
- Persisting or uploading anything from the Lab, retries, model fallbacks, or a `st.navigation` refactor.
- The AI season summary or any other AI feature.
- Renaming or changing the existing public reader signatures or frozen dataclass field names.
- Adding new data writers or changing League-page session-state keys.

## Open questions
- The approved piece defines `ScorecardReadTrace.response_format`, `image_bytes` and `raw_body` but not their values for `trace_scorecard_reply`. Assumption for planning: `response_format` is `"json"`, `image_bytes` is `0`, and `raw_body` is the supplied `text`.
- The approved piece does not state `model` or `elapsed_seconds` for image traces that stop before a request is made. Assumption: `model` is the resolved `model or _scorecard_model()` value and `elapsed_seconds` is `0.0`.
- The exact wording for an empty `SCORECARD_IMAGES_DIR` is not specified. Assumption: the stored-image source is shown as unavailable, not as an error.
- What should the player section render when `scorecard_score_type_counts(...)` returns `None`? Assumption: omit the score-type-counts block for that player.

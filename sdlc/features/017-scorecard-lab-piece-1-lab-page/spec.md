<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/scorecard-lab.md#rules-for-every-piece,docs/scorecard-lab.md#facts-the-plan-must-not-guess,docs/scorecard-lab.md#piece-1@756d42d -->
## Summary

Add two non-raising trace entry points to `league_scorecard.py` and a new admin-only, read-only Scorecard Lab page at `pages/7_🧪_Scorecard_Lab.py` so admins can inspect the full multi-player scorecard read trace. The existing League page, its public names and its behaviour remain unchanged.

## Behaviour

1. Given a non-admin visitor, when `pages/7_🧪_Scorecard_Lab.py` is run through AppTest, then the page renders only the exact error `"Unauthorized: You need admin privileges to access this page."` and no Lab source selector, inputs, read button, trace details, player output or page link.
2. Given an admin visitor, when the Lab page is run, then a radio source selector offers exactly the three sources: image upload, sorted file from `SCORECARD_IMAGES_DIR`, and pasted reply JSON.
3. Given the admin Lab page first renders, when no model value has been supplied, then the model input default is `_scorecard_model()`.
4. Given the admin Lab page first renders, when no timeout value has been supplied, then the timeout input default is `120`.
5. Given `SCORECARD_IMAGES_DIR` contains files, when the directory-file source is selected, then the file options are the directory entries sorted.
6. Given `SCORECARD_IMAGES_DIR` is missing or empty, when the admin Lab page renders, then no exception is raised and the upload and paste sources remain available.
7. Given `trace_scorecard_read` is called with a non-empty supported image and `_post_ollama_generate` is monkeypatched to return a body containing one or more players, when it returns, then `result.unavailable_reason` is `None` and `result.players` contains the parsed players.
8. Given a successful `trace_scorecard_read`, when a model argument is supplied then `trace.model` equals that argument, and when it is omitted then `trace.model` equals `_scorecard_model()`.
9. Given a successful `trace_scorecard_read`, when it returns, then `response_format` is `"json"`, `image_bytes` equals `len(image_bytes)`, and `elapsed_seconds` is a non-negative float.
10. Given a successful `trace_scorecard_read`, when it returns, then `raw_body` equals the exact string returned by `_post_ollama_generate`.
11. Given empty image bytes, when `trace_scorecard_read` is called, then `_post_ollama_generate` is not called, `result.unavailable_reason` is `"empty image"`, and `raw_body` is `""`.
12. Given an unsupported MIME type, when `trace_scorecard_read` is called, then `_post_ollama_generate` is not called, `result.unavailable_reason` is `"unsupported file type"`, and `raw_body` is `""`.
13. Given `_post_ollama_generate` raises `ScorecardRequestError` with text `"http 500"`, `"timeout"` or `"network error"`, when `trace_scorecard_read` is called, then it returns a trace with `result.unavailable_reason` equal to that same text, `raw_body` `""`, and does not raise.
14. Given `_post_ollama_generate` raises any other exception, when `trace_scorecard_read` is called, then it returns a trace with `result.unavailable_reason` `"service error"`, `raw_body` `""`, and does not raise.
15. Given `_post_ollama_generate` returns `"not json"`, when `trace_scorecard_read` is called, then `result.unavailable_reason` is `"unparseable response"` and `raw_body` is `"not json"`.
16. Given `_post_ollama_generate` returns a body whose parsed player list is empty, when `trace_scorecard_read` is called, then `result.unavailable_reason` is `"no readable players"` and `raw_body` is the exact returned body.
17. Given any body accepted by the current players parser, when `_players_result_from_body(body)` is called, then its `players`, `pars` and `unavailable_reason` match what `_read_league_scorecard_players` produced for the same successful request before the change.
18. Given `_players_result_from_body` is monkeypatched to return a sentinel result, when `_read_league_scorecard_players` completes a successful request, then it returns that sentinel result unchanged.
19. Given `trace_scorecard_reply` receives a whole Ollama body, when it returns, then `result.players` contains the parsed players, `model` is `"pasted"`, `elapsed_seconds` is `0.0`, and `_post_ollama_generate` is not called.
20. Given `trace_scorecard_reply` receives the model's own JSON `{"players": ...}`, when it returns, then it is treated as `{"response": text}` and yields the same parsed players as the whole-Ollama-body form.
21. Given `trace_scorecard_reply` receives empty or malformed text, when it returns, then `result.unavailable_reason` is `"unparseable response"` and it does not raise.
22. Given `trace_scorecard_reply` receives JSON that parses but contains no players, when it returns, then `result.unavailable_reason` is `"no readable players"` and it does not raise.
23. Given an admin AppTest run with `at.secrets["ADMIN_TOKEN"]` and `at.query_params["admin"]`, when pasted reply JSON is submitted and the "Read scorecard" button is clicked, then the page displays the parsed player labels.
24. Given the Lab page displays a trace, when the trace is rendered, then it shows `model`, `response_format`, `image_bytes` and `elapsed_seconds`.
25. Given the Lab page displays a trace whose `result.unavailable_reason` is not `None`, when the trace is rendered, then that reason is shown; when it is `None`, then no failure reason is shown.
26. Given the Lab page displays a trace, when the trace is rendered, then `raw_body` is shown in `st.code`.
27. Given the Lab page displays a trace with players, when each player is rendered, then the player's `label` and `found_fields` are shown.
28. Given the Lab page displays a trace with players, when each player is rendered, then `scorecard_verification_table(result.pars, player.hole_scores)` is rendered as a table.
29. Given the Lab page displays a trace with players, when each player is rendered, then `scorecard_score_type_counts(result.pars, player.hole_scores)` is rendered.
30. Given the Lab page has pasted reply JSON selected, when any model and timeout values are present and "Read scorecard" is clicked, then the resulting trace has `model` `"pasted"` and `elapsed_seconds` `0.0`.
31. Given the Lab page source, when inspected, then it contains neither `save_scores` nor `github_upload_image`, calls no other `data.py` writer, and writes no file.
32. Given `THEME_CSS`, when inspected, then it contains exactly `[data-testid="stSidebarNav"] li:has(a[href*="Scorecard_Lab"]) { display: none; }`.
33. Given `pages/6_💾_API_Data.py`, when its source is inspected, then `st.page_link("pages/7_🧪_Scorecard_Lab.py", label="Scorecard Lab", icon="🧪")` appears after the `is_admin_user()` gate.
34. Given the existing test suite, when it is run offline, then all existing tests pass unchanged.

## Interfaces

**`league_scorecard.py`** — add these names and keep every existing public name and signature unchanged:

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

`_read_league_scorecard_players` keeps its current signature and calls `_players_result_from_body` for the parse half. For read traces, `response_format` comes from the players payload's `"format"` value, which `build_scorecard_players_payload` supplies as `"json"`; `raw_body` is `""` whenever no request is made. For `trace_scorecard_reply`, `model` is `"pasted"` and `elapsed_seconds` is `0.0`.

**`theme.py`** — `THEME_CSS: str` must append exactly:

```css
[data-testid="stSidebarNav"] li:has(a[href*="Scorecard_Lab"]) { display: none; }
```

**`pages/7_🧪_Scorecard_Lab.py`** — new page file. It calls `st.set_page_config(...)` and `inject_theme(st)`, then applies the `is_admin_user()` gate with the exact error and `st.stop()` described above. It uses `_scorecard_model()`, `DEFAULT_TIMEOUT_SECONDS`, `SCORECARD_IMAGES_DIR`, `trace_scorecard_read`, `trace_scorecard_reply`, `scorecard_verification_table` and `scorecard_score_type_counts`. It does not export new public functions.

**`pages/6_💾_API_Data.py`** — after the existing admin gate, add exactly:

```python
st.page_link("pages/7_🧪_Scorecard_Lab.py", label="Scorecard Lab", icon="🧪")
```

**`tests/test_scorecard_lab.py`** — new test module covering the trace success and each failure reason, raw-body retention, both paste forms, non-admin and admin AppTest runs, and the page-source checks named above.

## Out of scope

- The AI season summary and `ai_summary.py`.
- The single-player `read_league_scorecard` and `build_scorecard_payload`.
- A `st.navigation` refactor.
- Saving or uploading anything from the Lab.
- Retries or model fallbacks.
- Any change to `pages/3_🏆_League.py` or the League page's behaviour.
- Renaming or changing signatures of existing public names in `league_scorecard.py`.
- Adding pydantic or any other new dependency.
- Later Scorecard Lab pieces beyond this page and its trace functions.

## Open questions

- `response_format` for `trace_scorecard_reply` and for no-request read traces is not specified. Assumption: it is `"json"` in all traces, because the request payload uses `"format": "json"` and both accepted paste forms are JSON.
- `trace_scorecard_reply`'s `image_bytes` and `raw_body` values are not specified. Assumption: `image_bytes=0` and `raw_body=text`.
- `elapsed_seconds` for read traces where no request is made (empty image or unsupported file type) is not specified. Assumption: `0.0`.
- The exact widget labels and keys for the source radio, model, timeout, file picker and paste area are not specified. Assumption: they are plain Streamlit widgets, not an `st.form`, and no public widget-key API is introduced.
- When `scorecard_score_type_counts` returns `None`, the display behaviour is not specified. Assumption: the page renders no counts section for that player and does not raise.
- `SCORECARD_IMAGES_DIR` missing or empty is not specified beyond the file-pick source. Assumption: the page renders without raising and keeps the upload and paste sources available.
- The League page's session-state keys are not enumerated in the facts. Assumption: the Lab page makes no explicit `st.session_state[...] = ...` assignment, so it cannot overwrite a League key.

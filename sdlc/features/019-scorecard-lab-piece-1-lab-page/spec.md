<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/scorecard-lab.md#rules-for-every-piece,docs/scorecard-lab.md#facts-the-plan-must-not-guess,docs/scorecard-lab.md#piece-1@40bdc07 -->
## Summary
Adds a trace API beside the existing multi-player scorecard reader in `league_scorecard.py` and a new hidden, admin-only, read-only page `pages/7_🧪_Scorecard_Lab.py` where an admin can run the current reader on an uploaded image, a file already in `scorecard_images/`, or a pasted reply, and see the model, format, image size, elapsed seconds, failure reason, raw reply, and each parsed player. The League page, the reader's public signatures and its results stay exactly as they are, and the API Data page gains a link to the Lab.

## Behaviour

1. Given a visitor for whom `auth.is_admin_user()` is False, when the Lab page is run, then the page renders the text `Unauthorized: You need admin privileges to access this page.` and no radio, no text input, no file uploader, no selectbox, no "Read scorecard" button and no trace.
2. Given the Lab page is run as an admin, when it renders, then the source radio offers exactly the three choices upload an image, pick a file in `scorecard_images/`, and paste reply JSON.
3. Given the Lab page first renders for an admin, when no input has been touched, then the model input is pre-filled with `league_scorecard._scorecard_model()` and the timeout input is pre-filled with `120`.
4. Given the "pick a file" source is selected, when the picker is built, then its options are the file names inside `league_scorecard.SCORECARD_IMAGES_DIR` in ascending sorted order, and given that directory is missing or contains no files, then the picker has no options and the page still renders without raising.
5. Given `trace_scorecard_read` is called with a non-empty JPEG and `mime_type="image/jpeg"` while `_post_ollama_generate` is monkeypatched to return a stubbed body, then `league_scorecard._post_ollama_generate` was called exactly once with a payload whose `"format"` is `"json"`, `"model"` is the resolved model, `"prompt"` is `SCORECARD_PLAYERS_PROMPT`, `"images"` is `[base64.b64encode(image_bytes).decode("ascii")]`, `"stream"` is False and `"options"` is `{"temperature": 0}`, and with the `timeout_seconds` argument given to `trace_scorecard_read`.
6. Given `trace_scorecard_read` is called without `model`, when the request is made, then the payload's `"model"` and the returned `trace.model` both equal `league_scorecard._scorecard_model()`, and given it is called with `model="custom:cloud"`, then both equal `"custom:cloud"`.
7. Given `trace_scorecard_read` is called with `mime_type=None` and bytes starting with the PNG magic bytes, then a request is made (not `"unsupported file type"`) and the payload's `"images"` holds the base64 of those bytes.
8. Given a completed image trace, when it is inspected, then `trace.response_format` is `"json"`, `trace.image_bytes` equals `len(image_bytes)`, `trace.elapsed_seconds` is a float greater than or equal to 0.0, and `trace.raw_body` is the exact body string returned by `_post_ollama_generate`.
9. Given a successful image trace, when the Lab page renders after pressing "Read scorecard", then it shows the trace's model, its response format, its image size, its elapsed seconds, its raw body verbatim inside `st.code`, and no failure-reason line, because `trace.result.unavailable_reason` is None.
10. Given a successful trace whose result holds players, when the page renders, then for every player it shows the player's `label`, the player's `found_fields` as key/value pairs, a table whose values equal `league_scorecard.scorecard_verification_table(trace.result.pars, player.hole_scores)`, and the values of `league_scorecard.scorecard_score_type_counts(trace.result.pars, player.hole_scores)`; given the counts are None for a player, then that player is shown without counts and the page does not raise.
11. Given `image_bytes == b""`, when `trace_scorecard_read` is called, then it returns with `result.players == []`, `result.unavailable_reason == "empty image"`, `raw_body == ""`, `image_bytes == 0`, no exception, and `_post_ollama_generate` was not called; the page shows `empty image` as the failure reason.
12. Given `b"not an image"` with `mime_type="text/plain"`, when it is traced, then `result.unavailable_reason == "unsupported file type"`, `raw_body == ""`, and `_post_ollama_generate` was not called.
13. Given `_post_ollama_generate` raises `ScorecardRequestError("timeout")`, when the read is traced, then the call returns (raises nothing) with `result.players == []` and `result.unavailable_reason == "timeout"`, and the page shows `timeout` as the failure reason.
14. Given `_post_ollama_generate` raises `ScorecardRequestError("http 500")`, when the read is traced, then `result.unavailable_reason == "http 500"` and the raw body is kept as the empty string, because no body was returned.
15. Given `_post_ollama_generate` raises a `RuntimeError`, when the read is traced, then the call returns with `result.unavailable_reason == "service error"` and no exception escapes.
16. Given `_post_ollama_generate` returns `"not json"`, when the read is traced, then `result.unavailable_reason == "unparseable response"` and `trace.raw_body == "not json"`.
17. Given `_post_ollama_generate` returns an Ollama body whose players list is empty, when the read is traced, then `result.unavailable_reason == "no readable players"` and `trace.raw_body` is that body unchanged.
18. Given any body string, when `_players_result_from_body(body)` is called, then it returns a value equal to what `read_league_scorecard_players` returns for the same stubbed body today, and `_read_league_scorecard_players` obtains its result through that helper.
19. Given `text` is a whole Ollama body string, when `trace_scorecard_reply(text)` is called, then `_post_ollama_generate` is not called, `trace.model == "pasted"`, `trace.elapsed_seconds == 0.0`, `trace.response_format == "json"`, `trace.image_bytes == 0`, `trace.raw_body == text`, and `trace.result` equals `_players_result_from_body(text)`.
20. Given `text` is the model's own JSON `{"players": [...]}` with no `response` envelope, when `trace_scorecard_reply(text)` is called, then `trace.result.players` equals the players obtained by `_players_result_from_body('{"response": ' + json.dumps(text) + '}')`, `trace.model == "pasted"`, `trace.elapsed_seconds == 0.0`, and `_post_ollama_generate` is not called.
21. Given `text == ""`, when `trace_scorecard_reply("")` is called, then `trace.result.players == []`, `trace.result.unavailable_reason == "unparseable response"` and `trace.raw_body == ""`.
22. Given an admin selects the paste source, pastes a players JSON, and presses "Read scorecard" while `_post_ollama_generate` is monkeypatched to raise `AssertionError`, when the page reruns, then it renders the player rows from criterion 10 with model `pasted` and 0.0 seconds and no exception.
23. Given an admin picks one existing file from `scorecard_images/`, when "Read scorecard" is pressed with `_post_ollama_generate` monkeypatched to return a stubbed body, then the payload's `"images"` holds the base64 of that file's bytes and `trace.image_bytes` equals that file's size.
24. Given the Lab page is run as an admin and the "Read scorecard" button has not been pressed, then no model line, raw body or player row is rendered, and nothing from a previous run survives a rerun.
25. Given the source text of `pages/7_🧪_Scorecard_Lab.py`, then it contains no call to `save_scores`, `github_upload_image` or any other `data.py` writer, no file-open-for-write/download call, and no assignment to `st.session_state`; `pages/3_🏆_League.py` is not edited and `pages/3_🏆_League.py`'s source refers to neither `Scorecard_Lab` nor `trace_scorecard_read`.
26. Given any page calling `inject_theme(st)`, when rendered, then `theme.THEME_CSS` contains the rule `[data-testid="stSidebarNav"] li:has(a[href*="Scorecard_Lab"]) { display: none; }` inside its `<style>` block.
27. Given the source of `pages/6_💾_API_Data.py`, then after the `is_admin_user()` gate it contains `st.page_link("pages/7_🧪_Scorecard_Lab.py", label="Scorecard Lab", icon="🧪")`, and given a non-admin runs that page, then the gate stops before the link is rendered.
28. Given `read_league_scorecard_players` is called with its current signature, then its payload still carries `"format": "json"` and it returns the same `LeagueScorecardPlayersResult` values as today, and the existing tests in `tests/test_league_scorecard_players_read.py`, `tests/test_league_scorecard_read.py` and `tests/test_league_scorecard_wiring.py` pass unchanged.

## Interfaces

`league_scorecard.py` (additions only; no existing name, signature or return type changes; `_read_league_scorecard_players` keeps its signature and delegates its parse half to `_players_result_from_body`):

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

`theme.py`: the existing `THEME_CSS` string gains, inside its `<style>` block, the line
`[data-testid="stSidebarNav"] li:has(a[href*="Scorecard_Lab"]) { display: none; }`.
`inject_theme(st_module)` keeps its signature and behaviour.

`pages/6_💾_API_Data.py`: after the `is_admin_user()` gate and its `st.stop()`, add
`st.page_link("pages/7_🧪_Scorecard_Lab.py", label="Scorecard Lab", icon="🧪")`.

`pages/7_🧪_Scorecard_Lab.py` (new page script; exports no importable names). It calls,
in order: `st.set_page_config(...)`, `inject_theme(st)`, the `is_admin_user()` gate with
`st.error("Unauthorized: You need admin privileges to access this page.")` and `st.stop()`,
then the source radio, the model text input, the timeout number input, the "Read scorecard"
button, and — only after that button is pressed in this run — the trace renderer. It reads
`SCORECARD_IMAGES_DIR` for the picker and calls `trace_scorecard_read`,
`trace_scorecard_reply`, `scorecard_verification_table` and `scorecard_score_type_counts`
from `league_scorecard`. It imports nothing from `data.py` other than what `theme.inject_theme`
and `auth` already require.

`tests/test_scorecard_lab.py` (new): the tests that pin criteria 1–28, mocking Ollama by
monkeypatching `league_scorecard._post_ollama_generate`, using
`streamlit.testing.v1.AppTest.from_file` with `at.secrets["ADMIN_TOKEN"]` and
`at.query_params["admin"]` for page runs, and reading page sources as text where a
criterion is about source content.

## Out of scope
- The AI season summary and `ai_summary.py`, in any form.
- Any `st.navigation` refactor or other change to how pages are registered.
- Saving or uploading anything from the Lab, including persisting a pasted or read scorecard to the league scores or to GitHub.
- Retries, model fallbacks, or any change to the prompt, payload or timeout policy of the readers.
- Any change to the single-player `read_league_scorecard`, `build_scorecard_payload`, or the reader's existing public names and signatures.
- New dependencies (pydantic stays out).
- Editing `pages/3_🏆_League.py`, or persisting a trace in `st.session_state` across reruns.

## Open questions
- Direct URLs: the design only hides the sidebar entry. Assumption: reaching `Scorecard_Lab` by its own URL still works and is still gated by `is_admin_user()`.
- Pasted reply metadata: a pasted reply has no image and makes no request. Assumption: `trace_scorecard_reply` reports `image_bytes` 0 and `response_format` `"json"`, the format the read would have asked for.
- Timeout on paste: assumption: the timeout input is shown for every source and simply ignored by `trace_scorecard_reply`, which makes no request.
- Persistence: assumption: one press of "Read scorecard" renders that run's trace only; nothing is stored across reruns (criterion 24).
- `response_format` and `elapsed_seconds` for traces that fail before any request (`empty image`, `unsupported file type`): assumption: `response_format` is `"json"` in every trace, since that is the format the payload asks for, and `elapsed_seconds` is 0.0 when no request was timed.
- `raw_body` of a pasted trace: assumption: it is the pasted text exactly as supplied, not the internally wrapped `{"response": ...}` body.
- Widget labels: the design fixes only the button label `Read scorecard`, the `st.page_link` label `Scorecard Lab` with icon `🧪`, and the source descriptions. Assumption: the radio options read "Upload an image", "Pick from scorecard_images" and "Paste reply JSON", the inputs are labelled "Model" and "Timeout (seconds)", and tests address widgets by those labels.
- Missing directory: the design does not say what the picker does when `SCORECARD_IMAGES_DIR` is absent. Assumption: it lists nothing, the page still renders, and pressing the button traces an empty image (criterion 4).
- Nothing was revised: this is the first intent for this piece, since no earlier intent document was supplied.

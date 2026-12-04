<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/scorecard-lab.md#rules-for-every-piece,docs/scorecard-lab.md#facts-the-plan-must-not-guess,docs/scorecard-lab.md#done,docs/scorecard-lab.md#piece-3@569827c -->
## Summary

This change adds a JSON schema for the multi-player scorecard request and lets `OLLAMA_SCORECARD_FORMAT` or a new Scorecard Lab control choose between Ollama `format` `"schema"` and `"json"`. Admins can run both formats against the same scorecard image in the Lab and compare the resulting traces side by side. Existing League and single-player paths keep working, with schema as the installed default.

## Behaviour

1. Given `scorecard_players_schema()` is called, when its return value is inspected, then it is an object with top-level properties `pars` and `players`, and its top-level `required` list is exactly `["players"]`.

2. Given the `pars` property of `scorecard_players_schema()`, when inspected, then it is an object whose properties are named `"1"` through `"18"` and every property is typed integer.

3. Given the `players` property of `scorecard_players_schema()`, when inspected, then it is an array whose item schema is an object requiring `label` as a string and declaring a `fields` property that is an object with the ten keys of `LEAGUE_SCORECARD_FIELD_KEYS` (`date` and `venue` typed string; the other eight typed integer) plus a `hole_scores` property shaped like the `pars` object from criterion 2.

4. Given any reply that is valid under `scorecard_players_schema()`, when it is validated as `ScorecardPlayersReply`, then validation succeeds.

5. Given a reply valid under `scorecard_players_schema()` that omits top-level `pars` and omits `fields` and `hole_scores` from a player object, when it is validated as `ScorecardPlayersReply`, then validation succeeds.

6. Given `build_scorecard_players_payload(image_bytes, model=..., response_format="json")`, when called, then the returned payload has `"format"` equal to `"json"` and keeps its existing `"model"`, `"prompt"`, `"images"`, `"stream"` and `"options"` values.

7. Given `build_scorecard_players_payload(image_bytes, model=..., response_format="schema")`, when called, then the returned payload has `"format"` equal to `scorecard_players_schema()` and keeps its existing `"model"`, `"prompt"`, `"images"`, `"stream"` and `"options"` values.

8. Given `build_scorecard_players_payload(image_bytes, model=...)` is called without `response_format`, when it returns, then its `"format"` is `"json"`.

9. Given neither environment nor Streamlit secrets define `OLLAMA_SCORECARD_FORMAT`, when `_scorecard_format()` is called, then it returns `"schema"`.

10. Given `OLLAMA_SCORECARD_FORMAT` is set to `"json"` in any letter case, when `_scorecard_format()` is called, then it returns `"json"`.

11. Given `OLLAMA_SCORECARD_FORMAT` is set to any value other than case-insensitive `"json"`, when `_scorecard_format()` is called, then it returns `"schema"`.

12. Given `read_league_scorecard_players` is called with a valid image and no format override, when `OLLAMA_SCORECARD_FORMAT` is unset, then the request payload `"format"` equals `scorecard_players_schema()`.

13. Given `read_league_scorecard_players` is called with a valid image, when `OLLAMA_SCORECARD_FORMAT` is `"json"`, then the request payload `"format"` is `"json"`.

14. Given `trace_scorecard_read` is called with a valid image and `response_format="json"`, when it runs, then the request payload `"format"` is `"json"` and the returned trace’s `response_format` is `"json"`.

15. Given `trace_scorecard_read` is called with a valid image and `response_format="schema"`, when it runs, then the request payload `"format"` equals `scorecard_players_schema()` and the returned trace’s `response_format` is `"schema"`.

16. Given `trace_scorecard_read` is called with a valid image and `response_format=None`, when it runs, then it uses `_scorecard_format()` for the request payload and records that resolved value as the trace’s `response_format`.

17. Given `trace_scorecard_reply(text)` is called, when it returns, then the trace’s `response_format` is `"json"` regardless of `OLLAMA_SCORECARD_FORMAT`.

18. Given an empty image, when `read_league_scorecard_players` or `trace_scorecard_read` is called with either supported format, then no request is sent and the existing `"empty image"` result is returned.

19. Given an unsupported MIME type, when `read_league_scorecard_players` or `trace_scorecard_read` is called with either supported format, then no request is sent and the existing `"unsupported file type"` result is returned.

20. Given an admin opens `pages/7_🧪_Scorecard_Lab.py`, when the controls render, then a format radio offers the values `"schema"` and `"json"` and its selected value is `_scorecard_format()`.

21. Given the admin selects `"schema"` or `"json"` and clicks `Read scorecard` with an image, when the trace runs, then exactly one `trace_scorecard_read` call is made with that selected value as `response_format`.

22. Given `Source` is `Upload an image` or `Pick from scorecard_images` and the admin clicks `Compare both`, when the comparison runs, then exactly two `trace_scorecard_read` calls occur — one with `response_format="json"` and one with `response_format="schema"` — using the same image bytes and MIME type that the single trace would use.

23. Given `Compare both` has run, when the two traces are displayed, then both are rendered through the single page-local trace-rendering function used by the single-`Read scorecard` path and are shown side by side.

24. Given `Source` is `Paste reply JSON`, when the page is used, then `Compare both` does not issue any `trace_scorecard_read` call and the paste flow remains single-trace.

25. Given flake8 is run on `league_scorecard.py`, when it completes, then it reports no E302 or E303 warning for the `trace_scorecard_read` definition.

26. Given `tests/test_league_scorecard_players_read.py::test_request_uses_the_players_prompt` is run, when it checks the default players request, then it expects `scorecard_players_schema()` and it also includes a case expecting `"json"`.

27. Given `tests/test_scorecard_schema_format.py` is run, when it executes, then it covers `_scorecard_format` setting values, payload `"format"` per `response_format`, schema holes `"1"` through `"18"`, and `Compare both` issuing two requests under `AppTest`.

28. Given the full pytest suite is run without network access, secrets or manual steps, when it completes, then every existing test still passes, with only `test_request_uses_the_players_prompt` updated as specified.

## Interfaces

### `league_scorecard.py`

- Add `def scorecard_players_schema() -> dict:`.
- Change `def build_scorecard_players_payload(image_bytes: bytes, *, model: str, response_format: str = "json") -> dict[str, Any]:`.
- Add `def _scorecard_format() -> str:`.
- Change `def trace_scorecard_read(image_bytes: bytes, mime_type: str | None, *, model: str | None = None, timeout_seconds: float = 120.0, response_format: str | None = None) -> ScorecardReadTrace:`.
- Keep `read_league_scorecard_players`’ existing signature; internally it resolves the format with `_scorecard_format()` and passes it to `build_scorecard_players_payload`.
- Keep `trace_scorecard_reply`’s existing signature and its recorded `response_format` value `"json"`.
- Keep `ScorecardPlayerEntry`, `LeagueScorecardPlayersResult`, `PlayerRead`, `ScorecardPlayersReply` and `ScorecardReadTrace` field definitions unchanged.

### `pages/7_🧪_Scorecard_Lab.py`

- Add a format radio with option values exactly `"schema"` and `"json"`, defaulting to `_scorecard_format()`. The widget label and key are not specified by the approved design (see Open questions).
- Add a button labelled exactly `Compare both`.
- Add one page-local trace-rendering function used by both the single-`Read scorecard` path and the `Compare both` path. The function name is not specified by the approved design (see Open questions).
- The single `Read scorecard` path passes the selected radio value as `response_format` to `trace_scorecard_read`.
- The `Compare both` path calls `trace_scorecard_read` twice with `response_format="json"` and `response_format="schema"` on the same image bytes and MIME type.

## Out of scope

- The AI season summary, follow-up Q&A, or any change to `ai_summary.py`.
- A `st.navigation` refactor.
- Saving or uploading anything from the Lab, including calls to `save_scores` or `github_upload_image`, and setting any `st.session_state` key used by the League page.
- Retries or model fallbacks.
- Changes to `pages/3_🏆_League.py`, the single-player `read_league_scorecard` / `build_scorecard_payload`, or the single-player `"format": "json"` request.
- New rules in `THEME_CSS`.
- Changing `trace_scorecard_reply` away from `"json"`.
- A new upload or picker control for `Compare both`; it reuses the image the single trace would use.

## Open questions

- The approved design does not specify the format radio’s widget label or key, or the name of the page-local trace-rendering function. Assumption: these remain page-local details, tests select the radio by its `"schema"` / `"json"` option values, and `"Compare both"` is selected by its button label.
- The exact placement of the format radio and `Compare both` button relative to the existing `Source`, `Model`, `Timeout (seconds)` and `Read scorecard` controls is not specified. Assumption: they sit near those existing controls.
- The approved design does not state whether `fields` and `hole_scores` are required inside each player object. Assumption: only `label` is required inside a player object, and top-level `pars` is optional; replies omitting those optional members remain valid.
- The behaviour of `build_scorecard_players_payload` for a `response_format` other than `"json"` or `"schema"` is not specified. Assumption: callers pass only those two values; `_scorecard_format()` prevents the setting from producing anything else.
- `Compare both` under `Source = "Paste reply JSON"` is ambiguous. Assumption: `Compare both` applies only to `Upload an image` and `Pick from scorecard_images`; the paste flow stays single-trace.
- The payload builder defaults to `"json"` while the setting defaults to `"schema"`. Assumption: `read_league_scorecard_players` and `trace_scorecard_read` pass the resolved setting explicitly so installed behaviour defaults to schema, while direct callers of `build_scorecard_players_payload` that omit the argument still get `"json"`.

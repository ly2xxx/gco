<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/scorecard-lab.md#rules-for-every-piece,docs/scorecard-lab.md#facts-the-plan-must-not-guess,docs/scorecard-lab.md#piece-1@6c446a6 -->
## Approach
Extract the existing parse half of `_read_league_scorecard_players` into `_players_result_from_body`, then add a frozen `ScorecardReadTrace` plus `trace_scorecard_read` and `trace_scorecard_reply` beside the reader. Finally add the admin-only, read-only `pages/7_🧪_Scorecard_Lab.py`, hide its sidebar entry in `theme.THEME_CSS`, link it from the API Data page after its admin gate, and pin the whole behaviour with pytest and Streamlit `AppTest`. The League page and the readers’ public signatures stay untouched.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| An admin can open the Lab page and run a read from three sources — an uploaded image, a file picked from `scorecard_images/` (sorted), or a pasted reply — with model (defaulting to the configured scorecard model) and timeout (defaulting to 120) inputs, and sees the model, response format, image size, elapsed seconds, any failure reason, the raw body in `st.code`, and for each player the label, the found fields, the verification table and the score-type counts. | 2, 3, 4, 5, 6, 7, 8, 9, 10, 22, 23, 24 | 2, 3 |
| Someone who is not an admin sees only the same error the API Data page shows and nothing else, the Lab never appears in the sidebar navigation, and the API Data page offers a link to it. | 1, 26, 27 | 3 |
| A traced image read never raises: it reports the same reasons as the current read (`empty image`, `unsupported file type`, the transport error text, `service error`, `unparseable response`, `no readable players`), keeps the raw body, and leaves it empty when no request was made. | 11, 12, 13, 14, 15, 16, 17 | 2 |
| A pasted reply traces with no network at all, accepting either a whole Ollama body or the model’s own `{"players": ...}` JSON, and records it as model `pasted` with 0.0 seconds. | 19, 20, 21 | 2 |
| `read_league_scorecard_players` keeps its signature and returns the same `LeagueScorecardPlayersResult` values as today (the request still asks for `"format": "json"`), `pages/3_🏆_League.py` is not edited, and the Lab page calls no `data.py` writer, writes no file and sets no League session-state key. | 5, 8, 18, 25, 28 | 1, 2, 3 |
| The existing tests still pass. | 28 | 1, 2, 3 |

## Phase 1: Extract the parse helper

<!-- phase: 1 -->
<!-- targets: league_scorecard.py, tests/test_scorecard_lab.py -->
<!-- frozen: tests/test_league_scorecard_players_read.py, tests/test_league_scorecard_read.py, tests/test_league_scorecard_wiring.py -->

**Goal:** `read_league_scorecard_players` returns exactly the same `LeagueScorecardPlayersResult` values as before, but obtains them through `_players_result_from_body`.

**Changes:**
- `league_scorecard.py`: add `def _players_result_from_body(body: str) -> LeagueScorecardPlayersResult:` immediately before `_read_league_scorecard_players`.
  - Move the existing parse block of `_read_league_scorecard_players` verbatim into it: from the existing `parsed = parse_ollama_response(body)` line through the existing final `return LeagueScorecardPlayersResult(...)` line. Do not rewrite keys, coercions, reasons or defaults.
  - Replace that moved block inside `_read_league_scorecard_players` with `return _players_result_from_body(body)`.
  - Keep every existing check in `_read_league_scorecard_players` before the helper call unchanged: empty image, unsupported mime, `_post_ollama_generate`, `ScorecardRequestError` reason, and `"service error"`.
  - Do not add imports, rename public names, or change any signature.
- `tests/test_scorecard_lab.py`: create the file with the imports `json`, `pytest`, `league_scorecard`, and `JPEG = b"\xff\xd8\xff" + b"\x00" * 32`.

**Definition of done:**
- [ ] `tests/test_scorecard_lab.py`, test `test_players_result_from_body_matches_read`: parametrize over three bodies — a players body, `"not json"`, and a body whose players list is empty. For each, monkeypatch `league_scorecard._post_ollama_generate` with `lambda payload, timeout_seconds: body`, call `league_scorecard.read_league_scorecard_players(JPEG, "image/jpeg")`, and assert `league_scorecard._players_result_from_body(body) == result`. No teardown is needed; `monkeypatch` restores the stub automatically.
- [ ] The three frozen existing test files still pass unchanged, proving the reader’s reasons, values and wiring are not altered.

**Verify:**
```bash
python -m pytest tests/test_scorecard_lab.py::test_players_result_from_body_matches_read tests/test_league_scorecard_players_read.py tests/test_league_scorecard_read.py tests/test_league_scorecard_wiring.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Trace API for reads and pasted replies

<!-- phase: 2 -->
<!-- targets: league_scorecard.py, tests/test_scorecard_lab.py -->
<!-- frozen: tests/test_league_scorecard_players_read.py, tests/test_league_scorecard_read.py, tests/test_league_scorecard_wiring.py -->

**Goal:** `trace_scorecard_read` returns a complete `ScorecardReadTrace` for every image outcome without raising, and `trace_scorecard_reply` traces both pasted body forms with no network and `0.0` seconds.

**Changes:**
- `league_scorecard.py`: ensure `import time` is present at the top; reuse the existing `json` import, adding `import json` only if it is absent.
- Add the frozen dataclass immediately after `LeagueScorecardPlayersResult`:
  ```python
  @dataclass(frozen=True)
  class ScorecardReadTrace:
      model: str
      response_format: str
      image_bytes: int
      elapsed_seconds: float
      raw_body: str
      result: LeagueScorecardPlayersResult
  ```
- Add exactly:
  ```python
  def trace_scorecard_read(
      image_bytes: bytes,
      mime_type: str | None,
      *,
      model: str | None = None,
      timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
  ) -> ScorecardReadTrace:
  ```
  Implementation:
  - `resolved_model = model or _scorecard_model()`.
  - If `image_bytes == b""`, return a trace with `model=resolved_model`, `response_format="json"`, `image_bytes=0`, `elapsed_seconds=0.0`, `raw_body=""`, and `result=LeagueScorecardPlayersResult(players=[], unavailable_reason="empty image")`.
  - If `normalize_mime_type(mime_type, image_bytes) is None`, return a trace with `model=resolved_model`, `response_format="json"`, `image_bytes=len(image_bytes)`, `elapsed_seconds=0.0`, `raw_body=""`, and `result=LeagueScorecardPlayersResult(players=[], unavailable_reason="unsupported file type")`.
  - Build `payload = build_scorecard_players_payload(image_bytes, model=resolved_model)`.
  - Record `started = time.perf_counter()`, then call `body = _post_ollama_generate(payload, timeout_seconds)` inside `try`.
  - On `except ScorecardRequestError as exc`, return a trace with `unavailable_reason=str(exc)`, `raw_body=""`, `elapsed_seconds=time.perf_counter() - started`, and the same `model`/`response_format`/`image_bytes`.
  - On `except Exception`, return a trace with `unavailable_reason="service error"`, `raw_body=""`, `elapsed_seconds=time.perf_counter() - started`, and the same `model`/`response_format`/`image_bytes`.
  - On success, return a trace with `raw_body=body`, `elapsed_seconds=time.perf_counter() - started`, `result=_players_result_from_body(body)`, `response_format="json"`, and `image_bytes=len(image_bytes)`.
- Add exactly:
  ```python
  def trace_scorecard_reply(text: str) -> ScorecardReadTrace:
  ```
  Implementation:
  - `parsed = extract_json_object(text)`.
  - If `parsed is not None and "response" not in parsed`, set `body = '{"response": ' + json.dumps(text) + '}'`; otherwise set `body = text`.
  - Return `ScorecardReadTrace(model="pasted", response_format="json", image_bytes=0, elapsed_seconds=0.0, raw_body=text, result=_players_result_from_body(body))`.
  - It must not call `_post_ollama_generate`.
- `tests/test_scorecard_lab.py`: add the trace tests below. Reuse a fixture `ollama_stub` that records `payloads` and `timeouts`, and returns `str(body)`, or raises `body` when it is a `BaseException`.

**Definition of done:**
- [ ] `tests/test_scorecard_lab.py`, test `test_trace_read_success_records_payload_and_trace`: monkeypatch `_scorecard_model` to `"configured:model"`, set the stub body to a valid players body, call `trace_scorecard_read(JPEG, "image/jpeg", timeout_seconds=7.5)`, and assert `trace.response_format == "json"`, `trace.image_bytes == len(JPEG)`, `trace.elapsed_seconds >= 0.0`, `trace.raw_body` equals the stubbed body, `trace.result.unavailable_reason is None`, and the stubbed payload has `"format" == "json"`, `"model" == "configured:model"`, `"prompt" == league_scorecard.SCORECARD_PLAYERS_PROMPT`, `"images" == [base64.b64encode(JPEG).decode("ascii")]`, `"stream" is False`, `"options" == {"temperature": 0}`, and the timeout argument `7.5`.
- [ ] `tests/test_scorecard_lab.py`, test `test_trace_read_uses_custom_model`: call with `model="custom:cloud"` and assert both `trace.model` and the payload’s `"model"` are `"custom:cloud"`.
- [ ] `tests/test_scorecard_lab.py`, test `test_trace_read_sniffs_png`: call with `mime_type=None` and bytes starting `b"\x89PNG\r\n\x1a\n"`, assert a request was made and the payload’s `"images"` holds the base64 of those exact bytes.
- [ ] `tests/test_scorecard_lab.py`, test `test_trace_read_empty_and_unsupported_make_no_request`: assert `b""` gives `players == []`, `unavailable_reason == "empty image"`, `raw_body == ""`, `image_bytes == 0`, no exception, and no payload; assert `b"not an image"` with `"text/plain"` gives `"unsupported file type"`, `raw_body == ""`, and no payload.
- [ ] `tests/test_scorecard_lab.py`, test `test_trace_read_reports_request_errors`: parametrize over `ScorecardRequestError("timeout")`, `ScorecardRequestError("http 500")` and `RuntimeError("boom")`; assert the call returns without raising, `players == []`, `unavailable_reason` is `"timeout"`, `"http 500"` or `"service error"` respectively, and `raw_body == ""`.
- [ ] `tests/test_scorecard_lab.py`, test `test_trace_read_keeps_raw_body_for_parse_failures`: for `"not json"` assert `"unparseable response"` and `raw_body == "not json"`; for an Ollama body with an empty players list assert `"no readable players"` and `raw_body` equals that body exactly.
- [ ] `tests/test_scorecard_lab.py`, test `test_trace_reply_accepts_ollama_body_and_wraps_players_json`: monkeypatch `_post_ollama_generate` to raise `AssertionError`; for a whole Ollama body assert `model == "pasted"`, `elapsed_seconds == 0.0`, `response_format == "json"`, `image_bytes == 0`, `raw_body` equals the original text, and `result == _players_result_from_body(text)`; for `{"players": [...]}` assert `result.players` equals `_players_result_from_body('{"response": ' + json.dumps(text) + '}').players`, `raw_body` is the original text, `model == "pasted"`, `elapsed_seconds == 0.0`, and no network call.
- [ ] `tests/test_scorecard_lab.py`, test `test_trace_reply_empty_is_unparseable`: assert `trace_scorecard_reply("")` gives `players == []`, `unavailable_reason == "unparseable response"`, `raw_body == ""`.
- [ ] The three frozen existing test files still pass unchanged.

**Verify:**
```bash
python -m pytest tests/test_scorecard_lab.py::test_trace_read_success_records_payload_and_trace tests/test_scorecard_lab.py::test_trace_read_uses_custom_model tests/test_scorecard_lab.py::test_trace_read_sniffs_png tests/test_scorecard_lab.py::test_trace_read_empty_and_unsupported_make_no_request tests/test_scorecard_lab.py::test_trace_read_reports_request_errors tests/test_scorecard_lab.py::test_trace_read_keeps_raw_body_for_parse_failures tests/test_scorecard_lab.py::test_trace_reply_accepts_ollama_body_and_wraps_players_json tests/test_scorecard_lab.py::test_trace_reply_empty_is_unparseable tests/test_league_scorecard_players_read.py tests/test_league_scorecard_read.py tests/test_league_scorecard_wiring.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Lab page, sidebar hiding and API Data link

<!-- phase: 3 -->
<!-- targets: pages/7_🧪_Scorecard_Lab.py, theme.py, pages/6_💾_API_Data.py, tests/test_scorecard_lab.py -->
<!-- frozen: league_scorecard.py, pages/3_🏆_League.py, tests/test_league_scorecard_players_read.py, tests/test_league_scorecard_read.py, tests/test_league_scorecard_wiring.py, tests/test_theme_button_styles.py -->

**Goal:** An admin sees the Lab page with three sources, defaults, a “Read scorecard” button and the rendered trace; non-admins see only the API Data error; the sidebar hides the Lab and the API Data page links to it.

**Changes:**
- `theme.py`: inside the existing `THEME_CSS` `<style>` block, add exactly:
  ```css
  [data-testid="stSidebarNav"] li:has(a[href*="Scorecard_Lab"]) { display: none; }
  ```
  Keep `inject_theme(st_module)` unchanged.
- `pages/6_💾_API_Data.py`: after the existing `is_admin_user()` gate and its `st.stop()`, add exactly:
  ```python
  st.page_link("pages/7_🧪_Scorecard_Lab.py", label="Scorecard Lab", icon="🧪")
  ```
- `pages/7_🧪_Scorecard_Lab.py`: create the page with these imports:
  ```python
  import pathlib
  import streamlit as st
  import league_scorecard
  from auth import is_admin_user
  from theme import inject_theme
  ```
  Then, in order:
  - `st.set_page_config(page_title="Scorecard Lab", page_icon="🧪", layout="wide")`
  - `inject_theme(st)`
  - the gate:
    ```python
    if not is_admin_user():
        st.error("Unauthorized: You need admin privileges to access this page.")
        st.stop()
    ```
  - a private helper `_scorecard_image_names() -> list[str]` that returns `[]` when `pathlib.Path(league_scorecard.SCORECARD_IMAGES_DIR).is_dir()` is false, otherwise returns `sorted(path.name for path in folder.iterdir() if path.is_file())`.
  - `source = st.radio("Source", ("Upload an image", "Pick from scorecard_images", "Paste reply JSON"))`
  - `model = st.text_input("Model", value=league_scorecard._scorecard_model())`
  - `timeout_seconds = st.number_input("Timeout (seconds)", min_value=1.0, value=float(league_scorecard.DEFAULT_TIMEOUT_SECONDS), step=1.0)`
  - initialise `image_bytes = b""`, `mime_type = None`, `reply_text = ""`.
  - If `source == "Upload an image"`: render `uploaded = st.file_uploader("Scorecard image")`; when not `None`, set `image_bytes = uploaded.getvalue()` and `mime_type = uploaded.type`.
  - If `source == "Pick from scorecard_images"`: compute `names = _scorecard_image_names()`. When `names` is non-empty, render `selected = st.selectbox("Scorecard file", names)` and set `image_bytes = (pathlib.Path(league_scorecard.SCORECARD_IMAGES_DIR) / selected).read_bytes()`, `mime_type = None`. When `names` is empty, render no selectbox (zero options) and leave `image_bytes = b""`.
  - If `source == "Paste reply JSON"`: render `reply_text = st.text_area("Reply JSON")`.
  - Render `if st.button("Read scorecard"):` and only inside that block compute and render the trace. This is the only place a trace is produced, so nothing survives a rerun and no `st.session_state` is used.
  - Inside the button block: if `source == "Paste reply JSON"`, call `trace = league_scorecard.trace_scorecard_reply(reply_text)`; otherwise call `trace = league_scorecard.trace_scorecard_read(image_bytes, mime_type, model=model, timeout_seconds=float(timeout_seconds))`.
  - Render exactly these markdown lines:
    ```python
    st.markdown(f"**Model:** {trace.model}")
    st.markdown(f"**Response format:** {trace.response_format}")
    st.markdown(f"**Image size:** {trace.image_bytes} bytes")
    st.markdown(f"**Elapsed:** {trace.elapsed_seconds:.3f} seconds")
    ```
  - If `trace.result.unavailable_reason is not None`, render `st.markdown(f"**Failure reason:** {trace.result.unavailable_reason}")`.
  - Render the raw body with `st.code(trace.raw_body, language="json")`.
  - For each `player in trace.result.players`: `st.subheader(player.label)`; render found fields with `st.table([{"Field": key, "Value": value} for key, value in player.found_fields.items()])`; render `st.table(league_scorecard.scorecard_verification_table(trace.result.pars, player.hole_scores))`; compute `counts = league_scorecard.scorecard_score_type_counts(trace.result.pars, player.hole_scores)` and, only when `counts is not None`, render `st.table([{"Score type": key, "Count": value} for key, value in counts.items()])`.
  - The page must contain no `save_scores`, `github_upload_image`, other `data.py` writer, no `st.session_state`, no `download_button`, and no `open(` for writing. File reads use `pathlib.Path(...).read_bytes()`.
- `tests/test_scorecard_lab.py`: add the page/source tests below. Use `AppTest.from_file("pages/7_🧪_Scorecard_Lab.py", default_timeout=5)` with `at.secrets["ADMIN_TOKEN"] = "secret"` and `at.query_params["admin"] = "secret"` for admin runs.

**Definition of done:**
- [ ] `tests/test_scorecard_lab.py`, test `test_non_admin_lab_shows_only_the_api_data_error`: run the page with no admin query param; assert `[e.value for e in at.error] == ["Unauthorized: You need admin privileges to access this page."]` and `len(at.radio) == len(at.text_input) == len(at.number_input) == len(at.file_uploader) == len(at.selectbox) == len(at.button) == len(at.code) == len(at.table) == 0`.
- [ ] `tests/test_scorecard_lab.py`, test `test_admin_lab_defaults_and_source_choices`: monkeypatch `_scorecard_model` to `"configured:model"`; assert `list(at.radio[0].options) == ["Upload an image", "Pick from scorecard_images", "Paste reply JSON"]`, `at.text_input[0].label == "Model"`, `at.text_input[0].value == "configured:model"`, `at.number_input[0].label == "Timeout (seconds)"`, `at.number_input[0].value == 120.0`, `at.button[0].label == "Read scorecard"`, and no trace is rendered before the button is pressed.
- [ ] `tests/test_scorecard_lab.py`, test `test_picker_lists_files_sorted`: write `b.jpg` and `a.jpg` into a `tmp_path`, monkeypatch `league_scorecard.SCORECARD_IMAGES_DIR` to `str(tmp_path)`, select `"Pick from scorecard_images"`, and assert `list(at.selectbox[0].options) == ["a.jpg", "b.jpg"]`.
- [ ] `tests/test_scorecard_lab.py`, test `test_picker_missing_directory_renders_without_picker`: monkeypatch `SCORECARD_IMAGES_DIR` to a missing `tmp_path` path, select `"Pick from scorecard_images"`, assert no exception and `len(at.selectbox) == 0`; pressing the button later traces an empty image.
- [ ] `tests/test_scorecard_lab.py`, test `test_admin_paste_run_renders_players_without_network`: monkeypatch `_post_ollama_generate` to raise `AssertionError`, `scorecard_verification_table` to return `{"Par": [4], "Score": [5]}`, and `scorecard_score_type_counts` to return `{"Birdies": 1}`. Select `"Paste reply JSON"`, set `at.text_area[0]` to `json.dumps({"players": [{"label": "Neo", "fields": {"net": 2}}]})`, click the button, and assert markdown contains `**Model:** pasted`, `**Response format:** json`, `**Image size:** 0 bytes`, `**Elapsed:** 0.000 seconds`, no `**Failure reason:**`, `at.code[0].value` equals the pasted text verbatim, `at.subheader[0].value == "Neo"`, `at.table[0].value.to_dict("list") == {"Field": ["net"], "Value": [2]}`, `at.table[1].value.to_dict("list") == {"Par": [4], "Score": [5]}`, and `at.table[2].value.to_dict("list") == {"Score type": ["Birdies"], "Count": [1]}`.
- [ ] `tests/test_scorecard_lab.py`, test `test_admin_paste_run_handles_none_score_counts`: monkeypatch `scorecard_verification_table` to the same sentinel and `scorecard_score_type_counts` to return `None`; run the paste flow; assert no exception and exactly two tables (found fields and verification table), with no score-count table.
- [ ] `tests/test_scorecard_lab.py`, test `test_admin_picker_file_read_uses_file_bytes`: write a JPEG `one.jpg` into `tmp_path`, monkeypatch `SCORECARD_IMAGES_DIR`, stub `_post_ollama_generate` to record the payload and return a valid players body, select `"Pick from scorecard_images"`, select `"one.jpg"`, click the button, and assert the payload’s `"images"` is `[base64.b64encode(image).decode("ascii")]` and markdown contains `**Image size:** {len(image)} bytes`.
- [ ] `tests/test_scorecard_lab.py`, test `test_admin_page_shows_failure_reason`: same picker setup but stub `_post_ollama_generate` to raise `league_scorecard.ScorecardRequestError("timeout")`; click the button and assert markdown contains `**Failure reason:** timeout` and `at.code[0].value == ""`.
- [ ] `tests/test_scorecard_lab.py`, test `test_admin_page_before_button_renders_no_trace`: run as admin and assert no markdown contains `**Model:**`, `len(at.code) == 0`, and `len(at.table) == 0`.
- [ ] `tests/test_scorecard_lab.py`, test `test_lab_source_has_no_writers_or_session_state`: read `pages/7_🧪_Scorecard_Lab.py` as text and assert none of `save_scores`, `github_upload_image`, `st.session_state`, `download_button`, or `open(` occur.
- [ ] `tests/test_scorecard_lab.py`, test `test_league_page_source_has_no_lab_references`: read `pages/3_🏆_League.py` as text and assert neither `Scorecard_Lab` nor `trace_scorecard_read` occurs.
- [ ] `tests/test_scorecard_lab.py`, test `test_theme_css_hides_lab_sidebar_link`: assert the exact CSS rule is in `theme.THEME_CSS` and appears before `</style>`.
- [ ] `tests/test_scorecard_lab.py`, test `test_api_data_page_links_to_lab_after_the_gate`: read `pages/6_💾_API_Data.py` as text, find `is_admin_user()` and the exact `st.page_link("pages/7_🧪_Scorecard_Lab.py", label="Scorecard Lab", icon="🧪")`, and assert the link index is greater than the gate index.
- [ ] `tests/test_theme_button_styles.py` still passes unchanged.

**Verify:**
```bash
python -m pytest tests/test_scorecard_lab.py::test_non_admin_lab_shows_only_the_api_data_error tests/test_scorecard_lab.py::test_admin_lab_defaults_and_source_choices tests/test_scorecard_lab.py::test_picker_lists_files_sorted tests/test_scorecard_lab.py::test_picker_missing_directory_renders_without_picker tests/test_scorecard_lab.py::test_admin_paste_run_renders_players_without_network tests/test_scorecard_lab.py::test_admin_paste_run_handles_none_score_counts tests/test_scorecard_lab.py::test_admin_picker_file_read_uses_file_bytes tests/test_scorecard_lab.py::test_admin_page_shows_failure_reason tests/test_scorecard_lab.py::test_admin_page_before_button_renders_no_trace tests/test_scorecard_lab.py::test_lab_source_has_no_writers_or_session_state tests/test_scorecard_lab.py::test_league_page_source_has_no_lab_references tests/test_scorecard_lab.py::test_theme_css_hides_lab_sidebar_link tests/test_scorecard_lab.py::test_api_data_page_links_to_lab_after_the_gate tests/test_theme_button_styles.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Moving the reader’s parse block could change reasons or parsed values. Phase 1’s equality test plus the three frozen reader test files catch that.
- `trace_scorecard_read` could let an exception escape or lose the raw body. Phase 2’s error and parse-failure tests catch both.
- Pasted replies could be wrapped incorrectly or accidentally call the network. Phase 2’s two-form reply test and empty-reply test catch that.
- The Lab page could accidentally import a `data.py` writer, write a file or use `st.session_state`. Phase 3’s source-text test catches all three.
- Streamlit `AppTest` widget properties or labels could differ from the plan. Phase 3’s defaults, picker, paste and non-admin tests fail loudly and identify the mismatch.
- The sidebar CSS rule could be outside the `<style>` block or miss the exact selector. Phase 3’s `theme.THEME_CSS` test catches that.
- The API Data link could be placed before the admin gate. Phase 3’s source-order test catches that.
- Editing `pages/3_🏆_League.py` could break its existing tests. It is frozen in phases 1–3, and the existing League wiring tests run in phases 1 and 2.

## Open questions
- Missing `SCORECARD_IMAGES_DIR`: the plan renders no selectbox (zero options) and leaves `image_bytes = b""`, so pressing “Read scorecard” traces `empty image`. This follows the spec’s assumption that it “lists nothing” and avoids guessing whether Streamlit 1.67 accepts an empty `selectbox` option list.
- Widget labels: the plan fixes the radio label `"Source"`, options `"Upload an image"`, `"Pick from scorecard_images"`, `"Paste reply JSON"`, inputs `"Model"` and `"Timeout (seconds)"`, uploader `"Scorecard image"`, picker `"Scorecard file"`, paste box `"Reply JSON"`, and button `"Read scorecard"`. Tests address widgets by those exact labels.
- Request-failure elapsed time: the plan records the measured `time.perf_counter()` delta even when `_post_ollama_generate` raises, because a request was attempted. The spec only pins success elapsed as a float `>= 0.0`.
- Unsupported image size: the plan records `image_bytes=len(image_bytes)` for unsupported non-empty bytes. The spec pins `0` only for an empty image and the exact length for a completed trace.
- Pasted reply detection: the plan uses `extract_json_object(text)`; a valid JSON object without a `"response"` key is treated as the model’s own JSON and wrapped as `{"response": json.dumps(text)}`; a whole Ollama body is passed through unchanged. Invalid or empty text is passed to `_players_result_from_body` unchanged.
- No further unresolved items beyond the assumptions already recorded in the spec.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/019-scorecard-lab-piece-1-lab-page/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/019-scorecard-lab-piece-1-lab-page`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.


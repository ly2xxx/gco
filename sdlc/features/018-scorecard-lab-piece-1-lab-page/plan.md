<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/scorecard-lab.md#rules-for-every-piece,docs/scorecard-lab.md#facts-the-plan-must-not-guess,docs/scorecard-lab.md#piece-1@a40340b -->
## Approach
Refactor the existing multi-player reader’s parse half into a shared helper, add `ScorecardReadTrace` plus image and pasted-reply trace functions in `league_scorecard.py`, then add the admin-only Streamlit Lab page and its hidden/API Data wiring. Prove every trace reason and both paste forms with pytest, and prove the page, CSS rule, link, and no-writer constraints with `AppTest` and source tests.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `league_scorecard.py` exposes image and pasted-reply traces that return a `ScorecardReadTrace` with model, response format, image byte count, elapsed seconds, raw body and player result; image traces reuse the reader’s checks, payload and failure reasons, never raise, and keep `""` when no request was made. | 1–16, 32 | 1 |
| Pasted replies are traced in both forms—a whole Ollama body or the model’s own JSON (`{"players": ...}`)—with model `"pasted"` and 0.0 seconds, without network access. | 17–20 | 1 |
| The admin-only Scorecard Lab page offers an uploaded image, a sorted file from `SCORECARD_IMAGES_DIR`, and pasted JSON; takes model (default `_scorecard_model()`) and timeout (default 120) inputs; a `Read scorecard` button runs the trace; and it shows model, format, image size, elapsed seconds, reason if any, the raw body in a code block, then each player’s label, fields, verification table and score-type counts. | 22–28 | 2 |
| The Lab is reachable from an API Data page link, its sidebar link is hidden by the theme CSS, non-admins see only the same error as the API Data page, the League page still receives the same `LeagueScorecardPlayersResult` / `ScorecardPlayerEntry` values from unchanged public signatures, and the Lab performs no saves, uploads, file writes or League-page session-state changes. | 21, 29–32 | 2, 3 |
| The new `tests/test_scorecard_lab.py` checks trace success, each failure reason, raw-body retention, both paste forms, the non-admin error, an admin paste run showing players, and the source checks for no `save_scores` / `github_upload_image`, the CSS rule and the link; the page tests use `AppTest` or page source, with no network, secrets or file writes. | 21–31, 33 | 1, 2, 3 |
| The existing tests still pass. | 33 | 1, 2, 3 |

## Phase 1: Trace the scorecard reader

<!-- phase: 1 -->
<!-- targets: league_scorecard.py, tests/test_scorecard_lab.py -->
<!-- frozen: tests/test_league_scorecard_players_read.py, tests/test_league_scorecard_read.py, tests/test_league_scorecard_wiring.py -->

**Goal:** `trace_scorecard_read` and `trace_scorecard_reply` return complete `ScorecardReadTrace` values for every reader reason, and the existing public reader still returns the same result.

**Changes:**
- `league_scorecard.py`: add `import time` to the stdlib imports if it is not already present. Use `time.perf_counter()` for elapsed seconds.
- `league_scorecard.py`: add this frozen dataclass immediately after `LeagueScorecardPlayersResult`:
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
- `league_scorecard.py`: add `_players_result_from_body(body: str) -> LeagueScorecardPlayersResult`. Move the existing parse half of `_read_league_scorecard_players` into it verbatim, starting at `parse_ollama_response(body)` and ending at the returned `LeagueScorecardPlayersResult`. Preserve the existing reasons `"unparseable response"` and `"no readable players"`, all logging and helper calls such as `_explain_unparseable`, `_describe_parsed_shape`, and `scorecard_player_entries`, and the existing `pars` construction. `_read_league_scorecard_players` keeps its current signature and, after it obtains `body`, returns `_players_result_from_body(body)`.
- `league_scorecard.py`: add `trace_scorecard_read` with this exact signature:
  ```python
  def trace_scorecard_read(
      image_bytes: bytes,
      mime_type: str | None,
      *,
      model: str | None = None,
      timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
  ) -> ScorecardReadTrace:
  ```
  Resolve `resolved_model = model or _scorecard_model()`. For empty `image_bytes`, return `ScorecardReadTrace(model=resolved_model, response_format="json", image_bytes=0, elapsed_seconds=0.0, raw_body="", result=LeagueScorecardPlayersResult(players=[], unavailable_reason="empty image"))`. If `normalize_mime_type(mime_type, image_bytes) is None`, return the same shape with `image_bytes=len(image_bytes)`, `raw_body=""`, `elapsed_seconds=0.0`, and `unavailable_reason="unsupported file type"`. Otherwise start `time.perf_counter()`, set `raw_body=""`, call `_post_ollama_generate(build_scorecard_players_payload(image_bytes, model=resolved_model), timeout_seconds)`, assign the returned body to `raw_body`, and pass it to `_players_result_from_body`. Catch `ScorecardRequestError` and use `LeagueScorecardPlayersResult(players=[], unavailable_reason=str(exc))`; catch any other `Exception` and use `LeagueScorecardPlayersResult(players=[], unavailable_reason="service error")`. Always return a trace with `response_format="json"`, `image_bytes=len(image_bytes)`, measured `elapsed_seconds`, the raw body that was received or `""`, and the result.
- `league_scorecard.py`: add `trace_scorecard_reply(text: str) -> ScorecardReadTrace`. If `parse_ollama_response(text)` returns `None`, wrap the text as `json.dumps({"response": text})`; otherwise pass the whole Ollama body through. Call `_players_result_from_body` on the selected body. Never call `_post_ollama_generate`. Return `ScorecardReadTrace(model="pasted", response_format="json", image_bytes=0, elapsed_seconds=0.0, raw_body=text, result=result)`. If `_players_result_from_body` unexpectedly raises, return `LeagueScorecardPlayersResult(players=[], unavailable_reason="service error")` with the same trace fields.
- No public signature, field name, `build_scorecard_payload`, single-player reader, or `ai_summary.py` change.

**Definition of done:**
- [ ] `tests/test_scorecard_lab.py`, `test_trace_image_success_reports_every_field`: stub `league_scorecard._post_ollama_generate` with a function returning `_players_body([{"label": "Neo", "fields": {"net": 2}}])`; call `trace_scorecard_read(JPEG, "image/jpeg", model="test-model")`; assert `result.unavailable_reason is None`, `[p.label for p in result.players] == ["Neo"]`, `raw_body` equals the stub body, `model == "test-model"`, `response_format == "json"`, `image_bytes == len(JPEG)`, and `isinstance(elapsed_seconds, float) and elapsed_seconds >= 0.0`.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_image_uses_payload_model_and_timeout`: stub records `(payload, timeout_seconds)`; call `trace_scorecard_read(JPEG, "image/jpeg", model="m", timeout_seconds=5.0)`; assert the recorded payload equals `league_scorecard.build_scorecard_players_payload(JPEG, model="m")` and the recorded timeout is `5.0`.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_image_short_circuits_without_request`: parametrize empty bytes and unsupported bytes; stub raises `AssertionError` if called; assert the reasons `"empty image"` and `"unsupported file type"`, `raw_body == ""`, and `image_bytes` is `0` or `len(input_bytes)` as appropriate.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_image_request_failures_are_reported`: parametrize `ScorecardRequestError("http 500")`, `ScorecardRequestError("timeout")`, and `ScorecardRequestError("network error")`; assert each reason is reported, `players == []`, `raw_body == ""`, and no exception escapes.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_image_unexpected_error_is_service_error`: stub raises `RuntimeError("boom")`; assert `unavailable_reason == "service error"` and no exception escapes.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_image_keeps_raw_body_for_unparseable`: stub returns `"not json"`; assert `unavailable_reason == "unparseable response"` and `raw_body == "not json"`.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_image_no_readable_players`: stub returns `_players_body([])`; assert `unavailable_reason == "no readable players"`.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_reply_accepts_whole_body_and_players_json`: parametrize the whole Ollama body and `json.dumps({"players": [{"label": "Neo", "fields": {"net": 2}}]})`; monkeypatch `_post_ollama_generate` to raise `AssertionError` if called; assert `model == "pasted"`, `elapsed_seconds == 0.0`, `response_format == "json"`, `image_bytes == 0`, `raw_body == text`, and the parsed player label is `"Neo"`.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_reply_invalid_is_unparseable`: pass `"not json"`; assert `unavailable_reason == "unparseable response"` and `raw_body == "not json"`.
- [ ] `tests/test_scorecard_lab.py`, `test_public_reader_signature_and_dataclass_fields_unchanged`: use `inspect.signature` to assert parameter names `["image_bytes", "mime_type", "timeout_seconds"]`, `timeout_seconds` is keyword-only with default `120.0`, and `dataclasses.fields` names for `LeagueScorecardPlayersResult` and `ScorecardPlayerEntry` remain `["players", "unavailable_reason", "pars"]` and `["index", "label", "found_fields", "hole_scores"]`.
- [ ] The stub fixture uses function-scoped `monkeypatch.setattr(league_scorecard, "_post_ollama_generate", fake)`; pytest restores the original automatically. Tests start no threads, servers, or files, and make no network calls.

**Verify:**
```bash
python -m pytest tests/test_scorecard_lab.py tests/test_league_scorecard_players_read.py tests/test_league_scorecard_read.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Add the Lab page

<!-- phase: 2 -->
<!-- targets: pages/7_🧪_Scorecard_Lab.py, tests/test_scorecard_lab.py -->
<!-- frozen: league_scorecard.py, theme.py, pages/6_💾_API_Data.py, tests/test_league_scorecard_players_read.py, tests/test_league_scorecard_read.py, tests/test_league_scorecard_wiring.py -->

**Goal:** An admin can open the Scorecard Lab, choose upload, stored image, or pasted JSON, run a trace, and see the trace summary, raw body, player fields, verification table, and score-type counts.

**Changes:**
- Create `pages/7_🧪_Scorecard_Lab.py` with imports `from pathlib import Path`, `import streamlit as st`, `from auth import is_admin_user`, `import league_scorecard as ls`, and `from theme import inject_theme`.
- Start the page with:
  ```python
  st.set_page_config(page_title="Scorecard Lab", page_icon="🧪", layout="wide")
  inject_theme(st)

  if not is_admin_user():
      st.error("Unauthorized: You need admin privileges to access this page.")
      st.stop()
  ```
  The gate must be before the title, widgets, and button, so non-admins see only that error.
- Add:
  ```python
  st.title("🧪 Scorecard Lab")
  source = st.radio(
      "Source",
      ("upload an image", "pick a file in SCORECARD_IMAGES_DIR", "paste reply JSON"),
      index=0,
  )
  model = st.text_input("Model", value=ls._scorecard_model())
  timeout = st.number_input("Timeout (seconds)", min_value=0.0, value=120.0, step=1.0)
  ```
  Use the source strings exactly as above; `"upload an image"` is selected first.
- Source handling:
  - For `"upload an image"`, render `st.file_uploader("Upload scorecard image", type=["jpg", "jpeg", "png", "webp"])`; when a file is present set `image_bytes = uploaded.getvalue()` and `mime_type = uploaded.type`, otherwise `image_bytes = b""` and `mime_type = None`.
  - For `"pick a file in SCORECARD_IMAGES_DIR"`, compute `stored_files = sorted(p.name for p in Path(ls.SCORECARD_IMAGES_DIR).glob("*") if p.is_file())`. If non-empty, render `st.selectbox("Stored scorecard", stored_files)` and read the selected file with `(Path(ls.SCORECARD_IMAGES_DIR) / choice).read_bytes()`, with `mime_type = None` so `normalize_mime_type` sniffs it. If empty, render `st.selectbox("Stored scorecard", ["unavailable"], disabled=True)` and do not error.
  - For `"paste reply JSON"`, render `pasted_text = st.text_area("Pasted reply JSON", height=200)`.
- Add `if st.button("Read scorecard"):`. If the source is paste, call `ls.trace_scorecard_reply(pasted_text)`; otherwise call `ls.trace_scorecard_read(image_bytes, mime_type, model=model, timeout_seconds=timeout)`.
- After a trace, display exactly:
  ```python
  st.write(f"Model: {trace.model}")
  st.write(f"Format: {trace.response_format}")
  st.write(f"Image bytes: {trace.image_bytes}")
  st.write(f"Elapsed seconds: {trace.elapsed_seconds}")
  if trace.result.unavailable_reason:
      st.warning(trace.result.unavailable_reason)
  st.code(trace.raw_body, language="json")
  for player in trace.result.players:
      st.markdown(f"### {player.label}")
      st.write(player.found_fields)
      st.table(ls.scorecard_verification_table(trace.result.pars, player.hole_scores))
      counts = ls.scorecard_score_type_counts(trace.result.pars, player.hole_scores)
      if counts is not None:
          st.write("Score types")
          st.write(counts)
  ```
- The page must not import `data.py`, call `save_scores` or `github_upload_image`, assign any `st.session_state` key, write files, or change League-page state. It reads a stored image only when the admin selects that source and only under `SCORECARD_IMAGES_DIR`.

**Definition of done:**
- [ ] `tests/test_scorecard_lab.py`, `test_non_admin_sees_the_api_data_error_only`: `AppTest.from_file("pages/7_🧪_Scorecard_Lab.py")`, `at.run()` with no admin secrets; assert `at.error[0].value == "Unauthorized: You need admin privileges to access this page."` and no button has label `"Read scorecard"`.
- [ ] `tests/test_scorecard_lab.py`, `test_admin_lab_offers_sources_model_and_timeout_defaults`: set `at.secrets["ADMIN_TOKEN"] = "test-token"`, `at.query_params["admin"] = "test-token"`, monkeypatch `OLLAMA_SCORECARD_MODEL="lab-test-model"`, run; assert `at.radio[0].options == ["upload an image", "pick a file in SCORECARD_IMAGES_DIR", "paste reply JSON"]`, `at.radio[0].value == "upload an image"`, `at.text_input[0].value == "lab-test-model"`, and `at.number_input[0].value == 120.0`.
- [ ] `tests/test_scorecard_lab.py`, `test_stored_source_lists_sorted_scorecard_images`: admin `AppTest`; set the radio to `"pick a file in SCORECARD_IMAGES_DIR"` and rerun; assert `at.selectbox[0].options == sorted(p.name for p in Path("scorecard_images").iterdir() if p.is_file())`.
- [ ] `tests/test_scorecard_lab.py`, `test_empty_stored_image_directory_is_unavailable`: monkeypatch `league_scorecard.SCORECARD_IMAGES_DIR = "missing-scorecard-images-dir"` (do not create it); admin `AppTest`; set the radio to stored and rerun; assert `at.selectbox[0].options == ["unavailable"]` and `at.exception == []`.
- [ ] `tests/test_scorecard_lab.py`, `test_admin_paste_run_shows_trace_players_and_table`: admin `AppTest`; set the radio to `"paste reply JSON"`, input a valid `{"players": [{"label": "Neo", "fields": {"net": 2}, "hole_scores": {"1": 5}}], "pars": {"1": 4}}` body, click `Read scorecard`, and rerun; assert markdown contains `"Model: pasted"`, `"Format: json"`, `"Image bytes: 0"`, `"Elapsed seconds: 0.0"`, the player label `"Neo"`, and the field `"net"`; assert `at.code[0].value == pasted_text`; assert at least one `at.table` exists whose value contains `"Par"` and `"Score"`; assert a markdown value contains `"Score types"`.
- [ ] `tests/test_scorecard_lab.py`, `test_invalid_paste_chows_unparseable_reason` (use the corrected name `test_invalid_paste_shows_unparseable_reason`): admin `AppTest`; set paste source, input `"not json"`, click `Read scorecard`; assert `at.warning[0].value == "unparseable response"`.
- [ ] `tests/test_scorecard_lab.py`, `test_lab_source_has_no_writers_or_session_state`: read `pages/7_🧪_Scorecard_Lab.py` as UTF-8 text; assert `"save_scores" not in source`, `"github_upload_image" not in source`, and `"st.session_state" not in source`.
- [ ] `AppTest` fixtures set secrets and query params before `at.run()`; no server, thread, file write, network call, or manual cleanup is required. Tests that read `scorecard_images` only read existing files.

**Verify:**
```bash
python -m pytest tests/test_scorecard_lab.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Wire the hidden entry points

<!-- phase: 3 -->
<!-- targets: theme.py, pages/6_💾_API_Data.py, tests/test_scorecard_lab.py -->
<!-- frozen: league_scorecard.py, pages/7_🧪_Scorecard_Lab.py, tests/test_league_scorecard_players_read.py, tests/test_league_scorecard_read.py, tests/test_league_scorecard_wiring.py -->

**Goal:** The Lab link is reachable from API Data, hidden in the sidebar by `THEME_CSS`, and both facts are pinned by source tests.

**Changes:**
- `theme.py`: append this exact rule to the end of the `THEME_CSS` string value, before its closing `</style>`:
  ```css
  [data-testid="stSidebarNav"] li:has(a[href*="Scorecard_Lab"]) { display: none; }
  ```
  Keep all existing CSS and the `inject_theme(st_module)` behaviour unchanged.
- `pages/6_💾_API_Data.py`: after the existing admin gate (`st.error(...)` and `st.stop()`), add exactly:
  ```python
  st.page_link("pages/7_🧪_Scorecard_Lab.py", label="Scorecard Lab", icon="🧪")
  ```
  Do not move or alter the existing API Data gate, imports, or page behaviour.
- `tests/test_scorecard_lab.py`: add imports needed for `theme`, `pathlib.Path`, and source reading only; no new third-party dependency.

**Definition of done:**
- [ ] `tests/test_scorecard_lab.py`, `test_theme_css_hides_scorecard_lab_sidebar_link`: `from theme import THEME_CSS`; assert the exact substring `[data-testid="stSidebarNav"] li:has(a[href*="Scorecard_Lab"]) { display: none; }` is present.
- [ ] `tests/test_scorecard_lab.py`, `test_api_data_page_links_to_scorecard_lab_after_admin_gate`: read `pages/6_💾_API_Data.py` with UTF-8; assert it contains exactly `st.page_link("pages/7_🧪_Scorecard_Lab.py", label="Scorecard Lab", icon="🧪")`; assert the index of `"Unauthorized: You need admin privileges to access this page."` is less than the index of that `st.page_link` call.
- [ ] No server, thread, file write, network call, secret, or teardown fixture is needed; source tests read repository files only.

**Verify:**
```bash
python -m pytest tests/test_scorecard_lab.py tests/test_theme_button_styles.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Moving the reader’s parse half into `_players_result_from_body` could change a reason string or parsed `pars`; Phase 1’s new trace tests plus the frozen `tests/test_league_scorecard_players_read.py` and `tests/test_league_scorecard_read.py` catch it.
- `trace_scorecard_read` could lose raw bodies on unexpected parse failures; Phase 1’s unparseable-body test and the broad exception path catch it.
- `trace_scorecard_reply` could fail to recognise the model’s own `{"players": ...}` shape; Phase 1’s parametrized paste test catches it.
- `AppTest` widget labels, option order, or default values could differ from the spec; Phase 2’s page tests catch it.
- The Lab page could accidentally write session state or import a writer; Phase 2’s source test catches it.
- The empty stored-image directory could raise instead of showing `unavailable`; Phase 2’s empty-directory test catches it.
- The CSS rule could be appended incorrectly or the API Data link could be placed before the gate; Phase 3’s source tests catch it.
- `:has()` is not supported by very old browsers, so the sidebar may remain visible there even though the CSS rule is present; Phase 3 verifies the source rule, not browser rendering.

## Open questions
- `trace_scorecard_reply` values not fixed by the approved piece: assumption is `response_format == "json"`, `image_bytes == 0`, and `raw_body` is the supplied `text`.
- Image traces that stop before a request: assumption is `model == model or _scorecard_model()`, `elapsed_seconds == 0.0`, and `raw_body == ""`.
- Empty `SCORECARD_IMAGES_DIR`: assumption is a disabled `st.selectbox("Stored scorecard", ["unavailable"])` rather than an error.
- `scorecard_score_type_counts(...) is None`: assumption is the page omits the score-type-counts block for that player.
- Pasted text matching neither accepted form: assumption is the existing reader reason `"unparseable response"`.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/018-scorecard-lab-piece-1-lab-page/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/018-scorecard-lab-piece-1-lab-page`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.


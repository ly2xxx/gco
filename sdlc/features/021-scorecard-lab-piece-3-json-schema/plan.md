<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/scorecard-lab.md#rules-for-every-piece,docs/scorecard-lab.md#facts-the-plan-must-not-guess,docs/scorecard-lab.md#done,docs/scorecard-lab.md#piece-3@084f790 -->
## Approach
The smallest change is to add a pure `scorecard_players_schema()` builder and a `_scorecard_format()` setting resolver in `league_scorecard.py`, thread an explicit `response_format` through the existing multi-player read and trace paths while leaving single-player and pasted replies on `"json"`, then extract the Lab’s existing trace rendering into one local `_render_trace()` and add a format radio plus an image-only `Compare both` branch that calls the same trace twice on the already-resolved image.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `scorecard_players_schema()` returns an object with `pars` (`"1"`..`"18"` integer), `players` (array of objects: required `label` string, `fields` object with the ten `LEAGUE_SCORECARD_FIELD_KEYS` keys — `date`, `venue` string and the rest integer — and `hole_scores` like `pars`), and `required: ["players"]`; every reply valid under it validates as `ScorecardPlayersReply`. | 1, 2, 3, 4, 5 | Phase 1 |
| `build_scorecard_players_payload(..., response_format=...)` sends `"format": "json"` for `"json"` and `scorecard_players_schema()` for `"schema"`. | 6, 7, 8 | Phase 1 |
| `_scorecard_format()` lowercases `OLLAMA_SCORECARD_FORMAT`, returns `"json"` or `"schema"`, and treats unset or any other value as `"schema"`; `read_league_scorecard_players` and `trace_scorecard_read` use it, `trace_scorecard_read` accepts `response_format: str | None = None` (None means the setting), and `trace_scorecard_reply` still records `"json"`. | 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19 | Phase 1 |
| The Lab has a format radio (`schema`, `json`, default the setting) and a "Compare both" button that runs both traces on the same image and shows them side by side; the page's trace rendering is one local function used by both paths. | 20, 21, 22, 23, 24 | Phase 2 |
| The flake8 E302/E303 warnings around `trace_scorecard_read` are gone; `test_request_uses_the_players_prompt` expects the schema by default and has a `json` case, and `tests/test_scorecard_schema_format.py` covers setting values, payload per format, schema holes `"1"`..`"18"`, and Compare both issuing two requests under AppTest. | 25, 26, 27 | Phase 1 (25, 26, and schema/payload/setting parts of 27); Phase 2 (Compare both part of 27) |
| The existing tests still pass. | 28 | Phase 2 (whole-suite final verification); Phase 1 and Phase 2 Verify blocks keep their slices green |

## Phase 1: Core schema and format selection
<!-- phase: 1 -->
<!-- targets: league_scorecard.py, tests/test_league_scorecard_players_read.py, tests/test_scorecard_schema_format.py -->
<!-- frozen: tests/test_league_scorecard_read.py, tests/test_scorecard_reply_models.py, tests/test_scorecard_lab.py, tests/test_theme_button_styles.py -->

**Goal:** `league_scorecard` exposes the schema builder and setting resolver, and the multi-player payload/read/trace honour an explicit format while single-player and pasted replies remain `"json"`.

**Changes:**
- `league_scorecard.py`: add `def scorecard_players_schema() -> dict:` returning exactly:
  ```python
  def scorecard_players_schema() -> dict:
      hole_schema = {
          "type": "object",
          "properties": {str(hole): {"type": "integer"} for hole in range(1, 19)},
      }
      field_schema = {
          "type": "object",
          "properties": {
              key: {"type": "string" if key in ("date", "venue") else "integer"}
              for key in LEAGUE_SCORECARD_FIELD_KEYS
          },
      }
      return {
          "type": "object",
          "properties": {
              "pars": hole_schema,
              "players": {
                  "type": "array",
                  "items": {
                      "type": "object",
                      "properties": {
                          "label": {"type": "string"},
                          "fields": field_schema,
                          "hole_scores": hole_schema,
                      },
                      "required": ["label"],
                  },
              },
          },
          "required": ["players"],
      }
  ```
  Do not add `required` for `pars`, `fields`, or `hole_scores`; only `players` is required at top level and only `label` inside each player.
- `league_scorecard.py`: change the signature to `def build_scorecard_players_payload(image_bytes: bytes, *, model: str, response_format: str = "json") -> dict[str, Any]:`. Keep the existing `"model"`, `"prompt": SCORECARD_PLAYERS_PROMPT`, `"images": [base64.b64encode(image_bytes).decode("ascii")]`, `"stream": False`, and `"options": {"temperature": 0}` values. Set `"format"` to `scorecard_players_schema()` when `response_format == "schema"`, otherwise `"json"`.
- `league_scorecard.py`: add `def _scorecard_format() -> str:` using `_configured_value(("OLLAMA_SCORECARD_FORMAT",))`; return `"json"` only when the value is not `None` and `value.lower() == "json"`; return `"schema"` for unset, `"schema"`, or any other value. Do not strip whitespace.
- `league_scorecard.py`: extend the private `_read_league_scorecard_players` helper with keyword-only `response_format: str = "json"` and pass it to the `build_scorecard_players_payload(...)` call. Preserve the existing empty-image and unsupported-MIME short-circuits before the builder so no request is sent.
- `league_scorecard.py`: in `read_league_scorecard_players`, keep the public signature unchanged and call `_read_league_scorecard_players(..., response_format=_scorecard_format())`.
- `league_scorecard.py`: change `trace_scorecard_read` to `def trace_scorecard_read(image_bytes: bytes, mime_type: str | None, *, model: str | None = None, timeout_seconds: float = 120.0, response_format: str | None = None) -> ScorecardReadTrace:`. Resolve `resolved_format = response_format if response_format is not None else _scorecard_format()`, pass `response_format=resolved_format` into `_read_league_scorecard_players`, and construct `ScorecardReadTrace(..., response_format=resolved_format, ...)`.
- `league_scorecard.py`: leave `trace_scorecard_reply` unchanged; it must continue to construct its trace with `response_format="json"` regardless of `OLLAMA_SCORECARD_FORMAT`.
- `league_scorecard.py`: fix the E302/E303 spacing around `trace_scorecard_read` by placing the top-level `def trace_scorecard_read(` with exactly two blank lines before it and no run of three or more blank lines.
- `tests/test_league_scorecard_players_read.py`: update `test_request_uses_the_players_prompt` to accept `monkeypatch`, assert the first captured payload’s `"format"` is `scorecard_players_schema()` and its `"prompt"` is `SCORECARD_PLAYERS_PROMPT`, then monkeypatch `league_scorecard._scorecard_format` to return `"json"`, clear the fixture’s captured payload list, call `read_league_scorecard_players(...)` again, and assert the newly captured payload’s `"format" == "json"`.
- `tests/test_scorecard_schema_format.py`: create the file with the core tests listed below. Use a fixture named `captured_payloads` that monkeypatches `league_scorecard._post_ollama_generate` with `def _fake_post(payload, timeout_seconds): captured_payloads.append(payload); return json.dumps({"response": json.dumps({"players": [{"label": "Alice"}]})})`. The fixture returns the list and pytest monkeypatch handles teardown automatically.

**Definition of done:**
- [ ] `tests/test_scorecard_schema_format.py`, test `test_scorecard_players_schema_shape`: asserts top-level `required == ["players"]`, `pars["properties"]` keys equal `{str(i) for i in range(1, 19)}` and every `pars` property type is `"integer"`, player `required == ["label"]`, player `label` is `{"type": "string"}`, `fields["properties"]` keys equal `set(LEAGUE_SCORECARD_FIELD_KEYS)`, `date` and `venue` are `{"type": "string"}`, every other field is `{"type": "integer"}`, and `hole_scores["properties"]` matches the `pars` hole shape.
- [ ] `tests/test_scorecard_schema_format.py`, test `test_schema_valid_replies_validate_as_scorecard_players_reply`: builds a full reply using `LEAGUE_SCORECARD_FIELD_KEYS` (`date`/`venue` strings, other fields integers), `pars` keys `"1"`..`"18"`, and one player with `label`, `fields`, `hole_scores`; asserts `ScorecardPlayersReply.model_validate(full_reply)` succeeds and `reply.players[0].label == "Alice"`. It also validates `{"players": [{"label": "Alice"}]}` and asserts success, proving omitted `pars`, `fields`, and `hole_scores` are allowed.
- [ ] `tests/test_scorecard_schema_format.py`, test `test_build_scorecard_players_payload_formats`: with `image_bytes = b"image-bytes"` and `model = "test-model"`, asserts `response_format="json"` gives `payload["format"] == "json"`, `response_format="schema"` gives `payload["format"] == scorecard_players_schema()`, and omitting `response_format` gives `"json"`; for each payload assert `"model" == "test-model"`, `"prompt" == league_scorecard.SCORECARD_PLAYERS_PROMPT`, `"images" == [base64.b64encode(image_bytes).decode("ascii")]`, `"stream" is False`, and `"options" == {"temperature": 0}`.
- [ ] `tests/test_scorecard_schema_format.py`, test `test_scorecard_format_defaults_to_schema`: monkeypatches `league_scorecard._configured_value` to return `None` and asserts `_scorecard_format() == "schema"`.
- [ ] `tests/test_scorecard_schema_format.py`, test `test_scorecard_format_maps_values`: parametrized over `("json", "json")`, `("JSON", "json")`, `("Json", "json")`, `("schema", "schema")`, `("yaml", "schema")`, and `("", "schema")`; monkeypatches `league_scorecard._configured_value` to return the raw value and asserts `_scorecard_format() == expected`.
- [ ] `tests/test_scorecard_schema_format.py`, test `test_read_league_scorecard_players_uses_resolved_format`: monkeypatches `league_scorecard._scorecard_format` to `"schema"`, calls `read_league_scorecard_players(b"image-bytes", "image/png")`, and asserts `captured_payloads[-1]["format"] == scorecard_players_schema()`; then clears the list, monkeypatches `_scorecard_format` to `"json"`, repeats, and asserts `captured_payloads[-1]["format"] == "json"`.
- [ ] `tests/test_scorecard_schema_format.py`, test `test_trace_scorecard_read_respects_response_format_and_records_it`: calls `trace_scorecard_read(b"image-bytes", "image/png", response_format="json")` and asserts payload format `"json"` and `trace.response_format == "json"`; repeats with `"schema"` and asserts payload equals `scorecard_players_schema()` and `trace.response_format == "schema"`; then monkeypatches `league_scorecard._scorecard_format` to `"schema"`, calls with `response_format=None`, and asserts payload equals `scorecard_players_schema()` and `trace.response_format == "schema"`.
- [ ] `tests/test_scorecard_schema_format.py`, test `test_trace_scorecard_reply_stays_json`: monkeypatches `league_scorecard._scorecard_format` to `"schema"`, calls `trace_scorecard_reply('{"players": [{"label": "Alice"}]}')`, and asserts `trace.response_format == "json"`.
- [ ] `tests/test_scorecard_schema_format.py`, test `test_empty_and_unsupported_make_no_request_for_each_format`: asserts `read_league_scorecard_players(b"", None).unavailable_reason == "empty image"` and `trace_scorecard_read(b"", None, response_format="schema").result.unavailable_reason == "empty image"` with `captured_payloads == []`; then uses the same unsupported bytes/MIME pair as `tests/test_league_scorecard_players_read.py::test_unsupported_file_type_is_reported`, asserts both read and trace return `"unsupported file type"`, and asserts `captured_payloads == []`.
- [ ] `tests/test_scorecard_schema_format.py`, test `test_trace_scorecard_read_definition_has_no_e302_e303_blank_lines`: reads `Path(league_scorecard.__file__).read_text(encoding="utf-8")`, asserts `"\n\n\ndef trace_scorecard_read(" in source`, and asserts `"\n\n\n\ndef trace_scorecard_read(" not in source`.
- [ ] `tests/test_league_scorecard_players_read.py::test_request_uses_the_players_prompt`: updated as described above, proving the default request uses the schema and the `json` setting still sends `"json"`.
- [ ] No additional CLI/server check: all Phase 1 behaviour is in-process and covered by the pytest assertions above.

**Verify:**
```bash
python -m pytest tests/test_scorecard_schema_format.py tests/test_league_scorecard_players_read.py tests/test_league_scorecard_read.py tests/test_scorecard_lab.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Lab format radio and Compare both
<!-- phase: 2 -->
<!-- targets: pages/7_🧪_Scorecard_Lab.py, tests/test_scorecard_schema_format.py -->
<!-- frozen: league_scorecard.py, tests/test_league_scorecard_players_read.py, tests/test_league_scorecard_read.py, tests/test_scorecard_reply_models.py, tests/test_scorecard_lab.py, tests/test_theme_button_styles.py -->

**Goal:** The Lab lets an admin choose `schema` or `json`, runs one trace for `Read scorecard`, and runs exactly two traces on the same image for `Compare both`, rendering both through one local function side by side.

**Changes:**
- `pages/7_🧪_Scorecard_Lab.py`: import `_scorecard_format` and `ScorecardReadTrace` from `league_scorecard` if not already imported.
- `pages/7_🧪_Scorecard_Lab.py`: add one page-local `def _render_trace(trace: ScorecardReadTrace) -> None:` above the page flow. Move the entire existing trace-rendering block into it unchanged: `**Model:**`, `**Response format:**`, `**Image size:**`, `**Elapsed:**`, optional `**Failure reason:**`, `st.code(trace.raw_body)`, then per player `st.subheader(label)` and the existing `st.table`s for fields, verification table, and score-type counts. Keep the piece-2 note rendering: one `st.caption` per note, or `"No notes"`, when players were read.
- `pages/7_🧪_Scorecard_Lab.py`: immediately after the existing `Source` radio and near the existing `Model`/`Timeout (seconds)` controls, add:
  ```python
  format_value = st.radio(
      "Response format",
      ["schema", "json"],
      index=0 if _scorecard_format() == "schema" else 1,
      key="scorecard_format",
  )
  ```
  The option values must be exactly `"schema"` and `"json"`, and the initial selection must be `_scorecard_format()`.
- `pages/7_🧪_Scorecard_Lab.py`: render `Read scorecard` as today, and for `Source` in `{"Upload an image", "Pick from scorecard_images"}` also render a button labelled exactly `"Compare both"` adjacent to it. Do not render `Compare both` when `Source == "Paste reply JSON"`.
- `pages/7_🧪_Scorecard_Lab.py`: when either `Read scorecard` or `Compare both` is clicked for an image source, resolve `image_bytes` and `mime_type` once from the same upload/picker selection and reuse those exact variables for every trace in that branch.
- `pages/7_🧪_Scorecard_Lab.py`: in the single `Read scorecard` path, use `elif`/branching so exactly one of these runs: for paste, `trace = trace_scorecard_reply(pasted_text)`; for image sources, `trace = trace_scorecard_read(image_bytes, mime_type, model=model_value, timeout_seconds=timeout_value, response_format=format_value)`. Then call `_render_trace(trace)`.
- `pages/7_🧪_Scorecard_Lab.py`: in the `Compare both` path, call `trace_scorecard_read` exactly twice with the same `image_bytes`, same `mime_type`, same `model_value`, and same `timeout_value`: first `response_format="json"`, then `response_format="schema"`. Render side by side with `left, right = st.columns(2)`, `with left: st.subheader("json"); _render_trace(json_trace)`, and `with right: st.subheader("schema"); _render_trace(schema_trace)`.
- `tests/test_scorecard_schema_format.py`: extend the file with AppTest helpers and Lab tests. Add `PAGE = Path(__file__).resolve().parents[1] / "pages" / "7_🧪_Scorecard_Lab.py"` and `def _lab() -> AppTest:` that does `at = AppTest.from_file(str(PAGE)); at.secrets["ADMIN_TOKEN"] = "test-token"; at.query_params["admin"] = "test-token"; return at.run()`. Add `_format_radio(at)` returning the first `at.radio` whose `list(radio.options) == ["schema", "json"]`, `_button(at, label)` returning the first `at.button` with `button.label == label`, `_set_source(at, label)` selecting the `Source` radio and running, `_set_format(at, value)` selecting the format radio and running, and `_pick(at, filename="card.png")` selecting `Pick from scorecard_images`, running, selecting `filename` in the picker selectbox, and running.
- `tests/test_scorecard_schema_format.py`: add a `one_image` fixture using `monkeypatch` and `tmp_path`: write `image_bytes = b"\x89PNG\r\n\x1a\n" + b"card"` to `tmp_path / "card.png"`, monkeypatch `league_scorecard.SCORECARD_IMAGES_DIR` to `str(tmp_path)`, and return `image_bytes`.
- `tests/test_scorecard_schema_format.py`: add a `fake_trace` fixture that monkeypatches `league_scorecard.trace_scorecard_read` with `def _fake(image_bytes, mime_type, *, model=None, timeout_seconds=120.0, response_format=None): calls.append({"image_bytes": image_bytes, "mime_type": mime_type, "model": model, "timeout_seconds": timeout_seconds, "response_format": response_format}); return ScorecardReadTrace(model=model or "fake-model", response_format=response_format or "json", image_bytes=image_bytes, elapsed_seconds=0.01, raw_body='{"players": [{"label": "Alice"}]}', result=LeagueScorecardPlayersResult(players=[ScorecardPlayerEntry(index=0, label="Alice", found_fields={}, hole_scores={})], pars={}, notes=[]))`. The fixture returns `calls`; monkeypatch teardown is automatic and no threads or servers are started.

**Definition of done:**
- [ ] `tests/test_scorecard_schema_format.py`, test `test_lab_format_radio_defaults_to_setting`: parametrized over `setting` in `("schema", "json")`, monkeypatches `league_scorecard._scorecard_format` to return `setting`, creates `_lab()`, finds `_format_radio(at)`, asserts `list(radio.options) == ["schema", "json"]` and `radio.value == setting`.
- [ ] `tests/test_scorecard_schema_format.py`, test `test_lab_read_scorecard_passes_selected_format`: sets `Source` to `Pick from scorecard_images`, picks `card.png`, sets the format radio to `"json"`, clicks `Read scorecard`, and asserts exactly one fake trace call with `response_format == "json"` and `image_bytes == one_image`.
- [ ] `tests/test_scorecard_schema_format.py`, test `test_lab_compare_both_calls_json_and_schema_on_same_image`: sets `Source` to `Pick from scorecard_images`, picks `card.png`, clicks `Compare both`, and asserts exactly two fake trace calls in order `["json", "schema"]`; asserts both calls receive the same `image_bytes` equal to `one_image` and the same `mime_type`; asserts `[s.value for s in at.subheader].count("Alice") == 2`, proving both traces rendered through `_render_trace` side by side.
- [ ] `tests/test_scorecard_schema_format.py`, test `test_lab_compare_both_not_rendered_for_paste`: sets `Source` to `Paste reply JSON`, asserts no button labelled `"Compare both"` exists, pastes `'{"players": [{"label": "Alice"}]}'`, clicks only `Read scorecard`, and asserts the fake trace read list is empty.
- [ ] `tests/test_scorecard_schema_format.py`, test `test_lab_trace_rendering_is_one_local_function_used_by_both_paths`: reads `PAGE.read_text(encoding="utf-8")`, asserts `source.count("def _render_trace(") == 1`, and asserts `source.count("_render_trace(") >= 3` (definition plus single-read and compare-both call sites).
- [ ] `tests/test_scorecard_lab.py` remains unchanged and passes, including the existing note-caption tests, after the rendering extraction.

**Verify:**
```bash
python -m pytest tests/test_scorecard_schema_format.py tests/test_scorecard_lab.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Changing the default multi-player format from `"json"` to `"schema"` can break tests or callers that pin the old default; Phase 1’s `test_read_league_scorecard_players_uses_resolved_format`, updated `test_request_uses_the_players_prompt`, and `tests/test_scorecard_lab.py` trace tests catch this.
- The schema can fail to validate against `ScorecardPlayersReply` if a field key or hole key shape is wrong; Phase 1’s schema-shape and model-validation tests catch it.
- `trace_scorecard_read` can resolve the setting twice or record a different `response_format` than the payload used; Phase 1’s trace tests assert both payload and trace value.
- Extracting `_render_trace` can drop existing output, especially notes or per-player tables; Phase 2’s existing `tests/test_scorecard_lab.py` note tests and the new side-by-side subheader assertion catch it.
- `Compare both` can issue one call, three calls, or use a different image/MIME than the single path; Phase 2’s `test_lab_compare_both_calls_json_and_schema_on_same_image` catches call count, order, image bytes, and MIME equality.
- The paste flow can accidentally expose or execute `Compare both`; Phase 2’s paste test asserts the button is absent and no trace-read call occurs.
- E302/E303 spacing around `trace_scorecard_read` can regress; Phase 1’s source-text blank-line test catches the exact two-blank-line shape.

## Open questions
- The approved design does not name the format radio’s label/key or the page-local renderer. Assumed label `"Response format"`, key `"scorecard_format"`, and function `_render_trace(trace: ScorecardReadTrace) -> None`; tests find the radio by options `["schema", "json"]` and the button by label `"Compare both"`.
- The exact placement of the new controls is not specified. Assumed the format radio sits immediately after the existing `Source` radio and near `Model`/`Timeout (seconds)`, with `Compare both` adjacent to `Read scorecard` only for image sources.
- `build_scorecard_players_payload` behaviour for a `response_format` other than `"json"` or `"schema"` is not specified. Assumed any non-`"schema"` value falls back to `"json"`; `_scorecard_format()` never produces anything else.
- `Compare both` under `Source = "Paste reply JSON"` is not specified. Assumed it is not rendered for paste, so the paste flow stays single-trace.
- flake8 is not installed by the verify environment (`requirements.txt` does not include it). Phase 1 proves the E302/E303 cleanup with a source-text test; the code is formatted so a real `flake8 --select=E302,E303 league_scorecard.py` reports none.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/021-scorecard-lab-piece-3-json-schema/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/021-scorecard-lab-piece-3-json-schema`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.


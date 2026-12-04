<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/scorecard-lab.md#rules-for-every-piece,docs/scorecard-lab.md#facts-the-plan-must-not-guess,docs/scorecard-lab.md#done,docs/scorecard-lab.md#piece-3@0a936b6 -->
## Approach

Add `scorecard_players_schema()` and a `response_format` switch in `build_scorecard_players_payload`, then resolve the format once in `_scorecard_format()` and thread it through `read_league_scorecard_players` and a new `response_format` parameter on `trace_scorecard_read`, and finally move the Lab's trace rendering into one page-local function, add a format radio and a `Compare both` button that runs both traces on the same bytes and renders them in two columns. The smallest change is: schema + payload first (nothing else changes behaviour), then the setting and trace plumbing, then the Lab controls.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `scorecard_players_schema()` shape (`pars` `"1"`..`"18"`, `players` items with `label`/`fields`/`hole_scores`, `required: ["players"]`) and every schema-valid reply validates as `ScorecardPlayersReply` | 1, 2, 3, 4, 5 | Phase 1 |
| `build_scorecard_players_payload(..., response_format=...)` sends `"json"` for `"json"` and `scorecard_players_schema()` for `"schema"` | 6, 7, 8 | Phase 1 |
| `_scorecard_format()` lowercases the setting, defaults to `"schema"`; read and `trace_scorecard_read` use it; trace takes `response_format: str \| None = None`; `trace_scorecard_reply` keeps `"json"` | 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19 | Phase 2 |
| Lab format radio (`schema`, `json`, default the setting), `Compare both` running both traces on the same image, one local trace-rendering function used by both paths | 20, 21, 22, 23, 24 | Phase 3 |
| E302/E303 gone around `trace_scorecard_read`; `test_request_uses_the_players_prompt` expects the schema by default plus a `json` case; `tests/test_scorecard_schema_format.py` covers setting values, payload per format, holes `"1"`..`"18"`, `Compare both` under AppTest | 25, 26, 27 | Phase 1 (payload/holes), Phase 2 (E302/E303 + `test_request_uses_the_players_prompt` + setting values), Phase 3 (`Compare both`) |
| Existing tests still pass | 28 | Phase 1, Phase 2, Phase 3 (each Verify block is that phase's proof; the whole suite runs at final verification) |

## Phase 1: Schema and request format switch

<!-- phase: 1 -->
<!-- targets: league_scorecard.py, tests/test_scorecard_schema_format.py -->
<!-- frozen: tests/test_league_scorecard_players_read.py, tests/test_league_scorecard_read.py, tests/test_scorecard_lab.py, tests/test_scorecard_reply_models.py, pages/7_🧪_Scorecard_Lab.py, pages/3_🏆_League.py -->

**Goal:** `scorecard_players_schema()` exists with the exact approved shape, and `build_scorecard_players_payload` returns it or `"json"` according to `response_format`, with unchanged behaviour everywhere else.

**Changes:**
- `league_scorecard.py`, immediately above `build_scorecard_players_payload`, add a private helper and the public schema builder (no new imports; the module already imports `Any`):
  - `def _hole_schema() -> dict[str, Any]:` returns `{"type": "object", "properties": {str(hole): {"type": "integer"} for hole in range(1, 19)}}` (a fresh dict each call, so callers cannot mutate shared state).
  - `def scorecard_players_schema() -> dict[str, Any]:` returns exactly:
    ```python
    {
        "type": "object",
        "properties": {
            "pars": _hole_schema(),
            "players": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "label": {"type": "string"},
                        "fields": {
                            "type": "object",
                            "properties": {
                                key: {"type": "string" if key in ("date", "venue") else "integer"}
                                for key in LEAGUE_SCORECARD_FIELD_KEYS
                            },
                        },
                        "hole_scores": _hole_schema(),
                    },
                    "required": ["label"],
                },
            },
        },
        "required": ["players"],
    }
    ```
    `LEAGUE_SCORECARD_FIELD_KEYS` is the existing module-level constant already consumed by `scorecard_field_updates` / `_player_fields`; iterate it, never re-type the ten key names. Do not add `additionalProperties` anywhere.
- `league_scorecard.py`, change the signature to `def build_scorecard_players_payload(image_bytes: bytes, *, model: str, response_format: str = "json") -> dict[str, Any]:` and set `"format": scorecard_players_schema() if response_format == "schema" else "json"` in the returned dict; every other key (`"model"`, `"prompt": SCORECARD_PLAYERS_PROMPT`, `"images": [<base64 of image_bytes>]`, `"stream": False`, `"options": {"temperature": 0}`) stays exactly as it is today. Anything other than `"schema"` therefore yields `"json"` (the current behaviour, and the documented default).
- Leave `read_league_scorecard_players`, `_read_league_scorecard_players`, `trace_scorecard_read`, `trace_scorecard_reply` and all dataclasses/models untouched in this phase; the read path therefore still sends `"json"` and frozen tests keep passing.
- `tests/test_scorecard_schema_format.py` (new file): import `from league_scorecard import LEAGUE_SCORECARD_FIELD_KEYS, ScorecardPlayersReply, build_scorecard_players_payload, scorecard_players_schema`; tests described below. This file is extended by later phases.

**Definition of done:**
- [ ] `tests/test_scorecard_schema_format.py`, test `test_schema_top_level_and_holes`: `schema = scorecard_players_schema()`; assert `schema["required"] == ["players"]`, `set(schema["properties"]) == {"pars", "players"}`, `schema["properties"]["pars"]["type"] == "object"`, and `list(schema["properties"]["pars"]["properties"]) == [str(i) for i in range(1, 19)]`; assert every value in `pars["properties"]` equals `{"type": "integer"}` (spec 1, 2).
- [ ] `tests/test_scorecard_schema_format.py`, test `test_schema_player_items`: `item = scorecard_players_schema()["properties"]["players"]["items"]`; assert `scorecard_players_schema()["properties"]["players"]["type"] == "array"`, `item["required"] == ["label"]`, `item["properties"]["label"] == {"type": "string"}`, `len(LEAGUE_SCORECARD_FIELD_KEYS) == 10` and `set(item["properties"]["fields"]["properties"]) == set(LEAGUE_SCORECARD_FIELD_KEYS)`; assert `fields["properties"]["date"] == fields["properties"]["venue"] == {"type": "string"}` and every other key equals `{"type": "integer"}`; assert `item["properties"]["hole_scores"] == scorecard_players_schema()["properties"]["pars"]` (spec 3).
- [ ] `tests/test_scorecard_schema_format.py`, test `test_replies_valid_under_the_schema_validate_as_scorecard_players_reply`: build two replies and call `ScorecardPlayersReply.model_validate(...)` on each with no exception, then assert `reply.players[0].label == "Alice"`: (a) minimal `{"players": [{"label": "Alice"}]}`; (b) full `{"pars": {"1": 4, "18": 5}, "players": [{"label": "Alice", "fields": {key: ("2026-01-01" if key == "date" else "GCO" if key == "venue" else 72) for key in LEAGUE_SCORECARD_FIELD_KEYS}, "hole_scores": {"1": 5}}]}` (spec 4, 5).
- [ ] `tests/test_scorecard_schema_format.py`, test `test_payload_format_per_response_format`: `image = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16`; `default = build_scorecard_players_payload(image, model="m")`, `as_json = build_scorecard_players_payload(image, model="m", response_format="json")`, `as_schema = build_scorecard_players_payload(image, model="m", response_format="schema")`; assert `default["format"] == as_json["format"] == "json"`, `as_schema["format"] == scorecard_players_schema()`, and for each key in `("model", "prompt", "images", "stream", "options")` all three payloads hold equal values; also assert `as_json["model"] == "m"`, `as_json["stream"] is False`, `as_json["options"] == {"temperature": 0}` and `isinstance(as_json["images"], list) and len(as_json["images"]) == 1` (spec 6, 7, 8).
- [ ] `python -m pytest tests/test_scorecard_schema_format.py -v` is green, and the untouched existing suite still passes (no shared fixture or module state is modified in this phase).

**Verify:**
```bash
python -m pytest tests/test_scorecard_schema_format.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Format setting and trace wiring

<!-- phase: 2 -->
<!-- targets: league_scorecard.py, tests/test_league_scorecard_players_read.py, tests/test_scorecard_schema_format.py, tests/test_scorecard_lab.py -->
<!-- frozen: tests/test_league_scorecard_read.py, tests/test_scorecard_reply_models.py, pages/7_🧪_Scorecard_Lab.py, pages/3_🏆_League.py, theme.py, requirements.txt, pyproject.toml, uv.lock -->

**Goal:** `_scorecard_format()` decides between `"schema"` and `"json"`, the players read and `trace_scorecard_read` send the resolved value, traces record it, `trace_scorecard_reply` still records `"json"`, and `league_scorecard.py` has no E302/E303 blank-line problem before `trace_scorecard_read`.

**Changes:**
- `league_scorecard.py`, add after `_scorecard_model`:
  ```python
  def _scorecard_format() -> str:
      value = _configured_value(("OLLAMA_SCORECARD_FORMAT",))
      return "json" if (value or "").lower() == "json" else "schema"
  ```
  No `strip()`, no other accepted values: unset, empty, or any value that is not case-insensitively `"json"` returns `"schema"`.
- `league_scorecard.py`, `read_league_scorecard_players`: keep the public signature. After the existing empty-image / unsupported-MIME guards, compute `resolved_format = _scorecard_format()` once and pass `response_format=resolved_format` to `build_scorecard_players_payload`. If the payload is built inside `_read_league_scorecard_players`, give that private helper a keyword-only parameter `response_format: str = "json"` and forward it; the empty-image and unsupported-MIME paths keep returning the existing `"empty image"` / `"unsupported file type"` results with no request.
- `league_scorecard.py`, change to:
  `def trace_scorecard_read(image_bytes: bytes, mime_type: str | None, *, model: str | None = None, timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS, response_format: str | None = None) -> ScorecardReadTrace:`
  Resolve `resolved_format = _scorecard_format() if response_format is None else response_format`, pass `response_format=resolved_format` to `build_scorecard_players_payload`, and construct `ScorecardReadTrace` with `response_format=resolved_format`. The empty-image and unsupported-MIME early returns keep their existing results but still record `resolved_format`. `ScorecardReadTrace` field definitions are unchanged.
- `league_scorecard.py`, PEP 8: make the text immediately before `def trace_scorecard_read(` be exactly two blank lines (i.e. the source prefix before the `def` ends with `"\n\n\n"` and not `"\n\n\n\n"`), and remove any run of three or more blank lines (E303) introduced nearby. Change nothing else in the module's layout.
- `tests/test_league_scorecard_players_read.py`, `test_request_uses_the_players_prompt`: keep the existing `ollama_stub` fixture and its payload-capture mechanism exactly as they are; add the `monkeypatch` parameter, start with `monkeypatch.delenv("OLLAMA_SCORECARD_FORMAT", raising=False)`, and assert the captured request now has `payload["prompt"] == SCORECARD_PLAYERS_PROMPT` and `payload["format"] == scorecard_players_schema()`; then set `monkeypatch.setenv("OLLAMA_SCORECARD_FORMAT", "json")`, run the read again and assert the newest captured `payload["format"] == "json"`. Import `scorecard_players_schema` in that module.
- `tests/test_scorecard_lab.py`, minimal mechanical edit only: add `response_format="json"` to every existing `trace_scorecard_read(...)` call so the already-asserted recorded `response_format` (piece 1 pinned `"json"`) and payload `"format"` stay what those tests expect. Change no assertion and nothing else in the file.
- `tests/test_scorecard_schema_format.py`, add a capture fixture and the setting/trace tests:
  ```python
  @pytest.fixture
  def ollama_calls(monkeypatch):
      calls: list[dict] = []
      def _fake(payload, timeout_seconds):
          calls.append(payload)
          return json.dumps({"response": json.dumps({"players": [{"label": "Alice"}]})})
      monkeypatch.setattr(league_scorecard, "_post_ollama_generate", _fake)
      return calls
  ```
  (import `json`, `pytest`, `league_scorecard`). Tests listed under Definition of done.

**Definition of done:**
- [ ] `tests/test_scorecard_schema_format.py`, tests `test_scorecard_format_defaults_to_schema`, `test_scorecard_format_accepts_json_in_any_case` (`@pytest.mark.parametrize("value", ["json", "JSON", "Json", "jSoN"])`) and `test_scorecard_format_maps_other_values_to_schema` (`@pytest.mark.parametrize("value", ["", "yaml", "jsons", "schema "])`), all with `monkeypatch.delenv("OLLAMA_SCORECARD_FORMAT", raising=False)` first and `monkeypatch.setenv` where a value applies: assert `_scorecard_format()` is `"schema"`, `"json"`, and `"schema"` respectively (spec 9, 10, 11).
- [ ] `tests/test_scorecard_schema_format.py`, test `test_read_uses_the_resolved_setting(ollama_calls, monkeypatch)`: with the env unset call `read_league_scorecard_players(PNG, "image/png")` and assert `ollama_calls[-1]["format"] == scorecard_players_schema()`; then `monkeypatch.setenv("OLLAMA_SCORECARD_FORMAT", "json")`, call again and assert `ollama_calls[-1]["format"] == "json"`; assert the first call's `"prompt"` is non-empty and the two calls' `"images"` are equal (spec 12, 13).
- [ ] `tests/test_scorecard_schema_format.py`, test `test_trace_records_the_requested_format(ollama_calls, monkeypatch)`: `monkeypatch.delenv("OLLAMA_SCORECARD_FORMAT", raising=False)`; `trace_scorecard_read(PNG, "image/png", response_format="json")` gives `ollama_calls[-1]["format"] == "json"` and `trace.response_format == "json"`; `response_format="schema"` gives `ollama_calls[-1]["format"] == scorecard_players_schema()` and `trace.response_format == "schema"`; `response_format=None` gives `trace.response_format == "schema"` (the resolved setting) and the same payload `"format"` (spec 14, 15, 16).
- [ ] `tests/test_scorecard_schema_format.py`, test `test_trace_reply_still_records_json(monkeypatch)`: `monkeypatch.setenv("OLLAMA_SCORECARD_FORMAT", "schema")`; `trace = trace_scorecard_reply("{\"players\": [{\"label\": \"Alice\"}]}")`; assert `trace.response_format == "json"` and `trace.model == "pasted"` (spec 17).
- [ ] `tests/test_scorecard_schema_format.py`, tests `test_empty_image_and_unsupported_mime_make_no_request_for_each_format(ollama_calls)`: for `format` in `("json", "schema")`, `read_league_scorecard_players(b"", "image/png", timeout_seconds=1.0)` returns a result whose `unavailable_reason == "empty image"`, and `read_league_scorecard_players(PNG, "text/plain", timeout_seconds=1.0)` returns `"unsupported file type"`; the same two calls through `trace_scorecard_read(..., response_format=format)` give the same reasons with `trace.result.unavailable_reason` equal and `trace.raw_body == ""`; assert `ollama_calls == []` (spec 18, 19).
- [ ] `tests/test_scorecard_schema_format.py`, test `test_trace_scorecard_read_has_pep8_blank_lines`: read `pathlib.Path(__file__).resolve().parents[1] / "league_scorecard.py"` as UTF-8 text, `prefix = source[: source.index("\ndef trace_scorecard_read(") + 1]`, assert `prefix.endswith("\n\n\n")` and `not prefix.endswith("\n\n\n\n")`; also assert `"\n\n\n\n" not in source` (no E303 anywhere in the file) (spec 25).
- [ ] `tests/test_league_scorecard_players_read.py::test_request_uses_the_players_prompt` passes with the schema default assertion and the `json` case (spec 26).
- [ ] The whole phase's Verify block is green, including the untouched `tests/test_scorecard_reply_models.py` and `tests/test_scorecard_lab.py`.

**Verify:**
```bash
python -m pytest tests/test_scorecard_schema_format.py tests/test_league_scorecard_players_read.py tests/test_scorecard_lab.py tests/test_scorecard_reply_models.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Lab format radio and Compare both

<!-- phase: 3 -->
<!-- targets: pages/7_🧪_Scorecard_Lab.py, tests/test_scorecard_schema_format.py, tests/test_scorecard_lab.py -->
<!-- frozen: league_scorecard.py, tests/test_league_scorecard_players_read.py, tests/test_league_scorecard_read.py, tests/test_scorecard_reply_models.py, pages/3_🏆_League.py, theme.py -->

**Goal:** the Lab offers a `schema`/`json` format radio defaulting to `_scorecard_format()`, `Read scorecard` sends the selected value, and `Compare both` runs one `"json"` and one `"schema"` trace on the same image and renders both through the single page-local trace renderer.

**Changes:**
- `pages/7_🧪_Scorecard_Lab.py`, imports: add `_scorecard_format` (and `scorecard_players_schema` only if already imported names are grouped) to the existing `league_scorecard` import list, following the page's current import style (`from league_scorecard import ...` → extend that list; `import league_scorecard` → call `league_scorecard._scorecard_format()`).
- `pages/7_🧪_Scorecard_Lab.py`, add one page-local renderer and move (do not rewrite) the trace-rendering body into it:
  ```python
  def _render_trace(trace: ScorecardReadTrace) -> None:
      ...
  ```
  It contains exactly the statements currently inside the `Read scorecard` button block that render the trace: the `**Model:**`, `**Response format:**`, `**Image size:**`, `**Elapsed:**` markdown lines (keep the literal prefixes and f-string layout byte-identical), the optional `**Failure reason:**` line, `st.code(trace.raw_body)`, then per player `st.subheader(label)` plus the field / verification / score-count `st.table`s, and the one `st.caption` per note or `"No notes"` when players were read. There must be exactly one `st.subheader(` call site and exactly one `**Response format:**` literal left in the page file.
- `pages/7_🧪_Scorecard_Lab.py`, add one page-local image helper by moving (not rewriting) the image acquisition currently inside the `Read scorecard` button block:
  `def _selected_image(source: str) -> tuple[bytes, str | None] | None:` — returns `(image_bytes, mime_type)` computed exactly as the current code does for `Upload an image` and for `Pick from scorecard_images` (bytes plus the MIME the current code passes to `trace_scorecard_read`, `None` when the file type is unknown), and returns `None` when nothing usable is selected or `source == "Paste reply JSON"`.
- `pages/7_🧪_Scorecard_Lab.py`, controls: directly after the existing `Timeout (seconds)` widget and before the `Read scorecard` button, render
  ```python
  _FORMAT_OPTIONS = ("schema", "json")
  selected_format = st.radio(
      "Response format",
      _FORMAT_OPTIONS,
      index=_FORMAT_OPTIONS.index(_scorecard_format()),
      key="lab_response_format",
  )
  ```
  and, immediately after the `Read scorecard` button, `st.button("Compare both", key="lab_compare_both")`. Placement after `Timeout (seconds)` keeps the existing `Source` radio at its current position in `at.radio`.
- `pages/7_🧪_Scorecard_Lab.js`… i.e. the `Read scorecard` block becomes: `Paste reply JSON` → `_render_trace(trace_scorecard_reply(<existing pasted text>))`; the two image sources → `selected = _selected_image(source)`, keep the existing "no image selected" message when `selected is None`, otherwise `image_bytes, mime_type = selected` and `_render_trace(trace_scorecard_read(image_bytes, mime_type, model=<same model value the page passes today>, timeout_seconds=<same timeout value the page passes today>, response_format=selected_format))`. Exactly one `trace_scorecard_read` call per click.
- `pages/7_🧪_Scorecard_Lab.py`, `Compare both` block:
  ```python
  if compare_clicked and source != "Paste reply JSON":
      selected = _selected_image(source)
      if selected is None:
          st.info(<the same message the Read path shows when nothing is selected>)
      else:
          image_bytes, mime_type = selected
          left, right = st.columns(2)
          with left:
              _render_trace(trace_scorecard_read(image_bytes, mime_type, model=..., timeout_seconds=..., response_format="json"))
          with right:
              _render_trace(trace_scorecard_read(image_bytes, mime_type, model=..., timeout_seconds=..., response_format="schema"))
  ```
  No `st.session_state`, no `data.py` call, no file write, and no new `THEME_CSS` rule.
- `tests/test_scorecard_schema_format.py`, add AppTest coverage: a `_PAGE` constant `str((pathlib.Path(__file__).resolve().parents[1] / "pages" / "7_🧪_Scorecard_Lab.py"))`, a `_lab()` helper mirroring `tests/test_scorecard_lab.py::_lab` (`AppTest.from_file(_PAGE, default_timeout=30)`, `at.secrets["ADMIN_TOKEN"] = "test-token"`, `at.query_params["admin"] = "test-token"`, `at.run()`), and copies of `one_image`, `_pick`, `_paste`, `_markdown`, `stub_tables` and that file's `ollama_stub` fixture (same patching target `league_scorecard._post_ollama_generate`). The compare stub must answer by format so the two renders are distinguishable:
  ```python
  def _fake(payload, timeout_seconds):
      calls.append(payload)
      label = "json-player" if payload["format"] == "json" else "schema-player"
      return json.dumps({"response": json.dumps({"players": [{"label": label}]})})
  ```
- `tests/test_scorecard_lab.py`, one narrowly scoped allowance: if `test_admin_lab_defaults_and_source_choices` selects the `Source` radio positionally or counts radios, change only that selection to locate it by label, e.g. `source = next(r for r in at.radio if r.label == "Source")`, keeping every assertion identical; change nothing else.

**Definition of done:**
- [ ] `tests/test_scorecard_schema_format.py`, test `test_format_radio_defaults_to_the_setting(monkeypatch)`: `monkeypatch.delenv("OLLAMA_SCORECARD_FORMAT", raising=False)`; `radio = next(r for r in _lab().radio if r.label == "Response format")`; assert `list(radio.options) == ["schema", "json"]` and `radio.value == "schema"`; then `monkeypatch.setenv("OLLAMA_SCORECARD_FORMAT", "json")` and assert a freshly built `_lab()` yields `radio.value == "json"` (spec 20).
- [ ] `tests/test_scorecard_schema_format.py`, test `test_read_sends_the_selected_format(...)` using `one_image` + `_pick`: select `"json"` on the format radio, click the `Read scorecard` button, `at.run()`; assert `len(calls) == 1` and `calls[0]["format"] == "json"`; repeat in a fresh `_lab()` with `"schema"` and assert `calls[0]["format"] == scorecard_players_schema()` (spec 21).
- [ ] `tests/test_scorecard_schema_format.py`, test `test_compare_both_runs_two_traces_on_one_image(...)` using `one_image` + `_pick`: click `next(b for b in at.button if b.label == "Compare both")`, `at.run()`; assert `len(calls) == 2`, `{calls[0]["format"] == "json", calls[1]["format"] == "json"} == {True, False}`, `calls[0]["images"] == calls[1]["images"]`, `calls[0]["prompt"] == calls[1]["prompt"]`; assert `{"json-player", "schema-player"} <= {s.value for s in at.subheader}` so both traces went through the single renderer (spec 22, 23).
- [ ] `tests/test_scorecard_schema_format.py`, test `test_compare_both_is_inert_for_paste_source(...)`: `_paste(at, "{\"players\": [{\"label\": \"Alice\"}]}")`, then click `Compare both`, `at.run()`; assert `calls == []` and the pasted single-trace render still shows `Alice` (spec 24).
- [ ] `tests/test_scorecard_schema_format.py`, test `test_lab_page_renders_traces_through_one_function`: read the page file as UTF-8 text; assert `source.count("st.subheader(") == 1` and `source.count("**Response format:**") == 1` and `"st.button(\"Compare both\"" in source` (spec 23).
- [ ] `tests/test_scorecard_lab.py` still passes unchanged apart from the allowed radio-selection change; `league_scorecard.py` is untouched in this phase.

**Verify:**
```bash
python -m pytest tests/test_scorecard_schema_format.py tests/test_scorecard_lab.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks

- **Schema/model drift:** if the schema allows a shape `ScorecardPlayersReply` rejects (e.g. `fields` values typed `string` where the model needs `int`, or a required member the model lacks), Phase 1's `test_replies_valid_under_the_schema_validate_as_scorecard_players_reply` fails; it validates both the minimal and the full reply through the real model.
- **`LEAGUE_SCORECARD_FIELD_KEYS` shape:** the schema iterates the existing constant instead of re-typing keys; Phase 1's `test_schema_player_items` asserts it holds exactly ten keys and that `date`/`venue` are the only string ones, so a wrong constant surfaces immediately.
- **Default flip breaks an existing test:** Phase 2 changes the read default to `"schema"`. `tests/test_league_scorecard_players_read.py::test_request_uses_the_players_prompt` is updated in the same phase; `tests/test_scorecard_lab.py` gets `response_format="json"` added to its existing trace calls so its piece-1 assertions stay true. Both files are in Phase 2's Verify block.
- **Blank-line check is behavioural, not tool-based:** flake8 is only a dev dependency and is not installed by `uv pip install -r requirements.txt`, so Phase 2 proves E302/E303 with a source-text test on `league_scorecard.py`; the check stays valid after later phases because it re-reads the file.
- **Second radio disturbs page tests:** the format radio is placed after `Timeout (seconds)` so the `Source` radio keeps its position; Phase 3's Verify runs `tests/test_scorecard_lab.py`, and the only permitted edit there is locating `Source` by label.
- **`Compare both` reusing the wrong image:** Phase 3 asserts the two captured payloads have equal `"images"` and equal `"prompt"`, and that `Paste reply JSON` issues no request, so a stray upload/picker or a third call fails the phase.
- **Refactor changes rendered text:** the renderer is moved, not rewritten, and `test_admin_page_shows_failure_reason`, `test_admin_paste_run_renders_players_without_network` and the note-caption tests in `tests/test_scorecard_lab.py` run in Phase 3.

## Open questions

- `LEAGUE_SCORECARD_FIELD_KEYS` is named by the approved design but its definition is not in the facts block. Assumption: it is a module-level sequence of the ten string keys already used by `scorecard_field_updates` / `_player_fields`; the plan iterates it and the Phase 1 test imports it from `league_scorecard`.
- Spec behaviour 28 says only `test_request_uses_the_players_prompt` needs updating. Assumption recorded here: `tests/test_scorecard_lab.py`'s piece-1 trace tests assert the recorded `response_format == "json"`; because Phase 2 makes `response_format=None` resolve to the setting, Phase 2 is permitted to add the explicit `response_format="json"` argument to those existing calls without changing their assertions. If that file turns out not to need it, the edit is a no-op.
- `additionalProperties` is deliberately not set anywhere in the schema, since the approved design does not mention it and extra members (such as `notes`) must not be rejected.
- `build_scorecard_players_payload` with a `response_format` other than `"json"`/`"schema"` is unspecified; it falls back to `"json"` (today's value), and `_scorecard_format()` guarantees the setting never produces anything else.
- The widget label `"Response format"`, its key `"lab_response_format"`, the button key `"lab_compare_both"`, the renderer name `_render_trace` and the image helper `_selected_image` are page-local details the approved design leaves open; the tests select by the label `"Response format"` and the button label `Compare both`.
- The exact user-facing message shown when no image is selected is not quoted in the facts; the plan requires `Compare both` to reuse the existing `Read scorecard` message verbatim rather than inventing new wording.
- `Compare both` is rendered even when `Source` is `Paste reply JSON` but does nothing there (no trace call, no markdown), matching the assumption that the paste flow stays single-trace.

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


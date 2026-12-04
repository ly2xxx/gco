# Scorecard Lab and typed scorecard replies

Admins need a safe place to try the Ollama scorecard reader on a photo and see
exactly what the model returned, without touching league data. The reader's reply
also gets a typed boundary (pydantic) and, last, a JSON-schema `format` so the
model is held to the shape we parse. It is built in 3 pieces, one SDLC feature
each, in order. Each piece builds on the code the earlier ones merged: extend
those files, never redesign them.

## Rules for every piece

- **Scope**: the multi-player scorecard read in `league_scorecard.py` only
  (`read_league_scorecard_players` and what it calls). `ai_summary.py` and the
  single-player `read_league_scorecard` / `build_scorecard_payload` stay as they are.
- **League page unchanged**: `pages/3_🏆_League.py` is not edited. It keeps calling
  `read_league_scorecard_players(image_bytes, mime_type)` and gets the same
  `LeagueScorecardPlayersResult` / `ScorecardPlayerEntry` values as today.
  Public names in `league_scorecard.py` keep their signatures; add, never rename.
- **The Lab page** is `pages/7_🧪_Scorecard_Lab.py`. It is read-only: it never calls
  `save_scores`, `github_upload_image` or any other `data.py` writer, writes no file
  and sets no `st.session_state` key used by the League page.
- **Who may do what**: only admins (`auth.is_admin_user()`) see the Lab. Non-admins
  get the same error as the API Data page and nothing else.
- **Tests**: pytest under `tests/`, no network, no secrets, no files written. Mock
  Ollama by monkeypatching `league_scorecard._post_ollama_generate` (style:
  `tests/test_league_scorecard_players_read.py`). Page tests use
  `streamlit.testing.v1.AppTest.from_file` with `at.secrets["ADMIN_TOKEN"]` and
  `at.query_params["admin"]` (style: `tests/test_league_scorecard_wiring.py`), or
  read the page source as text. Every existing test keeps passing unchanged unless
  a piece names it.
- **Never in scope**: the AI season summary, a `st.navigation` refactor, saving or
  uploading anything from the Lab, retries or model fallbacks.

## Facts the plan must not guess

Read from the code on 2026-12-03. Use these exactly.

- `auth.py`: `is_admin_user() -> bool`. Gate used by `pages/6_💾_API_Data.py`, right
  after `st.set_page_config(...)` and `inject_theme(st)`:
  `if not is_admin_user(): st.error("Unauthorized: You need admin privileges to access this page."); st.stop()`.
- `theme.py`: `THEME_CSS` is one `<style>...</style>` string; `inject_theme(st_module)`
  writes it with `st_module.markdown(THEME_CSS, unsafe_allow_html=True)`. Every page
  calls it.
- Streamlit 1.67 (`uv.lock`) builds the sidebar from `pages/`; the Lab's URL path is
  `Scorecard_Lab` and its sidebar link is an `<a>` inside `[data-testid="stSidebarNav"]`
  whose `href` contains `Scorecard_Lab`.
- `league_scorecard.py` dataclasses (frozen): `ScorecardPlayerEntry(index: int, label: str,
  found_fields: dict[str, str | int], hole_scores: dict[int, int] = {})` and
  `LeagueScorecardPlayersResult(players: list[ScorecardPlayerEntry], unavailable_reason:
  str | None = None, pars: dict[int, int] = {})`.
- `league_scorecard.py` functions: `build_scorecard_players_payload(image_bytes, *, model)`
  returns `{"model", "prompt": SCORECARD_PLAYERS_PROMPT, "images": [base64], "stream": False,
  "format": "json", "options": {"temperature": 0}}`; `_post_ollama_generate(payload,
  timeout_seconds) -> str` (raw HTTP body; raises `ScorecardRequestError` with text
  `"http <code>"`, `"timeout"` or `"network error"`); `parse_ollama_response(body) -> dict | None`
  (reads `body["response"]`, a JSON string or object); `scorecard_player_entries(parsed)`,
  `coerce_par_values(raw) -> dict[int, int]`, `coerce_hole_scores(raw)`,
  `scorecard_field_updates(raw) -> dict[str, str | int]`, `_player_label(record)`,
  `_configured_value(names) -> str | None` (env, then `st.secrets`), `_scorecard_model()`
  (`OLLAMA_SCORECARD_MODEL`, `OLLAMA_MODEL`, default `"glm-5.3-flash:cloud"`),
  `DEFAULT_TIMEOUT_SECONDS = 120.0`, `SCORECARD_IMAGES_DIR = "scorecard_images"`,
  `scorecard_verification_table(pars, hole_scores) -> {"Par": [21], "Score": [21]}`,
  `scorecard_score_type_counts(pars, hole_scores) -> dict[str, int] | None`.
- `_read_league_scorecard_players` reasons: `"empty image"`, `"unsupported file type"`,
  the `ScorecardRequestError` text, `"service error"`, `"unparseable response"`,
  `"no readable players"`.
- Tests pinning `"format": "json"`: `tests/test_league_scorecard_players_read.py`
  (`test_request_uses_the_players_prompt`, players read) and
  `tests/test_league_scorecard_read.py` (single read, must stay `"json"`).
- `tests/test_theme_button_styles.py` pins the number of rules in `THEME_CSS`: never add a
  rule to `THEME_CSS`.
- `AppTest.from_file` resolves a relative path from the test file's folder: pass the absolute
  page path. This Streamlit's AppTest has no `file_uploader` attribute: use `at.get("file_uploader")`.
- pydantic is not a dependency yet (`pyproject.toml`, `requirements.txt`, `uv.lock`).

## Done

- Piece 1 (#88): `league_scorecard.py` has `_players_result_from_body(body)` (the read's parse
  half, used by `_read_league_scorecard_players`), frozen `ScorecardReadTrace(model,
  response_format, image_bytes, elapsed_seconds, raw_body, result)`,
  `trace_scorecard_read(image_bytes, mime_type, *, model=None, timeout_seconds=120.0)` and
  `trace_scorecard_reply(text)` (model `"pasted"`); both record `response_format` `"json"`.
- `pages/7_🧪_Scorecard_Lab.py`: gate, `hero`, radio `Source` (`Upload an image`,
  `Pick from scorecard_images`, `Paste reply JSON`), `Model`, `Timeout (seconds)`, button
  `Read scorecard`; inside the button block it renders `**Model:**`, `**Response format:**`,
  `**Image size:**`, `**Elapsed:**`, optional `**Failure reason:**` lines, `st.code(raw_body)`,
  then per player `st.subheader(label)` and `st.table`s (fields, verification table, counts).
- `theme.HIDDEN_PAGES_CSS` holds the sidebar rule; `inject_theme` writes `THEME_CSS + HIDDEN_PAGES_CSS`.
  `pages/6_💾_API_Data.py` links to the Lab under its banner. Tests: `tests/test_scorecard_lab.py`
  (`_lab()` AppTest helper with the absolute page path, `ollama_stub` fixture).
- Piece 2 (#95): pydantic 2 is a dependency. `league_scorecard.PlayerRead`, `ScorecardPlayersReply`
  (`pars`, `players`, `notes`; before-validator `_normalize_reply`), helper `_dropped_hole_notes`;
  `LeagueScorecardPlayersResult.notes`. `_players_result_from_body` validates through the model
  (a "no readable players" result keeps empty `pars`). The Lab shows one `st.caption` per note,
  or "No notes", when players were read. Tests: `tests/test_scorecard_reply_models.py`.
- Piece 3 (#103): `scorecard_players_schema()`; `build_scorecard_players_payload(..., response_format="json")`;
  `_scorecard_format()` (OLLAMA_SCORECARD_FORMAT, default `schema`) used by the read and by
  `trace_scorecard_read(..., response_format=None)`. The Lab has a `Response format` radio and a
  `Compare both` button (json and schema side by side, one `_render_trace`). Tests:
  `tests/test_scorecard_schema_format.py`.

## Piece 1: Scorecard Lab page

Admins get a hidden page to run the current reader on a scorecard and inspect the reply.

- `league_scorecard.py`: move the parse half of `_read_league_scorecard_players` (from
  `parse_ollama_response(body)` to the returned result) into
  `_players_result_from_body(body: str) -> LeagueScorecardPlayersResult`; the read calls it.
- Add frozen dataclass `ScorecardReadTrace(model: str, response_format: str, image_bytes: int,
  elapsed_seconds: float, raw_body: str, result: LeagueScorecardPlayersResult)`.
- Add `trace_scorecard_read(image_bytes, mime_type, *, model=None, timeout_seconds=
  DEFAULT_TIMEOUT_SECONDS) -> ScorecardReadTrace`: same checks, payload and reasons as
  the read (`model or _scorecard_model()`), times the request, keeps the raw body
  (`""` when no request was made). Never raises.
- Add `trace_scorecard_reply(text: str) -> ScorecardReadTrace`: no network. `text` is a
  whole Ollama body or the model's own JSON (`{"players": ...}`); the latter is wrapped
  as `{"response": text}`. `model` `"pasted"`, `elapsed_seconds` 0.0.
- Page `pages/7_🧪_Scorecard_Lab.py`: config, `inject_theme(st)`, the API Data gate.
  Sources (radio): upload an image; pick a file in `SCORECARD_IMAGES_DIR` (sorted);
  paste reply JSON. Inputs: model (default `_scorecard_model()`), timeout (default 120).
  A "Read scorecard" button runs the trace. Shows: model, format, image size, seconds,
  reason if any, the raw body in `st.code`, then per player the label, fields,
  `scorecard_verification_table` as a table and `scorecard_score_type_counts`.
- `theme.py`: append to `THEME_CSS`
  `[data-testid="stSidebarNav"] li:has(a[href*="Scorecard_Lab"]) { display: none; }`.
- `pages/6_💾_API_Data.py`: after the gate, `st.page_link("pages/7_🧪_Scorecard_Lab.py",
  label="Scorecard Lab", icon="🧪")`.
- Tests `tests/test_scorecard_lab.py`: trace success, each failure reason, raw body
  kept, both paste forms; AppTest: non-admin sees only the error, admin paste run shows
  the players; source: no `save_scores`/`github_upload_image`, CSS rule present, link present.

## Piece 2: Typed reply models

The reader validates the model's reply with pydantic and reports what it dropped.

- Add `pydantic>=2` to `pyproject.toml` and `requirements.txt`; update `uv.lock`.
- In `league_scorecard.py`: `class PlayerRead(BaseModel)`: `label: str`,
  `fields: dict[str, str | int] = {}`, `hole_scores: dict[int, int] = {}`.
  `class ScorecardPlayersReply(BaseModel)`: `pars: dict[int, int] = {}`,
  `players: list[PlayerRead] = []`, `notes: list[str] = []`.
- `ScorecardPlayersReply` has one `model_validator(mode="before")` that reuses
  `coerce_par_values`, `_player_label`, `_player_fields`, `coerce_hole_scores` so the
  kept values equal today's, and appends a note per dropped item, in reply order:
  `"pars.<key>: <value!r> dropped"`, `"players[<i>]: no label, skipped"`,
  `"players[<i>].fields.<key>: <value!r> dropped"`,
  `"players[<i>].hole_scores.<key>: <value!r> dropped"` (`<i>` = position in the reply).
  A field is dropped when `normalize_field_name(key)` is not a key of the kept fields.
- `LeagueScorecardPlayersResult` gains `notes: list[str] = field(default_factory=list)`.
  `_players_result_from_body` builds the result from `ScorecardPlayersReply.model_validate`
  (players re-indexed from 0); `scorecard_player_entries` returns the same as today.
- The Lab shows the notes under the players (`st.caption` per note, or "No notes").
- Tests `tests/test_scorecard_reply_models.py`: each note kind, values equal to
  `scorecard_player_entries`/`coerce_par_values` on the same input; every existing test
  passes unchanged.

## Piece 3: JSON schema format

The players request can send a JSON schema as Ollama's `format`, chosen by a setting.

- `scorecard_players_schema() -> dict`: an object with `pars` (object, properties `"1"`..`"18"`
  integer), `players` (array of objects: `label` string required, `fields` object with
  the ten keys of `LEAGUE_SCORECARD_FIELD_KEYS` (`date`, `venue` string; the rest integer), `hole_scores` like `pars`),
  `required: ["players"]`. Every reply valid under it validates as `ScorecardPlayersReply`.
- `build_scorecard_players_payload(image_bytes, *, model, response_format="json")`:
  `"json"` sends `"format": "json"`; `"schema"` sends `scorecard_players_schema()`.
- `_scorecard_format() -> str`: `_configured_value(("OLLAMA_SCORECARD_FORMAT",))`
  lowercased; `"json"` or `"schema"`; anything else or unset is `"schema"`.
  The read and `trace_scorecard_read` use it; `trace_scorecard_read` gains
  `response_format: str | None = None` (None = the setting).
- Lab: a format radio (`schema`, `json`, default the setting) and a "Compare both"
  button that runs both traces on the same image and shows them side by side; move the
  page's trace rendering into one local function used by both. `trace_scorecard_reply` keeps `"json"`.
- Also fix the flake8 E302/E303 blank-line warnings around `trace_scorecard_read` (piece 1).
- Update `test_request_uses_the_players_prompt` to expect the schema (default) and add
  a `json` case.
  Also update `tests/test_scorecard_lab.py::test_trace_read_success_records_payload_and_trace`
  to call `trace_scorecard_read(..., response_format="json")`: it pins a `"json"` payload, and the
  default becomes the setting (`schema`). Both test files are targets of the phase that changes the default.
  Tests `tests/test_scorecard_schema_format.py`: setting values, payload
  per format, schema has holes `"1"`..`"18"`, compare runs two requests (AppTest).

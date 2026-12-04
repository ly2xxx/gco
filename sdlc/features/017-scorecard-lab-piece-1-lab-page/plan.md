<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/scorecard-lab.md#rules-for-every-piece,docs/scorecard-lab.md#facts-the-plan-must-not-guess,docs/scorecard-lab.md#piece-1@d907d67 -->
## Approach

Extract the parse half of `_read_league_scorecard_players` into `_players_result_from_body(body)`, add the frozen `ScorecardReadTrace` dataclass and two never-raising trace entry points (`trace_scorecard_read`, `trace_scorecard_reply`) plus their pytest coverage; then add the read-only admin page `pages/7_🧪_Scorecard_Lab.py` (gate → three sources → model/timeout defaults → "Read scorecard" → full trace render) with AppTest and page-source tests; then append the single sidebar-hiding CSS rule to `THEME_CSS` and the one `st.page_link(...)` call after the existing gate in `pages/6_💾_API_Data.py`. No new dependency is added (pandas, streamlit, pytest already exist), so `requirements.txt`, `pyproject.toml` and `uv.lock` are untouched.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `league_scorecard.py` has the frozen `ScorecardReadTrace` dataclass, `_players_result_from_body` (with the existing players read calling it and returning the same results and reasons as today), `trace_scorecard_read(...)` covering all current reasons while never raising and keeping the raw body (`""` when no request was made), and `trace_scorecard_reply(...)` accepting both a whole Ollama body and the model's own JSON with model `"pasted"` and elapsed `0.0`. | 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22 | Phase 1 |
| `pages/7_🧪_Scorecard_Lab.py` exists, calls config and `inject_theme(st)`, applies the API Data admin gate so non-admins see only that error and nothing else, and offers the three sources (image upload, file picked from `SCORECARD_IMAGES_DIR` sorted, pasted reply JSON) with model defaulting to `_scorecard_model()` and timeout defaulting to 120. | 1, 2, 3, 4, 5, 6 | Phase 2 |
| The Lab's read button shows the trace exactly as listed: model, format, image size, seconds, reason if any, raw body in `st.code`, then per player the label, its fields and `scorecard_verification_table` rendered as a table plus `scorecard_score_type_counts`. | 23, 24, 25, 26, 27, 28, 29, 30 | Phase 2 |
| The Lab is read-only: it never calls `save_scores`, `github_upload_image` or any other `data.py` writer, writes no file, and sets no `st.session_state` key the League page uses; `pages/3_🏆_League.py` is not edited and `league_scorecard.py`'s public names keep their signatures. | 31, 34 | Phase 2 |
| `theme.py`'s `THEME_CSS` carries the sidebar-hiding rule for the `Scorecard_Lab` link, `pages/6_💾_API_Data.py` shows the `st.page_link(..., label="Scorecard Lab", icon="🧪")` after its gate, and `tests/test_scorecard_lab.py` covers the trace success and each failure reason, the kept raw body, both paste forms, the non-admin and admin AppTest runs, and the page source checks. | 32, 33, 34 | Phase 1, Phase 2, Phase 3 |
| The existing tests still pass. | 34 | Phase 1, Phase 2, Phase 3 (each Verify block plus the final whole-suite run) |

## Phase 1: Trace entry points in `league_scorecard.py`

<!-- phase: 1 -->
<!-- targets: league_scorecard.py, tests/test_scorecard_lab.py -->
<!-- frozen: pages/3_🏆_League.py, pages/6_💾_API_Data.py, theme.py, tests/test_league_scorecard_read.py, tests/test_league_scorecard_players_read.py, tests/test_league_scorecard_wiring.py, tests/test_league_scorecard*.py, tests/test_theme_button_styles.py -->

**Goal:** `league_scorecard.py` exports a frozen `ScorecardReadTrace`, a `_players_result_from_body(body)` helper the existing players read delegates to, and two trace entry points that never raise and retain the raw body.

**Changes:**

- `league_scorecard.py`:
  - Confirm `import json` and `import time` exist in the module's import block; add either one only if it is absent. Do not reorder or remove existing imports.
  - Immediately after the existing `LeagueScorecardPlayersResult` dataclass, add:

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

  - Rewrite `_read_league_scorecard_players(image_bytes, mime_type, *, timeout_seconds)` so that the transport half stays in it and the parse half moves out. Control flow (keep every existing `_scorecard_logger()` log statement exactly where it is; do not delete logging):

    ```python
    if not image_bytes:
        return LeagueScorecardPlayersResult(players=[], unavailable_reason="empty image")
    if not normalize_mime_type(mime_type, image_bytes):
        return LeagueScorecardPlayersResult(players=[], unavailable_reason="unsupported file type")
    payload = build_scorecard_players_payload(image_bytes, model=_scorecard_model())
    try:
        body = _post_ollama_generate(payload, timeout_seconds)
    except ScorecardRequestError as exc:
        return LeagueScorecardPlayersResult(players=[], unavailable_reason=str(exc))
    except Exception:
        return LeagueScorecardPlayersResult(players=[], unavailable_reason="service error")
    return _players_result_from_body(body)
    ```

    The payload argument must keep being `build_scorecard_players_payload(...)` so `"format"` stays `"json"` (pinned by `tests/test_league_scorecard_players_read.py::test_request_uses_the_players_prompt`).

  - Add `def _players_result_from_body(body: str) -> LeagueScorecardPlayersResult:` directly above `_read_league_scorecard_players`. Its body is exactly the statements that today run from `parse_ollama_response(body)` through the final `return LeagueScorecardPlayersResult(...)`, moved verbatim (parse → `"unparseable response"`, `scorecard_player_entries` → `"no readable players"`, pars coercion → the returned result). It must reference only `body`, `parsed` (or whatever local name the moved block already uses) and module-level helpers; it must never call `_post_ollama_generate`, `normalize_mime_type`, `build_scorecard_players_payload`, or accept `image_bytes`/`mime_type`.

  - Add, immediately after `read_league_scorecard_players`:

    ```python
    def trace_scorecard_read(
        image_bytes: bytes,
        mime_type: str | None,
        *,
        model: str | None = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> ScorecardReadTrace:
        model_name = model or _scorecard_model()
        response_format = "json"
        if not image_bytes:
            return ScorecardReadTrace(
                model=model_name, response_format=response_format, image_bytes=len(image_bytes),
                elapsed_seconds=0.0, raw_body="",
                result=LeagueScorecardPlayersResult(players=[], unavailable_reason="empty image"),
            )
        if not normalize_mime_type(mime_type, image_bytes):
            return ScorecardReadTrace(
                model=model_name, response_format=response_format, image_bytes=len(image_bytes),
                elapsed_seconds=0.0, raw_body="",
                result=LeagueScorecardPlayersResult(players=[], unavailable_reason="unsupported file type"),
            )
        payload = build_scorecard_players_payload(image_bytes, model=model_name)
        response_format = str(payload["format"])
        started = time.perf_counter()
        try:
            body = _post_ollama_generate(payload, timeout_seconds)
        except ScorecardRequestError as exc:
            return ScorecardReadTrace(
                model=model_name, response_format=response_format, image_bytes=len(image_bytes),
                elapsed_seconds=time.perf_counter() - started, raw_body="",
                result=LeagueScorecardPlayersResult(players=[], unavailable_reason=str(exc)),
            )
        except Exception:
            return ScorecardReadTrace(
                model=model_name, response_format=response_format, image_bytes=len(image_bytes),
                elapsed_seconds=time.perf_counter() - started, raw_body="",
                result=LeagueScorecardPlayersResult(players=[], unavailable_reason="service error"),
            )
        elapsed = time.perf_counter() - started
        return ScorecardReadTrace(
            model=model_name, response_format=response_format, image_bytes=len(image_bytes),
            elapsed_seconds=elapsed, raw_body=body,
            result=_players_result_from_body(body),
        )


    def trace_scorecard_reply(text: str) -> ScorecardReadTrace:
        body = text
        try:
            parsed_top = json.loads(text)
        except (TypeError, ValueError):
            parsed_top = None
        if isinstance(parsed_top, dict) and "response" not in parsed_top:
            body = json.dumps({"response": text})
        return ScorecardReadTrace(
            model="pasted", response_format="json", image_bytes=0,
            elapsed_seconds=0.0, raw_body=text,
            result=_players_result_from_body(body),
        )
    ```

    Do not rename or re-sign any existing name in the module.

- `tests/test_scorecard_lab.py` (new): module docstring `"""Feature 017, piece 1: Scorecard Lab trace entry points and page."""`, imports `inspect`, `json`, `pytest`, `league_scorecard`, constant `JPEG = b"\xff\xd8\xff" + b"\x00" * 32`, and two helpers replicating the existing fixture style:

  ```python
  @pytest.fixture
  def ollama_stub(monkeypatch):
      calls = {"payloads": [], "timeouts": [], "body": ""}
      def _fake(payload, timeout_seconds):
          calls["payloads"].append(payload)
          calls["timeouts"].append(timeout_seconds)
          body = calls["body"]
          if isinstance(body, BaseException):
              raise body
          return str(body)
      monkeypatch.setattr(league_scorecard, "_post_ollama_generate", _fake)
      return calls


  def _players_body(players):
      return json.dumps({"response": json.dumps({"players": players})})
  ```

**Definition of done:**

- [ ] `tests/test_scorecard_lab.py`, `test_trace_read_success_reports_every_field`: proves spec 7, 9, 10 (and 8 with an explicit model). Stub body `_players_body([{"label": "Neo", "fields": {"net": 2, "birdies": 3}}, {"label": "刘北南", "fields": {"gross": 80}}])`; call `league_scorecard.trace_scorecard_read(JPEG, "image/jpeg", model="lab-model", timeout_seconds=5.0)`. Assert `trace.result.unavailable_reason is None`, `[p.label for p in trace.result.players] == ["Neo", "刘北南"]`, `trace.result.players[0].found_fields == {"net": 2, "birdies": 3}`, `trace.model == "lab-model"`, `trace.response_format == "json"`, `trace.image_bytes == len(JPEG)`, `isinstance(trace.elapsed_seconds, float) and trace.elapsed_seconds >= 0`, `trace.raw_body == ollama_stub["body"]`, `ollama_stub["payloads"][0]["format"] == "json"`, `ollama_stub["timeouts"] == [5.0]`. No cleanup needed: the fixture is `monkeypatch`-scoped and no process is started.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_read_model_argument_and_default`: proves spec 8 default. `monkeypatch.setattr(league_scorecard, "_scorecard_model", lambda: "stub:1b")`, stub body `_players_body([{"label": "Neo", "fields": {"net": 2}}])`, call without `model`; assert `trace.model == "stub:1b"`; call with `model="explicit"`; assert `trace.model == "explicit"`.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_read_empty_image_skips_the_request`: proves spec 11. `trace_scorecard_read(b"", "image/jpeg")`; assert `trace.result.unavailable_reason == "empty image"`, `trace.result.players == []`, `trace.raw_body == ""`, `ollama_stub["payloads"] == []`.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_read_unsupported_file_type_skips_the_request`: proves spec 12. `trace_scorecard_read(b"not an image", "text/plain")`; assert reason `"unsupported file type"`, `raw_body == ""`, `ollama_stub["payloads"] == []`.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_read_keeps_the_request_error_text`: proves spec 13. `@pytest.mark.parametrize("text", ["http 500", "timeout", "network error"])`; set `ollama_stub["body"] = league_scorecard.ScorecardRequestError(text)`; assert the call returns (no raise), `trace.result.unavailable_reason == text`, `trace.raw_body == ""`, `trace.result.players == []`.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_read_unexpected_error_becomes_service_error`: proves spec 14. `ollama_stub["body"] = RuntimeError("boom")`; assert reason `"service error"`, `raw_body == ""`.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_read_keeps_an_unparseable_body`: proves spec 15. `ollama_stub["body"] = "not json"`; assert reason `"unparseable response"`, `trace.raw_body == "not json"`.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_read_reports_no_readable_players`: proves spec 16. `ollama_stub["body"] = _players_body([])`; assert reason `"no readable players"`, `trace.raw_body == ollama_stub["body"]` (exact string equality), `trace.result.players == []`.
- [ ] `tests/test_scorecard_lab.py`, `test_players_result_from_body_matches_the_read`: proves spec 17 without guessing the reply's pars key. For each body in `(_players_body([{"label": "Neo", "fields": {"net": 2}}]), _players_body([]), "not json")`: set `ollama_stub["body"] = body`, compute `read_result = league_scorecard._read_league_scorecard_players(JPEG, "image/jpeg", timeout_seconds=5.0)`, `from_body = league_scorecard._players_result_from_body(body)`; assert `from_body.players == read_result.players`, `from_body.pars == read_result.pars`, `from_body.unavailable_reason == read_result.unavailable_reason`, and `isinstance(from_body.pars, dict)`. For the first body additionally assert `[p.label for p in from_body.players] == ["Neo"]` and `from_body.players[0].found_fields == {"net": 2}`; for the second `unavailable_reason == "no readable players"`; for the third `"unparseable response"`.
- [ ] `tests/test_scorecard_lab.py`, `test_read_uses_players_result_from_body`: proves spec 18. `sentinel = league_scorecard.LeagueScorecardPlayersResult(players=[], unavailable_reason="sentinel")`; `monkeypatch.setattr(league_scorecard, "_players_result_from_body", lambda body: sentinel)`; `ollama_stub["body"] = _players_body([{"label": "Neo", "fields": {"net": 2}}])`; assert `league_scorecard._read_league_scorecard_players(JPEG, "image/jpeg", timeout_seconds=5.0) is sentinel`.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_reply_accepts_a_whole_ollama_body`: proves spec 19. `text = _players_body([{"label": "Neo", "fields": {"net": 2}}])`; `trace = league_scorecard.trace_scorecard_reply(text)`; assert `[p.label for p in trace.result.players] == ["Neo"]`, `trace.result.unavailable_reason is None`, `trace.model == "pasted"`, `trace.elapsed_seconds == 0.0`, `trace.image_bytes == 0`, `trace.raw_body == text`, `ollama_stub["payloads"] == []`.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_reply_accepts_the_models_own_json`: proves spec 20. `own = json.dumps({"players": [{"label": "Neo", "fields": {"net": 2}}]})`; assert `league_scorecard.trace_scorecard_reply(own).result.players == league_scorecard.trace_scorecard_reply(json.dumps({"response": own})).result.players` and that those players have label `"Neo"`, `found_fields == {"net": 2}`, reason `None`.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_reply_unparseable_text`: proves spec 21. `@pytest.mark.parametrize("text", ["", "not json"])`; assert `unavailable_reason == "unparseable response"` and `raw_body == text`, no raise.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_reply_without_players`: proves spec 22. `@pytest.mark.parametrize("text", [json.dumps({"players": []}), json.dumps({"foo": 1})])`; assert `unavailable_reason == "no readable players"`, `raw_body == text`, `players == []`.
- [ ] `tests/test_scorecard_lab.py`, `test_public_players_read_signature_unchanged`: proves the "public names keep their signatures" clause. `sig = inspect.signature(league_scorecard.read_league_scorecard_players)`; assert `list(sig.parameters) == ["image_bytes", "mime_type", "timeout_seconds"]`, `sig.parameters["timeout_seconds"].kind is inspect.Parameter.KEYWORD_ONLY`, `sig.parameters["timeout_seconds"].default == league_scorecard.DEFAULT_TIMEOUT_SECONDS`.

**Verify:**
```bash
python -m pytest tests/test_scorecard_lab.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: The read-only Scorecard Lab page

<!-- phase: 2 -->
<!-- targets: pages/7_🧪_Scorecard_Lab.py, tests/test_scorecard_lab.py -->
<!-- frozen: league_scorecard.py, pages/3_🏆_League.py, pages/6_💾_API_Data.py, theme.py, tests/test_league_scorecard_read.py, tests/test_league_scorecard_players_read.py, tests/test_league_scorecard_wiring.py, tests/test_league_scorecard*.py, tests/test_theme_button_styles.py -->

**Goal:** an admin visiting the new Lab page sees the three sources with model/timeout defaults and, after clicking "Read scorecard", the complete trace for the pasted or read scorecard, while a non-admin sees only the unauthorized error.

**Changes:**

- `pages/7_🧪_Scorecard_Lab.py` (new). Exact content, in this order (nothing before `st.set_page_config`):

  ```python
  """Scorecard Lab: read-only admin view of a multi-player scorecard read trace."""
  from pathlib import Path

  import pandas as pd
  import streamlit as st

  from auth import is_admin_user
  from league_scorecard import (
      DEFAULT_TIMEOUT_SECONDS,
      SCORECARD_IMAGES_DIR,
      _scorecard_model,
      scorecard_score_type_counts,
      scorecard_verification_table,
      trace_scorecard_read,
      trace_scorecard_reply,
  )
  from theme import inject_theme

  st.set_page_config(page_title="Scorecard Lab", page_icon="🧪", layout="wide")
  inject_theme(st)

  if not is_admin_user():
      st.error("Unauthorized: You need admin privileges to access this page.")
      st.stop()

  st.title("🧪 Scorecard Lab")

  SOURCE_UPLOAD = "Upload an image"
  SOURCE_FILE = "Pick a saved scorecard"
  SOURCE_PASTE = "Paste reply JSON"

  source = st.radio("Source", (SOURCE_UPLOAD, SOURCE_FILE, SOURCE_PASTE))
  model = st.text_input("Model", value=_scorecard_model())
  timeout = st.number_input(
      "Timeout (seconds)", min_value=1.0, value=float(DEFAULT_TIMEOUT_SECONDS), step=1.0
  )

  image_bytes = b""
  mime_type = None
  pasted = ""

  if source == SOURCE_UPLOAD:
      uploaded = st.file_uploader("Scorecard image", type=["png", "jpg", "jpeg", "webp"])
      if uploaded is not None:
          image_bytes = uploaded.getvalue()
          mime_type = uploaded.type
  elif source == SOURCE_FILE:
      folder = Path(SCORECARD_IMAGES_DIR)
      names = sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []
      if names:
          picked = st.selectbox("Scorecard file", names)
          image_bytes = (folder / picked).read_bytes()
      else:
          st.info(f"No scorecard images found in {SCORECARD_IMAGES_DIR}.")
  else:
      pasted = st.text_area("Pasted reply JSON", height=240)

  if st.button("Read scorecard"):
      if source == SOURCE_PASTE:
          trace = trace_scorecard_reply(pasted)
      else:
          trace = trace_scorecard_read(
              image_bytes, mime_type, model=model or None, timeout_seconds=float(timeout)
          )

      st.markdown(f"**model:** `{trace.model}`")
      st.markdown(f"**format:** `{trace.response_format}`")
      st.markdown(f"**image bytes:** {trace.image_bytes}")
      st.markdown(f"**seconds:** {trace.elapsed_seconds}")
      if trace.result.unavailable_reason is not None:
          st.error(trace.result.unavailable_reason)
      st.code(trace.raw_body, language="json")
      for player in trace.result.players:
          st.subheader(player.label)
          st.markdown(f"**found fields:** `{player.found_fields}`")
          st.dataframe(
              pd.DataFrame(scorecard_verification_table(trace.result.pars, player.hole_scores))
          )
          counts = scorecard_score_type_counts(trace.result.pars, player.hole_scores)
          if counts is not None:
              st.markdown(f"**score types:** `{counts}`")
  ```

  Constraints this file must respect (checked by source tests): no `import data`/`from data`, none of `save_scores`, `save_events`, `save_announcements`, `save_cup`, `save_outing`, `save_to_backup`, `github_upload_image`, `github_push_state`, `github_push_backup`, `import_app_state`, `_schedule_github_push`; no `session_state`; no `write_text`, `write_bytes`, `.write(`. The only file access is `Path(...).iterdir()` and `Path(...).read_bytes()`.

- `tests/test_scorecard_lab.py`: append AppTest coverage. Add imports `from streamlit.testing.v1 import AppTest` and add helpers:

  ```python
  LAB_PAGE = "pages/7_🧪_Scorecard_Lab.py"
  UNAUTHORIZED = "Unauthorized: You need admin privileges to access this page."


  @pytest.fixture
  def lab_cwd(tmp_path, monkeypatch):
      monkeypatch.chdir(tmp_path)
      return tmp_path


  def _admin_lab(monkeypatch, lab_cwd):
      monkeypatch.delenv("OLLAMA_SCORECARD_MODEL", raising=False)
      monkeypatch.delenv("OLLAMA_MODEL", raising=False)
      at = AppTest.from_file(LAB_PAGE)
      at.secrets["ADMIN_TOKEN"] = "test-token"
      at.query_params["admin"] = "test-token"
      at.run()
      return at


  def _fabricated_trace():
      result = league_scorecard.LeagueScorecardPlayersResult(
          players=[
              league_scorecard.ScorecardPlayerEntry(
                  index=0, label="Neo", found_fields={"net": 2, "birdies": 3},
                  hole_scores={1: 4, 2: 5},
              )
          ],
          unavailable_reason=None,
          pars={1: 4, 2: 5},
      )
      return league_scorecard.ScorecardReadTrace(
          model="pasted", response_format="json", image_bytes=0, elapsed_seconds=0.0,
          raw_body='{"players": [{"label": "Neo"}]}', result=result,
      )
  ```

  Use `monkeypatch.chdir` only through the `lab_cwd` fixture so the working directory is restored per test. Every AppTest run is in-process; no server or thread is started, so no teardown beyond the fixtures is needed.

**Definition of done:**

- [ ] `tests/test_scorecard_lab.py`, `test_non_admin_sees_only_the_unauthorized_error`: proves spec 1. `at = AppTest.from_file(LAB_PAGE)` with **no** `at.secrets` and no query params, `at.run()`; assert `len(at.error) == 1`, `at.error[0].value == UNAUTHORIZED`, `at.radio == []`, `at.text_input == []`, `at.number_input == []`, `at.text_area == []`, `at.selectbox == []`, `at.button == []`, `at.code == []`, `at.dataframe == []`, `at.subheader == []`, `at.title == []`, and `at.exception == []`.
- [ ] `tests/test_scorecard_lab.py`, `test_admin_sees_the_three_sources`: proves spec 2. `at = _admin_lab(monkeypatch, lab_cwd)`; assert `list(at.radio[0].options) == ["Upload an image", "Pick a saved scorecard", "Paste reply JSON"]` and `at.radio[0].value == "Upload an image"`.
- [ ] `tests/test_scorecard_lab.py`, `test_admin_defaults_to_the_configured_model`: proves spec 3. In the same admin run assert `next(w for w in at.text_input if w.label == "Model").value == "glm-5.3-flash:cloud"` (the `_scorecard_model()` default with no env vars and no secrets beyond `ADMIN_TOKEN`).
- [ ] `tests/test_scorecard_lab.py`, `test_admin_defaults_the_timeout_to_120`: proves spec 4. Assert `next(w for w in at.number_input if w.label == "Timeout (seconds)").value == 120`.
- [ ] `tests/test_scorecard_lab.py`, `test_saved_scorecards_are_listed_sorted`: proves spec 5. In `lab_cwd` create `scorecard_images/` and write `b.jpg`, `a.jpg`, `z.png` into it (test-created fixtures in `tmp_path`); `at = _admin_lab(...)`; `at.radio[0].set_value("Pick a saved scorecard").run()`; assert `list(at.selectbox[0].options) == ["a.jpg", "b.jpg", "z.png"]` and `at.selectbox[0].value == "a.jpg"`.
- [ ] `tests/test_scorecard_lab.py`, `test_missing_images_folder_renders_without_raising`: proves spec 6. `lab_cwd` has no `scorecard_images/`; `at = _admin_lab(...)`; `at.radio[0].set_value("Pick a saved scorecard").run()`; assert `at.exception == []`, `at.selectbox == []`, `len(at.radio[0].options) == 3`, and that switching to `"Paste reply JSON"` then `.run()` yields `len(at.text_area) == 1`.
- [ ] `tests/test_scorecard_lab.py`, `test_admin_paste_run_shows_the_parsed_players`: proves spec 23 (real trace, no monkeypatch of the trace function). `at = _admin_lab(...)`; `at.radio[0].set_value("Paste reply JSON").run()`; `at.text_area[0].set_value(json.dumps({"players": [{"label": "Neo", "fields": {"net": 2}}]})).run()`; `at.button[0].click(); at.run()`; assert `[s.value for s in at.subheader] == ["Neo"]`, `at.error == []`, `at.exception == []`, and some `at.markdown` value contains `"found fields"` and `"net"`.
- [ ] `tests/test_scorecard_lab.py`, `test_pasted_trace_is_labelled_pasted_with_zero_seconds`: proves spec 30. Same paste interaction but set `at.text_input` labelled `"Model"` to `"some-other-model"` and the `"Timeout (seconds)"` input to `7` before clicking; assert the rendered markdown contains `"pasted"` and the seconds line renders `0.0` (i.e. `any("**model:** `pasted`" in m.value for m in at.markdown)` and `any("**seconds:** 0.0" in m.value for m in at.markdown)`).
- [ ] `tests/test_scorecard_lab.py`, `test_trace_panel_shows_every_trace_field`: proves spec 24, 26, 27. `trace = _fabricated_trace()`; `monkeypatch.setattr(league_scorecard, "trace_scorecard_reply", lambda text: trace)`; run the paste interaction; assert `len(at.markdown)` values contain `"**model:** `pasted`"`, `"**format:** `json`"`, `"**image bytes:** 0"`, `"**seconds:** 0.0"`, `at.code[0].value == trace.raw_body`, `at.code[0].language == "json"`, `[s.value for s in at.subheader] == ["Neo"]`, and some markdown value contains `"{'net': 2, 'birdies': 3}"`.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_panel_shows_the_failure_reason_only_when_present`: proves spec 25. First run the success trace (`_fabricated_trace()`) and assert `at.error == []`. Then monkeypatch a failing trace whose `result.unavailable_reason == "timeout"` (players `[]`, `raw_body == ""`), run the paste interaction, and assert `[e.value for e in at.error] == ["timeout"]` and `at.subheader == []`.
- [ ] `tests/test_scorecard_lab.py`, `test_trace_panel_renders_the_verification_table_and_counts`: proves spec 28, 29. Record calls: `table_calls = []`, `count_calls = []`; `monkeypatch.setattr(league_scorecard, "scorecard_verification_table", lambda pars, holes: (table_calls.append((pars, holes)), {"Par": [4, 5], "Score": [4, 5]})[1])` and `monkeypatch.setattr(league_scorecard, "scorecard_score_type_counts", lambda pars, holes: (count_calls.append((pars, holes)), {"eagle": 0, "birdie": 0, "par": 2})[1])`; monkeypatch `trace_scorecard_reply` to return `_fabricated_trace()`; run the paste interaction; assert `table_calls == [({1: 4, 2: 5}, {1: 4, 2: 5})]`, `count_calls == [({1: 4, 2: 5}, {1: 4, 2: 5})]`, `len(at.dataframe) == 1`, `at.dataframe[0].value.to_dict("list") == {"Par": [4, 5], "Score": [4, 5]}`, and some markdown value contains `"score types"` and `"par"`.
- [ ] `tests/test_scorecard_lab.py`, `test_lab_page_source_is_read_only`: proves spec 31. `source = Path(LAB_PAGE).read_text(encoding="utf-8")`; assert `"session_state" not in source`, `"import data" not in source`, `"from data" not in source`, `"write_text" not in source`, `"write_bytes" not in source`, `".write(" not in source`, and none of `"save_scores"`, `"save_events"`, `"save_announcements"`, `"save_cup"`, `"save_outing"`, `"save_to_backup"`, `"github_upload_image"`, `"github_push_state"`, `"github_push_backup"`, `"import_app_state"`, `"_schedule_github_push"` appear in `source`.

**Verify:**
```bash
python -m pytest tests/test_scorecard_lab.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Hidden sidebar link and the API Data page link

<!-- phase: 3 -->
<!-- targets: theme.py, pages/6_💾_API_Data.py, tests/test_scorecard_lab.py -->
<!-- frozen: league_scorecard.py, pages/3_🏆_League.py, pages/7_🧪_Scorecard_Lab.py, tests/test_league_scorecard_read.py, tests/test_league_scorecard_players_read.py, tests/test_league_scorecard_wiring.py, tests/test_league_scorecard*.py, tests/test_theme_button_styles.py -->

**Goal:** `THEME_CSS` contains the exact sidebar-hiding rule for the Lab link, and the API Data page shows the Scorecard Lab `st.page_link` only after its admin gate.

**Changes:**

- `theme.py`: insert, on its own line immediately before the closing `</style>` of the `THEME_CSS` string literal, exactly:

  ```css
  [data-testid="stSidebarNav"] li:has(a[href*="Scorecard_Lab"]) { display: none; }
  ```

  Change nothing else in `THEME_CSS` and nothing in `inject_theme`, `hero`, `section`, `flash`, `show_flash`, `sync_status`.
- `pages/6_💾_API_Data.py`: immediately after the existing admin gate block (`if not is_admin_user(): ... st.stop()`), insert exactly:

  ```python
  st.page_link("pages/7_🧪_Scorecard_Lab.py", label="Scorecard Lab", icon="🧪")
  ```

  Change nothing else on that page.
- `tests/test_scorecard_lab.py`: append the two source-level tests below.

**Definition of done:**

- [ ] `tests/test_scorecard_lab.py`, `test_theme_css_hides_the_lab_sidebar_link`: proves spec 32. `rule = '[data-testid="stSidebarNav"] li:has(a[href*="Scorecard_Lab"]) { display: none; }'`; `import theme`; assert `rule in theme.THEME_CSS` and `theme.THEME_CSS.count(rule) == 1` and `theme.THEME_CSS.rstrip().endswith("</style>")`.
- [ ] `tests/test_scorecard_lab.py`, `test_api_data_page_links_to_the_lab_after_the_gate`: proves spec 33. Read `Path("pages/6_💾_API_Data.py").read_text(encoding="utf-8")`; `link = 'st.page_link("pages/7_🧪_Scorecard_Lab.py", label="Scorecard Lab", icon="🧪")'`; assert `link in source`, `'st.error("Unauthorized: You need admin privileges to access this page.")' in source`, and `source.index(link) > source.index("if not is_admin_user():")`.

**Verify:**
```bash
python -m pytest tests/test_scorecard_lab.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks

- **The `_read_league_scorecard_players` refactor changes parse output or drops a log line.** Caught by Phase 1's `test_players_result_from_body_matches_the_read` (compares the helper with the read for the same body) and, at final verification, by the frozen `tests/test_league_scorecard_players_read.py` and `tests/test_league_scorecard_read.py`.
- **`trace_scorecard_read` diverges from the read's reason ordering (empty image before mime check).** Caught by Phase 1's empty-image and unsupported-file tests (both assert `_post_ollama_generate` was never called).
- **The reply wrapper mis-detects a whole Ollama body.** Caught by Phase 1's two paste-form tests, which compare the parsed players of `json.dumps({"players": ...})` with `json.dumps({"response": ...})`.
- **AppTest does not see monkeypatched `league_scorecard` attributes** because the page bound the names at import. The page script is re-executed on each `at.run()`, so `from league_scorecard import ...` re-reads the patched attributes; if it does not, Phase 2's display tests fail immediately.
- **A non-admin still sees Lab widgets** because something is rendered before the gate. Caught by Phase 2's `test_non_admin_sees_only_the_unauthorized_error`, which asserts every widget list is empty.
- **The new file under `pages/` changes the auto-built sidebar for everyone before Phase 3 hides it.** The gate is the access control and is proven by Phase 2; any existing test that counts pages would fail in Phase 2 and again at final verification.
- **`tests/test_theme_button_styles.py` might pin the whole `THEME_CSS` string**, in which case appending the rule breaks it. Caught by Phase 3's Verify block (the file is frozen, so the failure means the plan needs revising, not the test).
- **`st.page_link` to a page path that does not exist** would raise on the API Data page. Avoided by ordering: the Lab page exists from Phase 2, the link is added in Phase 3.
- **The directory-source tests depend on `SCORECARD_IMAGES_DIR` being relative** (`"scorecard_images"`). They use `monkeypatch.chdir(tmp_path)` so the repository folder is never listed and the working directory is restored per test; `test_missing_images_folder_renders_without_raising` would fail if the constant were ever made absolute.
- **`elapsed_seconds` could be reported as an int** on a very fast path. `time.perf_counter()` differences are always floats, and Phase 1 asserts `isinstance(..., float)`.

## Open questions

- `response_format` for paste traces and no-request read traces is not pinned by the spec; assumed `"json"` everywhere (spec open question, and the payload always sets `"format": "json"`). Phase 1 tests assert `"json"` on the success and paste paths only.
- `trace_scorecard_reply`'s `image_bytes` and `raw_body` are not pinned; assumed `0` and `text`. Phase 1's paste tests assert both.
- `elapsed_seconds` for read traces where no request is made is not pinned; assumed `0.0`.
- The exact widget labels/keys are not pinned. The plan fixes them as `"Source"`, `"Model"`, `"Timeout (seconds)"`, `"Scorecard image"`, `"Scorecard file"`, `"Pasted reply JSON"`, `"Read scorecard"` (plain widgets, no `st.form`, no explicit keys); tests look widgets up by these labels.
- Where the parsed payload keeps card-level pars is not shown in the facts. Phase 1 therefore avoids asserting a fabricated pars value and instead compares `_players_result_from_body(body)` with `_read_league_scorecard_players(...)` for the same body; the display test injects a fabricated trace with explicit `pars={1: 4, 2: 5}`.
- `scorecard_score_type_counts` returning `None` is not pinned; assumed the page renders no counts section for that player. Not separately tested because a `None`-returning fixture would only re-prove the `if counts is not None` guard already exercised by the non-`None` case.
- The League page's session-state keys are not enumerated. The page sets no `st.session_state` at all, and Phase 2's source test asserts the string never appears in the Lab page.
- "Existing tests still pass" is proved only when the final whole-suite run executes (`python -m pytest -q && behave --format progress`), not by any single Phase Verify block.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/017-scorecard-lab-piece-1-lab-page/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/017-scorecard-lab-piece-1-lab-page`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.


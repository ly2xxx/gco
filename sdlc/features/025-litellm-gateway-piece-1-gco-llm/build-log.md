# Build log: 025-litellm-gateway-piece-1-gco-llm

## Phase 1: Add cached LLM route decision

- Files: `llm_route.py`, `tests/test_llm_route.py`. PR #134.
- Verify: `python -m pytest tests/test_llm_route.py -v` → 13 passed.
- Deviations:
  - `streamlit` is imported lazily inside `_secrets()` (as `league_scorecard._configured_value` does), not at module level, so importing `llm_route` from `league_scorecard` keeps that module free of a top-level streamlit import; tests patch `llm_route._secrets` instead of `llm_route.st.secrets`.
  - `KUBERNETES_SERVICE_HOST` is read from the environment only (Kubernetes sets it; it is never a secret).
  - `LITELLM_UNAVAILABLE` is a module constant; the health check also treats `ValueError` (bad URL) as unavailable; extra tests for a key from secrets, an HTTP error, a trailing `/` and an unknown model kind.

## Phase 2: Route scorecard reads through LiteLLM

- Files: `league_scorecard.py`, `tests/test_llm_route_scorecard.py`. PR #135.
- Verify: `python -m pytest tests/test_llm_route_scorecard.py -v` → 16 passed; whole suite 486 passed.
- Deviations:
  - The plan put the trace route in `read_league_scorecard`; traces are built in `trace_scorecard_read`, so the route is recorded there (`trace(...)` passes it).
  - Tests set `OLLAMA_SCORECARD_MODEL` in the environment (league_scorecard has no `st` attribute to patch), use a real PNG for the sniffed type, check a `URLError` wrapping a timeout maps to `timeout`, and that a LiteLLM reply parses with `_players_result_from_body` like an Ollama reply.
  - The existing direct request block is unchanged; the two new branches run before it.

## Phase 3: Route season summaries through LiteLLM

- Files: `ai_summary.py`, `tests/test_llm_route_summary.py`. PR #136.
- Verify: `python -m pytest tests/test_llm_route_summary.py -v` → 7 passed; whole suite passed.
- Deviations: error tests also cover an unparseable and an empty reply.

## Phase 4: Add LiteLLM marker to Scorecard Lab caption

- Files: `league_scorecard.py`, `pages/7_🧪_Scorecard_Lab.py`, `tests/test_scorecard_lab_litellm_caption.py`. PR #137.
- Verify: `python -m pytest tests/test_scorecard_lab_litellm_caption.py -v` → 4 passed; whole suite 490 passed; full feature verification against `epic/litellm-gateway` PASSED (pytest and behave).
- Deviations: added `test_hosted_read_goes_straight_to_ollama`: with no `LITELLM_*` settings (Community Cloud), a whole `trace_scorecard_read` makes exactly one request, to `OLLAMA_GENERATE_URL` with the Ollama key, no health check and no DNS lookup, and the caption has no LiteLLM marker.
- Not testable here: a read through a real LiteLLM gateway (pieces 3–4 deploy it; the spike already ran the same request shape against LiteLLM 1.112.2).

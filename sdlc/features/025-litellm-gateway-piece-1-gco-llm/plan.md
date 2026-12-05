<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/litellm-gateway.md#rules-for-every-piece,docs/litellm-gateway.md#facts-the-plan-must-not-guess,docs/litellm-gateway.md#piece-1@99f67b2 -->
## Approach
Add a cached `llm_route.py` decision module, then use it behind the existing scorecard and summary seams so direct Ollama behaviour is untouched unless a reachable LiteLLM route is selected; finish by recording the route on scorecard traces and adding the conditional Lab caption suffix.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| With no `LITELLM_API_KEY`, every AI call takes today's direct Ollama path and no network or DNS lookup is made to choose it. | 1, 2 | Phase 1 |
| When a key exists, the base URL is `LITELLM_BASE_URL`, or the in-cluster default only when `KUBERNETES_SERVICE_HOST` is set; a 1-second `GET <base>/health/liveliness` answers to select LiteLLM, otherwise the route is direct with reason "LiteLLM unavailable", and the decision is cached for 60 s. | 3, 4, 5, 6, 7, 8, 9, 10, 11, 12 | Phase 1 |
| On the LiteLLM route, a scorecard read sends the image and response format in OpenAI chat format to `<base>/v1/chat/completions` with the bearer key and returns the model's content to callers in the same `{"response": ..., "done": true}` shape, raising the same `ScorecardRequestError` messages on failure. | 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 26, 27 | Phase 2 |
| On the LiteLLM route, an AI summary request uses OpenAI chat format and reads `choices[0].message.content`; the direct route keeps returning what it returns today. | 23, 24, 25 | Phase 3 |
| The Scorecard Lab caption adds ` · via LiteLLM` only for LiteLLM traces; direct captions are unchanged. | 28, 29 | Phase 4 |
| The existing tests still pass. | 30 | All phases |

## Phase 1: Add cached LLM route decision
<!-- phase: 1 -->
<!-- targets: llm_route.py, tests/test_llm_route.py -->
<!-- frozen: ai_summary.py, league_scorecard.py, pages/7_🧪_Scorecard_Lab.py, tests/test_ai_*.py, tests/test_league_scorecard_*.py, tests/test_scorecard_lab.py -->

**Goal:** `llm_route.current_route()` returns the correct cached `LlmRoute` without making any network or DNS call when no key is configured.

**Changes:**
- `llm_route.py`: create the module with:
  - Imports: `from __future__ import annotations`, `import os`, `import socket`, `import time`, `import urllib.error`, `import urllib.request`, `from dataclasses import dataclass`, `from typing import Sequence`, `import streamlit as st`.
  - Constants: `DEFAULT_LITELLM_BASE_URL: str = "http://litellm.llm.svc.cluster.local:4000"`, `_CACHE_TTL_SECONDS: float = 60.0`, `_HEALTH_PATH: str = "/health/liveliness"`.
  - `@dataclass(frozen=True)` class `LlmRoute` with fields exactly `kind: str`, `base_url: str | None = None`, `api_key: str | None = None`, `reason: str = ""`.
  - Module cache globals `_cached_route: LlmRoute | None = None`, `_cached_at: float | None = None`.
  - Private `_configured_value(names: Sequence[str]) -> str | None`: check `os.environ.get(name)` first for each name, treating missing or whitespace-only as absent; then try `st.secrets.get(name, "")` inside `try/except Exception`; return stripped non-blank string or `None`.
  - Private `_resolve_base_url() -> str | None`: return `_configured_value(["LITELLM_BASE_URL"])` with `.rstrip("/")` when non-blank; else return `DEFAULT_LITELLM_BASE_URL` when `_configured_value(["KUBERNETES_SERVICE_HOST"])` is non-blank; else `None`. No network call here.
  - Private `_health_check(base_url: str) -> bool`: build `urllib.request.Request(base_url.rstrip("/") + _HEALTH_PATH, method="GET")`; call `urllib.request.urlopen(request, timeout=1.0)`; read `int(getattr(response, "status", 200))`; return `status == 200`. Catch `urllib.error.HTTPError` as unavailable. Catch `(TimeoutError, socket.timeout, urllib.error.URLError, OSError)` as unavailable.
  - `current_route() -> LlmRoute`: first return cached route only when `_cached_route is not None` and `time.monotonic() - _cached_at < _CACHE_TTL_SECONDS`. Then set `api_key = _configured_value(["LITELLM_API_KEY"])`. If absent/blank, route is `LlmRoute(kind="direct")` with no base URL resolution and no health call. Else resolve `base_url`; if `None`, route is `LlmRoute(kind="direct")` with `reason=""` and no HTTP call. Else call `_health_check(base_url)`: success gives `LlmRoute(kind="litellm", base_url=base_url, api_key=api_key, reason="")`; failure gives `LlmRoute(kind="direct", reason="LiteLLM unavailable")`. Cache the returned route with `time.monotonic()`.
  - `reset_route_cache() -> None`: set `_cached_route = None` and `_cached_at = None`.
  - `litellm_model(kind: str) -> str`: `kind == "scorecard"` returns `_configured_value(["LITELLM_SCORECARD_MODEL"]) or "scorecard-vision"`; `kind == "summary"` returns `_configured_value(["LITELLM_SUMMARY_MODEL"]) or "summary"`; otherwise raise `ValueError(f"unknown LiteLLM model kind: {kind}")`.

**Definition of done:**
- [ ] `tests/test_llm_route.py`, test `test_no_key_returns_direct_without_network_or_dns`: clear `LITELLM_API_KEY` from `os.environ`, set `monkeypatch.setattr(llm_route.st, "secrets", {}, raising=False)`, patch `llm_route.urllib.request.urlopen` and `socket.getaddrinfo` with `Mock`, call `llm_route.current_route()`, assert `route.kind == "direct"`, `route.base_url is None`, `route.api_key is None`, and both mocks were not called. Autouse fixture calls `llm_route.reset_route_cache()` before and after each test.
- [ ] `tests/test_llm_route.py`, test `test_blank_key_returns_direct_without_http_or_dns`: set `LITELLM_API_KEY="   "`, patch the same mocks, assert direct and no calls.
- [ ] `tests/test_llm_route.py`, test `test_configured_base_url_and_health_200_select_litellm`: set `LITELLM_API_KEY="sk-test"` and `LITELLM_BASE_URL="http://litellm.example:4000"`, patch `urlopen` to return a fake context-manager response with `status = 200`, assert route is `LlmRoute(kind="litellm", base_url="http://litellm.example:4000", api_key="sk-test", reason="")`, assert the request URL is exactly `http://litellm.example:4000/health/liveliness`, method `GET`, and `timeout == 1.0`.
- [ ] `tests/test_llm_route.py`, test `test_kubernetes_default_base_url_used_when_base_url_missing`: set key, delete `LITELLM_BASE_URL`, set `KUBERNETES_SERVICE_HOST="10.0.0.1"`, health returns 200, assert `route.base_url == llm_route.DEFAULT_LITELLM_BASE_URL`.
- [ ] `tests/test_llm_route.py`, test `test_key_without_base_url_or_kubernetes_returns_direct_without_http`: set key, delete base URL and `KUBERNETES_SERVICE_HOST`, patch `urlopen`, assert direct and `urlopen` not called.
- [ ] `tests/test_llm_route.py`, test `test_health_non_200_returns_direct_unavailable`: key and base URL set, fake response `status = 503`, assert `route.kind == "direct"` and `route.reason == "LiteLLM unavailable"`.
- [ ] `tests/test_llm_route.py`, test `test_health_timeout_and_url_error_return_direct_unavailable`: parametrize side effects `TimeoutError("slow")`, `urllib.error.URLError("down")`, and `ConnectionError("refused")`, assert direct reason `"LiteLLM unavailable"`.
- [ ] `tests/test_llm_route.py`, test `test_route_cache_60_seconds_and_reset`: patch `llm_route.time.monotonic` with a mutable clock, health 200 and `urlopen` call count 1; at `now + 59.9` assert same object and still 1 call; at `now + 60.0` assert second call; then `llm_route.reset_route_cache()` and call again, assert third call.
- [ ] `tests/test_llm_route.py`, test `test_litellm_model_aliases`: set env `LITELLM_SCORECARD_MODEL` and `LITELLM_SUMMARY_MODEL`, assert `litellm_model("scorecard")` and `litellm_model("summary")`; with env absent and secrets empty assert defaults `"scorecard-vision"` and `"summary"`.

**Verify:**
```bash
python -m pytest tests/test_llm_route.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Route scorecard reads through LiteLLM
<!-- phase: 2 -->
<!-- targets: league_scorecard.py, tests/test_llm_route_scorecard.py -->
<!-- frozen: ai_summary.py, pages/7_🧪_Scorecard_Lab.py, tests/test_llm_route.py, tests/test_league_scorecard_*.py, tests/test_scorecard_lab.py -->

**Goal:** Scorecard reads use the OpenAI chat request and existing error strings on the LiteLLM route, while the direct route remains byte-for-byte equivalent and traces record the selected route.

**Changes:**
- `league_scorecard.py`:
  - Add imports `base64`, `socket`, `urllib.error`, `urllib.request`, and `from llm_route import LlmRoute, current_route, litellm_model`.
  - Add `route: str = "direct"` as the last field of frozen dataclass `ScorecardReadTrace`; leave all existing fields and order unchanged.
  - Update `_scorecard_model() -> str`: call `current_route()`; if `route.kind == "litellm"` return `litellm_model("scorecard")`; otherwise keep the existing direct fallback exactly `OLLAMA_SCORECARD_MODEL`, then `OLLAMA_MODEL`, then `"glm-5.3-flash:cloud"`.
  - Add private helper `_payload_image_base64(payload: dict[str, Any]) -> str`: if `payload.get("images")` is a list or tuple, return `str(images[0])` when non-empty else `""`; otherwise return `str(images or "")`.
  - Add private helper `_post_litellm_scorecard(payload: dict[str, Any], route: LlmRoute, timeout_seconds: float) -> str`:
    - Extract `image_b64`, decode with `base64.b64decode(image_b64, validate=False)` inside `try/except Exception`, and use `normalize_mime_type(None, image_bytes) or "image/jpeg"`.
    - Build `response_format`: if `payload.get("format")` is a `dict`, use `{"type": "json_schema", "json_schema": {"name": "scorecard_players", "schema": payload["format"]}}`; otherwise use `{"type": "json_object"}`.
    - Build body exactly `{"model": payload["model"], "stream": False, "messages": [{"role": "user", "content": [{"type": "text", "text": str(payload.get("prompt", ""))}, {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{image_b64}"}}]}], "response_format": response_format}`.
    - POST to `route.base_url.rstrip("/") + "/v1/chat/completions"` with `Content-Type: application/json` and `Authorization: Bearer {route.api_key}`, `json.dumps(body).encode("utf-8")`, method `POST`, and `urllib.request.urlopen(request, timeout=timeout_seconds)`.
    - Map `urllib.error.HTTPError` to `ScorecardRequestError(f"http {exc.code}")`; map normal non-2xx status to `ScorecardRequestError(f"http {status}")`; map `TimeoutError`/`socket.timeout` and a `URLError` whose `reason` is a timeout to `ScorecardRequestError("timeout")`; map other `urllib.error.URLError`, `OSError`, and connection/socket errors to `ScorecardRequestError("network error")`.
    - Parse JSON and read `reply["choices"][0]["message"]["content"]`; require it to be `str`, otherwise raise `ScorecardRequestError("network error")`. Return `json.dumps({"response": content, "done": True})`.
  - Update `_post_ollama_generate(payload: dict[str, Any], timeout_seconds: float) -> str`: call `route = current_route()` first. If `route.kind == "litellm"`, return `_post_litellm_scorecard(payload, route, timeout_seconds)`. If `route.kind == "direct"` and `route.reason == "LiteLLM unavailable"` and `_ollama_api_key()` is falsy, raise `ScorecardRequestError("LiteLLM unavailable")`. Otherwise leave the existing direct request block unchanged.
  - In `read_league_scorecard(...)`, compute `route_kind = current_route().kind` once and pass `route=route_kind` in every constructed `ScorecardReadTrace(...)`. Existing positional construction elsewhere without `route` must continue to default to `"direct"`.

**Definition of done:**
- [ ] `tests/test_llm_route_scorecard.py`, test `test_scorecard_model_uses_litellm_alias`: monkeypatch `league_scorecard.current_route` to `LlmRoute(kind="litellm", base_url="http://litellm:4000", api_key="sk-test")`, monkeypatch `league_scorecard.litellm_model` to return `"scorecard-vision"`, assert `_scorecard_model() == "scorecard-vision"`.
- [ ] `tests/test_llm_route_scorecard.py`, test `test_scorecard_model_direct_unchanged`: monkeypatch `league_scorecard.current_route` to `LlmRoute(kind="direct")`, set env `OLLAMA_SCORECARD_MODEL="direct-model"`, patch `league_scorecard.st.secrets` to `{}`, assert `_scorecard_model() == "direct-model"`.
- [ ] `tests/test_llm_route_scorecard.py`, test `test_litellm_json_request_and_reply_mapping`: build payload `{"model": "scorecard-vision", "prompt": "read this", "images": [base64.b64encode(b"image-bytes").decode("ascii")], "stream": False, "format": "json"}`; monkeypatch `league_scorecard.current_route` to LiteLLM; monkeypatch `league_scorecard.normalize_mime_type` to return `"image/png"`; patch `league_scorecard.urllib.request.urlopen` with a fake context-manager response `status=200`, body `json.dumps({"choices": [{"message": {"content": "{\"players\": []}"}}]}).encode()`. Assert the returned value is `json.dumps({"response": "{\"players\": []}", "done": True})`; capture the request and assert URL `http://litellm:4000/v1/chat/completions`, header `Authorization: Bearer sk-test`, method `POST`, timeout equals the passed timeout, and parsed JSON body has `model`, `stream is False`, one user message with a text item plus an image item whose URL prefix is `data:image/png;base64,`, and `response_format == {"type": "json_object"}`.
- [ ] `tests/test_llm_route_scorecard.py`, test `test_litellm_schema_request_uses_json_schema`: payload format is `{"type": "object", "properties": {}}`; monkeypatch `normalize_mime_type` to return `None`; assert parsed request body `response_format` is exactly `{"type": "json_schema", "json_schema": {"name": "scorecard_players", "schema": {"type": "object", "properties": {}}}}` and image URL prefix is `data:image/jpeg;base64,`.
- [ ] `tests/test_llm_route_scorecard.py`, test `test_litellm_error_messages`: fake response status `500` raises `ScorecardRequestError("http 500")`; `urlopen` side effect `TimeoutError("slow")` raises `ScorecardRequestError("timeout")`; side effect `urllib.error.URLError("down")` raises `ScorecardRequestError("network error")`; malformed reply JSON raises `ScorecardRequestError("network error")`.
- [ ] `tests/test_llm_route_scorecard.py`, test `test_unavailable_litellm_without_ollama_key_raises_unavailable`: monkeypatch `league_scorecard.current_route` to `LlmRoute(kind="direct", reason="LiteLLM unavailable")`, monkeypatch `league_scorecard._ollama_api_key` to return `None`, assert `_post_ollama_generate({"model": "m"}, 1.0)` raises `ScorecardRequestError("LiteLLM unavailable")`.
- [ ] `tests/test_llm_route_scorecard.py`, test `test_direct_post_unchanged_without_key`: monkeypatch `league_scorecard.current_route` to `LlmRoute(kind="direct")`, monkeypatch `_ollama_api_key` to `None`, patch `urlopen` with a fake response returning raw body `"raw-response"`, call `_post_ollama_generate({"model": "m", "prompt": "p"}, 2.5)`, assert return is `"raw-response"` and request URL is `league_scorecard.OLLAMA_GENERATE_URL` with the same payload JSON.
- [ ] `tests/test_llm_route_scorecard.py`, test `test_trace_route_defaults_direct_and_accepts_litellm`: construct `ScorecardReadTrace(model="m", response_format="json", image_bytes=1, elapsed_seconds=0.1, raw_body="{}", result=None)` and assert `route == "direct"`; construct the same with `route="litellm"` and assert `route == "litellm"`.
- [ ] `tests/test_llm_route_scorecard.py`, test `test_read_league_scorecard_records_litellm_trace_route`: monkeypatch `league_scorecard.current_route` to LiteLLM, monkeypatch `league_scorecard._post_ollama_generate` to return `'{"response":"{}","done":true}'`, monkeypatch `league_scorecard._players_result_from_body` to return `None`, and monkeypatch `league_scorecard.ScorecardReadTrace` with a recorder class capturing `route`; call `read_league_scorecard(b"image", "image/jpeg")`; assert the recorder observed `route == "litellm"`.

**Verify:**
```bash
python -m pytest tests/test_llm_route_scorecard.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Route season summaries through LiteLLM
<!-- phase: 3 -->
<!-- targets: ai_summary.py, tests/test_llm_route_summary.py -->
<!-- frozen: league_scorecard.py, pages/7_🧪_Scorecard_Lab.py, tests/test_llm_route.py, tests/test_llm_route_scorecard.py, tests/test_ai_*.py -->

**Goal:** `ai_summary.get_ai_config()` and `_call_ollama_chat()` use LiteLLM OpenAI chat format when the route is LiteLLM and keep today's direct Ollama response handling otherwise.

**Changes:**
- `ai_summary.py`:
  - Add `from llm_route import LlmRoute, current_route, litellm_model`.
  - Update `get_ai_config() -> tuple[str, str]`: call `current_route()`; if `route.kind == "litellm"`, return `(route.api_key or "", litellm_model("summary"))`. Otherwise keep the existing guarded `st.secrets.get(OLLAMA_API_KEY_SECRET, "")` / `OLLAMA_MODEL_SECRET` logic unchanged.
  - Leave `is_ai_configured()` unchanged; it already calls `get_ai_config()`.
  - Add private helper `_call_litellm_chat(route: LlmRoute, model: str, prompt: str, system_message: str) -> str`: POST to `route.base_url.rstrip("/") + "/v1/chat/completions"` with JSON body `{"model": model, "stream": False, "messages": [{"role": "system", "content": system_message}, {"role": "user", "content": prompt}]}`, headers `Content-Type: application/json` and `Authorization: Bearer {route.api_key}`, timeout `REQUEST_TIMEOUT_SECONDS` (30). Use the same status/exception mapping style as the existing direct helper: non-2xx status raises `AISummaryError(CALL_FAILED_MESSAGE.format(detail=f"HTTP {status}"))`; exceptions raise `AISummaryError(CALL_FAILED_MESSAGE.format(detail=str(exc)))`; parse `body["choices"][0]["message"]["content"]`; if not a non-blank string raise `AISummaryError(EMPTY_RESPONSE_MESSAGE)`; return `content.strip()`.
  - Update `_call_ollama_chat(api_key: str, model: str, prompt: str, system_message: str = SYSTEM_MESSAGE) -> str`: call `current_route()` first; if `route.kind == "litellm"`, return `_call_litellm_chat(route, model, prompt, system_message)`; otherwise leave the existing direct Ollama payload, URL, headers, timeout, parsing, and `body["message"]["content"]` return exactly as today.

**Definition of done:**
- [ ] `tests/test_llm_route_summary.py`, test `test_get_ai_config_litellm_returns_route_key_and_summary_alias`: monkeypatch `ai_summary.current_route` to `LlmRoute(kind="litellm", base_url="http://litellm:4000", api_key="sk-test")`, monkeypatch `ai_summary.litellm_model` to return `"summary"`, assert `get_ai_config() == ("sk-test", "summary")` and `is_ai_configured() is True`.
- [ ] `tests/test_llm_route_summary.py`, test `test_get_ai_config_direct_uses_ollama_secrets`: monkeypatch `ai_summary.current_route` to `LlmRoute(kind="direct")`, monkeypatch `ai_summary.st.secrets` to `{"OLLAMA_API_KEY": "ollama-key", "OLLAMA_MODEL": "ollama-model"}`, assert `get_ai_config() == ("ollama-key", "ollama-model")`.
- [ ] `tests/test_llm_route_summary.py`, test `test_call_litellm_chat_request_and_reply`: monkeypatch `ai_summary.current_route` to LiteLLM, patch `ai_summary.urllib.request.urlopen` with a fake context-manager response `status=200`, body `json.dumps({"choices": [{"message": {"content": "  summary text  "}}]}).encode()`. Call `_call_ollama_chat("sk-test", "summary", "prompt", system_message="system")`. Assert return is `"summary text"`; capture request and assert URL `http://litellm:4000/v1/chat/completions`, `Authorization: Bearer sk-test`, method `POST`, timeout `REQUEST_TIMEOUT_SECONDS`, parsed body has `model == "summary"`, `stream is False`, and messages exactly `[{"role": "system", "content": "system"}, {"role": "user", "content": "prompt"}]`.
- [ ] `tests/test_llm_route_summary.py`, test `test_call_direct_chat_unchanged`: monkeypatch `ai_summary.current_route` to `LlmRoute(kind="direct")`, patch `urlopen` with a fake response body `json.dumps({"message": {"content": "  direct text  "}}).encode()`, call `_call_ollama_chat("ollama-key", "ollama-model", "prompt")`, assert return is `"direct text"`, request URL is `ai_summary.OLLAMA_CHAT_URL`, and parsed body keeps today's `{"model", "stream": False, "messages": [{"role": "system", "content": SYSTEM_MESSAGE}, {"role": "user", "content": "prompt"}]}` shape.
- [ ] `tests/test_llm_route_summary.py`, test `test_call_litellm_chat_http_error_raises_aisummaryerror`: fake response `status=500`, assert `pytest.raises(AISummaryError)` with message containing `HTTP 500`.

**Verify:**
```bash
python -m pytest tests/test_llm_route_summary.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Add LiteLLM marker to Scorecard Lab caption
<!-- phase: 4 -->
<!-- targets: league_scorecard.py, pages/7_🧪_Scorecard_Lab.py, tests/test_scorecard_lab_litellm_caption.py -->
<!-- frozen: tests/test_llm_route.py, tests/test_llm_route_scorecard.py, tests/test_llm_route_summary.py, tests/test_league_scorecard_*.py, tests/test_ai_*.py, tests/test_scorecard_lab.py -->

**Goal:** A LiteLLM scorecard trace renders exactly today's caption plus ` · via LiteLLM`, while direct captions are byte-for-byte unchanged.

**Changes:**
- `league_scorecard.py`: add `def scorecard_trace_caption(trace: ScorecardReadTrace) -> str:` returning `f"**{trace.response_format}** · {trace.model} · {trace.image_bytes:,} bytes · {trace.elapsed_seconds:.1f} s"` and appending `" · via LiteLLM"` only when `trace.route == "litellm"`.
- `pages/7_🧪_Scorecard_Lab.py`: ensure `import league_scorecard` is present at module scope; replace the inline caption expression `f"**{fmt}** · {trace.model} · {trace.image_bytes:,} bytes · {trace.elapsed_seconds:.1f} s"` with `league_scorecard.scorecard_trace_caption(trace)`. Do not change any other page text, controls, or trace construction.

**Definition of done:**
- [ ] `tests/test_scorecard_lab_litellm_caption.py`, test `test_direct_trace_caption_is_unchanged`: construct `ScorecardReadTrace(model="glm-5.3-flash:cloud", response_format="json", image_bytes=1234, elapsed_seconds=1.2, raw_body="{}", result=None)` and assert `scorecard_trace_caption(trace) == "**json** · glm-5.3-flash:cloud · 1,234 bytes · 1.2 s"`.
- [ ] `tests/test_scorecard_lab_litellm_caption.py`, test `test_litellm_trace_caption_has_suffix`: construct the same trace with `route="litellm"` and assert the caption equals the direct caption plus `" · via LiteLLM"`.
- [ ] `tests/test_scorecard_lab_litellm_caption.py`, test `test_scorecard_lab_page_uses_caption_helper`: read `Path("pages/7_🧪_Scorecard_Lab.py").read_text(encoding="utf-8")`, assert `"league_scorecard.scorecard_trace_caption(trace)"` is present, and assert the old inline caption literal is absent from the page source.

**Verify:**
```bash
python -m pytest tests/test_scorecard_lab_litellm_caption.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Cached direct routes can hide a newly set key for up to 60 s; Phase 1’s cache/reset test and autouse reset fixture catch incorrect cache handling.
- MIME sniffing or base64 extraction could produce the wrong image URL prefix; Phase 2 tests patch `normalize_mime_type` and assert both sniffed and fallback prefixes.
- The direct scorecard or summary paths could be accidentally rewritten while adding branches; Phase 2 and Phase 3 both include direct-path payload/URL tests, and frozen existing tests protect today’s behaviour.
- `ScorecardReadTrace` constructors elsewhere may be positional; adding `route` last with a default is covered by Phase 2’s default-route test and frozen existing scorecard tests.
- The Lab page may compose its caption in more than one place; Phase 4’s source-text test fails if the inline literal remains.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/025-litellm-gateway-piece-1-gco-llm/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/025-litellm-gateway-piece-1-gco-llm`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.


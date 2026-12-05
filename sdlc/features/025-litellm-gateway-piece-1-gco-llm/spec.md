<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/litellm-gateway.md#rules-for-every-piece,docs/litellm-gateway.md#facts-the-plan-must-not-guess,docs/litellm-gateway.md#piece-1@d8ebe16 -->
## Summary

Adds a small, cached routing decision in a new `llm_route.py` so gco sends its two AI calls — scorecard reads (`league_scorecard.py`) and season summaries (`ai_summary.py`) — through a LiteLLM gateway when one is configured and reachable, and otherwise takes today's direct Ollama Cloud path unchanged. Scorecard Lab traces gain a `route` field so captions can say ` · via LiteLLM` for gateway-served reads while direct captions stay byte-for-byte as they are.

## Behaviour

1. Given `LITELLM_API_KEY` is absent from the environment and from `st.secrets`, when `current_route()` is called, then it returns an `LlmRoute` with `kind == "direct"`, `base_url is None`, `api_key is None`, and neither `urllib.request.urlopen` nor `socket.getaddrinfo` is called.
2. Given `LITELLM_API_KEY` is present but empty or whitespace only, when `current_route()` is called, then it returns `kind == "direct"` and no HTTP or DNS call is made.
3. Given `LITELLM_API_KEY` is present and `LITELLM_BASE_URL` is set, when the availability check succeeds, then the returned route has `kind == "litellm"`, `base_url` equal to `LITELLM_BASE_URL`, and `api_key` equal to the key.
4. Given `LITELLM_API_KEY` is present, `LITELLM_BASE_URL` is unset, and `KUBERNETES_SERVICE_HOST` is set, when the availability check succeeds, then the returned route has `base_url == DEFAULT_LITELLM_BASE_URL`.
5. Given `LITELLM_API_KEY` is present, `LITELLM_BASE_URL` is unset, and `KUBERNETES_SERVICE_HOST` is unset, when `current_route()` is called, then it returns `kind == "direct"` and no HTTP request is issued.
6. Given `LITELLM_API_KEY` is present and a base URL is resolved, when `current_route()` performs the availability check, then it issues a `GET` to `<base>/health/liveliness` through `urllib.request.urlopen` with a timeout of 1 second.
7. Given the `GET <base>/health/liveliness` request returns status 200, when `current_route()` returns, then `kind == "litellm"` and `reason == ""`.
8. Given the `GET <base>/health/liveliness` request returns a non-200 status, when `current_route()` returns, then `kind == "direct"` and `reason == "LiteLLM unavailable"`.
9. Given the `GET <base>/health/liveliness` request raises a timeout, connection error, or `URLError`, when `current_route()` returns, then `kind == "direct"` and `reason == "LiteLLM unavailable"`.
10. Given a route decision was cached and less than 60 seconds have elapsed, when `current_route()` is called again, then the same `LlmRoute` is returned and no new health request is issued.
11. Given a route decision was cached and more than 60 seconds have elapsed, when `current_route()` is called again, then the availability check is performed again and the new outcome is returned.
12. Given a route decision was cached, when `reset_route_cache()` is called and then `current_route()` is called, then the availability check is performed again.
13. Given the LiteLLM route is active, when `_scorecard_model()` is called, then it returns `litellm_model(...)` for the scorecard alias (`LITELLM_SCORECARD_MODEL` when set, else `"scorecard-vision"`).
14. Given the direct route is active, when `_scorecard_model()` is called, then it returns exactly what it returns today (`OLLAMA_SCORECARD_MODEL`, else `OLLAMA_MODEL`, else `glm-5.3-flash:cloud`).
15. Given the LiteLLM route is active, when `_post_ollama_generate(payload, timeout_seconds)` is called with a payload whose `format` is `"json"`, then it POSTs to `<base>/v1/chat/completions` with header `Authorization: Bearer <api_key>` and a JSON body whose `model` is `payload["model"]`, `stream` is `false`, `messages` is one user message whose `content` is `[{"type": "text", "text": <payload prompt>}, {"type": "image_url", "image_url": {"url": "data:<mime>;base64,<payload image>"}}]`, and whose `response_format` is `{"type": "json_object"}`.
16. Given the LiteLLM route is active, when `_post_ollama_generate(payload, timeout_seconds)` is called with a payload whose `format` is a schema dict, then the request body's `response_format` is `{"type": "json_schema", "json_schema": {"name": "scorecard_players", "schema": <that schema>}}`.
17. Given the LiteLLM route is active and the payload's decoded image bytes are recognised by `normalize_mime_type(None, image_bytes)`, when the request is built, then the `image_url.url` prefix is `data:<sniffed mime>;base64,`; given the bytes are not recognised, then the prefix is `data:image/jpeg;base64,`.
18. Given the LiteLLM route is active and the call's timeout is the `timeout_seconds` it was passed, when `urllib.request.urlopen` is invoked, then it receives that timeout value.
19. Given the LiteLLM route is active and the reply body contains `choices[0].message.content` equal to `X`, when `_post_ollama_generate` returns, then it returns `json.dumps({"response": X, "done": true})` and the existing body parser reads `X` back.
20. Given the LiteLLM route is active and the endpoint returns status 500, when `_post_ollama_generate` fails, then it raises `ScorecardRequestError("http 500")`; given the request times out, then `ScorecardRequestError("timeout")`; given a `URLError` or socket error occurs, then `ScorecardRequestError("network error")`.
21. Given the direct route is active because the availability check failed (`reason == "LiteLLM unavailable"`) and no Ollama API key is configured, when `_post_ollama_generate` is called, then it raises `ScorecardRequestError("LiteLLM unavailable")`.
22. Given the direct route is active (no `LITELLM_API_KEY`), when a scorecard read runs, then `_post_ollama_generate` behaves exactly as today — same `OLLAMA_GENERATE_URL`, same payload, same returned raw body.
23. Given the LiteLLM route is active, when `ai_summary.get_ai_config()` is called, then it returns `(<route api_key>, <summary alias>)` where the alias is `LITELLM_SUMMARY_MODEL` when set, else `"summary"`, and `is_ai_configured()` returns `True`.
24. Given the LiteLLM route is active, when `_call_ollama_chat(api_key, model, prompt, system_message=...)` runs, then it POSTs an OpenAI-format JSON body to `<base>/v1/chat/completions` with `Authorization: Bearer <api_key>`, `stream` false, and returns `choices[0].message.content` stripped.
25. Given the direct route is active, when `_call_ollama_chat(api_key, model, prompt, system_message=...)` runs, then it POSTs today's payload to `OLLAMA_CHAT_URL` and returns `body["message"]["content"]` exactly as today, and `get_ai_config()` still returns `(OLLAMA_API_KEY, OLLAMA_MODEL)` from `st.secrets`.
26. Given a `ScorecardReadTrace` is constructed without a `route` argument, when it is read, then `trace.route == "direct"`.
27. Given the Scorecard Lab records a read on the LiteLLM route, then the recorded `ScorecardReadTrace.route` is `"litellm"`.
28. Given a `ScorecardReadTrace` with `route == "litellm"`, when the Lab caption is rendered, then the caption equals today's caption text with ` · via LiteLLM` appended.
29. Given a `ScorecardReadTrace` with `route == "direct"`, when the Lab caption is rendered, then the caption is exactly `f"**{fmt}** · {trace.model} · {trace.image_bytes:,} bytes · {trace.elapsed_seconds:.1f} s"` with nothing appended.
30. Given the whole existing test suite is run with no network and no secrets, when it completes, then every pre-existing test passes unchanged.

## Interfaces

New file `llm_route.py` (repository root, beside `league_scorecard.py` and `ai_summary.py`):

```python
DEFAULT_LITELLM_BASE_URL: str = "http://litellm.llm.svc.cluster.local:4000"

@dataclass(frozen=True)
class LlmRoute:
    kind: str                      # "direct" | "litellm"
    base_url: str | None = None
    api_key: str | None = None
    reason: str = ""

def current_route() -> LlmRoute
def reset_route_cache() -> None
def litellm_model(kind: str) -> str
```

`llm_route.py` also owns its own env-then-`st.secrets` reader (private, same guarded pattern as `league_scorecard._configured_value`), reading `LITELLM_API_KEY`, `LITELLM_BASE_URL`, `KUBERNETES_SERVICE_HOST`, `LITELLM_SCORECARD_MODEL` and `LITELLM_SUMMARY_MODEL`.

`league_scorecard.py` (signatures unchanged; only behaviour and one dataclass field added):

```python
@dataclass(frozen=True)
class ScorecardReadTrace:
    model: str
    response_format: str
    image_bytes: int
    elapsed_seconds: float
    raw_body: str
    result: ...            # existing type, unchanged
    route: str = "direct"  # new, last, defaulted

def _scorecard_model() -> str
def _post_ollama_generate(payload: dict[str, Any], timeout_seconds: float) -> str
```

`ai_summary.py` (signatures unchanged, behaviour extended on the LiteLLM route):

```python
def get_ai_config() -> tuple[str, str]
def _call_ollama_chat(
    api_key: str,
    model: str,
    prompt: str,
    system_message: str = SYSTEM_MESSAGE,
) -> str
```

`pages/7_🧪_Scorecard_Lab.py` (or wherever the `ScorecardReadTrace` caption format string lives): the caption gains a conditional ` · via LiteLLM` suffix driven by `trace.route`.

New file `tests/test_llm_route.py`: patches `urllib.request.urlopen`, `socket.getaddrinfo`, and `league_scorecard._post_ollama_generate` / `ai_summary._call_ollama_chat` per the approved test rules; runs without network or secrets.

## Out of scope

- Deploying LiteLLM itself, its Kubernetes manifests, ConfigMap/Secret contents, or the Cluster Autoscaler (later pieces).
- A LiteLLM database, virtual keys, or a public LiteLLM endpoint.
- Karpenter or EKS Auto Mode.
- Changing gco's default models, existing Ollama URLs, payloads, timeouts, or production secrets.
- Rewriting the direct Ollama code path or adding retries/fallback between routes after a call has started.
- Any UI beyond the one caption suffix: no route indicator in the season-summary UI, no settings page for the route.

## Open questions

- **`litellm_model(kind)` argument values.** The design names the function and its two settings but not the `kind` strings. Assumption: `litellm_model("scorecard")` reads `LITELLM_SCORECARD_MODEL` (default `"scorecard-vision"`) and `litellm_model("summary")` reads `LITELLM_SUMMARY_MODEL` (default `"summary"`); these are distinct from `LlmRoute.kind` values `"direct"`/`"litellm"`.
- **Reason when no base URL can be resolved.** The design gives no `reason` for the direct route chosen because neither `LITELLM_BASE_URL` nor `KUBERNETES_SERVICE_HOST` is available. Assumption: `reason` stays at its default `""`, and the special `"LiteLLM unavailable"` reason is used only for a failed or timed-out health check.
- **Name of `llm_route.py`'s private reader.** Only "its own env-then-secrets reader" is given. Assumption: a private `_configured_value(names: Sequence[str]) -> str | None` mirroring `league_scorecard._configured_value`.
- **Location of the Scorecard Lab caption.** The caption format string's file is not in the facts. Assumption: it is rendered in `pages/7_🧪_Scorecard_Lab.py`, which also sets `ScorecardReadTrace.route` to `"litellm"` when `current_route().kind == "litellm"`.
- **Summary request body on the LiteLLM route.** Facts give the OpenAI shape only for the scorecard image request. Assumption: the summary request sends `{"model": <summary alias>, "stream": false, "messages": [{"role": "system", "content": system_message}, {"role": "user", "content": prompt}]}` with string content, mirroring today's direct payload order.
- **Summary route when the health check fails and no Ollama key exists.** The design specifies `ScorecardRequestError("LiteLLM unavailable")` for scorecards only. Assumption: `ai_summary` keeps today's behaviour and raises `AISummaryError(MISSING_CONFIG_MESSAGE)`, with no `"LiteLLM unavailable"` message added.
- **Unparseable LiteLLM reply.** Only the three existing `ScorecardRequestError` messages are named. Assumption: a reply without a usable `choices[0].message.content` is mapped to `ScorecardRequestError("network error")`; the spec's criteria do not assert a new message string.
- **Cache clock source.** The 60 s window's time source is not named. Assumption: `time.monotonic`, patchable in `llm_route` by the automated tests.

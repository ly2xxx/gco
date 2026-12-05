<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/litellm-gateway.md#rules-for-every-piece,docs/litellm-gateway.md#facts-the-plan-must-not-guess,docs/litellm-gateway.md#piece-1@90296ff -->
# Intent: gco LLM route through LiteLLM

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Today gco's two AI features — scorecard reading in `league_scorecard.py` and season summaries in `ai_summary.py` — call Ollama Cloud directly, so every deployment that wants them needs the Ollama key and model names in its own secrets. A cluster that hosts a LiteLLM gateway cannot route those calls through it, which costs operators duplicate configuration and prevents one place from controlling model aliases and access. The hosted app on Community Cloud must keep working with no gateway at all.

## Outcome
When gco runs beside a reachable LiteLLM gateway and is given a key, its scorecard reads and season summaries go through LiteLLM using the `scorecard-vision` and `summary` aliases; everywhere else they run exactly as today. The routing decision lives in a new `llm_route.py` module, is cached briefly, and leaves the existing direct Ollama path untouched. Scorecard Lab traces show which route served a read, and direct traces look exactly as they do now.

## Done when
- With no `LITELLM_API_KEY`, every AI call takes today's direct Ollama path and no network or DNS lookup is made to choose it.
- When a key exists, the base URL is `LITELLM_BASE_URL`, or the in-cluster default only when `KUBERNETES_SERVICE_HOST` is set; a 1-second `GET <base>/health/liveliness` answers to select LiteLLM, otherwise the route is direct with reason "LiteLLM unavailable", and the decision is cached for 60 s.
- On the LiteLLM route, a scorecard read sends the image and response format in OpenAI chat format to `<base>/v1/chat/completions` with the bearer key and returns the model's content to callers in the same `{"response": ..., "done": true}` shape, raising the same `ScorecardRequestError` messages on failure.
- On the LiteLLM route, an AI summary request uses OpenAI chat format and reads `choices[0].message.content`; the direct route keeps returning what it returns today.
- The Scorecard Lab caption adds ` · via LiteLLM` only for LiteLLM traces; direct captions are unchanged.
- The existing tests still pass.

## Not in scope
- Deploying LiteLLM itself, its Kubernetes manifests, config, secrets, or the Cluster Autoscaler — those are later pieces.
- A LiteLLM database, virtual keys, or a public LiteLLM endpoint.
- Karpenter or EKS Auto Mode.
- Changing gco's default models, its existing Ollama URLs or payloads, or the production secrets.
- Rewriting the direct Ollama code path.

## Open questions
- What counts as a `LITELLM_API_KEY` being present? Assumption: missing or blank (empty/whitespace) both mean direct, matching how gco's existing settings readers treat blank values.
- Is `LITELLM_BASE_URL` expected with a trailing slash or path? Assumption: a scheme-and-host base with no trailing slash, with `/health/liveliness` and `/v1/chat/completions` appended.
- What timeouts apply to LiteLLM inference calls? Assumption: the same timeouts the direct calls already use — the scorecard call's timeout argument and the summary's existing 30 s.
- Is the 60-second decision cache shared or per process? Assumption: per process, with `reset_route_cache()` for tests.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/litellm-gateway.md#rules-for-every-piece`
- `docs/litellm-gateway.md#facts-the-plan-must-not-guess`
- `docs/litellm-gateway.md#piece-1`


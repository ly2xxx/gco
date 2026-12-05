# LiteLLM gateway and elastic nodes: status

Design: [`docs/litellm-gateway.md`](../../docs/litellm-gateway.md) · Base branch: `epic/litellm-gateway` (one pull request into `main` per repository at the end) · State: in progress

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: gco LLM route | gco | 025-litellm-gateway-piece-1-gco-llm | #133 | #138 | merged |
| 2: Elastic node group | microservices-lab | | | | planned |
| 3: LiteLLM gateway | microservices-lab | | | | planned |
| 4: gco dev uses the gateway | microservices-lab | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

The same status file is kept in both repositories.

## Next

Start piece 2 in microservices-lab.

## Deviations and follow-ups

- Piece 1: streamlit imported lazily in `llm_route`; `KUBERNETES_SERVICE_HOST` env only; the trace
  route is set in `trace_scorecard_read` (where traces are built); a URLError wrapping a timeout maps
  to `timeout`; trailing `/` stripped from the base URL. Not testable in gco: a read through a real
  gateway (the spike ran the same request shape against LiteLLM 1.112.2).

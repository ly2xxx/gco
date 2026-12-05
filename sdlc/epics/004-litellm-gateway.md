# LiteLLM gateway and elastic nodes: status

Design: [`docs/litellm-gateway.md`](../../docs/litellm-gateway.md) · Base branch: `epic/litellm-gateway` (one pull request into `main` per repository at the end) · State: in progress

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: gco LLM route | gco | 025-litellm-gateway-piece-1-gco-llm | #133 | #138 | merged |
| 2: Elastic node group | microservices-lab | 014-litellm-gateway-piece-2-elastic-node | #98, #103 | #104 | merged |
| 3: LiteLLM gateway | microservices-lab | 015-litellm-gateway-piece-3-gateway | #106, #111 | #112 (+ #113) | merged |
| 4: gco dev uses the gateway | microservices-lab | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

The same status file is kept in both repositories.

## Next

Start piece 4 in microservices-lab.

## Deviations and follow-ups

- Piece 1: streamlit imported lazily in `llm_route`; `KUBERNETES_SERVICE_HOST` env only; the trace
  route is set in `trace_scorecard_read` (where traces are built); a URLError wrapping a timeout maps
  to `timeout`; trailing `/` stripped from the base URL. Not testable in gco: a read through a real
  gateway (the spike ran the same request shape against LiteLLM 1.112.2).
- Piece 2: the manifest is the real upstream file (the plan's transcription dropped upstream's container
  hardening); the security scan then flagged upstream's Endpoints write access (KSV-0056), removed (re-run #103).
  Fixed main's broken lock-notice test (16bf43b) on the epic branch (#102). Terraform 1.10.5 `fmt`/`validate`
  pass. Not testable here: the autoscaler on EKS (Pod Identity, ASG discovery tags EKS adds, Leases
  leader election, scale-up and scale-down).
- Piece 3: added pod seccomp `RuntimeDefault` and `capabilities.drop: [ALL]`; smoke image pinned to
  `curlimages/curl:8.11.1`. gitleaks flagged two made-up test values: fingerprints in `.gitleaksignore`
  (#110, re-run #111). From the review (#113): the script deletes a stale `litellm-healthcheck` pod
  before the smoke test; the Service-selector and Namespace-name tests are tighter. The Secret is applied
  after the manifest, as specified (a pod that starts first retries). Not testable here: LiteLLM on EKS,
  and whether the VPC CNI's NetworkPolicy enforcement lets kubelet probes through.

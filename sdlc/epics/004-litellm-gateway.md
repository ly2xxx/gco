# LiteLLM gateway and elastic nodes: status

Design: [`docs/litellm-gateway.md`](../../docs/litellm-gateway.md) · Base branch: `epic/litellm-gateway` (one pull request into `main` per repository at the end) · State: complete

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: gco LLM route | gco | 025-litellm-gateway-piece-1-gco-llm | #133 | #138 | merged |
| 2: Elastic node group | microservices-lab | 014-litellm-gateway-piece-2-elastic-node | #98, #103 | #104 | merged |
| 3: LiteLLM gateway | microservices-lab | 015-litellm-gateway-piece-3-gateway | #106, #111 | #112 (+ #113) | merged |
| 4: gco dev uses the gateway | microservices-lab | 016-litellm-gateway-piece-4-gco-dev | #115 | #119 | merged |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

The same status file is kept in both repositories.

## Next

All four pieces are merged into `epic/litellm-gateway`. The `base:` line is removed from
`.github/workflows/sdlc.yml` in both repositories, so new features go to `main` again. One pull request per
repository takes the epic into `main`, for the owner to review and merge.

## Closing checklist

Things no check here could do:

1. Add repository secrets in microservices-lab: `LITELLM_MASTER_KEY` (any long random string; gco dev
   instances present it to the gateway) and `LITELLM_OLLAMA_API_KEY` (an ollama.com key). Until the master
   key is set, the deploy skips the gateway with a notice and `gco dev` with `llm: litellm` fails its preflight;
   `llm: direct` works as before.
2. Merging microservices-lab into `main` runs the deploy's plan job; the Setup job applies the Terraform
   changes (min/max node counts, Pod Identity add-on, autoscaler role) and needs approval as before.
3. First real run, then check: the autoscaler pod is running and holds its Lease (`kubectl -n kube-system logs
   deploy/cluster-autoscaler`), and scales the node group up for a pending pod and back down; `litellm` in
   `llm` becomes Ready, which also shows the VPC CNI's NetworkPolicy lets kubelet probes through; the deploy's
   smoke test passes.
4. Start a gco dev instance with `llm: litellm`; read a scorecard in the Scorecard Lab and check the caption
   says `via LiteLLM`. With `llm: direct` it calls ollama.com and needs `GCO_OLLAMA_API_KEY`.
5. The 401 seen on the EKS gco before this epic: that instance had no Ollama key. `llm: litellm`, or setting
   `GCO_OLLAMA_API_KEY` for `direct`, fixes it.
6. Streamlit Community Cloud: gco there has no `LITELLM_API_KEY`, so it keeps calling Ollama directly with no
   health check or DNS lookup (tested in gco). Nothing to change there.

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
- Piece 4: the frozen workflow test counted 7 `secrets.` lines; changed on the epic branch to a named set
  (#116). Conditions use `inputs.llm`, and the gateway steps run on `!= 'direct'` so the default route always
  starts an instance; the preflight runs before the gco image build. Test key values are built at runtime so
  gitleaks does not flag them. Not testable here: a real dispatch on EKS.

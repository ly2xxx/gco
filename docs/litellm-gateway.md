# LiteLLM gateway and elastic nodes

gco dev instances on EKS should reach the LLM through a LiteLLM gateway in the cluster (one
in-cluster endpoint, the upstream Ollama Cloud key kept in the cluster), the node group should grow
when pods don't fit (LiteLLM alone needs about 1 GiB), and the Streamlit Community Cloud app must
behave exactly as today. It is built in 4 pieces, one SDLC feature each, in order: piece 1 in
`ly2xxx/gco`, pieces 2–4 in `ly2xxx/microservices-lab`. Each piece builds on the code the earlier
ones merged: extend those files, never redesign them. Every piece merges into
`epic/litellm-gateway`.

## Rules for every piece

- **The hosted app never changes behaviour.** gco uses LiteLLM only when a `LITELLM_API_KEY`
  setting exists; Community Cloud's secrets never have one, so gco takes today's direct path
  (Ollama-native `https://ollama.com/api/generate` and `/api/chat`, same payloads) without any
  network or DNS lookup to decide. The direct code path is not rewritten.
- **The route** (piece 1): no `LITELLM_API_KEY` → direct. Base URL = `LITELLM_BASE_URL`, else
  `http://litellm.llm.svc.cluster.local:4000` when `KUBERNETES_SERVICE_HOST` is set, else direct.
  `GET <base>/health/liveliness` (1 s timeout) answers → LiteLLM, otherwise direct (reason
  "LiteLLM unavailable"). The decision is cached for 60 s.
- **LiteLLM** speaks OpenAI format (`POST <base>/v1/chat/completions`, `Authorization: Bearer
  <key>`); upstream it uses the `ollama_chat/<model>` provider with `api_base: https://ollama.com`
  (the spike showed `openai/` loses the handwritten names). Model aliases: `scorecard-vision` and
  `summary`, both `gemma4:31b-cloud` by default. One master key; no database, no virtual keys.
- **Names**: namespace `llm`; Deployment/Service `litellm`, port 4000; ConfigMap `litellm-config`
  (key `config.yaml`); Secret `litellm-secrets` (keys `LITELLM_MASTER_KEY`, `OLLAMA_API_KEY`);
  repo secrets `LITELLM_MASTER_KEY` and `LITELLM_OLLAMA_API_KEY`; Cluster Autoscaler in
  `kube-system`, ServiceAccount `cluster-autoscaler`.
- **Tests**: pytest, no network, no secrets. gco: patch `league_scorecard._post_ollama_generate`
  / `ai_summary._call_ollama_chat` or `urllib.request.urlopen`; every existing test keeps passing
  unchanged. microservices-lab: read files as text (`tests/test_deploy_workflow.py` style) and run
  scripts with fake `kubectl`/`aws` (`tests/test_gco_dev_platform.py` style); `bash -n` new scripts.
- **Never in scope**: a LiteLLM database or virtual keys, a public LiteLLM endpoint, Karpenter or
  EKS Auto Mode, changing gco's default models or the production secrets.

## Facts the plan must not guess

Read from the code on 2026-12-05. Use these exactly.

- gco `league_scorecard.py`: `OLLAMA_GENERATE_URL`; `_configured_value(names)` (env, then
  `st.secrets`); `_scorecard_model()` (`OLLAMA_SCORECARD_MODEL`, `OLLAMA_MODEL`, default
  `glm-5.3-flash:cloud`); `_post_ollama_generate(payload, timeout_seconds) -> str` returns the raw
  body and raises `ScorecardRequestError("http <code>" | "timeout" | "network error")`; callers
  parse the body with `_players_result_from_body(body)`, which reads `{"response": "<model JSON>"}`.
  `build_scorecard_players_payload` gives `model`, `prompt`, `images` (one base64 string),
  `stream`, `format` (`"json"` or the schema dict); `normalize_mime_type(None, image_bytes)` sniffs
  the type. `ScorecardReadTrace(model, response_format, image_bytes, elapsed_seconds, raw_body,
  result)`; the Lab caption is `f"**{fmt}** · {trace.model} · {trace.image_bytes:,} bytes ·
  {trace.elapsed_seconds:.1f} s"`.
- gco `ai_summary.py`: `get_ai_config() -> (api_key, model)` from `OLLAMA_API_KEY`/`OLLAMA_MODEL`;
  `is_ai_configured()`; `_call_ollama_chat(api_key, model, prompt, system_message=...)` posts to
  `OLLAMA_CHAT_URL` and returns `body["message"]["content"]`, raising `AISummaryError`.
- OpenAI shapes: request `{"model", "stream": false, "messages": [{"role": "user", "content":
  [{"type": "text", "text": ...}, {"type": "image_url", "image_url": {"url":
  "data:<mime>;base64,<b64>"}}]}], "response_format": {"type": "json_schema", "json_schema":
  {"name": "scorecard_players", "schema": <schema>}}}` (`{"type": "json_object"}` for `"json"`);
  reply text at `choices[0].message.content`.
- LiteLLM (spike, GitHub Actions): image `ghcr.io/berriai/litellm@sha256:3c608333c550304e7fbfa2bcfc0cb9d6a901bba99d9b797d0ea1e3dcb268ed6f`
  (v1.112.2), args `--config /app/config.yaml --port 4000`, health `/health/liveliness` and
  `/health/readiness`, 1.05 GiB idle; runs as uid 65532 and with a read-only root filesystem plus
  a writable `/tmp`. Config: `model_list[].model_name`, `litellm_params.model`, `api_base`,
  `api_key: os.environ/OLLAMA_API_KEY`; `general_settings.master_key: os.environ/LITELLM_MASTER_KEY`.
- microservices-lab Terraform: `aws_eks_node_group.default` `scaling_config` uses `var.node_count`
  for desired/min/max (pinned by `tests/test_gco_dev_platform.py::test_terraform_node_group_uses_node_variables`);
  addon pattern `aws_eks_addon.vpc_cni`; provider `~> 5.70`. Managed node groups tag their ASG
  `k8s.io/cluster-autoscaler/enabled` and `k8s.io/cluster-autoscaler/<cluster>`.
- Cluster Autoscaler: upstream `cluster-autoscaler/cloudprovider/aws/examples/cluster-autoscaler-autodiscover.yaml`
  at tag `cluster-autoscaler-1.37.0` (ServiceAccount, ClusterRole, Role, both bindings, Deployment;
  copy its RBAC verbatim); its image line says `v1.32.1`, use
  `registry.k8s.io/autoscaling/cluster-autoscaler:v1.37.0`; flags include
  `--skip-nodes-with-local-storage=false`, `--expander=least-waste`,
  `--node-group-auto-discovery=asg:tag=k8s.io/cluster-autoscaler/enabled,k8s.io/cluster-autoscaler/<cluster>`.
- `deploy.yaml` deploy job steps include `Update kubeconfig for EKS`, `Deploy to EKS`, `Seed
  database fixture (idempotent)`; `kubernetes/deploy.yaml` containers `db`, `s3-storage`,
  `video-streaming` have no `resources`. `kubernetes/gco-dev.yaml` pod template has `labels: app:
  gco`; gco dev namespaces carry `app.kubernetes.io/part-of: gco-dev`. `scripts/gco-dev-up.sh`
  writes `secrets.toml` from `ADMIN_TOKEN`, `OLLAMA_API_KEY`, `OLLAMA_MODEL` and rejects `"`, `\`
  and line breaks; `.github/workflows/gco-dev.yaml` step `Start or update gco dev instance`.

## Done

- Piece 1 (gco #138): `llm_route.py` (`LlmRoute(kind, base_url, api_key, reason)`, `current_route()`
  cached 60 s, `reset_route_cache()`, `litellm_model("scorecard"|"summary")`, `LITELLM_UNAVAILABLE`,
  `DEFAULT_LITELLM_BASE_URL`; settings `LITELLM_API_KEY`, `LITELLM_BASE_URL`,
  `LITELLM_SCORECARD_MODEL`, `LITELLM_SUMMARY_MODEL`; `KUBERNETES_SERVICE_HOST` from the environment
  only). `league_scorecard._post_ollama_generate` and `ai_summary._call_ollama_chat` / `get_ai_config`
  take the LiteLLM route when chosen; direct code unchanged. `ScorecardReadTrace.route`;
  `scorecard_trace_caption(trace)` adds ` · via LiteLLM`. A test proves a no-key read makes one
  request to `ollama.com` and no health check or DNS lookup. gco reads the gateway settings from
  `secrets.toml` (or the environment), so piece 4 only has to write them there.
- Piece 2 (microservices-lab #104): Terraform `node_min_count` (1) / `node_max_count` (3), node group
  desired `var.node_count` with `ignore_changes` on desired size; `aws_eks_addon.pod_identity`,
  `aws_iam_role.cluster_autoscaler` (+ inline policy), `aws_eks_pod_identity_association.cluster_autoscaler`.
  `kubernetes/cluster-autoscaler.yaml` = upstream 1.37.0 example with image v1.37.0, `${EKS_CLUSTER_NAME}`,
  and no Endpoints write access (Trivy KSV-0056; v1.37 uses Leases). `scripts/cluster-autoscaler-up.sh`;
  deploy job step `Deploy cluster autoscaler` between `Update kubeconfig for EKS` and `Deploy to EKS`.
  Requests on `db`/`s3-storage`/`video-streaming`; gco dev pods `safe-to-evict`. Tests:
  `tests/test_cluster_autoscaler.py` (`block()`, `_workflow_steps`, `_container_block`). The deploy
  job steps are now: … `Update kubeconfig for EKS`, `Deploy cluster autoscaler`, `Deploy to EKS`, `Seed
  database fixture (idempotent)`, …

- Piece 3 (microservices-lab #112, #113): `kubernetes/litellm.yaml` — Namespace `llm`; ConfigMap
  `litellm-config` (aliases `scorecard-vision`/`summary` on `ollama_chat/${LITELLM_SCORECARD_MODEL}` /
  `${LITELLM_SUMMARY_MODEL}`); Deployment `litellm` (pinned 1.112.2 digest, Secret `litellm-secrets`
  with `LITELLM_MASTER_KEY`, `OLLAMA_API_KEY`); ClusterIP Service `litellm:4000`; NetworkPolicy
  admitting namespaces labelled `app.kubernetes.io/part-of: gco-dev` (gco dev namespaces already are)
  and `llm`. `scripts/litellm-up.sh` (needs `LITELLM_MASTER_KEY`, `LITELLM_OLLAMA_API_KEY`; models
  default `gemma4:31b-cloud`; rollout wait; in-cluster `/health/liveliness` smoke test). Deploy step
  `Deploy LiteLLM gateway` right after `Deploy to EKS`, skipped with a notice when the master key secret
  is empty. Tests `tests/test_litellm_gateway.py`; `.gitleaksignore` holds two test-value fingerprints.

- Piece 4 (microservices-lab #119): `gco dev` workflow input `llm` (`litellm` default, `direct`). The gateway
  route (`inputs.llm != 'direct'`) runs `Preflight LiteLLM gateway` (`kubectl get deployment litellm -n llm`,
  right after `Validate up inputs`) and `Start or update gco dev instance with LiteLLM` (`LITELLM_API_KEY` from
  `secrets.LITELLM_MASTER_KEY`, `LITELLM_BASE_URL` the in-cluster URL, no Ollama settings); `direct` runs the
  unchanged start step. The job summary names the route. `scripts/gco-dev-up.sh` writes the two optional
  settings to `secrets.toml` and validates them like the others. Tests `tests/test_gco_dev_llm.py`;
  `test_gco_dev_workflow.py` now limits the secrets read by name (#116) instead of counting lines.

## Piece 1: gco LLM route

gco reads scorecards and writes summaries through LiteLLM when it runs next to one, and exactly
as today everywhere else.

- New `llm_route.py`: `LlmRoute(kind, base_url=None, api_key=None, reason="")` (frozen;
  `kind` `"direct"` or `"litellm"`), `DEFAULT_LITELLM_BASE_URL`, `current_route()` (the rule above,
  cached 60 s), `reset_route_cache()`, its own env-then-secrets reader, and
  `litellm_model(kind)` for `LITELLM_SCORECARD_MODEL` / `LITELLM_SUMMARY_MODEL` (defaults
  `scorecard-vision` / `summary`).
- `league_scorecard._post_ollama_generate`: when the route is LiteLLM, send the payload as the
  OpenAI request above (model from the payload, image `data:` URL with the sniffed type, default
  `image/jpeg`) and return `json.dumps({"response": <content>, "done": true})`, with the same
  `ScorecardRequestError` messages. Otherwise the current code. `_scorecard_model()` returns the
  scorecard alias on the LiteLLM route. A direct route whose reason is "LiteLLM unavailable" and
  no Ollama key raises `ScorecardRequestError("LiteLLM unavailable")`.
- `ai_summary`: `get_ai_config()` returns `(route key, summary alias)` on the LiteLLM route;
  `_call_ollama_chat` posts OpenAI format there and reads `choices[0].message.content`.
- `ScorecardReadTrace` gains `route: str = "direct"` (last, defaulted); the Lab caption appends
  ` · via LiteLLM` only for LiteLLM traces, so direct captions are unchanged.
- Tests `tests/test_llm_route.py`: no key → direct and `urlopen`/`socket.getaddrinfo` never
  called; base URL rules; health 200 / failure / timeout; cache and reset; the OpenAI request built
  for a schema and a `"json"` read; reply mapping and error mapping; summary on both routes; the
  caption on both routes.

## Piece 2: Elastic node group

Pods that don't fit get a new node, and idle nodes go away.

- Terraform: variables `node_min_count` (1) and `node_max_count` (3, validation `>= 1`);
  `scaling_config` desired `var.node_count`, min `var.node_min_count`, max `var.node_max_count`,
  with `lifecycle { ignore_changes = [scaling_config[0].desired_size] }`. Update
  `test_terraform_node_group_uses_node_variables`. `aws_eks_addon.pod_identity`
  (`eks-pod-identity-agent`); `aws_iam_role.cluster_autoscaler` trusted by
  `pods.eks.amazonaws.com` (`sts:AssumeRole`, `sts:TagSession`) with an inline policy for the
  autoscaler's AWS calls (autoscaling Describe*/SetDesiredCapacity/TerminateInstanceInAutoScalingGroup,
  ec2 DescribeLaunchTemplateVersions/DescribeInstanceTypes/DescribeImages/GetInstanceTypesFromInstanceRequirements,
  eks DescribeNodegroup); `aws_eks_pod_identity_association.cluster_autoscaler` (`kube-system`,
  `cluster-autoscaler`).
- `kubernetes/cluster-autoscaler.yaml` from the upstream example (envsubst `${EKS_CLUSTER_NAME}`),
  image v1.37.0, no IRSA annotation; `scripts/cluster-autoscaler-up.sh` (requires
  `EKS_CLUSTER_NAME`; apply, `rollout status`); deploy job step `Deploy cluster autoscaler` right
  after `Update kubeconfig for EKS`.
- `kubernetes/deploy.yaml` requests: `db` 100m/256Mi, `s3-storage` and `video-streaming`
  50m/128Mi. `kubernetes/gco-dev.yaml` pod template annotation
  `cluster-autoscaler.kubernetes.io/safe-to-evict: "true"`.
- Tests `tests/test_cluster_autoscaler.py`.

## Piece 3: LiteLLM gateway

The cluster runs a private LiteLLM that gco dev instances can call.

- `kubernetes/litellm.yaml` (envsubst `${LITELLM_SCORECARD_MODEL} ${LITELLM_SUMMARY_MODEL}`):
  Namespace `llm`; ConfigMap with the two aliases; Deployment (1 replica, the pinned image, the
  args above, `envFrom` the Secret, config mounted read-only at `/app/config.yaml`, emptyDir
  `/tmp`, pod `runAsNonRoot: true`, container `readOnlyRootFilesystem: true`,
  `allowPrivilegeEscalation: false`, requests 100m/1Gi, limit memory 1536Mi, readiness and
  liveness probes); Service (ClusterIP 4000); NetworkPolicy allowing ingress on 4000 only from
  namespaces labelled `app.kubernetes.io/part-of: gco-dev` and from `llm` itself.
- `scripts/litellm-up.sh`: requires `LITELLM_MASTER_KEY`, `LITELLM_OLLAMA_API_KEY`; models
  default `gemma4:31b-cloud`; applies the Secret (`--dry-run=client -o yaml | kubectl apply`) and
  the manifest, waits for rollout, then smoke-tests `/health/liveliness` from a short-lived pod in
  `llm`. Never prints the keys.
- Deploy job step `Deploy LiteLLM gateway` after `Deploy to EKS`, with the two repo secrets in
  `env:`; when `LITELLM_MASTER_KEY` is empty it prints a notice and skips (the gateway is optional).
- Tests `tests/test_litellm_gateway.py`.

## Piece 4: gco dev uses the gateway

A developer's instance goes through LiteLLM by default, or straight to Ollama when asked.

- `gco-dev.yaml`: input `llm` (choice `litellm`/`direct`, default `litellm`). For `litellm`, a
  preflight step fails unless `kubectl get deployment litellm -n llm` succeeds (message: deploy
  the gateway or use `llm: direct`); the start step passes `LITELLM_API_KEY` from
  `secrets.LITELLM_MASTER_KEY` and `LITELLM_BASE_URL=http://litellm.llm.svc.cluster.local:4000`
  and no `OLLAMA_API_KEY`. For `direct`, today's env. The summary says which.
- `gco-dev-up.sh`: optional `LITELLM_API_KEY`, `LITELLM_BASE_URL` written to `secrets.toml` and
  checked like the others.
- Tests `tests/test_gco_dev_llm.py`; existing gco dev tests keep passing.

# Scorecard approval

Players submit their own scorecards and an admin approves them. A LangGraph graph reads the card,
checks the read, pauses with `interrupt()` for the admin, and writes the approved score the same way
the League page's Save does. A Postgres checkpointer keeps paused submissions across restarts: Supabase
(session pooler) on Streamlit Community Cloud, and a per-instance database in the shared `litellm-db`
Postgres on EKS. Without its settings the feature is hidden and today's admin form is unchanged. Built
in 4 pieces, in order: pieces 1–3 in `ly2xxx/gco`, piece 4 in `ly2xxx/microservices-lab`; every piece
merges into `epic/scorecard-approval`.

## Rules for every piece

- **Off unless configured.** The feature is on only when both settings `GCO_CHECKPOINT_DB_URL` and
  `LEAGUE_UPLOAD_CODE` are non-empty (environment, then Streamlit secrets, via
  `league_scorecard._configured_value`). Off: nothing new renders, no database connection is made, and
  every existing page behaves exactly as today. A database that cannot be reached (for example a paused
  Supabase project) shows one info line with the reason; the admin score form still works.
- **Names**: module `scorecard_workflow.py`; table `scorecard_submissions`; statuses `pending`,
  `approved`, `rejected`; the LangGraph `thread_id` is the submission id
  `<created_at %Y%m%d%H%M%S>-<8 hex>`. Players prove nothing but the shared league code
  (`hmac.compare_digest`); they pick their own name from `data.PLAYERS`. Admins are `is_admin_user()`,
  named by `get_admin_name()`.
- **Graph state holds JSON-like data only** (ids, the read as plain dicts, checks, the decision). Images
  live in the table (`bytea`), never in checkpoints.
- **Write-back matches Save.** An approval writes the same row Save writes and replaces any row for the
  same Player, Tournament and Game, then uploads the card with `github_upload_image` under a name built
  from the submission's `created_at`, so a retried write-back is idempotent.
- **Tests**: pytest, no network. Use LangGraph's `InMemorySaver` and `InMemorySubmissionStore`, and
  patch the reader (`league_scorecard.read_league_scorecard_players`), `data.save_scores`,
  `data.load_scores` and `data.github_upload_image`. Postgres code is tested in
  `tests/test_scorecard_workflow_postgres.py`, skipped unless `GCO_TEST_DB_URL` is set. Fake values that
  look like keys are built at runtime. Existing tests keep passing unchanged unless a piece says so.
- **Never in scope**: player accounts or per-player PINs, editing a decided submission, e-mail or chat
  notifications, changes to the existing admin Save form or the Scorecard Lab.

## Facts the plan must not guess

Read from the code and spikes on 2026-12-06. Use these exactly.

- Libraries (spiked on Python 3.11 against Postgres 17): `langgraph` 1.2.25, `langgraph-checkpoint-postgres`
  3.2.1, `psycopg[binary]` 3.3.9, `psycopg-pool` 3.3.3. Imports: `from langgraph.graph import StateGraph,
  START, END`; `from langgraph.types import interrupt, Command`; `from langgraph.checkpoint.memory import
  InMemorySaver`; `from langgraph.checkpoint.postgres import PostgresSaver`. A pool:
  `ConnectionPool(url, min_size=1, max_size=2, kwargs={"autocommit": True, "prepare_threshold": 0,
  "row_factory": dict_row}, open=True)`; `PostgresSaver(pool)`, then `.setup()` once. `invoke` returns
  `"__interrupt__"` when paused; `app.get_state(cfg).next == ("request_approval",)` and
  `.tasks[0].interrupts[0].value` is the payload; `app.invoke(Command(resume=...), cfg)` continues; a
  finished thread has `.next == ()`. A second process resumes a thread the first paused; int dict keys
  survive.
- Dependencies are declared in three places: `requirements.txt` (Dockerfile and the SDLC pipeline install
  it), `pyproject.toml` `[project].dependencies`, and `uv.lock` (CI runs `uv sync`; regenerate with
  `uv lock`). `tests/test_dependency_floors.py` pins some locked versions; keep it passing.
- `league_scorecard.read_league_scorecard_players(image_bytes, mime_type) -> LeagueScorecardPlayersResult`
  (dataclass: `players: list[ScorecardPlayerEntry]`, `unavailable_reason`, `pars: dict[int,int]`,
  `notes`); `ScorecardPlayerEntry(index, label, found_fields, hole_scores: dict[int,int])`. Fields are
  normalised with `scorecard_field_updates(found_fields, known_venues=...)` and
  `venue_names_from_records(records)`; keys `LEAGUE_SCORECARD_FIELD_KEYS` = date, venue, net, gross,
  stableford, eagles, birdies, pars, bogeys, double_bogeys_or_worse. `normalize_mime_type(mime, bytes)`.
- Save (`pages/3_🏆_League.py`) builds this row: `Player, Tournament, Game ("Game N"), Game_No (int N),
  Date (ISO), Venue (stripped), Net_Score, Gross_Score, Stableford, Eagles, Birdies, Pars, Bogeys,
  Double_Bogeys, Updated_At ("%Y-%m-%d %H:%M"), Updated_By`; drops the old row for the same Player,
  Tournament and Game; `save_scores(df)` (CSV plus a background GitHub push); the card is
  `league_{t}_{g}_{p}_{%Y%m%d%H%M%S}.{ext}` with spaces as `_` via `github_upload_image(bytes, name)`;
  the eagles…double-bogey counts may not total more than 18. Defaults for a new round: Net 0, Gross 72,
  Stableford 36, counts 0. `data.LEAGUE_TOURNAMENTS = {"2026个人联赛": {"games": 6, ...}}`.
- League page: the admin block starts at `if is_admin_user():`; `theme.section`, `theme.flash`,
  `scorecard_check.render_scorecard_check(st, label, {"Par": pars}, {"Score": holes}, {"Score": gross})`.
  Page tests use `streamlit.testing.v1.AppTest` (`at.secrets[...]`); this Streamlit's AppTest may not
  drive `st.file_uploader` (the existing tests `pytest.skip` then).
- CI (`.github/workflows/ci.yml`): Python 3.11–3.13, `uv run pytest test_streamlit_app.py` and
  `uv run behave`; a container smoke test. The pipeline's test command is
  `python -m pytest -q && behave --format progress`.
- microservices-lab: Postgres is StatefulSet `litellm-db` in namespace `llm` (container `postgres`,
  superuser `litellm`, local socket trusted); NetworkPolicy `litellm-db` admits only pods `app: litellm`
  on 5432. gco dev namespaces are labelled `app.kubernetes.io/part-of: gco-dev` and named `gco-<user>`.
  `scripts/gco-dev-up.sh` writes optional settings to `secrets.toml` and rejects values with `"`, `\` or a
  line break. `gco-dev.yaml` steps: `Deploy LiteLLM gateway` (gateway route), `Start or update gco dev
  instance with LiteLLM`, `Destroy instance` (`scripts/gco-dev-down.sh`); `scripts/gco-dev-sweep.sh`
  deletes expired namespaces. `tests/test_gco_dev_workflow.py` allows only the secrets it names.

## Done

- Piece 1 (gco #150, follow-up #151): `scorecard_workflow.py` — `workflow_enabled()`, `upload_code_matches(code)`,
  `MAX_IMAGE_BYTES`, `Submission` (game is an int), `InMemorySubmissionStore`, `PostgresSubmissionStore`,
  `build_graph(store, *, checkpointer, read, write)`, `submit_scorecard(...)` (raises `ValueError` with a
  readable message), `review(app, id)` → `{"submission_id", "read", "checks"}` or None (`read["players"][i]`
  has `index`, `label`, `found_fields`, `hole_scores`, and normalised `fields`; `read["pars"]`; check types
  `unreadable_card`, `no_players`, `hole_total_mismatch`, `existing_score`, `write_failed`),
  `decide(app, store, id, *, action, fields, admin, reason)` → `approved`, `rejected`, `invalid`,
  `not_waiting` or `failed` (a failed write stays pending; approving again retries), `open_workflow()` →
  None (off) or `Workflow(app, store, unavailable_reason)` (takes ~10 s to report an unreachable database:
  cache it in Streamlit with `st.cache_resource(ttl=300)` so a paused database is retried). Tests
  `tests/test_scorecard_workflow.py` (helpers `_settings`, `league`, `no_scores`, `FakeRead`, `_readable`,
  `FIELDS`) and `tests/test_scorecard_workflow_postgres.py`; CI job `postgres`.

- Piece 2 (gco #156, follow-up #157): League page section `📤 提交记分卡 Submit your scorecard` just before
  `if is_admin_user():`. `_open_workflow_cached()` (`st.cache_resource(ttl=300)`) wraps `open_workflow()`;
  the code gate sets `st.session_state["_gco_upload_code_ok"]`; widget keys `_gco_upload_code`,
  `_gco_submit_player`, `_gco_submit_tournament`, `_gco_submit_game` (ints shown as `Game N`),
  `_gco_submit_card`, `_gco_submit_scorecard`; labels are bilingual and distinct from the admin form's
  (existing tests find admin widgets by label). The page imports and, after a redeploy, reloads
  `scorecard_workflow` below the `league_scorecard` reload block (`scorecard_workflow.LOADED_FROM_MTIME`).
  Tests `tests/test_scorecard_submit_ui.py`: fixture `league_page(enabled, workflow, code_ok, session)`
  (patches `scorecard_workflow` functions, clears `st.cache_resource`), `FakeStore`, `_available(store)`;
  patch only `data.PLAYERS` (the page's leaderboard needs `LEAGUE_TOURNAMENTS`'s `period`).

- Piece 3 (gco #164, follow-up #165): admin expander `🗂️ 待审核计分卡 Pending scorecards (N)` before `Record / Edit
  Scores` (picker keyed by submission id; `Player on the card` picker, none picked when no label matches); a form
  prefilled from the picked column, then the saved round, then Save's defaults; `✅ 通过 Approve` / `❌ 拒绝 Reject`
  call only `scorecard_workflow.decide` and flash the outcome. README `## Scorecard submissions`. Tests
  `tests/test_scorecard_review_ui.py`, including Approve through the real graph and write-back.

- Piece 4 (microservices-lab #160): `scripts/gco-dev-db.sh create|drop <namespace>` (database and role
  `${namespace//-/_}` in `litellm-db`; create prints only the URL); NetworkPolicy `litellm-db` also admits gco dev
  namespaces; `gco-dev.yaml` step `Create gco checkpoint database` (gateway route, URL masked into `$GITHUB_ENV`)
  and the LiteLLM start step passes `GCO_CHECKPOINT_DB_URL` and `LEAGUE_UPLOAD_CODE` (secret
  `GCO_LEAGUE_UPLOAD_CODE`); `gco-dev-up.sh` writes them to `secrets.toml`; `down` and the sweep drop the database
  (a failure warns). Tests `tests/test_gco_dev_checkpoint_db.py`.

## Piece 1: The approval workflow

`scorecard_workflow.py` submits, pauses and decides a scorecard, durable in Postgres; no screens yet.

- Settings: `workflow_enabled() -> bool`; `upload_code_matches(code) -> bool`; `MAX_IMAGE_BYTES = 10 MiB`.
- `Submission` (frozen dataclass: id, player, tournament, game, mime_type, file_name, status, created_at,
  decided_by, decided_at, reason). `SubmissionStore` protocol: `add(submission, image_bytes)`, `get(id)`,
  `image(id)`, `list(status=None, player=None)` newest first, `decide(id, status, decided_by, reason) ->
  bool` (only from `pending`). `InMemorySubmissionStore` and `PostgresSubmissionStore(pool)` with
  `setup()` (`CREATE TABLE IF NOT EXISTS`).
- `build_graph(store, *, checkpointer, read=..., write=...)`: `read_card` → `validate` → (unreadable and
  fewer than 2 attempts → `read_card`) → `request_approval` (`interrupt({"submission_id", "read",
  "checks"})`) → approve: `write_back`, reject: `record_rejection`. `validate` normalises each player's
  fields with known venues from `load_scores()` and lists checks: unreadable, no players, a player's hole
  total differs from their gross, the round already has a score (Gross > 0) that approval will replace.
- `submit_scorecard(app, store, *, player, tournament, game, image_bytes, mime_type, file_name) ->
  Submission` (rejects an unknown player, tournament or game, an empty or oversized image, a non-image
  type); `review(app, submission_id) -> dict | None` (the interrupt payload, or None when not waiting);
  `decide(app, store, submission_id, *, action, fields, admin, reason="") -> str` ("approve" needs all ten
  field keys and counts ≤ 18; refuses a submission that is not waiting).
- `score_row(...)`, `upsert_score(df, row)`, `write_approved_score(submission, fields, image_bytes, admin)`.
- `open_workflow() -> Workflow(app, store, unavailable_reason)` from the settings (Postgres pool,
  `PostgresSaver.setup()`, store `setup()`), or `None` when off.
- Dependencies in all three files; CI job `postgres` (service `postgres:17-alpine`, `GCO_TEST_DB_URL`)
  runs `tests/test_scorecard_workflow_postgres.py` (pause in one saver, resume in a new pool).
- Tests `tests/test_scorecard_workflow.py`.

## Piece 2: Players submit a scorecard

On the League page, players hand in their card and see what happened to it.

- A section `📤 提交记分卡 Submit your scorecard`, rendered only when `workflow_enabled()`, for everyone,
  before the admin block. `open_workflow()` is cached with `st.cache_resource`; an unavailable workflow
  shows one `st.info` with its reason and nothing else.
- League code (`type="password"`), remembered in `st.session_state["_gco_upload_code_ok"]`; a wrong code
  shows an error and nothing else. Then player, tournament, game, the card, and `Submit` (spinner while it
  is read) → `submit_scorecard`; flash `已提交，等待管理员审核 Submitted — waiting for admin approval`.
- `My submissions` for the chosen player: status, tournament and game, submitted time, decided by and the
  rejection reason.
- Tests `tests/test_scorecard_submit_ui.py` (AppTest: off → no section; wrong code; code then form; list).

## Piece 3: Admins review and approve

Admins see pending cards, check the read against the image, edit, then approve or reject.

- In the admin block, before `Record / Edit Scores`: expander `🗂️ 待审核计分卡 Pending scorecards (N)`
  when `workflow_enabled()`. Pick a submission (`player · tournament game · submitted`); the card image
  from the store beside `render_scorecard_check` for the player picked on the card; the checks as
  warnings.
- A form prefilled from that player's normalised fields over the round's existing score or the defaults;
  `Approve` → `decide(..., "approve", fields, get_admin_name())`; `Reject` needs a reason. Flash the
  outcome and rerun; a submission another admin already decided shows that, not an error.
- README `## Scorecard submissions`: the two settings, Supabase's session-pooler URL, what players and
  admins do, and that a paused Supabase project only disables this feature.
- Tests `tests/test_scorecard_review_ui.py`.

## Piece 4: gco dev instances get a checkpoint database

On EKS, a `gco dev` instance on the gateway route gets its own database in the shared Postgres.

- `scripts/gco-dev-db.sh create|drop <namespace>` (namespace `^gco-[a-z0-9-]+$`; database and role
  `${namespace//-/_}`). `create`: a new `openssl rand -hex 24` password, role created or its password
  reset, database created if missing (owner the role), via `kubectl exec -i -n llm statefulset/litellm-db
  -c postgres -- psql -v ON_ERROR_STOP=1 -U litellm -d litellm` with SQL on stdin; prints only
  `postgresql://<role>:<pw>@litellm-db.llm.svc.cluster.local:5432/<db>`. `drop`: `DROP DATABASE IF EXISTS
  … WITH (FORCE)`, `DROP ROLE IF EXISTS`; success when `llm` or `litellm-db` is absent.
- NetworkPolicy `litellm-db` also admits namespaces labelled `app.kubernetes.io/part-of: gco-dev` on 5432.
- `gco-dev.yaml`: `Create gco checkpoint database` after `Deploy LiteLLM gateway` (gateway route): masks
  the URL (`::add-mask::`) and adds it to `$GITHUB_ENV`; the LiteLLM start step passes
  `GCO_CHECKPOINT_DB_URL` and `LEAGUE_UPLOAD_CODE: ${{ secrets.GCO_LEAGUE_UPLOAD_CODE }}`, which
  `gco-dev-up.sh` writes to `secrets.toml` and validates. `Destroy instance` and the sweep also drop the
  instance's database.
- README: the new secret. Tests `tests/test_gco_dev_checkpoint_db.py`; allow `GCO_LEAGUE_UPLOAD_CODE` in
  `tests/test_gco_dev_workflow.py`.

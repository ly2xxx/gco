<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/scorecard-approval.md#rules-for-every-piece,docs/scorecard-approval.md#facts-the-plan-must-not-guess,docs/scorecard-approval.md#piece-1@e0ecf2b -->
## Approach
The smallest satisfying change is one new `scorecard_workflow.py` built in four reviewable slices: dependency/configuration and submission storage first, then the LangGraph read/validate/pause path, then review decisions and Save-equivalent write-back, then the Postgres store/checkpointer and durable resume plus CI. Existing pages and tests stay untouched; the workflow is dormant unless both settings are non-empty.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| With both `GCO_CHECKPOINT_DB_URL` and `LEAGUE_UPLOAD_CODE` configured, `open_workflow()` returns a workflow backed by a Postgres submission store and checkpointer; with either missing, it returns nothing and makes no database connection. | 1–9, 39, 40 | 1, 4 |
| `submit_scorecard` stores a valid image for a known player with a `<created_at %Y%m%d%H%M%S>-<8 hex>` id and `pending` status, and rejects an unknown player, tournament or game, an empty or over-10-MiB image, and a non-image type. | 10–17 | 1 |
| The graph reads the card, checks for unreadable cards, no players, hole totals differing from gross, and an existing score that approval will replace, retrying an unreadable card fewer than 2 attempts before pausing at `request_approval` with `submission_id`, `read` and `checks`. | 18–25 | 2 |
| `review` returns the interrupt payload only while a submission is waiting; `decide` refuses a submission that is not waiting, approve requires all ten field keys and counts ≤ 18, and reject records `decided_by`, time and reason. | 26–32 | 2, 3 |
| Approval writes back the same row Save writes, replaces any row for the same Player, Tournament and Game, uploads the card under a name built from the submission's `created_at`, and a thread paused in one Postgres saver/pool resumes in a new one and finishes with no next step. | 33–38 | 3, 4 |
| The existing tests still pass. | 41 | 1–4 |

## Phase 1: Configuration, dependencies, submissions and in-memory store
<!-- phase: 1 -->
<!-- targets: requirements.txt, pyproject.toml, uv.lock, scorecard_workflow.py, tests/test_scorecard_workflow.py -->
<!-- frozen: tests/test_dependency_floors.py, test_streamlit_app.py -->

**Goal:** The repository declares the workflow dependencies and `scorecard_workflow.py` can validate configuration, submit a scorecard to an in-memory store, and enforce every submission rejection rule.

**Changes:**
- `requirements.txt`: append exactly:
  - `langgraph==1.2.25`
  - `langgraph-checkpoint-postgres==3.2.1`
  - `psycopg[binary]==3.3.9`
  - `psycopg-pool==3.3.3`
- `pyproject.toml`: add the same four exact strings to `[project].dependencies`.
- `uv.lock`: regenerate with `uv lock` after the pyproject edit; the lock must contain `langgraph` 1.2.25, `langgraph-checkpoint-postgres` 3.2.1, `psycopg` 3.3.9 and `psycopg-pool` 3.3.3. Do not hand-edit generated package blocks.
- `scorecard_workflow.py`: create the module with:
  - `from __future__ import annotations`, `import hmac`, `import uuid`, `from dataclasses import dataclass, replace`, `from datetime import datetime, timezone`, `from typing import Any, Mapping, Protocol`, `import data`, `import league_scorecard`.
  - `MAX_IMAGE_BYTES: int = 10 * 1024 * 1024`.
  - `def _setting(name: str) -> str:` calling `league_scorecard._configured_value(name)` and returning `"" if value is None else str(value).strip()`.
  - `def workflow_enabled() -> bool:` returning `bool(_setting("GCO_CHECKPOINT_DB_URL") and _setting("LEAGUE_UPLOAD_CODE"))`.
  - `def upload_code_matches(code: str) -> bool:` returning `bool(configured and hmac.compare_digest(configured, str(code)))` where `configured = _setting("LEAGUE_UPLOAD_CODE")`.
  - `@dataclass(frozen=True) class Submission:` with fields in this order and these annotations: `id: str`, `player: str`, `tournament: str`, `game: int`, `mime_type: str`, `file_name: str`, `status: str`, `created_at: datetime`, `decided_by: str | None = None`, `decided_at: datetime | None = None`, `reason: str = ""`.
  - `class SubmissionStore(Protocol):` with exactly:
    - `def add(self, submission: Submission, image_bytes: bytes) -> None: ...`
    - `def get(self, id: str) -> Submission | None: ...`
    - `def image(self, id: str) -> bytes | None: ...`
    - `def list(self, status: str | None = None, player: str | None = None) -> list[Submission]: ...`
    - `def decide(self, id: str, status: str, decided_by: str, reason: str) -> bool: ...`
  - `class InMemorySubmissionStore:` storing `self._submissions: dict[str, Submission] = {}` and `self._images: dict[str, bytes] = {}`. `add` raises `ValueError("duplicate submission id")` if the id exists; `get` returns `Submission | None`; `image` returns `bytes | None`; `list` filters by optional `status` and `player`, sorts newest first by `(created_at, id)` descending; `decide` returns `False` unless the stored status is `"pending"` and `status` is `"approved"` or `"rejected"`, otherwise replaces the record with `decided_at=datetime.now(timezone.utc)` and returns `True`.
  - `def submit_scorecard(app: Any, store: SubmissionStore, *, player: str, tournament: str, game: int, image_bytes: bytes, mime_type: str, file_name: str) -> Submission:` converting `image_bytes` with `bytes(image_bytes)`, rejecting with `ValueError` when `player not in data.PLAYERS`, when `tournament not in data.LEAGUE_TOURNAMENTS`, when `int(game) < 1` or `int(game) > int(data.LEAGUE_TOURNAMENTS[tournament]["games"])`, when the image is empty or `len(image_bytes) > MAX_IMAGE_BYTES`, or when `league_scorecard.normalize_mime_type(mime_type, image_bytes)` is falsey or does not start with `"image/"`. Store the normalized MIME type. Create `created_at = datetime.now(timezone.utc)`, id `f"{created_at:%Y%m%d%H%M%S}-{uuid.uuid4().hex[:8]}"`, status `"pending"`, reason `""`; call `store.add`; if `app is not None`, call `app.invoke({"submission_id": submission.id}, {"configurable": {"thread_id": submission.id}})`; return the submission.
- `tests/test_scorecard_workflow.py`: create the first test module with pytest and monkeypatch only; use `InMemorySubmissionStore`, not Postgres or LangGraph yet.

**Definition of done:**
- [ ] `tests/test_scorecard_workflow.py`, `test_workflow_enabled_requires_both_settings`: monkeypatch `league_scorecard._configured_value` with a dict lookup; assert `True` only when both names return non-empty strings, and `False` when either is missing or empty. Teardown is pytest monkeypatch restoration.
- [ ] `tests/test_scorecard_workflow.py`, `test_upload_code_matches_uses_hmac_compare_digest`: monkeypatch `LEAGUE_UPLOAD_CODE`; exact code returns `True`, different code returns `False`, empty configured code returns `False` for any input.
- [ ] `tests/test_scorecard_workflow.py`, `test_submit_valid_scorecard_stores_pending_submission_and_image`: monkeypatch `data.PLAYERS = ["Neo"]`, `data.LEAGUE_TOURNAMENTS = {"2026个人联赛": {"games": 6}}`, and `league_scorecard.normalize_mime_type` to return `"image/jpeg"`; call `submit_scorecard(None, store, player="Neo", tournament="2026个人联赛", game=1, image_bytes=b"jpeg", mime_type="image/jpeg", file_name="card.jpg")`; assert the returned id matches `^\d{14}-[0-9a-f]{8}$`, `store.get(id).status == "pending"`, and `store.image(id) == b"jpeg"`.
- [ ] `tests/test_scorecard_workflow.py`, `test_submit_rejects_invalid_inputs_without_adding`: use `pytest.mark.parametrize` over unknown player, unknown tournament, game `0`, game above `games`, empty image, `MAX_IMAGE_BYTES + 1` bytes, and a non-image MIME result; each call uses `pytest.raises(ValueError)` and asserts `store.list() == []`. Monkeypatch restores all module attributes.
- [ ] `tests/test_scorecard_workflow.py`, `test_in_memory_store_lists_newest_first_and_decides_only_pending`: add two submissions with different `created_at` values; assert `store.list()[0].id` is the newer id; `store.decide(old_id, "approved", "Admin", "") is True`; second decide returns `False`; status, `decided_by`, `decided_at` and `reason` match.
- [ ] `python -m pytest tests/test_dependency_floors.py -v` still passes unchanged.

**Verify:**
```bash
python -m pytest tests/test_scorecard_workflow.py tests/test_dependency_floors.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Read, validate, pause and review
<!-- phase: 2 -->
<!-- targets: scorecard_workflow.py, tests/test_scorecard_workflow.py -->
<!-- frozen: requirements.txt, pyproject.toml, uv.lock, tests/test_dependency_floors.py, test_streamlit_app.py -->

**Goal:** A submitted scorecard runs through a LangGraph graph, retries an unreadable read once, pauses at `request_approval` with exactly `submission_id`, `read` and `checks`, and `review` returns that payload only while the thread is waiting.

**Changes:**
- `scorecard_workflow.py`: add `from dataclasses import asdict, is_dataclass`, `import pandas as pd`, `from typing import Callable, TypedDict`, `from langgraph.graph import StateGraph, START, END`, `from langgraph.types import interrupt`. Add `class GraphState(TypedDict, total=False): submission_id: str; attempts: int; read: dict[str, Any]; checks: list[dict[str, Any]]; decision: dict[str, Any]`.
- `scorecard_workflow.py`: add `def _thread_config(submission_id: str) -> dict[str, dict[str, str]]:` returning `{"configurable": {"thread_id": submission_id}}`.
- `scorecard_workflow.py`: add `def _result_to_dict(result: Any) -> dict[str, Any]:` returning `result` unchanged when already a dict, `asdict(result)` when `is_dataclass(result)`, otherwise `{"players": [], "unavailable_reason": str(result), "pars": {}, "notes": []}`.
- `scorecard_workflow.py`: add `_read_card_node(store, read)` returning a node callable. It loads `submission = store.get(state["submission_id"])`; if missing, returns `{"attempts": previous + 1, "read": {"players": [], "unavailable_reason": "submission not found", "pars": {}, "notes": []}}`; otherwise loads `image = store.image(submission.id)`, calls `read(image, submission.mime_type)`, catches `Exception` into an unreadable result dict, and increments `attempts` by 1. It never stores `image` in state.
- `scorecard_workflow.py`: add `_validate_node(store)` returning a node callable. It loads `scores = data.load_scores()` once and `known_venues = league_scorecard.venue_names_from_records(scores.to_dict("records"))`. It builds `checks: list[dict[str, Any]]`:
  - `{"type": "unreadable_card", "message": read.get("unavailable_reason") or "card could not be read"}` when `read.get("unavailable_reason")` is truthy.
  - `{"type": "no_players", "message": "No players were read from the scorecard"}` when `read.get("players")` is empty.
  - for each player dict, `fields = league_scorecard.scorecard_field_updates(player.get("found_fields", {}), known_venues=known_venues)`; when `player.get("hole_scores")` is non-empty and `sum(int(v) for v in hole_scores.values()) != int(fields.get("gross") or 0)`, append `{"type": "hole_total_mismatch", "player": player.get("label", ""), "holes": holes_total, "gross": gross}`.
  - when `data.load_scores()` has a row with `Player == submission.player`, `Tournament == submission.tournament`, `Game == f"Game {submission.game}"` and `Gross_Score > 0`, append `{"type": "existing_score", "player": submission.player, "message": "Approval will replace the existing score"}`.
- `scorecard_workflow.py`: add `_request_approval_node` calling `interrupt({"submission_id": state["submission_id"], "read": state["read"], "checks": state["checks"]})`; return `{"decision": decision}` when resumed with a dict, otherwise `{}`.
- `scorecard_workflow.py`: add `_route_after_validate(state) -> str` returning `"read_card"` when any check has `type == "unreadable_card"` and `state.get("attempts", 0) < 2`, otherwise `"request_approval"`.
- `scorecard_workflow.py`: add `def build_graph(store: SubmissionStore, *, checkpointer: Any, read: Callable[[bytes, str], Any] = league_scorecard.read_league_scorecard_players, write: Callable[[Submission, Mapping[str, Any], bytes, str], None] | None = None) -> Any:`. Build `StateGraph(GraphState)`, add nodes `read_card`, `validate`, `request_approval`, edges `START -> read_card -> validate`, conditional edge from `validate` to `read_card`/`request_approval`, and `request_approval -> END`. Compile with `checkpointer=checkpointer`. Phase 3 will replace the `write` default and add decision nodes.
- `scorecard_workflow.py`: add `def review(app: Any, submission_id: str) -> dict[str, Any] | None:`. Get `state = app.get_state(_thread_config(submission_id))`; return `None` unless `state.next == ("request_approval",)`, `state.tasks` is non-empty, and `state.tasks[0].interrupts` is non-empty; otherwise return `state.tasks[0].interrupts[0].value` when it is a dict.
- `tests/test_scorecard_workflow.py`: extend with LangGraph tests using `from langgraph.checkpoint.memory import InMemorySaver`, `from langgraph.types import Command` only later, and `league_scorecard.LeagueScorecardPlayersResult` / `ScorecardPlayerEntry` fake readers.

**Definition of done:**
- [ ] `tests/test_scorecard_workflow.py`, `test_graph_pauses_at_request_approval_with_exact_payload`: build `app = build_graph(store, checkpointer=InMemorySaver(), read=fake_read, write=lambda *args: None)`, submit via `submit_scorecard(app, store, ...)`, then assert `app.get_state(_config).next == ("request_approval",)` and `set(review(app, submission.id)) == {"submission_id", "read", "checks"}`.
- [ ] `tests/test_scorecard_workflow.py`, `test_unreadable_retries_once_then_pauses`: fake reader returns `unavailable_reason="blur"` on call 1 and a readable result on call 2; assert `fake_read.call_count == 2`, graph next is `("request_approval",)`, and checks do not include `unreadable_card` after the successful retry.
- [ ] `tests/test_scorecard_workflow.py`, `test_unreadable_twice_pauses_with_unreadable_check`: fake reader always returns `unavailable_reason="blur"`; assert call count is exactly 2, graph next is `("request_approval",)`, and checks include `{"type": "unreadable_card"}`.
- [ ] `tests/test_scorecard_workflow.py`, `test_checks_include_no_players_hole_mismatch_and_existing_score`: three focused cases using `data.load_scores` monkeypatched to an empty frame or a frame containing `Player="Neo"`, `Tournament="2026个人联赛"`, `Game="Game 1"`, `Gross_Score=80`; assert checks include `no_players`, `hole_total_mismatch`, and `existing_score` respectively.
- [ ] `tests/test_scorecard_workflow.py`, `test_checkpoint_values_do_not_contain_image_bytes`: submit with `image_bytes=b"unique-image-bytes"`; recursively walk `app.get_state(_config).values` and assert neither `bytes` equal to the image nor a `repr` containing the image bytes appears.
- [ ] `tests/test_scorecard_workflow.py`, `test_review_returns_none_when_not_waiting_or_unknown`: assert `review(app, "unknown") is None` and `review(app, pending_but_never_invoked_id) is None`. No background threads or servers are started; `InMemorySaver` is in-process.

**Verify:**
```bash
python -m pytest tests/test_scorecard_workflow.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Decisions and Save-equivalent write-back
<!-- phase: 3 -->
<!-- targets: scorecard_workflow.py, tests/test_scorecard_workflow.py -->
<!-- frozen: requirements.txt, pyproject.toml, uv.lock, tests/test_dependency_floors.py, test_streamlit_app.py -->

**Goal:** Approving a waiting submission writes the exact League Save row, replaces the same Player/Tournament/Game row, uploads a deterministic card name, and rejecting records the admin, time and reason.

**Changes:**
- `scorecard_workflow.py`: add `import mimetypes`, `from pathlib import Path`. Import `Command` from `langgraph.types`.
- `scorecard_workflow.py`: add `def score_row(submission: Submission, fields: Mapping[str, Any], admin: str) -> dict[str, Any]:` returning exactly:
  - `"Player": submission.player`
  - `"Tournament": submission.tournament`
  - `"Game": f"Game {submission.game}"`
  - `"Game_No": int(submission.game)`
  - `"Date": _iso_date(fields["date"])`
  - `"Venue": str(fields["venue"]).strip()`
  - `"Net_Score": int(fields["net"])`
  - `"Gross_Score": int(fields["gross"])`
  - `"Stableford": int(fields["stableford"])`
  - `"Eagles": int(fields["eagles"])`
  - `"Birdies": int(fields["birdies"])`
  - `"Pars": int(fields["pars"])`
  - `"Bogeys": int(fields["bogeys"])`
  - `"Double_Bogeys": int(fields["double_bogeys_or_worse"])`
  - `"Updated_At": datetime.now().strftime("%Y-%m-%d %H:%M")`
  - `"Updated_By": admin`
  Add `_iso_date(value)`: return `value.isoformat()` for `datetime.date`/`datetime.datetime`, otherwise `str(value)`.
- `scorecard_workflow.py`: add `def upsert_score(df: pd.DataFrame, row: Mapping[str, Any]) -> pd.DataFrame:` copying input, dropping rows where `Player`, `Tournament` and `Game` all match `row`, concatenating `pd.DataFrame([row])`, and resetting index with `ignore_index=True`.
- `scorecard_workflow.py`: add `_upload_name(submission: Submission) -> str`. Build `stem = f"league_{submission.tournament}_Game {submission.game}_{submission.player}_{submission.created_at:%Y%m%d%H%M%S}"`; use `Path(submission.file_name).suffix.lower()` or `mimetypes.guess_extension(submission.mime_type)` or `".jpg"`; return `(stem + ext).replace(" ", "_")`.
- `scorecard_workflow.py`: add `def write_approved_score(submission: Submission, fields: Mapping[str, Any], image_bytes: bytes, admin: str) -> None:` calling `data.load_scores()`, `score_row`, `upsert_score`, `data.save_scores(updated)`, then `data.github_upload_image(image_bytes, _upload_name(submission))`.
- `scorecard_workflow.py`: add `_valid_approval_fields(fields: Mapping[str, Any] | None) -> bool` requiring all keys in `league_scorecard.LEAGUE_SCORECARD_FIELD_KEYS` and `sum(int(fields[key]) for key in ("eagles","birdies","pars","bogeys","double_bogeys_or_worse")) <= 18`.
- `scorecard_workflow.py`: add `def decide(app: Any, store: SubmissionStore, submission_id: str, *, action: str, fields: Mapping[str, Any] | None, admin: str, reason: str = "") -> str:`. Return `"not_waiting"` when `store.get(submission_id)` is missing or not `"pending"` or `review(app, submission_id)` is `None`; return `"invalid"` when action is not `"approve"`/`"reject"` or approve fields fail `_valid_approval_fields`; otherwise `app.invoke(Command(resume={"action": action, "fields": dict(fields or {}), "admin": admin, "reason": reason}), _thread_config(submission_id))` and return `"approved"` for approve or `"rejected"` for reject.
- `scorecard_workflow.py`: change `build_graph` default to `write: Callable[[Submission, Mapping[str, Any], bytes, str], None] = write_approved_score`. Add `write_back(state)` node: load submission and image from store, call `write(submission, decision["fields"], image, decision["admin"])`, then `store.decide(submission_id, "approved", decision["admin"], "")`. Add `record_rejection(state)` node: `store.decide(submission_id, "rejected", decision["admin"], decision["reason"])`. Add `_route_decision(state)` returning `"write_back"` for `{"action": "approve"}` and `"record_rejection"` otherwise. Add conditional edge after `request_approval` to those nodes, each to `END`.
- `tests/test_scorecard_workflow.py`: add decision, row, write-back and idempotency tests with `monkeypatch.setattr("data.load_scores", ...)`, `"data.save_scores"`, `"data.github_upload_image"`.

**Definition of done:**
- [ ] `tests/test_scorecard_workflow.py`, `test_decide_approve_requires_all_ten_fields_and_counts_at_most_18`: build a waiting app with `write=lambda *args: captured.append(args)`, call `decide(..., action="approve", fields=missing_one_field, ...)`, assert `captured == []` and stored status remains `"pending"`; repeat with counts totalling 19 and assert no write.
- [ ] `tests/test_scorecard_workflow.py`, `test_decide_approve_writes_and_marks_approved`: valid ten fields and counts total 18; assert `captured` has one call, stored status `"approved"`, and `decide` returns `"approved"`.
- [ ] `tests/test_scorecard_workflow.py`, `test_decide_reject_records_admin_time_and_reason`: call `decide(..., action="reject", fields=None, admin="Admin", reason="blurry")`; assert stored status `"rejected"`, `decided_by == "Admin"`, `decided_at is not None`, `reason == "blurry"`.
- [ ] `tests/test_scorecard_workflow.py`, `test_decide_refuses_non_waiting_submission`: call `decide` for an id that has not been invoked and for an already approved id; assert return `"not_waiting"` and status unchanged.
- [ ] `tests/test_scorecard_workflow.py`, `test_score_row_matches_save_mapping`: fixed `Submission(game=3, tournament="2026个人联赛", player="Neo")`, fields with `date=date(2026, 6, 23)`, `venue="  Course A  "`; assert all row keys and exact values, including `Game == "Game 3"`, `Game_No == 3`, `Date == "2026-06-23"`, `Venue == "Course A"`, `Updated_By == "Admin"`, and `Updated_At` matches `%Y-%m-%d %H:%M`.
- [ ] `tests/test_scorecard_workflow.py`, `test_write_approved_score_replaces_existing_row_and_is_idempotent`: monkeypatch `data.load_scores` to a frame containing an old row for the same Player/Tournament/Game and `data.save_scores` to append frames; monkeypatch `data.github_upload_image` to append `(bytes, name)`. Call `write_approved_score` twice; assert the last saved frame has exactly one row for the key and it equals `score_row`; assert both upload names are equal and start with `league_2026个人联赛_Game_1_Neo_<created_at:%Y%m%d%H%M%S>.`.
- [ ] No background threads or servers; monkeypatch restores `data` functions automatically.

**Verify:**
```bash
python -m pytest tests/test_scorecard_workflow.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Postgres store, durable resume and CI
<!-- phase: 4 -->
<!-- targets: scorecard_workflow.py, tests/test_scorecard_workflow.py, tests/test_scorecard_workflow_postgres.py, .github/workflows/ci.yml -->
<!-- frozen: requirements.txt, pyproject.toml, uv.lock, tests/test_dependency_floors.py, test_streamlit_app.py -->

**Goal:** `open_workflow()` returns a Postgres-backed workflow only when configured, fails soft with a non-empty reason when Postgres is unreachable, and a thread paused in one Postgres saver/pool resumes in a new one with `next == ()`.

**Changes:**
- `scorecard_workflow.py`: add `from psycopg.rows import dict_row`, `from psycopg_pool import ConnectionPool`, `from langgraph.checkpoint.postgres import PostgresSaver`.
- `scorecard_workflow.py`: add `class PostgresSubmissionStore:` with `__init__(self, pool: ConnectionPool) -> None`. `setup()` executes:
  `CREATE TABLE IF NOT EXISTS scorecard_submissions (id TEXT PRIMARY KEY, player TEXT NOT NULL, tournament TEXT NOT NULL, game INTEGER NOT NULL, mime_type TEXT NOT NULL, file_name TEXT NOT NULL, status TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL, decided_by TEXT, decided_at TIMESTAMPTZ, reason TEXT NOT NULL DEFAULT '', image_bytes BYTEA NOT NULL)`.
  Implement `add`, `get`, `image`, `list`, `decide` with `with self._pool.connection() as conn: with conn.cursor() as cur:` and `dict_row` rows. `get` constructs `Submission` with `created_at`, `decided_at` datetimes and integer `game`. `image` returns `bytes(row["image_bytes"])` or `None`. `list` filters optional `status`/`player`, orders `created_at DESC, id DESC`. `decide` runs `UPDATE ... SET status=%s, decided_by=%s, decided_at=NOW(), reason=%s WHERE id=%s AND status='pending'` and returns `cur.rowcount == 1`.
- `scorecard_workflow.py`: add `@dataclass(frozen=True) class Workflow:` fields `app: Any | None`, `store: SubmissionStore | None`, `unavailable_reason: str = ""`.
- `scorecard_workflow.py`: add `def open_workflow() -> Workflow | None:`. Return `None` immediately when `not workflow_enabled()`, before importing/connecting/constructing any pool. When enabled, read `url = _setting("GCO_CHECKPOINT_DB_URL")`, create `ConnectionPool(url, min_size=1, max_size=2, kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}, open=True)`, create `store = PostgresSubmissionStore(pool)`, create `checkpointer = PostgresSaver(pool)`, call `checkpointer.setup()` then `store.setup()`, build `app = build_graph(store, checkpointer=checkpointer)`, and return `Workflow(app=app, store=store, unavailable_reason="")`. Catch `Exception as exc`, close the pool if created, and return `Workflow(app=None, store=None, unavailable_reason=str(exc) or "Postgres unavailable")`.
- `tests/test_scorecard_workflow.py`: add `test_open_workflow_returns_none_and_makes_no_connection_when_disabled`, `test_open_workflow_builds_postgres_workflow_when_enabled`, and `test_open_workflow_returns_unavailable_reason_on_connection_failure` using `monkeypatch.setattr("league_scorecard._configured_value", ...)`, fake `ConnectionPool`, fake `PostgresSaver`, and fake `PostgresSubmissionStore`.
- `tests/test_scorecard_workflow_postgres.py`: create a module with `pytestmark = pytest.mark.skipif(not os.getenv("GCO_TEST_DB_URL"), reason="GCO_TEST_DB_URL not set")`. Add helper `_pool()` returning `ConnectionPool(os.environ["GCO_TEST_DB_URL"], min_size=1, max_size=2, kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}, open=True)`. Every test closes pools in `finally`.
- `.github/workflows/ci.yml`: add job `postgres` with service `postgres:17-alpine`, env `POSTGRES_USER=postgres`, `POSTGRES_PASSWORD=postgres`, `POSTGRES_DB=gco_test`, port `5432:5432`, health check `pg_isready`, env `GCO_TEST_DB_URL=postgresql://postgres:postgres@localhost:5432/gco_test`, steps `actions/checkout@v4`, `astral-sh/setup-uv@v6`, `uv sync --all-groups`, and `uv run pytest tests/test_scorecard_workflow_postgres.py -v`.

**Definition of done:**
- [ ] `tests/test_scorecard_workflow.py`, `test_open_workflow_returns_none_and_makes_no_connection_when_disabled`: monkeypatch `_configured_value` to return `""` for one or both names and monkeypatch `ConnectionPool` to raise `AssertionError("must not connect")`; assert `open_workflow() is None` and no setup was attempted.
- [ ] `tests/test_scorecard_workflow.py`, `test_open_workflow_builds_postgres_workflow_when_enabled`: monkeypatch both settings non-empty; fake pool, fake `PostgresSaver` recording `setup`, fake `PostgresSubmissionStore` recording `pool` and `setup`, fake `build_graph` returning a sentinel; assert returned `Workflow.store` is the fake store, `Workflow.app` is the sentinel, and `unavailable_reason == ""`.
- [ ] `tests/test_scorecard_workflow.py`, `test_open_workflow_returns_unavailable_reason_on_connection_failure`: monkeypatch both settings non-empty and `ConnectionPool` raising `RuntimeError("down")`; assert returned `Workflow.unavailable_reason` contains `down` and no exception escapes.
- [ ] `tests/test_scorecard_workflow_postgres.py`, `test_postgres_store_roundtrip`: create store/saver from one pool, call `setup()` and `DELETE FROM scorecard_submissions`; add a `Submission` with `image_bytes=b"postgres-image"`; assert `get`, `image`, `list` newest-first, and `decide` only from `pending` work; close pool in `finally`.
- [ ] `tests/test_scorecard_workflow_postgres.py`, `test_thread_resumes_in_new_postgres_saver_pool`: with pool/saver/store 1, build app, submit valid card with fake readable reader, assert `app.get_state(cfg).next == ("request_approval",)`; close pool. With pool/saver/store 2, build a new app with the same fake reader/write, invoke `Command(resume={"action": "reject", "fields": {}, "admin": "Admin", "reason": "blurry"})`, and assert `app.get_state(cfg).next == ()` and `store.get(id).status == "rejected"`. Close both pools in `finally`.
- [ ] `.github/workflows/ci.yml` contains job `postgres`, service `postgres:17-alpine`, `GCO_TEST_DB_URL`, and runs `tests/test_scorecard_workflow_postgres.py`.

**Verify:**
```bash
python -m pytest tests/test_scorecard_workflow.py tests/test_scorecard_workflow_postgres.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Dependency resolution or `uv.lock` regeneration can break `tests/test_dependency_floors.py`; Phase 1 runs it directly.
- The exact Streamlit-secret lookup signature may differ from the assumed `_configured_value(name)` shape; Phase 1 and Phase 4 configuration tests catch it before any database code.
- MIME normalization may return a different truthy shape than assumed; Phase 1 submission rejection tests catch it.
- LangGraph interrupt/task shape may differ from the pinned API; Phase 2 pause and `review` tests catch it.
- Checkpoint state could accidentally include image bytes; Phase 2 recursive checkpoint test catches it.
- Write-back may double-insert or upload a different name on retry; Phase 3 idempotency and upload-prefix tests catch it.
- Postgres table/schema or pool arguments may diverge from the pinned libraries; Phase 4 Postgres store and resume tests catch it when `GCO_TEST_DB_URL` is set.
- CI job YAML may not match existing `ci.yml` conventions; Phase 4 review checks the job and its single test command.

## Open questions
- Assumed `league_scorecard._configured_value(name: str) -> str | None`; plan trims it to a string and treats `None`/empty as off. If the real signature differs, adapt only `_setting`.
- Assumed `league_scorecard.normalize_mime_type(mime, data)` returns a normalized image MIME string or a falsey value. The plan accepts only truthy values starting with `image/`.
- Assumed `data.PLAYERS` is a membership container of player names and `data.LEAGUE_TOURNAMENTS[tournament]["games"]` is an integer-like count.
- Assumed `game` is an integer `1..games`; `Game` and upload names are built from `f"Game {game}"`.
- Assumed `scorecard_field_updates(found_fields, known_venues=...)` returns a dict keyed by `LEAGUE_SCORECARD_FIELD_KEYS`, and `venue_names_from_records(records)` accepts a list of record dicts.
- Assumed the upload extension is the lower-case suffix of `file_name`, then `mimetypes.guess_extension(mime_type)`, then `.jpg`; tests assert the required prefix and idempotent equality rather than a fixed extension.
- Assumed a failed `open_workflow()` may return `Workflow(app=None, store=None, unavailable_reason=...)`; Piece 1 only needs the non-empty reason, not a usable graph.
- Assumed CI can add `actions/checkout@v4` and `astral-sh/setup-uv@v6` in the new `postgres` job; align these with the existing workflow if it already uses different setup actions.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/026-scorecard-approval-piece-1-approval-work/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/026-scorecard-approval-piece-1-approval-work`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.


"""Scorecard approval: players submit a card, a LangGraph graph reads and checks it, an admin approves.

Off unless both settings GCO_CHECKPOINT_DB_URL and LEAGUE_UPLOAD_CODE are set (docs/scorecard-approval.md).
Submissions and their images live in a SubmissionStore; the graph's paused state lives in a checkpointer.
"""
from __future__ import annotations

import hmac
import mimetypes
import os
import uuid
from dataclasses import asdict, dataclass, is_dataclass, replace
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol, TypedDict

import pandas as pd
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

import data
import league_scorecard

MAX_IMAGE_BYTES: int = 10 * 1024 * 1024

# The League page reloads this module when the file on disk is newer (a redeploy), like league_scorecard.
LOADED_FROM_MTIME: float = os.path.getmtime(__file__)

STATUS_PENDING = "pending"
STATUS_APPROVED = "approved"
STATUS_REJECTED = "rejected"
_DECIDED_STATUSES = (STATUS_APPROVED, STATUS_REJECTED)


def _setting(name: str) -> str:
    """A setting from the environment, then Streamlit secrets; "" when missing."""
    value = league_scorecard._configured_value((name,))
    return "" if value is None else str(value).strip()


def workflow_enabled() -> bool:
    """True only when both the checkpoint database URL and the league upload code are set."""
    return bool(_setting("GCO_CHECKPOINT_DB_URL") and _setting("LEAGUE_UPLOAD_CODE"))


def upload_code_matches(code: str) -> bool:
    """Constant-time check of the code a player typed against LEAGUE_UPLOAD_CODE."""
    configured = _setting("LEAGUE_UPLOAD_CODE")
    return bool(configured and hmac.compare_digest(configured.encode(), str(code).encode()))


@dataclass(frozen=True)
class Submission:
    id: str
    player: str
    tournament: str
    game: int
    mime_type: str
    file_name: str
    status: str
    created_at: datetime
    decided_by: str | None = None
    decided_at: datetime | None = None
    reason: str = ""


class SubmissionStore(Protocol):
    def add(self, submission: Submission, image_bytes: bytes) -> None: ...

    def get(self, id: str) -> Submission | None: ...

    def image(self, id: str) -> bytes | None: ...

    def list(self, status: str | None = None, player: str | None = None) -> list[Submission]: ...

    def decide(self, id: str, status: str, decided_by: str, reason: str) -> bool: ...


class InMemorySubmissionStore:
    """A SubmissionStore in a dict, for tests."""

    def __init__(self) -> None:
        self._submissions: dict[str, Submission] = {}
        self._images: dict[str, bytes] = {}

    def add(self, submission: Submission, image_bytes: bytes) -> None:
        if submission.id in self._submissions:
            raise ValueError("duplicate submission id")
        self._submissions[submission.id] = submission
        self._images[submission.id] = bytes(image_bytes)

    def get(self, id: str) -> Submission | None:
        return self._submissions.get(id)

    def image(self, id: str) -> bytes | None:
        return self._images.get(id)

    def list(self, status: str | None = None, player: str | None = None) -> list[Submission]:
        found = [
            s for s in self._submissions.values()
            if (status is None or s.status == status) and (player is None or s.player == player)
        ]
        return sorted(found, key=lambda s: (s.created_at, s.id), reverse=True)

    def decide(self, id: str, status: str, decided_by: str, reason: str) -> bool:
        current = self._submissions.get(id)
        if current is None or current.status != STATUS_PENDING or status not in _DECIDED_STATUSES:
            return False
        self._submissions[id] = replace(
            current, status=status, decided_by=decided_by, decided_at=datetime.now(timezone.utc), reason=reason
        )
        return True


def submit_scorecard(
    app: Any,
    store: SubmissionStore,
    *,
    player: str,
    tournament: str,
    game: int,
    image_bytes: bytes,
    mime_type: str,
    file_name: str,
) -> Submission:
    """Store a player's card as a pending submission, then run the graph until it waits for an admin."""
    image_bytes = bytes(image_bytes)
    if player not in data.PLAYERS:
        raise ValueError(f"unknown player: {player}")
    if tournament not in data.LEAGUE_TOURNAMENTS:
        raise ValueError(f"unknown tournament: {tournament}")
    game_number = int(game)
    if game_number < 1 or game_number > int(data.LEAGUE_TOURNAMENTS[tournament]["games"]):
        raise ValueError(f"unknown game: {game}")
    if not image_bytes:
        raise ValueError("the scorecard image is empty")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ValueError(f"the scorecard image is larger than {MAX_IMAGE_BYTES // (1024 * 1024)} MB")
    normalized = league_scorecard.normalize_mime_type(mime_type, image_bytes)
    if not normalized or not str(normalized).startswith("image/"):
        raise ValueError("the scorecard must be an image")
    created_at = datetime.now(timezone.utc)
    submission = Submission(
        id=f"{created_at:%Y%m%d%H%M%S}-{uuid.uuid4().hex[:8]}",
        player=player,
        tournament=tournament,
        game=game_number,
        mime_type=str(normalized),
        file_name=str(file_name),
        status=STATUS_PENDING,
        created_at=created_at,
    )
    store.add(submission, image_bytes)
    if app is not None:
        app.invoke({"submission_id": submission.id}, {"configurable": {"thread_id": submission.id}})
    return submission


class PostgresSubmissionStore:
    """Submissions and their card images in the table scorecard_submissions (the checkpoint database)."""

    _COLUMNS = "id, player, tournament, game, mime_type, file_name, status, created_at, decided_by, decided_at, reason"

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def setup(self) -> None:
        with self._pool.connection() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS scorecard_submissions ("
                "id TEXT PRIMARY KEY, player TEXT NOT NULL, tournament TEXT NOT NULL, game INTEGER NOT NULL, "
                "mime_type TEXT NOT NULL, file_name TEXT NOT NULL, status TEXT NOT NULL, "
                "created_at TIMESTAMPTZ NOT NULL, decided_by TEXT, decided_at TIMESTAMPTZ, "
                "reason TEXT NOT NULL DEFAULT '', image_bytes BYTEA NOT NULL)"
            )

    @staticmethod
    def _submission(row: Mapping[str, Any]) -> Submission:
        return Submission(
            id=row["id"], player=row["player"], tournament=row["tournament"], game=int(row["game"]),
            mime_type=row["mime_type"], file_name=row["file_name"], status=row["status"],
            created_at=row["created_at"], decided_by=row["decided_by"], decided_at=row["decided_at"],
            reason=row["reason"] or "",
        )

    def add(self, submission: Submission, image_bytes: bytes) -> None:
        with self._pool.connection() as conn:
            conn.execute(
                f"INSERT INTO scorecard_submissions ({self._COLUMNS}, image_bytes) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (submission.id, submission.player, submission.tournament, int(submission.game), submission.mime_type,
                 submission.file_name, submission.status, submission.created_at, submission.decided_by,
                 submission.decided_at, submission.reason, bytes(image_bytes)),
            )

    def get(self, id: str) -> Submission | None:
        with self._pool.connection() as conn:
            row = conn.execute(f"SELECT {self._COLUMNS} FROM scorecard_submissions WHERE id = %s", (id,)).fetchone()
        return self._submission(row) if row else None

    def image(self, id: str) -> bytes | None:
        with self._pool.connection() as conn:
            row = conn.execute("SELECT image_bytes FROM scorecard_submissions WHERE id = %s", (id,)).fetchone()
        return bytes(row["image_bytes"]) if row else None

    def list(self, status: str | None = None, player: str | None = None) -> list[Submission]:
        with self._pool.connection() as conn:
            rows = conn.execute(
                f"SELECT {self._COLUMNS} FROM scorecard_submissions "
                "WHERE (%(status)s::text IS NULL OR status = %(status)s) "
                "AND (%(player)s::text IS NULL OR player = %(player)s) "
                "ORDER BY created_at DESC, id DESC",
                {"status": status, "player": player},
            ).fetchall()
        return [self._submission(row) for row in rows]

    def decide(self, id: str, status: str, decided_by: str, reason: str) -> bool:
        if status not in _DECIDED_STATUSES:
            return False
        with self._pool.connection() as conn:
            cur = conn.execute(
                "UPDATE scorecard_submissions SET status = %s, decided_by = %s, decided_at = NOW(), reason = %s "
                "WHERE id = %s AND status = 'pending'",
                (status, decided_by, reason, id),
            )
            return cur.rowcount == 1


# ---------------------------------------------------------------- write-back: the same row as the League page's Save

COUNT_FIELDS = ("eagles", "birdies", "pars", "bogeys", "double_bogeys_or_worse")
MAX_COUNTED_HOLES = 18


def _iso_date(value: Any) -> str:
    if isinstance(value, (date, datetime)):
        return value.isoformat()[:10]
    return str(value)


def score_row(submission: Submission, fields: Mapping[str, Any], admin: str) -> dict[str, Any]:
    """The row Save writes for this round, from the admin's approved fields."""
    return {
        "Player": submission.player,
        "Tournament": submission.tournament,
        "Game": f"Game {submission.game}",
        "Game_No": int(submission.game),
        "Date": _iso_date(fields["date"]),
        "Venue": str(fields["venue"]).strip(),
        "Net_Score": int(fields["net"]),
        "Gross_Score": int(fields["gross"]),
        "Stableford": int(fields["stableford"]),
        "Eagles": int(fields["eagles"]),
        "Birdies": int(fields["birdies"]),
        "Pars": int(fields["pars"]),
        "Bogeys": int(fields["bogeys"]),
        "Double_Bogeys": int(fields["double_bogeys_or_worse"]),
        "Updated_At": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "Updated_By": admin,
    }


def upsert_score(df: pd.DataFrame, row: Mapping[str, Any]) -> pd.DataFrame:
    """Replace any row for the same Player, Tournament and Game with ``row``, as Save does."""
    df = df.copy()
    if not df.empty and {"Player", "Tournament", "Game"} <= set(df.columns):
        same = (df["Player"] == row["Player"]) & (df["Tournament"] == row["Tournament"]) & (df["Game"] == row["Game"])
        df = df[~same]
    return pd.concat([df, pd.DataFrame([dict(row)])], ignore_index=True)


def _upload_name(submission: Submission) -> str:
    """Save's card name, timestamped with the submission time, so a retried upload uses the same name."""
    stem = (f"league_{submission.tournament}_Game {submission.game}_{submission.player}_"
            f"{submission.created_at:%Y%m%d%H%M%S}")
    ext = Path(submission.file_name).suffix.lower() or mimetypes.guess_extension(submission.mime_type) or ".jpg"
    return (stem + ext).replace(" ", "_")


def write_approved_score(submission: Submission, fields: Mapping[str, Any], image_bytes: bytes, admin: str) -> None:
    """Write the approved round like Save: replace the row, save (CSV + GitHub push), upload the card.

    The scores are loaded without a fallback: if they cannot be read, this raises and nothing is saved,
    rather than saving the approved row over an empty table.
    """
    scores = data.load_scores()
    if not isinstance(scores, pd.DataFrame):
        scores = pd.DataFrame(scores)
    updated = upsert_score(scores, score_row(submission, fields, admin))
    data.save_scores(updated)
    data.github_upload_image(image_bytes, _upload_name(submission))


def _valid_approval_fields(fields: Mapping[str, Any] | None) -> bool:
    if not isinstance(fields, Mapping) or any(key not in fields for key in league_scorecard.LEAGUE_SCORECARD_FIELD_KEYS):
        return False
    try:
        counts = [int(fields[key]) for key in COUNT_FIELDS]
    except (TypeError, ValueError):
        return False
    return all(count >= 0 for count in counts) and sum(counts) <= MAX_COUNTED_HOLES


# ---------------------------------------------------------------- the graph: read, check, wait for an admin

MAX_READ_ATTEMPTS = 2


class GraphState(TypedDict, total=False):
    submission_id: str
    attempts: int
    read: dict[str, Any]
    checks: list[dict[str, Any]]
    decision: dict[str, Any]


def _thread_config(submission_id: str) -> dict[str, dict[str, str]]:
    return {"configurable": {"thread_id": submission_id}}


def _unreadable(reason: str) -> dict[str, Any]:
    return {"players": [], "unavailable_reason": reason, "pars": {}, "notes": []}


def _result_to_dict(result: Any) -> dict[str, Any]:
    """The reader's result as plain dicts, so the checkpoint holds JSON-like data only."""
    if isinstance(result, dict):
        return result
    if is_dataclass(result) and not isinstance(result, type):
        return asdict(result)
    return _unreadable(str(result))


def _read_card_node(store: SubmissionStore, read: Callable[[bytes, str], Any]) -> Callable[[GraphState], GraphState]:
    def read_card(state: GraphState) -> GraphState:
        attempts = int(state.get("attempts", 0)) + 1
        submission = store.get(state["submission_id"])
        if submission is None:
            return {"attempts": attempts, "read": _unreadable("submission not found")}
        image = store.image(submission.id) or b""
        try:
            result = _result_to_dict(read(image, submission.mime_type))
        except Exception as exc:  # a failed read becomes a check for the admin, not a crash
            result = _unreadable(f"{type(exc).__name__}: {exc}")
        return {"attempts": attempts, "read": result}

    return read_card


def _scores_frame() -> pd.DataFrame:
    try:
        scores = data.load_scores()
    except Exception:
        return pd.DataFrame()
    return scores if isinstance(scores, pd.DataFrame) else pd.DataFrame(scores)


def _has_real_score(scores: pd.DataFrame, submission: Submission) -> bool:
    if scores.empty or not {"Player", "Tournament", "Game", "Gross_Score"} <= set(scores.columns):
        return False
    rows = scores[(scores["Player"] == submission.player) & (scores["Tournament"] == submission.tournament)
                  & (scores["Game"] == f"Game {submission.game}")]
    return bool((pd.to_numeric(rows["Gross_Score"], errors="coerce").fillna(0) > 0).any())


def _validate_node(store: SubmissionStore) -> Callable[[GraphState], GraphState]:
    def validate(state: GraphState) -> GraphState:
        read = state.get("read") or {}
        scores = _scores_frame()
        try:
            known_venues = league_scorecard.venue_names_from_records(scores.to_dict("records"))
        except Exception:
            known_venues = []
        checks: list[dict[str, Any]] = []
        if read.get("unavailable_reason"):
            checks.append({"type": "unreadable_card", "message": read.get("unavailable_reason") or "card could not be read"})
        players = read.get("players") or []
        if not players:
            checks.append({"type": "no_players", "message": "No players were read from the scorecard"})
        for player in players:
            fields = league_scorecard.scorecard_field_updates(player.get("found_fields") or {}, known_venues=known_venues)
            hole_scores = league_scorecard.coerce_hole_scores(player.get("hole_scores") or {})
            # A full card's own counts replace the reader's, as admin Save derives them.
            derived = league_scorecard.scorecard_score_type_counts(
                league_scorecard.coerce_par_values(read.get("pars") or {}), hole_scores)
            if derived is not None:
                for key in league_scorecard.COUNT_FIELD_KEYS:
                    fields[key] = derived[key]
            player["fields"] = fields
            all_holes = all(hole in hole_scores for hole in league_scorecard.HOLE_NUMBERS)
            if all_holes and fields.get("gross") is not None:
                holes_total = sum(hole_scores[hole] for hole in league_scorecard.HOLE_NUMBERS)
                gross = int(fields["gross"])
                if holes_total != gross:
                    checks.append({"type": "hole_total_mismatch", "player": player.get("label", ""),
                                   "holes": holes_total, "gross": gross})
        submission = store.get(state.get("submission_id", ""))
        if submission is not None and _has_real_score(scores, submission):
            checks.append({"type": "existing_score", "player": submission.player,
                           "message": "Approval will replace the existing score"})
        return {"read": read, "checks": checks}

    return validate


def _request_approval_node(state: GraphState) -> GraphState:
    decision = interrupt({"submission_id": state["submission_id"], "read": state.get("read", {}),
                          "checks": state.get("checks", [])})
    return {"decision": decision} if isinstance(decision, dict) else {}


def _write_back_node(store: SubmissionStore, write: Callable[[Submission, Mapping[str, Any], bytes, str], None]):
    def write_back(state: GraphState) -> GraphState:
        decision = state.get("decision") or {}
        submission = store.get(state["submission_id"])
        if submission is None or submission.status != STATUS_PENDING:
            return {}  # gone, or another admin already decided it: write nothing
        write(submission, decision.get("fields") or {}, store.image(submission.id) or b"", decision.get("admin", ""))
        store.decide(submission.id, STATUS_APPROVED, decision.get("admin", ""), "")
        return {}

    return write_back


def _record_rejection_node(store: SubmissionStore):
    def record_rejection(state: GraphState) -> GraphState:
        decision = state.get("decision") or {}
        store.decide(state["submission_id"], STATUS_REJECTED, decision.get("admin", ""), decision.get("reason", ""))
        return {}

    return record_rejection


def _route_decision(state: GraphState) -> str:
    return "write_back" if (state.get("decision") or {}).get("action") == "approve" else "record_rejection"


def _route_after_validate(state: GraphState) -> str:
    unreadable = any(check.get("type") == "unreadable_card" for check in state.get("checks", []))
    if unreadable and int(state.get("attempts", 0)) < MAX_READ_ATTEMPTS:
        return "read_card"
    return "request_approval"


def build_graph(
    store: SubmissionStore,
    *,
    checkpointer: Any,
    read: Callable[[bytes, str], Any] = league_scorecard.read_league_scorecard_players,
    write: Callable[[Submission, Mapping[str, Any], bytes, str], None] = write_approved_score,
) -> Any:
    """read_card -> validate -> (retry an unreadable card once) -> request_approval (waits for an admin)
    -> write_back (approve) or record_rejection (reject)."""
    graph = StateGraph(GraphState)
    graph.add_node("read_card", _read_card_node(store, read))
    graph.add_node("validate", _validate_node(store))
    graph.add_node("request_approval", _request_approval_node)
    graph.add_node("write_back", _write_back_node(store, write))
    graph.add_node("record_rejection", _record_rejection_node(store))
    graph.add_edge(START, "read_card")
    graph.add_edge("read_card", "validate")
    graph.add_conditional_edges("validate", _route_after_validate, ["read_card", "request_approval"])
    graph.add_conditional_edges("request_approval", _route_decision, ["write_back", "record_rejection"])
    graph.add_edge("write_back", END)
    graph.add_edge("record_rejection", END)
    return graph.compile(checkpointer=checkpointer)


def review(app: Any, submission_id: str) -> dict[str, Any] | None:
    """What the admin decides on (submission_id, read, checks), or None when the submission is not waiting."""
    try:
        state = app.get_state(_thread_config(submission_id))
    except Exception:
        return None
    if tuple(state.next or ()) == ("write_back",):
        # An approval whose write failed: still the admin's to approve (retry) or reject.
        values = state.values or {}
        return {"submission_id": submission_id, "read": values.get("read", {}),
                "checks": list(values.get("checks", [])) + [
                    {"type": "write_failed", "message": "The last approval could not be saved; approve again to retry"}]}
    if tuple(state.next or ()) != ("request_approval",) or not state.tasks or not state.tasks[0].interrupts:
        return None
    value = state.tasks[0].interrupts[0].value
    return value if isinstance(value, dict) else None


def decide(
    app: Any,
    store: SubmissionStore,
    submission_id: str,
    *,
    action: str,
    fields: Mapping[str, Any] | None,
    admin: str,
    reason: str = "",
) -> str:
    """Resume a waiting submission: "approved", "rejected", "invalid" (bad action or fields), or "not_waiting"."""
    submission = store.get(submission_id)
    if submission is None or submission.status != STATUS_PENDING or review(app, submission_id) is None:
        return "not_waiting"
    if action not in ("approve", "reject") or (action == "approve" and not _valid_approval_fields(fields)):
        return "invalid"
    decision = {"action": action, "fields": dict(fields or {}), "admin": admin, "reason": reason}
    config = _thread_config(submission_id)
    try:
        if tuple(app.get_state(config).next or ()) == ("write_back",):
            # Retrying after a failed write: replace the decision and route again from request_approval.
            app.update_state(config, {"decision": decision}, as_node="request_approval")
            app.invoke(None, config)
        else:
            app.invoke(Command(resume=decision), config)
    except Exception:
        return "failed"  # the submission stays pending; the admin can try again
    current = store.get(submission_id)
    return current.status if current is not None and current.status != STATUS_PENDING else "failed"


# ---------------------------------------------------------------- opening the workflow from the settings

@dataclass(frozen=True)
class Workflow:
    app: Any | None
    store: SubmissionStore | None
    unavailable_reason: str = ""


def _pool_kwargs() -> dict[str, Any]:
    # prepare_threshold=0: no server-side prepared statements, which connection poolers can break.
    return {"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}


def open_workflow() -> Workflow | None:
    """The Postgres-backed workflow, None when off, or a Workflow with only unavailable_reason when unreachable."""
    if not workflow_enabled():
        return None
    pool = None
    try:
        pool = ConnectionPool(_setting("GCO_CHECKPOINT_DB_URL"), min_size=1, max_size=2, kwargs=_pool_kwargs(),
                              open=True, timeout=10)
        store = PostgresSubmissionStore(pool)
        checkpointer = PostgresSaver(pool)
        checkpointer.setup()
        store.setup()
        return Workflow(app=build_graph(store, checkpointer=checkpointer), store=store)
    except Exception as exc:  # e.g. a paused Supabase project: report it, keep the rest of the app working
        if pool is not None:
            try:
                pool.close()
            except Exception:
                pass
        return Workflow(app=None, store=None, unavailable_reason=str(exc) or "Postgres unavailable")

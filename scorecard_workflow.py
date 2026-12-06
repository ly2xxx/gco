"""Scorecard approval: players submit a card, a LangGraph graph reads and checks it, an admin approves.

Off unless both settings GCO_CHECKPOINT_DB_URL and LEAGUE_UPLOAD_CODE are set (docs/scorecard-approval.md).
Submissions and their images live in a SubmissionStore; the graph's paused state lives in a checkpointer.
"""
from __future__ import annotations

import hmac
import uuid
from dataclasses import asdict, dataclass, is_dataclass, replace
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Protocol, TypedDict

import pandas as pd
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

import data
import league_scorecard

MAX_IMAGE_BYTES: int = 10 * 1024 * 1024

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
            player["fields"] = fields
            hole_scores = player.get("hole_scores") or {}
            if hole_scores:
                holes_total = sum(int(value) for value in hole_scores.values())
                gross = int(fields.get("gross") or 0)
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
    write: Callable[[Submission, Mapping[str, Any], bytes, str], None] | None = None,
) -> Any:
    """read_card -> validate -> (retry an unreadable card once) -> request_approval (waits for an admin)."""
    graph = StateGraph(GraphState)
    graph.add_node("read_card", _read_card_node(store, read))
    graph.add_node("validate", _validate_node(store))
    graph.add_node("request_approval", _request_approval_node)
    graph.add_edge(START, "read_card")
    graph.add_edge("read_card", "validate")
    graph.add_conditional_edges("validate", _route_after_validate, ["read_card", "request_approval"])
    graph.add_edge("request_approval", END)
    return graph.compile(checkpointer=checkpointer)


def review(app: Any, submission_id: str) -> dict[str, Any] | None:
    """What the admin decides on (submission_id, read, checks), or None when the submission is not waiting."""
    try:
        state = app.get_state(_thread_config(submission_id))
    except Exception:
        return None
    if tuple(state.next or ()) != ("request_approval",) or not state.tasks or not state.tasks[0].interrupts:
        return None
    value = state.tasks[0].interrupts[0].value
    return value if isinstance(value, dict) else None

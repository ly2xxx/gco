"""Scorecard approval: players submit a card, a LangGraph graph reads and checks it, an admin approves.

Off unless both settings GCO_CHECKPOINT_DB_URL and LEAGUE_UPLOAD_CODE are set (docs/scorecard-approval.md).
Submissions and their images live in a SubmissionStore; the graph's paused state lives in a checkpointer.
"""
from __future__ import annotations

import hmac
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any, Mapping, Protocol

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

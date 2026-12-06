"""Scorecard approval against a real Postgres: set GCO_TEST_DB_URL (CI job `postgres`), otherwise skipped."""
import os
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

import data
import league_scorecard
import scorecard_workflow as sw

pytestmark = pytest.mark.skipif(not os.getenv("GCO_TEST_DB_URL"), reason="GCO_TEST_DB_URL not set")

TOURNAMENT = "2026个人联赛"


def _pool():
    from psycopg_pool import ConnectionPool

    return ConnectionPool(os.environ["GCO_TEST_DB_URL"], min_size=1, max_size=2, kwargs=sw._pool_kwargs(), open=True)


def _readable(image, mime):
    return league_scorecard.LeagueScorecardPlayersResult(
        players=[league_scorecard.ScorecardPlayerEntry(index=0, label="Neo", found_fields={"gross": 9},
                                                       hole_scores={1: 4, 18: 5})],
        pars={1: 4, 18: 5})


@pytest.fixture
def league(monkeypatch):
    monkeypatch.setattr(data, "PLAYERS", ["Neo"])
    monkeypatch.setattr(data, "LEAGUE_TOURNAMENTS", {TOURNAMENT: {"games": 6}})
    monkeypatch.setattr(data, "load_scores", lambda: pd.DataFrame())
    monkeypatch.setattr(league_scorecard, "normalize_mime_type", lambda mime, image: "image/jpeg")


def _fresh_store(pool):
    store = sw.PostgresSubmissionStore(pool)
    store.setup()
    with pool.connection() as conn:
        conn.execute("DELETE FROM scorecard_submissions")
    return store


def test_postgres_store_roundtrip():
    pool = _pool()
    try:
        store = _fresh_store(pool)
        now = datetime.now(timezone.utc)
        for id_, when in (("old", now - timedelta(minutes=5)), ("new", now)):
            store.add(sw.Submission(id=id_, player="Neo", tournament=TOURNAMENT, game=2, mime_type="image/jpeg",
                                    file_name="c.jpg", status="pending", created_at=when), b"postgres-image-" + id_.encode())
        got = store.get("old")
        assert (got.player, got.game, got.status, got.reason, got.decided_by) == ("Neo", 2, "pending", "", None)
        assert store.image("old") == b"postgres-image-old" and store.image("missing") is None
        assert [s.id for s in store.list()] == ["new", "old"]
        assert [s.id for s in store.list(status="pending", player="Neo")] == ["new", "old"]
        assert store.decide("old", "rejected", "Admin", "blurry") is True
        assert store.decide("old", "approved", "Admin", "") is False
        decided = store.get("old")
        assert (decided.status, decided.decided_by, decided.reason) == ("rejected", "Admin", "blurry")
        assert decided.decided_at is not None
        assert [s.id for s in store.list(status="pending")] == ["new"]
    finally:
        pool.close()


def test_thread_resumes_in_new_postgres_saver_pool(league):
    from langgraph.checkpoint.postgres import PostgresSaver
    from langgraph.types import Command

    writes = []
    pool1 = _pool()
    try:
        store1 = _fresh_store(pool1)
        saver1 = PostgresSaver(pool1)
        saver1.setup()
        app1 = sw.build_graph(store1, checkpointer=saver1, read=_readable, write=lambda *a: writes.append(a))
        submission = sw.submit_scorecard(app1, store1, player="Neo", tournament=TOURNAMENT, game=1,
                                         image_bytes=b"jpeg", mime_type="image/jpeg", file_name="c.jpg")
        cfg = sw._thread_config(submission.id)
        assert app1.get_state(cfg).next == ("request_approval",)
    finally:
        pool1.close()

    pool2 = _pool()
    try:
        store2 = sw.PostgresSubmissionStore(pool2)
        app2 = sw.build_graph(store2, checkpointer=PostgresSaver(pool2), read=_readable, write=lambda *a: writes.append(a))
        payload = sw.review(app2, submission.id)
        assert payload["read"]["players"][0]["hole_scores"] == {1: 4, 18: 5}
        app2.invoke(Command(resume={"action": "reject", "fields": {}, "admin": "Admin", "reason": "blurry"}), cfg)
        assert app2.get_state(cfg).next == ()
        assert store2.get(submission.id).status == "rejected" and writes == []
    finally:
        pool2.close()

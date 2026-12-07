<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/scorecard-approval.md#rules-for-every-piece,docs/scorecard-approval.md#facts-the-plan-must-not-guess,docs/scorecard-approval.md#piece-1@49884c0 -->
## Summary
Piece 1 adds `scorecard_workflow.py`: a configuration-gated scorecard approval workflow that stores submissions in Postgres, pauses a LangGraph graph for admin review, and writes approved scores through the same row path as the existing League admin Save. It provides submission, review, decision, and write-back interfaces for organizers/admins while adding no League-page or review screens.

## Behaviour
1. Given both `GCO_CHECKPOINT_DB_URL` and `LEAGUE_UPLOAD_CODE` are non-empty through environment or Streamlit secrets, when `workflow_enabled()` is called, then it returns `True`.
2. Given either `GCO_CHECKPOINT_DB_URL` or `LEAGUE_UPLOAD_CODE` is missing or empty, when `workflow_enabled()` is called, then it returns `False`.
3. Given both settings are non-empty, when `open_workflow()` is called, then it returns a `Workflow` constructed with a `PostgresSubmissionStore` and a configured `PostgresSaver`.
4. Given either setting is missing or empty, when `open_workflow()` is called, then it returns `None`.
5. Given either setting is missing or empty, when `open_workflow()` is called, then no `ConnectionPool`, `PostgresSaver.setup()`, or `PostgresSubmissionStore.setup()` call is attempted.
6. Given both settings are non-empty and the Postgres database cannot be reached, when `open_workflow()` is called, then it returns a `Workflow` whose `unavailable_reason` is non-empty.
7. Given a configured `LEAGUE_UPLOAD_CODE`, when `upload_code_matches(code)` is called with that exact code, then it returns `True`.
8. Given a configured `LEAGUE_UPLOAD_CODE`, when `upload_code_matches(code)` is called with a different code, then it returns `False`.
9. Given `LEAGUE_UPLOAD_CODE` is empty, when `upload_code_matches(code)` is called with any string, then it returns `False`.
10. Given a known player, a known tournament, a game within that tournament’s `games` count, a non-empty image no larger than `MAX_IMAGE_BYTES`, and an image MIME type accepted by `normalize_mime_type`, when `submit_scorecard(...)` is called, then `store.get(id)` returns a `Submission` with `status == "pending"` and an id matching `<created_at:%Y%m%d%H%M%S>-<8 hex>`.
11. Given the same valid submission, when `store.image(id)` is called, then it returns exactly the submitted image bytes.
12. Given an unknown player name, when `submit_scorecard(...)` is called, then no submission is added to the store.
13. Given an unknown tournament, when `submit_scorecard(...)` is called, then no submission is added to the store.
14. Given a game outside the known tournament’s `games` count, when `submit_scorecard(...)` is called, then no submission is added to the store.
15. Given empty image bytes, when `submit_scorecard(...)` is called, then no submission is added to the store.
16. Given image bytes larger than `MAX_IMAGE_BYTES`, when `submit_scorecard(...)` is called, then no submission is added to the store.
17. Given a MIME type that `normalize_mime_type` does not accept as an image for the supplied bytes, when `submit_scorecard(...)` is called, then no submission is added to the store.
18. Given a readable scorecard, when the graph is invoked to its pause point, then `app.get_state(cfg).next == ("request_approval",)`.
19. Given a readable scorecard, when the graph pauses, then the interrupt payload has exactly the keys `submission_id`, `read`, and `checks`.
20. Given the reader reports an unreadable card on the first attempt, when the graph is invoked, then `read` is called a second time before the graph pauses.
21. Given the reader reports an unreadable card on both the first and second attempts, when the graph pauses, then `checks` includes an unreadable-card check and no third read is attempted.
22. Given the reader returns no players, when the graph pauses, then `checks` includes a no-players check.
23. Given a player’s hole-score total differs from that player’s gross, when the graph pauses, then `checks` includes that player’s hole-total mismatch.
24. Given `data.load_scores()` contains a row for the same Player, Tournament, and Game with `Gross_Score > 0`, when the graph pauses, then `checks` includes an existing-score replacement check.
25. Given a paused submission with image bytes stored, when checkpoint state is inspected, then no checkpoint value contains those image bytes.
26. Given a submission waiting at `request_approval`, when `review(app, submission_id)` is called, then it returns the interrupt payload for that submission.
27. Given a submission id that is not waiting at `request_approval`, when `review(app, submission_id)` is called, then it returns `None`.
28. Given an unknown submission id, when `review(app, submission_id)` is called, then it returns `None`.
29. Given a submission that is not waiting at `request_approval`, when `decide(...)` is called, then the stored submission status remains unchanged.
30. Given a waiting submission and `action="approve"`, when `fields` is missing any one of `LEAGUE_SCORECARD_FIELD_KEYS`, then no score write-back occurs.
31. Given a waiting submission and `action="approve"`, when the sum of `eagles`, `birdies`, `pars`, `bogeys`, and `double_bogeys_or_worse` exceeds 18, then no score write-back occurs.
32. Given a waiting submission and `action="approve"` with all ten `LEAGUE_SCORECARD_FIELD_KEYS` and counts totalling at most 18, when `decide(...)` completes, then `store.get(submission_id).status == "approved"`.
33. Given an approved submission and all ten fields, when `score_row(...)` is evaluated, then the row contains `Player`, `Tournament`, `Game` as `Game N`, `Game_No` as the integer N, `Date` as ISO, `Venue` stripped, `Net_Score`, `Gross_Score`, `Stableford`, `Eagles`, `Birdies`, `Pars`, `Bogeys`, `Double_Bogeys`, `Updated_At` formatted `%Y-%m-%d %H:%M`, and `Updated_By` equal to the admin.
34. Given a loaded score frame already containing the same Player, Tournament, and Game, when `write_approved_score(...)` completes, then the frame passed to `data.save_scores` contains exactly one row for that key and it is the new row.
35. Given an approved submission, when `write_approved_score(...)` uploads the card, then `data.github_upload_image` is called with the image bytes and a name whose prefix is `league_{tournament}_{game}_{player}_{created_at:%Y%m%d%H%M%S}.` with spaces replaced by `_`.
36. Given the same approved submission, when `write_approved_score(...)` is called twice, then the final saved frame has one row for that Player, Tournament, and Game and the upload name is the same on both calls.
37. Given a waiting submission and `action="reject"` with an admin and reason, when `decide(...)` completes, then `store.get(submission_id)` has `status == "rejected"`, `decided_by == admin`, a set `decided_at`, and `reason` equal to the supplied reason.
38. Given `GCO_TEST_DB_URL` is set and a graph pauses in one `PostgresSaver`/pool, when `tests/test_scorecard_workflow_postgres.py` resumes with a new `PostgresSaver`/pool and `Command(resume=...)`, then `app.get_state(cfg).next == ()`.
39. Given `requirements.txt`, `pyproject.toml`, and `uv.lock`, when inspected, then they declare `langgraph` 1.2.25, `langgraph-checkpoint-postgres` 3.2.1, `psycopg[binary]` 3.3.9, and `psycopg-pool` 3.3.3; `tests/test_dependency_floors.py` still passes.
40. Given `.github/workflows/ci.yml`, when inspected, then job `postgres` uses service `postgres:17-alpine`, sets `GCO_TEST_DB_URL`, and runs `tests/test_scorecard_workflow_postgres.py`.
41. Given the existing test suite, when run, then all pre-existing tests pass unchanged.

## Interfaces

**`scorecard_workflow.py`**
- `MAX_IMAGE_BYTES = 10 MiB`
- `workflow_enabled() -> bool`
- `upload_code_matches(code) -> bool`
- `Submission`: frozen dataclass with fields `id`, `player`, `tournament`, `game`, `mime_type`, `file_name`, `status`, `created_at`, `decided_by`, `decided_at`, `reason`.
- `SubmissionStore` protocol: `add(submission, image_bytes)`, `get(id)`, `image(id)`, `list(status=None, player=None)` newest first, `decide(id, status, decided_by, reason) -> bool` allowed only from `pending`.
- `InMemorySubmissionStore`
- `PostgresSubmissionStore(pool)` with `setup()` creating table `scorecard_submissions` if it does not exist; image bytes are stored as `bytea`.
- `build_graph(store, *, checkpointer, read=..., write=...)`
- `submit_scorecard(app, store, *, player, tournament, game, image_bytes, mime_type, file_name) -> Submission`
- `review(app, submission_id) -> dict | None`
- `decide(app, store, submission_id, *, action, fields, admin, reason="") -> str`
- `score_row(...)`
- `upsert_score(df, row)`
- `write_approved_score(submission, fields, image_bytes, admin)`
- `Workflow(app, store, unavailable_reason)`
- `open_workflow() -> Workflow | None`

**Dependency files**
- `requirements.txt`, `pyproject.toml` `[project].dependencies`, and `uv.lock`: add `langgraph` 1.2.25, `langgraph-checkpoint-postgres` 3.2.1, `psycopg[binary]` 3.3.9, and `psycopg-pool` 3.3.3; regenerate `uv.lock` with `uv lock`.

**CI**
- `.github/workflows/ci.yml`: job `postgres` with service `postgres:17-alpine` and `GCO_TEST_DB_URL`, running `tests/test_scorecard_workflow_postgres.py`.

**Tests**
- `tests/test_scorecard_workflow.py`
- `tests/test_scorecard_workflow_postgres.py`, skipped unless `GCO_TEST_DB_URL` is set.

## Out of scope
- Player accounts or per-player PINs.
- Editing a decided submission.
- E-mail or chat notifications.
- Changes to the existing admin Save form or the Scorecard Lab.
- Any League-page submission or review UI in this piece.
- Any new page/screen rendering, including rendering the unreachable-database info line in Piece 1.

## Open questions
- The approved design does not state return annotations for `SubmissionStore.add`, `get`, `image`, or `list`, the exact ref`usal/error string or exception for rejected submissions and decisions, or the upload filename extension. Assumed tests assert stored state, row state, and thread state without adding new response shapes, and that the upload name follows the Save card-name convention with the submission’s `created_at`.
- The global rules mention a single info line when Postgres is unreachable, but Piece 1 adds no screens. Assumed `open_workflow()` returns a `Workflow` with a non-empty `unavailable_reason`; rendering that line is deferred.
- The `score_row(...)` parameter list is elided in the approved design. Assumed it follows the Save row mapping in Behaviour criterion 33.
- The concrete type of the `game` parameter is not stated. Assumed it carries the same game identity used to build `Game` and `Game_No`, with validity checked against the tournament’s `games` count.

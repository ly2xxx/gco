<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/scorecard-approval.md#rules-for-every-piece,docs/scorecard-approval.md#facts-the-plan-must-not-guess,docs/scorecard-approval.md#done,docs/scorecard-approval.md#piece-2@6516cd1 -->
## Approach
Add one guarded section to the League page before `if is_admin_user():`: use `workflow_enabled()` first so unconfigured pages make no workflow call, cache `open_workflow()` with `st.cache_resource(ttl=300)`, show one `st.info` for an unavailable workflow, then a session-remembered league-code gate, the submit form, and a `My submissions` list. Prove it with `AppTest` tests in `tests/test_scorecard_submit_ui.py`.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| With both required settings non-empty, the League page shows `📤 提交记分卡 Submit your scorecard` for everyone before the admin block; if the workflow is unavailable, it shows one info line with the reason and nothing else. | 1, 5, 6, 7, 19 | Phase 1 |
| With either setting empty, the submission section does not render, no new database connection is made, and existing pages behave exactly as today. | 2, 3, 4 | Phase 1 |
| A league code password field gates the form and is remembered for the session; a wrong code shows an error and nothing else, while a correct code reveals player, tournament, game, card, and `Submit` with a reading spinner; success flashes `已提交，等待管理员审核 Submitted — waiting for admin approval`. | 8, 9, 10, 11, 12, 13, 14, 15 | Phase 1 (gate and session state), Phase 2 (form, spinner, submit, flash) |
| `My submissions` for the chosen player lists each submission’s status, tournament and game, submitted time, decided by, and rejection reason where present. | 16, 17, 18 | Phase 2 |
| Tests in `tests/test_scorecard_submit_ui.py` cover off → no section, wrong code, code then form, and the submissions list. | 20 | Phase 1, Phase 2 |
| The existing tests still pass. | 20 | Phase 2 (existing tests are run by final whole-suite verification) |

## Phase 1: Configured section, cached workflow, and league-code gate
<!-- phase: 1 -->
<!-- targets: pages/3_🏆_League.py, tests/test_scorecard_submit_ui.py -->
<!-- frozen: test_streamlit_app.py, tests/test_scorecard_workflow.py, tests/test_scorecard_workflow_postgres.py, tests/test_league_saved_scorecard_wiring.py -->

**Goal:** With the feature off there is no section and no `open_workflow()` call; with it on, an unavailable workflow shows exactly one info line, and an available workflow shows the heading and password gate before the admin block.

**Changes:**
- `pages/3_🏆_League.py`: ensure these imports exist at the top: `import streamlit as st`, `import data`, `import theme`, `import scorecard_workflow`.
- `pages/3_🏆_League.py`: add this module-level cached helper near the other page helpers, before the new section:
  ```python
  @st.cache_resource(ttl=300)
  def _open_workflow_cached():
      return scorecard_workflow.open_workflow()
  ```
- `pages/3_🏆_League.py`: insert this block immediately before `if is_admin_user():`. Do not return from the page inside this block; the existing admin block below must still run.
  ```python
  if scorecard_workflow.workflow_enabled():
      workflow = _open_workflow_cached()
      if workflow is not None:
          if workflow.unavailable_reason:
              st.info(workflow.unavailable_reason)
          else:
              theme.section("📤 提交记分卡 Submit your scorecard")
              if not st.session_state.get("_gco_upload_code_ok", False):
                  code = st.text_input("League code", type="password", key="_gco_upload_code")
                  if code:
                      if scorecard_workflow.upload_code_matches(code):
                          st.session_state["_gco_upload_code_ok"] = True
                      else:
                          st.error("League code is incorrect.")
  ```
- `pages/3_🏆_League.py`: when `workflow is None` or `workflow_enabled()` is `False`, render nothing for this section and never call `open_workflow()` from the unconfigured path.

**Definition of done:**
- [ ] `tests/test_scorecard_submit_ui.py`, fixture `league_page`: import `AppTest` from `streamlit.testing.v1`, import `streamlit`, `data`, `theme`, and `scorecard_workflow`; define `FakeStore` with `list(self, status=None, player=None) -> list` returning a configurable list; yield `AppTest.from_file("pages/3_🏆_League.py", default_timeout=10)`; teardown calls `streamlit.cache_resource.clear()` and relies on `monkeypatch` to restore patched names.
- [ ] `tests/test_scorecard_submit_ui.py`, test `test_feature_off_renders_no_section_and_does_not_open_workflow`: patch `scorecard_workflow.workflow_enabled` to return `False`, patch `scorecard_workflow.open_workflow` to raise `AssertionError("open_workflow must not be called")`, and patch `theme.section` to a list recorder; run the page; assert the recorder is empty, `at.exception` is empty, and no widget with key `_gco_upload_code` or `_gco_submit_scorecard` exists. Proves spec 2, 3, 4.
- [ ] `tests/test_scorecard_submit_ui.py`, test `test_unavailable_workflow_renders_only_one_info_and_no_controls`: patch `workflow_enabled` to return `True`, patch `open_workflow` to return `types.SimpleNamespace(app=object(), store=FakeStore(), unavailable_reason="database paused")`, and patch `theme.section` to a list recorder; run the page; assert the recorder is empty, `len(at.info) == 1`, `"database paused" in at.info[0].value`, and no `_gco_upload_code`, `_gco_submit_player`, or `_gco_submit_scorecard` widget exists. Proves spec 5 and 6.
- [ ] `tests/test_scorecard_submit_ui.py`, test `test_wrong_code_shows_error_and_hides_form`: patch `workflow_enabled` to return `True`, patch `open_workflow` to return an available workflow with `unavailable_reason=""`, and patch `upload_code_matches` to return `False`; run the page; call `at.text_input[0].input("bad-code").run()`; assert exactly one `at.error` exists and no `_gco_submit_player` selectbox or `_gco_submit_scorecard` button exists. Proves spec 8 and 9.
- [ ] `tests/test_scorecard_submit_ui.py`, test `test_correct_code_sets_session_state`: patch `workflow_enabled` to return `True`, patch `open_workflow` to return an available workflow, and patch `upload_code_matches` to return `True`; run the page; call `at.text_input[0].input("secret").run()`; assert `at.session_state["_gco_upload_code_ok"] is True` and `at.exception` is empty. Proves spec 10 and 11.
- [ ] `tests/test_scorecard_submit_ui.py`, test `test_open_workflow_cached_across_reruns`: call `streamlit.cache_resource.clear()` before the run, patch `workflow_enabled` to return `True`, patch `open_workflow` to a counter returning an available workflow, run the page, then call `at.run()` again; assert the counter equals `1`. Proves spec 19.
- [ ] `python -m pytest tests/test_scorecard_submit_ui.py -v` exits 0 and every AppTest run has no `at.exception`.

**Verify:**
```bash
python -m pytest tests/test_scorecard_submit_ui.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Submit form and My submissions list
<!-- phase: 2 -->
<!-- targets: pages/3_🏆_League.py, tests/test_scorecard_submit_ui.py -->
<!-- frozen: test_streamlit_app.py, tests/test_scorecard_workflow.py, tests/test_scorecard_workflow_postgres.py, tests/test_league_saved_scorecard_wiring.py -->

**Goal:** After the league code is accepted, the page shows the player/tournament/game/card controls and `Submit`; submit calls `submit_scorecard` with the uploaded bytes, MIME type and name under a reading spinner, flashes the exact success message, and renders `My submissions` with status, tournament, game, submitted time, decided by, and reason.

**Changes:**
- `pages/3_🏆_League.py`: inside the available-workflow `else:` after the password gate, add:
  ```python
              if st.session_state.get("_gco_upload_code_ok", False):
                  player = st.selectbox("Player", data.PLAYERS, key="_gco_submit_player")
                  tournament = st.selectbox(
                      "Tournament",
                      list(data.LEAGUE_TOURNAMENTS.keys()),
                      key="_gco_submit_tournament",
                  )
                  game_options = list(range(1, data.LEAGUE_TOURNAMENTS[tournament]["games"] + 1))
                  game = st.selectbox("Game", game_options, key="_gco_submit_game")
                  uploaded = st.file_uploader(
                      "Scorecard image",
                      type=["png", "jpg", "jpeg"],
                      key="_gco_submit_card",
                  )
                  if st.button("Submit", key="_gco_submit_scorecard"):
                      if uploaded is not None:
                          with st.spinner("Reading scorecard..."):
                              scorecard_workflow.submit_scorecard(
                                  workflow.app,
                                  workflow.store,
                                  player=player,
                                  tournament=tournament,
                                  game=game,
                                  image_bytes=uploaded.getvalue(),
                                  mime_type=uploaded.type,
                                  file_name=uploaded.name,
                              )
                          theme.flash("已提交，等待管理员审核 Submitted — waiting for admin approval")
                  st.subheader("My submissions")
                  submissions = workflow.store.list(player=player)
                  if not submissions:
                      st.caption("No submissions yet.")
                  else:
                      for submission in submissions:
                          decided_by = submission.decided_by or ""
                          reason = submission.reason or ""
                          st.markdown(
                              f"- `{submission.status}` · {submission.tournament} · Game {submission.game} · "
                              f"{submission.created_at.strftime('%Y-%m-%d %H:%M')} · "
                              f"Decided by: {decided_by} · Reason: {reason}"
                          )
  ```
- `pages/3_🏆_League.py`: keep `workflow.store.list(player=player)` without a status filter; keep `game` as the integer returned by `st.selectbox`; keep the displayed `created_at` format exactly `%Y-%m-%d %H:%M`; render `submission.decided_by or ""` and `submission.reason or ""`.

**Definition of done:**
- [ ] `tests/test_scorecard_submit_ui.py`, test `test_correct_code_reveals_form_options`: patch `data.PLAYERS == ["Neo", "Trinity"]`, patch `data.LEAGUE_TOURNAMENTS == {"2026个人联赛": {"games": 6}}`, patch an available workflow, patch `upload_code_matches` to return `True`; run the page; input `"secret"` into `at.text_input[0]`; assert `at.session_state["_gco_upload_code_ok"] is True`, player options are `["Neo", "Trinity"]`, tournament options are `["2026个人联赛"]`, game options are `[1, 2, 3, 4, 5, 6]`, and `at.button(key="_gco_submit_scorecard").label == "Submit"`. Proves spec 10, 11, 12.
- [ ] `tests/test_scorecard_submit_ui.py`, test `test_submit_calls_submit_scorecard_with_upload_and_flashes`: patch an available workflow, set `at.session_state["_gco_upload_code_ok"] = True`, patch `streamlit.file_uploader` to return a fake upload with `getvalue() == b"card-bytes"`, `type == "image/jpeg"`, `name == "card.jpg"`, patch `streamlit.spinner` to a recording context manager, patch `scorecard_workflow.submit_scorecard` to a recorder returning a `scorecard_workflow.Submission`, and patch `theme.flash` to a list recorder; run the page, click `_gco_submit_scorecard`; assert the recorder received `workflow.app`, `workflow.store`, `player="Neo"`, `tournament="2026个人联赛"`, `game=1`, `image_bytes=b"card-bytes"`, `mime_type="image/jpeg"`, `file_name="card.jpg"`, the spinner context was entered, and `theme.flash` was called exactly with `"已提交，等待管理员审核 Submitted — waiting for admin approval"`. Proves spec 13, 14, 15.
- [ ] `tests/test_scorecard_submit_ui.py`, test `test_my_submissions_lists_status_details_and_blanks`: create `FakeStore` returning two `scorecard_workflow.Submission` objects for `player="Neo"`: one `pending` with `decided_by=None`, `reason=""`, `created_at=datetime(2026, 6, 23, 10, 11, tzinfo=timezone.utc)`, and one `rejected` with `decided_by="Admin"`, `reason="blurry"`; set `at.session_state["_gco_upload_code_ok"] = True`; run the page; assert `at.subheader` contains `"My submissions"`, the rendered markdown contains `pending`, `2026个人联赛`, `Game 1`, `2026-06-23 10:11`, `Decided by:  · Reason: `, and the second row contains `rejected`, `Admin`, and `blurry`. Proves spec 16, 17.
- [ ] `tests/test_scorecard_submit_ui.py`, test `test_my_submissions_empty_list_has_no_rows_or_error`: use `FakeStore` returning `[]`; set `at.session_state["_gco_upload_code_ok"] = True`; run the page; assert no markdown value starts with `"- \`"` and `at.error` is empty. Proves spec 18.
- [ ] At final verification, run `python -m pytest -q && behave --format progress` and confirm the existing suite still passes.

**Verify:**
```bash
python -m pytest tests/test_scorecard_submit_ui.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- `st.cache_resource(ttl=300)` may retain a fake workflow between tests; Phase 1’s cache test clears the cache in the fixture.
- `AppTest` may not drive `st.file_uploader`; Phase 2 patches `streamlit.file_uploader` with a fake upload object and asserts the exact arguments passed to `submit_scorecard`.
- Widget-key collisions with the existing admin form would misdirect tests; all new keys are prefixed `_gco_submit_` or `_gco_upload_code`.
- An early return in the unavailable branch would break the admin form; Phase 1 keeps the new block non-returning and final whole-suite verification catches regressions.
- `decided_by` or `reason` may be `None`/empty; Phase 2 test `test_my_submissions_lists_status_details_and_blanks` asserts blank rendering rather than an error.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/027-scorecard-approval-piece-2-player-submit/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/027-scorecard-approval-piece-2-player-submit`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.


<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/scorecard-approval.md#rules-for-every-piece,docs/scorecard-approval.md#facts-the-plan-must-not-guess,docs/scorecard-approval.md#done,docs/scorecard-approval.md#piece-2@ef6a2c6 -->
## Summary
Piece 2 adds a configured, code-gated scorecard submission section to the League page for every player, before the existing admin block. When the workflow is enabled, players can prove the shared league code, submit a scorecard for themselves, and see the status and decision details of their own submissions. When disabled or unavailable, existing page behaviour is preserved, with either no new section or one info line explaining the unavailable workflow.

## Behaviour
1. Given both `GCO_CHECKPOINT_DB_URL` and `LEAGUE_UPLOAD_CODE` are non-empty and `open_workflow()` returns a workflow with no `unavailable_reason`, when the League page renders for an admin or non-admin user, then the section heading `📤 提交记分卡 Submit your scorecard` is rendered before the first element of the `if is_admin_user():` block.
2. Given either `GCO_CHECKPOINT_DB_URL` or `LEAGUE_UPLOAD_CODE` is empty, when the League page renders, then the submission section heading and all submission controls and submission list are absent.
3. Given either setting is empty, when the League page renders, then `open_workflow()` is not called and no new database connection is attempted.
4. Given either setting is empty, when the League page renders, then the pre-existing League page elements are rendered unchanged.
5. Given both settings are non-empty and `open_workflow()` returns a workflow with a non-empty `unavailable_reason`, when the League page renders, then the new section renders exactly one `st.info` whose text contains that reason.
6. Given both settings are non-empty and `open_workflow()` returns a workflow with a non-empty `unavailable_reason`, when the League page renders, then the new section renders no password input, no player/tournament/game/card controls, no `Submit` button, and no `My submissions` list.
7. Given both settings are non-empty and `open_workflow()` returns a workflow with a non-empty `unavailable_reason`, when the League page renders for an admin, then the existing admin score form still renders as before.
8. Given the workflow is available and `st.session_state["_gco_upload_code_ok"]` is not `True`, when the League page renders, then a `type="password"` league-code input is visible and the player/tournament/game/card controls, `Submit` button, and `My submissions` list are not visible.
9. Given the league-code password input contains a value for which `upload_code_matches(code)` returns `False`, when the page processes the input, then one `st.error` is shown and no player/tournament/game/card controls, `Submit` button, or `My submissions` list are rendered.
10. Given the league-code password input contains a value for which `upload_code_matches(code)` returns `True`, when the page processes the input, then `st.session_state["_gco_upload_code_ok"]` becomes `True` and the player/tournament/game/card controls, `Submit` button, and `My submissions` list for the selected player are rendered.
11. Given `st.session_state["_gco_upload_code_ok"]` is `True`, when the League page reruns, then the league-code password input is not required and the form and list render without re-entering the code.
12. Given the accepted-code form is visible, when it renders, then player options equal `data.PLAYERS`, tournament options equal the keys of `data.LEAGUE_TOURNAMENTS`, and game options for the selected tournament are the integers `1` through `data.LEAGUE_TOURNAMENTS[tournament]["games"]`.
13. Given the accepted-code form is visible, when the user presses `Submit` with a selected player, tournament, game, and uploaded card file, then a reading spinner is shown while `submit_scorecard` runs.
14. Given the accepted-code form is visible, when the user presses `Submit` with a selected player, tournament, game, and uploaded card file, then `submit_scorecard` receives `workflow.app`, `workflow.store`, the selected `player`, `tournament`, `game`, the uploaded file bytes, the uploaded file MIME type, and the uploaded file name.
15. Given `submit_scorecard` returns a `Submission`, when the page reruns after `Submit`, then `theme.flash` displays exactly `已提交，等待管理员审核 Submitted — waiting for admin approval`.
16. Given the selected player has submissions returned by `store.list(player=selected_player)`, when `My submissions` renders, then each submission displays its stored `status`, `tournament`, `game` integer, `created_at` as `%Y-%m-%d %H:%M`, `decided_by` when present, and `reason` when present.
17. Given a listed submission has no `decided_by` or an empty `reason`, when `My submissions` renders, then that field is rendered blank rather than as an error.
18. Given the selected player has no submissions, when `My submissions` renders, then the list contains no submission rows and no error is shown.
19. Given both settings are non-empty and the League page is rerun within 300 seconds, when the page renders, then `open_workflow()` is reused through `st.cache_resource(ttl=300)` and is not called again.
20. Given the test suite, when `python -m pytest -q` runs without network access, secrets, or manual steps, then `tests/test_scorecard_submit_ui.py` contains passing tests for feature off and no section, wrong code, correct code then form, and the submissions list, and the existing tests still pass.

## Interfaces
- **`pages/3_🏆_League.py` (change):** No new exported functions or classes. Add the submission section before `if is_admin_user():`.
- **Session state:** Add the boolean key `st.session_state["_gco_upload_code_ok"]`. Read it when deciding whether to show the form; set it to `True` only after `scorecard_workflow.upload_code_matches(code: str) -> bool` returns `True`.
- **Existing module call:** Use `scorecard_workflow.workflow_enabled() -> bool` before rendering the section. If it returns `False`, do not call `open_workflow()`.
- **Existing module call:** Use `scorecard_workflow.open_workflow() -> Workflow | None` through a page-level `st.cache_resource(ttl=300)`-cached call. Treat `None` as disabled and `Workflow.unavailable_reason` as the unavailable reason.
- **Existing module call:** Use `scorecard_workflow.upload_code_matches(code: str) -> bool` for the password input.
- **Existing module call:** Use `scorecard_workflow.submit_scorecard(app: Any, store: SubmissionStore, *, player: str, tournament: str, game: int, image_bytes: bytes, mime_type: str, file_name: str) -> Submission` with `workflow.app`, `workflow.store`, and the selected/uploaded form values.
- **Existing store call:** Use `workflow.store.list(status: str | None = None, player: str | None = None) -> list[Submission]` with `player=selected_player` and no status filter for `My submissions`.
- **`Submission` fields used by the page:** `id: str`, `player: str`, `tournament: str`, `game: int`, `mime_type: str`, `file_name: str`, `status: str`, `created_at: datetime`, `decided_by: str | None`, `reason: str`, `decided_at: datetime | None`.
- **Existing data sources:** Use `data.PLAYERS: list[str]` and `data.LEAGUE_TOURNAMENTS: dict[str, dict]`, where each tournament entry provides `games: int`.
- **Existing UI helpers:** Use the existing `theme.section` and `theme.flash` helpers already used by the League page. The section heading is exactly `📤 提交记分卡 Submit your scorecard`; the success flash is exactly `已提交，等待管理员审核 Submitted — waiting for admin approval`; the submit button label is exactly `Submit`.
- **`tests/test_scorecard_submit_ui.py` (new):** Add pytest tests using `streamlit.testing.v1.AppTest`, with no network and no real secrets. Patch or fake `scorecard_workflow.open_workflow`, `scorecard_workflow.upload_code_matches`, `scorecard_workflow.submit_scorecard`, and the submission store/list boundary.

## Out of scope
Player accounts or per-player PINs. Editing a decided submission. E-mail or chat notifications. Admin review or approval controls. Changes to the existing admin Save form or the Scorecard Lab. Changes to `scorecard_workflow.py` graph logic, submission stores, database schema, or write-back behaviour. New dependencies.

## Open questions
- The intent does not name widget labels or keys for player, tournament, game, card uploader, or the `My submissions` list. Assumption: reuse the existing League admin form labels and options for player/tournament/game where they exist, use a `st.file_uploader` for the card, and render `My submissions` after the form.
- The exact wrong-code error text is not specified. Assumption: any non-empty `st.error` is acceptable; tests assert that an error is shown and that no form or list is rendered.
- The submitted-time display format and list presentation are not specified. Assumption: render `created_at` as `%Y-%m-%d %H:%M` and render one row/table row per submission, with blank `decided_by` and `reason` when absent.
- The intent does not explicitly say whether `My submissions` appears before the league code is accepted. Assumption: it appears only after `st.session_state["_gco_upload_code_ok"]` is `True`.

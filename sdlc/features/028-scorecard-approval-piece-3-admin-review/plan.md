<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/scorecard-approval.md#rules-for-every-piece,docs/scorecard-approval.md#facts-the-plan-must-not-guess,docs/scorecard-approval.md#done,docs/scorecard-approval.md#piece-3@579e1ba -->
## Approach

Add one private admin-review block to `pages/3_🏆_League.py` immediately before the existing `Record / Edit Scores` expander. It gates on `scorecard_workflow.workflow_enabled()`, reuses `_open_workflow_cached()`, renders pending submissions from the store and `review(...)`, prefills a review form from read fields over existing scores/defaults, and delegates all approval/rejection writes to `scorecard_workflow.decide(...)`. Add `tests/test_scorecard_review_ui.py` in phases and document the feature in `README.md`.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| Both settings configured; admin block shows `🗂️ 待审核计分卡 Pending scorecards (N)` before `Record / Edit Scores`; selected pending submission shows stored card beside check for the player on the card and lists checks as warnings. | 1–8 | 1 |
| Review form is prefilled from the player’s normalised fields over the round’s existing score or defaults; Approve records approval with admin name; Reject requires a reason. | 9–15 | 2–3 |
| Approval writes the same row Save writes, uploads the card from `created_at`, is idempotent on retry; failed write stays pending and approving again retries. | 13, 16–19 | 3 |
| After a decision the outcome is flashed and the page reruns; an already-decided submission shows that decision rather than an error. | 16, 20–21 | 3 |
| Feature stays off unless both settings are configured; unreachable database gives one info line and keeps the existing admin score form working; README documents settings, session pooler, player/admin flow, paused-project behaviour; review UI covered by `tests/test_scorecard_review_ui.py`. | 1, 22–24 | 1, 4 |
| Existing tests still pass. | 24 | 1–4 |

## Phase 1: Pending queue, image, checks and warnings

<!-- phase: 1 -->
<!-- targets: pages/3_🏆_League.py, tests/test_scorecard_review_ui.py -->
<!-- frozen: scorecard_workflow.py, data.py, scorecard_check.py, auth.py, theme.py, league_scorecard.py, tests/test_scorecard_submit_ui.py, tests/test_scorecard_workflow.py, tests/test_scorecard_workflow_postgres.py, tests/test_league_page_reloads_stale_scorecard_module.py, tests/test_league_saved_scorecard.py, tests/test_league_saved_scorecard_preview.py, tests/test_league_saved_scorecard_wiring.py, test_streamlit_app.py -->

**Goal:** With the workflow enabled, the League admin block shows the pending-scorecards expander before `Record / Edit Scores`, renders pending labels, the stored image, the matching player’s scorecard check, and warnings; disabled or unavailable workflows render no expander.

**Changes:**
- `pages/3_🏆_League.py`: ensure `Any` and `Mapping` imports exist (`from typing import Any`, `from collections.abc import Mapping`). Add private module helpers above `if is_admin_user():`:
  - `_REVIEW_EXPANDER_LABEL = "🗂️ 待审核计分卡 Pending scorecards ({count})"`
  - `_REVIEW_EMPTY_TEXT = "No pending scorecards / 暂无待审核计分卡"`
  - `def _review_submission_label(submission: Any) -> str` returns `f"{submission.player} · {submission.tournament} · Game {submission.game} · {submission.created_at.strftime('%Y-%m-%d %H:%M')}"`.
  - `def _review_check_text(check: Any) -> str` returns `check["message"]` if a `Mapping` has a non-empty message, else `check["type"]` if present, else `str(check)`.
  - `def _review_read_player(submission: Any, read: Mapping[str, Any] | None) -> Mapping[str, Any] | None` scans `read.get("players") or []` and returns the first entry whose `entry.get("label") == submission.player`; returns `None` otherwise.
  - `def _render_review_decided(submission: Any) -> None` renders `**Status:**`, `**Decided by:**` and `**Reason:**` with `—` for empty decided_by/reason; it must render no buttons.
  - `def _render_review_detail(workflow: Any, submission: Any, review: Mapping[str, Any] | None) -> None`.
  - `def _render_pending_scorecards(workflow: Any) -> None`.
- `_render_pending_scorecards` must:
  - call `pending = workflow.store.list(status="pending")`;
  - render `st.expander(_REVIEW_EXPANDER_LABEL.format(count=len(pending)))`;
  - if `pending` is empty, read `last_id = st.session_state.get("_gco_review_last_id")`, call `last_submission = workflow.store.get(last_id) if last_id else None`; if the last submission exists and `last_submission.status != "pending"`, call `_render_review_decided(last_submission)`; otherwise render `st.caption(_REVIEW_EMPTY_TEXT)`;
  - when pending exists, build `labels = {_review_submission_label(s): s.id for s in pending}`, render `st.selectbox("Pending submission", list(labels), key="_gco_review_submission")`, resolve `selected_id = labels[selected_label]`, and store `st.session_state["_gco_review_last_id"] = selected_id`;
  - call `workflow.store.get(selected_id)`; if it is missing return; if `status != "pending"` call `_render_review_decided(...)` and return;
  - call `review = scorecard_workflow.review(workflow.app, selected_id)`; if `None`, use `{"submission_id": selected_id, "read": {"players": [], "pars": {}}, "checks": []}`;
  - call `image_bytes = workflow.store.image(selected_id)`;
  - render `cols = st.columns(2)`; in `cols[0]`, if `image_bytes is not None`, call `st.image(image_bytes, caption=f"Submitted scorecard · {submission.player}")`; in `cols[1]`, if `_review_read_player(...)` returns an entry whose `entry.get("fields", {})` contains key `"gross"`, call `scorecard_check.render_scorecard_check(st, entry["label"], {"Par": review.get("read", {}).get("pars", {})}, {"Score": entry.get("hole_scores", {})}, {"Score": entry["fields"]["gross"]})`;
  - after the columns, for each `check in review.get("checks") or []`, call `st.warning(_review_check_text(check))`.
- `_render_review_detail` in this phase performs only the image/check/warning rendering described above; the form is added in Phase 2.
- In `if is_admin_user():`, immediately before the existing `Record / Edit Scores` expander, insert:
  ```python
  if scorecard_workflow.workflow_enabled():
      workflow = _open_workflow_cached()
      if workflow is not None and getattr(workflow, "unavailable_reason", None):
          st.info(workflow.unavailable_reason)
      elif workflow is not None:
          _render_pending_scorecards(workflow)
  ```
  Do not call `_open_workflow_cached()` when `workflow_enabled()` is false.
- `tests/test_scorecard_review_ui.py`: create the module with `AppTest` helpers:
  - `PAGE = Path(__file__).resolve().parents[1] / "pages" / "3_🏆_League.py"`.
  - `FakeStore` with `list(status=None, player=None)`, `get(id)`, `image(id)`; store submissions as `types.SimpleNamespace(id, player, tournament, game, created_at, status, decided_by, reason)`; image mapping `dict[str, bytes]`.
  - `FakeWorkflow` with attributes `app`, `store`, `unavailable_reason`.
  - `league_page(monkeypatch)` fixture that patches `auth.is_admin_user` to `lambda: True`, `auth.get_admin_name` to `lambda: "Alice"`, patches `data.PLAYERS` to `["Neo", "Trinity"]`, patches `data.LEAGUE_TOURNAMENTS` to `{"2026个人联赛": {"games": 6, "period": "2026"}}`, patches `data.load_scores` to return an empty `pandas.DataFrame`, patches `streamlit.image` with a recorder that also calls the original, patches `scorecard_check.render_scorecard_check` with a recorder, calls `streamlit.cache_resource.clear()`, sets `at.secrets["ADMIN_TOKEN"] = "test"` before first run, and returns a `start(enabled, workflow)` function that patches `scorecard_workflow.workflow_enabled` and `scorecard_workflow.open_workflow` and returns a fresh `AppTest.from_file(str(PAGE), default_timeout=10)`.
  - helper `_widget(at, kind, key)` and `_button(at, label)` that raise `AssertionError` with the searched key/label.
  - helper `_expander_labels(at) -> list[str]`.

**Definition of done:**
- [ ] `tests/test_scorecard_review_ui.py`, test `test_feature_off_does_not_open_workflow_or_render_review_expander`: with `enabled=False`, patch `scorecard_workflow.open_workflow` with a recorder; run; assert no expander label contains `Pending scorecards`, assert the recorder was not called, and assert no info/error/warning was added for the review queue.
- [ ] `tests/test_scorecard_review_ui.py`, test `test_unavailable_workflow_renders_one_info_and_keeps_admin_score_expander`: with `enabled=True` and `FakeWorkflow(store=FakeStore([]), unavailable_reason="database paused")`; run; assert exactly one `at.info` value contains `database paused`, assert no expander label contains `Pending scorecards`, and assert some expander label contains `Record / Edit Scores`.
- [ ] `tests/test_scorecard_review_ui.py`, test `test_empty_pending_queue_renders_zero_expander_and_empty_state`: with an available empty `FakeStore([])`; run; assert expander labels contain exactly `🗂️ 待审核计分卡 Pending scorecards (0)`, assert `at.caption` contains `No pending scorecards / 暂无待审核计分卡`, assert `_widget(at, "selectbox", "_gco_review_submission")` raises, and assert `_button(at, "Approve")`/`_button(at, "Reject")` raise.
- [ ] `tests/test_scorecard_review_ui.py`, test `test_pending_queue_renders_picker_image_check_and_warnings`: use one pending `SimpleNamespace(id="s1", player="Neo", tournament="2026个人联赛", game=3, created_at=datetime(2026, 6, 23, 10, 11, 12), status="pending", decided_by=None, reason="")`, image bytes `b"card"`, and patched `scorecard_workflow.review` returning `{"submission_id": "s1", "read": {"players": [{"index": 1, "label": "Neo", "found_fields": {}, "hole_scores": {1: 4, 2: 5}, "fields": {"gross": 36}}], "pars": {1: 4, 2: 4}}, "checks": [{"type": "existing_score", "message": "Existing score found"}]}`; run; assert expander label `(1)`, selectbox options equal `["Neo · 2026个人联赛 · Game 3 · 2026-06-23 10:11"]`, `streamlit.image` recorder received `b"card"`, `render_scorecard_check` recorder received positional tail `("Neo", {"Par": {1: 4, 2: 4}}, {"Score": {1: 4, 2: 5}}, {"Score": 36})`, and warning values contain `Existing score found`; also assert the review expander index is less than the `Record / Edit Scores` expander index.
- [ ] `tests/test_scorecard_review_ui.py`, test `test_pending_submission_without_image_still_renders_check_and_warnings`: same as previous but `FakeStore.image` returns `None`; assert no image recorder call contains bytes, assert `render_scorecard_check` was called once, assert the warning is present, and assert `at.run()` raises no exception.
- [ ] `st.cache_resource.clear()` runs in the fixture teardown so cached `_open_workflow_cached()` results do not leak between tests.

**Verify:**
```bash
python -m pytest \
  tests/test_scorecard_review_ui.py::test_feature_off_does_not_open_workflow_or_render_review_expander \
  tests/test_scorecard_review_ui.py::test_unavailable_workflow_renders_one_info_and_keeps_admin_score_expander \
  tests/test_scorecard_review_ui.py::test_empty_pending_queue_renders_zero_expander_and_empty_state \
  tests/test_scorecard_review_ui.py::test_pending_queue_renders_picker_image_check_and_warnings \
  tests/test_scorecard_review_ui.py::test_pending_submission_without_image_still_renders_check_and_warnings \
  -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Review form prefill and defaults

<!-- phase: 2 -->
<!-- targets: pages/3_🏆_League.py, tests/test_scorecard_review_ui.py -->
<!-- frozen: scorecard_workflow.py, data.py, scorecard_check.py, auth.py, theme.py, league_scorecard.py, tests/test_scorecard_submit_ui.py, tests/test_scorecard_workflow.py, tests/test_scorecard_workflow_postgres.py, tests/test_league_page_reloads_stale_scorecard_module.py, tests/test_league_saved_scorecard.py, tests/test_league_saved_scorecard_preview.py, tests/test_league_saved_scorecard_wiring.py, test_streamlit_app.py -->

**Goal:** The selected pending submission renders a review form prefilled with read fields first, then the matching non-placeholder existing score, then the fixed defaults.

**Changes:**
- `pages/3_🏆_League.py`: add private constants and helpers:
  - `_REVIEW_NUMERIC_KEYS = ("net", "gross", "stableford", "eagles", "birdies", "pars", "bogeys", "double_bogeys_or_worse")`.
  - `_REVIEW_DEFAULT_NUMBERS = {"net": 0, "gross": 72, "stableford": 36, "eagles": 0, "birdies": 0, "pars": 0, "bogeys": 0, "double_bogeys_or_worse": 0}`.
  - `_REVIEW_EXISTING_COLUMNS = {"date": "Date", "venue": "Venue", "net": "Net_Score", "gross": "Gross_Score", "stableford": "Stableford", "eagles": "Eagles", "birdies": "Birdies", "pars": "Pars", "bogeys": "Bogeys", "double_bogeys_or_worse": "Double_Bogeys"}`.
  - `_REVIEW_FIELD_LABELS = {"date": "Date / 日期", "venue": "Venue / 球场", "net": "Net / 净杆", "gross": "Gross / 总杆", "stableford": "Stableford / 稳定得分", "eagles": "Eagles / 老鹰", "birdies": "Birdies / 小鸟", "pars": "Pars / 标准杆", "bogeys": "Bogeys / 柏忌", "double_bogeys_or_worse": "Double bogeys or worse / 双柏忌+"}`.
  - `def _is_placeholder_score(row: Mapping[str, Any] | None) -> bool` treats a row as placeholder when `row.get("Gross_Score")` is missing, `NaN`, blank, or numeric `0`; otherwise false.
  - `def _existing_score_row(submission: Any) -> Mapping[str, Any] | None` calls `scores = data.load_scores()`, returns `None` if `scores.empty`, iterates rows, keeps rows where `str(row.get("Player")) == submission.player`, `str(row.get("Tournament")) == submission.tournament`, and `int(row.get("Game_No")) == int(submission.game)`, ignores `_is_placeholder_score(row)`, and returns the last matching non-placeholder row or `None`.
  - `def _review_form_values(submission: Any, review: Mapping[str, Any] | None) -> dict[str, Any]`: start with `read_entry = _review_read_player(submission, review.get("read") if review else None)`, `read_fields = dict(read_entry.get("fields") or {})`, `existing = _existing_score_row(submission)`. For each `key in league_scorecard.LEAGUE_SCORECARD_FIELD_KEYS`: if `key in read_fields` use that value, even when `0`; else if `existing` is not None and `_REVIEW_EXISTING_COLUMNS[key]` exists and the value is not `None`, `""` or `NaN`, use the existing value; else if `key in _REVIEW_DEFAULT_NUMBERS` use the default; else use `""`. Return a `dict[str, Any]` containing all ten keys.
  - `def _render_review_form(submission: Any, review: Mapping[str, Any] | None) -> tuple[dict[str, Any], bool, bool, str]`: use `with st.form(f"_gco_review_form_{submission.id}"):`; get `values = _review_form_values(...)`; render date and venue with `st.text_input(label, value=str(values.get("date", "") or ""), key=f"_gco_review_date_{submission.id}")` and `_gco_review_venue_{id}`; render each numeric key with `st.number_input(label, min_value=0, step=1, value=int(values.get(key, _REVIEW_DEFAULT_NUMBERS[key]) or 0), key=f"_gco_review_{key}_{submission.id}")`; render reject reason with `st.text_input("Reject reason / 拒绝原因", key=f"_gco_review_reason_{submission.id}")`; render `st.form_submit_button("Approve")` and `st.form_submit_button("Reject")`; return `form_values, approve, reject, reason`. `form_values` must contain date/venue as stripped strings and all eight numeric keys as `int`.
- In `_render_review_detail`, after the warning loop and only while the submission is still pending, call `_render_review_form(submission, review)` and ignore the returned tuple in this phase (Phase 3 wires it).
- Do not call `decide`, `data.save_scores`, `data.github_upload_image`, `scorecard_workflow.score_row`, `scorecard_workflow.upsert_score`, or `scorecard_workflow.write_approved_score` in this phase.

**Definition of done:**
- [ ] `tests/test_scorecard_review_ui.py`, test `test_form_defaults_fill_net_gross_stableford_and_zero_counts`: selected pending submission, patched `review` with no matching player and `data.load_scores` returning an empty DataFrame; run; assert text inputs `_gco_review_date_s1` and `_gco_review_venue_s1` have value `""`; assert number inputs `_gco_review_net_s1`=`0`, `_gco_review_gross_s1`=`72`, `_gco_review_stableford_s1`=`36`, and every count `_gco_review_eagles_s1`/`birdies`/`pars`/`bogeys`/`double_bogeys_or_worse`=`0`.
- [ ] `tests/test_scorecard_review_ui.py`, test `test_read_fields_override_existing_score`: patched `review` player `Neo` with `fields={"gross": 41, "net": 33}`; `data.load_scores` returns one row with `Gross_Score=80`, `Net_Score=70`, `Stableford=40`, counts non-zero; run; assert review gross input value `41`, net `33`, stableford `40`; assert existing score values are used only for keys absent from read fields.
- [ ] `tests/test_scorecard_review_ui.py`, test `test_existing_score_maps_to_form_fields`: `review` has no player fields; `data.load_scores` returns `Date="2026-06-23"`, `Venue="Test Course"`, `Net_Score=34`, `Gross_Score=70`, `Stableford=38`, `Eagles=1`, `Birdies=2`, `Pars=10`, `Bogeys=4`, `Double_Bogeys=1`; run; assert every matching review form widget has the mapped value from `_REVIEW_EXISTING_COLUMNS`.
- [ ] `tests/test_scorecard_review_ui.py`, test `test_placeholder_existing_score_is_ignored_and_defaults_used`: `review` has no player fields; `data.load_scores` returns a matching row with `Gross_Score=0` and non-default other values; run; assert all numeric widgets use defaults (`net=0`, `gross=72`, `stableford=36`, counts `0`) and date/venue are empty.
- [ ] `tests/test_scorecard_review_ui.py`, test `test_no_image_still_renders_form_with_warnings`: `FakeStore.image` returns `None`; patched `review` returns one check and a matching player with `fields={"gross": 36}`; run; assert no exception, assert one warning, assert the form exists and `_gco_review_gross_s1`=`36`.

**Verify:**
```bash
python -m pytest \
  tests/test_scorecard_review_ui.py::test_form_defaults_fill_net_gross_stableford_and_zero_counts \
  tests/test_scorecard_review_ui.py::test_read_fields_override_existing_score \
  tests/test_scorecard_review_ui.py::test_existing_score_maps_to_form_fields \
  tests/test_scorecard_review_ui.py::test_placeholder_existing_score_is_ignored_and_defaults_used \
  tests/test_scorecard_review_ui.py::test_no_image_still_renders_form_with_warnings \
  -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Approve, reject, flash, retry and decided display

<!-- phase: 3 -->
<!-- targets: pages/3_🏆_League.py, tests/test_scorecard_review_ui.py -->
<!-- frozen: scorecard_workflow.py, data.py, scorecard_check.py, auth.py, theme.py, league_scorecard.py, tests/test_scorecard_submit_ui.py, tests/test_scorecard_workflow.py, tests/test_scorecard_workflow_postgres.py, tests/test_league_page_reloads_stale_scorecard_module.py, tests/test_league_saved_scorecard.py, tests/test_league_saved_scorecard_preview.py, tests/test_league_saved_scorecard_wiring.py, test_streamlit_app.py -->

**Goal:** Approve and Reject call only `scorecard_workflow.decide`, flash every outcome, rerun, keep failed/invalid submissions pending for retry, and show decided submissions without controls.

**Changes:**
- `pages/3_🏆_League.py`: add:
  - `_REVIEW_FLASH_MESSAGES = {"approved": ("success", "Scorecard approved / 计分卡已通过"), "rejected": ("success", "Scorecard rejected / 计分卡已拒绝"), "invalid": ("warning", "Scorecard fields are invalid / 计分卡字段无效"), "failed": ("error", "Scorecard write failed; it is still pending / 写入失败，仍待审核"), "not_waiting": ("info", "This scorecard was already decided / 该计分卡已处理")}`.
  - `def _flash_review_outcome(outcome: str) -> None`: set `st.session_state["_gco_review_flash"] = _REVIEW_FLASH_MESSAGES.get(outcome, ("info", str(outcome)))`.
  - `def _show_review_flash() -> None`: pop `_gco_review_flash`; if present and tuple `(level, text)`, call `getattr(st, level)(text)`.
  - `def _handle_review_decision(workflow: Any, submission_id: str, form_values: Mapping[str, Any], approve: bool, reject: bool, reason: str) -> None`.
- In `_render_pending_scorecards`, call `_show_review_flash()` before rendering the expander.
- In `_render_review_detail`, after `_render_review_form(...)`, call `_handle_review_decision(workflow, submission.id, form_values, approve, reject, reason)`.
- `_handle_review_decision` must:
  - if `approve`: call `outcome = scorecard_workflow.decide(workflow.app, workflow.store, submission_id, action="approve", fields=form_values, admin=get_admin_name(), reason="")`; set `_gco_review_last_id`; `_flash_review_outcome(outcome)`; `st.rerun()`.
  - if `reject`: `trimmed = reason.strip()`; if empty, call `st.error("Reject reason is required / 请填写拒绝原因")` and return without calling `decide`; otherwise call `outcome = scorecard_workflow.decide(workflow.app, workflow.store, submission_id, action="reject", fields={}, admin=get_admin_name(), reason=trimmed)`, set `_gco_review_last_id`, `_flash_review_outcome(outcome)`, `st.rerun()`.
- Do not call `data.save_scores`, `data.github_upload_image`, `scorecard_workflow.score_row`, `scorecard_workflow.upsert_score`, or `scorecard_workflow.write_approved_score` from the page.
- `_render_pending_scorecards` when pending is empty: if `_gco_review_last_id` points to a non-pending submission, render `_render_review_decided(...)` and no empty-state caption. When pending is non-empty and the last id points to a decided submission, render `_render_review_decided(...)` before the selectbox, then continue to show the picker for remaining pending submissions.
- Decided submissions render only status, decided_by and reason; no `Approve`/`Reject` buttons and no form.

**Definition of done:**
- [ ] `tests/test_scorecard_review_ui.py`, test `test_approve_calls_decide_with_form_values_and_flashes_outcome`: selected pending `s1`; set `at.number_input(key="_gco_review_gross_s1").set_value(41).run()`; patch `scorecard_workflow.decide` with a recorder that calls `store.decide("s1", "approved", admin, "")` and returns `"approved"`; click `_button(at, "Approve").click().run()`; assert one call with `action="approve"`, `fields["gross"]=41`, `admin="Alice"`, `reason=""`; assert `at.success` contains `approved`; assert pending list is empty and expander label ends `(0)`.
- [ ] `tests/test_scorecard_review_ui.py`, test `test_approve_does_not_call_page_score_writes_or_upload`: patch `data.save_scores`, `data.github_upload_image`, `scorecard_workflow.score_row`, `scorecard_workflow.upsert_score`, and `scorecard_workflow.write_approved_score` with functions that raise `AssertionError`; click Approve with fake `decide` returning `"approved"`; assert no exception and the page did not call any of those names.
- [ ] `tests/test_scorecard_review_ui.py`, test `test_failed_approval_keeps_pending_and_second_approve_retries`: fake `decide` side effect returns `"failed"` first without mutating status, then `"approved"` and mutates to approved; click Approve; assert `at.error` contains `failed`, store still `pending`, and Approve button still exists; click Approve again; assert two calls with same `s1`, store becomes `approved`, and success flash appears.
- [ ] `tests/test_scorecard_review_ui.py`, test `test_invalid_outcome_flashes_warning_and_keeps_pending`: fake `decide` returns `"invalid"` without mutating; click Approve; assert `at.warning` contains `invalid`, store still `pending`, no exception, and the form still renders.
- [ ] `tests/test_scorecard_review_ui.py`, test `test_reject_requires_non_blank_reason_without_calling_decide`: set `_gco_review_reason_s1` to `"   "` then click Reject; assert `scorecard_workflow.decide` was not called, `at.error` contains `Reject reason is required`, and store still `pending`.
- [ ] `tests/test_scorecard_review_ui.py`, test `test_reject_calls_decide_with_trimmed_reason_and_empty_fields`: set reason to `"  bad card  "`; fake `decide` records and mutates to rejected; click Reject; assert call has `action="reject"`, `fields={}`, `admin="Alice"`, `reason="bad card"`; assert pending list is empty and success flash contains `rejected`.
- [ ] `tests/test_scorecard_review_ui.py`, test `test_not_waiting_shows_existing_decision_and_no_controls`: fake `decide` mutates the store to `status="approved"`, `decided_by="Bob"`, `reason="already done"` and returns `"not_waiting"`; click Approve; assert no `at.error`, `at.info` contains `already decided`, rendered markdown/text contains `approved`, `Bob`, `already done`, and `_button(at, "Approve")`/`_button(at, "Reject")` raise.
- [ ] `tests/test_scorecard_review_ui.py`, test `test_already_decided_submission_shows_status_and_no_controls`: use `FakeStore` with one `status="approved"`, `decided_by="Bob"`, `reason="already done"` submission and no pending submissions; set `at.session_state["_gco_review_last_id"]="s1"` before `at.run()`; assert the decided display shows `approved`, `Bob`, `already done`, no empty-state caption, and no Approve/Reject buttons.

**Verify:**
```bash
python -m pytest \
  tests/test_scorecard_review_ui.py::test_approve_calls_decide_with_form_values_and_flashes_outcome \
  tests/test_scorecard_review_ui.py::test_approve_does_not_call_page_score_writes_or_upload \
  tests/test_scorecard_review_ui.py::test_failed_approval_keeps_pending_and_second_approve_retries \
  tests/test_scorecard_review_ui.py::test_invalid_outcome_flashes_warning_and_keeps_pending \
  tests/test_scorecard_review_ui.py::test_reject_requires_non_blank_reason_without_calling_decide \
  tests/test_scorecard_review_ui.py::test_reject_calls_decide_with_trimmed_reason_and_empty_fields \
  tests/test_scorecard_review_ui.py::test_not_waiting_shows_existing_decision_and_no_controls \
  tests/test_scorecard_review_ui.py::test_already_decided_submission_shows_status_and_no_controls \
  -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: README and documentation test

<!-- phase: 4 -->
<!-- targets: README.md, tests/test_scorecard_review_ui.py -->
<!-- frozen: scorecard_workflow.py, data.py, scorecard_check.py, auth.py, theme.py, league_scorecard.py, pages/3_🏆_League.py, tests/test_scorecard_submit_ui.py, tests/test_scorecard_workflow.py, tests/test_scorecard_workflow_postgres.py, tests/test_league_page_reloads_stale_scorecard_module.py, tests/test_league_saved_scorecard.py, tests/test_league_saved_scorecard_preview.py, tests/test_league_saved_scorecard_wiring.py, test_streamlit_app.py -->

**Goal:** `README.md` contains the approved `## Scorecard submissions` section and a test locks the required topics.

**Changes:**
- `README.md`: add a section exactly headed `## Scorecard submissions` containing:
  - both settings `GCO_CHECKPOINT_DB_URL` and `LEAGUE_UPLOAD_CODE`, and that the feature is off unless both are non-empty;
  - use Supabase’s **session pooler** connection string for `GCO_CHECKPOINT_DB_URL`;
  - what players do: enter the league code, choose player/tournament/game, attach a card photo, submit;
  - what admins do: open the League page admin block, open `🗂️ 待审核计分卡 Pending scorecards`, inspect the stored image beside the read and warnings, correct fields, then `Approve` or `Reject` with a reason; approval writes the same score row as Save and uploads the card, and rejected cards carry the reason;
  - that a paused Supabase project only disables this feature, shows one info line with the reason, and leaves the existing admin score form working.
- `tests/test_scorecard_review_ui.py`: add `test_readme_documents_scorecard_submissions`, reading `README.md` from the repository root, locating the `## Scorecard submissions` section up to the next `## `, and asserting the section contains `GCO_CHECKPOINT_DB_URL`, `LEAGUE_UPLOAD_CODE`, `session pooler`, `Players`, `Admins`, `paused`, and `only disables this feature`.

**Definition of done:**
- [ ] `tests/test_scorecard_review_ui.py`, test `test_readme_documents_scorecard_submissions`: reads `README.md`; asserts the `## Scorecard submissions` section exists and contains the exact strings `GCO_CHECKPOINT_DB_URL`, `LEAGUE_UPLOAD_CODE`, `session pooler`, `Players`, `Admins`, `paused`, and `only disables this feature`.
- [ ] No dependency files are modified.

**Verify:**
```bash
python -m pytest tests/test_scorecard_review_ui.py::test_readme_documents_scorecard_submissions -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks

- `AppTest` may expose widget values differently for `st.image`, `st.form_submit_button` or `st.selectbox.options`; the Phase 1 test fixture patches `streamlit.image` and `scorecard_check.render_scorecard_check`, and uses `_widget`/`_button` helpers by key/label to avoid positional guesses.
- The placeholder-row predicate is not present in the approved facts. Phase 2 treats a matching row with blank/NaN/0 `Gross_Score` as placeholder; `test_placeholder_existing_score_is_ignored_and_defaults_used` is the check that would catch a mismatch.
- A rejected blank reason must not call `decide`; Phase 3 checks both the error and the zero call count.
- A failed write must leave the form usable for retry; Phase 3 checks the same submission id is passed to `decide` again.
- `not_waiting` must not show an error and must show the stored decision; Phase 3 checks `at.error` is empty, `at.info` is present, and no decision buttons render.
- Inserting the review block before `Record / Edit Scores` could disturb existing admin-widget labels; Phase 1 checks ordering, and the frozen existing UI tests plus the final suite catch regressions.

## Open questions

- The exact Piece 1 placeholder-row predicate is not in the approved facts. Assumption: a matching row with blank/NaN/0 `Gross_Score` is a placeholder. This is isolated in `_is_placeholder_score` so a later correction is one function.
- Date and Venue have no stated default when absent from both read and existing score. Assumption: the review form uses empty `st.text_input` values and lets `decide` validation decide whether the submission is invalid.
- `not_waiting` and already-decided display use `st.session_state["_gco_review_last_id"]` to remember the selected id after it leaves the pending list. This is a page-local key and does not change workflow state.
- The outcome flash is implemented with `st.session_state["_gco_review_flash"]` plus `st.success`/`st.error`/`st.warning`/`st.info`, then `st.rerun()`, because the approved facts do not give `theme.flash`’s signature.
- New review widget keys are page-local and distinct from the existing admin Save widgets: `_gco_review_submission`, `_gco_review_form_{id}`, `_gco_review_date_{id}`, `_gco_review_venue_{id}`, `_gco_review_{key}_{id}`, `_gco_review_reason_{id}`.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/028-scorecard-approval-piece-3-admin-review/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/028-scorecard-approval-piece-3-admin-review`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.


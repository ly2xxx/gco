<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/scorecard-approval.md#rules-for-every-piece,docs/scorecard-approval.md#facts-the-plan-must-not-guess,docs/scorecard-approval.md#done,docs/scorecard-approval.md#piece-3@bcd8111 -->
## Summary
Adds an admin-only pending scorecard review queue to the League page’s admin block, using the existing `scorecard_workflow` decision path. Admins can inspect the stored card beside the read and checks, edit the normalised fields, and approve or reject; the README and UI tests document and lock the flow.

## Behaviour
1. Given either `GCO_CHECKPOINT_DB_URL` or `LEAGUE_UPLOAD_CODE` is missing or empty, when an admin views `pages/3_🏆_League.py`, then the admin block renders no pending-scorecards expander and opens no database connection for this feature.
2. Given both settings are non-empty and `workflow_enabled()` is true, when an admin views the League page, then the admin block renders the expander `🗂️ 待审核计分卡 Pending scorecards (N)` before `Record / Edit Scores`, where `N` is `len(store.list(status="pending"))`.
3. Given the workflow is enabled and there are no pending submissions, when the admin opens the expander, then the label ends in `(0)` and an empty state is shown with no submission picker and no review form.
4. Given the expander has pending submissions, when it is opened, then each pending submission is offered with its `player`, `tournament`, `Game {game}`, and `created_at` formatted `%Y-%m-%d %H:%M`.
5. Given a pending submission is selected and `store.image(id)` returns bytes, when the review view renders, then that stored image is displayed beside the scorecard check.
6. Given the selected submission’s `player` matches a `read["players"]` entry by `label`, and that entry has `fields["gross"]`, when the review view renders, then `scorecard_check.render_scorecard_check(st, label, {"Par": read["pars"]}, {"Score": entry["hole_scores"]}, {"Score": entry["fields"]["gross"]})` is called for that entry.
7. Given `review(...)[ "checks"]` is non-empty, when the review view renders, then each check is shown as a warning; given it is empty, then no warning is added.
8. Given `store.image(id)` returns `None`, when the pending submission is selected, then no image is shown and the check, warnings and review form still render without an exception.
9. Given the selected submission has a matching read-player entry, when the review form renders, then each `LEAGUE_SCORECARD_FIELD_KEYS` key present in that entry’s normalised `fields` is prefilled from the read value, taking precedence over any existing score value.
10. Given a key is absent from the read fields, when the review form renders, then the value comes from the matching non-placeholder `data.load_scores()` row for the same `Player`, `Tournament` and `Game_No`, mapped `date`→`Date`, `venue`→`Venue`, `net`→`Net_Score`, `gross`→`Gross_Score`, `stableford`→`Stableford`, `eagles`→`Eagles`, `birdies`→`Birdies`, `pars`→`Pars`, `bogeys`→`Bogeys`, `double_bogeys_or_worse`→`Double_Bogeys`.
11. Given a score/count key is absent from both the read fields and a non-placeholder existing score, when the review form renders, then Net is `0`, Gross is `72`, Stableford is `36`, and all counts are `0`.
12. Given the only matching `data.load_scores()` row is a placeholder row, when the review form renders, then it is treated as no existing score and criterion 11 applies to keys absent from the read fields.
13. Given the review form has values, when `Approve` is clicked, then the page calls `decide(app, store, id, action="approve", fields=<LEAGUE_SCORECARD_FIELD_KEYS mapping from the form>, admin=get_admin_name(), reason="")` and the page itself does not call `data.save_scores`, `data.github_upload_image`, `scorecard_workflow.score_row`, `scorecard_workflow.upsert_score`, or `scorecard_workflow.write_approved_score`.
14. Given the reject reason is empty after trimming, when `Reject` is clicked, then the page shows a validation message, does not call `decide`, and the submission remains pending.
15. Given the reject reason is non-empty after trimming, when `Reject` is clicked, then the page calls `decide(app, store, id, action="reject", fields={}, admin=get_admin_name(), reason=<trimmed reason>)`.
16. Given `decide` returns `approved`, `rejected`, `invalid`, or `failed`, when the decision submission completes, then the returned outcome is flashed and the page reruns.
17. Given `decide` returns `approved` or `rejected`, when the page reruns, then the submission is absent from `store.list(status="pending")`; for `approved`, the page has performed no score write or upload itself, so the existing `decide` write-back remains the single Save-equivalent, idempotent path.
18. Given `decide` returns `invalid` or `failed`, when the page reruns, then the submission remains in `store.list(status="pending")` and no exception is raised.
19. Given `decide` returns `failed`, when the admin clicks `Approve` again, then `decide` is called again for the same submission id.
20. Given `decide` returns `not_waiting`, when the page reruns, then it shows no error and displays `store.get(id)`’s `status`, `decided_by`, and `reason`, with no `Approve` or `Reject` controls.
21. Given a selected submission’s `store.get(id).status` is `approved` or `rejected`, when the review view renders, then it displays that `status`, `decided_by`, and `reason` and does not offer `Approve` or `Reject`.
22. Given `workflow_enabled()` is true but `_open_workflow_cached()` returns `unavailable_reason`, when the League page renders, then no pending-scorecards expander is rendered, one info line contains that reason, and the existing `Record / Edit Scores` expander still works.
23. Given `README.md` is read, when the `## Scorecard submissions` section is checked, then it documents `GCO_CHECKPOINT_DB_URL`, `LEAGUE_UPLOAD_CODE`, using Supabase’s session-pooler URL, what players and admins do, and that a paused Supabase project only disables this feature.
24. Given the test suite is run without network, secrets or manual steps, when `tests/test_scorecard_review_ui.py` and the existing tests run, then the new UI tests cover these criteria and all existing tests still pass.

## Interfaces

### `pages/3_🏆_League.py`
No new public function, class or module is added. Inside the existing `if is_admin_user():` block, before the existing `Record / Edit Scores` expander, use the existing page helper `_open_workflow_cached()` and these existing names:

- `scorecard_workflow.workflow_enabled() -> bool`
- `scorecard_workflow.review(app: Any, id: str) -> dict[str, Any] | None`
- `scorecard_workflow.decide(app: Any, store: scorecard_workflow.SubmissionStore, id: str, *, action: str, fields: Mapping[str, Any], admin: str, reason: str) -> str`
- `scorecard_workflow.SubmissionStore.list(status: str | None = None, player: str | None = None) -> list[scorecard_workflow.Submission]`
- `scorecard_workflow.SubmissionStore.image(id: str) -> bytes | None`
- `scorecard_workflow.SubmissionStore.get(id: str) -> scorecard_workflow.Submission | None`
- `get_admin_name()` (existing auth helper; no signature change)

Exact UI strings: expander label `🗂️ 待审核计分卡 Pending scorecards (N)`; decision buttons `Approve` and `Reject`.

The `review` payload is consumed as `{"submission_id", "read", "checks"}`, with `read["players"][i]` exposing `index`, `label`, `found_fields`, `hole_scores`, and normalised `fields`, and `read["pars"]`; check types are `unreadable_card`, `no_players`, `hole_total_mismatch`, `existing_score`, `write_failed`. `decide` returns `approved`, `rejected`, `invalid`, `not_waiting` or `failed`.

### `scorecard_workflow.py`
No public name, parameter, return type, graph state, store method or write-back behaviour is added or changed by this piece.

### `README.md`
Add the section `## Scorecard submissions`.

### `tests/test_scorecard_review_ui.py`
New pytest module using `streamlit.testing.v1.AppTest`; it must run without network access, secrets or manual steps.

## Out of scope
- Player accounts or per-player PINs.
- Editing a decided submission.
- E-mail or chat notifications.
- Changes to the existing admin Save form or the Scorecard Lab.
- New submission statuses or reopening/re-deciding approved or rejected cards.
- New workflow states, database tables, columns or changes to the existing `scorecard_workflow` write-back semantics.

## Open questions
- `Date` and `Venue` have no stated default when both the read and the existing score lack them. Assumption: this piece adds no page-level default for them; the form uses only the read/existing value, and the existing `decide` validation decides whether the submission is invalid.
- The exact placeholder-row predicate is not given. Assumption: reuse the Piece 1 existing-score rule; the page adds no new placeholder definition.
- Matching the submission player to the read entries is not explicitly defined. Assumption: match `Submission.player` to `read["players"][i]["label"]`; if there is no match or no `fields["gross"]`, render no player-specific scorecard check but keep the checks and form.
- New widget labels/keys for the submission picker, card image, warning list and form fields are not specified. Assumption: they use labels/keys local to the admin review and distinct from the existing admin Save widgets; this spec only fixes the expander label and the `Approve`/`Reject` button labels.
- Reject reason storage after trimming is not specified. Assumption: trim before validation and pass the trimmed reason to `decide`.

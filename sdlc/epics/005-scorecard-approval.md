# Scorecard approval: status

Design: [`docs/scorecard-approval.md`](../../docs/scorecard-approval.md) · Base branch: `epic/scorecard-approval` (one pull request into `main` per repository at the end) · State: complete

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: The approval workflow | gco | 026-scorecard-approval-piece-1-approval-work | #145 | #150 (+ #151) | merged |
| 2: Players submit a scorecard | gco | 027-scorecard-approval-piece-2-player-submit | #153 | #156 (+ #157) | merged |
| 3: Admins review and approve | gco | 028-scorecard-approval-piece-3-admin-review | #159 | #164 (+ #165) | merged |
| 4: gco dev instances get a checkpoint database | microservices-lab | 021-scorecard-approval-piece-4-checkpoint-da | #153, #159 | #160 | merged |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

The same status file is kept in both repositories.

## Decisions

- The user chose: LangGraph `interrupt()` + Postgres checkpointer; Supabase (free tier, session pooler) on
  Streamlit Community Cloud; on EKS the shared `litellm-db` Postgres (a database per gco dev instance); a
  shared league upload code for players.
- Made here: card images are stored in the submissions table (works on both platforms, including dev
  instances without GitHub settings) and go to GitHub only on approval; the card is read when the player
  submits; both new sections live on the League page and render only when configured; CI gets a real
  Postgres job for the storage code.

## Next

All four pieces are merged into `epic/scorecard-approval` in both repositories, and the `base:` lines are removed
from `.github/workflows/sdlc.yml`. One pull request per repository takes the epic into `main`, for the owner to
review and merge.

## Closing checklist

Things no check here could do:

1. **Streamlit Community Cloud:** create a free Supabase project; copy Project → Connect → **Session pooler**
   (`postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres`) into the app's
   secrets as `GCO_CHECKPOINT_DB_URL`, and add `LEAGUE_UPLOAD_CODE` (the code you give players). Merging gco
   alone changes nothing until both are set. Free projects pause after about a week without activity: the
   League page then says so in one line, the admin form keeps working, and un-pausing in the dashboard brings
   it back (the app retries every five minutes).
2. **First real run on Community Cloud:** submit a card as a player (League page → `📤 Submit your scorecard`),
   check it is read; as an admin, open `🗂️ Pending scorecards`, approve it, and check the score appears in the
   league table and the card in `scorecard_images/` on GitHub. Reject another with a reason and check the
   player's `My submissions`. Restart the app between submit and approve to see the submission survive.
3. **microservices-lab:** add the repository secret `GCO_LEAGUE_UPLOAD_CODE`. Run `gco dev` with
   `llm: litellm`; the run creates `gco_<user>` in the shared Postgres (needs the LiteLLM console epic's
   `litellm-db`), and the instance shows the submit section. On EKS, approvals write only the instance's own
   copy (dev instances have no GitHub settings).
4. **Not proven here:** `kubectl exec` into the real `litellm-db` pod, the VPC CNI admitting gco dev namespaces
   on 5432, and Supabase's pooler with LangGraph's PostgresSaver (CI and local tests used plain Postgres 16/17).
5. **Known limit:** if dropping an instance's database fails at `down` or in the sweep, the namespace is still
   deleted and a small `gco_<user>` database can remain in the shared Postgres (a warning is logged); destroying
   the cluster removes it. Drop it by hand with `scripts/gco-dev-db.sh drop gco-<user>` if needed.

## Deviations and follow-ups
- Piece 1: `_configured_value` takes a sequence (`(name,)`); the CI job runs `uv run python -m pytest`
  (`uv run pytest` lacks the repo root on `sys.path`); `validate` keeps normalised `fields` per player. Review
  follow-up #151: the write-back loads scores without a fallback (a read error would have saved over an empty
  table), a failed write stays pending and can be retried, and an already-decided submission is not written.
  Not testable here: Supabase's session pooler, a paused project.
- Piece 2: `section(st, …)`/`flash(st, …)` signatures; the import of `scorecard_workflow` must come after the
  `league_scorecard` reload (phase 1 broke the redeploy test; phase 2 moved it; #157 also reloads
  `scorecard_workflow` itself). Kept against the review: the bilingual `📤 提交 Submit` label, and empty "Decided
  by / Reason" omitted. #157 adds a test that an unreachable database leaves the admin form in place.
- Piece 3: the admin picks the player on the card (the plan matched labels to the submitter only; handwritten labels
  rarely match), and with no match nobody is picked (#165); one info line for an unreachable database (piece 2's);
  `flash(st, …)`; date picker defaulting to today like Save; saved round matched by `Game` label. #165 also keys the
  pending picker by id and adds an end-to-end Approve test.
- Piece 4: the checkpoint step and settings are on the gateway route only (the plan's `inputs.action == 'up'`
  would have failed every `llm: direct` run); drop failures only warn in `down` and the sweep, and the sweep's
  drop runs with stdin closed; PyYAML optional in tests; `tests/test_gco_dev_platform.py`'s down test allows
  read-only probes (#157); a made-up test password's gitleaks fingerprint is in `.gitleaksignore` (#158).

<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/data-safety.md#rules-for-every-piece,docs/data-safety.md#facts-the-plan-must-not-guess,docs/data-safety.md#piece-1@397ca66 -->
# Intent: Data safety piece 1: safe GitHub saves

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Club admins rely on the Streamlit app to save scores, events, announcements, cup and outing data to GitHub. Today each section save can start its own GitHub push, and a restore can trigger several, so concurrent updates can race and GitHub may end up with an older state. Missing local files can also lead to default or sample data being pushed over the club’s real state. The cost is lost or stale results and announcements, and admins cannot tell whether GitHub is safely holding the latest good data.

## Outcome
Once done, `data.py` remains the sole persistence layer and its public names/signatures keep working; pages call `data` functions and never GitHub or data files directly. GitHub saves are serialized through `data.push_state_now()`, which returns `ok`, `failed`, `disabled` or `blocked` and records a status detail; `data.missing_state_sections()` reports absent live sections and `data.wait_for_github_push()` waits for pending work. A burst of saves coalesces so PUTs never overlap and the last push holds the latest state; a restore schedules one push, and a 409 conflict is retried once. Section saves support `push=False`, and `import_app_state` uses it before scheduling one push. A missing section still loads from the newest backup then defaults/sample, but is never treated as live state for a push: GitHub is asked to refill it, and if it cannot, the push is `blocked` with no PUT. Blocked and other admin-facing statuses are bilingual, Chinese first; blocked names the missing sections and says GitHub still holds the last good state, and the API Data manual push reports the same outcome.

## Done when
- Concurrent saves never overlap GitHub PUTs, `data.wait_for_github_push()` waits until no push is pending or running, and after a burst the last push holds the latest save.
- A restore makes one PUT to the state file; section saves that opt out of pushing write without scheduling a push.
- A missing section that GitHub can refill is pushed successfully; a missing section GitHub cannot refill is `blocked`, makes no PUT, and names the missing sections.
- A 409 from the GitHub PUT is retried once; without GitHub secrets the outcome is `disabled`.
- The API Data “Push to GitHub Now” action shows `ok`, `failed`, `disabled` or `blocked`; the blocked sync warning is bilingual, Chinese first, names the missing sections, and says nothing was pushed; `tests/test_github_push_safety.py` covers the safety behaviours without network, secrets or real `data/`.
- The existing tests still pass.

## Not in scope
- A database for app state or any new persistence format.
- Changing the `gco_state.json` format or existing backup naming/retention.
- The scorecard reader or its model prompt.
- The player submit flow.
- Visual restyling.

## Open questions
- A burst is described as ending in “one or two” pushes; assumption: the exact count is not contractual, only that PUTs never overlap and the final push holds the latest state.
- Only the blocked status is explicitly described as bilingual; assumption: every new admin-facing push result follows the existing bilingual convention, Chinese first then English.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/data-safety.md#rules-for-every-piece`
- `docs/data-safety.md#facts-the-plan-must-not-guess`
- `docs/data-safety.md#piece-1`


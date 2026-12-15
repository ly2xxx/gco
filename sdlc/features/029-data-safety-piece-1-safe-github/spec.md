<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/data-safety.md#rules-for-every-piece,docs/data-safety.md#facts-the-plan-must-not-guess,docs/data-safety.md#piece-1@3c8414c -->
## Summary
Adds serialized, safe GitHub persistence in `data.py`: scheduled saves coalesce through `push_state_now()`, missing live sections block unsafe pushes, restores schedule one push, and 409 conflicts are retried once. Club admins get explicit bilingual outcomes from the API Data manual push and sync warning, while existing `data` callers continue to work.

## Behaviour
1. Given all five live state files `SCORES_FILE`, `EVENTS_FILE`, `ANNOUNCEMENTS_FILE`, `CUP_FILE`, and `OUTING_FILE` exist, when `data.missing_state_sections()` is called, then it returns `[]`.
2. Given only `SCORES_FILE` and `CUP_FILE` are missing, when `data.missing_state_sections()` is called, then it returns `["scores", "cup"]` in the order `["scores", "events", "announcements", "cup", "outing"]`.
3. Given all five live state files are missing, when `data.missing_state_sections()` is called, then it returns `["scores", "events", "announcements", "cup", "outing"]`.
4. Given GitHub is not configured so `_gh_headers()` or `_gh_api_url()` returns `None`, when `data.push_state_now()` is called, then it returns `"disabled"`, records `"disabled"`, and performs no GitHub PUT.
5. Given all five live state files exist and GitHub is configured, when `data.push_state_now()` is called and the push succeeds, then it returns `"ok"` and makes exactly one PUT to the state file.
6. Given all five live state files exist and GitHub is configured, when `data.push_state_now()` is called and `github_push_state()` returns `False`, then it returns `"failed"` and records `"failed"`.
7. Given one or more live state files are missing and `github_load_state()` cannot supply them, when `data.push_state_now()` is called, then it returns `"blocked"`, makes no PUT, and records a status detail naming those missing sections.
8. Given one or more live state files are missing and `github_load_state()` returns a state containing them, when `data.push_state_now()` is called, then it calls `_sync_github_to_local()` once, the missing live file exists afterward, and the push proceeds to the state-file PUT.
9. Given `_record_sync_status("blocked", "scores, cup")` is called, when `get_sync_status()` is read, then the returned dict has `status == "blocked"`, a `time`, and `detail == "scores, cup"`.
10. Given any app page performs a section save, when it completes, then the page calls a `data.save_*` function and does not call `urllib`, `github_push_state`, or write a data/ file directly.
11. Given multiple `_schedule_github_push()` calls are started concurrently, when `data.wait_for_github_push()` returns, then no two recorded GitHub PUTs overlap in time.
12. Given a scheduled push is pending or running, when `data.wait_for_github_push(timeout=...)` is called, then it does not return while a push is pending or running and returns `True` once none is pending or running before the timeout.
13. Given a burst of section saves changes live state, when the scheduled pushes finish and `data.wait_for_github_push()` returns, then the last PUT to the state file contains the latest `export_app_state()` payload.
14. Given a push worker is already running, when `_schedule_github_push()` is called again, then no additional daemon worker is started and the running worker performs the pending push.
15. Given any of `save_scores`, `save_events`, `save_announcements`, `save_cup`, or `save_outing` is called with `push=False`, when it completes, then its data file is written and `_schedule_github_push()` is not called.
16. Given any of `save_scores`, `save_events`, `save_announcements`, `save_cup`, or `save_outing` is called without `push=False`, when it completes, then its data file is written and `_schedule_github_push()` is called once.
17. Given a valid app state, when `data.import_app_state(state)` is called, then every section save is called with `push=False` and `_schedule_github_push()` is called exactly once.
18. Given a valid app state is imported and GitHub is configured, when the scheduled push after import finishes, then exactly one PUT is made to the state file with the imported state.
19. Given the first state-file PUT returns HTTP 409, when `data.github_push_state(state)` is called, then it re-GETs the sha and makes exactly one more state-file PUT, returning `True` if that retry succeeds and `False` if it fails.
20. Given `SYNC_STATUS_FILE` contains status `"blocked"` with detail naming missing sections, when `theme.sync_status(st)` renders, then the warning is Chinese first then English, names those sections, and says nothing was pushed so GitHub still holds the last good state.
21. Given the API Data page is rendered and the admin activates “Push to GitHub Now”, when the action completes, then the page calls `data.push_state_now()` and displays its returned outcome `"ok"`, `"failed"`, `"disabled"`, or `"blocked"` instead of calling `github_push_state()` directly.
22. Given `data.push_state_now()` returns `"blocked"` with a missing-sections detail, when the API Data “Push to GitHub Now” action completes, then the page shows the blocked warning naming the missing sections and saying nothing was pushed.
23. Given the repository test suite is run without network, secrets, or real `data/`, when `python -m pytest -q && behave --format progress` completes, then the new safety tests in `tests/test_github_push_safety.py` and all existing tests pass.

## Interfaces

All additions and changed functions are in `data.py` unless stated otherwise.

```python
_PUSH_LOCK  # module-level lock in data.py; push_state_now() holds it for its whole run

def push_state_now() -> str: ...  # returns "ok" | "failed" | "disabled" | "blocked"
def missing_state_sections() -> list[str]: ...
def wait_for_github_push(timeout: float = 10) -> bool: ...
def _schedule_github_push() -> None: ...  # changed: coalesces pending work, starts at most one daemon worker

def save_events(events: list[dict], *, push: bool = True) -> None: ...
def save_announcements(anns: list[dict], *, push: bool = True) -> None: ...
def save_scores(df: pd.DataFrame, *, push: bool = True) -> None: ...
def save_cup(cup: dict, *, push: bool = True) -> None: ...
def save_outing(outing: dict, *, push: bool = True) -> None: ...

def import_app_state(state: dict) -> None: ...  # changed: saves with push=False, then schedules once
def github_push_state(state: dict) -> bool: ...  # changed: retries once after HTTP 409 from the PUT
def _record_sync_status(status: str, detail: str = "") -> None: ...  # changed: also writes "detail"
def get_sync_status() -> dict | None: ...  # unchanged signature; reads the new "detail" field

def github_load_state() -> dict | None: ...  # unchanged; used by push_state_now()
def _sync_github_to_local(gh_state: dict) -> None: ...  # unchanged; used by push_state_now()
```

In `theme.py`:

```python
def sync_status(st): ...  # existing signature unchanged; add handling for status "blocked"
```

In `pages/6_💾_API_Data.py`, the “Push to GitHub Now” action calls `data.push_state_now()` and displays its returned outcome; no new public page function.

## Out of scope
No database for app state or new persistence format. No change to the `gco_state.json` format or existing backup naming/retention. No scorecard reader/model prompt changes. No player submit flow changes. No visual restyling.

## Open questions
- The burst outcome “one or two” pushes is not contractual; assumption: only no overlapping PUTs and the final push holding the latest state matter.
- Only blocked is explicitly described as bilingual; assumption: every new admin-facing push outcome is bilingual, Chinese first then English.
- Exact bilingual wording is not specified; assumption: tests assert Chinese-first content and required facts rather than one literal string.
- `wait_for_github_push(timeout=...) -> bool` timeout semantics are not specified; assumption: it returns `True` when idle before timeout and `False` on timeout.
- Successful `github_push_state()` also performs the existing backup PUT; assumption: “one PUT” for a restore means one PUT to the state file, with existing backup behavior unchanged when the push succeeds.

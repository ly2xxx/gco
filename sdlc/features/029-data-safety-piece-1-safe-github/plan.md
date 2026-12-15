<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/data-safety.md#rules-for-every-piece,docs/data-safety.md#facts-the-plan-must-not-guess,docs/data-safety.md#piece-1@c64d251 -->
## Approach

Keep `data.py` the single persistence layer: add a module `_PUSH_LOCK` and a new `push_state_now()` that checks GitHub configuration, blocks unsafe pushes when live state files are missing, and holds the lock for the whole export+PUT; make `_schedule_github_push()` set one pending flag and run a single coalescing daemon worker that calls `push_state_now()`, add `wait_for_github_push()`, give every `save_*` a keyword-only `push=True`, make `import_app_state()` save with `push=False` and schedule once, retry `github_push_state()` once on a 409, write a `detail` into the sync status, and render bilingual (Chinese-first) push outcomes in `theme.sync_status` and on the API Data page. All of it is proven in one new pytest file `tests/test_github_push_safety.py` with `monkeypatch`-ed paths and a fake `urlopen` (no network, no secrets, no real `data/`).

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| Concurrent saves never overlap GitHub PUTs, `data.wait_for_github_push()` waits until no push is pending or running, and after a burst the last push holds the latest save. | 11, 12, 13, 14 | Phase 2 |
| A restore makes one PUT to the state file; section saves that opt out of pushing write without scheduling a push. | 15, 16, 17, 18 | Phase 2 |
| A missing section that GitHub can refill is pushed successfully; a missing section GitHub cannot refill is `blocked`, makes no PUT, and names the missing sections. | 1, 2, 3, 7, 8, 9 | Phase 1 |
| A 409 from the GitHub PUT is retried once; without GitHub secrets the outcome is `disabled`. | 4, 19 | Phase 1 |
| The API Data “Push to GitHub Now” action shows `ok`, `failed`, `disabled` or `blocked`; the blocked sync warning is bilingual, Chinese first, names the missing sections, and says nothing was pushed; `tests/test_github_push_safety.py` covers the safety behaviours without network, secrets or real `data/`. | 20, 21, 22 (plus behaviours 1–19, which the same file already proves from Phases 1–2) | Phases 1–3 |
| The existing tests still pass. | 23 | Phases 1–3 (each phase's Verify block, then the final whole-suite verification) |

## Phase 1: Safe push core and status detail
<!-- phase: 1 -->
<!-- targets: data.py, tests/test_github_push_safety.py -->
<!-- frozen: tests/test_state_backup_on_save.py, features/steps/data_layer_steps.py, theme.py, pages/6_💾_API_Data.py -->

**Goal:** `data.push_state_now()` returns `disabled`/`blocked`/`ok`/`failed` under `_PUSH_LOCK`, never PUTs when a live section is missing and GitHub cannot refill it, and `github_push_state()` retries a 409 exactly once.

**Changes:**
- `data.py`, imports: add `import urllib.error` at the top if it is not already imported (the module already imports `urllib.request`, `threading`, `pathlib`, `json`). Do not otherwise reorder imports.
- `data.py`, module level (next to the existing GitHub helpers): add

  ```python
  _PUSH_LOCK = threading.Lock()
  _STATE_SECTION_NAMES: tuple[str, ...] = ("scores", "events", "announcements", "cup", "outing")
  ```

- `data.py`, new function:

  ```python
  def missing_state_sections() -> list[str]:
      files = {
          "scores": SCORES_FILE,
          "events": EVENTS_FILE,
          "announcements": ANNOUNCEMENTS_FILE,
          "cup": CUP_FILE,
          "outing": OUTING_FILE,
      }
      return [name for name in _STATE_SECTION_NAMES if not pathlib.Path(files[name]).exists()]
  ```

  The `*_FILE` names must be read as module globals *inside* the call (not snapshotted at import) so `monkeypatch.setattr(data, "SCORES_FILE", ...)` is honoured.
- `data.py`, `_record_sync_status(status: str, detail: str = "") -> None`: keep the existing body verbatim (same `SYNC_STATUS_FILE` write, same time expression, same `encoding`), and add `"detail": detail` to the dict that is serialised, i.e. the payload becomes `{"status": status, "time": <existing time value>, "detail": detail}`. `get_sync_status()` is unchanged and already returns that dict.
- `data.py`, `github_push_state(state: dict) -> bool`: move the existing sha-GET request block into a nested helper `def _get_sha() -> str | None` and the existing PUT request block into `def _put(sha: str | None) -> None` (same URLs, headers, message and `content` body — copy verbatim). Then:

  ```python
  def github_push_state(state: dict) -> bool:
      try:
          sha = _get_sha()
          try:
              _put(sha)
          except urllib.error.HTTPError as exc:
              if getattr(exc, "code", None) != 409:
                  raise
              sha = _get_sha()          # re-GET the sha after the conflict
              _put(sha)                 # exactly one retry
      except Exception:
          return False
      github_push_backup(state)
      return True
  ```

  Keep `github_push_backup(state)` called only on overall success, exactly as today.
- `data.py`, new function (place it after `_record_sync_status`/`get_sync_status`):

  ```python
  def push_state_now() -> str:
      with _PUSH_LOCK:
          if _gh_headers() is None or _gh_api_url() is None:
              _record_sync_status("disabled")
              return "disabled"
          missing = missing_state_sections()
          if missing:
              gh_state = github_load_state()
              if gh_state:
                  _sync_github_to_local(gh_state)
              missing = missing_state_sections()
              if missing:
                  _record_sync_status("blocked", ", ".join(missing))
                  return "blocked"
          state = export_app_state()
          ok = github_push_state(state)
          _record_sync_status("ok" if ok else "failed")
          return "ok" if ok else "failed"
  ```

  `export_app_state()` must be evaluated inside the lock (after the missing-section check), and `_PUSH_LOCK` is `threading.Lock` (non-reentrant) so `github_push_state` must not take it.
- `tests/test_github_push_safety.py`, new file with these module-level helpers/fixtures:
  - `class _Response` with `__init__(self, status=200, body=b"{}")`, `read(self)`, `__enter__/__exit__` returning `False` (copy the shape from `tests/test_state_backup_on_save.py`).
  - `@pytest.fixture def data_root(tmp_path, monkeypatch)` that sets `monkeypatch.setattr(data, "DATA_DIR", tmp_path)`, `data.BACKUP_DIR -> tmp_path / "backup"` (and `(tmp_path / "backup").mkdir()`), `data.SYNC_STATUS_FILE -> tmp_path / "sync_status.json"`, and `data.SCORES_FILE, data.EVENTS_FILE, data.ANNOUNCEMENTS_FILE, data.CUP_FILE, data.OUTING_FILE -> tmp_path / "scores.csv" | "events.json" | "announcements.json" | "cup.json" | "outing.json"`; returns `tmp_path`. It creates no live files.
  - `def _touch_live_files()` writing `pathlib.Path(p).write_text("", encoding="utf-8")` for each of the five patched paths (existence only; tests that push monkeypatch `data.export_app_state`).
  - `@pytest.fixture def github(monkeypatch)` that (a) `monkeypatch.setattr(streamlit, "secrets", {"GITHUB_TOKEN": "t", "GITHUB_REPO": "owner/repo", "GITHUB_DATA_PATH": "gco_state_live.json"})` (import `streamlit`), (b) `monkeypatch.setattr(data, "_gh_headers", lambda: {"Authorization": "token t"})`, (c) `monkeypatch.setattr(data, "_gh_api_url", lambda: "https://api.github.com/repos/owner/repo/contents/gco_state_live.json")`, (d) `monkeypatch.setattr(data, "github_push_backup", lambda state: True)`, (e) `monkeypatch.setattr(data.urllib.request, "urlopen", fake_urlopen)` where `fake_urlopen(request, timeout=None)` appends `(request.get_method(), request.full_url, request.data)` to `calls` and returns `_Response(200, json.dumps({"sha": "abc"}).encode())`; returns `calls`.
  - `def _puts(calls)` returning `[(url, json.loads(body)) for method, url, body in calls if method == "PUT"]`.

**Definition of done:**
- [ ] `tests/test_github_push_safety.py`, `test_missing_state_sections_lists_missing_files_in_order` (behaviours 1–3): with `data_root` and no files, assert `data.missing_state_sections() == ["scores", "events", "announcements", "cup", "outing"]`; `_touch_live_files()` then assert `[]`; delete `data.SCORES_FILE` and `data.CUP_FILE` (`pathlib.Path(...).unlink()`) and assert `["scores", "cup"]`.
- [ ] `tests/test_github_push_safety.py`, `test_record_sync_status_writes_detail_and_get_sync_status_reads_it` (behaviour 9): `data._record_sync_status("blocked", "scores, cup")`; `status = data.get_sync_status()`; assert `status["status"] == "blocked"`, `"time" in status`, `status["detail"] == "scores, cup"`.
- [ ] `tests/test_github_push_safety.py`, `test_push_state_now_is_disabled_without_github_and_makes_no_request` (behaviour 4): `monkeypatch.setattr(data, "_gh_headers", lambda: None)`, `monkeypatch.setattr(data, "_gh_api_url", lambda: None)`, `monkeypatch.setattr(data.urllib.request, "urlopen", lambda *a, **k: pytest.fail("no request expected"))`; assert `data.push_state_now() == "disabled"`, `data.get_sync_status()["status"] == "disabled"`.
- [ ] `tests/test_github_push_safety.py`, `test_push_state_now_pushes_live_state_and_records_ok` (behaviour 5): `data_root`, `_touch_live_files()`, `github`; `monkeypatch.setattr(data, "export_app_state", lambda: {"scores": [], "cup": {}})`; assert `data.push_state_now() == "ok"`, `len(_puts(calls)) == 1` (the state-file PUT; `github_push_backup` is stubbed so no backup PUT is recorded), `data.get_sync_status()["status"] == "ok"`.
- [ ] `tests/test_github_push_safety.py`, `test_push_state_now_records_failed_when_push_returns_false` (behaviour 6): `data_root`, `_touch_live_files()`, `github`, `monkeypatch.setattr(data, "export_app_state", lambda: {})`, `monkeypatch.setattr(data, "github_push_state", lambda state: False)`; assert `data.push_state_now() == "failed"` and `data.get_sync_status()["status"] == "failed"`.
- [ ] `tests/test_github_push_safety.py`, `test_push_state_now_blocks_when_github_cannot_refill_missing_sections` (behaviours 7, 9): `data_root`, `github`; `_touch_live_files()` then unlink `EVENTS_FILE` and `CUP_FILE`; `monkeypatch.setattr(data, "github_load_state", lambda: None)`; `monkeypatch.setattr(data, "export_app_state", lambda: pytest.fail("must not export"))`; assert `data.push_state_now() == "blocked"`, `data.get_sync_status()["detail"] == "events, cup"`, and `_puts(calls) == []`.
- [ ] `tests/test_github_push_safety.py`, `test_push_state_now_refills_missing_section_from_github_then_pushes` (behaviour 8): `data_root`, `github`; `_touch_live_files()`; `state = {"scores": [], "events": [], "announcements": [], "cup": {}, "outing": {}}`; unlink `data.SCORES_FILE`; wrap the real sync: `real_sync = data._sync_github_to_local`, `synced = []`, `monkeypatch.setattr(data, "_sync_github_to_local", lambda gh: (synced.append(gh), real_sync(gh)))`; `monkeypatch.setattr(data, "github_load_state", lambda: state)`; `monkeypatch.setattr(data, "export_app_state", lambda: state)`; assert `data.push_state_now() == "ok"`, `synced == [state]`, `pathlib.Path(data.SCORES_FILE).exists()`, `len(_puts(calls)) == 1`.
- [ ] `tests/test_github_push_safety.py`, `test_github_push_state_retries_once_after_a_409` (behaviour 19): `data_root`, `github`, but with a local `fake_urlopen` that raises `urllib.error.HTTPError(request.full_url, 409, "conflict", {}, None)` on the first `PUT`, returns `_Response(200, b'{"sha": "abc"}')` on every other request, and records `(method, url)` into `calls`; assert `data.github_push_state({"scores": []}) is True`, `sum(1 for m, u in calls if m == "PUT") == 2`, `sum(1 for m, u in calls if m == "GET") == 2`.
- [ ] `tests/test_github_push_safety.py`, `test_github_push_state_returns_false_when_the_409_retry_also_fails` (behaviour 19): same but every `PUT` raises 409; assert `data.github_push_state({"scores": []}) is False` and `sum(1 for m, u in calls if m == "PUT") == 2` (never a third attempt).
- [ ] Observable check: `python -m pytest tests/test_state_backup_on_save.py -v` stays green for `github_push_state` (its failing-PUT fixture raises plain `OSError`, which is not a 409, so no retry happens); every existing caller still passes one positional argument to the `save_*` functions and to `_record_sync_status`.

**Verify:**
```bash
python -m pytest tests/test_github_push_safety.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Coalesced scheduling and opt-out saves
<!-- phase: 2 -->
<!-- targets: data.py, tests/test_github_push_safety.py -->
<!-- frozen: tests/test_state_backup_on_save.py, features/steps/data_layer_steps.py, theme.py, pages/*.py -->

**Goal:** a burst of `_schedule_github_push()` calls runs through `push_state_now()` on a single coalescing worker with no overlapping PUTs, `wait_for_github_push()` only returns when nothing is pending or running, and `save_*(push=False)`/`import_app_state` schedule exactly the pushes the spec says.

**Changes:**
- `data.py`, imports: add `import time` if it is not already imported.
- `data.py`, module level next to `_PUSH_LOCK`:

  ```python
  _PUSH_PENDING = threading.Event()
  _PUSH_WORKER_LOCK = threading.Lock()
  _PUSH_WORKER: threading.Thread | None = None
  ```
- `data.py`, replace `_schedule_github_push()` (delete its inner `_push()` that started a thread per call) with:

  ```python
  def _schedule_github_push() -> None:
      global _PUSH_WORKER
      with _PUSH_WORKER_LOCK:
          _PUSH_PENDING.set()
          if _PUSH_WORKER is not None and _PUSH_WORKER.is_alive():
              return
          _PUSH_WORKER = threading.Thread(target=_push_worker, daemon=True)
          _PUSH_WORKER.start()


  def _push_worker() -> None:
      global _PUSH_WORKER
      while True:
          with _PUSH_WORKER_LOCK:
              if not _PUSH_PENDING.is_set():
                  _PUSH_WORKER = None
                  return
              _PUSH_PENDING.clear()
          try:
              push_state_now()
          except Exception:
              _record_sync_status("failed")
  ```
- `data.py`, new function:

  ```python
  def wait_for_github_push(timeout: float = 10) -> bool:
      deadline = time.monotonic() + timeout
      while True:
          with _PUSH_WORKER_LOCK:
              worker = _PUSH_WORKER
              busy = _PUSH_PENDING.is_set() or (worker is not None and worker.is_alive())
          if not busy:
              return True
          if time.monotonic() >= deadline:
              return False
          time.sleep(0.01)
  ```
- `data.py`, the five save functions become keyword-only `push`:

  ```python
  def save_events(events: list[dict], *, push: bool = True) -> None: ...
  def save_announcements(anns: list[dict], *, push: bool = True) -> None: ...
  def save_scores(df: pd.DataFrame, *, push: bool = True) -> None: ...
  def save_cup(cup: dict, *, push: bool = True) -> None: ...
  def save_outing(outing: dict, *, push: bool = True) -> None: ...
  ```

  In each body, keep the existing file write verbatim and replace the trailing `_schedule_github_push()` with `if push: _schedule_github_push()`.
- `data.py`, `import_app_state(state: dict) -> None`: call every section save with `push=False` (i.e. `save_scores(..., push=False)`, `save_events(..., push=False)`, `save_announcements(..., push=False)`, `save_cup(..., push=False)`, `save_outing(..., push=False)`, leaving the existing extraction/validation logic unchanged) and call `_schedule_github_push()` exactly once at the end of the function.
- `tests/test_github_push_safety.py`: add an `@pytest.fixture(autouse=True) def drain_after_test(monkeypatch)` that yields and then runs `data._PUSH_PENDING.clear()` and `data.wait_for_github_push(timeout=5)` (requesting `monkeypatch` keeps the stubs alive until after the drain), plus helpers `def _save_live_sections() -> None:` (`data.save_events([], push=False)`, `data.save_announcements([], push=False)`, `data.save_cup({}, push=False)`, `data.save_outing({}, push=False)`, `data.save_scores(pd.DataFrame(columns=["Player", "Game", "Gross_Score"]), push=False)`; `import pandas as pd` at the top of the test file) and `def _enable_github(monkeypatch)` (`_gh_headers` -> `lambda: {"Authorization": "token t"}`, `_gh_api_url` -> `lambda: "https://api.github.com/repos/owner/repo/contents/gco_state_live.json"`).

**Definition of done:**
- [ ] `tests/test_github_push_safety.py`, `test_wait_for_github_push_times_out_while_a_push_runs_then_returns_true` (behaviour 12): `data_root`, `_save_live_sections()`, `_enable_github(monkeypatch)`; stub `github_push_state` with `started = threading.Event()`, `release = threading.Event()` and `def slow(state): started.set(); release.wait(5); return True`; `data._schedule_github_push()`; `assert started.wait(5)`; `assert data.wait_for_github_push(timeout=0.05) is False`; `release.set()`; `assert data.wait_for_github_push(timeout=5) is True`.
- [ ] `tests/test_github_push_safety.py`, `test_scheduled_pushes_never_overlap_and_the_last_push_holds_the_latest_state` (behaviours 11, 13): `data_root`, `_save_live_sections()`, `_enable_github(monkeypatch)`; record `calls = []` in `def record(state): calls.append({"start": time.monotonic(), "state": state}); time.sleep(0.02); calls[-1]["end"] = time.monotonic(); return True`; `monkeypatch.setattr(data, "github_push_state", record)`; start `threading.Thread(target=data._schedule_github_push)` ten times, `start()` all, `join()` all; then `data.save_announcements([{"id": 99}], push=True)`; `assert data.wait_for_github_push(timeout=5) is True`; assert `calls` is non-empty; assert no two recorded intervals overlap (`prev["end"] <= cur["start"] + 1e-9` after sorting by `start`); assert `calls[-1]["state"] == data.export_app_state()` (the last PUT carries the latest export) and `len(calls) <= 11`.
- [ ] `tests/test_github_push_safety.py`, `test_second_schedule_reuses_the_running_worker` (behaviour 14): same stubbing as above with a blocking `slow` push; `data._schedule_github_push()`; `assert started.wait(5)`; `worker = data._PUSH_WORKER`; `data._schedule_github_push()`; `assert data._PUSH_WORKER is worker`; `release.set()`; `assert data.wait_for_github_push(timeout=5) is True`.
- [ ] `tests/test_github_push_safety.py`, `test_save_functions_with_push_false_write_without_scheduling` (behaviour 15): `data_root`; `monkeypatch.setattr(data, "_schedule_github_push", lambda: scheduled.append(1))`; call `_save_live_sections()`; assert all five patched files exist and `scheduled == []`.
- [ ] `tests/test_github_push_safety.py`, `test_save_functions_by_default_write_and_schedule_once` (behaviour 16): `data_root`; recorder on `_schedule_github_push`; call the five saves with no `push` argument; assert five files exist and `len(scheduled) == 5`.
- [ ] `tests/test_github_push_safety.py`, `test_import_app_state_saves_without_push_and_schedules_one_push` (behaviour 17): `data_root`; `_save_live_sections()`; `state = data.export_app_state()`; record `save_calls = []` and `monkeypatch.setattr(data, name, lambda *args, _n=name, **kwargs: save_calls.append((_n, kwargs)))` for `save_scores`, `save_events`, `save_announcements`, `save_cup`, `save_outing`; recorder on `_schedule_github_push`; `data.import_app_state(state)`; assert `save_calls == [(n, {"push": False}) for n in ("save_scores", "save_events", "save_announcements", "save_cup", "save_outing")]` (compare as a set if the call order differs) and `len(scheduled) == 1`.
- [ ] `tests/test_github_push_safety.py`, `test_restore_pushes_the_imported_state_once` (behaviour 18): `data_root`, `_save_live_sections()`, `github` (real `github_push_state`, fake `urlopen`, stubbed `github_push_backup`); `state = data.export_app_state()`; `data.import_app_state(state)`; `assert data.wait_for_github_push(timeout=5) is True`; `puts = _puts(calls)`; assert `len(puts) == 1` and `json.loads(base64.b64decode(puts[0][1]["content"])) == state` (`import base64`).

**Verify:**
```bash
python -m pytest tests/test_github_push_safety.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Admin-facing push outcomes
<!-- phase: 3 -->
<!-- targets: theme.py, pages/6_💾_API_Data.py, tests/test_github_push_safety.py -->
<!-- frozen: data.py, tests/test_state_backup_on_save.py, features/steps/data_layer_steps.py, tests/test_theme_button_styles.py -->

**Goal:** a `blocked` sync status renders one bilingual warning (Chinese first, names the missing sections, says nothing was pushed) and the API Data “Push to GitHub Now” button reports `ok`/`failed`/`disabled`/`blocked` from `data.push_state_now()` instead of calling GitHub itself.

**Changes:**
- `theme.py`: add a module-level template and helper above `sync_status`:

  ```python
  _BLOCKED_SYNC_MESSAGE = (
      "已阻止推送：缺少 {sections} 的实时数据。未推送任何内容，GitHub 仍保留上一次完好的状态。\n\n"
      "Push blocked: live {sections} data is missing. "
      "Nothing was pushed, so GitHub still holds the last good state."
  )


  def _blocked_sync_message(detail: str) -> str:
      sections = (detail or "").strip() or "scores, events, announcements, cup, outing"
      return _BLOCKED_SYNC_MESSAGE.format(sections=sections)
  ```

  In `sync_status(st)`, add a branch for `st.get("status") == "blocked"` **before** the existing fallback-warning branch, rendering `_blocked_sync_message(st.get("detail") or "")` through exactly the same warning call the existing fallback branch uses (do not change the `ok` or `disabled` branches, do not rename the parameter, do not change the callable used for rendering).
- `pages/6_💾_API_Data.py`: in the “Push to GitHub Now” block, replace the direct `github_push_state(export_app_state())` call and its following `_record_sync_status(...)` call with:

  ```python
  outcome = data.push_state_now()
  status = data.get_sync_status() or {}
  if outcome == "ok":
      st.success("✅ 已推送到 GitHub。\n\nPushed to GitHub.")
  elif outcome == "disabled":
      st.info("ℹ️ 未配置 GitHub，未推送。\n\nGitHub is not configured. Nothing was pushed.")
  elif outcome == "failed":
      st.error("❌ 推送 GitHub 失败，GitHub 仍保留上一次完好的状态。\n\nPush to GitHub failed. GitHub still holds the last good state.")
  else:  # "blocked"
      theme.sync_status(status if status.get("status") == "blocked" else {"status": "blocked", "detail": status.get("detail", "")})
  ```

  Keep the button itself (label containing `Push to GitHub Now`) and its surrounding layout unchanged; keep the page's existing `import theme` (add it only if missing) and keep `data.push_state_now()` as the only push call — no `urllib`, no `github_push_state` call in the page.
- `tests/test_github_push_safety.py`: add `from streamlit.testing.v1 import AppTest` and `import theme`, plus helpers:
  - `@pytest.fixture def api_data_page(monkeypatch, data_root)`: `def start(push_outcome="ok", status=None)` that does `monkeypatch.setattr(data, "push_state_now", lambda: calls.append("push_state_now") or push_outcome)` with `calls = []` in the enclosing scope, `monkeypatch.setattr(data, "get_sync_status", lambda: status if status is not None else {"status": "ok", "time": "2026-01-01 00:00:00", "detail": ""})`, `monkeypatch.setattr(data, "github_push_state", lambda state: pytest.fail("the page must not call github_push_state"))`, `monkeypatch.setattr(data, "list_backups", lambda: [])`, then `at = AppTest.from_file("pages/6_💾_API_Data.py", default_timeout=30)`, set the exact `at.session_state` keys the page's own admin gate reads (read that gate at the top of `pages/6_💾_API_Data.py`; if it has no gate, set nothing), `at.run()`; return `at, calls`.
  - `def _page_text(at)` returning `"\n".join(e.value for group in (at.success, at.warning, at.error, at.info, at.markdown) for e in group)`.
  - `def _click_push(at)`: `next(b for b in at.button if "Push to GitHub Now" in b.label).click()` then `at.run()`; assert the button was found with the message `"page 6 did not render the Push to GitHub Now button; check the admin-gate session setup"`.

**Definition of done:**
- [ ] `tests/test_github_push_safety.py`, `test_blocked_sync_status_warning_is_bilingual_and_names_missing_sections` (behaviour 20): `at = AppTest.from_string("import theme\ntheme.sync_status({'status': 'blocked', 'time': '2026-01-01 00:00:00', 'detail': 'scores, cup'})\n").run()`; assert `not at.exception`; `text = _page_text(at)`; assert `"scores" in text` and `"cup" in text`; assert `"已阻止推送" in text` and `"Push blocked" in text` and `text.index("已阻止推送") < text.index("Push blocked")`; assert `"Nothing was pushed" in text`; assert `theme.sync_status` was reached through the warning group (`assert at.warning or at.error or at.markdown`).
- [ ] `tests/test_github_push_safety.py`, `test_push_button_reports_ok` (behaviour 21): `at, calls = api_data_page("ok")`; `_click_push(at)`; assert `calls == ["push_state_now"]` and `"Pushed to GitHub" in _page_text(at)`.
- [ ] `tests/test_github_push_safety.py`, `test_push_button_reports_blocked_with_the_bilingual_warning` (behaviour 22): `at, calls = api_data_page("blocked", {"status": "blocked", "time": "2026-01-01 00:00:00", "detail": "scores, cup"})`; `_click_push(at)`; `text = _page_text(at)`; assert `"scores" in text` and `"cup" in text`, `"Nothing was pushed" in text`, and `text.index("已阻止推送") < text.index("Push blocked")`.
- [ ] `tests/test_github_push_safety.py`, `test_push_button_reports_failed_and_disabled` (behaviour 21): `@pytest.mark.parametrize("outcome, expected", [("failed", "Push to GitHub failed"), ("disabled", "GitHub is not configured")])`; for each, `at, calls = api_data_page(outcome)`, `_click_push(at)`, assert `calls == ["push_state_now"]` and `expected in _page_text(at)`.
- [ ] Observable check: `python -m pytest tests/test_github_push_safety.py -v` collects and passes every phase-1 and phase-2 test in the same file, proving behaviours 1–22 without network, secrets or a real `data/` directory (all paths come from `tmp_path` and `urlopen` is always monkeypatched).
- [ ] Observable check: `python -m pytest tests/test_theme_button_styles.py -v` still passes (the theme edit only adds a branch and a private helper).

**Verify:**
```bash
python -m pytest tests/test_github_push_safety.py tests/test_theme_button_styles.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks

- **Deadlock from a non-reentrant lock**: `push_state_now()` holds `_PUSH_LOCK` and calls `github_push_state`, which must not acquire `_PUSH_LOCK`. Caught by the phase-1 `test_push_state_now_pushes_live_state_and_records_ok` (it would hang until the harness timeout).
- **Background worker leaking between tests**: a thread still running after a test would pollute later assertions and the frozen suite. The autouse `drain_after_test` fixture in phase 2 clears `_PUSH_PENDING` and waits; phase-2 `test_wait_for_github_push_times_out_while_a_push_runs_then_returns_true` would fail if waiting semantics are wrong.
- **Coalescing race** (a schedule that arrives between the worker clearing the flag and exiting): covered by `test_scheduled_pushes_never_overlap_and_the_last_push_holds_the_latest_state`, which asserts the final recorded state equals a fresh `export_app_state()`.
- **409 retry retrying too much or not at all**: covered by the two 409 tests counting exactly two PUTs and two GETs; the frozen `tests/test_state_backup_on_save.py` proves a plain `OSError` still returns `False` without retrying.
- **`_record_sync_status` signature change**: existing callers pass one positional argument, so the default `detail=""` keeps them working; `tests/test_state_backup_on_save.py` and the page render path catch a broken payload shape.
- **Backup PUT counted as a state PUT**: the GitHub fixture stubs `data.github_push_backup`, so phase-1/2 PUT counts measure only the state file; if a later change needs real backup behaviour, `_state_backup_on_save` tests still cover it.
- **Page 6 AppTest** is the heaviest check: if the admin gate is not satisfied, the push button is absent and `_click_push` fails with an explicit message instead of silently passing.
- **`theme.sync_status` rendering callable**: phase 3 renders through the same warning call the existing fallback branch uses, and `_page_text` accepts `warning`, `error`, `info`, `markdown` or `success` so the test does not pin one Streamlit primitive.

## Open questions

- The exact admin-gate condition and session-state keys at the top of `pages/6_💾_API_Data.py` are not shown in the provided facts. Assumption: the phase reads them from the file it is already editing and sets exactly those keys in the `api_data_page` fixture; the gate itself is not modified. If the page turns out to have no gate, the fixture sets nothing.
- The exact JSON key names of `export_app_state()` beyond `"scores"` and `"cup"` are not shown. Assumption: tests never hard-code them — they compare recorded push payloads against `data.export_app_state()` and build fixture states by exporting real files.
- The existing body of `github_push_state` (sha GET, PUT body) and the exact `_record_sync_status` write are not shown verbatim. Assumption: the phase moves those request blocks unchanged into `_get_sha`/`_put` and only adds the `"detail"` key, keeping the existing time value.
- Whether `data.py` already imports `time`, `urllib.error` and `pathlib`. Assumption: add only the missing ones; `pathlib` is already used by `_load_latest_backup`.
- `wait_for_github_push` timeout semantics: assumption (from the spec's open question) is `True` when idle before the timeout and `False` on timeout.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/029-data-safety-piece-1-safe-github/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/029-data-safety-piece-1-safe-github`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.


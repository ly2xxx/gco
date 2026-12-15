"""
GCO 2026 – shared data definitions and sample data generators.
All pages import from here so the schema stays consistent.
"""
from __future__ import annotations
import pandas as pd
import numpy as np
from datetime import date, datetime
import json, os, pathlib, base64, urllib.request, urllib.error, urllib.parse
import re
import threading
import time

# ── root data directory ──────────────────────────────────────────────────────
ROOT = pathlib.Path(__file__).parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)
BACKUP_DIR = ROOT / "backup"
BACKUP_DIR.mkdir(exist_ok=True)

def _load_latest_backup() -> tuple[dict | None, pathlib.Path | None]:
    """Scan backup/ folder for latest gco_backup_*.json file."""
    try:
        backups = sorted(BACKUP_DIR.glob("gco_backup_*.json"), reverse=True)
        if backups:
            return json.loads(backups[0].read_text(encoding="utf-8")), backups[0]
    except:
        pass
    return None, None

def save_to_backup(state_data: dict) -> str:
    """Save app state to backup folder with timestamp."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = BACKUP_DIR / f"gco_backup_{ts}.json"
    path.write_text(json.dumps(state_data, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(path)

def _upload_stamp(export_date: object) -> str:
    """YYYYMMDD_HHMMSS from a datetime, a stamp, or an ISO date string; now when it can't be read."""
    if hasattr(export_date, "strftime"):
        return export_date.strftime("%Y%m%d_%H%M%S")
    raw = str(export_date or "").strip()
    if re.fullmatch(r"\d{8}_\d{6}", raw):
        return raw
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        parsed = None
    if parsed is not None:
        return parsed.strftime("%Y%m%d_%H%M%S")
    return datetime.now().strftime("%Y%m%d_%H%M%S")

def upload_backup_name(original_name: str, export_date: str) -> str:
    """Name an uploaded JSON as a preview upload file, never as a startup backup.

    Uploads are gco_upload_<YYYYMMDD_HHMMSS>.json: the Restore picker lists them,
    but _load_latest_backup() (the startup fallback) only reads gco_backup_*.json.
    """
    name = pathlib.Path(original_name or "").name
    match = re.fullmatch(r"gco_(?:backup|upload)_(\d{8}_\d{6})\.json", name)
    stamp = match.group(1) if match else _upload_stamp(export_date)
    return f"gco_upload_{stamp}.json"

# ── GitHub persistence helpers ────────────────────────────────────────────────
# Stores the entire app state as a single JSON file in the GitHub repo.
# Requires these keys in .streamlit/secrets.toml (and Streamlit Cloud secrets):
#   GITHUB_TOKEN     – Personal Access Token with repo (contents:write) scope
#   GITHUB_REPO      – "owner/repo-name" e.g. "alice/gco"
#   GITHUB_DATA_PATH – path inside repo, default "gco_state.json"

def _gh_headers() -> dict | None:
    """Return GitHub API auth headers, or None if secrets are not configured."""
    try:
        import streamlit as st
        token = st.secrets.get("GITHUB_TOKEN", "")
        if not token:
            return None
        return {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
        }
    except Exception:
        return None

def _gh_api_url() -> str | None:
    """Return the GitHub Contents API URL for the state file, or None."""
    try:
        import streamlit as st
        repo = st.secrets.get("GITHUB_REPO", "")
        path = st.secrets.get("GITHUB_DATA_PATH", "gco_state.json")
        if not repo:
            return None
        return f"https://api.github.com/repos/{repo}/contents/{path}"
    except Exception:
        return None

def github_load_state() -> dict | None:
    """Fetch persisted app state from GitHub. Returns None if unavailable."""
    headers = _gh_headers()
    url = _gh_api_url()
    if not headers or not url:
        return None
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = json.loads(resp.read())
            content = base64.b64decode(payload["content"]).decode("utf-8")
            return json.loads(content)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None  # File not yet created in repo – first push will create it
        return None
    except Exception:
        return None

def github_push_state(state: dict) -> bool:
    """Push the full app state dict to GitHub. Returns True on success."""
    headers = _gh_headers()
    url = _gh_api_url()
    if not headers or not url:
        return False

    def _get_sha() -> str | None:
        # Fetch the current file SHA so GitHub accepts the update (None when the file is new).
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.loads(resp.read()).get("sha")
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise  # Unexpected error – bail out
            return None

    def _put(sha: str | None) -> bool:
        content_b64 = base64.b64encode(
            json.dumps(state, ensure_ascii=False, indent=2).encode("utf-8")
        ).decode("ascii")

        payload: dict = {
            "message": f"chore: auto-save GCO state [{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} UTC]",
            "content": content_b64,
        }
        if sha:
            payload["sha"] = sha

        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=headers, method="PUT")
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status in (200, 201)

    try:
        try:
            pushed = _put(_get_sha())
        except urllib.error.HTTPError as e:
            if e.code != 409:
                raise
            # Someone else updated the file since we read its SHA: read it again, try once more.
            pushed = _put(_get_sha())
    except Exception:
        return False
    if pushed:
        # Keep backup/ current: startup falls back to the newest file there, so it
        # must never be older than the live state (see github_push_backup).
        github_push_backup(state)
    return pushed

def github_push_backup(state: dict) -> bool:
    """Commit a dated copy of the state to backup/ in the GitHub repo.

    The app falls back to the newest backup/gco_backup_*.json when it restarts
    without usable local data. Writing one on every save means that fallback
    always holds the latest state instead of an old snapshot. Never raises;
    a failure here does not fail the save.
    """
    try:
        import streamlit as st
        headers = _gh_headers()
        repo = st.secrets.get("GITHUB_REPO", "")
        if not headers or not repo:
            return False
        name = f"gco_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        url = f"https://api.github.com/repos/{repo}/contents/backup/{name}"
        payload = {
            "message": f"chore: backup GCO state [{name}]",
            "content": base64.b64encode(
                json.dumps(state, ensure_ascii=False, indent=2).encode("utf-8")
            ).decode("ascii"),
        }
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="PUT")
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status in (200, 201)
    except Exception as e:
        print(f"Error writing state backup to GitHub: {e}")
        return False

def github_upload_image(file_bytes: bytes, file_name: str) -> bool:
    """Upload an image to GitHub repository under 'scorecard_images/' folder."""
    try:
        import streamlit as st
        token = st.secrets.get("GITHUB_TOKEN", "")
        repo = st.secrets.get("GITHUB_REPO", "")
        if not token or not repo:
            return False
            
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
        }
        
        quoted_file_name = urllib.parse.quote(file_name)
        url = f"https://api.github.com/repos/{repo}/contents/scorecard_images/{quoted_file_name}"
        
        content_b64 = base64.b64encode(file_bytes).decode("ascii")
        payload = {
            "message": f"Upload scorecard image: {file_name}",
            "content": content_b64,
        }
        
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method="PUT")
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status in (200, 201)
    except Exception as e:
        print(f"Error uploading image to GitHub: {e}")
        return False

def _sync_github_to_local(gh_state: dict) -> None:
    """Write the GitHub state dict to local data/ files (only when missing)."""
    def _missing(fname: str) -> bool:
        return not (DATA_DIR / fname).exists()

    if _missing("scores.csv") and "scores" in gh_state:
        pd.DataFrame(gh_state["scores"]).to_csv(DATA_DIR / "scores.csv", index=False)
    if _missing("announcements.json") and "announcements" in gh_state:
        (DATA_DIR / "announcements.json").write_text(
            json.dumps(gh_state["announcements"], ensure_ascii=False, indent=2), encoding="utf-8")
    if _missing("events.json") and "events" in gh_state:
        (DATA_DIR / "events.json").write_text(
            json.dumps(gh_state["events"], ensure_ascii=False, indent=2), encoding="utf-8")
    if _missing("cup.json") and "cup" in gh_state:
        (DATA_DIR / "cup.json").write_text(
            json.dumps(gh_state["cup"], ensure_ascii=False, indent=2), encoding="utf-8")
    if _missing("outing.json") and "outing" in gh_state:
        (DATA_DIR / "outing.json").write_text(
            json.dumps(gh_state["outing"], ensure_ascii=False, indent=2), encoding="utf-8")

# ── Startup hydration ──────────────────────────────────────────────────────────
# Priority: GitHub (authoritative) → local backup/ → defaults
_GH_STATE = github_load_state()
if _GH_STATE:
    _sync_github_to_local(_GH_STATE)

# Initialize global fallback state from latest backup if available
_GLOBAL_BACKUP, _LATEST_BACKUP_PATH = _load_latest_backup()

def _sync_backup_to_local() -> None:
    """Fill data/ files that are missing from the newest backup; never replace one that exists.

    An existing data/ file is the live state. Comparing file dates used to let any
    newer file in backup/ (an uploaded preview, say) replace it at startup.
    """
    if not _GLOBAL_BACKUP: return

    def is_missing(file_name):
        return not (DATA_DIR / file_name).exists()

    if is_missing("scores.csv") and "scores" in _GLOBAL_BACKUP:
        pd.DataFrame(_GLOBAL_BACKUP["scores"]).to_csv(DATA_DIR / "scores.csv", index=False)
    if is_missing("announcements.json") and "announcements" in _GLOBAL_BACKUP:
        (DATA_DIR / "announcements.json").write_text(json.dumps(_GLOBAL_BACKUP["announcements"], ensure_ascii=False, indent=2), encoding="utf-8")
    if is_missing("events.json") and "events" in _GLOBAL_BACKUP:
        (DATA_DIR / "events.json").write_text(json.dumps(_GLOBAL_BACKUP["events"], ensure_ascii=False, indent=2), encoding="utf-8")
    if is_missing("cup.json") and "cup" in _GLOBAL_BACKUP:
        (DATA_DIR / "cup.json").write_text(json.dumps(_GLOBAL_BACKUP["cup"], ensure_ascii=False, indent=2), encoding="utf-8")
    if is_missing("outing.json") and "outing" in _GLOBAL_BACKUP:
        (DATA_DIR / "outing.json").write_text(json.dumps(_GLOBAL_BACKUP["outing"], ensure_ascii=False, indent=2), encoding="utf-8")

_sync_backup_to_local()

# ── Club constants ────────────────────────────────────────────────────────────
CLUB_NAME = "GCO Golf Club"
SEASON = "2026"

PLAYERS: list[str] = [
    "刘北南", "Jacky", "赵鲲", "杨子初", "Neo", "徐峥",
    "张纬", "曹振波", "李扬", "王文龙", "曾诚", "Justin", "杨明"
]

# Red / Black team assignment (6 each)
RED_TEAM  = PLAYERS[:6]
BLACK_TEAM = PLAYERS[6:]

# Individual league tournaments (联赛)
LEAGUE_TOURNAMENTS: dict[str, dict] = {
    "2026个人联赛": {"period": "2026-04-01 ~ 2026-09-30", "games": 6},
}

# Team match types (now referred to as Outing Days)
OUTING_MATCHES: list[dict] = [
    {"id": "om1", "name": "Outing Day 1: Fourball Betterball Match Play",  "format": "doubles", "hcp_allowance": "90%"},
    {"id": "om2", "name": "Outing Day 2: Fourball Betterball Stableford",  "format": "doubles", "hcp_allowance": "85%"},
    {"id": "om3", "name": "Outing Day 3: 2-Man Scramble",                  "format": "doubles", "hcp_allowance": "35%/15%"},
    {"id": "om4", "name": "Outing Day 4: 4-Man Scramble",                  "format": "fours",   "hcp_allowance": "25%/20%/15%/10%"},
]

# ── Upcoming events (editable JSON) ──────────────────────────────────────────
EVENTS_FILE = DATA_DIR / "events.json"

DEFAULT_EVENTS: list[dict] = [
    {
        "date": "2026-04-04",
        "name": "联赛第1轮 - Stroke Play",
        "type": "League",
        "details": "Stroke Play, OOM Qualifying"
    },
    {
        "date": "2026-04-12",
        "name": "个人杯赛第一轮开始",
        "type": "Cup",
        "details": "Knockout Match Play, R1 fixtures announced"
    },
    {
        "date": "2026-04-26",
        "name": "Outing Day 1 (Team Match)",
        "type": "Outing",
        "details": "Format: Fourball Betterball Match Play"
    },
    {
        "date": "2026-05-17",
        "name": "联赛第2轮 - Stroke Play",
        "type": "League",
        "details": "Stroke Play, OOM Qualifying"
    },
    {
        "date": "2026-05-31",
        "name": "Outing Day 2 (Team Match)",
        "type": "Outing",
        "details": "Format: Fourball Betterball Stableford"
    },
    {
        "date": "2026-06-07",
        "name": "联赛第3轮 - Stroke Play",
        "type": "League",
        "details": "Stroke Play, OOM Qualifying"
    },
    {
        "date": "2026-06-14",
        "name": "个人杯赛半决赛",
        "type": "Cup",
        "details": "Knockout Match Play Semi-Finals"
    },
    {
        "date": "2026-06-21",
        "name": "Outing Day 3 (Team Match)",
        "type": "Outing",
        "details": "Format: 2-Man Scramble + League Game 4"
    },
    {
        "date": "2026-07-19",
        "name": "联赛第5轮 - Stroke Play",
        "type": "League",
        "details": "Stroke Play, OOM Qualifying"
    },
    {
        "date": "2026-08-09",
        "name": "联赛第6轮 - Stroke Play",
        "type": "League",
        "details": "Stroke Play, OOM Qualifying"
    },
    {
        "date": "2026-08-23",
        "name": "Outing Day 4 (Team Match)",
        "type": "Outing",
        "details": "Format: 4-Man Scramble + Cup Final"
    },
    {
        "date": "2026-09-13",
        "name": "年终总决赛",
        "type": "Grand Final",
        "details": "36-Hole Stroke Play + Beat the Champion"
    }
]


def load_events() -> list[dict]:
    if EVENTS_FILE.exists():
        return json.loads(EVENTS_FILE.read_text(encoding="utf-8"))
    if _GLOBAL_BACKUP and "events" in _GLOBAL_BACKUP:
        return _GLOBAL_BACKUP["events"]
    return DEFAULT_EVENTS

def save_events(events: list[dict], *, push: bool = True) -> None:
    EVENTS_FILE.write_text(json.dumps(events, ensure_ascii=False, indent=2), encoding="utf-8")
    if push:
        _schedule_github_push()

# ── Announcements ─────────────────────────────────────────────────────────────
ANNOUNCEMENTS_FILE = DATA_DIR / "announcements.json"

DEFAULT_ANNOUNCEMENTS: list[dict] = [
    {
        "id": "ann-001",
        "title": "🏌️ 2026赛季正式开幕！",
        "date": "2026-03-29",
        "author": "组委会",
        "pinned": True,
        "body": "全体GCO成员，2026赛季即将拉开帷幕！\n\n**赛历亮点：**\n- 个人联赛：6场 18-Hole Stroke Play，排名前三晋级总决赛\n- 个人杯赛：Knockout Match Play，12人单场淘汰赛决出冠军\n- 团队赛：红队 vs 黑队，4场 Outing Day 积分对抗赛\n- 年终总决赛：36洞Stroke Play，排名前三+杯赛冠军\n\n请所有成员确认Scottish Golf账户有效，并关注微信群通知。\n\n预祝大家2026赛季愉快！⛳",
        "tags": [
            "赛季开幕",
            "重要"
        ]
    },
    {
        "id": "ann-002",
        "title": "📋 个人杯赛抽签结果公布",
        "date": "2026-03-29",
        "author": "组委会",
        "pinned": False,
        "body": "个人杯赛（Knockout Match Play）抽签已完成。\n\n**第一轮（April）对阵：**\n- P3 vs P4｜P5 vs P6｜P9 vs P10｜P11 vs P12\n\nP1、P2、P7、P8自动晋级第二轮。\n\n拥有主场权的选手请尽早联系对手确认比赛时间和场地。",
        "tags": [
            "杯赛",
            "抽签"
        ]
    }
]


def load_announcements() -> list[dict]:
    if ANNOUNCEMENTS_FILE.exists():
        return json.loads(ANNOUNCEMENTS_FILE.read_text(encoding="utf-8"))
    if _GLOBAL_BACKUP and "announcements" in _GLOBAL_BACKUP:
        return _GLOBAL_BACKUP["announcements"]
    return DEFAULT_ANNOUNCEMENTS

def save_announcements(anns: list[dict], *, push: bool = True) -> None:
    ANNOUNCEMENTS_FILE.write_text(json.dumps(anns, ensure_ascii=False, indent=2), encoding="utf-8")
    if push:
        _schedule_github_push()

# ── League score data ─────────────────────────────────────────────────────────
SCORES_FILE = DATA_DIR / "scores.csv"

def _sample_scores() -> pd.DataFrame:
    return pd.DataFrame([
    {
        "Player": "刘北南",
        "Tournament": "2026个人联赛",
        "Game": "Game 1",
        "Game_No": 1,
        "Net_Score": -8,
        "Gross_Score": 93,
        "Birdies": 3,
        "Pars": 8,
        "Bogeys": 3,
        "Double_Bogeys": 3,
        "Eagles": 0,
        "Stableford": 37
    },
    {
        "Player": "Jacky",
        "Tournament": "2026个人联赛",
        "Game": "Game 1",
        "Game_No": 1,
        "Net_Score": -4,
        "Gross_Score": 72,
        "Birdies": 2,
        "Pars": 13,
        "Bogeys": 5,
        "Double_Bogeys": 3,
        "Eagles": 1,
        "Stableford": 39
    },
    {
        "Player": "赵鲲",
        "Tournament": "2026个人联赛",
        "Game": "Game 1",
        "Game_No": 1,
        "Net_Score": 5,
        "Gross_Score": 73,
        "Birdies": 4,
        "Pars": 8,
        "Bogeys": 3,
        "Double_Bogeys": 1,
        "Eagles": 0,
        "Stableford": 40
    },
    {
        "Player": "杨子初",
        "Tournament": "2026个人联赛",
        "Game": "Game 1",
        "Game_No": 1,
        "Net_Score": 13,
        "Gross_Score": 89,
        "Birdies": 2,
        "Pars": 12,
        "Bogeys": 3,
        "Double_Bogeys": 1,
        "Eagles": 0,
        "Stableford": 31
    },
    {
        "Player": "杨明",
        "Tournament": "2026个人联赛",
        "Game": "Game 1",
        "Game_No": 1,
        "Net_Score": 13,
        "Gross_Score": 89,
        "Birdies": 3,
        "Pars": 12,
        "Bogeys": 3,
        "Double_Bogeys": 0,
        "Eagles": 0,
        "Stableford": 31
    },
    {
        "Player": "Neo",
        "Tournament": "2026个人联赛",
        "Game": "Game 1",
        "Game_No": 1,
        "Net_Score": -8,
        "Gross_Score": 86,
        "Birdies": 4,
        "Pars": 4,
        "Bogeys": 6,
        "Double_Bogeys": 3,
        "Eagles": 0,
        "Stableford": 36
    },
    {
        "Player": "徐峥",
        "Tournament": "2026个人联赛",
        "Game": "Game 1",
        "Game_No": 1,
        "Net_Score": -6,
        "Gross_Score": 92,
        "Birdies": 3,
        "Pars": 7,
        "Bogeys": 0,
        "Double_Bogeys": 3,
        "Eagles": 0,
        "Stableford": 40
    },
    {
        "Player": "张纬",
        "Tournament": "2026个人联赛",
        "Game": "Game 1",
        "Game_No": 1,
        "Net_Score": 10,
        "Gross_Score": 93,
        "Birdies": 3,
        "Pars": 5,
        "Bogeys": 2,
        "Double_Bogeys": 1,
        "Eagles": 0,
        "Stableford": 28
    },
    {
        "Player": "曹振波",
        "Tournament": "2026个人联赛",
        "Game": "Game 1",
        "Game_No": 1,
        "Net_Score": 6,
        "Gross_Score": 74,
        "Birdies": 3,
        "Pars": 10,
        "Bogeys": 6,
        "Double_Bogeys": 2,
        "Eagles": 0,
        "Stableford": 41
    },
    {
        "Player": "李扬",
        "Tournament": "2026个人联赛",
        "Game": "Game 1",
        "Game_No": 1,
        "Net_Score": 2,
        "Gross_Score": 79,
        "Birdies": 4,
        "Pars": 7,
        "Bogeys": 0,
        "Double_Bogeys": 1,
        "Eagles": 1,
        "Stableford": 30
    },
    {
        "Player": "王文龙",
        "Tournament": "2026个人联赛",
        "Game": "Game 1",
        "Game_No": 1,
        "Net_Score": 3,
        "Gross_Score": 73,
        "Birdies": 3,
        "Pars": 8,
        "Bogeys": 2,
        "Double_Bogeys": 0,
        "Eagles": 1,
        "Stableford": 37
    },
    {
        "Player": "曾诚",
        "Tournament": "2026个人联赛",
        "Game": "Game 1",
        "Game_No": 1,
        "Net_Score": 18,
        "Gross_Score": 83,
        "Birdies": 0,
        "Pars": 12,
        "Bogeys": 4,
        "Double_Bogeys": 2,
        "Eagles": 0,
        "Stableford": 32
    },
    {
        "Player": "Justin",
        "Tournament": "2026个人联赛",
        "Game": "Game 1",
        "Game_No": 1,
        "Net_Score": 13,
        "Gross_Score": 94,
        "Birdies": 2,
        "Pars": 12,
        "Bogeys": 5,
        "Double_Bogeys": 1,
        "Eagles": 1,
        "Stableford": 32
    },
    {
        "Player": "刘北南",
        "Tournament": "2026个人联赛",
        "Game": "Game 2",
        "Game_No": 2,
        "Net_Score": -3,
        "Gross_Score": 90,
        "Birdies": 3,
        "Pars": 5,
        "Bogeys": 5,
        "Double_Bogeys": 0,
        "Eagles": 1,
        "Stableford": 28
    },
    {
        "Player": "Jacky",
        "Tournament": "2026个人联赛",
        "Game": "Game 2",
        "Game_No": 2,
        "Net_Score": 13,
        "Gross_Score": 93,
        "Birdies": 3,
        "Pars": 10,
        "Bogeys": 3,
        "Double_Bogeys": 2,
        "Eagles": 0,
        "Stableford": 38
    },
    {
        "Player": "赵鲲",
        "Tournament": "2026个人联赛",
        "Game": "Game 2",
        "Game_No": 2,
        "Net_Score": 6,
        "Gross_Score": 83,
        "Birdies": 2,
        "Pars": 9,
        "Bogeys": 0,
        "Double_Bogeys": 0,
        "Eagles": 0,
        "Stableford": 29
    },
    {
        "Player": "杨子初",
        "Tournament": "2026个人联赛",
        "Game": "Game 2",
        "Game_No": 2,
        "Net_Score": 3,
        "Gross_Score": 90,
        "Birdies": 3,
        "Pars": 8,
        "Bogeys": 5,
        "Double_Bogeys": 2,
        "Eagles": 0,
        "Stableford": 38
    },
    {
        "Player": "Neo",
        "Tournament": "2026个人联赛",
        "Game": "Game 2",
        "Game_No": 2,
        "Net_Score": 7,
        "Gross_Score": 89,
        "Birdies": 2,
        "Pars": 9,
        "Bogeys": 0,
        "Double_Bogeys": 2,
        "Eagles": 1,
        "Stableford": 32
    },
    {
        "Player": "徐峥",
        "Tournament": "2026个人联赛",
        "Game": "Game 2",
        "Game_No": 2,
        "Net_Score": 8,
        "Gross_Score": 70,
        "Birdies": 1,
        "Pars": 8,
        "Bogeys": 6,
        "Double_Bogeys": 0,
        "Eagles": 0,
        "Stableford": 33
    },
    {
        "Player": "张纬",
        "Tournament": "2026个人联赛",
        "Game": "Game 2",
        "Game_No": 2,
        "Net_Score": 19,
        "Gross_Score": 95,
        "Birdies": 0,
        "Pars": 6,
        "Bogeys": 5,
        "Double_Bogeys": 0,
        "Eagles": 1,
        "Stableford": 31
    },
    {
        "Player": "曹振波",
        "Tournament": "2026个人联赛",
        "Game": "Game 2",
        "Game_No": 2,
        "Net_Score": 17,
        "Gross_Score": 78,
        "Birdies": 2,
        "Pars": 10,
        "Bogeys": 0,
        "Double_Bogeys": 2,
        "Eagles": 1,
        "Stableford": 38
    },
    {
        "Player": "李扬",
        "Tournament": "2026个人联赛",
        "Game": "Game 2",
        "Game_No": 2,
        "Net_Score": 19,
        "Gross_Score": 89,
        "Birdies": 2,
        "Pars": 8,
        "Bogeys": 2,
        "Double_Bogeys": 3,
        "Eagles": 0,
        "Stableford": 30
    },
    {
        "Player": "王文龙",
        "Tournament": "2026个人联赛",
        "Game": "Game 2",
        "Game_No": 2,
        "Net_Score": 0,
        "Gross_Score": 70,
        "Birdies": 0,
        "Pars": 4,
        "Bogeys": 5,
        "Double_Bogeys": 2,
        "Eagles": 1,
        "Stableford": 34
    },
    {
        "Player": "曾诚",
        "Tournament": "2026个人联赛",
        "Game": "Game 2",
        "Game_No": 2,
        "Net_Score": 11,
        "Gross_Score": 74,
        "Birdies": 4,
        "Pars": 9,
        "Bogeys": 6,
        "Double_Bogeys": 0,
        "Eagles": 0,
        "Stableford": 37
    },
    {
        "Player": "Justin",
        "Tournament": "2026个人联赛",
        "Game": "Game 2",
        "Game_No": 2,
        "Net_Score": 4,
        "Gross_Score": 83,
        "Birdies": 0,
        "Pars": 7,
        "Bogeys": 1,
        "Double_Bogeys": 1,
        "Eagles": 1,
        "Stableford": 36
    },
    {
        "Player": "刘北南",
        "Tournament": "2026个人联赛",
        "Game": "Game 3",
        "Game_No": 3,
        "Net_Score": 8,
        "Gross_Score": 80,
        "Birdies": 4,
        "Pars": 4,
        "Bogeys": 2,
        "Double_Bogeys": 0,
        "Eagles": 0,
        "Stableford": 41
    },
    {
        "Player": "Jacky",
        "Tournament": "2026个人联赛",
        "Game": "Game 3",
        "Game_No": 3,
        "Net_Score": 0,
        "Gross_Score": 97,
        "Birdies": 2,
        "Pars": 10,
        "Bogeys": 3,
        "Double_Bogeys": 1,
        "Eagles": 1,
        "Stableford": 41
    },
    {
        "Player": "赵鲲",
        "Tournament": "2026个人联赛",
        "Game": "Game 3",
        "Game_No": 3,
        "Net_Score": -3,
        "Gross_Score": 93,
        "Birdies": 1,
        "Pars": 11,
        "Bogeys": 5,
        "Double_Bogeys": 1,
        "Eagles": 1,
        "Stableford": 31
    },
    {
        "Player": "杨子初",
        "Tournament": "2026个人联赛",
        "Game": "Game 3",
        "Game_No": 3,
        "Net_Score": -8,
        "Gross_Score": 72,
        "Birdies": 2,
        "Pars": 13,
        "Bogeys": 0,
        "Double_Bogeys": 1,
        "Eagles": 1,
        "Stableford": 30
    },
    {
        "Player": "Neo",
        "Tournament": "2026个人联赛",
        "Game": "Game 3",
        "Game_No": 3,
        "Net_Score": 11,
        "Gross_Score": 79,
        "Birdies": 4,
        "Pars": 9,
        "Bogeys": 3,
        "Double_Bogeys": 0,
        "Eagles": 0,
        "Stableford": 39
    },
    {
        "Player": "徐峥",
        "Tournament": "2026个人联赛",
        "Game": "Game 3",
        "Game_No": 3,
        "Net_Score": -10,
        "Gross_Score": 92,
        "Birdies": 2,
        "Pars": 11,
        "Bogeys": 4,
        "Double_Bogeys": 1,
        "Eagles": 0,
        "Stableford": 36
    },
    {
        "Player": "张纬",
        "Tournament": "2026个人联赛",
        "Game": "Game 3",
        "Game_No": 3,
        "Net_Score": -6,
        "Gross_Score": 87,
        "Birdies": 0,
        "Pars": 10,
        "Bogeys": 4,
        "Double_Bogeys": 0,
        "Eagles": 1,
        "Stableford": 33
    },
    {
        "Player": "曹振波",
        "Tournament": "2026个人联赛",
        "Game": "Game 3",
        "Game_No": 3,
        "Net_Score": 13,
        "Gross_Score": 71,
        "Birdies": 0,
        "Pars": 8,
        "Bogeys": 1,
        "Double_Bogeys": 1,
        "Eagles": 1,
        "Stableford": 30
    },
    {
        "Player": "李扬",
        "Tournament": "2026个人联赛",
        "Game": "Game 3",
        "Game_No": 3,
        "Net_Score": 10,
        "Gross_Score": 73,
        "Birdies": 0,
        "Pars": 9,
        "Bogeys": 5,
        "Double_Bogeys": 0,
        "Eagles": 0,
        "Stableford": 40
    },
    {
        "Player": "王文龙",
        "Tournament": "2026个人联赛",
        "Game": "Game 3",
        "Game_No": 3,
        "Net_Score": 19,
        "Gross_Score": 87,
        "Birdies": 2,
        "Pars": 7,
        "Bogeys": 4,
        "Double_Bogeys": 2,
        "Eagles": 0,
        "Stableford": 28
    },
    {
        "Player": "曾诚",
        "Tournament": "2026个人联赛",
        "Game": "Game 3",
        "Game_No": 3,
        "Net_Score": -6,
        "Gross_Score": 98,
        "Birdies": 2,
        "Pars": 8,
        "Bogeys": 3,
        "Double_Bogeys": 3,
        "Eagles": 0,
        "Stableford": 29
    },
    {
        "Player": "Justin",
        "Tournament": "2026个人联赛",
        "Game": "Game 3",
        "Game_No": 3,
        "Net_Score": -2,
        "Gross_Score": 84,
        "Birdies": 3,
        "Pars": 8,
        "Bogeys": 3,
        "Double_Bogeys": 3,
        "Eagles": 0,
        "Stableford": 36
    },
    {
        "Player": "刘北南",
        "Tournament": "2026个人联赛",
        "Game": "Game 4",
        "Game_No": 4,
        "Net_Score": 6,
        "Gross_Score": 84,
        "Birdies": 4,
        "Pars": 6,
        "Bogeys": 6,
        "Double_Bogeys": 1,
        "Eagles": 1,
        "Stableford": 35
    },
    {
        "Player": "Jacky",
        "Tournament": "2026个人联赛",
        "Game": "Game 4",
        "Game_No": 4,
        "Net_Score": 15,
        "Gross_Score": 83,
        "Birdies": 1,
        "Pars": 4,
        "Bogeys": 2,
        "Double_Bogeys": 3,
        "Eagles": 0,
        "Stableford": 40
    },
    {
        "Player": "赵鲲",
        "Tournament": "2026个人联赛",
        "Game": "Game 4",
        "Game_No": 4,
        "Net_Score": 6,
        "Gross_Score": 74,
        "Birdies": 1,
        "Pars": 9,
        "Bogeys": 2,
        "Double_Bogeys": 0,
        "Eagles": 1,
        "Stableford": 37
    },
    {
        "Player": "杨子初",
        "Tournament": "2026个人联赛",
        "Game": "Game 4",
        "Game_No": 4,
        "Net_Score": -7,
        "Gross_Score": 78,
        "Birdies": 1,
        "Pars": 10,
        "Bogeys": 5,
        "Double_Bogeys": 2,
        "Eagles": 1,
        "Stableford": 38
    },
    {
        "Player": "Neo",
        "Tournament": "2026个人联赛",
        "Game": "Game 4",
        "Game_No": 4,
        "Net_Score": -1,
        "Gross_Score": 73,
        "Birdies": 3,
        "Pars": 13,
        "Bogeys": 6,
        "Double_Bogeys": 0,
        "Eagles": 0,
        "Stableford": 28
    },
    {
        "Player": "徐峥",
        "Tournament": "2026个人联赛",
        "Game": "Game 4",
        "Game_No": 4,
        "Net_Score": -6,
        "Gross_Score": 86,
        "Birdies": 2,
        "Pars": 7,
        "Bogeys": 2,
        "Double_Bogeys": 3,
        "Eagles": 0,
        "Stableford": 39
    },
    {
        "Player": "张纬",
        "Tournament": "2026个人联赛",
        "Game": "Game 4",
        "Game_No": 4,
        "Net_Score": 18,
        "Gross_Score": 79,
        "Birdies": 1,
        "Pars": 13,
        "Bogeys": 4,
        "Double_Bogeys": 1,
        "Eagles": 1,
        "Stableford": 35
    },
    {
        "Player": "曹振波",
        "Tournament": "2026个人联赛",
        "Game": "Game 4",
        "Game_No": 4,
        "Net_Score": 17,
        "Gross_Score": 77,
        "Birdies": 4,
        "Pars": 13,
        "Bogeys": 1,
        "Double_Bogeys": 0,
        "Eagles": 1,
        "Stableford": 28
    },
    {
        "Player": "李扬",
        "Tournament": "2026个人联赛",
        "Game": "Game 4",
        "Game_No": 4,
        "Net_Score": -2,
        "Gross_Score": 83,
        "Birdies": 4,
        "Pars": 13,
        "Bogeys": 1,
        "Double_Bogeys": 3,
        "Eagles": 0,
        "Stableford": 38
    },
    {
        "Player": "王文龙",
        "Tournament": "2026个人联赛",
        "Game": "Game 4",
        "Game_No": 4,
        "Net_Score": 15,
        "Gross_Score": 96,
        "Birdies": 1,
        "Pars": 12,
        "Bogeys": 0,
        "Double_Bogeys": 2,
        "Eagles": 0,
        "Stableford": 32
    },
    {
        "Player": "曾诚",
        "Tournament": "2026个人联赛",
        "Game": "Game 4",
        "Game_No": 4,
        "Net_Score": -10,
        "Gross_Score": 93,
        "Birdies": 1,
        "Pars": 10,
        "Bogeys": 2,
        "Double_Bogeys": 1,
        "Eagles": 1,
        "Stableford": 29
    },
    {
        "Player": "Justin",
        "Tournament": "2026个人联赛",
        "Game": "Game 4",
        "Game_No": 4,
        "Net_Score": 12,
        "Gross_Score": 92,
        "Birdies": 1,
        "Pars": 6,
        "Bogeys": 0,
        "Double_Bogeys": 3,
        "Eagles": 1,
        "Stableford": 31
    },
    {
        "Player": "刘北南",
        "Tournament": "2026个人联赛",
        "Game": "Game 5",
        "Game_No": 5,
        "Net_Score": -10,
        "Gross_Score": 73,
        "Birdies": 0,
        "Pars": 12,
        "Bogeys": 6,
        "Double_Bogeys": 0,
        "Eagles": 1,
        "Stableford": 30
    },
    {
        "Player": "Jacky",
        "Tournament": "2026个人联赛",
        "Game": "Game 5",
        "Game_No": 5,
        "Net_Score": 1,
        "Gross_Score": 87,
        "Birdies": 3,
        "Pars": 12,
        "Bogeys": 0,
        "Double_Bogeys": 0,
        "Eagles": 0,
        "Stableford": 32
    },
    {
        "Player": "赵鲲",
        "Tournament": "2026个人联赛",
        "Game": "Game 5",
        "Game_No": 5,
        "Net_Score": 19,
        "Gross_Score": 93,
        "Birdies": 1,
        "Pars": 13,
        "Bogeys": 3,
        "Double_Bogeys": 2,
        "Eagles": 0,
        "Stableford": 30
    },
    {
        "Player": "杨子初",
        "Tournament": "2026个人联赛",
        "Game": "Game 5",
        "Game_No": 5,
        "Net_Score": 18,
        "Gross_Score": 70,
        "Birdies": 0,
        "Pars": 6,
        "Bogeys": 1,
        "Double_Bogeys": 0,
        "Eagles": 0,
        "Stableford": 37
    },
    {
        "Player": "Neo",
        "Tournament": "2026个人联赛",
        "Game": "Game 5",
        "Game_No": 5,
        "Net_Score": 19,
        "Gross_Score": 73,
        "Birdies": 1,
        "Pars": 9,
        "Bogeys": 6,
        "Double_Bogeys": 2,
        "Eagles": 1,
        "Stableford": 36
    },
    {
        "Player": "徐峥",
        "Tournament": "2026个人联赛",
        "Game": "Game 5",
        "Game_No": 5,
        "Net_Score": 2,
        "Gross_Score": 75,
        "Birdies": 4,
        "Pars": 12,
        "Bogeys": 0,
        "Double_Bogeys": 2,
        "Eagles": 0,
        "Stableford": 38
    },
    {
        "Player": "张纬",
        "Tournament": "2026个人联赛",
        "Game": "Game 5",
        "Game_No": 5,
        "Net_Score": 14,
        "Gross_Score": 73,
        "Birdies": 2,
        "Pars": 5,
        "Bogeys": 3,
        "Double_Bogeys": 3,
        "Eagles": 0,
        "Stableford": 33
    },
    {
        "Player": "曹振波",
        "Tournament": "2026个人联赛",
        "Game": "Game 5",
        "Game_No": 5,
        "Net_Score": 19,
        "Gross_Score": 79,
        "Birdies": 0,
        "Pars": 8,
        "Bogeys": 3,
        "Double_Bogeys": 2,
        "Eagles": 0,
        "Stableford": 41
    },
    {
        "Player": "李扬",
        "Tournament": "2026个人联赛",
        "Game": "Game 5",
        "Game_No": 5,
        "Net_Score": 5,
        "Gross_Score": 78,
        "Birdies": 4,
        "Pars": 13,
        "Bogeys": 3,
        "Double_Bogeys": 0,
        "Eagles": 1,
        "Stableford": 35
    },
    {
        "Player": "王文龙",
        "Tournament": "2026个人联赛",
        "Game": "Game 5",
        "Game_No": 5,
        "Net_Score": -6,
        "Gross_Score": 89,
        "Birdies": 4,
        "Pars": 5,
        "Bogeys": 5,
        "Double_Bogeys": 0,
        "Eagles": 1,
        "Stableford": 33
    },
    {
        "Player": "曾诚",
        "Tournament": "2026个人联赛",
        "Game": "Game 5",
        "Game_No": 5,
        "Net_Score": -10,
        "Gross_Score": 98,
        "Birdies": 0,
        "Pars": 9,
        "Bogeys": 1,
        "Double_Bogeys": 3,
        "Eagles": 1,
        "Stableford": 39
    },
    {
        "Player": "Justin",
        "Tournament": "2026个人联赛",
        "Game": "Game 5",
        "Game_No": 5,
        "Net_Score": 2,
        "Gross_Score": 84,
        "Birdies": 3,
        "Pars": 11,
        "Bogeys": 5,
        "Double_Bogeys": 0,
        "Eagles": 1,
        "Stableford": 29
    },
    {
        "Player": "刘北南",
        "Tournament": "2026个人联赛",
        "Game": "Game 6",
        "Game_No": 6,
        "Net_Score": -2,
        "Gross_Score": 94,
        "Birdies": 1,
        "Pars": 11,
        "Bogeys": 3,
        "Double_Bogeys": 0,
        "Eagles": 0,
        "Stableford": 35
    },
    {
        "Player": "Jacky",
        "Tournament": "2026个人联赛",
        "Game": "Game 6",
        "Game_No": 6,
        "Net_Score": 12,
        "Gross_Score": 88,
        "Birdies": 4,
        "Pars": 12,
        "Bogeys": 5,
        "Double_Bogeys": 2,
        "Eagles": 0,
        "Stableford": 33
    },
    {
        "Player": "赵鲲",
        "Tournament": "2026个人联赛",
        "Game": "Game 6",
        "Game_No": 6,
        "Net_Score": -7,
        "Gross_Score": 81,
        "Birdies": 4,
        "Pars": 8,
        "Bogeys": 0,
        "Double_Bogeys": 2,
        "Eagles": 1,
        "Stableford": 40
    },
    {
        "Player": "杨子初",
        "Tournament": "2026个人联赛",
        "Game": "Game 6",
        "Game_No": 6,
        "Net_Score": -2,
        "Gross_Score": 83,
        "Birdies": 2,
        "Pars": 6,
        "Bogeys": 1,
        "Double_Bogeys": 0,
        "Eagles": 1,
        "Stableford": 38
    },
    {
        "Player": "Neo",
        "Tournament": "2026个人联赛",
        "Game": "Game 6",
        "Game_No": 6,
        "Net_Score": 15,
        "Gross_Score": 94,
        "Birdies": 4,
        "Pars": 5,
        "Bogeys": 6,
        "Double_Bogeys": 0,
        "Eagles": 0,
        "Stableford": 36
    },
    {
        "Player": "徐峥",
        "Tournament": "2026个人联赛",
        "Game": "Game 6",
        "Game_No": 6,
        "Net_Score": 0,
        "Gross_Score": 74,
        "Birdies": 0,
        "Pars": 12,
        "Bogeys": 2,
        "Double_Bogeys": 1,
        "Eagles": 1,
        "Stableford": 30
    },
    {
        "Player": "张纬",
        "Tournament": "2026个人联赛",
        "Game": "Game 6",
        "Game_No": 6,
        "Net_Score": 17,
        "Gross_Score": 97,
        "Birdies": 2,
        "Pars": 5,
        "Bogeys": 1,
        "Double_Bogeys": 1,
        "Eagles": 1,
        "Stableford": 30
    },
    {
        "Player": "曹振波",
        "Tournament": "2026个人联赛",
        "Game": "Game 6",
        "Game_No": 6,
        "Net_Score": 3,
        "Gross_Score": 73,
        "Birdies": 2,
        "Pars": 4,
        "Bogeys": 4,
        "Double_Bogeys": 0,
        "Eagles": 0,
        "Stableford": 30
    },
    {
        "Player": "李扬",
        "Tournament": "2026个人联赛",
        "Game": "Game 6",
        "Game_No": 6,
        "Net_Score": 14,
        "Gross_Score": 71,
        "Birdies": 2,
        "Pars": 9,
        "Bogeys": 3,
        "Double_Bogeys": 2,
        "Eagles": 1,
        "Stableford": 33
    },
    {
        "Player": "王文龙",
        "Tournament": "2026个人联赛",
        "Game": "Game 6",
        "Game_No": 6,
        "Net_Score": 14,
        "Gross_Score": 79,
        "Birdies": 4,
        "Pars": 9,
        "Bogeys": 5,
        "Double_Bogeys": 3,
        "Eagles": 1,
        "Stableford": 39
    },
    {
        "Player": "曾诚",
        "Tournament": "2026个人联赛",
        "Game": "Game 6",
        "Game_No": 6,
        "Net_Score": 6,
        "Gross_Score": 71,
        "Birdies": 2,
        "Pars": 5,
        "Bogeys": 6,
        "Double_Bogeys": 0,
        "Eagles": 0,
        "Stableford": 31
    },
    {
        "Player": "Justin",
        "Tournament": "2026个人联赛",
        "Game": "Game 6",
        "Game_No": 6,
        "Net_Score": 9,
        "Gross_Score": 87,
        "Birdies": 4,
        "Pars": 8,
        "Bogeys": 1,
        "Double_Bogeys": 0,
        "Eagles": 0,
        "Stableford": 33
    }
])

def load_scores() -> pd.DataFrame:
    if SCORES_FILE.exists():
        return pd.read_csv(SCORES_FILE)
    if _GLOBAL_BACKUP and "scores" in _GLOBAL_BACKUP:
        return pd.DataFrame(_GLOBAL_BACKUP["scores"])
    return _sample_scores()

def save_scores(df: pd.DataFrame, *, push: bool = True) -> None:
    df.to_csv(SCORES_FILE, index=False)
    if push:
        _schedule_github_push()

# ── Cup bracket data ──────────────────────────────────────────────────────────
CUP_FILE = DATA_DIR / "cup.json"

DEFAULT_CUP: dict = {
    "draw": {
        "P1": "刘北南",
        "P2": "Jacky",
        "P3": "Neo",
        "P4": "王文龙",
        "P5": "徐峥",
        "P6": "赵鲲",
        "P7": "曹振波",
        "P8": "杨明",
        "P9": "Justin",
        "P10": "李扬",
        "P11": "张纬",
        "P12": "曾诚"
    },
    "rounds": {
        "R1": [
            {
                "match": "P3 vs P4",
                "home": "P3",
                "winner": None,
                "score": ""
            },
            {
                "match": "P5 vs P6",
                "home": "P5",
                "winner": None,
                "score": ""
            },
            {
                "match": "P9 vs P10",
                "home": "P9",
                "winner": None,
                "score": ""
            },
            {
                "match": "P11 vs P12",
                "home": "P11",
                "winner": None,
                "score": ""
            }
        ],
        "R2": [],
        "SF": [],
        "F": []
    },
    "byes": [
        "P1",
        "P2",
        "P7",
        "P8"
    ]
}


def load_cup() -> dict:
    if CUP_FILE.exists():
        return json.loads(CUP_FILE.read_text(encoding="utf-8"))
    if _GLOBAL_BACKUP and "cup" in _GLOBAL_BACKUP:
        return _GLOBAL_BACKUP["cup"]
    return DEFAULT_CUP

def save_cup(cup: dict, *, push: bool = True) -> None:
    CUP_FILE.write_text(json.dumps(cup, ensure_ascii=False, indent=2), encoding="utf-8")
    if push:
        _schedule_github_push()

# ── Outing Match data (Red vs Black) ──────────────────────────────────────────
OUTING_FILE = DATA_DIR / "outing.json"

DEFAULT_OUTING: dict = {
    "red_team": [
        "刘北南",
        "李扬",
        "赵鲲",
        "张纬",
        "Justin",
        "曾诚"
    ],
    "black_team": [
        "Jacky",
        "曹振波",
        "杨明",
        "王文龙",
        "徐峥",
        "Neo"
    ],
    "matches": [
        {
            "id": "om1",
            "name": "Outing Day 1: Fourball Betterball Match Play",
            "date": "2026-04-26",
            "venue": "TBD",
            "red_score": None,
            "black_score": None,
            "status": "upcoming"
        },
        {
            "id": "om2",
            "name": "Outing Day 2: Fourball Betterball Stableford",
            "date": "2026-05-31",
            "venue": "TBD",
            "red_score": None,
            "black_score": None,
            "status": "upcoming"
        },
        {
            "id": "om3",
            "name": "Outing Day 3: 2-Man Scramble",
            "date": "2026-06-21",
            "venue": "TBD",
            "red_score": None,
            "black_score": None,
            "status": "upcoming"
        },
        {
            "id": "om4",
            "name": "Outing Day 4: 4-Man Scramble",
            "date": "2026-08-23",
            "venue": "TBD",
            "red_score": None,
            "black_score": None,
            "status": "upcoming"
        }
    ],
    "total_points": 8,
    "winning_threshold": 4.5
}


def load_outing() -> dict:
    if OUTING_FILE.exists():
        return json.loads(OUTING_FILE.read_text(encoding="utf-8"))
    if _GLOBAL_BACKUP and "outing" in _GLOBAL_BACKUP:
        return _GLOBAL_BACKUP["outing"]
    return DEFAULT_OUTING

def save_outing(outing: dict, *, push: bool = True) -> None:
    OUTING_FILE.write_text(json.dumps(outing, ensure_ascii=False, indent=2), encoding="utf-8")
    if push:
        _schedule_github_push()

# ── State Export/Import ────────────────────────────────────────────────────────────
def export_app_state() -> dict:
    """Export all application state as a dictionary."""
    return {
        "version": "1.0",
        "export_date": datetime.now().isoformat(),
        "events": load_events(),
        "announcements": load_announcements(),
        "cup": load_cup(),
        "outing": load_outing(),
        "scores": load_scores().to_dict(orient="records"),
    }

def _schedule_github_push() -> None:
    """Ask for a push of the full app state to GitHub, in the background.

    One daemon worker runs push_state_now() while a push is pending, so a burst
    of saves ends in one or two pushes that carry the latest state, and pushes
    never overlap. The Streamlit response is returned immediately; the outcome
    is recorded via _record_sync_status so admin pages can show it.
    """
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

def wait_for_github_push(timeout: float = 10) -> bool:
    """True once no push is pending or running; False if that takes longer than timeout seconds."""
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

# ── Sync status (written by the push thread, read by admin pages) ─────────────
SYNC_STATUS_FILE = DATA_DIR / ".sync_status.json"

def _record_sync_status(status: str, detail: str = "") -> None:
    """status: 'ok' | 'failed' | 'disabled' | 'blocked'; detail names the missing sections when blocked."""
    try:
        SYNC_STATUS_FILE.write_text(json.dumps({
            "status": status,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "detail": detail,
        }), encoding="utf-8")
    except Exception:
        pass

def get_sync_status() -> dict | None:
    """Return {'status', 'time'} for the most recent push attempt, or None."""
    try:
        if SYNC_STATUS_FILE.exists():
            return json.loads(SYNC_STATUS_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    return None

# ── Safe pushes ───────────────────────────────────────────────────────────────
# One push at a time, and never a section that is not real data: a missing data/
# file means load_* would return a backup, DEFAULT_* or sample scores, and pushing
# that would overwrite the real league state on GitHub.
_PUSH_LOCK = threading.Lock()
_STATE_SECTION_NAMES: tuple[str, ...] = ("scores", "events", "announcements", "cup", "outing")
_PUSH_PENDING = threading.Event()
_PUSH_WORKER_LOCK = threading.Lock()
_PUSH_WORKER: threading.Thread | None = None

def missing_state_sections() -> list[str]:
    """The sections whose live data/ file does not exist, in _STATE_SECTION_NAMES order."""
    files = {
        "scores": SCORES_FILE,
        "events": EVENTS_FILE,
        "announcements": ANNOUNCEMENTS_FILE,
        "cup": CUP_FILE,
        "outing": OUTING_FILE,
    }
    return [name for name in _STATE_SECTION_NAMES if not pathlib.Path(files[name]).exists()]

def push_state_now() -> str:
    """Push the live state to GitHub now: 'ok', 'failed', 'disabled' or 'blocked'.

    Holds _PUSH_LOCK for the whole run, so pushes never overlap. A missing section
    is refilled from GitHub once; if it is still missing nothing is pushed.
    """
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

def import_app_state(state: dict) -> None:
    """Import application state from a dictionary."""
    if "events" in state:
        save_events(state["events"], push=False)
    if "announcements" in state:
        save_announcements(state["announcements"], push=False)
    if "cup" in state:
        save_cup(state["cup"], push=False)
    if "outing" in state:
        save_outing(state["outing"], push=False)
    if "scores" in state:
        df = pd.DataFrame(state["scores"])
        save_scores(df, push=False)
    # One push for the whole restore, after every section is written.
    _schedule_github_push()

# ── Backup management ────────────────────────────────────────────────────────────
def list_backups() -> list[dict]:
    """List all backup files with metadata."""
    records: list[tuple[int, str, dict]] = []
    paths = sorted(BACKUP_DIR.glob("gco_backup_*.json")) + sorted(BACKUP_DIR.glob("gco_upload_*.json"))
    for path in paths:
        match = re.fullmatch(r"gco_(backup|upload)_(\d{8})_(\d{6})\.json", path.name)
        if match is None:
            continue
        kind = match.group(1)
        stamp = int(match.group(2) + match.group(3))
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            entry = {
                "filename": path.name,
                "path": str(path),
                "date": data.get("export_date", f"{match.group(2)}_{match.group(3)}"),
                "data": data
            }
        except:
            continue
        entry["kind"] = kind
        records.append((stamp, path.name, entry))
    # Newest timestamp first, whatever the prefix; the filename only breaks ties.
    records.sort(key=lambda item: (-item[0], item[1]))
    return [entry for _, _, entry in records]

def compute_diff(backup: dict, current: dict) -> dict:
    """Compute granular differences between backup and current state.

    Returns a dict keyed by section name. Each value contains:
      - "summary": short human-readable description
      - "details": list of change dicts with keys "field", "backup", "current", "change_type"
        change_type is one of: "added", "removed", "changed"
    For list sections (scores, events, announcements) each record is compared
    individually; for dict sections (cup, outing) top-level keys are compared.
    """
    diff: dict = {}
    all_keys = set(backup.keys()) | set(current.keys())

    for key in all_keys:
        if key in ("version", "export_date"):
            continue
        b = backup.get(key)
        c = current.get(key)
        if b == c:
            continue

        details: list[dict] = []

        if isinstance(b, list) and isinstance(c, list):
            # ── List comparison: treat each element as a record ──────────────
            # Convert to JSON strings so we can do membership checks on dicts
            b_strs = [json.dumps(item, ensure_ascii=False, sort_keys=True) for item in b]
            c_strs = [json.dumps(item, ensure_ascii=False, sort_keys=True) for item in c]
            b_set = set(b_strs)
            c_set = set(c_strs)

            removed = b_set - c_set
            added = c_set - b_set

            for s in removed:
                item = json.loads(s)
                label = _record_label(key, item)
                details.append({"field": label, "backup": item, "current": "(removed)", "change_type": "removed"})
            for s in added:
                item = json.loads(s)
                label = _record_label(key, item)
                details.append({"field": label, "backup": "(added)", "current": item, "change_type": "added"})

            n_removed = len(removed)
            n_added = len(added)
            parts = []
            if n_removed:
                parts.append(f"{n_removed} removed")
            if n_added:
                parts.append(f"{n_added} added")
            summary = ", ".join(parts) if parts else "reordered"

        elif isinstance(b, dict) and isinstance(c, dict):
            # ── Dict comparison: key-by-key ───────────────────────────────────
            all_sub = set(b.keys()) | set(c.keys())
            for sub_key in sorted(all_sub):
                bv = b.get(sub_key)
                cv = c.get(sub_key)
                if bv == cv:
                    continue
                change_type = "added" if bv is None else "removed" if cv is None else "changed"
                details.append({"field": sub_key, "backup": bv, "current": cv, "change_type": change_type})
            n = len(details)
            summary = f"{n} field(s) changed"

        else:
            # ── Scalar / type mismatch ────────────────────────────────────────
            details.append({"field": key, "backup": b, "current": c, "change_type": "changed"})
            summary = "value changed"

        diff[key] = {"summary": summary, "details": details}

    return diff


def _record_label(section: str, record: dict) -> str:
    """Return a short human-readable label for a list record."""
    if section == "scores":
        return f"{record.get('Player', '?')} – {record.get('Game', '?')}"
    if section == "events":
        return record.get("title") or record.get("name") or record.get("id") or str(record)[:60]
    if section == "announcements":
        return record.get("title") or record.get("message", "")[:60] or str(record)[:60]
    return str(record)[:60]

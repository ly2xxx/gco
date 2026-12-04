"""Source invariants: both pages draw the hole-by-hole check through scorecard_check."""
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
LEAGUE = (REPO_ROOT / "pages" / "3_🏆_League.py").read_text(encoding="utf-8")
LAB = (REPO_ROOT / "pages" / "7_🧪_Scorecard_Lab.py").read_text(encoding="utf-8")


def test_both_pages_call_the_shared_renderer():
    assert "render_scorecard_check(" in LEAGUE and "render_scorecard_check(" in LAB
    assert "scorecard_verification_table(" not in LEAGUE
    for legacy in ("st.subheader(", "st.table(", "**Model:**"):
        assert legacy not in LAB


def test_lab_has_no_writers_or_session_state():
    for writer in ("save_scores", "github_upload_image", "st.session_state"):
        assert writer not in LAB


def test_league_scorecard_imports_are_pandas_and_streamlit_free():
    # Module level only: _configured_value imports streamlit lazily, to read secrets.
    top_level = [line for line in (REPO_ROOT / "league_scorecard.py").read_text(encoding="utf-8").splitlines()
                 if line.startswith(("import ", "from "))]
    for module in ("import pandas", "from pandas", "import streamlit", "from streamlit"):
        assert not any(line.startswith(module) for line in top_level)


def test_lab_admin_gate_text_is_present():
    assert "Unauthorized: You need admin privileges to access this page." in LAB

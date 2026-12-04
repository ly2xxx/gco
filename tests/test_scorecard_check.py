"""The shared hole-by-hole check (scorecard_check.render_scorecard_check), drawn on a fake streamlit."""
from types import SimpleNamespace

from pandas.io.formats.style import Styler

from scorecard_check import (
    SCORECARD_CHECK_DISAGREE_STYLE,
    SCORECARD_CHECK_INCOMPLETE,
    render_scorecard_check,
)

PARS = {h: (3 if h in (6, 12, 17) else 5 if h in (7, 15) else 4) for h in range(1, 19)}
FIVES = {h: 5 for h in range(1, 19)}  # 45 + 45 = 90
FRONT = [str(h) for h in range(1, 10)] + ["Out"]
BACK = [str(h) for h in range(10, 19)] + ["In", "Total"]


class FakeSt:
    def __init__(self):
        self.captions, self.warnings, self.dataframes = [], [], []
        self.column_config = SimpleNamespace(Column=lambda width: ("Column", width))

    def caption(self, text):
        self.captions.append(text)

    def warning(self, text):
        self.warnings.append(text)

    def dataframe(self, data, column_config=None):
        self.dataframes.append((data, column_config))


def _draw(scores, gross=None, pars=None):
    st = FakeSt()
    render_scorecard_check(st, "王", {"Par": PARS} if pars is None else pars, scores, gross or {})
    return st


def _frames(st):
    return [getattr(data, "data", data) for data, _ in st.dataframes]


def test_render_scorecard_check_draws_caption_front_and_back_text_tables():
    st = _draw({"Score": FIVES})
    assert st.captions == ["逐洞核对 Hole-by-hole check · 王"]
    front, back = _frames(st)
    assert (list(front.columns), list(back.columns)) == (FRONT, BACK)
    assert list(front.index) == list(back.index) == ["Par", "Score"]
    assert list(front.loc["Par"]) == [str(PARS[h]) for h in range(1, 10)] + [str(sum(PARS[h] for h in range(1, 10)))]
    assert list(back.loc["Score"]) == ["5"] * 9 + ["45", "90"]
    assert all(isinstance(cell, str) for cell in front.values.ravel())
    for _, config in st.dataframes:
        assert set(config.values()) == {("Column", 42)}


def test_render_scorecard_check_uses_dash_and_no_partial_totals():
    st = _draw({"Score": {h: 6 for h in range(1, 19) if h != 9}})
    front, back = _frames(st)
    assert list(front.loc["Score"]) == ["6"] * 8 + ["-", "-"]
    assert list(back.loc["Score"]) == ["6"] * 9 + ["54", "-"]
    assert st.captions.count(SCORECARD_CHECK_INCOMPLETE) == 1


def test_render_scorecard_check_single_score_row_never_shades():
    st = _draw({"Score": FIVES})
    assert not any(isinstance(data, Styler) for data, _ in st.dataframes)


def test_render_scorecard_check_shades_only_differing_score_cells_with_two_score_rows():
    st = _draw({"json": {**FIVES, 1: 4}, "schema": FIVES})
    # The shaded cells, as the selectors of the Styler's CSS rule.
    front_html, back_html = (data.to_html().split("</style>")[0] for data, _ in st.dataframes)
    assert "row1_col0" in front_html and "row2_col0" in front_html  # hole 1 differs in both score rows
    assert "row0_col0" not in front_html and "_col1" not in front_html  # par row, and hole 2 agrees
    assert "row1_col10" in back_html and "row1_col9" not in back_html  # Total differs, In agrees
    assert SCORECARD_CHECK_DISAGREE_STYLE.split(": ")[1] in front_html


def test_render_scorecard_check_warns_without_prefix_for_one_score_row():
    warnings = _draw({"Score": FIVES}, {"Score": 93}).warnings
    assert len(warnings) == 1 and "add up to 90" in warnings[0] and "93" in warnings[0]
    assert warnings[0].startswith("⚠️")
    assert _draw({"Score": FIVES}, {"Score": None}).warnings == []
    assert _draw({"Score": FIVES}, {"Score": 90}).warnings == []


def test_render_scorecard_check_prefixes_warnings_with_two_score_rows():
    warnings = _draw({"A": FIVES, "B": FIVES}, {"A": 91, "B": 92}).warnings
    assert [w[:3] for w in warnings] == ["A: ", "B: "]
    assert all("The hole scores add up to 90" in w for w in warnings)


def test_render_scorecard_check_incomplete_caption_once_and_no_incomplete_warning():
    st = _draw({"A": {1: 4}, "B": {1: 4}}, {"A": 70, "B": 71})
    assert st.captions.count(SCORECARD_CHECK_INCOMPLETE) == 1
    assert st.warnings == []


def test_render_scorecard_check_empty_rows_still_render():
    st = _draw({"Score": {}}, pars={"Par": {}})
    for frame in _frames(st):
        assert list(frame.index) == ["Par", "Score"] and set(frame.values.ravel()) == {"-"}
    assert st.captions.count(SCORECARD_CHECK_INCOMPLETE) == 1

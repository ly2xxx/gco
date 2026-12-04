"""The hole-by-hole scorecard check, drawn the same way on the League page and in the Scorecard Lab.

Takes the streamlit module as a parameter (like ``theme.hero``), so ``league_scorecard`` stays
free of pandas and streamlit.
"""
from collections.abc import Mapping

import pandas as pd

import league_scorecard

SCORECARD_CHECK_LABEL = "逐洞核对 Hole-by-hole check"
SCORECARD_CHECK_COLUMN_WIDTH = 42  # pixels per hole column in the check tables
SCORECARD_CHECK_INCOMPLETE = (
    "“-” 为未能读出的洞，合计仅在全部读出时显示。 "
    "“-” marks a hole that could not be read; totals show only when every hole was read."
)
SCORECARD_CHECK_DISAGREE_STYLE = "background-color: rgba(220, 80, 60, 0.35)"

_FRONT = list(league_scorecard.VERIFICATION_TABLE_COLUMNS[:9]) + ["Out"]
_BACK = list(league_scorecard.VERIFICATION_TABLE_COLUMNS[9:18]) + ["In", "Total"]


def render_scorecard_check(
    st_module,
    label: str,
    pars: dict[str, Mapping[int, int]],
    scores: dict[str, Mapping[int, int]],
    gross: dict[str, object],
) -> None:
    """Caption, then front nine with Out and back nine with In and Total, like the card.

    Rows are ``pars`` then ``scores`` (row name -> holes); "-" is a hole that wasn't read.
    With two or more score rows, the score cells of a hole they disagree on are shaded and
    each mismatch warning names its row. ``gross`` is the gross read off the card per score row.
    """
    rows = {**pars, **scores}
    totals = {name: league_scorecard.scorecard_verification_row(holes)[-1] for name, holes in scores.items()}
    frame = pd.DataFrame(
        [["-" if cell is None else str(cell) for cell in league_scorecard.scorecard_verification_row(holes)]
         for holes in rows.values()],
        index=list(rows), columns=list(league_scorecard.VERIFICATION_TABLE_COLUMNS),
    )
    compared = list(scores) if len(scores) >= 2 else []

    def shade(column: pd.Series) -> list[str]:
        differs = column[compared].nunique() > 1
        return [SCORECARD_CHECK_DISAGREE_STYLE if differs and row in compared else "" for row in column.index]

    st_module.caption(f"{SCORECARD_CHECK_LABEL} · {label}")
    narrow = {name: st_module.column_config.Column(width=SCORECARD_CHECK_COLUMN_WIDTH)
              for name in league_scorecard.VERIFICATION_TABLE_COLUMNS}
    for half in (_FRONT, _BACK):
        table = frame[half]
        st_module.dataframe(table.style.apply(shade) if compared else table, column_config=narrow)

    if None in totals.values():
        st_module.caption(SCORECARD_CHECK_INCOMPLETE)
    for name, total in totals.items():
        read = gross.get(name)
        if total is None or read is None or total == read:
            continue
        st_module.warning(
            (f"{name}: " if compared else "")
            + f"⚠️ 逐洞合计 {total} 与读到的总杆 {read} 不一致，请对照图片核对。 "
            f"The hole scores add up to {total}, but the gross read off the card is "
            f"{read}. Check against the image."
        )

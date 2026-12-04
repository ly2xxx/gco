"""
GCO 2026 – Scorecard Lab
Run the league scorecard reader on one card and check what the model read against the image.
Admin only and read-only: nothing is saved, uploaded or kept between reruns.
"""
import pathlib

import streamlit as st

import league_scorecard
from auth import is_admin_user
from scorecard_check import render_scorecard_check
from theme import inject_theme, hero

st.set_page_config(page_title="Scorecard Lab", page_icon="🧪", layout="wide")
inject_theme(st)

if not is_admin_user():
    st.error("Unauthorized: You need admin privileges to access this page.")
    st.stop()

hero(st, "🧪 Scorecard Lab", "Run the scorecard reader and check it against the card", "GCO 2026 Admin")


def _render_trace(trace: league_scorecard.ScorecardReadTrace) -> None:
    """How the request went, what validation dropped, the raw reply, then each player's check like the League page."""
    fmt, result = trace.response_format, trace.result
    st.caption(f"**{fmt}** · {trace.model} · {trace.image_bytes:,} bytes · {trace.elapsed_seconds:.1f} s")
    if result.unavailable_reason is not None:
        st.error(result.unavailable_reason)
    if result.players:
        for note in result.notes or ["No notes"]:
            st.caption(note)
    with st.expander(f"Raw reply ({fmt})"):
        st.code(trace.raw_body, language="json")
    for player in result.players:
        render_scorecard_check(
            st, player.label, {"Par": result.pars}, {"Score": player.hole_scores},
            {"Score": player.found_fields.get("gross")},
        )
        counts = league_scorecard.scorecard_score_type_counts(result.pars, player.hole_scores) or {}
        st.caption(" · ".join(f"{key} {value}" for key, value in {**player.found_fields, **counts}.items()))


def _scorecard_image_names() -> list[str]:
    folder = pathlib.Path(league_scorecard.SCORECARD_IMAGES_DIR)
    if not folder.is_dir():
        return []
    return sorted(path.name for path in folder.iterdir() if path.is_file())


source = st.radio("Source", ("Upload an image", "Pick from scorecard_images", "Paste reply JSON"))
model = st.text_input("Model", value=league_scorecard._scorecard_model())
timeout_seconds = st.number_input(
    "Timeout (seconds)", min_value=1.0, value=float(league_scorecard.DEFAULT_TIMEOUT_SECONDS), step=1.0
)
_FORMAT_OPTIONS = ("schema", "json")
selected_format = st.radio(
    "Response format",
    _FORMAT_OPTIONS,
    index=_FORMAT_OPTIONS.index(league_scorecard._scorecard_format()),
    key="lab_response_format",
)

image_bytes, mime_type, reply_text = b"", None, ""
if source == "Upload an image":
    uploaded = st.file_uploader("Scorecard image")
    if uploaded is not None:
        image_bytes, mime_type = uploaded.getvalue(), uploaded.type
elif source == "Pick from scorecard_images":
    names = _scorecard_image_names()
    if names:
        selected = st.selectbox("Scorecard file", names)
        image_bytes = (pathlib.Path(league_scorecard.SCORECARD_IMAGES_DIR) / selected).read_bytes()
else:
    reply_text = st.text_area("Reply JSON")


def _read(response_format: str) -> league_scorecard.ScorecardReadTrace:
    """One trace of the selected image; both buttons use the same bytes, model and timeout."""
    return league_scorecard.trace_scorecard_read(
        image_bytes, mime_type, model=model, timeout_seconds=float(timeout_seconds), response_format=response_format
    )


# A trace exists only in the run where a button is pressed.
read_clicked = st.button("Read scorecard")
compare_clicked = st.button("Compare both", key="lab_compare_both")
if source == "Paste reply JSON":  # a pasted reply is one trace, with no request
    traces = [league_scorecard.trace_scorecard_reply(reply_text)] if read_clicked or compare_clicked else []
else:
    traces = [_read(selected_format)] if read_clicked else [_read("json"), _read("schema")] if compare_clicked else []

# The card on the left as soon as it is chosen, the read beside it, like the League page.
if image_bytes:
    image_column, results = st.columns([1, 2])
    with image_column:
        try:
            st.image(image_bytes)
        except Exception as exc:  # a file Streamlit can't display must not stop the read
            st.warning(f"Cannot preview this file: {exc}")
else:
    results = st.container()
with results:
    for trace in traces:
        _render_trace(trace)

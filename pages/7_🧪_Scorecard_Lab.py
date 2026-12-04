"""
GCO 2026 – Scorecard Lab
Run the league scorecard reader on one card and inspect what the model returned.
Admin only and read-only: nothing is saved, uploaded or kept between reruns.
"""
import pathlib

import streamlit as st

import league_scorecard
from auth import is_admin_user
from theme import inject_theme, hero

st.set_page_config(page_title="Scorecard Lab", page_icon="🧪", layout="wide")
inject_theme(st)

if not is_admin_user():
    st.error("Unauthorized: You need admin privileges to access this page.")
    st.stop()

hero(st, "🧪 Scorecard Lab", "Run the scorecard reader and inspect its reply", "GCO 2026 Admin")


def _render_trace(trace: league_scorecard.ScorecardReadTrace) -> None:
    st.markdown(f"**Model:** {trace.model}")
    st.markdown(f"**Response format:** {trace.response_format}")
    st.markdown(f"**Image size:** {trace.image_bytes} bytes")
    st.markdown(f"**Elapsed:** {trace.elapsed_seconds:.3f} seconds")
    if trace.result.unavailable_reason is not None:
        st.markdown(f"**Failure reason:** {trace.result.unavailable_reason}")
    st.code(trace.raw_body, language="json")

    pars = trace.result.pars
    for player in trace.result.players:
        st.subheader(player.label)
        st.table([{"Field": key, "Value": value} for key, value in player.found_fields.items()])
        st.table(league_scorecard.scorecard_verification_table(pars, player.hole_scores))
        counts = league_scorecard.scorecard_score_type_counts(pars, player.hole_scores)
        if counts is not None:
            st.table([{"Score type": key, "Count": value} for key, value in counts.items()])
    # What validation dropped from the reply, under the player tables.
    if trace.result.players:
        for note in trace.result.notes or ["No notes"]:
            st.caption(note)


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
if source == "Paste reply JSON":
    if read_clicked or compare_clicked:  # a pasted reply is one trace, with no request
        _render_trace(league_scorecard.trace_scorecard_reply(reply_text))
elif read_clicked:
    _render_trace(_read(selected_format))
elif compare_clicked:
    left, right = st.columns(2)
    with left:
        _render_trace(_read("json"))
    with right:
        _render_trace(_read("schema"))

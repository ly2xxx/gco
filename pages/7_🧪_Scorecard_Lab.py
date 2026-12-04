"""
GCO 2026 – Scorecard Lab
Run the league scorecard reader on one card and check what the model read against the image.
Admin only and read-only: nothing is saved, uploaded or kept between reruns.
"""
import mimetypes
import pathlib
import re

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


def _render_reads(traces: list[league_scorecard.ScorecardReadTrace]) -> None:
    """One read, or the same card read once per format, checked like the League page.

    First how each request went (summary, failure, notes, raw reply); then one check per player,
    with a score row per read ("Score" for a single read, the format name when comparing).
    """
    for trace in traces:
        fmt, result = trace.response_format, trace.result
        st.caption(f"**{fmt}** · {trace.model} · {trace.image_bytes:,} bytes · {trace.elapsed_seconds:.1f} s")
        if result.unavailable_reason is not None:
            st.error(result.unavailable_reason)
        if result.players:
            for note in result.notes or ["No notes"]:
                st.caption(note)
        with st.expander(f"Raw reply ({fmt})"):
            st.code(trace.raw_body, language="json")

    compare = len(traces) > 1
    pars = [trace.result.pars for trace in traces]
    if compare and pars[0] != pars[1]:
        par_rows = {f"Par ({trace.response_format})": trace.result.pars for trace in traces}
    else:
        par_rows = {"Par": pars[0]} if traces else {}
    player_count = max((len(trace.result.players) for trace in traces), default=0)
    for index in range(player_count):
        # A player one read missed still gets its row, all "-".
        entries = [(trace, trace.result.players[index] if index < len(trace.result.players) else None)
                   for trace in traces]
        labels = list(dict.fromkeys(entry.label for _, entry in entries if entry is not None))
        rows = {(trace.response_format if compare else "Score"): entry for trace, entry in entries}
        render_scorecard_check(
            st, " / ".join(labels), par_rows,
            {row: entry.hole_scores if entry else {} for row, entry in rows.items()},
            {row: entry.found_fields.get("gross") if entry else None for row, entry in rows.items()},
        )
        for trace, entry in entries:
            if entry is None:
                continue
            counts = league_scorecard.scorecard_score_type_counts(trace.result.pars, entry.hole_scores) or {}
            fields = " · ".join(f"{key} {value}" for key, value in {**entry.found_fields, **counts}.items())
            st.caption(f"**{trace.response_format}** · {fields}" if compare else fields)


_TIMESTAMP_RE = re.compile(r"(?<!\d)(\d{14})(?!\d)")  # the save time that ends a saved card's name


def _scorecard_image_names() -> list[str]:
    """Saved scorecard images, newest first by the last 14-digit timestamp in the name; undated last."""
    folder = pathlib.Path(league_scorecard.SCORECARD_IMAGES_DIR)
    if not folder.is_dir():
        return []
    names = [path.name for path in folder.iterdir()
             if path.is_file() and path.suffix.lower() in league_scorecard.SCORECARD_IMAGE_SUFFIXES]

    def newest_first(name: str) -> tuple[int, str]:
        stamps = _TIMESTAMP_RE.findall(name)
        return (-int(stamps[-1]) if stamps else 1, name)

    return sorted(names, key=newest_first)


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

image_bytes, mime_type, reply_text, picked = b"", None, "", None
if source == "Upload an image":
    uploaded = st.file_uploader("Scorecard image")
    if uploaded is not None:
        image_bytes, mime_type = uploaded.getvalue(), uploaded.type
elif source == "Pick from scorecard_images":
    names = _scorecard_image_names()
    if names:
        picked = st.selectbox("Scorecard file (newest first)", names)
        image_bytes = (pathlib.Path(league_scorecard.SCORECARD_IMAGES_DIR) / picked).read_bytes()
else:
    reply_text = st.text_area("Reply JSON")


def _read(response_format: str) -> league_scorecard.ScorecardReadTrace:
    """One trace of the selected image; both buttons use the same bytes, model and timeout."""
    return league_scorecard.trace_scorecard_read(
        image_bytes, mime_type, model=model, timeout_seconds=float(timeout_seconds), response_format=response_format
    )


# A trace exists only in the run where a button is pressed.
read_clicked = st.button("Read scorecard")
compare_clicked = st.button(
    "Compare both", key="lab_compare_both",
    help="Reads the card in both formats and shades the holes they disagree on.",
)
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
        if picked:  # a saved card can be downloaded; an upload is already on the admin's device
            st.download_button("⬇️ Download", image_bytes, file_name=picked, mime=mimetypes.guess_type(picked)[0])
else:
    results = st.container()
with results:
    _render_reads(traces)

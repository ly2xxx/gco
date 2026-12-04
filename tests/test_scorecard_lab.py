"""Scorecard Lab (piece 1): the trace API and the admin-only Lab page. No real network."""
import base64
import json
import pathlib
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

import league_scorecard
import theme

JPEG = b"\xff\xd8\xff" + b"\x00" * 32  # sniffs as a JPEG, but st.image can't show it
PNG = (  # a real 1x1 PNG, as in tests/test_league_verification_table_wiring.py
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\r\xefF\xb8\x00\x00\x00\x00IEND\xaeB`\x82"
)
PLAYERS_BODY = json.dumps({"response": json.dumps({"players": [{"label": "Neo", "fields": {"net": 2}}]})})
NO_PLAYERS_BODY = json.dumps({"response": json.dumps({"players": []})})


@pytest.mark.parametrize("body", [PLAYERS_BODY, "not json", NO_PLAYERS_BODY])
def test_players_result_from_body_matches_read(monkeypatch, body):
    monkeypatch.setattr(league_scorecard, "_post_ollama_generate", lambda payload, timeout_seconds: body)
    result = league_scorecard.read_league_scorecard_players(JPEG, "image/jpeg")
    assert league_scorecard._players_result_from_body(body) == result


@pytest.fixture
def ollama_stub(monkeypatch):
    calls = {"payloads": [], "timeouts": [], "body": PLAYERS_BODY}

    def _fake(payload, timeout_seconds):
        calls["payloads"].append(payload)
        calls["timeouts"].append(timeout_seconds)
        if isinstance(calls["body"], BaseException):
            raise calls["body"]
        return str(calls["body"])

    monkeypatch.setattr(league_scorecard, "_post_ollama_generate", _fake)
    return calls


def test_trace_read_success_records_payload_and_trace(monkeypatch, ollama_stub):
    monkeypatch.setattr(league_scorecard, "_scorecard_model", lambda: "configured:model")
    trace = league_scorecard.trace_scorecard_read(JPEG, "image/jpeg", timeout_seconds=7.5, response_format="json")
    assert (trace.model, trace.response_format, trace.image_bytes) == ("configured:model", "json", len(JPEG))
    assert trace.elapsed_seconds >= 0.0
    assert trace.raw_body == PLAYERS_BODY
    assert trace.result.unavailable_reason is None
    assert ollama_stub["payloads"] == [{
        "model": "configured:model",
        "prompt": league_scorecard.SCORECARD_PLAYERS_PROMPT,
        "images": [base64.b64encode(JPEG).decode("ascii")],
        "stream": False,
        "format": "json",
        "options": {"temperature": 0},
    }]
    assert ollama_stub["timeouts"] == [7.5]


def test_trace_read_uses_custom_model(ollama_stub):
    trace = league_scorecard.trace_scorecard_read(JPEG, "image/jpeg", model="custom:cloud", response_format="json")
    assert trace.model == ollama_stub["payloads"][0]["model"] == "custom:cloud"


def test_trace_read_sniffs_png(ollama_stub):
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
    league_scorecard.trace_scorecard_read(png, None, response_format="json")
    assert ollama_stub["payloads"][0]["images"] == [base64.b64encode(png).decode("ascii")]


def test_trace_read_empty_and_unsupported_make_no_request(ollama_stub):
    empty = league_scorecard.trace_scorecard_read(b"", "image/jpeg", response_format="json")
    assert (empty.result.players, empty.result.unavailable_reason) == ([], "empty image")
    assert (empty.raw_body, empty.image_bytes) == ("", 0)
    text = league_scorecard.trace_scorecard_read(b"not an image", "text/plain", response_format="json")
    assert (text.result.unavailable_reason, text.raw_body) == ("unsupported file type", "")
    assert ollama_stub["payloads"] == []


@pytest.mark.parametrize("error, reason", [
    (league_scorecard.ScorecardRequestError("timeout"), "timeout"),
    (league_scorecard.ScorecardRequestError("http 500"), "http 500"),
    (RuntimeError("boom"), "service error"),
])
def test_trace_read_reports_request_errors(ollama_stub, error, reason):
    ollama_stub["body"] = error
    trace = league_scorecard.trace_scorecard_read(JPEG, "image/jpeg", response_format="json")
    assert (trace.result.players, trace.result.unavailable_reason, trace.raw_body) == ([], reason, "")


@pytest.mark.parametrize("body, reason", [
    ("not json", "unparseable response"),
    (NO_PLAYERS_BODY, "no readable players"),
])
def test_trace_read_keeps_raw_body_for_parse_failures(ollama_stub, body, reason):
    ollama_stub["body"] = body
    trace = league_scorecard.trace_scorecard_read(JPEG, "image/jpeg", response_format="json")
    assert (trace.result.unavailable_reason, trace.raw_body) == (reason, body)


def _no_network(monkeypatch):
    def _fail(payload, timeout_seconds):
        raise AssertionError("no request expected")

    monkeypatch.setattr(league_scorecard, "_post_ollama_generate", _fail)


def test_trace_reply_accepts_ollama_body_and_wraps_players_json(monkeypatch):
    _no_network(monkeypatch)
    whole = league_scorecard.trace_scorecard_reply(PLAYERS_BODY)
    assert (whole.model, whole.elapsed_seconds, whole.response_format, whole.image_bytes) == ("pasted", 0.0, "json", 0)
    assert whole.raw_body == PLAYERS_BODY
    assert whole.result == league_scorecard._players_result_from_body(PLAYERS_BODY)

    text = json.dumps({"players": [{"label": "Neo", "fields": {"net": 2}}]})
    own = league_scorecard.trace_scorecard_reply(text)
    wrapped = league_scorecard._players_result_from_body('{"response": ' + json.dumps(text) + '}')
    assert own.result.players == wrapped.players
    assert (own.raw_body, own.model, own.elapsed_seconds) == (text, "pasted", 0.0)


def test_trace_reply_empty_is_unparseable(monkeypatch):
    _no_network(monkeypatch)
    trace = league_scorecard.trace_scorecard_reply("")
    assert (trace.result.players, trace.result.unavailable_reason, trace.raw_body) == ([], "unparseable response", "")


# ---------------------------------------------------------------- the Lab page

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
LAB_PAGE = REPO_ROOT / "pages" / "7_🧪_Scorecard_Lab.py"
LAB_RULE = '[data-testid="stSidebarNav"] li:has(a[href*="Scorecard_Lab"]) { display: none; }'
LAB_LINK = 'st.page_link("pages/7_🧪_Scorecard_Lab.py", label="Scorecard Lab", icon="🧪")'
SOURCES = ["Upload an image", "Pick from scorecard_images", "Paste reply JSON"]


def _lab(admin=True):
    at = AppTest.from_file(str(LAB_PAGE), default_timeout=30)
    if admin:
        at.secrets["ADMIN_TOKEN"] = "secret"
        at.query_params["admin"] = "secret"
    return at.run()


def _captions(at):
    return [caption.value for caption in at.caption]


def _images(at):
    return list(at.get("imgs")) + list(at.get("image"))


def _paste(at, text):
    at.radio[0].set_value("Paste reply JSON").run()
    at.text_area[0].input(text)
    return at.button[0].click().run()


def _pick(at):
    at.radio[0].set_value("Pick from scorecard_images").run()
    return at.button[0].click().run()


@pytest.fixture
def stub_tables(monkeypatch):
    monkeypatch.setattr(league_scorecard, "scorecard_score_type_counts", lambda pars, holes: {"Birdies": 1})


@pytest.fixture
def one_image(monkeypatch, tmp_path):
    (tmp_path / "one.jpg").write_bytes(JPEG)
    monkeypatch.setattr(league_scorecard, "SCORECARD_IMAGES_DIR", str(tmp_path))


def test_non_admin_lab_shows_only_the_api_data_error():
    at = _lab(admin=False)
    assert [e.value for e in at.error] == ["Unauthorized: You need admin privileges to access this page."]
    for widgets in (at.radio, at.text_input, at.number_input, at.selectbox, at.button, at.code, at.table):
        assert len(widgets) == 0
    assert len(at.get("file_uploader")) == 0


def test_admin_lab_defaults_and_source_choices(monkeypatch):
    monkeypatch.setattr(league_scorecard, "_scorecard_model", lambda: "configured:model")
    at = _lab()
    assert list(at.radio[0].options) == SOURCES
    assert (at.text_input[0].label, at.text_input[0].value) == ("Model", "configured:model")
    assert (at.number_input[0].label, at.number_input[0].value) == ("Timeout (seconds)", 120.0)
    assert at.button[0].label == "Read scorecard"
    assert len(at.expander) == 0


def test_picker_lists_files_sorted(monkeypatch, tmp_path):
    names = ["new_20260101000000.png", "upper_20250701000000.PNG", "same_a_20250601000000.jpg",
             "same_b_20250601000000.jpg", "old_20250101000000.png", "no_stamp.webp"]
    for name in reversed(names):
        (tmp_path / name).write_bytes(PNG)
    (tmp_path / "notes_20270101000000.txt").write_text("not an image")
    monkeypatch.setattr(league_scorecard, "SCORECARD_IMAGES_DIR", str(tmp_path))
    at = _lab()
    at.radio[0].set_value("Pick from scorecard_images").run()
    assert at.selectbox[0].label == "Scorecard file (newest first)"
    assert list(at.selectbox[0].options) == names


def test_picker_missing_directory_renders_without_picker(monkeypatch, tmp_path):
    monkeypatch.setattr(league_scorecard, "SCORECARD_IMAGES_DIR", str(tmp_path / "missing"))
    at = _pick(_lab())
    assert not at.exception
    assert len(at.selectbox) == 0
    assert [error.value for error in at.error] == ["empty image"]


def test_admin_paste_run_renders_players_without_network(monkeypatch, stub_tables):
    _no_network(monkeypatch)
    text = json.dumps({"players": [{"label": "Neo", "fields": {"net": 2}}]})
    at = _paste(_lab(), text)
    captions = _captions(at)
    assert captions[:3] == ["**json** · pasted · 0 bytes · 0.0 s", "No notes", "逐洞核对 Hole-by-hole check · Neo"]
    assert captions[-1] == "net 2 · Birdies 1"
    assert len(at.error) == 0
    assert at.expander[0].label == "Raw reply (json)" and at.code[0].value == text
    assert [list(frame.value.index) for frame in at.dataframe] == [["Par", "Score"], ["Par", "Score"]]


def test_admin_paste_run_handles_none_score_counts(monkeypatch, stub_tables):
    _no_network(monkeypatch)
    monkeypatch.setattr(league_scorecard, "scorecard_score_type_counts", lambda pars, holes: None)
    at = _paste(_lab(), json.dumps({"players": [{"label": "Neo", "fields": {"net": 2}}]}))
    assert not at.exception
    assert _captions(at)[-1] == "net 2"


def test_admin_picker_file_read_uses_file_bytes(ollama_stub, one_image):
    at = _pick(_lab())
    assert ollama_stub["payloads"][0]["images"] == [base64.b64encode(JPEG).decode("ascii")]
    assert f" · {len(JPEG)} bytes · " in _captions(at)[0]


def test_admin_page_shows_failure_reason(ollama_stub, one_image):
    ollama_stub["body"] = league_scorecard.ScorecardRequestError("timeout")
    at = _pick(_lab())
    assert [error.value for error in at.error] == ["timeout"]
    assert _captions(at)[0].startswith("**")
    assert at.code[0].value == ""


def test_admin_page_before_button_renders_no_trace():
    at = _lab()
    assert len(at.code) == len(at.expander) == len(at.dataframe) == len(at.caption) == 0


def test_lab_source_has_no_writers_or_session_state():
    source = LAB_PAGE.read_text(encoding="utf-8")
    for forbidden in ("save_scores", "github_upload_image", "st.session_state", "open("):
        assert forbidden not in source


def test_league_page_source_has_no_lab_references():
    source = (REPO_ROOT / "pages" / "3_🏆_League.py").read_text(encoding="utf-8")
    assert "Scorecard_Lab" not in source and "trace_scorecard_read" not in source


def test_theme_css_hides_lab_sidebar_link():
    written = []
    theme.inject_theme(SimpleNamespace(markdown=lambda html, **kwargs: written.append(html)))
    assert written[0].index(LAB_RULE) < written[0].rindex("</style>")


def test_api_data_page_links_to_lab_after_the_gate():
    source = (REPO_ROOT / "pages" / "6_💾_API_Data.py").read_text(encoding="utf-8")
    assert source.index("if not is_admin_user():") < source.index(LAB_LINK)


ALICE = {"player": "Alice", "name": "Alice", "label": "Alice", "player_name": "Alice"}


def test_admin_paste_run_shows_one_caption_per_note(monkeypatch, stub_tables):
    _no_network(monkeypatch)
    reply = {"pars": {"1": 4}, "players": [
        {**ALICE, "fields": {"definitely_unknown_field": "x"}, "hole_scores": {"bad-hole": 4}},
    ]}
    captions = _captions(_paste(_lab(), json.dumps(reply)))
    assert captions[1:3] == [
        "players[0].fields.definitely_unknown_field: 'x' dropped",
        "players[0].hole_scores.bad-hole: 4 dropped",
    ]
    assert "No notes" not in captions


def test_admin_paste_run_shows_no_notes_caption_when_no_notes(monkeypatch, stub_tables):
    _no_network(monkeypatch)
    reply = {"pars": {"1": 4}, "players": [{**ALICE, "fields": {}, "hole_scores": {"1": 4}}]}
    captions = _captions(_paste(_lab(), json.dumps(reply)))
    assert captions[1] == "No notes"
    assert captions.count("No notes") == 1


@pytest.fixture
def real_png(monkeypatch, tmp_path):
    (tmp_path / "card.png").write_bytes(PNG)
    monkeypatch.setattr(league_scorecard, "SCORECARD_IMAGES_DIR", str(tmp_path))


def test_admin_picked_real_png_shows_preview_before_button(real_png):
    at = _lab()
    at.radio[0].set_value("Pick from scorecard_images").run()
    assert len(_images(at)) == 1
    assert len(at.caption) == len(at.warning) == 0
    assert not at.exception


def test_admin_preview_warns_for_non_image_bytes(ollama_stub, one_image):
    at = _pick(_lab())
    assert at.warning[0].value.startswith("Cannot preview this file:")
    assert ollama_stub["payloads"] and _captions(at), "the read still runs"
    assert not at.exception


def test_admin_no_bytes_has_no_preview_or_warning():
    at = _lab()
    assert len(_images(at)) == len(at.warning) == 0


def test_lab_no_note_caption_without_players(monkeypatch):
    _no_network(monkeypatch)
    at = _paste(_lab(), json.dumps({"players": []}))
    assert _captions(at) == ["**json** · pasted · 0 bytes · 0.0 s"]
    assert [error.value for error in at.error] == ["no readable players"]


def test_lab_trace_layout_has_no_legacy_markdown_or_tables():
    source = LAB_PAGE.read_text(encoding="utf-8")
    for legacy in ("st.subheader(", "st.table(", "**Model:**"):
        assert legacy not in source
    assert 'st.expander(f"Raw reply ({fmt})")' in source and "render_scorecard_check(" in source


def _render_reads_source():
    source = LAB_PAGE.read_text(encoding="utf-8")
    start = source.index("def _render_reads(")
    return source[start:source.index("\ndef ", start + 1)]


def test_admin_paste_run_renders_one_score_row_without_shading(monkeypatch):
    _no_network(monkeypatch)
    at = _paste(_lab(), json.dumps({"players": [{"label": "Neo", "hole_scores": {"1": 4}}]}))
    assert [list(frame.value.index) for frame in at.dataframe] == [["Par", "Score"]] * 2
    assert not any(getattr(frame.proto.arrow_data, "styler", None) and frame.proto.arrow_data.styler.styles
                   for frame in at.dataframe)


def test_compare_both_prefixes_fields_captions(ollama_stub, one_image):
    at = _lab()
    at.radio[0].set_value("Pick from scorecard_images").run()
    at.button[1].click().run()
    assert [c for c in _captions(at) if c.endswith("net 2")] == ["**json** · net 2", "**schema** · net 2"]


def test_render_reads_renders_headers_before_player_tables():
    block = _render_reads_source()
    assert block.index("for trace in traces:") < block.index("for index in range(player_count):")


def test_render_reads_loops_to_max_player_count_and_joins_labels():
    block = _render_reads_source()
    loop = block[block.index("for index in range(player_count):"):]
    assert "player_count = max(" in block and '" / ".join(labels)' in loop and "render_scorecard_check(" in loop


def test_lab_compare_both_help_mentions_both_formats_and_shading():
    source = LAB_PAGE.read_text(encoding="utf-8")
    button = source[source.index('"Compare both"'):source.index(")", source.index("help="))]
    assert "both formats" in button and "shades" in button and "disagree" in button


def test_admin_picked_png_has_one_download_button(monkeypatch, tmp_path):
    (tmp_path / "card_20260101000000.jpg").write_bytes(PNG)
    monkeypatch.setattr(league_scorecard, "SCORECARD_IMAGES_DIR", str(tmp_path))
    at = _lab()
    at.radio[0].set_value("Pick from scorecard_images").run()
    downloads = at.get("download_button")
    assert len(downloads) == 1 and downloads[0].proto.label == "⬇️ Download"
    assert downloads[0].proto.url.endswith(".jpg"), "served as image/jpeg, guessed from the name"
    # AppTest doesn't expose the download's file name; the page passes the picked name.
    assert "file_name=picked, mime=mimetypes.guess_type(picked)[0]" in LAB_PAGE.read_text(encoding="utf-8")
    assert len(_images(at)) == 1 and not at.exception


def test_admin_uploaded_png_has_no_download_button():
    at = _lab()
    uploader = at.get("file_uploader")[0]
    if not hasattr(uploader, "set_value"):
        pytest.skip("this Streamlit's AppTest can't drive st.file_uploader")
    uploader.set_value(("card.png", PNG, "image/png")).run()
    assert len(_images(at)) == 1
    assert len(at.get("download_button")) == 0

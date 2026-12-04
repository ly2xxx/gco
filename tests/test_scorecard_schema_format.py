"""Scorecard Lab piece 3: the players request can send a JSON schema as Ollama's format. No real network."""
import json
import pathlib

import pytest

import league_scorecard
from league_scorecard import (
    LEAGUE_SCORECARD_FIELD_KEYS,
    ScorecardPlayersReply,
    _scorecard_format,
    build_scorecard_players_payload,
    read_league_scorecard_players,
    scorecard_players_schema,
    trace_scorecard_read,
    trace_scorecard_reply,
)
from scorecard_check import SCORECARD_CHECK_DISAGREE_STYLE
from test_scorecard_lab import LAB_PAGE, _lab, _paste  # the Lab page helpers

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


def test_schema_top_level_and_holes():
    schema = scorecard_players_schema()
    assert schema["required"] == ["players"]
    assert set(schema["properties"]) == {"pars", "players"}
    pars = schema["properties"]["pars"]
    assert pars["type"] == "object"
    assert list(pars["properties"]) == [str(i) for i in range(1, 19)]
    assert all(value == {"type": "integer"} for value in pars["properties"].values())


def test_schema_player_items():
    players = scorecard_players_schema()["properties"]["players"]
    item = players["items"]
    assert players["type"] == "array"
    assert item["required"] == ["label"]
    assert item["properties"]["label"] == {"type": "string"}
    fields = item["properties"]["fields"]["properties"]
    assert len(LEAGUE_SCORECARD_FIELD_KEYS) == 10
    assert set(fields) == set(LEAGUE_SCORECARD_FIELD_KEYS)
    for key, value in fields.items():
        assert value == {"type": "string" if key in ("date", "venue") else "integer"}
    assert item["properties"]["hole_scores"] == scorecard_players_schema()["properties"]["pars"]


def test_replies_valid_under_the_schema_validate_as_scorecard_players_reply():
    full_fields = {key: "2026-01-01" if key == "date" else "GCO" if key == "venue" else 72
                   for key in LEAGUE_SCORECARD_FIELD_KEYS}
    for reply in (
        {"players": [{"label": "Alice"}]},
        {"pars": {"1": 4, "18": 5}, "players": [{"label": "Alice", "fields": full_fields, "hole_scores": {"1": 5}}]},
    ):
        assert ScorecardPlayersReply.model_validate(reply).players[0].label == "Alice"


def test_payload_format_per_response_format():
    default = build_scorecard_players_payload(PNG, model="m")
    as_json = build_scorecard_players_payload(PNG, model="m", response_format="json")
    as_schema = build_scorecard_players_payload(PNG, model="m", response_format="schema")
    assert default["format"] == as_json["format"] == "json"
    assert as_schema["format"] == scorecard_players_schema()
    for key in ("model", "prompt", "images", "stream", "options"):
        assert default[key] == as_json[key] == as_schema[key]
    assert (as_json["model"], as_json["stream"], as_json["options"]) == ("m", False, {"temperature": 0})
    assert isinstance(as_json["images"], list) and len(as_json["images"]) == 1


# ---------------------------------------------------------------- the format setting

ALICE_BODY = json.dumps({"response": json.dumps({"players": [{"label": "Alice"}]})})


@pytest.fixture
def ollama_calls(monkeypatch):
    calls: list[dict] = []

    def _fake(payload, timeout_seconds):
        calls.append(payload)
        return ALICE_BODY

    monkeypatch.setattr(league_scorecard, "_post_ollama_generate", _fake)
    return calls


@pytest.fixture
def no_setting(monkeypatch):
    monkeypatch.delenv("OLLAMA_SCORECARD_FORMAT", raising=False)
    return monkeypatch


def test_scorecard_format_defaults_to_schema(no_setting):
    assert _scorecard_format() == "schema"


@pytest.mark.parametrize("value", ["json", "JSON", "Json", "jSoN"])
def test_scorecard_format_accepts_json_in_any_case(no_setting, value):
    no_setting.setenv("OLLAMA_SCORECARD_FORMAT", value)
    assert _scorecard_format() == "json"


@pytest.mark.parametrize("value", ["", "yaml", "jsons", "schema "])
def test_scorecard_format_maps_other_values_to_schema(no_setting, value):
    no_setting.setenv("OLLAMA_SCORECARD_FORMAT", value)
    assert _scorecard_format() == "schema"


def test_read_uses_the_resolved_setting(ollama_calls, no_setting):
    read_league_scorecard_players(PNG, "image/png")
    assert ollama_calls[-1]["format"] == scorecard_players_schema()
    no_setting.setenv("OLLAMA_SCORECARD_FORMAT", "json")
    read_league_scorecard_players(PNG, "image/png")
    assert ollama_calls[-1]["format"] == "json"
    assert ollama_calls[0]["prompt"]
    assert ollama_calls[0]["images"] == ollama_calls[1]["images"]


def test_trace_records_the_requested_format(ollama_calls, no_setting):
    for requested, sent, recorded in (
        ("json", "json", "json"),
        ("schema", scorecard_players_schema(), "schema"),
        (None, scorecard_players_schema(), "schema"),
    ):
        trace = trace_scorecard_read(PNG, "image/png", response_format=requested)
        assert (ollama_calls[-1]["format"], trace.response_format) == (sent, recorded)


def test_trace_reply_still_records_json(monkeypatch):
    monkeypatch.setenv("OLLAMA_SCORECARD_FORMAT", "schema")
    trace = trace_scorecard_reply('{"players": [{"label": "Alice"}]}')
    assert (trace.response_format, trace.model) == ("json", "pasted")


@pytest.mark.parametrize("response_format", ["json", "schema"])
def test_empty_image_and_unsupported_mime_make_no_request_for_each_format(ollama_calls, response_format):
    for image, mime, reason in ((b"", "image/png", "empty image"), (b"not an image", "text/plain", "unsupported file type")):
        assert read_league_scorecard_players(image, mime, timeout_seconds=1.0).unavailable_reason == reason
        trace = trace_scorecard_read(image, mime, timeout_seconds=1.0, response_format=response_format)
        assert (trace.result.unavailable_reason, trace.raw_body) == (reason, "")
    assert ollama_calls == []


def test_trace_scorecard_read_has_pep8_blank_lines():
    source = (pathlib.Path(__file__).resolve().parents[1] / "league_scorecard.py").read_text(encoding="utf-8")
    prefix = source[: source.index("\ndef trace_scorecard_read(") + 1]
    assert prefix.endswith("\n\n\n") and not prefix.endswith("\n\n\n\n")
    assert "\n\n\n\n" not in source


# ---------------------------------------------------------------- the Lab page

@pytest.fixture
def one_image(monkeypatch, tmp_path):
    (tmp_path / "one.png").write_bytes(PNG)
    monkeypatch.setattr(league_scorecard, "SCORECARD_IMAGES_DIR", str(tmp_path))


@pytest.fixture
def format_calls(monkeypatch):
    """Answer each request with a player named after its format, so two renders differ."""
    calls: list[dict] = []

    def _fake(payload, timeout_seconds):
        calls.append(payload)
        label = "json-player" if payload["format"] == "json" else "schema-player"
        return json.dumps({"response": json.dumps({"players": [{"label": label}]})})

    monkeypatch.setattr(league_scorecard, "_post_ollama_generate", _fake)
    return calls


def _radio(at, label):
    return next(radio for radio in at.radio if radio.label == label)


def _button(at, label):
    return next(button for button in at.button if button.label == label)


def test_format_radio_defaults_to_the_setting(no_setting):
    radio = _radio(_lab(), "Response format")
    assert (list(radio.options), radio.value) == (["schema", "json"], "schema")
    no_setting.setenv("OLLAMA_SCORECARD_FORMAT", "json")
    assert _radio(_lab(), "Response format").value == "json"


@pytest.mark.parametrize("chosen", ["json", "schema"])
def test_read_sends_the_selected_format(format_calls, one_image, chosen):
    at = _lab()
    _radio(at, "Source").set_value("Pick from scorecard_images")
    _radio(at, "Response format").set_value(chosen)
    _button(at, "Read scorecard").click().run()
    assert len(format_calls) == 1
    assert format_calls[0]["format"] == ("json" if chosen == "json" else scorecard_players_schema())


def test_compare_both_runs_two_traces_on_one_image(format_calls, one_image):
    at = _lab()
    _radio(at, "Source").set_value("Pick from scorecard_images")
    _button(at, "Compare both").click().run()
    assert len(format_calls) == 2
    assert {call["format"] == "json" for call in format_calls} == {True, False}
    assert format_calls[0]["images"] == format_calls[1]["images"]
    assert format_calls[0]["prompt"] == format_calls[1]["prompt"]
    checks = [caption.value for caption in at.caption if "Hole-by-hole check" in caption.value]
    assert checks == ["逐洞核对 Hole-by-hole check · json-player / schema-player"]
    assert [list(frame.value.index) for frame in at.dataframe] == [["Par", "json", "schema"]] * 2


def test_compare_both_is_inert_for_paste_source(format_calls):
    at = _paste(_lab(), '{"players": [{"label": "Alice"}]}')
    _button(at, "Compare both").click().run()
    assert format_calls == []
    assert "逐洞核对 Hole-by-hole check · Alice" in [caption.value for caption in at.caption]


def test_lab_page_renders_traces_through_one_function():
    source = LAB_PAGE.read_text(encoding="utf-8")
    assert source.count("render_scorecard_check(") == 1
    assert source.count("def _render_reads(") == 1 and "_render_trace" not in source
    assert "    _render_reads(traces)" in source  # one render site: the buttons only choose the traces
    for legacy in ("st.subheader(", "st.table(", "**Model:**"):
        assert legacy not in source
    assert 'st.button(\n    "Compare both", key="lab_compare_both"' in source


# ---------------------------------------------------------------- Compare both: one table per player

def _holes(*values):
    return {str(hole): value for hole, value in zip(range(1, 19), values)}


def _replies(monkeypatch, json_reply, schema_reply):
    """Answer the json request with one reply and the schema request with the other."""
    def _fake(payload, timeout_seconds):
        reply = json_reply if payload["format"] == "json" else schema_reply
        return json.dumps({"response": json.dumps(reply)})

    monkeypatch.setattr(league_scorecard, "_post_ollama_generate", _fake)


def _card(pars, scores):
    return {"pars": _holes(*pars), "players": [{"label": "Alice", "hole_scores": _holes(*scores)}]}


def _compare(one_image):
    at = _lab()
    _radio(at, "Source").set_value("Pick from scorecard_images")
    return _button(at, "Compare both").click().run()


def _styles(at):
    """Each check table's shaded cells, as the Styler CSS ("" for a plain table)."""
    return [getattr(getattr(frame.proto.arrow_data, "styler", None), "styles", "") for frame in at.dataframe]


def test_compare_both_equal_reads_have_one_par_row_and_no_shading(monkeypatch, one_image):
    card = _card([4] * 18, [5] * 18)
    _replies(monkeypatch, card, card)
    at = _compare(one_image)
    assert [list(frame.value.index) for frame in at.dataframe] == [["Par", "json", "schema"]] * 2
    assert not any(SCORECARD_CHECK_DISAGREE_STYLE.split(": ")[1] in css for css in _styles(at))


def test_compare_both_shades_exactly_disagreeing_score_cells(monkeypatch, one_image):
    _replies(monkeypatch, _card([4] * 18, [5] * 18), _card([4] * 18, [4] + [5] * 17))
    front, back = _styles(_compare(one_image))
    for cell in ("row1_col0", "row2_col0", "row1_col9", "row2_col9"):  # hole 1 and Out
        assert cell in front
    assert "row1_col10" in back and "row2_col10" in back  # Total
    assert "row0_col" not in front + back and "_col1," not in front and "_col9" not in back


def test_compare_both_different_pars_render_two_par_rows(monkeypatch, one_image):
    _replies(monkeypatch, _card([4] * 18, [5] * 18), _card([5] * 18, [5] * 18))
    front, back = (frame.value for frame in _compare(one_image).dataframe)
    assert list(front.index) == list(back.index) == ["Par (json)", "Par (schema)", "json", "schema"]
    assert set(front.loc["Par (json)"][:9]) == {"4"} and set(front.loc["Par (schema)"][:9]) == {"5"}


def test_compare_both_player_missing_from_one_read_gets_a_dash_row(monkeypatch, one_image):
    two = {"players": [{"label": "Alice", "hole_scores": _holes(*[5] * 18)}, {"label": "Bob"}]}
    _replies(monkeypatch, two, {"players": [{"label": "Alice", "hole_scores": _holes(*[5] * 18)}]})
    at = _compare(one_image)
    bob = at.dataframe[2].value
    assert set(bob.loc["schema"]) == {"-"}
    assert "逐洞核对 Hole-by-hole check · Bob" in [caption.value for caption in at.caption]


def test_read_scorecard_renders_one_score_row_without_shading(format_calls, one_image):
    at = _lab()
    _radio(at, "Source").set_value("Pick from scorecard_images")
    _button(at, "Read scorecard").click().run()
    assert [list(frame.value.index) for frame in at.dataframe] == [["Par", "Score"]] * 2
    assert _styles(at) == ["", ""]

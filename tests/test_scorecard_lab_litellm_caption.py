"""The Lab caption marks LiteLLM reads; direct captions, and the no-key read, are exactly as before."""
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

import league_scorecard
import llm_route
from league_scorecard import ScorecardReadTrace, scorecard_trace_caption

LAB_PAGE = Path(__file__).resolve().parents[1] / "pages" / "7_🧪_Scorecard_Lab.py"
ARGS = dict(model="glm-5.3-flash:cloud", response_format="json", image_bytes=1234, elapsed_seconds=1.2,
            raw_body="{}", result=None)


def test_direct_trace_caption_is_unchanged():
    assert scorecard_trace_caption(ScorecardReadTrace(**ARGS)) == "**json** · glm-5.3-flash:cloud · 1,234 bytes · 1.2 s"


def test_litellm_trace_caption_has_suffix():
    caption = scorecard_trace_caption(ScorecardReadTrace(**ARGS, route="litellm"))
    assert caption == "**json** · glm-5.3-flash:cloud · 1,234 bytes · 1.2 s · via LiteLLM"


def test_scorecard_lab_page_uses_caption_helper():
    source = LAB_PAGE.read_text(encoding="utf-8")
    assert "league_scorecard.scorecard_trace_caption(trace)" in source
    assert "{trace.image_bytes:,} bytes" not in source


@pytest.fixture
def hosted(monkeypatch):
    """Community Cloud: no LITELLM_* settings, an Ollama key, and any DNS lookup is an error."""
    for name in ("LITELLM_API_KEY", "LITELLM_BASE_URL", "KUBERNETES_SERVICE_HOST"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OLLAMA_API_KEY", "ollama-key")
    monkeypatch.setattr(llm_route, "_secrets", lambda: {})
    monkeypatch.setattr(llm_route.socket, "getaddrinfo", Mock(side_effect=AssertionError("no DNS lookup")))
    llm_route.reset_route_cache()
    yield
    llm_route.reset_route_cache()


def test_hosted_read_goes_straight_to_ollama(monkeypatch, hosted):
    calls = []

    class Reply:
        status = 200

        def read(self):
            return json.dumps({"response": json.dumps({"players": [{"label": "Neo"}]})}).encode()

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def urlopen(request, timeout):
        calls.append(request)
        return Reply()

    monkeypatch.setattr(league_scorecard.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(llm_route.urllib.request, "urlopen", urlopen)
    png = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
           b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\r\xefF\xb8\x00\x00\x00\x00IEND\xaeB`\x82")
    trace = league_scorecard.trace_scorecard_read(png, "image/png", response_format="json")
    assert [request.full_url for request in calls] == [league_scorecard.OLLAMA_GENERATE_URL]  # no health check
    assert calls[0].get_header("Authorization") == "Bearer ollama-key"
    assert trace.route == "direct" and [p.label for p in trace.result.players] == ["Neo"]
    assert "via LiteLLM" not in scorecard_trace_caption(trace)

<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/scorecard-lab.md#rules-for-every-piece,docs/scorecard-lab.md#facts-the-plan-must-not-guess,docs/scorecard-lab.md#done,docs/scorecard-lab.md#piece-3@0b1798a -->
# Intent: Scorecard Lab piece 3 — JSON schema format

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Admins use the Scorecard Lab to judge how well a scorecard image is read, but the players request always asks Ollama for generic JSON; the reply shape is only checked afterwards by the typed reply model, and anything dropped appears as cleanup notes. There is no way to ask for the stricter JSON schema or to compare schema and json on the same image, so admins cannot tell whether a schema-constrained request gives a cleaner read.

## Outcome
The players request can send a JSON schema as Ollama's `format`, selected by a setting and in the Lab, and admins can run schema and json on the same image side by side. The schema covers `pars` and `players` with the ten `LEAGUE_SCORECARD_FIELD_KEYS` fields, and every reply valid under it validates as `ScorecardPlayersReply`. This belongs in `league_scorecard.py`, surfaced in `pages/7_🧪_Scorecard_Lab.py`; the existing League read and single-player paths keep working, with schema as the configured default.

## Done when
- `scorecard_players_schema()` returns an object with `pars` (`"1"`..`"18"` integer), `players` (array of objects: required `label` string, `fields` object with the ten `LEAGUE_SCORECARD_FIELD_KEYS` keys — `date`, `venue` string and the rest integer — and `hole_scores` like `pars`), and `required: ["players"]`; every reply valid under it validates as `ScorecardPlayersReply`.
- `build_scorecard_players_payload(..., response_format=...)` sends `"format": "json"` for `"json"` and `scorecard_players_schema()` for `"schema"`.
- `_scorecard_format()` lowercases `OLLAMA_SCORECARD_FORMAT`, returns `"json"` or `"schema"`, and treats unset or any other value as `"schema"`; `read_league_scorecard_players` and `trace_scorecard_read` use it, `trace_scorecard_read` accepts `response_format: str | None = None` (None means the setting), and `trace_scorecard_reply` still records `"json"`.
- The Lab has a format radio (`schema`, `json`, default the setting) and a "Compare both" button that runs both traces on the same image and shows them side by side; the page's trace rendering is one local function used by both paths.
- The flake8 E302/E303 warnings around `trace_scorecard_read` are gone; `test_request_uses_the_players_prompt` expects the schema by default and has a `json` case, and `tests/test_scorecard_schema_format.py` covers setting values, payload per format, schema holes `"1"`..`"18"`, and Compare both issuing two requests under AppTest.
- The existing tests still pass.

## Not in scope
- The AI season summary, a `st.navigation` refactor, saving or uploading anything from the Lab, and retries or model fallbacks.
- Changes to `pages/3_🏆_League.py`, the single-player `read_league_scorecard` / `build_scorecard_payload`, or `ai_summary.py`.
- New rules in `THEME_CSS`, and changing `trace_scorecard_reply` away from `"json"`.

## Open questions
- Where the new Lab controls sit relative to the existing `Source`, `Model`, `Timeout`, and `Read scorecard` controls: assumed near them, with the format radio labelled `schema` and `json` and defaulting to the setting.
- What "Compare both" does when `Source` is `Paste reply JSON`: assumed it applies only to the image sources (`Upload an image`, `Pick from scorecard_images`), since both traces need the same image; the paste flow stays single-trace.
- The payload builder defaults to `"json"` while the setting defaults to `"schema"`: assumed the read and trace pass the resolved setting explicitly so installed behavior defaults to schema, while direct callers keeping the old default still get `"json"`.
- Whether "same image" introduces a new image input for Compare both: assumed it reuses exactly the image the single trace would use, with no extra upload or picker.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/scorecard-lab.md#rules-for-every-piece`
- `docs/scorecard-lab.md#facts-the-plan-must-not-guess`
- `docs/scorecard-lab.md#done`
- `docs/scorecard-lab.md#piece-3`


# How gco works

**Runs the GCO golf club's 2026 season on one website: news, dates, the league table, the cup and the team days.** It is for GCO golf club players and admins.

## The way through

Scorecard photo goes in: League page → Card reader → Scorecard approval → Season records.

```mermaid
flowchart LR
  in(["scorecard photo"]) --> p4
  p1["Home page"]
  p2["Cup"]
  p3["Outing days"]
  p4["League page"]
  p5["Season records"]
  p6["Card reader"]
  p7["Scorecard approval"]
  p8[/"Ollama Cloud"/]
  d1{"Is the league code right?"}
  p4 -.- d1
  d2{"Does the admin approve this card?"}
  p7 -.- d2
  p4 ==>|"the card photo"| p6
  p6 ==>|"the scores it read"| p7
  p7 ==>|"the approved score, as one row"| p5
  p5 -->|"the scores for the table"| p4
  p6 -->|"the photo and a question"| p8
  classDef outside stroke-dasharray: 5 4
  class p8 outside
```

## The parts

| Part | What it does | For developers | Where |
| :-- | :-- | :-- | :-- |
| **Home page** | Shows the latest club news and the next dates. | Entry point: latest announcements, next events and links; the full lists are in pages/1 Announcements and pages/2 Events. | [`streamlit_app.py`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/streamlit_app.py)<br>shown by [`streamlit_app.py:27`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/streamlit_app.py#L27) · [`streamlit_app.py:57`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/streamlit_app.py#L57) |
| **Cup** | Shows who plays whom in the knockout cup, and who won. | Knockout draw, bracket and play-by dates; admins enter the results. | [`pages/4_🥊_Cup.py`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/pages/4_%F0%9F%A5%8A_Cup.py)<br>shown by [`pages/4_🥊_Cup.py:16`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/pages/4_%F0%9F%A5%8A_Cup.py#L16) |
| **Outing days** | Keeps the points of the red team against the black team. | Red against Black: match results, points and the winning threshold; admins enter them. | [`pages/5_⛳_Outing.py`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/pages/5_%E2%9B%B3_Outing.py)<br>shown by [`pages/5_⛳_Outing.py:13`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/pages/5_%E2%9B%B3_Outing.py#L13) |
| **League page** | Players hand in their card here, and everybody sees the league table. | Standings, player details, an AI season summary, card submission, and the admins' score form and pending cards. | [`pages/3_🏆_League.py`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/pages/3_%F0%9F%8F%86_League.py)<br>shown by [`pages/3_🏆_League.py:639`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/pages/3_%F0%9F%8F%86_League.py#L639) · [`pages/3_🏆_League.py:210`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/pages/3_%F0%9F%8F%86_League.py#L210) |
| **Season records** | Keeps scores, dates and news, and sends a copy to GitHub for safety. | All saving and loading: files in data/ first, then a background push of the whole state to GitHub, if a token is set. | [`data.py`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/data.py)<br>shown by [`data.py:1481`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/data.py#L1481) · [`data.py:1730`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/data.py#L1730) |
| **Card reader** | Turns the photo of a card into a score for every hole. | Sends the photo to the AI model and checks its reply: players, hole scores, pars and totals. | [`league_scorecard.py`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/league_scorecard.py)<br>shown by [`league_scorecard.py:951`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/league_scorecard.py#L951) |
| **Scorecard approval** | Checks the numbers, then waits until an admin has looked. | LangGraph workflow, paused in Postgres; off unless a database URL and a league code are set. A failed save leaves the card pending. | [`scorecard_workflow.py`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/scorecard_workflow.py)<br>shown by [`scorecard_workflow.py:1`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/scorecard_workflow.py#L1) · [`scorecard_workflow.py:3`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/scorecard_workflow.py#L3) |
| **Ollama Cloud** | An AI service that looks at the photo and writes down the numbers. | The vision model behind the card reader; a LiteLLM gateway can stand in for it. | outside this repository<br>shown by [`league_scorecard.py:520`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/league_scorecard.py#L520) · [`llm_route.py:1`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/llm_route.py#L1) |

## Who decides

- **Is the league code right?** The code decides. Yes: The player can hand in a card No: No card can be handed in ([`pages/3_🏆_League.py:643`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/pages/3_%F0%9F%8F%86_League.py#L643) · [`pages/3_🏆_League.py:647`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/pages/3_%F0%9F%8F%86_League.py#L647))
- **Does the admin approve this card?** A person decides. Yes: The score is saved No: The player sees the reason ([`scorecard_workflow.py:421`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/scorecard_workflow.py#L421) · [`pages/3_🏆_League.py:550`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/pages/3_%F0%9F%8F%86_League.py#L550))

## Your first day

1. Run it: `uv run streamlit run streamlit_app.py` ([`README.md:30`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/README.md#L30))
2. Test it: `uv run python -m pytest -q && uv run behave` ([`docs/data-safety.md:25`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/docs/data-safety.md#L25) · [`README.md:127`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/README.md#L127))
3. Read first: [`docs/scorecard-approval.md`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/docs/scorecard-approval.md), [`scorecard_workflow.py`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/scorecard_workflow.py), [`data.py`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/data.py)
4. Where a change goes: A new player or another league game: the lists PLAYERS and LEAGUE\_TOURNAMENTS in data.py. ([`data.py:288`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/data.py#L288) · [`data.py:298`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/data.py#L298))
5. A rule to keep: Only data.py saves: pages call its functions and never write the files themselves. ([`docs/data-safety.md:12`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/docs/data-safety.md#L12) · [`docs/data-safety.md:13`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/docs/data-safety.md#L13))

## Words to know

| Word | Meaning |
| :-- | :-- |
| **scorecard** | The card on which a golfer writes the score of each hole. |
| **league** | The season-long competition of single players, with one table. |
| **cup** | A knockout: who loses a match is out. |
| **outing** | A day on which the red team plays the black team. |
| **net** | A round's score after the player's handicap is taken off. |
| **admin** | A club member with a secret link, who may enter and approve results. |
| **LangGraph** | A library for step-by-step workflows that can pause and go on later. |

Made from commit [`dd14b2a`](https://github.com/ly2xxx/gco/commit/dd14b2a46c7848c807cf77744a0cfed3ad7b564b). Every statement has a quote from the code behind it, in `map.json`.

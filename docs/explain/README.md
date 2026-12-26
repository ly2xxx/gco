# How gco works

**Tracks GCO 2026 golf scoring, announcements, and match management in a multi-page Streamlit dashboard.** (?) It is for GCO golf club players and admins.

## The way through

Scorecard photo goes in: League → Scorecard approval.

```mermaid
flowchart LR
  in(["scorecard photo"]) --> p4
  p1["Home dashboard"]
  p2["Announcements"]
  p3["Events"]
  p4["League"]
  p5["Cup"]
  p6["Outing match"]
  p7["Scorecard approval"]
  p8["Data store"]
  d1{"Approve or reject this scorecard?"}
  p7 -.- d1
  p4 ==>|"pending scorecard photo"| p7
```

## The parts

| Part | What it does | For developers | Where |
| :-- | :-- | :-- | :-- |
| **Home dashboard** (?) | Shows latest club news, coming games, and links to each area. | Entrypoint page; loads announcements and events and links to dashboard pages. | [`streamlit_app.py`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/streamlit_app.py)<br>shown by [`streamlit_app.py:21`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/streamlit_app.py#L21) |
| **Announcements** (?) | Lists club notices and lets an admin post new ones. | Announcements page; pinned records, rulebook download, admin publish form, and save call. | [`pages/1_📢_Announcements.py`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/pages/1_%F0%9F%93%A2_Announcements.py)<br>shown by [`pages/1_📢_Announcements.py:32`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/pages/1_%F0%9F%93%A2_Announcements.py#L32) |
| **Events** (?) | Shows the golf calendar and coming games. | Events page linked from home; shows the club calendar and upcoming games. | [`pages/2_📅_Events.py`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/pages/2_%F0%9F%93%85_Events.py)<br>shown by [`streamlit_app.py:66`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/streamlit_app.py#L66) |
| **League** (?) | Shows player standings and takes score entries. | League page: standings, player stats, admin score form, scorecard tools, and AI summary imports. | [`pages/3_🏆_League.py`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/pages/3_%F0%9F%8F%86_League.py)<br>shown by [`pages/3_🏆_League.py:2`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/pages/3_%F0%9F%8F%86_League.py#L2) |
| **Cup** (?) | Shows the knockout draw and match results. | Individual Cup page; draw, bracket, rounds, and play-by dates. | [`pages/4_🥊_Cup.py`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/pages/4_%F0%9F%A5%8A_Cup.py)<br>shown by [`pages/4_🥊_Cup.py:16`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/pages/4_%F0%9F%A5%8A_Cup.py#L16) |
| **Outing match** | Shows the red-versus-black team match. | Team Outing page for the red-versus-black team match. | [`pages/5_⛳_Outing.py`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/pages/5_%E2%9B%B3_Outing.py)<br>shown by [`streamlit_app.py:100`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/streamlit_app.py#L100) |
| **Scorecard approval** | Lets players send a scorecard photo for an admin to approve. | LangGraph workflow reads and checks a submitted card, then waits for an admin decision. | [`scorecard_workflow.py`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/scorecard_workflow.py)<br>shown by [`scorecard_workflow.py:1`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/scorecard_workflow.py#L1) |
| **Data store** (?) | Keeps the season data and backup copies. | Shared data definitions, load/save helpers, and timestamped backup files. | [`data.py`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/data.py)<br>shown by [`data.py:32`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/data.py#L32) |

## Who decides

- **Approve or reject this scorecard?** (?) A person decides. Yes: Card becomes approved No: Card becomes rejected ([`scorecard_workflow.py:1`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/scorecard_workflow.py#L1) · [`scorecard_workflow.py:33`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/scorecard_workflow.py#L33))

## Your first day

1. Run it: `uv run streamlit run streamlit_app.py` ([`README.md:30`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/README.md#L30))
2. Test it: `uv run pytest test_streamlit_app.py -v` ([`README.md:115`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/README.md#L115))
3. Read first: [`README.md`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/README.md), [`streamlit_app.py`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/streamlit_app.py), [`pages/3_🏆_League.py`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/pages/3_%F0%9F%8F%86_League.py)
4. Where a change goes: Add a new page link on the home dashboard in streamlit\_app.py. ([`streamlit_app.py:83`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/streamlit_app.py#L83))
5. A rule to keep: Lint and test the code with uv before merging. (?) ([`.github/workflows/ci.yml:35`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/.github/workflows/ci.yml#L35) · [`.github/workflows/ci.yml:39`](https://github.com/ly2xxx/gco/blob/dd14b2a46c7848c807cf77744a0cfed3ad7b564b/.github/workflows/ci.yml#L39))

## Words to know

| Word | Meaning |
| :-- | :-- |
| **scorecard** | The paper or photo card where a player writes each hole's score. |
| **league** | The season-long individual competition with standings. |
| **cup** | A knockout tournament where winners move to the next round. |
| **outing** | A team match between the red and black teams. |
| **Stableford** | A points scoring system where better hole scores earn more points. |
| **handicap** | A number that adjusts scores to make players more equal. |
| **LangGraph** | A workflow tool that pauses for an admin decision. |
| **checkpoint** | Saved paused state of a workflow. |

(?) marks what the quoted code only partly shows.

Made from commit [`dd14b2a`](https://github.com/ly2xxx/gco/commit/dd14b2a46c7848c807cf77744a0cfed3ad7b564b). Every statement has a quote from the code behind it, in `map.json`.

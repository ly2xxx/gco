# GCO Golf Club 2026

This repository tracks the scoring, announcements, and match management for the 2026 GCO Golf Season with a modern, multi-page Streamlit dashboard.

[![A cartoon scorecard photo with a face stands in front of a house named gco](docs/explain/film.jpg)](docs/explain/gco-for-everyone.mp4)

**New here?** [Watch how gco works](docs/explain/gco-for-everyone.mp4) (1:19, with sound), or [read the guide](docs/explain/README.md), with a diagram and first-day steps for developers.

## 🎬 The 2026 season in two minutes

[![Little White Ball, a golf ball in a green cap, beside the league's winners' podium](docs/season-2026/season-review.jpg)](docs/season-2026/gco-2026-season-review.mp4)

[Watch the season review](docs/season-2026/gco-2026-season-review.mp4) (1:50, in Chinese with English subtitles): the league, the cup, the team days and one very rare eagle, told by a golf ball.

## 🚀 Quick Start

### Prerequisites

- Python 3.11.5 or higher
- [uv](https://github.com/astral-sh/uv) (Recommended package manager)

### Installation & Setup (Recommended with uv)

1. **Clone the repository:**

```bash
git clone https://github.com/ly2xxx/gco.git
cd gco
```

2. **Run the application directly (uv handles everything):**

```bash
uv run streamlit run streamlit_app.py
```

3. **Access the dashboard:**
   - Open your browser and navigate to `http://localhost:8501`
   - The dashboard provides links to 📢 Announcements, 📅 Events, 🏆 League, 🥊 Cup, and ⛳ Outing Day.

### Alternative Installation (pip and a virtual environment)

```bash
# Create virtual environment
python -m venv gco_env

# Activate virtual environment
# On Windows:
gco_env\Scripts\activate
# On macOS/Linux:
source gco_env/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run the application
streamlit run streamlit_app.py
```

## Run in a container

Build the image from the repository root:

```bash
docker build -t gco:latest .
```

Run it with your local `.streamlit/secrets.toml` mounted read-only at `/app/.streamlit/secrets.toml`. The file must contain `ADMIN_TOKEN`; optional AI settings are `OLLAMA_API_KEY` and `OLLAMA_MODEL`:

```bash
docker run --rm -p 8501:8501 \
  -v "$PWD/.streamlit/secrets.toml:/app/.streamlit/secrets.toml:ro" \
  gco:latest
```

Open <http://localhost:8501>. Without `GITHUB_TOKEN` (and `GITHUB_REPO`), nothing is saved to GitHub; the container's data stays local to the container.

## 📱 Pages

| Page | What it shows |
| :-- | :-- |
| 🏠 Home | The latest announcements, the next events, and links to the other pages |
| 📢 Announcements | Club news, and the season rulebook to download |
| 📅 Events | The season calendar, filtered by type |
| 🏆 League | The Order of Merit, each round's results, a player deep-dive with charts and an AI season summary, and [scorecard submissions](#scorecard-submissions) |
| 🥊 Cup | The knockout draw and bracket |
| ⛳ Outing Day | Red against Black: line-ups, matches and points |
| 💾 API Data (admins) | Export and import all data as JSON, GitHub sync, and restore from a backup |
| 🧪 Scorecard Lab (admins) | Try the AI scorecard reader on one card; nothing is saved |

**Admins** open any page with `?admin=YOUR_TOKEN` in the address, where the token is `ADMIN_TOKEN` from the
[settings](#settings). They can then post news, edit events, and record league, cup and outing results on the
pages themselves.

## 🧪 Testing

```bash
# The whole suite: unit tests, then the behave scenarios
uv run python -m pytest -q
uv run behave

# One file of either kind
uv run python -m pytest tests/test_scorecard_workflow.py -v
uv run behave features/03_backup_management.feature
```

The unit tests are in `tests/` and `test_streamlit_app.py`, and the [behave](https://behave.readthedocs.io/)
scenarios in `features/`. The Postgres tests are skipped unless `GCO_TEST_DB_URL` is set.

## 🏌️ League Information

### Season 2026

- **League (2026个人联赛)**: 6 games between April 1 and September 30, 2026. The lowest total net score leads;
  eagles, then birdies, break a tie.
- **Cup (个人杯赛)**: knockout match play.
- **Outing Days (对抗赛)**: 4 team matches, Red against Black.

### Players (13)

刘北南 | Jacky | 赵鲲 | 杨子初 | Neo | 徐峥 | 张纬 | 曹振波 | 李扬 | 王文龙 | 曾诚 | Justin | 杨明

The players, the teams and the league's games are set at the top of `data.py`.

### Statistics Tracked

- **Scoring**: net, gross and Stableford for each round
- **Holes**: eagles, birdies, pars, bogeys, and double bogeys or worse

## 🛠️ Technical Details

### Application Architecture

```
gco/
├── streamlit_app.py          # Home page and entry point
├── pages/                    # The other pages
│   ├── 1_📢_Announcements.py
│   ├── 2_📅_Events.py
│   ├── 3_🏆_League.py
│   ├── 4_🥊_Cup.py
│   ├── 5_⛳_Outing.py
│   ├── 6_💾_API_Data.py       # Admins only
│   └── 7_🧪_Scorecard_Lab.py  # Admins only
├── data.py                   # All loading and saving
├── auth.py                   # Admin access
├── league_scorecard.py       # Reads a scorecard photo with AI
├── scorecard_workflow.py     # Scorecard submission and approval
├── ai_summary.py             # AI season summary
├── llm_route.py              # Ollama Cloud, or a LiteLLM gateway
├── theme.py                  # Look and shared page elements
├── data/                     # Live data, created on first run (not in git)
├── backup/                   # Dated copies of the data
├── scorecard_images/         # Saved scorecard photos
├── docs/                     # Guides and design documents
├── tests/, features/         # Unit tests and behave scenarios
├── pyproject.toml            # Dependencies for uv
└── requirements.txt          # Dependencies for pip and the container
```

### Dependencies

- **Streamlit**: the web app
- **Pandas** and **Plotly**: tables and charts
- **LangGraph** and **psycopg**: the scorecard approval workflow, kept in Postgres
- **Pytest** and **behave**: tests

### Data Source

Scores, events, announcements, the cup and the outing days are entered in the app and kept as files in `data/`.
With `GITHUB_TOKEN` and `GITHUB_REPO` set, every save is also pushed to `gco_state.json` in that repository,
with a dated copy in `backup/`. At startup, missing files are filled from GitHub, then from the newest backup;
anything still missing shows built-in default data. See [docs/data-safety.md](docs/data-safety.md).

## Scorecard submissions

Players can hand in their own scorecard photo for an admin to approve. A LangGraph workflow reads the card
with the same scorecard reader as the admin form, checks the read, and waits (`interrupt()`) until an admin
decides. Its paused state and the submitted photos are kept in Postgres, so a submission survives app
restarts and redeploys.

**Turn it on** with two settings, in Streamlit secrets or the environment. The feature is off unless
**both** are non-empty, and then nothing new appears and no database is contacted:

| Setting | Value |
| :-- | :-- |
| `GCO_CHECKPOINT_DB_URL` | A Postgres URL. On Streamlit Community Cloud use a free Supabase project's **session pooler** connection string (Project → Connect → Session pooler, `postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres`). The direct connection is IPv6-only, and the transaction pooler (port 6543) breaks the prepared statements LangGraph uses. On EKS, `gco dev` sets it to the instance's own database. |
| `LEAGUE_UPLOAD_CODE` | A code you share with the league; players type it once per session. |

The tables (`scorecard_submissions` and LangGraph's checkpoint tables) are created on first use.

**Players** open the League page, enter the league code under `📤 提交记分卡 Submit your scorecard`, choose
their name, tournament and game, attach the card photo and press Submit. The card is read while they wait.
`My submissions` shows each card's status, who decided it and the reason for a rejection.

**Admins** open the League page with their admin link. Above `Record / Edit Scores`, `🗂️ 待审核计分卡 Pending
scorecards (N)` lists the waiting cards: pick one to see the photo beside the hole-by-hole read of the player
picked on the card, and the warnings (unreadable card, hole total differing from the gross, a round that
already has a score). Correct the prefilled fields, then **Approve**, which writes the same score row as Save
and uploads the card under `scorecard_images/`, or **Reject** with a reason the player will see. If saving
fails, the card stays pending and approving again retries.

**If the database is paused or unreachable** (a free Supabase project pauses after about a week without
activity), the League page shows one info line with the reason. This only disables this feature: the admin
score form keeps working, and the app retries the database every five minutes. Restore the project in the
Supabase dashboard to bring it back.

## 🔧 Configuration

### Streamlit Configuration

The `.streamlit/config.toml` file contains:

- Custom theme colors (Golf green primary color)
- Server settings (headless, cross-site protection)
- Usage statistics turned off

### Settings

Put these in `.streamlit/secrets.toml`, or in the app's secrets on Streamlit Community Cloud. Never commit them.

| Setting | What it is for |
| :-- | :-- |
| `ADMIN_TOKEN`, or a list `ADMIN_TOKENS` | Admin access. Without one, nobody is an admin. |
| `[ADMIN_NAMES]` | A name for each token, shown beside the scores that admin saves (optional) |
| `GITHUB_TOKEN`, `GITHUB_REPO` | Saving to GitHub; the token needs write access to the repository's contents |
| `GITHUB_DATA_PATH` | The file to save to, `gco_state.json` by default |
| `OLLAMA_API_KEY`, `OLLAMA_MODEL` | The AI season summary needs both; the scorecard reader uses the key and has a default model |

Scorecard submissions have two settings of their own, described [above](#scorecard-submissions).

### Port and address (optional)

```bash
# Default port: 8501
export STREAMLIT_SERVER_PORT=8080

# Listen on every network address
export STREAMLIT_SERVER_ADDRESS=0.0.0.0
```

## 🚨 Troubleshooting

### Common Issues

1. **Port already in use:**

```bash
streamlit run streamlit_app.py --server.port 8502
```

2. **Missing dependencies:**

```bash
pip install --upgrade -r requirements.txt
```

3. **Changes are gone after a restart:** without `GITHUB_TOKEN` and `GITHUB_REPO`, data is kept only where the app
   runs. Admins see the state of the GitHub sync on the API Data page.
4. **Performance issues:**

   - Clear browser cache
   - Restart the Streamlit server
   - Check system resources

## 📈 Future Enhancements

- [ ] Real-time notifications for score updates
- [ ] Mobile-optimized responsive design
- [ ] Advanced analytics and predictions
- [ ] Export reports to PDF
- [ ] Integration with golf course APIs
- [ ] Player photo galleries
- [ ] Weather data correlation

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/new-feature`)
3. Commit your changes (`git commit -am 'Add new feature'`)
4. Push to the branch (`git push origin feature/new-feature`)
5. Create a Pull Request

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 📞 Support

For issues or questions:

- Create an issue in the GitHub repository
- Contact the development team
- Check the troubleshooting section above

Inspired by [Shaws Bar Golf Club Email](https://sh1.sendinblue.com/an3yjhki9xpfe.html?t=1774539231231)

---

**GCO Golf Club 2026** | Made with ❤️ using Streamlit & uv | Last updated: December 2026

# PTCG Replay Visualizer

A web app to **watch your Pokémon TCG self-play games** instead of reading raw logs.

Upload a game log produced by `hops_reinforce.py` (`logs_out/game_*.json.gz`,
or a `.zip` of many) and step through the battle:

- **Left** — the live board: both players' active + bench Pokémon, HP bars,
  attached energy, prizes, hand/deck/discard counts, and status conditions.
- **Right** — a turn-by-turn play-by-play of every event (draws, plays,
  attaches, evolutions, attacks, damage, KOs) and the decision the agent made.
- **Controls** — slider, Prev / Next, and ▶ Play autoplay with adjustable speed.

Cards show as `#id` by default. Upload a card-names CSV (a column with `id` and a
column with `name`, e.g. the competition's `EN_Card_Data.csv`) to see real names.

## Log format

Matches what `hops_reinforce.py` writes (`play_one_game`, `log=True`):

```
{
  "info":    {"TeamNames": [...]},
  "rewards": [r0, r1],
  "statuses":["DONE","DONE"],
  "steps":   [ [view0, view1], ... ]   # one view per step carries the observation
}
view.observation = {"current": {...board...}, "select": {...menu...}, "logs": [...]}
```

The same shape as the official Kaggle replay export, so leaderboard replays work too.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Deploy (free)

Push to GitHub → [share.streamlit.io](https://share.streamlit.io) → New app → pick
this repo + `app.py`.

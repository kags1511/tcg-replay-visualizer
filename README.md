# PTCG Replay Visualizer

Watch your Pokémon TCG self-play games on a board — instead of reading raw logs.

Upload a game log produced by `hops_reinforce.py` (best: the **full-detail**
`detail_logs/` → `out/detail_logs.zip`, or a single `.json` / `.json.gz`, or a
`.zip` of many) and play the battle out:

- **Center** — a pitch with both players' **active + bench** Pokémon as card
  tiles (real card names, HP bars, attached energy pips, damage counters, status
  badges), **prizes**, and deck / discard / hand counts.
- **Left** — a turn-by-turn **Log** (YOU vs OPPONENT, colour-coded by event).
- **Right** — a **card-detail** panel; click any card to inspect it (name, HP,
  energy, expansion + collection number).
- **Bottom** — playback: ▶ play / pause, speed (×1 – ×3), a scrubber, and a
  step box. First / Prev / Next buttons too.

Card names come from a bundled database (`cards.json`, ~1,250 cards, built from
the official Card ID list). The viewer recreates the card **design** originally —
it does not reproduce or hotlink copyrighted card art.

## Log format

Reads what `hops_reinforce.py` writes. The rich board (hands + revealed prizes)
needs the **full-detail** logs (`detail_logs/`); the lite plot logs render as a
board with counts but no hands.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Deploy (free)

Push to GitHub → [share.streamlit.io](https://share.streamlit.io) → New app →
pick this repo + `app.py`.

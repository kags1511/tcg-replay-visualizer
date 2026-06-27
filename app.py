"""
PTCG Replay Visualizer — Streamlit web app.

Upload a self-play game log produced by hops_reinforce.py
(`logs_out/game_*.json.gz`, or a .zip of many of them) and watch the battle
play out: the board on the left advances step by step while a turn-by-turn
play-by-play scrolls on the right.

Run locally:   streamlit run app.py
Deploy free:   push to GitHub -> share.streamlit.io -> pick repo + app.py
"""

import io
import os
import time
import zipfile

import streamlit as st
import streamlit.components.v1 as components

from replay import (
    load_replay, build_frames, game_summary, load_card_names,
)
from board import render_board

st.set_page_config(page_title="PTCG Replay Visualizer", page_icon="🎴", layout="wide")

# ── narration colour map (matches the tag returned by replay.fmt_log) ─────────
TAG_COLOR = {
    "turn":   "#f2c12e",
    "draw":   "#7aa0d0",
    "play":   "#5fbb6f",
    "energy": "#4aa3e0",
    "evolve": "#b160c4",
    "attack": "#e8623a",
    "damage": "#e8623a",
    "heal":   "#5fbb6f",
    "status": "#c89b3c",
    "coin":   "#c9c0b3",
    "move":   "#8a93ac",
    "result": "#d0b8e0",
    "dim":    "#6b7280",
}
TAG_FALLBACK = "#8a93ac"


# ── upload handling ───────────────────────────────────────────────────────────
@st.cache_data(show_spinner=False)
def _read_archive(file_bytes, name):
    """Return {display_name: raw_bytes} for every game log in the upload."""
    games = {}
    if name.lower().endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as z:
            for info in z.infolist():
                if info.is_dir():
                    continue
                fn = info.filename
                if fn.lower().endswith((".json", ".json.gz")) and "__MACOSX" not in fn:
                    games[os.path.basename(fn)] = z.read(info)
    else:
        games[name] = file_bytes
    # sort by trailing game number when present, else by name
    def _key(k):
        import re
        m = re.search(r"(\d+)", k)
        return (0, int(m.group(1))) if m else (1, k)
    return {k: games[k] for k in sorted(games, key=_key)}


@st.cache_data(show_spinner=False)
def _frames_for(raw_bytes, fname, names_key):
    data = load_replay(raw_bytes, fname)
    frames = build_frames(data, names=st.session_state.get("card_names", {}))
    summ = game_summary(data, frames)
    return frames, summ


# ── sidebar: uploads + options ────────────────────────────────────────────────
st.sidebar.title("🎴 Replay Visualizer")
st.sidebar.caption("Self-play game logs from `hops_reinforce.py`")

up = st.sidebar.file_uploader(
    "Game log (.json / .json.gz) or .zip of many",
    type=["json", "gz", "zip"],
)

names_up = st.sidebar.file_uploader(
    "Card names CSV (optional — e.g. EN_Card_Data.csv)",
    type=["csv"],
    help="A CSV with a card-id column and a name column. Without it, cards show as #id.",
)
if names_up is not None:
    st.session_state["card_names"] = load_card_names(names_up.getvalue(), names_up.name)
    st.sidebar.success(f"Loaded {len(st.session_state['card_names'])} card names")
elif "card_names" not in st.session_state:
    st.session_state["card_names"] = {}

if up is None:
    st.title("PTCG Replay Visualizer")
    st.markdown(
        """
        Upload a self-play game log in the **left sidebar** to begin.

        - **Left panel** — the live board (both players' active + bench, HP bars,
          energy, prizes, hand/deck/discard counts, status conditions).
        - **Right panel** — a turn-by-turn play-by-play of everything that happened.
        - Use the **slider / Prev / Next / ▶ Play** controls to move through the game.

        Accepts the format written by `hops_reinforce.py`
        (`logs_out/game_*.json.gz`) — single file or a `.zip` of many games.
        Optionally upload a card-names CSV to show real card names instead of `#id`.
        """
    )
    st.stop()

games = _read_archive(up.getvalue(), up.name)
if not games:
    st.error("No .json or .json.gz game logs found in that upload.")
    st.stop()

# pick a game if the upload had several
game_names = list(games.keys())
if len(game_names) > 1:
    chosen = st.sidebar.selectbox("Game", game_names, index=0)
else:
    chosen = game_names[0]

names_key = len(st.session_state["card_names"])
frames, summ = _frames_for(games[chosen], chosen, names_key)
if not frames:
    st.error("Could not parse any decision frames from this log.")
    st.stop()

# ── per-game playback state ───────────────────────────────────────────────────
state_key = f"idx::{chosen}"
if state_key not in st.session_state:
    st.session_state[state_key] = 0
n = len(frames)
st.session_state[state_key] = max(0, min(st.session_state[state_key], n - 1))

# ── header ────────────────────────────────────────────────────────────────────
win = summ["winner"]
win_color = {"P0": "#4aa3e0", "P1": "#e8623a", "Draw": "#b160c4"}.get(win, "#e8ecf5")
hc1, hc2, hc3, hc4 = st.columns([2, 1, 1, 1])
hc1.markdown(f"### {chosen}")
hc2.metric("Winner", win)
hc3.metric("Turns", summ["turns"])
hc4.metric("Decisions", summ["decisions"])

# ── playback controls ─────────────────────────────────────────────────────────
c_prev, c_next, c_play, c_speed, c_slider = st.columns([1, 1, 1, 1.4, 6])

if c_prev.button("⏮ Prev", use_container_width=True):
    st.session_state[state_key] = max(0, st.session_state[state_key] - 1)
if c_next.button("Next ⏭", use_container_width=True):
    st.session_state[state_key] = min(n - 1, st.session_state[state_key] + 1)
playing = c_play.toggle("▶ Play", value=False)
speed = c_speed.select_slider("Speed", options=["0.25s", "0.5s", "1s", "2s"], value="0.5s")

idx = c_slider.slider("Step", 0, n - 1, st.session_state[state_key], label_visibility="collapsed")
if idx != st.session_state[state_key]:
    st.session_state[state_key] = idx

cur_idx = st.session_state[state_key]
frame = frames[cur_idx]

# ── main two-panel layout ─────────────────────────────────────────────────────
left, right = st.columns([1.35, 1])

with left:
    html = render_board(frame, st.session_state["card_names"], teams=summ["teams"])
    components.html(html, height=660, scrolling=True)

with right:
    st.markdown("#### Play-by-play")
    # cumulative narration up to the current frame, grouped by turn
    rows = []
    last_turn = None
    for fi in range(cur_idx + 1):
        f = frames[fi]
        is_cur = (fi == cur_idx)
        if f.turn != last_turn:
            rows.append(
                f"<div style='margin:10px 0 4px;font-size:11px;font-weight:800;"
                f"color:#f2c12e;letter-spacing:.5px;'>── TURN {f.turn} ──</div>"
            )
            last_turn = f.turn
        actor = f"P{f.acting_player}"
        actor_col = "#4aa3e0" if f.acting_player == 0 else "#e8623a"
        marker = ("border-left:3px solid #f2c12e;background:#243056;"
                  if is_cur else "border-left:3px solid transparent;")
        block = [f"<div style='{marker}padding:4px 8px;margin:2px 0;border-radius:4px;'>"]
        # the events that happened just before this decision
        for tag, text in f.events:
            col = TAG_COLOR.get(tag, TAG_FALLBACK)
            block.append(
                f"<div style='font-size:12px;color:{col};line-height:1.4;'>{text}</div>"
            )
        # the decision the agent took
        if f.choice:
            block.append(
                f"<div style='font-size:12px;color:#e8ecf5;line-height:1.4;margin-top:2px;'>"
                f"<span style='color:{actor_col};font-weight:700;'>{actor} decided:</span> "
                f"{f.choice}</div>"
            )
        if not f.events and not f.choice:
            block.append(
                f"<div style='font-size:11px;color:#6b7280;'>{actor} — (no visible events)</div>"
            )
        block.append("</div>")
        rows.append("".join(block))

    body = "".join(rows)
    components.html(
        f"<div id='log' style='font-family:Inter,Segoe UI,system-ui,sans-serif;"
        f"background:#0f1320;border-radius:10px;padding:10px;height:620px;overflow-y:auto;'>"
        f"{body}"
        f"<script>var l=document.getElementById('log');l.scrollTop=l.scrollHeight;</script>"
        f"</div>",
        height=640,
        scrolling=False,
    )

# ── autoplay: advance one frame, then rerun ───────────────────────────────────
if playing and cur_idx < n - 1:
    delay = {"0.25s": 0.25, "0.5s": 0.5, "1s": 1.0, "2s": 2.0}[speed]
    time.sleep(delay)
    st.session_state[state_key] = cur_idx + 1
    st.rerun()

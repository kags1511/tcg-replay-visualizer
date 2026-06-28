"""
PTCG Replay Visualizer — Streamlit web app.

Upload a self-play game log produced by hops_reinforce.py
(`detail_logs/game_*.json.gz`, or a .zip of many) and watch the battle play out
on a board: a green pitch with both players' active + bench, prizes, deck/discard
counts, a turn-by-turn Log, a card-detail panel, and a playback bar (play/pause,
speed, scrubber, step counter).

Run locally:   streamlit run app.py
Deploy free:   push to GitHub -> share.streamlit.io -> pick repo + app.py
"""

import io
import json
import os
import re
import zipfile

import streamlit as st
import streamlit.components.v1 as components

from replay import load_replay, build_frames, build_payload, load_card_names

HERE = os.path.dirname(os.path.abspath(__file__))

st.set_page_config(page_title="PTCG Replay Visualizer", page_icon="🎴", layout="wide")


@st.cache_data(show_spinner=False)
def load_card_db():
    """Card-id -> {name, exp, no} from the bundled cards.json (built from the
    official Card ID list). Keys are coerced to int."""
    path = os.path.join(HERE, "cards.json")
    if not os.path.exists(path):
        return {}
    raw = json.load(open(path, encoding="utf-8"))
    return {int(k): v for k, v in raw.items()}


@st.cache_data(show_spinner=False)
def read_archive(file_bytes, name):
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

    def _key(k):
        m = re.search(r"(\d+)", k)
        return (0, int(m.group(1))) if m else (1, k)
    return {k: games[k] for k in sorted(games, key=_key)}


@st.cache_data(show_spinner=False)
def build_payload_cached(raw_bytes, fname, names_sig):
    cards = load_card_db()
    extra = st.session_state.get("extra_names", {})
    if extra:
        cards = {**cards, **{k: {"name": v, "exp": "", "no": ""} for k, v in extra.items()}}
    data = load_replay(raw_bytes, fname)
    frames = build_frames(data, names={k: v["name"] for k, v in cards.items()})
    return build_payload(data, frames, cards)


# ── sidebar ───────────────────────────────────────────────────────────────────
st.sidebar.title("🎴 Replay Visualizer")
st.sidebar.caption("Full-detail self-play games (`detail_logs/`)")

up = st.sidebar.file_uploader("Game log (.json / .json.gz) or .zip", type=["json", "gz", "zip"])
names_up = st.sidebar.file_uploader(
    "Extra card names CSV (optional)", type=["csv"],
    help="Card names already come from the bundled database; upload a CSV only to override/add.",
)
if names_up is not None:
    st.session_state["extra_names"] = load_card_names(names_up.getvalue(), names_up.name)
    st.sidebar.success(f"Loaded {len(st.session_state['extra_names'])} extra names")

db = load_card_db()
st.sidebar.caption(f"📇 {len(db):,} cards in the name database")

if up is None:
    st.title("PTCG Replay Visualizer")
    st.markdown(
        """
        Upload a self-play game log in the **left sidebar** to begin.

        - **Center** — the board: a pitch with both players' active + bench Pokémon
          (HP bars, attached energy, damage counters), prizes, and deck/discard/hand counts.
        - **Left** — a turn-by-turn **Log** of everything that happened.
        - **Right** — a **card-detail** panel; click any card to inspect it.
        - **Bottom** — playback: ▶ play / pause, speed (×1 – ×3), a scrubber, and a step box.

        Best with the **full-detail** logs your training run writes to `detail_logs/`
        (`out/detail_logs.zip`) — those carry both players' hands and revealed prizes.
        Card names come from the bundled database (1,200+ cards).
        """
    )
    st.stop()

games = read_archive(up.getvalue(), up.name)
if not games:
    st.error("No .json or .json.gz game logs found in that upload.")
    st.stop()

game_names = list(games.keys())
chosen = st.sidebar.selectbox("Game", game_names, index=0) if len(game_names) > 1 else game_names[0]

names_sig = len(st.session_state.get("extra_names", {}))
try:
    payload = build_payload_cached(games[chosen], chosen, names_sig)
except Exception as e:  # noqa: BLE001
    st.error(f"Could not parse this log: {e}")
    st.stop()

if not payload["frames"]:
    st.error("No decision frames found in this log.")
    st.stop()

# ── render the viewer component ───────────────────────────────────────────────
template = open(os.path.join(HERE, "viewer.html"), encoding="utf-8").read()
# escape any "</" so a card name can never break out of the <script> block
data_js = json.dumps(payload).replace("</", "<\\/")
html = template.replace("__DATA__", data_js)
components.html(html, height=760, scrolling=False)

"""
Replay parsing + narration for PTCG self-play logs.

Targets the log format produced by hops_reinforce.py (play_one_game, log=True):

    record = {
        "info":   {"TeamNames": ["agent", "agent"]},
        "rewards": [r0, r1],            # +1 win / -1 loss / 0 draw
        "statuses": ["DONE", "DONE"],   # optional
        "steps":  [ step, step, ... ],
    }

    step = [view0, view1]              # exactly one non-None in hops logs
    view = {
        "observation": {"current": {...}, "select": {...}, "logs": [...]},
        "action": [chosen option indices],
        "status": "ACTIVE",
        "reward": 0,
    }

    current = {turn, yourIndex, result, energyAttached, players[2]}
    players[i] (absolute P0 / P1) = {active[], bench[], benchMax, hand?, handCount,
        deckCount, discard[], prize[], poisoned, burned, asleep, paralyzed, confused}
    pokemon = {id, serial, hp, maxHp, appearThisTurn, energies[], energyCards[],
        tools[], preEvolution[]}

The same structure is also what the official Kaggle replay export uses, so this
parser is tolerant: a step may have one or both views populated; we read every
non-None view that carries an observation.
"""

import gzip
import io
import json

# ── enum maps (from CONTEXT.md §4 / decode_log.py) ───────────────────────────
LOG_TYPE = {
    0: "SHUFFLE", 1: "HAS_BASIC", 2: "TURN_START", 3: "TURN_END",
    4: "DRAW", 5: "DRAW_REVERSE", 6: "MOVE_CARD", 7: "MOVE_CARD_REVERSE",
    8: "SWITCH", 9: "CHANGE", 10: "PLAY", 11: "ATTACH", 12: "EVOLVE",
    13: "DEVOLVE", 14: "MOVE_ATTACHED", 15: "ATTACK", 16: "HP_CHANGE",
    17: "POISONED", 18: "BURNED", 19: "ASLEEP", 20: "PARALYZED",
    21: "CONFUSED", 22: "COIN", 23: "RESULT",
}
AREA = {1: "deck", 2: "hand", 3: "discard", 4: "active", 5: "bench", 6: "prize",
        7: "stadium", 8: "energy", 9: "tool", 10: "pre-evo", 11: "player", 12: "looking"}
SELECT_TYPE = {0: "MAIN", 1: "CARD", 2: "ATTACHED_CARD", 3: "CARD_OR_ATTACHED",
               4: "ENERGY", 5: "SKILL", 6: "ATTACK", 7: "EVOLVE", 8: "COUNT",
               9: "YES_NO", 10: "SPECIAL_COND"}
OPT_TYPE = {0: "NUMBER", 1: "YES", 2: "NO", 3: "CARD", 4: "TOOL_CARD",
            5: "ENERGY_CARD", 6: "ENERGY", 7: "PLAY", 8: "ATTACH", 9: "EVOLVE",
            10: "ABILITY", 11: "DISCARD", 12: "RETREAT", 13: "ATTACK", 14: "END",
            15: "SKILL", 16: "SPECIAL_COND"}
SEL_CONTEXT = {
    0: "MAIN", 1: "SETUP_ACTIVE", 2: "SETUP_BENCH", 3: "SWITCH", 4: "TO_ACTIVE",
    5: "TO_BENCH", 6: "TO_FIELD", 7: "TO_HAND", 8: "DISCARD", 9: "TO_DECK",
    10: "TO_DECK_BOTTOM", 11: "TO_PRIZE", 12: "NOT_MOVE", 13: "DMG_COUNTER",
    14: "DMG_COUNTER_ANY", 15: "DAMAGE", 16: "REMOVE_DMG", 17: "HEAL",
    18: "EVOLVES_FROM", 19: "EVOLVES_TO", 20: "DEVOLVE", 21: "ATTACH_FROM",
    22: "ATTACH_TO", 23: "DETACH_FROM", 24: "LOOK", 25: "EFFECT_TARGET",
    26: "DISCARD_ENERGY_CARD", 27: "DISCARD_TOOL_CARD", 28: "SWITCH_ENERGY_CARD",
    29: "DISCARD_C_OR_AC", 30: "DISCARD_ENERGY", 31: "TO_HAND_ENERGY",
    32: "TO_DECK_ENERGY", 33: "SWITCH_ENERGY", 34: "SKILL_ORDER", 35: "ATTACK",
    36: "DISABLE_ATTACK", 37: "EVOLVE", 38: "DRAW_COUNT", 39: "DMG_COUNT",
    40: "REMOVE_DMG_COUNT", 41: "IS_FIRST", 42: "MULLIGAN", 43: "ACTIVATE",
    44: "FIRST_EFFECT", 45: "MORE_DEVOLVE", 46: "COIN_HEAD",
    47: "AFFECT_SPECIAL_COND", 48: "RECOVER_SPECIAL_COND",
}
# EnergyType -> (letter, hex colour) for the energy pips
ENERGY = {
    0: ("C", "#c9c0b3"),   # colorless
    1: ("G", "#5fbb6f"),   # grass
    2: ("R", "#e8623a"),   # fire
    3: ("W", "#4aa3e0"),   # water
    4: ("L", "#f2c12e"),   # lightning
    5: ("P", "#b160c4"),   # psychic
    6: ("F", "#c8893b"),   # fighting
    7: ("D", "#6b6b7b"),   # dark
    8: ("M", "#8a99a8"),   # metal
    9: ("N", "#c7a86b"),   # dragon
    10: ("*", "#d0b8e0"),  # rainbow / every
    11: ("Y", "#9a6fb0"),  # psy-or-dark
}
RESULT_NAME = {0: "P0 WIN", 1: "P1 WIN", 2: "DRAW"}
RESULT_REASON = {1: "took all prizes", 2: "opponent decked out",
                 3: "no Pokémon left to promote", 4: "card effect"}


# ── loading ──────────────────────────────────────────────────────────────────
def load_replay(file_bytes, filename=""):
    """Bytes (or a file-like) -> replay dict. Handles .json and .json.gz."""
    if hasattr(file_bytes, "read"):
        raw = file_bytes.read()
    else:
        raw = file_bytes
    name = filename.lower()
    is_gz = name.endswith(".gz") or (len(raw) >= 2 and raw[0] == 0x1F and raw[1] == 0x8B)
    if is_gz:
        with gzip.open(io.BytesIO(raw), "rt", encoding="utf-8") as f:
            return json.load(f)
    return json.loads(raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else raw)


def card_name(card_id, names):
    """Map a numeric card id to a friendly label via the optional names dict."""
    if card_id is None:
        return "?"
    nm = names.get(int(card_id)) if names else None
    return f"{nm} (#{card_id})" if nm else f"#{card_id}"


# ── narration: one log event -> a friendly sentence ──────────────────────────
def fmt_log(l, names):
    t = l.get("type")
    pi = l.get("playerIndex")
    who = f"P{pi}" if pi is not None else ""
    cid = l.get("cardId")

    if t == 2:   # TURN_START
        return ("turn", f"{who} — turn begins")
    if t == 3:   # TURN_END
        return ("dim", f"{who} ends the turn")
    if t == 0:   # SHUFFLE
        return ("dim", f"{who} shuffled their deck")
    if t == 1:   # HAS_BASIC
        return ("dim", f"{who} basic-Pokémon check: {l.get('hasBasicPokemon')}")
    if t == 4:   # DRAW
        return ("draw", f"{who} drew {card_name(cid, names)}")
    if t == 5:   # DRAW_REVERSE (opponent drew, hidden)
        return ("draw", f"{who} drew a card")
    if t == 6:   # MOVE_CARD
        return ("move", f"{who} moved {card_name(cid, names)} "
                        f"({AREA.get(l.get('fromArea'), '?')} → {AREA.get(l.get('toArea'), '?')})")
    if t == 7:   # MOVE_CARD_REVERSE (facedown)
        return ("move", f"{who} moved a facedown card "
                        f"({AREA.get(l.get('fromArea'), '?')} → {AREA.get(l.get('toArea'), '?')})")
    if t == 8:   # SWITCH
        return ("move", f"{who} switched active ↔ bench")
    if t == 9:   # CHANGE
        return ("move", f"{who} promoted {card_name(l.get('cardIdAfter'), names)} to active")
    if t == 10:  # PLAY
        return ("play", f"{who} played {card_name(cid, names)}")
    if t == 11:  # ATTACH
        return ("energy", f"{who} attached {card_name(cid, names)} "
                          f"→ {card_name(l.get('cardIdTarget'), names)}")
    if t == 12:  # EVOLVE
        return ("evolve", f"{who} evolved {card_name(l.get('cardIdTarget'), names)} "
                          f"into {card_name(cid, names)}")
    if t == 13:  # DEVOLVE
        return ("move", f"{who} devolved {card_name(cid, names)}")
    if t == 14:  # MOVE_ATTACHED
        return ("energy", f"{who} moved attached {card_name(cid, names)}")
    if t == 15:  # ATTACK
        return ("attack", f"{who} ATTACKED with {card_name(cid, names)}")
    if t == 16:  # HP_CHANGE
        v = l.get("value", 0) or 0
        tgt = card_name(cid, names)
        if v < 0:
            return ("damage", f"{tgt} took {-v} damage")
        if v > 0:
            return ("heal", f"{tgt} healed {v}")
        return ("dim", f"{tgt} HP unchanged")
    if t == 17:
        return ("status", f"{card_name(cid, names)} poison "
                          f"{'cured' if l.get('isRecover') else 'applied'}")
    if t == 18:
        return ("status", f"{card_name(cid, names)} burn "
                          f"{'cured' if l.get('isRecover') else 'applied'}")
    if t == 19:
        return ("status", f"{card_name(cid, names)} sleep "
                          f"{'cured' if l.get('isRecover') else 'applied'}")
    if t == 20:
        return ("status", f"{card_name(cid, names)} paralysis "
                          f"{'cured' if l.get('isRecover') else 'applied'}")
    if t == 21:
        return ("status", f"{card_name(cid, names)} confusion "
                          f"{'cured' if l.get('isRecover') else 'applied'}")
    if t == 22:  # COIN
        return ("coin", f"{who} coin flip: {'HEADS' if l.get('head') else 'TAILS'}")
    if t == 23:  # RESULT
        res = RESULT_NAME.get(l.get("result"), l.get("result"))
        reason = RESULT_REASON.get(l.get("reason"), l.get("reason"))
        return ("result", f"GAME OVER — {res} ({reason})")
    return ("dim", f"{who} {LOG_TYPE.get(t, 't' + str(t))}")


def describe_choice(select, action, names):
    """Turn the chosen option(s) into a 'the agent decided to …' sentence."""
    if not select:
        return None
    opts = select.get("option") or []
    chosen = action or []
    parts = []
    for oi in chosen:
        if not isinstance(oi, int) or oi >= len(opts):
            continue
        o = opts[oi]
        ot = o.get("type")
        name = OPT_TYPE.get(ot, f"opt{ot}")
        if ot == 13:   # ATTACK
            parts.append(f"ATTACK (attack id {o.get('attackId')})")
        elif ot == 7:  # PLAY
            parts.append("PLAY a card")
        elif ot == 8:  # ATTACH
            parts.append("ATTACH energy")
        elif ot == 9:  # EVOLVE
            parts.append("EVOLVE a Pokémon")
        elif ot == 12:
            parts.append("RETREAT the active")
        elif ot == 10:
            parts.append("use an ABILITY")
        elif ot == 14:
            parts.append("END the turn")
        elif ot == 3:  # CARD
            parts.append(f"choose {card_name(o.get('cardId'), names)}")
        elif ot in (1, 2):
            parts.append("answer YES" if ot == 1 else "answer NO")
        else:
            parts.append(name)
    if not parts:
        return None
    ctx = SEL_CONTEXT.get(select.get("context"), "")
    return " + ".join(parts)


# ── frame model ──────────────────────────────────────────────────────────────
class Frame:
    """One decision step: the board at that moment + what happened + what was chosen."""
    __slots__ = ("step_index", "turn", "acting_player", "result",
                 "current", "logs", "select", "action", "events", "choice",
                 "hands", "hand_live", "hand_step", "hand_count")

    def __init__(self, step_index, view):
        obs = view["observation"]
        cur = obs.get("current") or {}
        self.step_index = step_index
        self.turn = cur.get("turn")
        self.acting_player = cur.get("yourIndex")
        self.result = cur.get("result", -1)
        self.current = cur
        self.logs = obs.get("logs") or []
        self.select = obs.get("select") or {}
        self.action = view.get("action") or []
        self.events = []   # filled by build_frames (needs names)
        self.choice = None
        # hand info (filled by build_frames via carry-forward)
        self.hands = {0: [], 1: []}        # best-known hand card ids per player
        self.hand_live = {0: False, 1: False}  # is it from THIS step (vs carried)
        self.hand_step = {0: None, 1: None}    # step the hand was last observed
        self.hand_count = {0: 0, 1: 0}     # true hand size (count is always known)


def build_frames(data, names=None):
    """Replay dict -> ordered list of Frame, one per non-None view with an observation.

    The engine only reveals the ACTING player's hand each step (the opponent's is
    hidden — just a count). We carry each player's last-seen hand forward so both
    hands are visible as you step, marking which is current vs last-known.
    """
    names = names or {}
    frames = []
    last_hand = {0: [], 1: []}
    last_step = {0: None, 1: None}
    for si, step in enumerate(data.get("steps") or []):
        if not isinstance(step, list):
            continue
        for view in step:
            if not view:
                continue
            obs = view.get("observation")
            if not obs or obs.get("current") is None:
                continue
            fr = Frame(si, view)
            fr.events = [fmt_log(l, names) for l in fr.logs]
            fr.choice = describe_choice(fr.select, fr.action, names)

            players = fr.current.get("players") or []
            # update any player whose hand cards are actually present this step
            for pi in range(min(2, len(players))):
                p = players[pi]
                h = p.get("hand")
                if isinstance(h, list) and h and any(c for c in h):
                    last_hand[pi] = [c.get("id") for c in h if c]
                    last_step[pi] = si
                fr.hand_count[pi] = p.get("handCount", len(h) if isinstance(h, list) else 0)
            acting = fr.acting_player
            for pi in (0, 1):
                fr.hands[pi] = list(last_hand[pi])
                fr.hand_step[pi] = last_step[pi]
                fr.hand_live[pi] = (pi == acting and last_step[pi] == si)
            frames.append(fr)
    return frames


def game_summary(data, frames):
    """Headline facts about the whole game."""
    rewards = data.get("rewards") or [0, 0]
    teams = (data.get("info") or {}).get("TeamNames") or ["P0", "P1"]
    if rewards[0] > rewards[1]:
        winner = "P0"
    elif rewards[1] > rewards[0]:
        winner = "P1"
    else:
        winner = "Draw"
    last_turn = max((f.turn or 0 for f in frames), default=0)
    return {
        "teams": teams,
        "rewards": rewards,
        "winner": winner,
        "turns": last_turn,
        "decisions": len(frames),
    }


def load_card_names(file_bytes, filename=""):
    """Optional EN_Card_Data.csv (or any csv with id + name columns) -> {id: name}."""
    import csv
    raw = file_bytes.read() if hasattr(file_bytes, "read") else file_bytes
    text = raw.decode("utf-8", errors="ignore") if isinstance(raw, (bytes, bytearray)) else raw
    names = {}
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return names
    # find the id column and the name column heuristically
    id_col = next((c for c in reader.fieldnames if c and "id" in c.lower()), reader.fieldnames[0])
    name_col = next((c for c in reader.fieldnames
                     if c and "name" in c.lower()), None)
    if name_col is None:
        return names
    for row in reader:
        try:
            names[int(row[id_col])] = row[name_col]
        except (ValueError, TypeError, KeyError):
            continue
    return names


# ── rich-viewer payload (board + log + card detail per step, JSON for the JS) ──
def _payload_mons(lst):
    out = []
    for m in (lst or []):
        if not m:
            continue
        hp = m.get("hp") or 0
        mx = m.get("maxHp") or hp or 0
        out.append({
            "id": m.get("id"),
            "hp": hp,
            "maxHp": mx,
            "energies": list(m.get("energies") or []),
            "tools": len(m.get("tools") or []),
            "dmg": max(0, mx - hp),
        })
    return out


def _payload_player(p):
    return {
        "active": _payload_mons(p.get("active")),
        "bench": _payload_mons(p.get("bench")),
        "handCount": p.get("handCount", len(p.get("hand") or [])),
        "deckCount": p.get("deckCount", 0),
        "discardCount": len(p.get("discard") or []),
        "prizeCount": len(p.get("prize") or []),
        "hand": [c.get("id") for c in (p.get("hand") or []) if c],
        "revealedPrizes": list(p.get("revealedPrizes") or []),
        "status": {k: int(bool(p.get(k)))
                   for k in ("poisoned", "burned", "asleep", "paralyzed", "confused")},
    }


def build_payload(data, frames, cards):
    """frames + card db -> a compact JSON dict the viewer component renders.

    cards: {int_id: {"name","exp","no"}}. Only ids used in this game are emitted.
    """
    used = set()
    out_frames = []
    for f in frames:
        players = f.current.get("players") or []
        pj = [_payload_player(players[i]) if i < len(players) else {} for i in range(2)]
        for pl in pj:
            for z in pl.get("active", []) + pl.get("bench", []):
                if z.get("id") is not None:
                    used.add(int(z["id"]))
            for cid in pl.get("hand", []) + pl.get("revealedPrizes", []):
                if cid is not None:
                    used.add(int(cid))
        acting = f.acting_player
        focus = None
        if acting is not None and acting < len(pj) and pj[acting].get("active"):
            focus = pj[acting]["active"][0].get("id")
        out_frames.append({
            "step": f.step_index, "turn": f.turn, "acting": acting,
            "result": f.result, "players": pj,
            "events": [{"tag": t, "text": x} for (t, x) in f.events],
            "choice": f.choice, "focus": focus,
        })
    cards = cards or {}
    name_map = {}
    for i in used:
        info = cards.get(i) or cards.get(str(i)) or {}
        name_map[str(i)] = {
            "name": info.get("name", f"#{i}"),
            "exp": info.get("exp", ""),
            "no": info.get("no", ""),
        }
    return {"meta": game_summary(data, frames), "cards": name_map, "frames": out_frames}

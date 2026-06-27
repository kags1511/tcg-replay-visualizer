"""
Render a `current` board state (from replay.py Frame) into a self-contained
HTML string. Drawn with inline styles so it renders correctly inside
st.components.v1.html in a single iframe.

Layout:  opponent half on top, your-agent half on the bottom, each with a
prize/deck/hand/discard rail, the active Pokémon (large) and the bench (small).
The side whose turn it is gets a highlighted name plate.
"""

from replay import ENERGY, card_name

# colour palette
BG        = "#0f1320"
PANEL     = "#1b2236"
PANEL_HI  = "#243056"
INK       = "#e8ecf5"
DIM       = "#8a93ac"
LINE      = "#2c3552"
P0_COLOR  = "#4aa3e0"   # bottom side
P1_COLOR  = "#e8623a"   # top side
HP_GOOD   = "#5fbb6f"
HP_WARN   = "#f2c12e"
HP_LOW    = "#e8623a"

STATUS_BADGE = {
    "poisoned": ("PSN", "#7fc24a"),
    "burned":   ("BRN", "#e8623a"),
    "asleep":   ("SLP", "#7aa0d0"),
    "paralyzed":("PAR", "#f2c12e"),
    "confused": ("CNF", "#b160c4"),
}


def _energy_pips(energies):
    if not energies:
        return ""
    pips = []
    for e in energies:
        letter, col = ENERGY.get(e, ("?", "#888"))
        pips.append(
            f"<span style='display:inline-flex;align-items:center;justify-content:center;"
            f"width:16px;height:16px;border-radius:50%;background:{col};color:#1a1a1a;"
            f"font-size:10px;font-weight:700;margin:1px;'>{letter}</span>"
        )
    return "".join(pips)


def _hp_bar(hp, max_hp):
    hp = hp or 0
    max_hp = max_hp or 1
    frac = max(0.0, min(1.0, hp / max_hp))
    col = HP_GOOD if frac > 0.5 else (HP_WARN if frac > 0.25 else HP_LOW)
    return (
        f"<div style='background:#0c0f18;border-radius:5px;height:7px;width:100%;"
        f"overflow:hidden;margin-top:3px;'>"
        f"<div style='background:{col};height:100%;width:{frac*100:.0f}%;'></div></div>"
        f"<div style='font-size:10px;color:{DIM};margin-top:1px;'>{hp}/{max_hp} HP</div>"
    )


def _pokemon_card(poke, names, big=False, accent=INK):
    if poke is None:
        w = 118 if big else 84
        h = 120 if big else 96
        return (
            f"<div style='width:{w}px;height:{h}px;border:1px dashed {LINE};border-radius:8px;"
            f"display:flex;align-items:center;justify-content:center;color:{DIM};"
            f"font-size:11px;background:{BG};'>empty</div>"
        )
    w = 118 if big else 84
    pad = 8 if big else 6
    name = card_name(poke.get("id"), names)
    fresh = poke.get("appearThisTurn")
    fresh_badge = (
        f"<span style='font-size:9px;background:{PANEL_HI};color:{INK};border-radius:4px;"
        f"padding:0 4px;margin-left:4px;'>new</span>" if fresh else ""
    )
    tools = poke.get("tools") or []
    tool_line = (
        f"<div style='font-size:10px;color:{DIM};margin-top:2px;'>🔧 {len(tools)} tool"
        f"{'s' if len(tools) != 1 else ''}</div>" if tools else ""
    )
    return (
        f"<div style='width:{w}px;background:{PANEL};border:1px solid {LINE};"
        f"border-top:3px solid {accent};border-radius:8px;padding:{pad}px;box-sizing:border-box;'>"
        f"<div style='font-size:{12 if big else 11}px;font-weight:700;color:{INK};"
        f"line-height:1.15;'>{name}{fresh_badge}</div>"
        f"{_hp_bar(poke.get('hp'), poke.get('maxHp'))}"
        f"<div style='margin-top:4px;line-height:1;'>{_energy_pips(poke.get('energies'))}</div>"
        f"{tool_line}"
        f"</div>"
    )


def _status_badges(ps):
    out = []
    for key, (label, col) in STATUS_BADGE.items():
        if ps.get(key):
            out.append(
                f"<span style='font-size:9px;background:{col};color:#16181f;border-radius:4px;"
                f"padding:1px 5px;margin-right:3px;font-weight:700;'>{label}</span>"
            )
    return "".join(out)


def _rail(ps, accent):
    """Prize / deck / hand / discard counters for one player."""
    def chip(label, val):
        return (
            f"<div style='text-align:center;min-width:46px;'>"
            f"<div style='font-size:18px;font-weight:800;color:{INK};'>{val}</div>"
            f"<div style='font-size:9px;color:{DIM};text-transform:uppercase;letter-spacing:.5px;'>{label}</div>"
            f"</div>"
        )
    prizes = len(ps.get("prize") or [])
    return (
        f"<div style='display:flex;gap:10px;align-items:center;'>"
        f"<div style='width:6px;height:34px;background:{accent};border-radius:3px;'></div>"
        f"{chip('prizes', prizes)}"
        f"{chip('hand', ps.get('handCount', len(ps.get('hand') or [])))}"
        f"{chip('deck', ps.get('deckCount', 0))}"
        f"{chip('discard', len(ps.get('discard') or []))}"
        f"</div>"
    )


def _prize_strip(taken_ids, remaining, accent):
    """Prizes the player has TAKEN (revealed, face-up) + remaining face-down."""
    if not taken_ids and not remaining:
        return ""
    cards = []
    for cid in taken_ids:
        cards.append(
            f"<div style='min-width:26px;height:34px;background:{PANEL};border:1px solid {LINE};"
            f"border-top:2px solid {HP_GOOD};border-radius:5px;display:flex;align-items:center;"
            f"justify-content:center;font-size:9px;color:{INK};padding:0 3px;white-space:nowrap;'>"
            f"{card_name(cid, NAMES)}</div>"
        )
    for _ in range(max(0, remaining)):
        cards.append(
            f"<div style='width:24px;height:34px;background:#243056;border:1px solid {LINE};"
            f"border-radius:5px;background-image:linear-gradient(135deg,#3a2d57,#243056);'></div>"
        )
    return (
        f"<div style='margin-top:6px;'>"
        f"<div style='font-size:9px;color:{DIM};margin-bottom:3px;'>PRIZES "
        f"· {len(taken_ids)} taken · {remaining} left</div>"
        f"<div style='display:flex;gap:4px;flex-wrap:wrap;'>{''.join(cards)}</div>"
        f"</div>"
    )


def _hand_strip(hand_ids, hand_count, live, step, accent):
    """A row of hand cards. `hand_ids` are the known cards (may be carried from
    the player's last turn); `hand_count` is the true current size."""
    n_known = len(hand_ids)
    cards = []
    for cid in hand_ids:
        cards.append(
            f"<div style='min-width:30px;height:40px;background:{PANEL};border:1px solid {LINE};"
            f"border-top:2px solid {accent};border-radius:5px;display:flex;align-items:center;"
            f"justify-content:center;font-size:10px;color:{INK};padding:0 4px;white-space:nowrap;'>"
            f"{card_name(cid, NAMES)}</div>"
        )
    # if the true count is larger than what we know, pad with face-down cards
    extra = max(0, (hand_count or 0) - n_known)
    for _ in range(extra):
        cards.append(
            f"<div style='width:28px;height:40px;background:#243056;border:1px solid {LINE};"
            f"border-radius:5px;background-image:linear-gradient(135deg,#243056,#1b2236);'></div>"
        )
    if not cards:
        cards.append(f"<div style='font-size:10px;color:{DIM};'>empty hand</div>")

    if live:
        tag = f"<span style='color:{accent};font-weight:700;'>live</span>"
    elif step is not None:
        tag = f"<span style='color:{DIM};'>last seen step {step}</span>"
    else:
        tag = f"<span style='color:{DIM};'>hidden</span>"
    return (
        f"<div style='margin-top:8px;'>"
        f"<div style='font-size:9px;color:{DIM};margin-bottom:3px;'>HAND "
        f"({hand_count}) · {tag}</div>"
        f"<div style='display:flex;gap:4px;flex-wrap:wrap;'>{''.join(cards)}</div>"
        f"</div>"
    )


def _player_half(ps, label, accent, is_acting, flip=False,
                 hand_ids=None, hand_count=0, hand_live=False, hand_step=None):
    name_plate = (
        f"<div style='display:flex;align-items:center;gap:8px;margin-bottom:6px;'>"
        f"<span style='font-size:13px;font-weight:800;color:{accent};'>{label}</span>"
        + (f"<span style='font-size:10px;background:{accent};color:#11131c;border-radius:5px;"
           f"padding:1px 7px;font-weight:700;'>ACTING</span>" if is_acting else "")
        + f"<span style='margin-left:auto;'>{_status_badges(ps)}</span>"
        f"</div>"
    )

    active = (ps.get("active") or [None])
    active_card = _pokemon_card(active[0] if active else None, NAMES, big=True, accent=accent)

    bench = ps.get("bench") or []
    bench_max = ps.get("benchMax", 5) or 5
    bench_cards = []
    for i in range(bench_max):
        poke = bench[i] if i < len(bench) else None
        bench_cards.append(_pokemon_card(poke, NAMES, big=False, accent=accent))
    bench_html = (
        f"<div style='display:flex;gap:6px;flex-wrap:wrap;'>{''.join(bench_cards)}</div>"
    )

    field = (
        f"<div style='display:flex;gap:14px;align-items:flex-start;'>"
        f"<div><div style='font-size:9px;color:{DIM};margin-bottom:3px;'>ACTIVE</div>{active_card}</div>"
        f"<div style='flex:1;'><div style='font-size:9px;color:{DIM};margin-bottom:3px;'>BENCH</div>{bench_html}</div>"
        f"</div>"
    )
    rail = f"<div style='margin-top:8px;'>{_rail(ps, accent)}</div>"
    hand = _hand_strip(hand_ids or [], hand_count, hand_live, hand_step, accent)
    prizes = _prize_strip(ps.get("revealedPrizes") or [], len(ps.get("prize") or []), accent)

    # opponent (flipped, on top): hand at very top, then rail+prizes, then field.
    # your agent (bottom): field, then rail+prizes, then hand at the very bottom.
    inner = (hand + rail + prizes + field) if flip else (field + rail + prizes + hand)
    border = f"2px solid {accent}" if is_acting else f"1px solid {LINE}"
    return (
        f"<div style='background:{PANEL_HI if is_acting else PANEL};border:{border};"
        f"border-radius:12px;padding:12px 14px;margin:6px 0;'>"
        f"{name_plate}{inner}</div>"
    )


# module-level names dict, set by render_board (keeps _player_half signature simple)
NAMES = {}


def render_board(frame, names, teams=("P0", "P1"), height=620):
    """Frame -> full HTML document string for components.v1.html."""
    global NAMES
    NAMES = names or {}
    cur = frame.current
    players = cur.get("players") or [{}, {}]
    acting = frame.acting_player

    p0_label = f"P0 · {teams[0]}" if teams and len(teams) > 0 else "P0"
    p1_label = f"P1 · {teams[1]}" if teams and len(teams) > 1 else "P1"

    # hand info carried on the frame (engine only reveals the acting player's
    # hand; the other is the last-seen hand from that player's previous turn)
    hands = getattr(frame, "hands", {0: [], 1: []})
    hand_live = getattr(frame, "hand_live", {0: False, 1: False})
    hand_step = getattr(frame, "hand_step", {0: None, 1: None})
    hand_count = getattr(frame, "hand_count", {0: 0, 1: 0})

    # opponent (P1) on top, your agent (P0) on the bottom
    top = _player_half(players[1] if len(players) > 1 else {}, p1_label, P1_COLOR,
                       is_acting=(acting == 1), flip=True,
                       hand_ids=hands.get(1), hand_count=hand_count.get(1, 0),
                       hand_live=hand_live.get(1, False), hand_step=hand_step.get(1))
    bottom = _player_half(players[0] if len(players) > 0 else {}, p0_label, P0_COLOR,
                          is_acting=(acting == 0), flip=False,
                          hand_ids=hands.get(0), hand_count=hand_count.get(0, 0),
                          hand_live=hand_live.get(0, False), hand_step=hand_step.get(0))

    turn = frame.turn
    result = frame.result
    banner = ""
    if result is not None and result >= 0:
        from replay import RESULT_NAME
        banner = (
            f"<div style='background:#2a1f3a;border:1px solid #5a3f7a;border-radius:8px;"
            f"padding:6px 12px;margin:6px 0;color:{INK};font-weight:700;text-align:center;'>"
            f"🏁 {RESULT_NAME.get(result, result)}</div>"
        )

    midline = (
        f"<div style='display:flex;align-items:center;gap:10px;margin:2px 0;'>"
        f"<div style='flex:1;height:1px;background:{LINE};'></div>"
        f"<div style='font-size:11px;color:{DIM};'>turn {turn} · step {frame.step_index}</div>"
        f"<div style='flex:1;height:1px;background:{LINE};'></div>"
        f"</div>"
    )

    return (
        f"<div style='font-family:Inter,Segoe UI,system-ui,sans-serif;background:{BG};"
        f"padding:10px;border-radius:12px;'>"
        f"{top}{midline}{banner}{bottom}"
        f"</div>"
    )

"""
Party roster and initiative tracker.

- Party: one roster per game system (dcc / sw5e / dnd5e), stored in campaign_ops.db.
  Every member links to a saved character sheet; name, HP, defense, and initiative
  bonus are always read live from that sheet, so the sheet stays the single source of truth.
- Initiative: one shared encounter, stored in campaign_ops.db so the popout window and
  the main window always agree. HP / health-bar changes made in the tracker are written
  straight back to the PC's sheet or the monster's campaign entity.
"""
import json
import random
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

import campaign_engine
import dcc_engine
import dnd5e_engine
import sw5e_engine

SYSTEMS = ("dcc", "sw5e", "dnd5e")
ENGINES = {"dcc": dcc_engine, "sw5e": sw5e_engine, "dnd5e": dnd5e_engine}
SYSTEM_LABELS = {"dcc": "Dungeon Crawler Carl", "sw5e": "SW5e", "dnd5e": "D&D 5e"}

_LOCK = threading.Lock()

# Set by hub_server so portraits can be turned into URLs it serves.
portrait_url_fn: Callable[[str], str] = lambda _path: ""


def _int(val: Any, default: int = 0) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        try:
            return int(float(str(val).strip().lstrip("+")))
        except (TypeError, ValueError):
            return default


def _conn():
    conn = campaign_engine._get_conn()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS party_members (
            id TEXT PRIMARY KEY,
            campaign_system TEXT NOT NULL,
            character_id TEXT NOT NULL,
            sort_order INTEGER NOT NULL DEFAULT 0,
            added_at TEXT NOT NULL,
            UNIQUE(campaign_system, character_id)
        );
        CREATE TABLE IF NOT EXISTS initiative_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            state_json TEXT NOT NULL
        );
        """
    )
    return conn


# ============================================================================
# CHARACTER SHEET LOOKUPS
# ============================================================================
def _load_sheet(system: str, character_id: str) -> Optional[Dict[str, Any]]:
    eng = ENGINES.get(system)
    if not eng or not character_id:
        return None
    try:
        return eng.load_character(character_id)
    except Exception:
        return None


def _sheet_summary(system: str, character_id: str) -> Optional[Dict[str, Any]]:
    """Name, HP, defense, and initiative bonus read from a saved sheet."""
    c = _load_sheet(system, character_id)
    if not c:
        return None
    if system == "dcc":
        # Rulebook: 10-slot Health Bar worth CON mod each; Evade is a d20 + bonus roll (p110-111).
        c = dcc_engine.calculate_character(c)
        vt = c.get("vitals") or {}
        con_mod = _int(((c.get("stats") or {}).get("CON") or {}).get("mod"), 0)
        return {
            "name": c.get("name") or character_id,
            "player_name": c.get("player_name", ""),
            "subtitle": " ".join(x for x in [str(c.get("race") or ""), str(c.get("class_name") or "")] if x and x != "None"),
            "level": c.get("level", ""),
            "health": {"type": "hb", "damaged": _int(vt.get("hb_lost"), 0), "slots": _int(vt.get("hb_slots"), 10),
                       "value": _int(vt.get("hb_value"), con_mod)},
            "defense": [{"label": "Evade", "value": f"+{_int(vt.get('evade_total'), 0)}"},
                        {"label": "DR", "value": _int(vt.get("dr_total"), 0)}],
            "mana": {"cur": _int(vt.get("mana_current"), 0), "max": _int(vt.get("mana_max"), 0)},
            "ai_favor": _int(c.get("ai_favor"), 0),
            "dying_rounds": con_mod,  # rounds a crawler survives at 0% (p94)
            "init_mod": _int(((c.get("stats") or {}).get("DEX") or {}).get("mod"), 0),
            "portrait_url": portrait_url_fn(c.get("portrait_path", "")),
        }
    return {
        "name": c.get("name") or character_id,
        "player_name": c.get("player_name", ""),
        "subtitle": " ".join(x for x in [str(c.get("species") or c.get("race") or ""), str(c.get("class_name") or "")] if x),
        "level": c.get("level", ""),
        "health": {"type": "hp", "cur": _int(c.get("hp_current"), 0), "max": _int(c.get("hp_max"), 0)},
        "defense": [{"label": "AC", "value": _int(c.get("ac"), 10)}],
        "init_mod": _int(c.get("initiative"), 0),
        "portrait_url": portrait_url_fn(c.get("portrait_path", "")),
    }


def set_sheet_hp(system: str, character_id: str, hp: int) -> Optional[Dict[str, Any]]:
    """SW5e / D&D 5e: write current HP back to the saved sheet."""
    c = _load_sheet(system, character_id)
    if not c or system == "dcc":
        return None
    c["hp_current"] = max(0, min(_int(c.get("hp_max"), 0) or hp, hp))
    ENGINES[system].save_character(c)
    return _sheet_summary(system, character_id)


def set_sheet_hb_lost(system: str, character_id: str, lost: int) -> Optional[Dict[str, Any]]:
    """DCC: write lost Health Bar slots back to the saved sheet."""
    c = _load_sheet(system, character_id)
    if not c or system != "dcc":
        return None
    vt = c.setdefault("vitals", {})
    vt["hb_lost"] = max(0, min(_int(vt.get("hb_slots"), 10), lost))
    ENGINES[system].save_character(c)
    return _sheet_summary(system, character_id)


# ============================================================================
# CAMPAIGN ENTITY LOOKUPS (monsters / NPCs)
# ============================================================================
def _load_entity(entity_id: str) -> Optional[Dict[str, Any]]:
    conn = campaign_engine._get_conn()
    try:
        row = conn.execute("SELECT * FROM entities WHERE id=?", (entity_id,)).fetchone()
        return campaign_engine._row_to_entity(row) if row else None
    finally:
        conn.close()


def _entity_summary(system: str, ent: Dict[str, Any]) -> Dict[str, Any]:
    sb = ent.get("stat_block") or {}
    mods = sb.get("mods") or {}
    if system == "dcc":
        health = {"type": "hb", "damaged": _int(sb.get("hb_damaged_slots"), 0), "slots": max(1, _int(sb.get("hb_slots"), 10))}
        defense = [{"label": "Evade DC", "value": _int(sb.get("evade_dc"), 10)}, {"label": "DR", "value": _int(sb.get("dr"), 0)}]
    else:
        hp_max = _int(sb.get("hp_max"), 10)
        health = {"type": "hp", "cur": _int(sb.get("hp_current"), hp_max), "max": hp_max}
        defense = [{"label": "AC", "value": _int(sb.get("ac"), 10)}]
    return {
        "name": ent.get("name") or "Monster",
        "subtitle": " ".join(x for x in [str(ent.get("entity_category") or ""), str(ent.get("race_or_type") or "")] if x),
        "status": ent.get("status", "Alive"),
        "health": health,
        "defense": defense,
        "init_mod": _int(mods.get("DEX"), 0),
    }


# ============================================================================
# PARTY ROSTER
# ============================================================================
def list_party(system: str) -> List[Dict[str, Any]]:
    conn = _conn()
    try:
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM party_members WHERE campaign_system=? ORDER BY sort_order ASC, added_at ASC", (system,)
        ).fetchall()]
    finally:
        conn.close()
    out = []
    for r in rows:
        summ = _sheet_summary(system, r["character_id"])
        out.append({
            "id": r["id"],
            "system": system,
            "character_id": r["character_id"],
            "missing": summ is None,
            **(summ or {"name": r["character_id"], "health": {"type": "hp", "cur": 0, "max": 0}, "defense": [], "init_mod": 0}),
        })
    return out


def available_characters(system: str) -> List[Dict[str, Any]]:
    """Saved sheets for this system that aren't in the party yet."""
    eng = ENGINES.get(system)
    if not eng:
        return []
    in_party = {m["character_id"] for m in list_party(system)}
    return [{"id": c["id"], "name": c.get("name") or c["id"]} for c in eng.list_characters() if c["id"] not in in_party]


def add_party_member(system: str, character_id: str) -> Dict[str, Any]:
    if system not in SYSTEMS:
        return {"ok": False, "error": "Unknown game system."}
    if not _load_sheet(system, character_id):
        return {"ok": False, "error": "That character sheet wasn't found. Save it on the sheet tab first."}
    conn = _conn()
    try:
        n = conn.execute("SELECT COUNT(*) FROM party_members WHERE campaign_system=?", (system,)).fetchone()[0]
        conn.execute(
            "INSERT OR IGNORE INTO party_members (id, campaign_system, character_id, sort_order, added_at) VALUES (?,?,?,?,?)",
            (uuid.uuid4().hex[:12], system, character_id, n, time.strftime("%Y-%m-%dT%H:%M:%S")),
        )
        conn.commit()
    finally:
        conn.close()
    return {"ok": True}


def remove_party_member(member_id: str) -> Dict[str, Any]:
    conn = _conn()
    try:
        conn.execute("DELETE FROM party_members WHERE id=?", (member_id,))
        conn.commit()
    finally:
        conn.close()
    return {"ok": True}


# ============================================================================
# INITIATIVE TRACKER
# ============================================================================
def _empty_state(system: str = "dcc") -> Dict[str, Any]:
    # DCC uses the rulebook's five-phase round (no initiative); SW5e / D&D 5e use initiative order.
    return {"system": system, "round": 0, "phase": 1, "turn_cid": None, "combatants": [], "version": 0}


DCC_PHASES = [
    "Mob Action Declaration",
    "Crawler Reaction Phase",
    "Mob Action Resolution",
    "Crawler Action Phase",
    "Clean Up",
]


def _mob_rank(ent: Dict[str, Any]) -> str:
    cat = str(ent.get("entity_category") or "").lower()
    if _int(ent.get("boss_stars"), 0) > 0 or "boss" in cat:
        return "boss"
    if "elite" in cat:
        return "elite"
    return "mob"


def _dcc_action_budget(c: Dict[str, Any], crawler_count: int) -> int:
    """Actions per round (p64, p81, p270)."""
    if c["kind"] == "pc":
        return 2 + (1 if c.get("favor_action") else 0)
    if c.get("rank") in ("elite", "boss"):
        return max(1, crawler_count)
    return 2  # 1 Move + 1 other Action


def _load_state(conn) -> Dict[str, Any]:
    row = conn.execute("SELECT state_json FROM initiative_state WHERE id=1").fetchone()
    if not row:
        return _empty_state()
    try:
        st = json.loads(row[0])
        return st if isinstance(st, dict) else _empty_state()
    except Exception:
        return _empty_state()


def _save_state(conn, st: Dict[str, Any]) -> None:
    st["version"] = _int(st.get("version"), 0) + 1
    conn.execute("INSERT OR REPLACE INTO initiative_state (id, state_json) VALUES (1, ?)", (json.dumps(st),))
    conn.commit()


def _sort_key(c: Dict[str, Any]):
    init = c.get("init")
    return (
        0 if init is not None else 1,           # rolled first
        -(_int(init, 0)),                         # highest initiative first
        -_int(c.get("init_mod"), 0),              # tie-break: higher bonus
        0 if c.get("kind") == "pc" else 1,        # tie-break: PCs win ties
        c.get("name", "").lower(),
    )


def _resolve(c: Dict[str, Any]) -> Dict[str, Any]:
    """Overlay live values (name, health, defense) from the linked sheet or entity."""
    out = dict(c)
    if c.get("kind") == "pc":
        summ = _sheet_summary(c["system"], c["ref_id"])
        if summ:
            out.update({k: summ[k] for k in ("name", "health", "defense", "portrait_url", "subtitle")})
            for k in ("mana", "ai_favor", "dying_rounds"):
                if k in summ:
                    out[k] = summ[k]
        else:
            out["missing"] = True
    elif c.get("kind") == "entity":
        ent = _load_entity(c["ref_id"])
        if ent:
            summ = _entity_summary(c["system"], ent)
            out.update({k: summ[k] for k in ("name", "health", "defense", "subtitle")})
            if summ.get("status") == "Dead":
                out["out"] = True
        else:
            out["missing"] = True
    return out


def get_state() -> Dict[str, Any]:
    conn = _conn()
    try:
        st = _load_state(conn)
    finally:
        conn.close()
    st.setdefault("system", "dcc")
    st.setdefault("phase", 1)
    st["combatants"] = [_resolve(c) for c in st.get("combatants", [])]
    if st["system"] == "dcc":
        crawlers = sum(1 for c in st["combatants"] if c["kind"] == "pc")
        for c in st["combatants"]:
            c["actions_max"] = _dcc_action_budget(c, crawlers)
            h = c.get("health") or {}
            c["at_zero"] = h.get("type") == "hb" and _int(h.get("damaged"), 0) >= _int(h.get("slots"), 10)
        st["phase_name"] = DCC_PHASES[max(1, min(5, _int(st.get("phase"), 1))) - 1]
    return st


def _new_combatant(kind: str, system: str, ref_id: str, name: str, init_mod: int, **extra) -> Dict[str, Any]:
    c = {
        "cid": uuid.uuid4().hex[:10],
        "kind": kind,
        "system": system,
        "ref_id": ref_id,
        "name": name,
        "init": None,
        "init_mod": init_mod,
        "out": False,
        "conditions": "",
    }
    c.update(extra)
    return c


def _write_health(c: Dict[str, Any], hp: Optional[int] = None, hb_damaged: Optional[int] = None) -> None:
    if c["kind"] == "pc":
        if hb_damaged is not None:
            set_sheet_hb_lost(c["system"], c["ref_id"], hb_damaged)
        elif hp is not None:
            set_sheet_hp(c["system"], c["ref_id"], hp)
    elif c["kind"] == "entity":
        if hb_damaged is not None:
            campaign_engine.update_entity_live(c["ref_id"], {"hb_damaged_slots": hb_damaged})
        elif hp is not None:
            campaign_engine.update_entity_live(c["ref_id"], {"hp_current": hp})
    elif c["kind"] == "custom":
        h = c.setdefault("health", {"type": "hp", "cur": 0, "max": 0})
        if hb_damaged is not None and h.get("type") == "hb":
            h["damaged"] = max(0, min(_int(h.get("slots"), 10), hb_damaged))
        elif hp is not None:
            h["cur"] = max(0, min(h.get("max") or hp, hp))


def apply_action(body: Dict[str, Any]) -> Dict[str, Any]:
    action = body.get("action", "")
    with _LOCK:
        conn = _conn()
        try:
            st = _load_state(conn)
            cs: List[Dict[str, Any]] = st.setdefault("combatants", [])
            by_id = {c["cid"]: c for c in cs}
            target = by_id.get(body.get("cid", ""))

            if action == "add_party":
                system = body.get("system", "dcc")
                have = {(c["kind"], c["ref_id"]) for c in cs}
                for m in list_party(system):
                    if not m["missing"] and ("pc", m["character_id"]) not in have:
                        cs.append(_new_combatant("pc", system, m["character_id"], m["name"], m["init_mod"]))

            elif action == "add_node":
                system = body.get("system", "dcc")
                node_id = body.get("node_id", "")
                have = {(c["kind"], c["ref_id"]) for c in cs}
                tree = campaign_engine.get_campaign_tree(system)
                for ent in tree.get("entities", []):
                    if ent.get("current_node_id") != node_id or ent.get("status") == "Dead":
                        continue
                    if ("entity", ent["id"]) in have:
                        continue
                    summ = _entity_summary(system, ent)
                    cs.append(_new_combatant("entity", system, ent["id"], summ["name"], summ["init_mod"],
                                             rank=_mob_rank(ent)))

            elif action == "add_custom":
                name = str(body.get("name") or "").strip()[:60]
                if not name:
                    return {"ok": False, "error": "Give the combatant a name."}
                if st.get("system", "dcc") == "dcc":
                    # DCC mob: Health Bar slots = Level (max 10) for Mobs; Evade DC = 10 + DEX + Floor (p270-271)
                    slots = max(1, _int(body.get("hb_slots"), 3))
                    cs.append(_new_combatant(
                        "custom", "dcc", "", name, 0,
                        health={"type": "hb", "damaged": 0, "slots": slots},
                        defense=[{"label": "Evade DC", "value": _int(body.get("ac"), 0)}] if str(body.get("ac", "")).strip() else [],
                        rank=body.get("rank") if body.get("rank") in ("mob", "elite", "boss") else "mob",
                    ))
                else:
                    hp_max = max(0, _int(body.get("hp_max"), 0))
                    cs.append(_new_combatant(
                        "custom", st.get("system", ""), "", name, _int(body.get("init_mod"), 0),
                        health={"type": "hp", "cur": hp_max, "max": hp_max},
                        defense=[{"label": "AC", "value": _int(body.get("ac"), 0)}] if str(body.get("ac", "")).strip() else [],
                    ))

            elif action == "remove" and target:
                if st.get("turn_cid") == target["cid"]:
                    _advance(st, 1)
                    if st.get("turn_cid") == target["cid"]:
                        st["turn_cid"] = None
                cs.remove(target)

            elif action == "clear":
                st = _empty_state(st.get("system", "dcc")) | {"version": st.get("version", 0)}

            elif action == "set_system":
                system = body.get("value", "dcc")
                if system in SYSTEMS and system != st.get("system"):
                    # An encounter belongs to one game; switching systems starts a fresh one.
                    st = _empty_state(system) | {"version": st.get("version", 0)}

            # ---- DCC five-phase round (rulebook p80-86) ----
            elif action == "phase_next":
                if _int(st.get("round"), 0) == 0:
                    st["round"], st["phase"] = 1, 1
                elif _int(st.get("phase"), 1) >= 5:
                    # Clean Up finished: new round, actions reset, Dying countdowns tick (p86, p94)
                    st["round"] = _int(st.get("round"), 1) + 1
                    st["phase"] = 1
                    for c in cs:
                        c["actions_used"] = 0
                        c["favor_action"] = False
                        if c.get("dying_left") is not None:
                            c["dying_left"] = max(0, _int(c["dying_left"], 0) - 1)
                else:
                    st["phase"] = _int(st.get("phase"), 1) + 1

            elif action == "phase_set":
                st["phase"] = max(1, min(5, _int(body.get("value"), 1)))
                st["round"] = max(1, _int(st.get("round"), 1))

            elif action == "use_action" and target:
                target["actions_used"] = max(0, _int(target.get("actions_used"), 0) + _int(body.get("delta"), 1))

            elif action == "favor_action" and target and target["kind"] == "pc":
                # Spend (or refund) 1 AI Favor for an extra non-Attack Action this round (p61)
                sheet = _load_sheet(target["system"], target["ref_id"])
                if sheet is not None:
                    fav = _int(sheet.get("ai_favor"), 0)
                    if not target.get("favor_action"):
                        if fav <= 0:
                            return {"ok": False, "error": f"{sheet.get('name', 'This crawler')} has no AI Favor to spend."}
                        sheet["ai_favor"] = str(fav - 1)
                        target["favor_action"] = True
                    else:
                        sheet["ai_favor"] = str(fav + 1)
                        target["favor_action"] = False
                    ENGINES[target["system"]].save_character(sheet)

            elif action == "set_rank" and target:
                if body.get("value") in ("mob", "elite", "boss"):
                    target["rank"] = body["value"]

            elif action == "dying" and target:
                target["dying_left"] = max(0, _int(target.get("dying_left"), 0) + _int(body.get("delta"), -1))

            elif action == "set_init" and target:
                raw = body.get("value")
                target["init"] = None if raw in (None, "") else _int(raw, 0)

            elif action == "set_mod" and target:
                target["init_mod"] = _int(body.get("value"), 0)

            elif action == "roll":
                which = body.get("which", "unrolled")
                for c in cs:
                    if which == "npcs" and c["kind"] == "pc":
                        continue
                    if which == "unrolled" and c.get("init") is not None:
                        continue
                    c["init"] = random.randint(1, 20) + _int(c.get("init_mod"), 0)
                cs.sort(key=_sort_key)

            elif action == "sort":
                cs.sort(key=_sort_key)

            elif action == "start":
                cs.sort(key=_sort_key)
                st["round"] = 1
                active = [c for c in cs if not c.get("out")]
                st["turn_cid"] = active[0]["cid"] if active else None

            elif action == "next":
                _advance(st, 1)

            elif action == "prev":
                _advance(st, -1)

            elif action == "set_turn" and target:
                st["turn_cid"] = target["cid"]
                st["round"] = max(1, _int(st.get("round"), 1))

            elif action == "toggle_out" and target:
                target["out"] = not target.get("out")

            elif action == "conditions" and target:
                target["conditions"] = str(body.get("value") or "")[:120]

            elif action == "hp" and target:
                live = _resolve(target)
                h = live.get("health") or {}
                if h.get("type") == "hb":
                    slots = _int(h.get("slots"), 10)
                    was = _int(h.get("damaged"), 0)
                    dmg = _int(body["value"], was) if "value" in body else was + _int(body.get("delta"), 0)
                    dmg = max(0, min(slots, dmg))
                    _write_health(target, hb_damaged=dmg)
                    if target["kind"] == "pc":
                        # Dying (p94): starts at 0%, lasts CON-mod rounds, and each hit while Dying costs a round.
                        if dmg >= slots and was < slots:
                            target["dying_left"] = max(1, _int(live.get("dying_rounds"), 1))
                        elif dmg >= slots and _int(body.get("delta"), 0) > 0:
                            target["dying_left"] = max(0, _int(target.get("dying_left"), 0) - 1)
                        elif dmg < slots:
                            target.pop("dying_left", None)
                else:
                    cur = _int(h.get("cur"), 0)
                    new = _int(body["value"], cur) if "value" in body else cur + _int(body.get("delta"), 0)
                    _write_health(target, hp=max(0, new))

            elif action == "move":
                # reorder within same initiative (manual tie-break)
                if target:
                    i = cs.index(target)
                    j = i + (1 if _int(body.get("delta"), 0) > 0 else -1)
                    if 0 <= j < len(cs):
                        cs[i], cs[j] = cs[j], cs[i]

            else:
                return {"ok": False, "error": f"Unknown or invalid tracker action: {action}"}

            _save_state(conn, st)
        finally:
            conn.close()
    return {"ok": True, "state": get_state()}


def _advance(st: Dict[str, Any], step: int) -> None:
    cs = st.get("combatants", [])
    order = [c["cid"] for c in cs if not c.get("out")]
    if not order:
        st["turn_cid"] = None
        return
    cur = st.get("turn_cid")
    if cur not in order:
        st["turn_cid"] = order[0]
        st["round"] = max(1, _int(st.get("round"), 1))
        return
    i = order.index(cur) + step
    rnd = max(1, _int(st.get("round"), 1))
    if i >= len(order):
        i, rnd = 0, rnd + 1
    elif i < 0:
        if rnd > 1:
            i, rnd = len(order) - 1, rnd - 1
        else:
            i = 0
    st["turn_cid"] = order[i]
    st["round"] = rnd

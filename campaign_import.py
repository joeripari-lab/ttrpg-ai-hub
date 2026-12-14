"""
Campaign Import Format v1: a plain-Markdown layout the app reads directly (no AI).

    <!-- TTRPG-HUB-IMPORT v1 -->
    # FLOOR: <name>          key: value lines below each heading
    ## NODE: <name>
    ### BEAT <n>: <title>
    ### ENTITY: <name>       (or #### ENTITY under a BEAT to tie it to that beat)

Multi-line values use `key: |` followed by indented lines. Lists (attacks) use `- ` lines.
`TBD` marks a value that's still missing. `<!-- suggested -->` marks a value an LLM filled in.

The same checklist (GAP_RULES) drives the copy-paste LLM prompt, the import preview and
the "needs info" badges in the Campaign Organizer, so all three always agree.
"""
import re
from typing import Any, Dict, List, Optional, Tuple

import campaign_dcc
import floor_generator

FORMAT_MARKER = "TTRPG-HUB-IMPORT"
FORMAT_VERSION = 1
SYSTEM_LABELS = {"dcc": "Dungeon Crawler Carl", "dnd5e": "D&D 5e", "sw5e": "Star Wars 5e (SW5e)"}
MISSING_VALUES = {"", "tbd", "?", "??", "unknown", "n/a", "none yet", "todo", "-"}

# ----------------------------------------------------------------------------
# Field reference (canonical key -> aliases) per heading kind
# ----------------------------------------------------------------------------
FIELDS: Dict[str, Dict[str, List[str]]] = {
    "floor": {
        "system": [], "floor": ["floor_number"], "type": ["hub_type"],
        "timer_hours": ["timer", "collapse_timer", "collapse_timer_hours"],
        "faction": ["controlling_faction"], "boss": ["boss_name"], "summary": ["summary_md", "overview"],
    },
    "node": {
        "type": ["node_type"], "marker": ["minimap_marker"], "description": ["description_md", "desc"],
        "hazards": ["environmental_hazards", "hazard"], "props": ["map_props"],
        "map_prompt": ["projector_map_prompt", "battlemap_prompt"],
    },
    "beat": {
        "type": ["beat_type"], "order": ["sequence_order", "sequence"], "session": ["session_number"],
        "loot_tier": ["loot", "loot_reward_tier", "reward_tier"], "read_aloud": ["ai_announcement", "announcement", "boxed_text"],
        "gm_notes": ["notes", "gm_notes_md"], "props": ["map_props"],
    },
    "entity": {
        "category": ["entity_category", "rank"], "count": ["quantity", "number"], "beat": [],
        "race": ["race_or_type", "species", "creature_type"], "role": ["class_or_role", "class"],
        "level": [], "disposition": [], "stats": ["abilities", "ability_scores"],
        "hb": ["health_bar", "hb_slots"], "dr": ["damage_reduction"], "evade": [],
        "attacks": ["actions"], "cr": ["challenge"], "ac": ["armor_class"], "hp": ["hp_max", "hit_points"],
        "speed": [], "sponsor": ["sponsor_or_deity", "deity"], "personality": [], "catchphrase": [],
        "quest_hook": ["hook"], "loot": ["drops"], "notes": ["tactics", "mechanics", "description"],
    },
}
_ALIAS: Dict[str, Dict[str, str]] = {
    kind: {**{k: k for k in f}, **{a: k for k, al in f.items() for a in al}} for kind, f in FIELDS.items()
}

ENEMY_WORDS = ("mob", "elite", "boss", "rival", "monster", "enemy", "minion")
DCC_CATEGORIES = ["Mob", "Elite", "Boss", "NPC", "Merchant", "Bopca", "Rival Crawler"]
RULESET_CATEGORIES = ["Mob", "Elite", "Boss", "Ally NPC", "Merchant", "Rival Party"]
BEAT_TYPES = ["Exploration", "Social", "Combat", "Puzzle", "Hazard", "Quest", "Boss", "Loot", "Downtime"]

# What each item needs. "required" blocks nothing but is called out first; "recommended" is softer.
GAP_RULES: Dict[str, Dict[str, Any]] = {
    "floor": {"required": ["name", "floor", "system"], "recommended": ["timer_hours", "boss", "faction", "summary"]},
    "node": {"required": ["type", "description"], "recommended": ["hazards", "marker"], "recommended_dcc": ["props"]},
    "beat": {"required": ["type", "read_aloud|gm_notes"], "recommended": ["loot_tier"], "recommended_dcc": []},
    "enemy_dcc": {"required": ["level", "hb", "dr", "attacks"], "recommended": ["loot"]},
    "enemy_5e": {"required": ["cr", "ac", "hp", "attacks"], "recommended": ["stats", "notes"]},
    "npc": {"required": ["role"], "recommended": ["personality", "catchphrase", "quest_hook"]},
    "boss": {"recommended": ["notes"]},
}
FIELD_LABELS = {
    "name": "name", "floor": "floor number", "system": "system", "timer_hours": "collapse timer",
    "boss": "boss", "faction": "controlling faction", "summary": "summary", "type": "type",
    "description": "description", "hazards": "hazards", "marker": "map marker", "props": "map props",
    "read_aloud|gm_notes": "read-aloud text or GM notes", "loot_tier": "loot tier", "level": "level",
    "hb": "Health Bar", "dr": "DR", "attacks": "attacks", "loot": "loot", "cr": "CR", "ac": "AC",
    "hp": "HP", "stats": "ability scores", "notes": "tactics / special mechanics", "role": "role",
    "personality": "personality", "catchphrase": "catchphrase", "quest_hook": "quest hook",
}


def _is_missing(v: Any) -> bool:
    if v is None:
        return True
    if isinstance(v, (list, dict)):
        return len(v) == 0
    return str(v).strip().lower() in MISSING_VALUES


def is_enemy(category: str) -> bool:
    c = (category or "").lower()
    return any(w in c for w in ENEMY_WORDS)


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def _slug(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", (text or "").strip()).strip("_").lower()


# ----------------------------------------------------------------------------
# Props
# ----------------------------------------------------------------------------
def prop_catalog() -> List[Dict[str, Any]]:
    out = []
    for sku, spec in floor_generator.TILE_CATALOG.items():
        if spec.get("category") != "prop":
            continue
        short = re.sub(r"^prop_\d+x\d+_", "", sku)
        out.append({"sku": sku, "short": short, "label": spec.get("label", sku),
                    "size": f'{spec.get("gx")}x{spec.get("gy")}', "pool": floor_generator.PROP_INVENTORY.get(sku, 0),
                    "mechanics": spec.get("mechanics", "")})
    return out


def _prop_alias_map() -> Dict[str, str]:
    m: Dict[str, str] = {}
    for p in prop_catalog():
        for name in (p["sku"], p["short"], p["label"]):
            m[_norm(name)] = p["sku"]
    return m


def parse_props(text: str) -> Tuple[Dict[str, int], List[str]]:
    """'trash_compactor x2, solvent barrels x3' -> ({sku: n}, [unknown names])."""
    aliases = _prop_alias_map()
    found: Dict[str, int] = {}
    unknown: List[str] = []
    for raw in re.split(r"[,;\n]", text or ""):
        item = raw.strip().strip("-*").strip()
        if _is_missing(item):
            continue
        n = 1
        m = re.match(r"^(\d+)\s*[x×]\s*(.+)$", item, re.I) or re.match(r"^(\d+)\s+(.+)$", item)
        if m:
            n, item = int(m.group(1)), m.group(2)
        else:
            m = re.match(r"^(.+?)\s*(?:[x×]\s*(\d+)|\((\d+)\))$", item, re.I)
            if m:
                item, n = m.group(1), int(m.group(2) or m.group(3))
        key = _norm(item)
        sku = aliases.get(key)
        if not sku:
            hits = {s for a, s in aliases.items() if key and (key in a or a in key) and len(key) >= 4}
            sku = hits.pop() if len(hits) == 1 else None
        if sku:
            found[sku] = min(20, found.get(sku, 0) + max(0, n))
        else:
            unknown.append(item)
    return found, unknown


# ----------------------------------------------------------------------------
# Parsing
# ----------------------------------------------------------------------------
_HEADING = re.compile(r"^(#{1,4})\s*(FLOOR|NODE|BEAT|ENTITY)\b\s*(\d+)?\s*[:.\-–—]?\s*(.*?)\s*#*\s*$", re.I)
_KEYLINE = re.compile(r"^(?:[-*]\s+)?\**([A-Za-z][A-Za-z0-9_ ]{0,30}?)\**\s*:\s*\**\s*(.*)$")
_COMMENT = re.compile(r"<!--(.*?)-->", re.S)


def looks_like_import_format(text: str) -> bool:
    t = text or ""
    return FORMAT_MARKER in t or bool(re.search(r"^#\s*FLOOR\s*[:\-]", t, re.M | re.I))


def extract_import_block(text: str) -> str:
    """LLM replies wrap the file in ```markdown fences with a report around it: keep just the file.
    The file runs from the marker line to the first closing fence at column 0 (fences inside
    indented `key: |` text are part of the file)."""
    t = (text or "").replace("\r\n", "\n")
    i = t.find(FORMAT_MARKER)
    if i >= 0:
        start = t.rfind("\n", 0, i) + 1
        m = re.search(r"^```\s*$", t[start:], re.M)
        return t[start:start + m.start()] if m else t[start:]
    fences = re.findall(r"```[a-zA-Z]*\n(.*?)```", t, re.S)
    for body in fences:
        if looks_like_import_format(body):
            return body
    return t


def _new_item(kind: str, title: str, num: Optional[int], line: int) -> Dict[str, Any]:
    return {"kind": kind, "title": title.strip(), "num": num, "line": line, "fields": {},
            "suggested": [], "unknown": [], "loose": [], "children": []}


def _split_pipes(value: str) -> List[Tuple[str, str]]:
    parts = re.split(r"\s\|\s(?=[A-Za-z][A-Za-z0-9_ ]{0,30}:)", value)
    return [(p.split(":", 1)[0].strip(), p.split(":", 1)[1].strip()) for p in parts[1:] if ":" in p]


def parse(text: str) -> Dict[str, Any]:
    """Parse an import file into floors -> nodes -> beats/entities, keeping line numbers for messages."""
    body = extract_import_block(text)
    lines = body.replace("\r\n", "\n").split("\n")
    floors: List[Dict[str, Any]] = []
    problems: List[str] = []
    cur: Dict[str, Optional[Dict[str, Any]]] = {"floor": None, "node": None, "beat": None, "item": None}
    block_key: Optional[str] = None
    block_lines: List[str] = []
    list_key: Optional[str] = None

    def flush_block():
        nonlocal block_key, block_lines
        item = cur["item"]
        if block_key and item is not None:
            txt = "\n".join(block_lines)
            # dedent
            ind = min((len(l) - len(l.lstrip()) for l in block_lines if l.strip()), default=0)
            txt = "\n".join(l[ind:] for l in block_lines).strip("\n")
            item["fields"][block_key] = txt
        block_key, block_lines = None, []

    for idx, raw_line in enumerate(lines, start=1):
        line = raw_line.rstrip()
        # comments: note "suggested" markers, then drop the comment
        comments = _COMMENT.findall(line)
        if comments:
            line = _COMMENT.sub("", line).rstrip()
            if not line.strip():
                if FORMAT_MARKER in " ".join(comments):
                    continue
        suggested = any("suggest" in c.lower() for c in comments)
        if line.startswith("```") and not block_key:
            continue  # stray fence outside a text block

        h = _HEADING.match(line) if not (block_key and line.startswith((" ", "\t"))) else None
        if h:
            flush_block()
            list_key = None
            kind = h.group(2).lower()
            num = int(h.group(3)) if h.group(3) else None
            title = h.group(4) or ""
            depth = len(h.group(1))
            it = _new_item(kind, title, num, idx)
            if kind == "floor":
                floors.append(it)
                cur.update(floor=it, node=None, beat=None, item=it)
            elif kind == "node":
                if not cur["floor"]:
                    problems.append(f"Line {idx}: NODE \"{title}\" isn't under a FLOOR heading.")
                    floors.append(_new_item("floor", "", None, idx))
                    cur["floor"] = floors[-1]
                cur["floor"]["children"].append(it)
                cur.update(node=it, beat=None, item=it)
            elif kind == "beat":
                if not cur["node"]:
                    problems.append(f"Line {idx}: BEAT \"{title}\" isn't under a NODE heading, so it was skipped.")
                    cur.update(item=None)
                    continue
                cur["node"]["children"].append(it)
                cur.update(beat=it, item=it)
            else:  # entity
                if not cur["node"]:
                    problems.append(f"Line {idx}: ENTITY \"{title}\" isn't under a NODE heading, so it was skipped.")
                    cur.update(item=None)
                    continue
                if depth >= 4 and cur["beat"] is not None:
                    it["fields"]["beat"] = cur["beat"]["title"]
                    it["_beat_from_heading"] = True
                cur["node"]["children"].append(it)
                cur.update(item=it)
            if suggested:
                it["suggested"].append("name")
            continue

        item = cur["item"]
        if item is None:
            continue

        # inside a `key: |` block
        if block_key:
            if not line.strip() or line.startswith((" ", "\t")):
                block_lines.append(line)
                if suggested and block_key not in item["suggested"]:
                    item["suggested"].append(block_key)
                continue
            flush_block()

        if not line.strip():
            list_key = None
            continue

        # list items under the last list key (attacks, loot...)
        if list_key and re.match(r"^\s*[-*]\s+", line):
            val = re.sub(r"^\s*[-*]\s+", "", line).strip()
            item["fields"].setdefault(list_key, [])
            if isinstance(item["fields"][list_key], list):
                item["fields"][list_key].append(val)
            if suggested and list_key not in item["suggested"]:
                item["suggested"].append(list_key)
            continue

        m = _KEYLINE.match(line.strip())
        key = None
        if m:
            key = _ALIAS[item["kind"]].get(m.group(1).strip().lower().replace(" ", "_"))
        if m and key:
            val = re.sub(r"\s{2,}#\s.*$", "", m.group(2)).strip()
            pairs = [(key, val)]
            extra = _split_pipes(f"{key}: {val}")
            if extra:
                pairs = [(key, re.split(r"\s\|\s(?=[A-Za-z][A-Za-z0-9_ ]{0,30}:)", val)[0].strip())]
                for k2, v2 in extra:
                    ck = _ALIAS[item["kind"]].get(k2.lower().replace(" ", "_"))
                    if ck:
                        pairs.append((ck, v2))
                    else:
                        item["unknown"].append((k2, v2))
            list_key = None
            for k, v in pairs:
                if v == "|" or v == ">":
                    block_key, block_lines = k, []
                elif v == "" and k in ("attacks", "loot", "props", "stats"):
                    list_key = k
                    item["fields"][k] = []
                else:
                    item["fields"][k] = v
                if suggested and k not in item["suggested"]:
                    item["suggested"].append(k)
            continue
        if m and not key and re.match(r"^[a-z][a-z0-9_]*$", m.group(1).strip().lower().replace(" ", "_")) and len(m.group(1)) <= 24:
            item["unknown"].append((m.group(1).strip(), m.group(2).strip()))
            continue
        item["loose"].append(line.strip())
    flush_block()
    return {"floors": floors, "problems": problems}


# ----------------------------------------------------------------------------
# Value conversion
# ----------------------------------------------------------------------------
def _int(v: Any, default: Optional[int] = None) -> Optional[int]:
    m = re.search(r"-?\d+", str(v or ""))
    return int(m.group(0)) if m else default


def _text(v: Any) -> str:
    if isinstance(v, list):
        return "\n".join(f"- {x}" for x in v)
    return "" if _is_missing(v) else str(v).strip()


def parse_stats(v: Any) -> Dict[str, int]:
    txt = " ".join(v) if isinstance(v, list) else str(v or "")
    return {k.upper(): int(n) for k, n in re.findall(r"\b(STR|DEX|CON|INT|WIS|CHA)\b\s*[:=]?\s*(\d+)", txt, re.I)}


def parse_hb(v: Any) -> Tuple[Optional[int], Optional[int]]:
    """DCC Health Bar: '[2][2]' -> (2 slots, 2 each); '3 slots x 2' -> (3, 2); '4' -> (4, None)."""
    txt = str(v or "")
    boxes = re.findall(r"\[(\d+)\]", txt)
    if boxes:
        return len(boxes), int(boxes[0])
    m = re.search(r"(\d+)\s*(?:slots?)?\s*[x×]\s*(\d+)", txt, re.I)
    if m:
        return int(m.group(1)), int(m.group(2))
    n = _int(txt)
    return (n, None) if n else (None, None)


def _f_value(v: str, f: int) -> Optional[int]:
    """'12+F' -> 12 + F; '13' -> 13."""
    m = re.search(r"(-?\d+)\s*(\+\s*F)?", str(v or ""), re.I)
    if not m:
        return None
    return int(m.group(1)) + (f if m.group(2) else 0)


def parse_attack(line: str, system: str, f: int) -> Optional[Dict[str, Any]]:
    """'Name | 11+F | 1d4+1 Slashing | effects'  or book style 'Name: 11+F to hit, 1d4+1 Slashing, 5ft range'."""
    s = (line or "").strip()
    if _is_missing(s):
        return None
    if "|" in s:
        parts = [p.strip() for p in s.split("|")]
        name, hit, dmg, eff = (parts + ["", "", "", ""])[:4]
        if len(parts) > 4:
            eff = " | ".join(parts[3:])
    else:
        name, _, rest = s.partition(":")
        if not rest:
            return {"name": s, "raw": s}
        hm = re.search(r"([+-]?\d+\s*(?:\+\s*F)?)\s*to\s*hit", rest, re.I)
        dm = re.search(r"\b\d+d\d+(?:\s*[+-]\s*\d+)?(?:\s+[A-Za-z]+)?", rest)
        hit = hm.group(1) if hm else ""
        dmg = dm.group(0) if dm else ""
        eff = rest
        for piece in (hm.group(0) if hm else "", dmg):
            if piece:
                eff = eff.replace(piece, "", 1)
        eff = re.sub(r"^[\s,;]+|[\s,;]+$", "", re.sub(r"\s*,\s*,\s*", ", ", eff))
    act: Dict[str, Any] = {"name": name.strip(), "damage": dmg.strip(), "effects": eff.strip(), "raw": s}
    if system == "dcc":
        td = _f_value(hit, f)
        if td is not None:
            act["target_dc"] = td
    elif hit.strip():
        act["atk"] = hit.strip() if hit.strip().startswith(("+", "-")) else f"+{hit.strip()}"
    return act


# ----------------------------------------------------------------------------
# Gap checking (shared by the preview and the Organizer badges)
# ----------------------------------------------------------------------------
def _check(fields: Dict[str, Any], keys: List[str]) -> List[str]:
    out = []
    for k in keys:
        alts = k.split("|")
        if all(_is_missing(fields.get(a)) for a in alts):
            out.append(FIELD_LABELS.get(k, k))
    return out


def item_gaps(kind: str, fields: Dict[str, Any], system: str) -> Dict[str, List[str]]:
    dcc = system == "dcc"
    if kind == "floor":
        r = GAP_RULES["floor"]
        return {"required": _check(fields, r["required"]), "recommended": _check(fields, r["recommended"])}
    if kind == "node":
        r = GAP_RULES["node"]
        rec = r["recommended"] + (r["recommended_dcc"] if dcc else [])
        return {"required": _check(fields, r["required"]), "recommended": _check(fields, rec)}
    if kind == "beat":
        r = GAP_RULES["beat"]
        rec = r["recommended"] + (r["recommended_dcc"] if dcc else [])
        return {"required": _check(fields, r["required"]), "recommended": _check(fields, rec)}
    # entity
    cat = str(fields.get("category") or "")
    if is_enemy(cat):
        r = GAP_RULES["enemy_dcc" if dcc else "enemy_5e"]
        req, rec = _check(fields, r["required"]), _check(fields, r["recommended"])
        if "boss" in cat.lower():
            rec += [x for x in _check(fields, GAP_RULES["boss"]["recommended"]) if x not in rec]
        return {"required": req, "recommended": rec}
    r = GAP_RULES["npc"]
    req = (["category"] if _is_missing(cat) else []) + _check(fields, r["required"])
    return {"required": req, "recommended": _check(fields, r["recommended"])}


def floor_structure_gaps(system: str, floor_number: Optional[int], nodes: List[Dict[str, Any]],
                         beats: List[Dict[str, Any]], entities: List[Dict[str, Any]], boss_field: str = "") -> Dict[str, List[str]]:
    """DCC floor checks: a saferoom, a stairwell, a boss room (and a Tutorial Guild on Floor 1)."""
    if system != "dcc":
        return {"required": [], "recommended": []}

    def blob(d: Dict[str, Any]) -> str:
        return " ".join(str(v) for v in d.values() if isinstance(v, (str, int))).lower() + " " + \
            " ".join(str(k) for k in (d.get("map_props") or {}).keys()).lower()

    node_text = [blob(n) for n in nodes]
    all_text = " ".join(node_text + [blob(b) for b in beats])
    req = []
    if not any("safe" in t for t in node_text):
        req.append("a saferoom node")
    if "stair" not in all_text:
        req.append("a stairwell location")
    has_boss = any("boss" in str(e.get("category") or e.get("entity_category") or "").lower() for e in entities) \
        or any("boss" in str(n.get("type") or n.get("node_type") or "").lower() for n in nodes)
    if not has_boss:
        req.append("a boss room (a node with a Boss)")
    rec = []
    if (floor_number or 1) == 1 and not any(w in all_text for w in ("guild", "kiosk")):
        rec.append("a Tutorial Guild or kiosk location")
    return {"required": req, "recommended": rec}


# ----------------------------------------------------------------------------
# Preview (parse + validate + gap report), and conversion to app records
# ----------------------------------------------------------------------------
def build_plan(text: str, system: str) -> Dict[str, Any]:
    sys_key = system if system in SYSTEM_LABELS else "dcc"
    structured = looks_like_import_format(extract_import_block(text))
    parsed = parse(text)
    errors: List[str] = []
    problems: List[str] = list(parsed["problems"])
    gaps_req: List[Dict[str, Any]] = []
    gaps_rec: List[Dict[str, Any]] = []
    suggested_count = 0
    floors_out: List[Dict[str, Any]] = []
    counts = {"floors": 0, "nodes": 0, "beats": 0, "entities": 0}
    npc_homes: Dict[str, List[str]] = {}

    if not parsed["floors"]:
        errors.append("No `# FLOOR:` heading found, so this isn't in the import format.")

    seen_floors = set()
    for fl in parsed["floors"]:
        ff = fl["fields"]
        if _is_missing(ff.get("floor")) and fl["num"]:
            ff["floor"] = str(fl["num"])
        fname = fl["title"] or (f"Floor {ff.get('floor')}" if not _is_missing(ff.get("floor")) else "")
        ffields = dict(ff, name=fname)
        fsys = str(ff.get("system") or "").strip().lower().replace("&", "").replace(" ", "")
        fsys = {"dnd": "dnd5e", "d&d5e": "dnd5e", "5e": "dnd5e", "starwars5e": "sw5e"}.get(fsys, fsys)
        if fsys and fsys not in MISSING_VALUES and fsys in SYSTEM_LABELS and fsys != sys_key:
            errors.append(f"\"{fname}\" is marked `system: {fsys}` but the Organizer is on "
                          f"{SYSTEM_LABELS[sys_key]}. Switch the Organizer to {SYSTEM_LABELS[fsys]} first.")
        if not fsys or fsys in MISSING_VALUES:
            ffields["system"] = sys_key  # the Organizer's system fills it in
        if _norm(fname) in seen_floors:
            problems.append(f"Floor \"{fname}\" appears twice in the file.")
        seen_floors.add(_norm(fname))
        f_num = _int(ff.get("floor"), 1) or 1
        floor_rec = {
            "name": fname or "Unnamed Floor", "floor_number": f_num, "line": fl["line"],
            "hub": {
                "name": fname or "Unnamed Floor", "floor_number": f_num, "campaign_system": sys_key,
                "hub_type": _text(ff.get("type")) or "Floor",
                "collapse_timer_hours": _int(ff.get("timer_hours"), 0) or 0,
                "controlling_faction": _text(ff.get("faction")), "boss_name": _text(ff.get("boss")),
                "summary_md": _join(_text(ff.get("summary")), _extra_text(fl)),
            },
            "nodes": [],
        }
        counts["floors"] += 1
        g = item_gaps("floor", ffields, sys_key)
        _collect(g, f"Floor \"{fname or '?'}\"", gaps_req, gaps_rec)
        suggested_count += len(fl["suggested"])
        _note_unknown(fl, f"Floor \"{fname}\"", problems)

        all_nodes, all_beats, all_ents = [], [], []
        seen_nodes = set()
        for nd in fl["children"]:
            nf = dict(nd["fields"], name=nd["title"])
            where_n = f"{fname} › {nd['title'] or '?'}"
            if _norm(nd["title"]) in seen_nodes:
                problems.append(f"Node \"{nd['title']}\" appears twice on {fname}.")
            seen_nodes.add(_norm(nd["title"]))
            props, unknown_props = parse_props(_text(nf.get("props")) if not isinstance(nf.get("props"), list) else ", ".join(nf["props"]))
            for up in unknown_props:
                problems.append(f"{where_n}: unknown prop \"{up}\". Use a name from the prop list.")
            if props and sys_key != "dcc":
                problems.append(f"{where_n}: map props are only placed on DCC floor maps.")
            node_rec = {
                "name": nd["title"] or "Unnamed Node", "line": nd["line"],
                "node": {
                    "name": nd["title"] or "Unnamed Node", "node_type": _text(nf.get("type")),
                    "minimap_marker": _text(nf.get("marker")) or "White Dot",
                    "description_md": _join(_text(nf.get("description")), _extra_text(nd)),
                    "environmental_hazards": _text(nf.get("hazards")),
                    "projector_map_prompt": _text(nf.get("map_prompt")),
                },
                "props": props if not _is_missing(nf.get("props")) else None,
                "beats": [], "entities": [],
            }
            counts["nodes"] += 1
            _collect(item_gaps("node", nf, sys_key), where_n, gaps_req, gaps_rec)
            suggested_count += len(nd["suggested"])
            _note_unknown(nd, where_n, problems)
            all_nodes.append(dict(nf, map_props=props))

            beats = [c for c in nd["children"] if c["kind"] == "beat"]
            ents = [c for c in nd["children"] if c["kind"] == "entity"]
            order = 0
            seen_beats = set()
            for bt in beats:
                bf = dict(bt["fields"], title=bt["title"])
                where_b = f"{where_n} › Beat \"{bt['title'] or '?'}\""
                order = _int(bf.get("order"), None) or bt["num"] or (order + 1)
                if _norm(bt["title"]) in seen_beats:
                    problems.append(f"Beat \"{bt['title']}\" appears twice in {where_n}.")
                seen_beats.add(_norm(bt["title"]))
                bprops, bunk = parse_props(_text(bf.get("props")) if not isinstance(bf.get("props"), list) else ", ".join(bf["props"]))
                for up in bunk:
                    problems.append(f"{where_b}: unknown prop \"{up}\".")
                tier = _text(bf.get("loot_tier"))
                if sys_key == "dcc" and tier:
                    match = [t for t in campaign_dcc.LOOT_TIERS if t.lower() in tier.lower()]
                    tier = match[0] if match else tier
                node_rec["beats"].append({
                    "title": bt["title"] or f"Beat {order}", "line": bt["line"],
                    "beat": {
                        "title": bt["title"] or f"Beat {order}", "sequence_order": order,
                        "session_number": _int(bf.get("session"), None), "beat_type": _text(bf.get("type")),
                        "ai_announcement_md": _text(bf.get("read_aloud")),
                        "gm_notes_md": _join(_text(bf.get("gm_notes")), _extra_text(bt)),
                        "loot_reward_tier": tier,
                    },
                    "props": bprops if not _is_missing(bf.get("props")) else None,
                })
                counts["beats"] += 1
                _collect(item_gaps("beat", bf, sys_key), where_b, gaps_req, gaps_rec)
                suggested_count += len(bt["suggested"])
                _note_unknown(bt, where_b, problems)
                all_beats.append(bf)

            beat_titles = {_norm(b["title"]): b["title"] for b in node_rec["beats"]}
            beat_nums = {str(b["beat"]["sequence_order"]): b["title"] for b in node_rec["beats"]}
            seen_ents = set()
            for en in ents:
                ef = dict(en["fields"], name=en["title"])
                where_e = f"{where_n} › {en['title'] or '?'}"
                cat = _text(ef.get("category"))
                if _norm(en["title"]) in seen_ents:
                    problems.append(f"\"{en['title']}\" is listed twice in {where_n}. Use `count:` for groups.")
                seen_ents.add(_norm(en["title"]))
                beat_ref = _text(ef.get("beat"))
                beat_title = None
                if beat_ref:
                    beat_title = beat_titles.get(_norm(beat_ref)) or beat_nums.get(str(_int(beat_ref, -1)))
                    if not beat_title:
                        problems.append(f"{where_e}: `beat: {beat_ref}` doesn't match a beat in this node.")
                if not is_enemy(cat) and en["title"]:
                    npc_homes.setdefault(_norm(en["title"]), []).append(f"{fname} › {nd['title']}")
                count = max(1, min(20, _int(ef.get("count"), 1) or 1))
                ent_rec = _entity_record(en, ef, sys_key, f_num)
                node_rec["entities"].append({"name": en["title"], "count": count, "beat_title": beat_title,
                                             "line": en["line"], "entity": ent_rec})
                counts["entities"] += count
                eg = item_gaps("entity", ef, sys_key)
                _collect(eg, where_e, gaps_req, gaps_rec)
                ent_rec["character_sheet"]["import_missing"] = eg["required"]
                suggested_count += len(en["suggested"])
                _note_unknown(en, where_e, problems)
                all_ents.append(ef)
            for b in node_rec["beats"]:
                bt_type = (b["beat"]["beat_type"] or "").lower()
                if ("combat" in bt_type or "boss" in bt_type):
                    linked = [e for e in node_rec["entities"] if is_enemy(e["entity"]["entity_category"])
                              and (e["beat_title"] in (None, b["title"]))]
                    if not linked:
                        gaps_req.append({"where": f"{where_n} › Beat \"{b['title']}\"", "missing": ["at least one enemy"]})
            floor_rec["nodes"].append(node_rec)
        sg = floor_structure_gaps(sys_key, f_num, all_nodes, all_beats, all_ents, _text(ff.get("boss")))
        _collect(sg, f"Floor \"{fname}\" (structure)", gaps_req, gaps_rec)
        floors_out.append(floor_rec)

    for key, homes in npc_homes.items():
        if len(set(homes)) > 1:
            problems.append(f"The same NPC appears in more than one place: {', '.join(sorted(set(homes)))}.")

    return {
        "ok": not errors, "structured": structured, "system": sys_key, "errors": errors,
        "problems": problems, "gaps": {"required": gaps_req, "recommended": gaps_rec},
        "suggested_fields": suggested_count, "counts": counts, "floors": floors_out,
    }


def _collect(g: Dict[str, List[str]], where: str, req: List[Dict[str, Any]], rec: List[Dict[str, Any]]) -> None:
    if g.get("required"):
        req.append({"where": where, "missing": g["required"]})
    if g.get("recommended"):
        rec.append({"where": where, "missing": g["recommended"]})


def _note_unknown(item: Dict[str, Any], where: str, problems: List[str]) -> None:
    for k, _ in item["unknown"]:
        problems.append(f"{where}: unknown field `{k}:` (kept in the notes).")


def _extra_text(item: Dict[str, Any]) -> str:
    """Unknown fields and loose lines go into the notes so nothing in the file is lost."""
    parts = [f"{k}: {v}" for k, v in item["unknown"]] + item["loose"]
    return ("\n\n" + "\n".join(parts)) if parts else ""


def _join(base: str, extra: str) -> str:
    return (base + extra).strip()


def _entity_record(en: Dict[str, Any], ef: Dict[str, Any], sys_key: str, f_num: int) -> Dict[str, Any]:
    cat = _text(ef.get("category")) or ("Mob" if any(ef.get(k) for k in ("attacks", "hb", "cr")) else "NPC")
    level = _int(ef.get("level"), None)
    stats = parse_stats(ef.get("stats"))
    attacks_raw = ef.get("attacks")
    attack_lines = attacks_raw if isinstance(attacks_raw, list) else ([attacks_raw] if not _is_missing(attacks_raw) else [])
    actions = [a for a in (parse_attack(l, sys_key, f_num) for l in attack_lines) if a]
    sb: Dict[str, Any] = {}
    if stats:
        sb["stats"] = stats
    if actions:
        sb["actions"] = actions
    if sys_key == "dcc":
        slots, val = parse_hb(ef.get("hb"))
        if slots:
            sb["hb_slots"] = slots
        if val:
            sb["hb_slot_value"] = val
        dr = _int(ef.get("dr"), None)
        if dr is not None and not _is_missing(ef.get("dr")):
            sb["dr"] = dr
        ev = _f_value(_text(ef.get("evade")), f_num)
        if ev is not None:
            lvl = level or 1
            dex = stats.get("DEX", max(1, 3 + lvl // 2))
            sb["evade_buffs"] = ev - (10 + campaign_dcc.get_dcc_stat_mod(dex) + f_num)
    else:
        if not _is_missing(ef.get("ac")):
            sb["ac"] = _int(ef.get("ac"), None)
        if not _is_missing(ef.get("hp")):
            sb["hp_max"] = _int(ef.get("hp"), None)
        if not _is_missing(ef.get("cr")):
            cr = _text(ef.get("cr"))
            sb["cr"] = cr if cr.upper().startswith("CR") else f"CR {cr}"
        if not _is_missing(ef.get("speed")):
            sb["speed"] = _text(ef.get("speed"))
    sb = {k: v for k, v in sb.items() if v is not None}
    notes = _text(ef.get("notes")) + _extra_text(en)
    return {
        "name": en["title"] or "Unnamed", "entity_category": cat,
        "race_or_type": _text(ef.get("race")) or ("Humanoid" if sys_key != "dcc" else ""),
        "class_or_role": _text(ef.get("role")), "level": level or 1,
        "disposition": _text(ef.get("disposition")) or ("Hostile" if is_enemy(cat) else "Neutral"),
        "sponsor_or_deity": _text(ef.get("sponsor")), "stat_block": sb,
        "personality": _text(ef.get("personality")), "catchphrase": _text(ef.get("catchphrase")),
        "quest_hook": _text(ef.get("quest_hook")), "notes": notes.strip(),
        "character_sheet": {"loot": _text(ef.get("loot")), "attacks_text": attack_lines},
    }


# ----------------------------------------------------------------------------
# Writing to the campaign database
# ----------------------------------------------------------------------------
def apply_import(text: str, system: str, mode: str = "merge") -> Dict[str, Any]:
    """mode 'merge': add new items and update ones with the same names.
    mode 'replace': first remove the floors this file defines (their nodes, beats and entities)."""
    import campaign_engine as ce  # local import: campaign_engine imports this module for badges

    plan = build_plan(text, system)
    if not plan["ok"]:
        return {"ok": False, "error": " ".join(plan["errors"]), "plan": plan}
    sys_key = plan["system"]
    counts = {"floors": 0, "nodes": 0, "beats": 0, "entities": 0, "replaced_floors": 0}
    for fl in plan["floors"]:
        hub_id = ce._slugify(fl["hub"]["name"], "hub")
        if mode == "replace":
            if ce.delete_hub_tree(hub_id):
                counts["replaced_floors"] += 1
        hub = ce.upsert_hub(dict(fl["hub"], source_file=fl["hub"].get("source_file", "")))
        counts["floors"] += 1
        for nd in fl["nodes"]:
            node = ce.upsert_node(dict(nd["node"], hub_id=hub["id"]))
            counts["nodes"] += 1
            if nd["props"] is not None:
                ce.set_map_props("node", node["id"], nd["props"])
            beat_ids: Dict[str, str] = {}
            for bt in nd["beats"]:
                beat = ce.upsert_beat(dict(bt["beat"], node_id=node["id"]))
                beat_ids[bt["title"]] = beat["id"]
                counts["beats"] += 1
                if bt["props"] is not None:
                    ce.set_map_props("beat", beat["id"], bt["props"])
            for en in nd["entities"]:
                n = en["count"]
                for i in range(1, n + 1):
                    name = en["name"] if n == 1 else f"{en['name']} {i}"
                    data = dict(en["entity"], name=name)
                    data["id"] = ce._slugify(f"{node['id']}_{name}", "ent")
                    data["home_node_id"] = node["id"]
                    data["current_node_id"] = node["id"]
                    data["beat_id"] = beat_ids.get(en["beat_title"]) if en["beat_title"] else None
                    data["campaign_system"] = sys_key
                    data["character_sheet"] = dict(en["entity"]["character_sheet"])
                    ce.upsert_entity(data)
                    counts["entities"] += 1
    return {"ok": True, "counts": counts, "plan": plan, "tree": ce.get_campaign_tree(sys_key)}


# ----------------------------------------------------------------------------
# "Needs info" badges for what's already in the Organizer
# ----------------------------------------------------------------------------
def tree_gaps(tree: Dict[str, Any]) -> Dict[str, Dict[str, List[str]]]:
    out: Dict[str, Dict[str, List[str]]] = {}
    hubs = {h["id"]: h for h in tree.get("hubs", [])}

    def put(item_id: str, g: Dict[str, List[str]]) -> None:
        if g.get("required") or g.get("recommended"):
            out[item_id] = {"required": g.get("required", []), "recommended": g.get("recommended", [])}

    for h in hubs.values():
        sys_key = h.get("campaign_system") or "dcc"
        g = item_gaps("floor", {"name": h.get("name"), "floor": h.get("floor_number"), "system": sys_key,
                                "timer_hours": h.get("collapse_timer_hours") or "", "boss": h.get("boss_name"),
                                "faction": h.get("controlling_faction"), "summary": h.get("summary_md")}, sys_key)
        nodes = [n for n in tree.get("nodes", []) if n.get("hub_id") == h["id"]]
        nids = {n["id"] for n in nodes}
        beats = [b for b in tree.get("beats", []) if b.get("node_id") in nids]
        ents = [e for e in tree.get("entities", []) if e.get("current_node_id") in nids]
        sg = floor_structure_gaps(sys_key, h.get("floor_number"),
                                  [dict(n, type=n.get("node_type")) for n in nodes], beats,
                                  [{"category": e.get("entity_category")} for e in ents])
        put(h["id"], {"required": g["required"] + sg["required"], "recommended": g["recommended"] + sg["recommended"]})
        for n in nodes:
            put(n["id"], item_gaps("node", {"type": n.get("node_type"), "description": n.get("description_md"),
                                            "hazards": n.get("environmental_hazards"),
                                            "marker": n.get("minimap_marker"), "props": n.get("map_props")}, sys_key))
        for b in beats:
            g = item_gaps("beat", {"type": b.get("beat_type"), "read_aloud": b.get("ai_announcement_md"),
                                   "gm_notes": b.get("gm_notes_md"), "loot_tier": b.get("loot_reward_tier"),
                                   "props": b.get("map_props")}, sys_key)
            if any(w in (b.get("beat_type") or "").lower() for w in ("combat", "boss")):
                foes = [e for e in ents if e.get("current_node_id") == b.get("node_id") and is_enemy(e.get("entity_category"))
                        and (not e.get("beat_id") or e.get("beat_id") == b["id"])]
                if not foes:
                    g["required"].append("at least one enemy")
            put(b["id"], g)
        for e in ents:
            cs = e.get("character_sheet") or {}
            missing = cs.get("import_missing") or []
            if missing:
                put(e["id"], {"required": list(missing), "recommended": []})
    return out


# ----------------------------------------------------------------------------
# The copy-paste prompt for the GM's own LLM (ChatGPT, Claude, Gemini...)
# ----------------------------------------------------------------------------
def _rules_table(system: str) -> str:
    dcc = system == "dcc"
    rows = [
        ("FLOOR", GAP_RULES["floor"]["required"], GAP_RULES["floor"]["recommended"]),
        ("NODE", ["name"] + GAP_RULES["node"]["required"], GAP_RULES["node"]["recommended"] + (GAP_RULES["node"]["recommended_dcc"] if dcc else [])),
        ("BEAT", ["title"] + GAP_RULES["beat"]["required"], GAP_RULES["beat"]["recommended"] + (GAP_RULES["beat"]["recommended_dcc"] if dcc else [])),
        ("Combat or Boss BEAT", ["at least one enemy in its node"], []),
        ("Enemy ENTITY (Mob / Elite / Boss)", GAP_RULES["enemy_dcc" if dcc else "enemy_5e"]["required"],
         GAP_RULES["enemy_dcc" if dcc else "enemy_5e"]["recommended"] + ["notes (Boss special mechanics)"]),
        ("NPC ENTITY", ["name", "category"] + GAP_RULES["npc"]["required"], GAP_RULES["npc"]["recommended"]),
    ]
    if dcc:
        rows.append(("Each FLOOR as a whole", ["a saferoom node", "a stairwell location", "a boss room"],
                     ["a Tutorial Guild or kiosk location (Floor 1)"]))
    lab = lambda ks: ", ".join(FIELD_LABELS.get(k, k) for k in ks) or "-"
    return "\n".join(f"| {w} | {lab(r)} | {lab(c)} |" for w, r, c in rows)


def build_llm_prompt(system: str) -> str:
    sys_key = system if system in SYSTEM_LABELS else "dcc"
    label = SYSTEM_LABELS[sys_key]
    dcc = sys_key == "dcc"
    cats = DCC_CATEGORIES if dcc else RULESET_CATEGORIES
    if dcc:
        enemy_fields = (
            "category: Boss           # Mob | Elite | Boss\n"
            "count: 1                 # for groups, e.g. 3 Mobs: the app makes one entry each\n"
            "race: Large Construct\n"
            "level: 5\n"
            "hb: [3][3][3]            # Health Bar boxes as written in the stat block\n"
            "dr: 2\n"
            "evade: 12+F\n"
            "stats: STR 6, INT 2, CON 5, DEX 2, CHA 1\n"
            "attacks:\n"
            "- Step Slam | 13+F | 1d8+3 Bludgeoning | 10ft reach\n"
            "- Handrail Lash | 12+F | 1d6+2 Slashing | Take Down on an Evade Major Fail\n"
            "loot: Boss Box, the Neighborhood Map\n"
            "notes: |\n"
            "  Tactics, phases, special rules, what happens when it dies.\n"
        )
        rules_note = (
            "- Write difficulties the way the DCC books do, scaled by Floor number F: Stat Checks, "
            "Unopposed and Opposed Skill Checks, \"X+F to hit\" for Mob attacks (the crawler's Evade "
            "difficulty), hazards in F d6. Don't use D&D-style DCs, AC or HP for DCC.\n"
            "- Mob stats are STR, INT, CON, DEX, CHA. Copy a stat block's numbers exactly as written.\n"
            f"- Loot tiers: {', '.join(campaign_dcc.LOOT_TIERS)}.\n"
        )
    else:
        enemy_fields = (
            "category: Boss           # Mob | Elite | Boss\n"
            "count: 1                 # for groups, e.g. 3 Mobs: the app makes one entry each\n"
            "race: Large Construct\n"
            "cr: 3\n"
            "ac: 15\n"
            "hp: 52\n"
            "speed: 30 ft.\n"
            "stats: STR 12, DEX 14, CON 12, INT 8, WIS 10, CHA 8\n"
            "attacks:\n"
            "- Scimitar | +4 | 1d6+2 slashing | \n"
            "- Shortbow | +4 | 1d6+2 piercing | range 80/320\n"
            "loot: 2d6 gp, a crude map\n"
            "notes: |\n"
            "  Tactics, special rules, what happens when it dies.\n"
        )
        rules_note = ("- Use the system's own terms (CR, AC, HP, DCs, "
                      + ("credits, blasters, Force/Tech powers" if sys_key == "sw5e" else "gp, spells") + ").\n")
    props_block = ""
    if dcc:
        props = prop_catalog()
        props_block = (
            "\n## Map props (DCC only)\n"
            "The app places printable props on its floor maps. In `props:` on a NODE or BEAT, list any that "
            "fit, by these names, with a count (e.g. `props: trash_compactor x2, solvent_barrels x1`). "
            "Don't invent other prop names.\n\n"
            "| Name | Size | What it is |\n|---|---|---|\n"
            + "\n".join(f"| {p['short']} | {p['size']} | {p['label']}: {p['mechanics'].split(':')[0]} |" for p in props)
            + "\n"
        )
    return f"""# Convert my {label} campaign notes for TTRPG AI Hub

You're helping a Game Master get their campaign notes into **TTRPG AI Hub**, an app that reads a strict Markdown format and turns it into floors, nodes (locations), session beats (scenes) and entities (NPCs and enemies) for {label}.

## Ground rules
- **Use my words.** Keep my names, descriptions, read-aloud text and numbers. Reorganize them into the format; don't rewrite or embellish.
- **Don't invent anything yet.** If the format needs something my notes don't have, write `TBD`.
- **Don't drop anything.** If something doesn't fit a field, put it in that item's `description`, `gm_notes` or `notes`.
{rules_note}- If my notes cover several floors, do **one floor per reply** and ask before starting the next.

## The format
- Start the file with the line `<!-- TTRPG-HUB-IMPORT v1 -->`.
- Headings: `# FLOOR: name`, `## NODE: name`, `### BEAT <number>: title`, and `### ENTITY: name` for NPCs and enemies in that node. An ENTITY written as `#### ENTITY:` under a BEAT belongs to that beat.
- Under each heading, one `key: value` per line.
- For text longer than a line, write `key: |` and indent the following lines by two spaces.
- For attacks, write `attacks:` and then one `- ` line per attack: `Name | to hit | damage | effects`.
- Don't put ``` code fences inside the file. Indent stat blocks or tables under a `key: |` instead.

```markdown
<!-- TTRPG-HUB-IMPORT v1 -->
# FLOOR: Floor 1: The Flooded Mall
system: {sys_key}
floor: 1
timer_hours: 150
faction: TBD
boss: The Escalator King
summary: |
  One paragraph on what this floor is about.

## NODE: Food Court Saferoom
type: Saferoom
marker: White Dot
hazards: None
{"props: bopca_counter_vending x1" + chr(10) if dcc else ""}description: |
  What the crawlers see when they arrive.

### BEAT 1: Meet the Shopkeeper
type: Social
loot_tier: {"Bronze" if dcc else "Standard"}
read_aloud: |
  Text the GM reads to the players.
gm_notes: |
  Checks, secrets, what happens next.

### ENTITY: Gus the Shopkeeper
category: {"Bopca" if dcc else "Merchant"}
role: Shopkeeper
personality: Nervous, overcharges
catchphrase: "No refunds, no exceptions."
quest_hook: Wants the escalator cleared.

## NODE: Escalator Pit
type: Boss
description: TBD

### BEAT 1: The Escalator King
type: Boss
read_aloud: TBD

#### ENTITY: The Escalator King
{enemy_fields}
{"## NODE: Stairwell Landing" + chr(10) + "type: Stairwell" + chr(10) + "description: The stairs down to Floor 2, through the far door." + chr(10) + ("props: descending_stairwell x1" + chr(10) if dcc else "") if dcc else ""}```

Allowed values:
- **category:** {" | ".join(cats)}
- **BEAT type:** {" | ".join(BEAT_TYPES)}
- **NODE type:** free text, e.g. Saferoom, Corridor, Combat Arena, Puzzle Room, Shop, Boss, Stairwell
{props_block}
## What the app needs (check every item against this)
| Item | Required | Recommended |
|---|---|---|
{_rules_table(sys_key)}

## How to reply
1. **The file:** the whole thing in one ```markdown code block, with `TBD` wherever something's missing.
2. **Gaps Report:** a numbered list, in three groups:
   - **Required and missing**: which floor/node/beat/entity, and what it needs.
   - **Recommended**: nice to have, not blocking.
   - **Consistency problems**: a beat or entity pointing at something that doesn't exist, the same NPC in two places, duplicate names, unknown prop names, rules that don't match {label}.
3. Then ask me: *"Want help filling these in? Reply **all**, list the numbers (e.g. 2, 5, 7), or **skip**."*

When I pick gaps to fill:
- Write suggestions that match my campaign's tone and {label}'s rules{" (book-style, scaled by Floor F)" if dcc else ""}.
- Put `<!-- suggested -->` at the end of every line you filled in (for a `key: |` block, on the `key:` line), so the app can show me what's yours.
- Reply with the **complete updated file** again, then the gaps that are still open.

## My campaign notes
(Paste your notes below this line.)

"""

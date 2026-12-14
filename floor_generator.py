"""
Modular Flat Tileset & Procedural Floor Generator (1"x1" = 25.40 mm, 1 sq = 5 ft).
Implements the DCC/TTRPG Flat Modular Tileset SKU catalog, 2-inch OpenLOCK
connector snapping, finite bundle inventory budgeting, edge-compatibility
validation, clip estimation, and Markdown build-sheet export.
"""
import copy
import math
import random
from typing import Any, Dict, List, Optional, Tuple

STANDARD_FLOOR_TILE_COUNT = 35
STANDARD_STRIP_COUNT = 12
STANDARD_CLIP_COUNT = 75
EXPANSION_FLOOR_TILE_COUNT = 27
EXPANSION_CLIP_COUNT = 35

GRID_PITCH_MM = 25.40
EDGE_TOLERANCE_MM = 0.15

DEFAULT_INVENTORY: Dict[str, int] = {
    "8x8_arena_corner": 4,
    "8x8_arena_edge": 2,
    "8x8_arena_center": 1,
    "6x6_safe_room_1door": 2,
    "6x6_open_end": 2,
    "4x4_personal_pod": 4,
    "4x4_open_fill": 2,
    "2x6_corridor": 4,
    "2x4_corridor": 4,
    "2x2_corner": 4,
    "2x2_t_junction": 4,
    "2x2_crossroads": 2,
    "strip_1x1_door": 6,
    "strip_2x1_double_door": 2,
    "strip_4x1_hazard": 4,
    "openlock_clip": 75,
}

EXPANSION_INVENTORY: Dict[str, int] = {
    "2x4_cave_straight": 4,
    "2x6_cave_straight": 3,
    "2x2_cave_turn": 6,
    "4x4_cave_turn_wide": 2,
    "4x4_cave_chamber": 2,
    "6x6_cave_cavern": 2,
    "2x2_diag_corner": 4,
    "4x4_diag_wing": 4,
    "openlock_clip": 35,
}

# borders = [S, N, W, E] where 1 = closed/painted 3mm border, 0 = open/connectable
TILE_CATALOG: Dict[str, Dict[str, Any]] = {
    "8x8_arena_corner": {
        "sku": "8x8_arena_corner",
        "label": "8x8 Arena Corner",
        "gx": 8,
        "gy": 8,
        "borders": [1, 0, 1, 0],
        "door_notches": [],
        "category": "room",
        "color": "#1e293b",
    },
    "8x8_arena_edge": {
        "sku": "8x8_arena_edge",
        "label": "8x8 Arena Edge",
        "gx": 8,
        "gy": 8,
        "borders": [1, 0, 0, 0],
        "door_notches": [],
        "category": "room",
        "color": "#1e293b",
    },
    "8x8_arena_center": {
        "sku": "8x8_arena_center",
        "label": "8x8 Arena Center",
        "gx": 8,
        "gy": 8,
        "borders": [0, 0, 0, 0],
        "door_notches": [],
        "category": "room",
        "color": "#1e293b",
    },
    "6x6_safe_room_1door": {
        "sku": "6x6_safe_room_1door",
        "label": "6x6 Safe Room (1-Door)",
        "gx": 6,
        "gy": 6,
        "borders": [1, 1, 1, 1],
        "door_notches": [{"side": "S", "offset": 2, "length": 1}],
        "category": "room",
        "color": "#064e3b",
    },
    "6x6_safe_room_2door": {
        "sku": "6x6_safe_room_2door",
        "label": "6x6 Safe Room (2-Door)",
        "gx": 6,
        "gy": 6,
        "borders": [1, 1, 1, 1],
        "door_notches": [{"side": "S", "offset": 2, "length": 2}],
        "category": "room",
        "color": "#064e3b",
    },
    "6x6_open_end": {
        "sku": "6x6_open_end",
        "label": "6x6 Open-End Hall",
        "gx": 6,
        "gy": 6,
        "borders": [1, 0, 1, 1],
        "door_notches": [],
        "category": "room",
        "color": "#1e3a5f",
    },
    "4x4_personal_pod": {
        "sku": "4x4_personal_pod",
        "label": "4x4 Personal Pod",
        "gx": 4,
        "gy": 4,
        "borders": [1, 1, 1, 1],
        "door_notches": [{"side": "S", "offset": 1, "length": 1}],
        "category": "room",
        "color": "#312e81",
    },
    "4x4_open_fill": {
        "sku": "4x4_open_fill",
        "label": "4x4 Open Fill",
        "gx": 4,
        "gy": 4,
        "borders": [0, 0, 0, 0],
        "door_notches": [],
        "category": "room",
        "color": "#334155",
    },
    "2x6_corridor": {
        "sku": "2x6_corridor",
        "label": "2x6 Corridor",
        "gx": 6,
        "gy": 2,
        "borders": [1, 1, 0, 0],
        "door_notches": [],
        "category": "corridor",
        "color": "#27272a",
    },
    "2x4_corridor": {
        "sku": "2x4_corridor",
        "label": "2x4 Corridor",
        "gx": 4,
        "gy": 2,
        "borders": [1, 1, 0, 0],
        "door_notches": [],
        "category": "corridor",
        "color": "#27272a",
    },
    "2x2_corner": {
        "sku": "2x2_corner",
        "label": "2x2 Corner",
        "gx": 2,
        "gy": 2,
        "borders": [1, 0, 1, 0],
        "door_notches": [],
        "category": "corridor",
        "color": "#27272a",
    },
    "2x2_t_junction": {
        "sku": "2x2_t_junction",
        "label": "2x2 T-Junction",
        "gx": 2,
        "gy": 2,
        "borders": [1, 0, 0, 0],
        "door_notches": [],
        "category": "corridor",
        "color": "#27272a",
    },
    "2x2_crossroads": {
        "sku": "2x2_crossroads",
        "label": "2x2 Crossroads",
        "gx": 2,
        "gy": 2,
        "borders": [0, 0, 0, 0],
        "door_notches": [],
        "category": "corridor",
        "color": "#27272a",
    },
    "strip_1x1_door": {
        "sku": "strip_1x1_door",
        "label": "1x1 Door Strip",
        "gx": 1,
        "gy": 1,
        "borders": [0, 0, 0, 0],
        "door_notches": [],
        "category": "strip",
        "color": "#f59e0b",
    },
    "strip_2x1_double_door": {
        "sku": "strip_2x1_double_door",
        "label": "2x1 Double Door Strip",
        "gx": 2,
        "gy": 1,
        "borders": [0, 0, 0, 0],
        "door_notches": [],
        "category": "strip",
        "color": "#f59e0b",
    },
    "strip_4x1_hazard": {
        "sku": "strip_4x1_hazard",
        "label": "4x1 Hazard Strip",
        "gx": 4,
        "gy": 1,
        "borders": [0, 0, 0, 0],
        "door_notches": [],
        "category": "strip",
        "color": "#ef4444",
    },
    # D&D 5e & SW5e Expansion: Organic Cave & Cavern Modules
    "2x4_cave_straight": {
        "sku": "2x4_cave_straight",
        "label": "2x4 Cave Tunnel",
        "gx": 4,
        "gy": 2,
        "borders": [1, 1, 0, 0],
        "door_notches": [],
        "category": "corridor",
        "pack": "expansion",
        "shape": "cave_straight",
        "color": "#3f2e21",
    },
    "2x6_cave_straight": {
        "sku": "2x6_cave_straight",
        "label": "2x6 Cave Tunnel",
        "gx": 6,
        "gy": 2,
        "borders": [1, 1, 0, 0],
        "door_notches": [],
        "category": "corridor",
        "pack": "expansion",
        "shape": "cave_straight",
        "color": "#3f2e21",
    },
    "2x2_cave_turn": {
        "sku": "2x2_cave_turn",
        "label": "2x2 Cave Turn",
        "gx": 2,
        "gy": 2,
        "borders": [0, 1, 0, 1],
        "door_notches": [],
        "category": "corridor",
        "pack": "expansion",
        "shape": "cave_turn",
        "color": "#3f2e21",
    },
    "4x4_cave_turn_wide": {
        "sku": "4x4_cave_turn_wide",
        "label": "4x4 Wide Cave Turn",
        "gx": 4,
        "gy": 4,
        "borders": [0, 1, 0, 1],
        "door_notches": [],
        "category": "corridor",
        "pack": "expansion",
        "shape": "cave_turn",
        "color": "#3f2e21",
    },
    "4x4_cave_chamber": {
        "sku": "4x4_cave_chamber",
        "label": "4x4 Cave Chamber",
        "gx": 4,
        "gy": 4,
        "borders": [1, 1, 1, 1],
        "door_notches": [{"side": "S", "offset": 1, "length": 1}],
        "category": "room",
        "pack": "expansion",
        "shape": "cave_chamber",
        "color": "#451a03",
    },
    "6x6_cave_cavern": {
        "sku": "6x6_cave_cavern",
        "label": "6x6 Cave Cavern",
        "gx": 6,
        "gy": 6,
        "borders": [1, 1, 1, 1],
        "door_notches": [{"side": "S", "offset": 2, "length": 2}],
        "category": "room",
        "pack": "expansion",
        "shape": "cave_chamber",
        "color": "#451a03",
    },
    # D&D 5e & SW5e Expansion: 45-Degree Diagonal Modules
    "2x2_diag_corner": {
        "sku": "2x2_diag_corner",
        "label": "2x2 Diagonal Corner",
        "gx": 2,
        "gy": 2,
        "borders": [0, 1, 0, 1],
        "door_notches": [],
        "category": "corridor",
        "pack": "expansion",
        "shape": "diag_wedge",
        "color": "#0f3460",
    },
    "4x4_diag_wing": {
        "sku": "4x4_diag_wing",
        "label": "4x4 Diagonal Wing",
        "gx": 4,
        "gy": 4,
        "borders": [0, 1, 0, 1],
        "door_notches": [],
        "category": "room",
        "pack": "expansion",
        "shape": "diag_wedge",
        "color": "#0f3460",
    },
}


# ---------------------------------------------------------------------------
# Drop-on map props (gravity overlays, no OpenLOCK clips). They sit on top of floor
# squares, snap to the 1" grid, and rotate in 90 degree steps. Mechanics follow the
# DCC RPG rules at F = 1 (Stat Check 11, Unopposed 12, hazards deal F d6).
# ---------------------------------------------------------------------------
PROP_INVENTORY: Dict[str, int] = {
    "prop_2x2_collapse_rubble": 2,
    "prop_1x2_live_wire_steam": 2,
    "prop_1x1_overhead_pipe_drop": 2,
    "prop_1x2_borant_kiosk": 1,
    "prop_2x2_trash_compactor": 2,
    "prop_1x1_solvent_barrels": 2,
    "prop_1x1_gantry_console": 1,
    "prop_2x4_conveyor_belt": 1,
    "prop_2x2_incinerator_chute": 1,
    "prop_1x2_scrap_cover_pile": 2,
    "prop_2x2_descending_stairwell": 1,
    "prop_1x2_bopca_counter_vending": 2,
}

_PROP_DEFS = [
    # sku, label, gx, gy, traversable, mechanics, color, keywords
    ("prop_2x2_collapse_rubble", "Collapse Rubble", 2, 2, "Difficult Terrain",
     "Blocks line of sight on the West slab. The East I-beam marks pinned-crawler start spots (dig out: Str Stat Check, Help allowed).",
     "#78716c", ["rubble", "collapse", "debris", "cave-in", "pinned"]),
    ("prop_1x2_live_wire_steam", "Live Wire / Steam Valve", 1, 2, "Hazard Square",
     "West valve stops the steam (Str Stat Check). East 480V cable electrifies the adjacent puddle: 1d6 Electric, Shocked on an Evade Major Fail.",
     "#eab308", ["live wire", "480v", "electrified", "electric", "steam", "puddle"]),
    ("prop_1x1_overhead_pipe_drop", "Overhead Pipe Drop", 1, 1, "Yes",
     "Ceiling ambush spawn marker. Mobs dropping from here attack in Round 1 (Take Down on an Evade Major Fail).",
     "#64748b", ["overhead pipe", "pipes", "ambush", "ceiling drop"]),
    ("prop_1x2_borant_kiosk", "Onboarding Kiosk", 1, 2, "Cover",
     "Onboarding terminal / Tutorial Guild entrance. Busted East breaker panel: Unopposed Engineering, or a Str Stat Check to rip it open.",
     "#0ea5e9", ["kiosk", "terminal", "onboarding", "tutorial guild"]),
    ("prop_2x2_trash_compactor", "Trash Compactor Pit", 2, 2, "Crushing Hazard",
     "Sunken pit. Rams slam in Clean Up: 1d6 Bludgeoning (Held if pinned). Climb out: Action + Unopposed Climbing.",
     "#a16207", ["compactor", "processing", "crusher pit", "trash pit"]),
    ("prop_1x1_solvent_barrels", "Solvent Barrels", 1, 1, "Difficult Terrain / Explosive",
     "Kick or ignite (1 Action): 10 ft fire zone, 1d6 Fire on entering or starting a turn in it.",
     "#d946ef", ["barrel", "solvent", "drum", "explosive"]),
    ("prop_1x1_gantry_console", "Gantry Console", 1, 1, "Cover",
     "Override console (Unopposed Engineering or Str Stat Check). Drops the crane load on the boss arena: 1d6 Bludgeoning before Round 1.",
     "#22d3ee", ["gantry", "console", "crane", "override"]),
    ("prop_2x4_conveyor_belt", "Conveyor Belt", 4, 2, "Forced Movement",
     "Slides everything on it 10 ft along the chevrons in Clean Up unless braced (1 Action).",
     "#4b5563", ["conveyor", "belt"]),
    ("prop_2x2_incinerator_chute", "Incinerator Chute", 2, 2, "Fire Pit Hazard",
     "At the belt's downstream end. Falling in: 1d6 Fire + Burned (1d10+F per round; Dex check as an Action to put out). Climb out: Unopposed Climbing.",
     "#dc2626", ["incinerator", "chute", "furnace"]),
    ("prop_1x2_scrap_cover_pile", "Scrap Cover Pile", 1, 2, "Cover / Brace Anchor",
     "Flanks the conveyor. Cover (ranged attacks have Disadvantage) and a brace point against the belt.",
     "#57534e", ["scrap pile", "scrap cover", "barricade"]),
    ("prop_2x2_descending_stairwell", "Descending Stairwell", 2, 2, "Exit Portal",
     "Stairwell to the next floor. Always open (crawlers may enter a stairwell any time); never inside a boss chamber; no traps in its room.",
     "#10b981", ["stairwell", "staircase", "stairs", "floor exit", "descend"]),
    ("prop_1x2_bopca_counter_vending", "Bopca Counter / Vending", 1, 2, "Cover",
     "Saferoom counter + recap screen (West). The East vending kiosk doubles as a random corridor trap (d8).",
     "#8b5cf6", ["saferoom", "safe room", "bopca", "vending"]),
]

PROP_KEYWORDS: Dict[str, List[str]] = {}
for _sku, _label, _gx, _gy, _trav, _mech, _color, _kw in _PROP_DEFS:
    TILE_CATALOG[_sku] = {
        "sku": _sku,
        "label": _label,
        "gx": _gx,
        "gy": _gy,
        "borders": [0, 0, 0, 0],
        "door_notches": [],
        "category": "prop",
        "pack": "props",
        "color": _color,
        "traversable": _trav,
        "mechanics": _mech,
    }
    PROP_KEYWORDS[_sku] = _kw


DOOR_STRIP_SKUS = {"strip_1x1_door", "strip_2x1_double_door"}


def rotate_tile_spec(sku: str, rotation: int = 0) -> Dict[str, Any]:
    """Return rotated gx, gy, borders [S, N, W, E], and door_notches for 0/90/180/270 CW."""
    spec = TILE_CATALOG[sku]
    rot = int(rotation) % 360
    gx, gy = spec["gx"], spec["gy"]
    s, n, w, e = spec["borders"]
    notches = copy.deepcopy(spec.get("door_notches") or [])

    steps = (rot // 90) % 4
    for _ in range(steps):
        # 90 deg clockwise: N->E, E->S, S->W, W->N
        s, n, w, e = e, w, s, n
        new_notches = []
        for nt in notches:
            side = nt["side"]
            off = nt["offset"]
            ln = nt["length"]
            if side == "N":
                new_notches.append({"side": "E", "offset": off, "length": ln})
            elif side == "E":
                new_notches.append({"side": "S", "offset": gy - off - ln, "length": ln})
            elif side == "S":
                new_notches.append({"side": "W", "offset": off, "length": ln})
            elif side == "W":
                new_notches.append({"side": "N", "offset": gy - off - ln, "length": ln})
        notches = new_notches
        gx, gy = gy, gx

    return {
        "sku": sku,
        "label": spec["label"],
        "category": spec["category"],
        "pack": spec.get("pack", "base"),
        "shape": spec.get("shape", "rect"),
        "color": spec["color"],
        "gx": gx,
        "gy": gy,
        "borders": [s, n, w, e],
        "door_notches": notches,
        "rotation": rot,
        "traversable": spec.get("traversable", ""),
        "mechanics": spec.get("mechanics", ""),
    }


def scaled_inventory(
    multiplier: int = 1,
    custom_inventory: Optional[Dict[str, int]] = None,
    include_expansion: bool = False,
) -> Dict[str, int]:
    if custom_inventory:
        inv = {k: int(custom_inventory.get(k, v)) for k, v in DEFAULT_INVENTORY.items()}
        if include_expansion:
            for k, v in EXPANSION_INVENTORY.items():
                inv[k] = int(custom_inventory.get(k, inv.get(k, 0) + v))
        for k, v in custom_inventory.items():
            if k not in inv:
                inv[k] = int(v)
        return inv
    mult = max(1, int(multiplier or 1))
    inv = {k: v * mult for k, v in DEFAULT_INVENTORY.items()}
    if include_expansion:
        for k, v in EXPANSION_INVENTORY.items():
            inv[k] = inv.get(k, 0) + (v * mult)
    return inv


def _cell_edge_is_open(placed: Dict[str, Any], side: str, local_offset: int) -> Tuple[bool, bool]:
    """Return (is_open, has_notch) for a 1-square cell segment on a tile edge."""
    spec = rotate_tile_spec(placed["sku"], placed.get("rotation", 0))
    s, n, w, e = spec["borders"]
    border_map = {"S": s, "N": n, "W": w, "E": e}
    closed = border_map[side] == 1
    for nt in spec["door_notches"]:
        if nt["side"] == side and nt["offset"] <= local_offset < nt["offset"] + nt["length"]:
            return True, True
    return (not closed), False


def validate_layout(
    placements: List[Dict[str, Any]],
    inventory: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    """
    Validate tile placements against:
    - Physical inventory caps
    - Tile overlap (for room/corridor tiles; strips sit atop tiles)
    - Edge compatibility (open<->open or door_notch<->open)
    - Exact OpenLOCK clip count (1 clip per shared 2-inch segment)
    """
    inv_cap = inventory or copy.deepcopy(DEFAULT_INVENTORY)
    used: Dict[str, int] = {k: 0 for k in inv_cap}
    errors: List[str] = []
    warnings: List[str] = []

    occupied: Dict[Tuple[int, int], Dict[str, Any]] = {}
    floor_tiles: List[Dict[str, Any]] = []
    door_cells = set()  # cells covered by a door strip: a closed border there is a doorway, not a wall
    props_used: Dict[str, int] = {}
    prop_list: List[Tuple[Dict[str, Any], Dict[str, Any], int, int]] = []

    for idx, p in enumerate(placements or []):
        sku = p.get("sku", "")
        if sku not in TILE_CATALOG:
            errors.append(f"Tile #{idx + 1}: unknown SKU '{sku}'.")
            continue
        spec = rotate_tile_spec(sku, p.get("rotation", 0))
        x, y = int(p.get("x", 0)), int(p.get("y", 0))
        if spec["category"] == "prop":
            props_used[sku] = props_used.get(sku, 0) + 1
            prop_list.append((p, spec, x, y))
            continue
        used[sku] = used.get(sku, 0) + 1
        if spec["category"] == "strip":
            if sku in DOOR_STRIP_SKUS:
                for dx in range(spec["gx"]):
                    for dy in range(spec["gy"]):
                        door_cells.add((x + dx, y + dy))
            continue
        floor_tiles.append({**p, "gx": spec["gx"], "gy": spec["gy"], "x": x, "y": y})
        if x % 2 != 0 or y % 2 != 0:
            warnings.append(f"{spec['label']} at ({x},{y}) is off the 2-inch OpenLOCK grid.")
        for dx in range(spec["gx"]):
            for dy in range(spec["gy"]):
                cell = (x + dx, y + dy)
                if cell in occupied:
                    errors.append(f"Overlap at ({cell[0]},{cell[1]}) between {occupied[cell]['sku']} and {sku}.")
                else:
                    occupied[cell] = {**p, "x": x, "y": y, "gx": spec["gx"], "gy": spec["gy"]}

    # Props sit on top of floor squares: they must land on floor and not stack on each other
    prop_cells: Dict[Tuple[int, int], str] = {}
    for p, spec, x, y in prop_list:
        off_floor = 0
        for dx in range(spec["gx"]):
            for dy in range(spec["gy"]):
                cell = (x + dx, y + dy)
                if cell not in occupied:
                    off_floor += 1
                if cell in prop_cells:
                    errors.append(f"Props overlap at ({cell[0]},{cell[1]}): {prop_cells[cell]} and {spec['label']}.")
                prop_cells[cell] = spec["label"]
        if off_floor:
            warnings.append(f"{spec['label']} at ({x},{y}) hangs off the floor tiles ({off_floor} square(s)).")
    prop_pool = {k: v for k, v in PROP_INVENTORY.items()}
    props_to_print = {k: max(0, n - prop_pool.get(k, 0)) for k, n in props_used.items() if n > prop_pool.get(k, 0)}

    for sku, count in used.items():
        cap = inv_cap.get(sku, 0)
        if count > cap:
            errors.append(f"Inventory exceeded for {sku}: used {count} / {cap}.")

    # Check shared cell edges & count 2-inch shared segments for OpenLOCK clips
    shared_unit_edges = 0
    edge_mismatches = 0
    seen_pairs = set()
    # Per pair of touching tiles: mismatched 1" segments, and whether the seam has any way through
    # (open<->open floor, or a door strip). A 2-wide corridor meeting a 1-square door leaves wall beside
    # the door, which is a correct build; only seams with no passage at all point to a mis-rotated tile.
    seam_mismatch: Dict[Tuple[Any, Any], int] = {}
    seam_passage: Dict[Tuple[Any, Any], bool] = {}

    for cell, p in occupied.items():
        cx, cy = cell
        checks = [
            ("E", (cx + 1, cy), "W"),
            ("S", (cx, cy + 1), "N"),
        ]
        for my_side, nb_cell, nb_side in checks:
            nb = occupied.get(nb_cell)
            if not nb:
                continue
            # Same tile internal edge
            if nb["x"] == p["x"] and nb["y"] == p["y"] and nb["sku"] == p["sku"]:
                continue
            pair_key = (cell, nb_cell)
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)
            shared_unit_edges += 1

            my_off = (cy - p["y"]) if my_side in ("E", "W") else (cx - p["x"])
            nb_off = (nb_cell[1] - nb["y"]) if nb_side in ("E", "W") else (nb_cell[0] - nb["x"])
            my_open, _ = _cell_edge_is_open(p, my_side, my_off)
            nb_open, _ = _cell_edge_is_open(nb, nb_side, nb_off)
            seam = tuple(sorted([(p["sku"], p["x"], p["y"]), (nb["sku"], nb["x"], nb["y"])]))
            is_door = cell in door_cells or nb_cell in door_cells
            if (my_open and nb_open) or is_door:
                seam_passage[seam] = True
            elif my_open != nb_open:
                seam_mismatch[seam] = seam_mismatch.get(seam, 0) + 1

    edge_mismatches = sum(n for seam, n in seam_mismatch.items() if not seam_passage.get(seam))

    if edge_mismatches > 0:
        warnings.append(f"{edge_mismatches} 1-inch edge segment(s) join a closed border to an open floor.")

    # OpenLOCK pockets sit on odd-inch centerlines (1 clip per 2 inches of shared edge)
    clips_needed = (shared_unit_edges + 1) // 2
    clip_cap = inv_cap.get("openlock_clip", 75)
    if clips_needed > clip_cap:
        warnings.append(f"OpenLOCK clips needed ({clips_needed}) exceed bundle cap ({clip_cap}).")

    if floor_tiles:
        min_x = min(t["x"] for t in floor_tiles)
        min_y = min(t["y"] for t in floor_tiles)
        max_x = max(t["x"] + t["gx"] for t in floor_tiles)
        max_y = max(t["y"] + t["gy"] for t in floor_tiles)
        w_sq, h_sq = max_x - min_x, max_y - min_y
    else:
        w_sq, h_sq = 0, 0

    remaining = {k: max(0, inv_cap.get(k, 0) - used.get(k, 0)) for k in inv_cap if k != "openlock_clip"}
    remaining["openlock_clip"] = max(0, clip_cap - clips_needed)

    total_strips = sum(
        cnt for sku, cnt in used.items()
        if sku in TILE_CATALOG and TILE_CATALOG[sku]["category"] == "strip"
    )
    uses_expansion = any(
        (sku in EXPANSION_INVENTORY and sku != "openlock_clip" and used.get(sku, 0) > 0)
        or (sku in EXPANSION_INVENTORY and sku != "openlock_clip" and inv_cap.get(sku, 0) > 0)
        for sku in EXPANSION_INVENTORY
    )
    single_bundle_cap = scaled_inventory(1, include_expansion=uses_expansion)

    delta_over_standard: Dict[str, int] = {}
    for sku, std_cap in single_bundle_cap.items():
        cur_u = clips_needed if sku == "openlock_clip" else used.get(sku, 0)
        if cur_u > std_cap:
            delta_over_standard[sku] = cur_u - std_cap

    required_bundles = 1
    for sku, std_cap in single_bundle_cap.items():
        if std_cap <= 0:
            continue
        cur_u = clips_needed if sku == "openlock_clip" else used.get(sku, 0)
        required_bundles = max(required_bundles, math.ceil(cur_u / std_cap))

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "used_inventory": used,
        "remaining_inventory": remaining,
        "clips_needed": clips_needed,
        "clip_cap": clip_cap,
        "shared_edge_inches": shared_unit_edges,
        "footprint_squares": [w_sq, h_sq],
        "footprint_feet": [w_sq * 5, h_sq * 5],
        "total_floor_tiles": len(floor_tiles),
        "total_strips": total_strips,
        "uses_expansion": uses_expansion,
        "standard_tile_cap": STANDARD_FLOOR_TILE_COUNT + (EXPANSION_FLOOR_TILE_COUNT if uses_expansion else 0),
        "standard_strip_cap": STANDARD_STRIP_COUNT,
        "standard_clip_cap": STANDARD_CLIP_COUNT + (EXPANSION_CLIP_COUNT if uses_expansion else 0),
        "delta_over_standard": delta_over_standard,
        "required_bundles": required_bundles,
        "props_used": props_used,
        "prop_pool": prop_pool,
        "props_over_pool": props_to_print,
        "total_props": sum(props_used.values()),
    }


def _try_place(
    placements: List[Dict[str, Any]],
    avail: Dict[str, int],
    sku: str,
    x: int,
    y: int,
    rotation: int = 0,
    label: str = "",
    node_id: str = "",
    beat_ids: Optional[List[str]] = None,
    auto_expand: bool = False,
) -> bool:
    if avail.get(sku, 0) <= 0:
        if auto_expand:
            avail[sku] = 1
        else:
            return False
    spec = rotate_tile_spec(sku, rotation)
    if spec["category"] not in ("strip", "prop"):
        for p in placements:
            ps = rotate_tile_spec(p["sku"], p.get("rotation", 0))
            if ps["category"] in ("strip", "prop"):
                continue
            if not (x + spec["gx"] <= p["x"] or p["x"] + ps["gx"] <= x or y + spec["gy"] <= p["y"] or p["y"] + ps["gy"] <= y):
                return False
    avail[sku] -= 1
    placements.append({
        "sku": sku,
        "x": x,
        "y": y,
        "rotation": int(rotation) % 360,
        "label": label,
        "node_id": node_id,
        "beat_ids": beat_ids or [],
    })
    return True


def _notch_cells(placed: Dict[str, Any]) -> List[Tuple[int, int]]:
    """Grid cells (inside the tile) that sit on each door notch of a placed tile."""
    spec = rotate_tile_spec(placed["sku"], placed.get("rotation", 0))
    x, y, gx, gy = placed["x"], placed["y"], spec["gx"], spec["gy"]
    cells: List[Tuple[int, int]] = []
    for nt in spec["door_notches"]:
        for i in range(nt["offset"], nt["offset"] + nt["length"]):
            cells.append({
                "S": (x + i, y + gy - 1),
                "N": (x + i, y),
                "W": (x, y + i),
                "E": (x + gx - 1, y + i),
            }[nt["side"]])
    return cells


def _place_notch_doors(
    placements: List[Dict[str, Any]],
    avail: Dict[str, int],
    placed: Dict[str, Any],
    label: str = "Door",
    auto_expand: bool = False,
) -> None:
    """Drop a 1x1 door strip exactly on every doorway notch of a just-placed tile."""
    for cx, cy in _notch_cells(placed):
        _try_place(placements, avail, "strip_1x1_door", cx, cy, 0, label=label, auto_expand=auto_expand)


# ---------------------------------------------------------------------------
# Prop placement
# ---------------------------------------------------------------------------
Rect = Tuple[int, int, int, int]  # x, y, w, h in squares


def _layout_cells(placements: List[Dict[str, Any]]) -> Tuple[set, set, set]:
    """(floor cells, prop cells, door cells) for the current placements."""
    floor, props, doors = set(), set(), set()
    for p in placements:
        sp = rotate_tile_spec(p["sku"], p.get("rotation", 0))
        cells = {(p["x"] + dx, p["y"] + dy) for dx in range(sp["gx"]) for dy in range(sp["gy"])}
        if sp["category"] == "prop":
            props |= cells
        elif sp["category"] == "strip":
            if p["sku"] in DOOR_STRIP_SKUS:
                doors |= cells
        else:
            floor |= cells
    return floor, props, doors


def _fit_prop(
    placements: List[Dict[str, Any]],
    sku: str,
    rect: Rect,
    prefer: str = "center",
    margin: int = 0,
    label: str = "",
    node_id: str = "",
    rotations: Tuple[int, ...] = (0, 90),
) -> Optional[Dict[str, Any]]:
    """Drop a prop inside `rect` on free floor, clear of doorways and other props.

    prefer: 'center' | 'wall' (touch the room edge) | 'far_wall' (edge farthest from the doors)
    | 'corner' | 'near_door'. `margin` keeps that many open squares between it and other props.
    """
    rx, ry, rw, rh = rect
    floor, props, doors = _layout_cells(placements)
    # Keep the square in front of every doorway open so the room stays walkable
    door_zone = set()
    for dx, dy in doors:
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                door_zone.add((dx + ox, dy + oy))
    room_doors = [d for d in doors if rx - 1 <= d[0] <= rx + rw and ry - 1 <= d[1] <= ry + rh]
    ccx, ccy = rx + rw / 2.0, ry + rh / 2.0
    best = None
    for rot in rotations:
        sp = rotate_tile_spec(sku, rot)
        for x in range(rx, rx + rw - sp["gx"] + 1):
            for y in range(ry, ry + rh - sp["gy"] + 1):
                cells = [(x + dx, y + dy) for dx in range(sp["gx"]) for dy in range(sp["gy"])]
                if any(c not in floor or c in door_zone for c in cells):
                    continue
                near = {(cx + ox, cy + oy) for cx, cy in cells for ox in range(-margin, margin + 1) for oy in range(-margin, margin + 1)}
                if near & props:
                    continue
                mx, my = x + sp["gx"] / 2.0, y + sp["gy"] / 2.0
                edges = (x == rx) + (y == ry) + (x + sp["gx"] == rx + rw) + (y + sp["gy"] == ry + rh)
                door_d = min((abs(mx - d[0]) + abs(my - d[1]) for d in room_doors), default=0.0)
                center_d = abs(mx - ccx) + abs(my - ccy)
                if prefer == "center":
                    score = -center_d
                elif prefer == "wall":
                    score = (10 if edges else 0) + door_d * 0.1 - center_d * 0.05
                elif prefer == "far_wall":
                    score = (10 if edges else 0) + door_d
                elif prefer == "corner":
                    score = edges * 10 + door_d * 0.1
                else:  # near_door
                    score = (5 if edges else 0) - door_d
                if best is None or score > best[0]:
                    best = (score, x, y, rot)
    if best is None:
        return None
    _, x, y, rot = best
    placed = {
        "sku": sku, "x": x, "y": y, "rotation": rot,
        "label": label or TILE_CATALOG[sku]["label"], "node_id": node_id, "beat_ids": [],
    }
    placements.append(placed)
    return placed


def _place_arena_props(placements: List[Dict[str, Any]], ax: int, ay: int, w: int, node_id: str = "", scrap: int = 2) -> List[str]:
    """Conveyor down the arena's middle feeding an incinerator chute, scrap cover 1 square off each side."""
    mid_x = ax + w // 2
    bx, by = mid_x - 3, ay + 7
    put = [
        ("prop_2x4_conveyor_belt", bx, by, 0, "Conveyor Belt (flows East)"),
        ("prop_2x2_incinerator_chute", bx + 4, by, 0, "Incinerator Chute"),
        ("prop_1x2_scrap_cover_pile", bx + 1, by - 2, 90, "Scrap Cover (brace)"),
        ("prop_1x2_scrap_cover_pile", bx + 1, by + 3, 90, "Scrap Cover (brace)"),
    ][: 2 + max(0, min(2, scrap))]
    placed = []
    for sku, x, y, rot, lbl in put:
        placements.append({"sku": sku, "x": x, "y": y, "rotation": rot, "label": lbl, "node_id": node_id, "beat_ids": []})
        placed.append(sku)
    return placed


def _node_rects(placements: List[Dict[str, Any]]) -> Dict[str, Rect]:
    """Bounding rectangle of each node's room tiles (a 6x12 hall is one rectangle)."""
    boxes: Dict[str, List[int]] = {}
    for p in placements:
        nid = p.get("node_id")
        sp = rotate_tile_spec(p["sku"], p.get("rotation", 0))
        if not nid or sp["category"] != "room":
            continue
        b = boxes.setdefault(nid, [p["x"], p["y"], p["x"] + sp["gx"], p["y"] + sp["gy"]])
        b[0], b[1] = min(b[0], p["x"]), min(b[1], p["y"])
        b[2], b[3] = max(b[2], p["x"] + sp["gx"]), max(b[3], p["y"] + sp["gy"])
    return {k: (b[0], b[1], b[2] - b[0], b[3] - b[1]) for k, b in boxes.items()}


# How each prop is set into a room: (preference, margin, how many of the pool to use when matched)
_PROP_FIT: Dict[str, Tuple[str, int, int]] = {
    "prop_2x2_collapse_rubble": ("center", 0, 2),
    "prop_1x2_live_wire_steam": ("wall", 0, 1),
    "prop_1x1_overhead_pipe_drop": ("corner", 1, 2),
    "prop_1x2_borant_kiosk": ("far_wall", 0, 1),
    "prop_2x2_trash_compactor": ("center", 1, 2),
    "prop_1x1_solvent_barrels": ("center", 0, 2),
    "prop_1x1_gantry_console": ("far_wall", 0, 1),
    "prop_2x2_descending_stairwell": ("far_wall", 0, 1),
    "prop_1x2_scrap_cover_pile": ("wall", 0, 2),
    "prop_2x4_conveyor_belt": ("center", 0, 1),
    "prop_2x2_incinerator_chute": ("wall", 0, 1),
    "prop_1x2_bopca_counter_vending": ("far_wall", 0, 1),
}
_ARENA_PROPS = {"prop_2x4_conveyor_belt", "prop_2x2_incinerator_chute", "prop_1x2_scrap_cover_pile"}


def match_props(text: str) -> List[str]:
    """Prop SKUs whose keywords appear in a node's name / type / hazards / beats."""
    t = (text or "").lower()
    return [sku for sku, kws in PROP_KEYWORDS.items() if any(k in t for k in kws)]


def _place_props_in_room(
    placements: List[Dict[str, Any]], wanted: Dict[str, int], rect: Rect, node_id: str = "", unplaced: Optional[List[str]] = None,
) -> None:
    # Big pieces first so the small ones fill in around them
    order = sorted(wanted, key=lambda k: -(TILE_CATALOG[k]["gx"] * TILE_CATALOG[k]["gy"]))
    for sku in order:
        prefer, margin, _ = _PROP_FIT.get(sku, ("center", 0, 1))
        for i in range(max(0, wanted[sku])):
            if not (_fit_prop(placements, sku, rect, prefer=prefer, margin=margin, node_id=node_id)
                    or (margin and _fit_prop(placements, sku, rect, prefer=prefer, margin=0, node_id=node_id))):
                if unplaced is not None:
                    unplaced += [TILE_CATALOG[sku]["label"]] * (wanted[sku] - i)
                break


def _place_boss_arena(
    placements: List[Dict[str, Any]],
    avail: Dict[str, int],
    x: int,
    y: int,
    mega: bool = False,
    label: str = "Boss Arena",
    node_id: str = "",
) -> bool:
    """Place a closed-perimeter arena. All-or-nothing: a failed placement leaves no partial arena behind."""
    if avail.get("8x8_arena_corner", 0) < 4:
        return False
    if mega and avail.get("8x8_arena_edge", 0) >= 2:
        # 24 wide x 16 deep Mega arena: 4 corners + 2 edges (edge's closed side faces outward)
        coords = [
            ("8x8_arena_corner", x, y, 90),
            ("8x8_arena_edge", x + 8, y, 180),
            ("8x8_arena_corner", x + 16, y, 180),
            ("8x8_arena_corner", x, y + 8, 0),
            ("8x8_arena_edge", x + 8, y + 8, 0),
            ("8x8_arena_corner", x + 16, y + 8, 270),
        ]
    else:
        # Standard 16x16 Boss Arena (4 corners rotated [90, 180, 0, 270])
        coords = [
            ("8x8_arena_corner", x, y, 90),
            ("8x8_arena_corner", x + 8, y, 180),
            ("8x8_arena_corner", x, y + 8, 0),
            ("8x8_arena_corner", x + 8, y + 8, 270),
        ]
    start_len = len(placements)
    for sku, tx, ty, rot in coords:
        if not _try_place(placements, avail, sku, tx, ty, rot, label=label, node_id=node_id):
            for undone in placements[start_len:]:
                avail[undone["sku"]] = avail.get(undone["sku"], 0) + 1
            del placements[start_len:]
            return False
    return True


def _place_safe_room_hub(
    placements: List[Dict[str, Any]],
    avail: Dict[str, int],
    x: int,
    y: int,
    party_size: int = 4,
    label: str = "Safe Room",
    node_id: str = "",
    auto_expand: bool = False,
) -> bool:
    # Place 6x6 Safe Room (door notch on South at sq 2, len 1)
    if not _try_place(placements, avail, "6x6_safe_room_1door", x, y, 0, label=label, node_id=node_id, auto_expand=auto_expand):
        return False
    _place_notch_doors(placements, avail, placements[-1], label="Safe Door", auto_expand=auto_expand)

    # 2x2 T-Junction directly below the South exit; rotation 0 keeps N (door), E (spine) and W open, S closed
    _try_place(placements, avail, "2x2_t_junction", x + 2, y + 6, 0, label="Entry Junction", auto_expand=auto_expand)

    # Attach up to `party_size` 4x4 personal pods on the West/East/North flanks; each pod's
    # doorway notch is rotated to face the Safe Room and gets a door strip on that exact square.
    pod_slots = [
        (x - 4, y, 270, "Pod 1"),
        (x + 6, y, 90, "Pod 2"),
        (x, y - 4, 0, "Pod 3"),
        (x + 4, y - 4, 0, "Pod 4"),
    ]
    for px, py, rot, p_lbl in pod_slots[: max(0, min(4, int(party_size)))]:
        if _try_place(placements, avail, "4x4_personal_pod", px, py, rot, label=p_lbl):
            _place_notch_doors(placements, avail, placements[-1], label="Pod Door")
    return True


def _resolve_theme(p: Dict[str, Any]) -> str:
    t = (p.get("theme") or "auto").lower()
    if t in ("dcc_base", "cave_system", "starship_or_facility", "mixed_dungeon"):
        return t
    sys_key = (p.get("campaign_system") or "dcc").lower()
    if sys_key == "sw5e":
        return "starship_or_facility"
    if sys_key == "dnd5e":
        return "mixed_dungeon"
    return "dcc_base"


def _place_octagonal_room(
    placements: List[Dict[str, Any]],
    avail: Dict[str, int],
    ox: int,
    oy: int,
    label: str = "Command Bridge",
    node_id: str = "",
    auto_expand: bool = False,
) -> bool:
    """Place an 8x8 center + up to 4x4 diagonal wings to form a chamfered octagonal sci-fi/tower chamber."""
    if not _try_place(placements, avail, "8x8_arena_center", ox, oy, 0, label=label, node_id=node_id, auto_expand=auto_expand):
        return False
    wing_coords = [
        (ox + 8, oy, 0),
        (ox + 8, oy + 4, 90),
        (ox - 4, oy + 4, 180),
        (ox - 4, oy, 270),
    ]
    for wx, wy, rot in wing_coords:
        _try_place(placements, avail, "4x4_diag_wing", wx, wy, rot, label=label, node_id=node_id, auto_expand=auto_expand)
    return True


def _generate_cave_system(p: Dict[str, Any], inv: Dict[str, int], avail: Dict[str, int], seed: int) -> Dict[str, Any]:
    placements: List[Dict[str, Any]] = []
    # Entry 6x6 Cavern on West
    _try_place(placements, avail, "6x6_cave_cavern", 4, 8, 0, label="Cave Mouth")
    _place_notch_doors(placements, avail, placements[-1], label="Cavern Throat")

    # Winding S-curve cave tunnels Eastward
    _try_place(placements, avail, "2x4_cave_straight", 6, 14, 0, label="Winding Tunnel")
    _try_place(placements, avail, "2x2_cave_turn", 10, 14, 90, label="Cave Bend N")
    _try_place(placements, avail, "2x4_cave_straight", 10, 10, 90, label="Ascent")
    _try_place(placements, avail, "2x2_cave_turn", 10, 8, 270, label="Cave Bend E")
    _try_place(placements, avail, "2x4_cave_straight", 12, 8, 0, label="Lava Tube")

    # Side 4x4 Cave Chamber alcove off North
    _try_place(placements, avail, "2x2_t_junction", 16, 8, 0, label="Fissure Fork")
    if _try_place(placements, avail, "4x4_cave_chamber", 16, 4, 0, label="Hidden Grotto"):
        _place_notch_doors(placements, avail, placements[-1], label="Grotto Throat")

    # Wide 4x4 Cave Turn -> Boss Cavern / Arena
    _try_place(placements, avail, "2x6_cave_straight", 18, 8, 0, label="Deep Tunnel")
    if _try_place(placements, avail, "6x6_cave_cavern", 24, 6, 90, label="Subterranean Lair"):
        _place_notch_doors(placements, avail, placements[-1], label="Lair Entry")
    if p.get("arena_type", "std") in ("std", "mega"):
        if _place_boss_arena(placements, avail, 30, 4, mega=(p.get("arena_type") == "mega"), label="Boss Chasm"):
            _try_place(placements, avail, "strip_4x1_hazard", 34, 10, 0, label="Chasm Edge")

    val = validate_layout(placements, inv)
    return {"ok": True, "seed": seed, "theme": "cave_system", "inventory": inv, "placements": placements, "validation": val}


def _generate_starship_facility(p: Dict[str, Any], inv: Dict[str, int], avail: Dict[str, int], seed: int) -> Dict[str, Any]:
    placements: List[Dict[str, Any]] = []
    # Docking / Airlock Hall (6x12)
    _try_place(placements, avail, "6x6_open_end", 4, 6, 0, label="Docking Bay S")
    _try_place(placements, avail, "6x6_open_end", 4, 0, 180, label="Docking Bay N")
    _try_place(placements, avail, "strip_2x1_double_door", 6, 11, 0, label="Blast Door")

    # Chamfered corridor spine using 2x2_diag_corner + 2x6_corridor
    _try_place(placements, avail, "2x2_diag_corner", 6, 12, 180, label="Bulkhead Turn")
    _try_place(placements, avail, "2x6_corridor", 8, 12, 0, label="Main Deck")
    _try_place(placements, avail, "2x2_crossroads", 14, 12, 0, label="Deck Junction")
    _try_place(placements, avail, "2x4_corridor", 16, 12, 0, label="Bridge Approach")
    _try_place(placements, avail, "strip_2x1_double_door", 20, 12, 90, label="Bridge Airlock")

    # Octagonal Command Bridge (8x8_arena_center + 4x4_diag_wing wedges)
    _place_octagonal_room(placements, avail, 24, 8, label="Command Bridge")
    if avail.get("strip_4x1_hazard", 0) > 0:
        _try_place(placements, avail, "strip_4x1_hazard", 26, 11, 0, label="Reactor Core")

    # South Crew Quarters
    if _try_place(placements, avail, "2x4_corridor", 14, 14, 90, label="Crew Wing"):
        if _try_place(placements, avail, "4x4_personal_pod", 12, 18, 180, label="Medbay / Quarters"):
            _place_notch_doors(placements, avail, placements[-1], label="Airlock")

    val = validate_layout(placements, inv)
    return {"ok": True, "seed": seed, "theme": "starship_or_facility", "inventory": inv, "placements": placements, "validation": val}


def _generate_mixed_dungeon(p: Dict[str, Any], inv: Dict[str, int], avail: Dict[str, int], seed: int) -> Dict[str, Any]:
    placements: List[Dict[str, Any]] = []
    # Worked-stone core
    _place_safe_room_hub(placements, avail, 6, 8, party_size=int(p.get("party_size", 4)), label="Crypt Entry")
    _try_place(placements, avail, "2x6_corridor", 10, 14, 0, label="Stone Hall")
    _try_place(placements, avail, "2x2_t_junction", 16, 14, 0, label="Collapsed Wall")

    # North branch: worked stone -> natural cave breach
    _try_place(placements, avail, "2x4_cave_straight", 16, 10, 90, label="Breach Tunnel")
    if _try_place(placements, avail, "6x6_cave_cavern", 14, 4, 0, label="Natural Cavern"):
        _place_notch_doors(placements, avail, placements[-1], label="Cave Mouth")

    # East branch -> Boss Arena
    _try_place(placements, avail, "2x4_corridor", 18, 14, 0, label="Sanctum Approach")
    if p.get("arena_type", "std") in ("std", "mega"):
        _place_boss_arena(placements, avail, 22, 6, mega=(p.get("arena_type") == "mega"), label="Boss Sanctum")
        _try_place(placements, avail, "strip_2x1_double_door", 22, 14, 90, label="Iron Portcullis")

    val = validate_layout(placements, inv)
    return {"ok": True, "seed": seed, "theme": "mixed_dungeon", "inventory": inv, "placements": placements, "validation": val}


def generate_floor(params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Procedurally generate a 2-inch snapped floor layout respecting inventory caps."""
    p = params or {}
    seed = int(p.get("seed") or random.randint(1000, 99999))
    rng = random.Random(seed)
    theme = _resolve_theme(p)
    include_exp = bool(p.get("include_expansion", theme != "dcc_base"))
    party_size = max(0, min(4, int(p.get("party_size", 4))))
    arena_type = p.get("arena_type", "std")  # std | mega | none
    include_franchise = bool(p.get("include_franchise_hall", True))
    bundle_mult = max(1, int(p.get("bundle_multiplier", 1)))
    inv = scaled_inventory(bundle_mult, p.get("custom_inventory"), include_expansion=include_exp)
    avail = copy.deepcopy(inv)

    if theme == "cave_system":
        return _generate_cave_system(p, inv, avail, seed)
    if theme == "starship_or_facility":
        return _generate_starship_facility(p, inv, avail, seed)
    if theme == "mixed_dungeon":
        return _generate_mixed_dungeon(p, inv, avail, seed)

    placements: List[Dict[str, Any]] = []

    # Everything sits OY squares lower so the 12-deep Franchise Hall north of the spine stays at y >= 0.
    OY = 4

    # 1. Place Safe Room Hub on the West side (x=6 leaves room for pods)
    _place_safe_room_hub(placements, avail, 6, 6 + OY, party_size=party_size, label="Safe Room Hub")

    # Rooms that can hold drop-on props: key -> (x, y, w, h)
    rooms: Dict[str, Rect] = {"safe": (6, 6 + OY, 6, 6)}
    arena_rect: Optional[Rect] = None

    # 2. Route arterial corridor Eastward from Entry Junction (8, 12 + OY) -> Boss Arena
    cx = 10
    cy = 12 + OY
    tunnels: List[Rect] = []
    for _ in range(2):
        if _try_place(placements, avail, "2x6_corridor", cx, cy, 0, label="Main Tunnel"):
            tunnels.append((cx, cy, 6, 2))
            cx += 6
        elif _try_place(placements, avail, "2x4_corridor", cx, cy, 0, label="Tunnel"):
            tunnels.append((cx, cy, 4, 2))
            cx += 4
        else:
            break

    # Branch junction midway
    crossroads_x: Optional[int] = None
    if cx >= 16 and _try_place(placements, avail, "2x2_crossroads", cx, cy, 0, label="Crossroads"):
        crossroads_x = cx
        # North branch -> Franchise Hall (6x12)
        if include_franchise and avail.get("6x6_open_end", 0) >= 2:
            if _try_place(placements, avail, "2x4_corridor", cx, cy - 4, 90, label="North Hallway"):
                # Two open ends face each other to form a closed 6x12 hall (y = cy-16 .. cy-5)
                if _try_place(placements, avail, "6x6_open_end", cx - 2, cy - 10, 0, label="Franchise Hall S"):
                    if _try_place(placements, avail, "6x6_open_end", cx - 2, cy - 16, 180, label="Franchise Hall N"):
                        rooms["hall_n"] = (cx - 2, cy - 16, 6, 6)
                        rooms["hall_s"] = (cx - 2, cy - 10, 6, 6)
                    # Doorway through the hall's closed south wall where the North Hallway arrives
                    if not _try_place(placements, avail, "strip_2x1_double_door", cx, cy - 5, 0, label="Hall Doors"):
                        _try_place(placements, avail, "strip_1x1_door", cx, cy - 5, 0, label="Hall Door")
        cx += 2
        if _try_place(placements, avail, "2x4_corridor", cx, cy, 0, label="Arena Approach"):
            cx += 4

    # 3. Place Boss Arena at the East end
    if arena_type in ("std", "mega"):
        mega = arena_type == "mega"
        arena_y = max(2, cy - 8)
        if _place_boss_arena(placements, avail, cx, arena_y, mega=mega, label="Boss Arena"):
            arena_rect = (cx, arena_y, 24 if any(pl["sku"] == "8x8_arena_edge" for pl in placements) else 16, 16)
            _try_place(placements, avail, "strip_2x1_double_door", cx, cy, 90, label="Arena Gate")
            if avail.get("strip_4x1_hazard", 0) > 0:
                _try_place(placements, avail, "strip_4x1_hazard", cx + 6, arena_y + 6, 0, label="Hazard Pit")

    # 4. Optional side room hanging off the Crossroads' open South side (corridor walls can't be branched)
    if crossroads_x is not None and rng.random() > 0.25 and avail.get("6x6_safe_room_1door", 0) > 0:
        if _try_place(placements, avail, "2x4_corridor", crossroads_x, cy + 2, 90, label="South Branch"):
            # At rotation 180 the notch is North offset 3; room x = crossroads_x - 2 (on the 2" grid) puts the
            # doorway on column crossroads_x + 1, inside the 2-wide South Branch
            if _try_place(placements, avail, "6x6_safe_room_1door", crossroads_x - 2, cy + 6, 180, label="Checkpoint Room"):
                _place_notch_doors(placements, avail, placements[-1], label="Checkpoint Door")
                rooms["side"] = (crossroads_x - 2, cy + 6, 6, 6)

    # 5. Drop-on props (DCC base set): where the DM sets each printed prop
    unplaced: List[str] = []
    if bool(p.get("place_props", True)):
        _place_procedural_props(placements, rooms, tunnels, arena_rect, unplaced)

    val = validate_layout(placements, inv)
    return {
        "ok": True,
        "seed": seed,
        "inventory": inv,
        "placements": placements,
        "validation": val,
        "props_unplaced": unplaced,
    }


def _place_procedural_props(
    placements: List[Dict[str, Any]],
    rooms: Dict[str, Rect],
    tunnels: List[Rect],
    arena_rect: Optional[Rect],
    unplaced: List[str],
) -> None:
    """Assign the 12-model prop pool to the rooms the DCC base generator builds."""
    # Ambush pipes at opposite ends of the first tunnel; the 2nd Bopca counter is a corridor vending trap
    if tunnels:
        tx, ty, tw, _ = tunnels[0]
        placements.append({"sku": "prop_1x1_overhead_pipe_drop", "x": tx, "y": ty, "rotation": 0, "label": "Pipe Drop (ambush)", "node_id": "", "beat_ids": []})
        placements.append({"sku": "prop_1x1_overhead_pipe_drop", "x": tx + tw - 1, "y": ty + 1, "rotation": 0, "label": "Pipe Drop (ambush)", "node_id": "", "beat_ids": []})
    else:
        unplaced += ["Overhead Pipe Drop"] * 2
    if len(tunnels) > 1:
        tx, ty, tw, _ = tunnels[1]
        placements.append({"sku": "prop_1x2_bopca_counter_vending", "x": tx + 2, "y": ty, "rotation": 90, "label": "Vending Trap (d8)", "node_id": "", "beat_ids": []})
    else:
        unplaced.append("Bopca Counter / Vending")

    # The arena set goes in first so the fallbacks below can share the arena floor
    if arena_rect:
        rooms = {**rooms, "arena": arena_rect}
        _place_arena_props(placements, arena_rect[0], arena_rect[1], arena_rect[2])
    else:
        unplaced += ["Conveyor Belt", "Incinerator Chute", "Scrap Cover Pile", "Scrap Cover Pile"]

    # (prop, rooms to try in order, label). The stairwell never goes in the boss arena (a First Floor
    # boss can't leave its chamber, and crawlers may take the stairs any time).
    plan = [
        ("prop_1x2_bopca_counter_vending", ["safe"], "Bopca Counter"),
        ("prop_2x2_trash_compactor", ["hall_s", "hall_n", "arena"], "Compactor Pit"),
        ("prop_2x2_trash_compactor", ["hall_s", "hall_n", "arena"], "Compactor Pit"),
        ("prop_1x1_solvent_barrels", ["hall_s", "hall_n", "arena"], "Solvent Barrels"),
        ("prop_1x1_solvent_barrels", ["hall_s", "hall_n", "arena"], "Solvent Barrels"),
        ("prop_1x1_gantry_console", ["hall_s", "hall_n", "side", "safe"], "Gantry Console"),
        ("prop_1x2_borant_kiosk", ["hall_n", "side", "safe"], "Kiosk / Tutorial Guild"),
        ("prop_1x2_live_wire_steam", ["hall_n", "side", "safe"], "Live Wire / Steam"),
        ("prop_2x2_descending_stairwell", ["side", "hall_n", "safe"], "Stairwell Down"),
        ("prop_2x2_collapse_rubble", ["side", "hall_n", "arena"], "Collapse Rubble"),
        ("prop_2x2_collapse_rubble", ["hall_n", "side", "arena"], "Collapse Rubble"),
        ("prop_1x2_live_wire_steam", ["side", "hall_s", "arena"], "Live Wire / Steam"),
    ]
    for sku, keys, lbl in plan:
        prefer, margin, _ = _PROP_FIT.get(sku, ("center", 0, 1))
        if not any(k in rooms and _fit_prop(placements, sku, rooms[k], prefer=prefer, margin=margin, label=lbl) for k in keys):
            unplaced.append(TILE_CATALOG[sku]["label"])




def generate_from_hub(
    hub: Dict[str, Any],
    nodes: List[Dict[str, Any]],
    beats: Optional[List[Dict[str, Any]]] = None,
    params: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build a physical tile layout mapped to every Micro Node and Session Beat in a Hub."""
    p = params or {}
    theme = _resolve_theme({**p, "campaign_system": hub.get("campaign_system") or p.get("campaign_system", "dcc")})
    include_exp = bool(p.get("include_expansion", theme != "dcc_base"))
    auto_scale = p.get("auto_scale", True)
    bundle_mult = max(1, int(p.get("bundle_multiplier", 1)))
    inv = scaled_inventory(bundle_mult, p.get("custom_inventory"), include_expansion=include_exp)
    avail = copy.deepcopy(inv)
    placements: List[Dict[str, Any]] = []

    beats_by_node: Dict[str, List[Dict[str, Any]]] = {}
    for b in beats or []:
        beats_by_node.setdefault(b.get("node_id", ""), []).append(b)

    def _node_label(nd: Optional[Dict[str, Any]], fallback: str) -> str:
        if not nd:
            return fallback
        nb = beats_by_node.get(nd.get("id", ""), [])
        return f"{nd.get('name', fallback)} ({len(nb)}B)" if nb else (nd.get("name") or fallback)

    def _place_beat_strips(nd: Optional[Dict[str, Any]], rx: int, ry: int) -> None:
        if not nd:
            return
        for bi, b in enumerate(beats_by_node.get(nd.get("id", ""), [])):
            bt = f"{b.get('beat_type', '')} {b.get('title', '')}".lower()
            if any(k in bt for k in ("trap", "hazard", "pit", "acid", "collapse")):
                _try_place(placements, avail, "strip_4x1_hazard", rx + 1, ry + 1 + (bi % 3), 0, label=b.get("title", "Hazard"), node_id=nd.get("id", ""), beat_ids=[b.get("id", "")], auto_expand=auto_scale)
            elif any(k in bt for k in ("boss", "combat", "lock", "gate")):
                _try_place(placements, avail, "strip_1x1_door", rx + 2, ry + (bi % 4), 0, label=b.get("title", "Encounter"), node_id=nd.get("id", ""), beat_ids=[b.get("id", "")], auto_expand=auto_scale)

    safe_nodes = [n for n in nodes if "safe" in (n.get("node_type") or "").lower() or "safe" in (n.get("name") or "").lower()]
    boss_nodes = [n for n in nodes if "boss" in (n.get("node_type") or "").lower() or "arena" in (n.get("name") or "").lower()]
    other_nodes = [n for n in nodes if n not in safe_nodes and n not in boss_nodes]

    # Drop-on props come from each node's own words (name, type, hazards, description, beat titles)
    place_props = theme == "dcc_base" and bool(p.get("place_props", True))

    def _node_text(nd: Dict[str, Any]) -> str:
        parts = [nd.get(k) or "" for k in ("name", "node_type", "environmental_hazards", "description_md")]
        parts += [f"{b.get('beat_type', '')} {b.get('title', '')}" for b in beats_by_node.get(nd.get("id", ""), [])]
        return " ".join(parts)

    # node id -> {prop sku: count}. Props the GM assigned to the node or its beats in the Campaign
    # Organizer win; a node with none assigned falls back to matching keywords in its text.
    node_props: Dict[str, Dict[str, int]] = {}
    if place_props:
        for nd in nodes:
            nid0 = nd.get("id", "")
            assigned: Dict[str, int] = {}
            for src in [nd] + beats_by_node.get(nid0, []):
                for k, v in (src.get("map_props") or {}).items():
                    if k in TILE_CATALOG and TILE_CATALOG[k]["category"] == "prop" and int(v or 0) > 0:
                        assigned[k] = assigned.get(k, 0) + int(v)
            if assigned:
                node_props[nid0] = assigned
                continue
            guessed = {k: _PROP_FIT.get(k, ("center", 0, 1))[2] for k in match_props(_node_text(nd))}
            if "prop_2x4_conveyor_belt" in guessed:
                guessed["prop_1x2_scrap_cover_pile"] = 2  # the belt's brace points
            if nd in safe_nodes[:1]:
                guessed.setdefault("prop_1x2_bopca_counter_vending", 1)
            node_props[nid0] = guessed
        # A stairwell never sits inside the boss chamber: it gets its own landing room past the arena
        for bnd in boss_nodes[:1]:
            bd = node_props.get(bnd.get("id", ""), {})
            if bd.pop("prop_2x2_descending_stairwell", 0):
                node_props["stairwell_landing"] = {"prop_2x2_descending_stairwell": 1}

    def _prop_area(nid: str) -> int:
        tot = 0
        for k, count in node_props.get(nid, {}).items():
            sp = TILE_CATALOG[k]
            _, margin, _ = _PROP_FIT.get(k, ("center", 0, 1))
            tot += (sp["gx"] + margin) * (sp["gy"] + margin) * count
        return tot

    # 1. Safe Room Hub
    sr = safe_nodes[0] if safe_nodes else (other_nodes.pop(0) if other_nodes else None)
    sr_bids = [b.get("id", "") for b in beats_by_node.get(sr.get("id", "") if sr else "", [])]
    if auto_scale and avail.get("6x6_safe_room_1door", 0) <= 0:
        avail["6x6_safe_room_1door"] = 1
    _place_safe_room_hub(
        placements,
        avail,
        6,
        6,
        party_size=int(p.get("party_size", 4)),
        label=_node_label(sr, f"{hub.get('name', 'Hub')} Safe Room"),
        node_id=(sr.get("id") if sr else ""),
    )
    if sr_bids:
        for pl in placements:
            if pl.get("node_id") == (sr.get("id") if sr else ""):
                pl["beat_ids"] = sr_bids
    _place_beat_strips(sr, 6, 6)

    # 2. Place EVERY remaining non-boss Micro Node along an expandable arterial spine
    # Safe Room Hub with East pod occupies up to x=16, so bridge (10,12)->(16,12) first
    _try_place(placements, avail, "2x6_corridor", 10, 12, 0, label="Entry Spine", auto_expand=auto_scale)
    cx, cy = 16, 12
    for idx, nd in enumerate(other_nodes):
        nid = nd.get("id", "")
        nb_ids = [b.get("id", "") for b in beats_by_node.get(nid, [])]
        lbl = _node_label(nd, f"Node {idx + 1}")
        # Halls are 6x12; a room with too many props to set out in a 6x6 also gets the bigger hall
        is_hall = any(k in (nd.get("node_type") or "").lower() for k in ("settlement", "hall", "franchise")) or _prop_area(nid) > 16
        is_cave = theme == "cave_system" or (
            theme == "mixed_dungeon"
            and any(k in f"{nd.get('node_type','')} {nd.get('name','')}".lower() for k in ("cave", "cavern", "grotto", "tunnel", "sewer", "chasm"))
        )
        # Halls always go north of the spine; other rooms alternate north/south
        north = is_hall or idx % 2 == 0

        corr_sku = "2x4_cave_straight" if is_cave else "2x4_corridor"
        _try_place(placements, avail, corr_sku, cx, cy, 0, label="Tunnel" if is_cave else "Corridor", auto_expand=auto_scale)
        cx += 4
        # T-Junction: rotation 0 = S closed (branch opens north); 180 = N closed (branch opens south)
        _try_place(placements, avail, "2x2_t_junction", cx, cy, 0 if north else 180, label="Junction", auto_expand=auto_scale)

        if is_hall:
            # 6x12 hall: two open ends facing each other; double doors through its south wall onto the junction
            if _try_place(placements, avail, "6x6_open_end", cx - 2, cy - 6, 0, label=lbl, node_id=nid, beat_ids=nb_ids, auto_expand=auto_scale):
                _try_place(placements, avail, "6x6_open_end", cx - 2, cy - 12, 180, label=lbl, node_id=nid, beat_ids=nb_ids, auto_expand=auto_scale)
                _try_place(placements, avail, "strip_2x1_double_door", cx, cy - 1, 0, label="Hall Doors", auto_expand=auto_scale)
                _place_beat_strips(nd, cx - 2, cy - 6)
        elif is_cave:
            if north:
                if _try_place(placements, avail, "6x6_cave_cavern", cx - 2, cy - 6, 0, label=lbl, node_id=nid, beat_ids=nb_ids, auto_expand=auto_scale):
                    _place_notch_doors(placements, avail, placements[-1], label="Cavern Throat", auto_expand=auto_scale)
                    _place_beat_strips(nd, cx - 2, cy - 6)
            else:
                if _try_place(placements, avail, "4x4_cave_chamber", cx - 2, cy + 2, 180, label=lbl, node_id=nid, beat_ids=nb_ids, auto_expand=auto_scale):
                    _place_notch_doors(placements, avail, placements[-1], label="Grotto Throat", auto_expand=auto_scale)
                    _place_beat_strips(nd, cx - 2, cy + 2)
        elif north:
            # Notch is South offset 2 at rotation 0 -> doorway lands on the junction's column cx
            if _try_place(placements, avail, "6x6_safe_room_1door", cx - 2, cy - 6, 0, label=lbl, node_id=nid, beat_ids=nb_ids, auto_expand=auto_scale):
                _place_notch_doors(placements, avail, placements[-1], label="Room Door", auto_expand=auto_scale)
                _place_beat_strips(nd, cx - 2, cy - 6)
            elif _try_place(placements, avail, "4x4_personal_pod", cx, cy - 4, 0, label=lbl, node_id=nid, beat_ids=nb_ids):
                # Closed 4x4 room; its South notch lands on the junction's column cx + 1
                _place_notch_doors(placements, avail, placements[-1], label="Room Door", auto_expand=auto_scale)
                _place_beat_strips(nd, cx, cy - 4)
        else:
            # At rotation 180 the notch is North offset 3; room x = cx - 2 (on the 2" grid) puts the doorway
            # on column cx + 1, inside the 2-wide junction
            if _try_place(placements, avail, "6x6_safe_room_1door", cx - 2, cy + 2, 180, label=lbl, node_id=nid, beat_ids=nb_ids, auto_expand=auto_scale):
                _place_notch_doors(placements, avail, placements[-1], label="Room Door", auto_expand=auto_scale)
                _place_beat_strips(nd, cx - 2, cy + 2)
            elif _try_place(placements, avail, "4x4_personal_pod", cx - 2, cy + 2, 180, label=lbl, node_id=nid, beat_ids=nb_ids):
                # At rotation 180 the notch is North offset 2 -> doorway on column cx
                _place_notch_doors(placements, avail, placements[-1], label="Room Door", auto_expand=auto_scale)
                _place_beat_strips(nd, cx - 2, cy + 2)
        cx += 2

    # 3. Boss Arena (or Octagonal Command Bridge for SW5e)
    bn = boss_nodes[0] if boss_nodes else None
    want_arena = bn is not None or p.get("arena_type", "std") != "none"
    if want_arena and _try_place(placements, avail, "2x6_cave_straight" if theme == "cave_system" else "2x6_corridor", cx, cy, 0, label="Boss Approach", auto_expand=auto_scale):
        cx += 6

    mega = p.get("arena_type") == "mega"
    if auto_scale:
        avail["8x8_arena_corner"] = max(avail.get("8x8_arena_corner", 0), 4)
        if mega:
            avail["8x8_arena_edge"] = max(avail.get("8x8_arena_edge", 0), 2)
    boss_placed = False
    if want_arena and theme == "starship_or_facility" and not mega:
        boss_placed = _place_octagonal_room(
            placements,
            avail,
            cx + 4,
            max(2, cy - 4),
            label=_node_label(bn, "Command Bridge"),
            node_id=(bn.get("id") if bn else ""),
            auto_expand=auto_scale,
        )
        if boss_placed:
            _try_place(placements, avail, "strip_2x1_double_door", cx, cy, 90, label="Bridge Airlock", auto_expand=auto_scale)
    elif want_arena:
        boss_placed = _place_boss_arena(
            placements,
            avail,
            cx,
            max(2, cy - 8),
            mega=mega,
            label=_node_label(bn, "Boss Arena"),
            node_id=(bn.get("id") if bn else ""),
        )
        if boss_placed:
            _try_place(placements, avail, "strip_2x1_double_door", cx, cy, 90, label="Boss Gate", auto_expand=auto_scale)

    if boss_placed:
        bn_bids = [b.get("id", "") for b in beats_by_node.get(bn.get("id", "") if bn else "", [])]
        if bn_bids:
            for pl in placements:
                if pl.get("node_id") == (bn.get("id") if bn else ""):
                    pl["beat_ids"] = bn_bids
        _place_beat_strips(bn, cx + 2, max(2, cy - 6))

    # 4. Drop-on props, set into each node's room
    unplaced: List[str] = []
    if place_props:
        boss_id = bn.get("id", "") if (bn and boss_placed) else ""
        if "stairwell_landing" in node_props and boss_id:
            # Landing east of the arena, its doorway on the gate row (room rotated 90: notch on the West side)
            brect = _node_rects(placements).get(boss_id)
            if brect and _try_place(placements, avail, "6x6_safe_room_1door", brect[0] + brect[2], cy - 2, 90,
                                    label="Stairwell Landing", node_id="stairwell_landing", auto_expand=auto_scale):
                _place_notch_doors(placements, avail, placements[-1], label="Blast Door", auto_expand=auto_scale)
        rects = _node_rects(placements)
        for nid, wanted in node_props.items():
            rect = rects.get(nid)
            wanted = {k: n for k, n in wanted.items() if n > 0}
            if not wanted:
                continue
            if not rect:
                for k, n in wanted.items():
                    unplaced += [TILE_CATALOG[k]["label"]] * n
                continue
            rest = dict(wanted)
            if nid == boss_id and rest.get("prop_2x4_conveyor_belt") and rest.get("prop_2x2_incinerator_chute"):
                # The standard set piece: belt down the middle into the chute, scrap cover on both flanks
                scrap = min(2, rest.get("prop_1x2_scrap_cover_pile", 0))
                _place_arena_props(placements, rect[0], rect[1], rect[2], node_id=nid, scrap=scrap)
                rest["prop_2x4_conveyor_belt"] -= 1
                rest["prop_2x2_incinerator_chute"] -= 1
                if scrap:
                    rest["prop_1x2_scrap_cover_pile"] -= scrap
            _place_props_in_room(placements, rest, rect, node_id=nid, unplaced=unplaced)

    # When auto_scale is enabled, compute effective inventory needed so validation reflects actual bundle demand
    val_pre = validate_layout(placements, inv)
    eff_mult = max(bundle_mult, val_pre.get("required_bundles", 1)) if auto_scale else bundle_mult
    eff_inv = scaled_inventory(eff_mult, p.get("custom_inventory"), include_expansion=include_exp)
    val = validate_layout(placements, eff_inv)

    return {
        "ok": True,
        "seed": int(p.get("seed") or 0),
        "theme": theme,
        "include_expansion": include_exp,
        "hub_id": hub.get("id", ""),
        "auto_scaled_bundles": eff_mult,
        "nodes_mapped": len(nodes),
        "beats_mapped": len(beats or []),
        "inventory": eff_inv,
        "placements": placements,
        "validation": val,
        "props_unplaced": unplaced,
    }


def export_build_sheet_md(name: str, placements: List[Dict[str, Any]], validation: Dict[str, Any]) -> str:
    w_ft, h_ft = validation.get("footprint_feet", [0, 0])
    w_sq, h_sq = validation.get("footprint_squares", [0, 0])
    lines = [
        f"# Floor Build Sheet: {name}",
        f"- **Table Footprint:** {w_ft} ft × {h_ft} ft ({w_sq}×{h_sq} squares / {w_sq * GRID_PITCH_MM:.1f} mm × {h_sq * GRID_PITCH_MM:.1f} mm)",
        f"- **Total Floor Tiles:** {validation.get('total_floor_tiles', 0)}",
        f"- **OpenLOCK Clips Required:** {validation.get('clips_needed', 0)} / {validation.get('clip_cap', 75)}",
        "",
        "## Tile Pull List",
    ]
    for sku, cnt in (validation.get("used_inventory") or {}).items():
        if cnt > 0 and sku != "openlock_clip":
            lines.append(f"- `{sku}`: **{cnt}**")

    props_used = validation.get("props_used") or {}
    if props_used:
        pool = validation.get("prop_pool") or PROP_INVENTORY
        lines.extend(["", "## Props to Print (drop-on, no clips)", "| Prop | Needed | Standard pool | Print extra |", "|---|---:|---:|---:|"])
        for sku, cnt in props_used.items():
            extra = max(0, cnt - pool.get(sku, 0))
            lines.append(f"| {TILE_CATALOG.get(sku, {}).get('label', sku)} (`{sku}`) | {cnt} | {pool.get(sku, 0)} | {extra or ''} |")
        lines.extend(["", "## Prop Placement (set these on top of the finished floor)", "| Prop | Grid (X, Y) | Rotation | Label | Rules |", "|---|---|---:|---|---|"])
        for p in placements:
            spec = TILE_CATALOG.get(p["sku"], {})
            if spec.get("category") == "prop":
                lines.append(f"| {spec['label']} | `({p['x']}, {p['y']})` | {p.get('rotation', 0)}° | {p.get('label', '')} | {spec.get('mechanics', '')} |")

    lines.extend(["", "## Tile Placement Table", "| # | SKU | Grid (X, Y) | Rotation | Label |", "|---:|---|---|---:|---|"])
    i = 0
    for p in placements:
        if TILE_CATALOG.get(p["sku"], {}).get("category") == "prop":
            continue
        i += 1
        lines.append(f"| {i} | `{p['sku']}` | `({p['x']}, {p['y']})` | {p.get('rotation', 0)}° | {p.get('label', '')} |")
    return "\n".join(lines)

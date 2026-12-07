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
}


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
        "color": spec["color"],
        "gx": gx,
        "gy": gy,
        "borders": [s, n, w, e],
        "door_notches": notches,
        "rotation": rot,
    }


def scaled_inventory(multiplier: int = 1, custom_inventory: Optional[Dict[str, int]] = None) -> Dict[str, int]:
    if custom_inventory:
        inv = {k: int(custom_inventory.get(k, v)) for k, v in DEFAULT_INVENTORY.items()}
        for k, v in custom_inventory.items():
            if k not in inv:
                inv[k] = int(v)
        return inv
    mult = max(1, int(multiplier or 1))
    return {k: v * mult for k, v in DEFAULT_INVENTORY.items()}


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

    for idx, p in enumerate(placements or []):
        sku = p.get("sku", "")
        if sku not in TILE_CATALOG:
            errors.append(f"Tile #{idx + 1}: unknown SKU '{sku}'.")
            continue
        used[sku] = used.get(sku, 0) + 1
        spec = rotate_tile_spec(sku, p.get("rotation", 0))
        x, y = int(p.get("x", 0)), int(p.get("y", 0))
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
    delta_over_standard: Dict[str, int] = {}
    for sku, std_cap in DEFAULT_INVENTORY.items():
        cur_u = clips_needed if sku == "openlock_clip" else used.get(sku, 0)
        if cur_u > std_cap:
            delta_over_standard[sku] = cur_u - std_cap

    required_bundles = 1
    for sku, std_cap in DEFAULT_INVENTORY.items():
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
        "standard_tile_cap": STANDARD_FLOOR_TILE_COUNT,
        "standard_strip_cap": STANDARD_STRIP_COUNT,
        "standard_clip_cap": STANDARD_CLIP_COUNT,
        "delta_over_standard": delta_over_standard,
        "required_bundles": required_bundles,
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
    if spec["category"] != "strip":
        for p in placements:
            ps = rotate_tile_spec(p["sku"], p.get("rotation", 0))
            if ps["category"] == "strip":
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


def generate_floor(params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Procedurally generate a 2-inch snapped floor layout respecting inventory caps."""
    p = params or {}
    seed = int(p.get("seed") or random.randint(1000, 99999))
    rng = random.Random(seed)
    party_size = max(0, min(4, int(p.get("party_size", 4))))
    arena_type = p.get("arena_type", "std")  # std | mega | none
    include_franchise = bool(p.get("include_franchise_hall", True))
    bundle_mult = max(1, int(p.get("bundle_multiplier", 1)))
    inv = scaled_inventory(bundle_mult, p.get("custom_inventory"))
    avail = copy.deepcopy(inv)
    placements: List[Dict[str, Any]] = []

    # Everything sits OY squares lower so the 12-deep Franchise Hall north of the spine stays at y >= 0.
    OY = 4

    # 1. Place Safe Room Hub on the West side (x=6 leaves room for pods)
    _place_safe_room_hub(placements, avail, 6, 6 + OY, party_size=party_size, label="Safe Room Hub")

    # 2. Route arterial corridor Eastward from Entry Junction (8, 12 + OY) -> Boss Arena
    cx = 10
    cy = 12 + OY
    for _ in range(2):
        if _try_place(placements, avail, "2x6_corridor", cx, cy, 0, label="Main Tunnel"):
            cx += 6
        elif _try_place(placements, avail, "2x4_corridor", cx, cy, 0, label="Tunnel"):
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
                    _try_place(placements, avail, "6x6_open_end", cx - 2, cy - 16, 180, label="Franchise Hall N")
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

    val = validate_layout(placements, inv)
    return {
        "ok": True,
        "seed": seed,
        "inventory": inv,
        "placements": placements,
        "validation": val,
    }


def generate_from_hub(
    hub: Dict[str, Any],
    nodes: List[Dict[str, Any]],
    beats: Optional[List[Dict[str, Any]]] = None,
    params: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build a physical tile layout mapped to every Micro Node and Session Beat in a Hub."""
    p = params or {}
    auto_scale = p.get("auto_scale", True)
    bundle_mult = max(1, int(p.get("bundle_multiplier", 1)))
    inv = scaled_inventory(bundle_mult, p.get("custom_inventory"))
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
        is_hall = any(k in (nd.get("node_type") or "").lower() for k in ("settlement", "hall", "franchise"))
        # Halls always go north of the spine; other rooms alternate north/south
        north = is_hall or idx % 2 == 0

        _try_place(placements, avail, "2x4_corridor", cx, cy, 0, label="Corridor", auto_expand=auto_scale)
        cx += 4
        # T-Junction: rotation 0 = S closed (branch opens north); 180 = N closed (branch opens south)
        _try_place(placements, avail, "2x2_t_junction", cx, cy, 0 if north else 180, label="Junction", auto_expand=auto_scale)

        if is_hall:
            # 6x12 hall: two open ends facing each other; double doors through its south wall onto the junction
            if _try_place(placements, avail, "6x6_open_end", cx - 2, cy - 6, 0, label=lbl, node_id=nid, beat_ids=nb_ids, auto_expand=auto_scale):
                _try_place(placements, avail, "6x6_open_end", cx - 2, cy - 12, 180, label=lbl, node_id=nid, beat_ids=nb_ids, auto_expand=auto_scale)
                _try_place(placements, avail, "strip_2x1_double_door", cx, cy - 1, 0, label="Hall Doors", auto_expand=auto_scale)
                _place_beat_strips(nd, cx - 2, cy - 6)
        elif north:
            # Notch is South offset 2 at rotation 0 -> doorway lands on the junction's column cx
            if _try_place(placements, avail, "6x6_safe_room_1door", cx - 2, cy - 6, 0, label=lbl, node_id=nid, beat_ids=nb_ids, auto_expand=auto_scale):
                _place_notch_doors(placements, avail, placements[-1], label="Room Door", auto_expand=auto_scale)
                _place_beat_strips(nd, cx - 2, cy - 6)
            elif _try_place(placements, avail, "4x4_open_fill", cx - 1, cy - 4, 0, label=lbl, node_id=nid, beat_ids=nb_ids, auto_expand=auto_scale):
                _place_beat_strips(nd, cx - 1, cy - 4)
        else:
            # At rotation 180 the notch is North offset 3; room x = cx - 2 (on the 2" grid) puts the doorway
            # on column cx + 1, inside the 2-wide junction
            if _try_place(placements, avail, "6x6_safe_room_1door", cx - 2, cy + 2, 180, label=lbl, node_id=nid, beat_ids=nb_ids, auto_expand=auto_scale):
                _place_notch_doors(placements, avail, placements[-1], label="Room Door", auto_expand=auto_scale)
                _place_beat_strips(nd, cx - 2, cy + 2)
            elif _try_place(placements, avail, "4x4_open_fill", cx - 1, cy + 2, 0, label=lbl, node_id=nid, beat_ids=nb_ids, auto_expand=auto_scale):
                _place_beat_strips(nd, cx - 1, cy + 2)
        cx += 2

    # 3. Boss Arena (skipped when "None" is chosen and the hub has no boss node to map)
    bn = boss_nodes[0] if boss_nodes else None
    want_arena = bn is not None or p.get("arena_type", "std") != "none"
    if want_arena and _try_place(placements, avail, "2x6_corridor", cx, cy, 0, label="Boss Approach", auto_expand=auto_scale):
        cx += 6

    mega = p.get("arena_type") == "mega"
    if auto_scale:
        avail["8x8_arena_corner"] = max(avail.get("8x8_arena_corner", 0), 4)
        if mega:
            avail["8x8_arena_edge"] = max(avail.get("8x8_arena_edge", 0), 2)
    if want_arena and _place_boss_arena(
        placements,
        avail,
        cx,
        max(2, cy - 8),
        mega=mega,
        label=_node_label(bn, "Boss Arena"),
        node_id=(bn.get("id") if bn else ""),
    ):
        bn_bids = [b.get("id", "") for b in beats_by_node.get(bn.get("id", "") if bn else "", [])]
        if bn_bids:
            for pl in placements:
                if pl.get("node_id") == (bn.get("id") if bn else ""):
                    pl["beat_ids"] = bn_bids
        _try_place(placements, avail, "strip_2x1_double_door", cx, cy, 90, label="Boss Gate", auto_expand=auto_scale)
        _place_beat_strips(bn, cx + 2, max(2, cy - 6))

    # When auto_scale is enabled, compute effective inventory needed so validation reflects actual bundle demand
    val_pre = validate_layout(placements, inv)
    eff_mult = max(bundle_mult, val_pre.get("required_bundles", 1)) if auto_scale else bundle_mult
    eff_inv = scaled_inventory(eff_mult, p.get("custom_inventory"))
    val = validate_layout(placements, eff_inv)

    return {
        "ok": True,
        "seed": int(p.get("seed") or 0),
        "hub_id": hub.get("id", ""),
        "auto_scaled_bundles": eff_mult,
        "nodes_mapped": len(nodes),
        "beats_mapped": len(beats or []),
        "inventory": eff_inv,
        "placements": placements,
        "validation": val,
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

    lines.extend(["", "## Placement Table", "| # | SKU | Grid (X, Y) | Rotation | Label |", "|---:|---|---|---:|---|"])
    for i, p in enumerate(placements, 1):
        lines.append(f"| {i} | `{p['sku']}` | `({p['x']}, {p['y']})` | {p.get('rotation', 0)}° | {p.get('label', '')} |")
    return "\n".join(lines)

"""Pure Blender (`bpy`) deterministic 4-level semantic group & SketchUp Tag classifier.

ONLY imports Python stdlib and `bpy`; NEVER imports `hd` or third-party `.venv` packages.
"""

from __future__ import annotations

import json
import re

import bpy  # type: ignore[import-not-found]

CAT_CEIL = "01_吊顶系统_Ceilings"
CAT_WALL = "02_墙体门窗_Walls_Openings"
CAT_FLOOR = "03_地面铺装_Floors_Rugs"
CAT_MILL = "04_定制木作_Custom_Millwork"
CAT_FURN = "05_活动家具_Loose_Furniture"
CAT_DECOR = "06_灯具五金软装_Fixtures_Decor"

MILLWORK_SYMS = {
    "feature_wall", "sill", "sink_cabinet", "cooktop_cabinet", "fireplace", "screen",
    "tatami", "open_shelf", "wall_cabinet", "hood_wall_cab", "study_wall_cab",
    "tatami_wardrobe", "integrated_study_desk",
}
_FRONT_TOKENS = (
    "Door", "LowDoor", "UpDoor", "TallDoor", "WallDoor", "TallCol", "OvenLow", "OvenUp",
    "VanDr", "MirDoor", "BayDoor", "BayDrw", "BayUpDoor", "BayFridgeDoor", "Front_",
    "StL", "StR", "RlT", "RlB", "TopR", "BotR", "Sl_", "Flute",
)
_HW_TOKENS = (
    "Pull", "LED", "Tap", "Faucet", "Drain", "Bake3D", "Steam3D", "OvBody", "StBody",
    "OvPull", "StPull", "AppDiv", "BayApp", "Coffee", "BayCf", "FireFlame", "FireEmber", "Vapor",
)
_VIGNETTE_TOKENS = (
    "BkA", "BkB", "BkC", "Bk_", "VsA", "VsB", "VsC", "Vase", "BayBk", "BayVs", "BayNicheVs",
    "BayNicheJar", "SbLamp", "SbBooks", "SbFloral", "VanBottles", "VanDeskBottles", "ArtFrame", "ArtMat", "ArtCanvas",
)


def _clean(label: str) -> str:
    return re.sub(r"[\s/\\:|]+", "_", label.strip()).strip("_") or "Unassigned"


def build_group_context(data: dict[str, object] | None, item_ids: list[str] | None = None, mw_ids: set[str] | None = None, dc_ids: set[str] | None = None) -> dict[str, object]:
    """Pre-index room labels, item specs, opening rooms, rugs & fused counters from resolved JSON."""
    rooms: dict[str, str] = {}
    items: dict[str, dict[str, object]] = {}
    mw_set: set[str] = set(mw_ids or set())
    dc_set: set[str] = set(dc_ids or set())
    san_set: set[str] = set()
    op_kinds: dict[str, str] = {}
    rug_rooms: dict[str, str] = {}
    fc_items: dict[str, str] = {}

    if isinstance(data, dict):
        for r in data.get("rooms", []):  # type: ignore[union-attr]
            rid = str(r["id"])
            rooms[rid] = f"Room_{rid}_{_clean(str(r.get('name') or rid))}"
        for op in data.get("active_openings", []):  # type: ignore[union-attr]
            op_kinds[str(op["id"])] = str(op.get("kind") or "door")
        for it in data.get("items", []):  # type: ignore[union-attr]
            iid, cat, sym, nm = str(it["id"]), str(it.get("category") or ""), str(it.get("symbol") or ""), str(it.get("name") or "")
            items[iid] = it
            if sym in {"curtain", "sheer"} or "窗帘" in nm or "纱帘" in nm:
                dc_set.add(iid)
            elif sym in {"shower_3panel", "shower_l", "shower_arc", "bathtub"} or (cat == "sanitary" and ("马桶" in nm or "淋浴" in nm or "浴缸" in nm or it.get("asset_id"))):
                san_set.add(iid)
            elif cat in {"wardrobe", "cabinet", "sanitary"} or it.get("lod200") is not None or sym in MILLWORK_SYMS or (cat == "table" and "岛" in nm):
                mw_set.add(iid)
        hs = data.get("hardscape")
        if isinstance(hs, dict):
            for rg in hs.get("rugs", []):  # type: ignore[union-attr]
                if rg.get("id") and rg.get("room_id"):
                    rug_rooms[str(rg["id"])] = str(rg["room_id"])
            for fc in hs.get("fused_counters", []):  # type: ignore[union-attr]
                cands = list(fc.get("item_ids") or [])
                if fc.get("id") and cands:
                    fc_items[str(fc["id"])] = str(cands[0])

    all_ids = sorted(set(items.keys()) | set(item_ids or []), key=len, reverse=True)
    sorted_rids = sorted(rooms.keys(), key=len, reverse=True)
    sorted_oids = sorted(op_kinds.keys(), key=len, reverse=True)
    return {
        "rooms": rooms, "sorted_rids": sorted_rids, "items": items, "sorted_iids": all_ids,
        "mw_ids": mw_set, "dc_ids": dc_set, "san_ids": san_set,
        "op_kinds": op_kinds, "sorted_oids": sorted_oids, "rug_rooms": rug_rooms, "fc_items": fc_items,
    }


def _room_label(rid: str, rooms: dict[str, str]) -> str:
    return rooms.get(rid) or (f"Room_{rid}" if rid else "00_公共全域_Global")


def _match_suffix_id(name: str, candidates: list[str]) -> str:
    for cid in candidates:
        if name.endswith(f"_{cid}") or f"_{cid}_" in name:
            return cid
    return ""


def _millwork_subrole(prefix: str) -> tuple[str, str]:
    if any(tok in prefix for tok in _HW_TOKENS):
        return ("03_Hardware_五金灯带电器", "04c_木作五金灯带_Hardware")
    if any(tok in prefix for tok in _VIGNETTE_TOKENS):
        return ("04_Vignettes_柜内台面陈列", "04d_木作柜内陈列_Vignettes")
    if any(tok in prefix for tok in _FRONT_TOKENS) or prefix.endswith("Ch"):
        return ("02_Fronts_门板抽面", "04b_木作门板抽面_Doors")
    return ("01_Carcass_柜体骨架与台面", "04a_木作柜体骨架_Carcass")


def classify_scene_object(obj_name: str, ctx: dict[str, object]) -> tuple[list[str], str]:
    """Map any Blender scene object name to `(group_path, skp_tag)` deterministically."""
    rooms: dict[str, str] = ctx["rooms"]  # type: ignore[assignment]
    items: dict[str, dict[str, object]] = ctx["items"]  # type: ignore[assignment]
    iids: list[str] = ctx["sorted_iids"]  # type: ignore[assignment]
    rids: list[str] = ctx["sorted_rids"]  # type: ignore[assignment]
    oids: list[str] = ctx["sorted_oids"]  # type: ignore[assignment]
    mw_ids: set[str] = ctx["mw_ids"]  # type: ignore[assignment]
    dc_ids: set[str] = ctx["dc_ids"]  # type: ignore[assignment]
    san_ids: set[str] = ctx["san_ids"]  # type: ignore[assignment]

    # 1. Segmented Walls & Structure
    if obj_name.startswith("Wall_Ext_"):
        wid = obj_name[len("Wall_Ext_"):]
        return ([CAT_WALL, "01_外围承重墙_Exterior_Walls", f"Wall_{wid}"], "02a_外围承重墙_Exterior_Walls")
    if obj_name.startswith("Wall_Int_"):
        wid = obj_name[len("Wall_Int_"):]
        return ([CAT_WALL, "02_室内隔墙_Interior_Walls", f"Wall_{wid}"], "02b_室内隔墙_Interior_Walls")
    if obj_name in {"WallShell", "FoundationPlinth"}:
        return ([CAT_WALL, "Structure"], CAT_WALL)

    # 2. Chandelier ceiling mounts belong with the dining chandelier in Fixtures/Lighting
    if obj_name.startswith(("Ceiling_Ch", "Chand_", "Asset_Chand_")):
        iid = _match_suffix_id(obj_name, iids)
        rid = str((items.get(iid) or {}).get("room_id") or "")
        return ([CAT_DECOR, _room_label(rid, rooms), f"02_吊灯总成_Chandelier_{iid or 'main'}"], "06b_灯具开关_Lighting_Switches")

    # 3. Ceilings (grouped per room -> Ceilings vs Ceiling_Lights)
    if obj_name.startswith("Ceiling_"):
        rid = _match_suffix_id(obj_name, rids) or obj_name.split("_")[1]
        is_lt = any(k in obj_name for k in ("_DLTrim_", "_DLCup_", "_DLLens_", "_CoveLED", "_PelmetLED", "_LinTrack", "_LinBlade_"))
        sub = "Ceiling_Lights" if is_lt else "Ceilings"
        tag = "01b_吊顶射灯灯带_Ceiling_Lights" if is_lt else CAT_CEIL
        return ([CAT_CEIL, _room_label(rid, rooms), sub], tag)

    # 4. Floors, Skirting, Thresholds & Area Rugs
    if obj_name == "Floor_Thresholds" or obj_name.startswith("Obs_Threshold"):
        return ([CAT_FLOOR, "00_全屋过门石_Thresholds"], CAT_FLOOR)
    if obj_name.startswith(("Floor_", "Obs_Skirt", "Obs_BathTile")):
        rid = _match_suffix_id(obj_name, rids) or obj_name.split("_")[-1]
        return ([CAT_FLOOR, _room_label(rid, rooms), "Floors"], CAT_FLOOR)
    if obj_name.startswith("Obs_Rug"):
        rg_id = obj_name.split("_", 2)[-1]
        rid = str(ctx["rug_rooms"].get(rg_id) or _match_suffix_id(obj_name, rids))  # type: ignore[attr-defined]
        return ([CAT_FLOOR, _room_label(rid, rooms), f"02_块毯_Rug_{rg_id}"], "03b_块毯软装_Area_Rugs")

    # 5. Curtains, Wall Switches, Olive Trees, Windows, Doors & Glass Partitions
    if obj_name.startswith(("Obs_FullSheer_", "Obs_SideDrape", "CurtainWave_")):
        iid = _match_suffix_id(obj_name, iids)
        rid = str((items.get(iid) or {}).get("room_id") or "") if iid else (_match_suffix_id(obj_name, rids) or "")
        return ([CAT_DECOR, _room_label(rid, rooms), "01_窗帘纱帘_Curtains"], "06a_窗帘布艺_Curtains")
    if obj_name.startswith("Obs_Switch"):
        oid = _match_suffix_id(obj_name, oids) or obj_name.split("_")[-1]
        return ([CAT_DECOR, "00_公共全域_Global", f"02_开关面板_Switches_{oid}"], "06b_灯具开关_Lighting_Switches")
    if obj_name.startswith("Asset_OliveTree_"):
        rid = _match_suffix_id(obj_name, rids) or obj_name[len("Asset_OliveTree_"):]
        return ([CAT_DECOR, _room_label(rid, rooms), "03_挂画花艺绿植_Art_Decor"], "06c_挂画绿植软装_Art_Decor")
    if obj_name.startswith(("WindowGlass", "Obs_Win")):
        oid = _match_suffix_id(obj_name, oids) or ("Glass" if obj_name == "WindowGlass" else obj_name.split("_")[-1])
        return ([CAT_WALL, "03_窗户系统_Windows", f"Window_{oid}"], "02c_门窗隔断_Openings")
    if obj_name.startswith(("Obs_Door", "Obs_DrRos", "Obs_DrLev")):
        oid = _match_suffix_id(obj_name, oids) or obj_name.split("_")[-1]
        return ([CAT_WALL, "04_室内门总成_Doors", f"Door_{oid}"], "02c_门窗隔断_Openings")
    if obj_name.startswith(("Obs_Head_", "Obs_Jamb", "Obs_PartGlass_", "Obs_Grid", "Obs_Slide")):
        oid = _match_suffix_id(obj_name, oids) or obj_name.split("_")[-1]
        return ([CAT_WALL, "05_玻璃移门隔断_Partitions", f"Partition_{oid}"], "02c_门窗隔断_Openings")

    # 6. Fused Monolithic Countertops -> bind to their first millwork cabinet item
    if obj_name.startswith("CounterMono_"):
        fc_id = obj_name[len("CounterMono_"):]
        iid = str(ctx["fc_items"].get(fc_id) or "")  # type: ignore[attr-defined]
        if iid:
            it = items.get(iid) or {}
            rid = str(it.get("room_id") or "")
            ulabel = f"Item_{iid}_{_clean(str(it.get('name') or iid))}"
            return ([CAT_MILL, _room_label(rid, rooms), ulabel, "01_Carcass_柜体骨架与台面"], "04a_木作柜体骨架_Carcass")
        return ([CAT_MILL, "00_公共全域_Global", f"Counter_{fc_id}", "01_Carcass_柜体骨架与台面"], "04a_木作柜体骨架_Carcass")

    # 7. Item-owned parts, furniture, sconces, gallery art & tabletop decor
    iid = _match_suffix_id(obj_name, iids)
    if iid:
        it = items.get(iid) or {}
        rid = str(it.get("room_id") or "")
        rlabel = _room_label(rid, rooms)
        nm_clean = _clean(str(it.get("name") or ""))
        ulabel = f"Item_{iid}_{nm_clean}" if nm_clean else f"Item_{iid}"
        prefix = obj_name[: obj_name.rfind(f"_{iid}")] if f"_{iid}" in obj_name else obj_name

        if obj_name.startswith(("Obs_Sc", "Asset_Sconce_", "Asset_DeskLamp_", "DeskLamp_")):
            return ([CAT_DECOR, rlabel, "02_主灯壁灯台灯_Lighting"], "06b_灯具开关_Lighting_Switches")
        if obj_name.startswith(("Obs_Gal", "GalleryCanvas_", "Asset_Din", "Asset_Cof", "Asset_Tea", "DinTray_", "DinVase_", "CofTray_", "CofBooks_", "TeaVase_")):
            return ([CAT_DECOR, rlabel, "03_挂画花艺绿植_Art_Decor"], "06c_挂画绿植软装_Art_Decor")
        if iid in dc_ids:
            return ([CAT_DECOR, rlabel, "01_窗帘纱帘_Curtains"], "06a_窗帘布艺_Curtains")
        if iid in san_ids:
            return ([CAT_DECOR, rlabel, f"04_卫浴洁具_{ulabel}"], "06d_卫浴洁具_Sanitary")
        if iid in mw_ids:
            sub_role, sub_tag = _millwork_subrole(prefix)
            return ([CAT_MILL, rlabel, ulabel, sub_role], sub_tag)
        return ([CAT_FURN, rlabel, ulabel], CAT_FURN)

    if obj_name.startswith(("Obs_Gal", "GalleryCanvas_")):
        return ([CAT_DECOR, "00_公共全域_Global", "03_挂画花艺绿植_Art_Decor"], "06c_挂画绿植软装_Art_Decor")
    return ([CAT_WALL, "Structure"], CAT_WALL)


def organize_blend_collections_and_tags(data: dict[str, object]) -> int:
    """Stamp `hd_group_path`/`hd_skp_tag` on all scene meshes and organize 3-level nested Blender Collections."""
    ctx = build_group_context(data)
    root_col = bpy.context.scene.collection
    col_cache: dict[tuple[str, ...], object] = {}

    def _ensure_col(path_seq: tuple[str, ...]):
        if path_seq in col_cache:
            return col_cache[path_seq]
        parent = root_col if len(path_seq) == 1 else _ensure_col(path_seq[:-1])
        if len(path_seq) == 1:
            cname = path_seq[0]
        elif len(path_seq) == 2:
            cname = f"{path_seq[0][:2]}_{path_seq[1]}"
        else:
            r_short = path_seq[1].replace("Room_", "")[:16]
            cname = f"{path_seq[0][:2]}_{r_short}_{path_seq[2]}"[:62]
        col = bpy.data.collections.get(cname) or bpy.data.collections.new(cname)
        if col.name not in parent.children:  # type: ignore[attr-defined]
            parent.children.link(col)  # type: ignore[attr-defined]
        col_cache[path_seq] = col
        return col

    tagged = 0
    for obj in list(bpy.data.objects):
        if obj.type != "MESH" or not obj.users_collection or obj.name.startswith("_Tpl_"):
            continue
        gpath, skp_tag = classify_scene_object(obj.name, ctx)
        obj["hd_group_path"] = json.dumps(gpath, ensure_ascii=False)
        obj["hd_skp_tag"] = skp_tag
        target_col = _ensure_col(tuple(gpath[:3]))
        if obj.name not in target_col.objects:  # type: ignore[attr-defined]
            target_col.objects.link(obj)  # type: ignore[attr-defined]
        for old_c in list(obj.users_collection):
            if old_c != target_col:
                old_c.objects.unlink(obj)
        tagged += 1
    return tagged

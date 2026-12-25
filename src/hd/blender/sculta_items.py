"""Orientation-aware (+Y front) white-model item & split-door millwork compiler for Sculta floor clay."""

from __future__ import annotations

import math
import re

from pydantic import BaseModel

from hd.schema import SceneItem

MILLWORK_SYMS = {
    "feature_wall", "sill", "sink_cabinet", "cooktop_cabinet", "fireplace", "screen",
    "tatami", "open_shelf", "wall_cabinet", "hood_wall_cab", "study_wall_cab",
    "tatami_wardrobe", "integrated_study_desk",
}
CLAY_TONES: dict[str, tuple[tuple[float, float, float], float]] = {
    "wall_ext": ((0.88, 0.86, 0.83), 0.75),
    "wall_int": ((0.92, 0.90, 0.87), 0.78),
    "floor": ((0.82, 0.79, 0.75), 0.82),
    "ceiling": ((0.95, 0.94, 0.92), 0.85),
    "frame": ((0.42, 0.40, 0.38), 0.45),
    "glass": ((0.84, 0.91, 0.94), 0.15),
    "door_leaf": ((0.86, 0.82, 0.76), 0.55),
    "obstacle": ((0.64, 0.62, 0.60), 0.70),
    "carcass": ((0.76, 0.71, 0.65), 0.62),
    "fronts": ((0.90, 0.87, 0.82), 0.50),
    "furniture": ((0.85, 0.83, 0.79), 0.68),
    "sanitary": ((0.95, 0.95, 0.94), 0.30),
}


class ClayBoxPart(BaseModel):
    """Deterministic oriented 3D box/polygon prism primitive shared by `.sculta` script and `.dae` SU white-model."""

    var_name: str
    display_name: str
    center_mm: tuple[float, float, float]
    size_mm: tuple[float, float, float]
    rot_deg: float = 0.0
    tone: str = "furniture"
    bevel_mm: float = 0.0
    room_id: str | None = None
    group_path: list[str]
    skp_tag: str
    cuts: list[tuple[tuple[float, float, float], tuple[float, float, float], float]] = []
    ring_xy_mm: list[tuple[float, float]] | None = None


def sculta_ident(raw: str) -> str:
    """Normalize a raw name into a valid Sculta-Pipe variable identifier."""
    s = re.sub(r"[^A-Za-z0-9_]+", "_", raw.strip()).strip("_")
    return f"p_{s}" if (not s or s[0].isdigit()) else s


def clean_label(raw: str) -> str:
    """Sanitize a Chinese/English display label for group paths."""
    return re.sub(r"[\s/\\:|]+", "_", raw.strip()).strip("_") or "Unassigned"


def _wpos(px: float, py: float, pz: float, rot_deg: float, lx: float, ly: float, lz: float) -> tuple[float, float, float]:
    rad = math.radians(rot_deg)
    c, s = math.cos(rad), math.sin(rad)
    return (round(px + lx * c - ly * s, 2), round(py + lx * s + ly * c, 2), round(pz + lz, 2))


def compile_item_clay_parts(it: SceneItem, rlbl: str) -> list[ClayBoxPart]:
    """Compile one `SceneItem` into orientation-aware white-model parts (split Carcass/Doors for millwork)."""
    if it.computed_transform is None:
        return []
    tf = it.computed_transform
    w, d, h = (float(v) for v in it.size_mm)
    px, py, pz, rot = float(tf.x_mm), float(tf.y_mm), float(tf.z_mm), float(tf.rot_deg)
    iid, nm, cat, sym = it.id, clean_label(it.name or it.id), it.category, str(it.symbol or "")
    ulbl, rid = f"Item_{iid}_{nm}", it.room_id
    out: list[ClayBoxPart] = []

    def _box(sub_id: str, lx: float, ly: float, lz: float, sx: float, sy: float, sz: float, tone: str, gpath: list[str], tag: str, da: float = 0.0, bev: float = 1.5, cuts=None):
        out.append(ClayBoxPart(
            var_name=sculta_ident(f"{sub_id}_{iid}"), display_name=f"{sub_id}_{iid}",
            center_mm=_wpos(px, py, pz, rot, lx, ly, lz), size_mm=(round(max(4.0, sx), 2), round(max(4.0, sy), 2), round(max(4.0, sz), 2)),
            rot_deg=round(rot + da, 2), tone=tone, bevel_mm=bev, room_id=rid, group_path=gpath, skp_tag=tag, cuts=cuts or [],
        ))

    is_mw = cat in {"wardrobe", "cabinet"} or it.lod200 is not None or sym in MILLWORK_SYMS
    if sym in {"curtain", "sheer"}:
        _box("CurtainMass", 0.0, 0.0, h / 2.0, w, max(35.0, d), h, "ceiling", ["06_灯具五金软装_Fixtures_Decor", rlbl, "01_窗帘纱帘_Curtains"], "06a_窗帘布艺_Curtains")
        return out
    if is_mw:
        lod = it.lod200
        toe = float(lod.toe_kick_mm if lod is not None else 85.0) if (pz < 200.0 and h >= 550.0) else 0.0
        cnt = max(1, int(lod.door_count if (lod and lod.door_count) else max(2, round(w / 480.0))))
        fstyle = str(lod.front_style if lod is not None else "solid_doors")
        gp_c = ["04_定制木作_Custom_Millwork", rlbl, ulbl, "01_Carcass_柜体骨架与台面"]
        gp_d = ["04_定制木作_Custom_Millwork", rlbl, ulbl, "02_Fronts_门板抽面"]
        if it.polygon_mm and len(it.polygon_mm) >= 3:
            ring = [(round(float(p[0]), 2), round(float(p[1]), 2)) for p in it.polygon_mm]
            xs, ys = [p[0] for p in ring], [p[1] for p in ring]
            cx_p, cy_p = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0
            sx_p, sy_p = max(20.0, max(xs) - min(xs)), max(20.0, max(ys) - min(ys))
            out.append(ClayBoxPart(
                var_name=sculta_ident(f"Carcass_Poly_{iid}"), display_name=f"Carcass_Poly_{iid}",
                center_mm=(round(cx_p, 2), round(cy_p, 2), round(pz + h / 2.0, 2)),
                size_mm=(round(sx_p, 2), round(sy_p, 2), round(h, 2)), rot_deg=0.0,
                tone="carcass", bevel_mm=1.5, room_id=rid, group_path=gp_c, skp_tag="04a_木作柜体骨架_Carcass", ring_xy_mm=ring,
            ))
            return out
        if toe >= 20.0:
            _box("Carcass_Toe", 0.0, -20.0, toe / 2.0, w, max(50.0, d - 40.0), toe, "frame", gp_c, "04a_木作柜体骨架_Carcass", bev=0.0)
        body_h, door_t = max(40.0, h - toe), 18.0
        cuts: list[tuple[tuple[float, float, float], tuple[float, float, float], float]] = []
        if sym == "sink_cabinet" or "水槽" in nm or "台盆" in nm:
            cuts.append((_wpos(px, py, pz, rot, 0.0, 15.0, h - 85.0), (min(520.0, w * 0.56), min(360.0, d * 0.58), 180.0), rot))
        elif fstyle == "middle_open" and h >= 1800.0:
            cuts.append((_wpos(px, py, pz, rot, 0.0, 22.0, 1180.0), (max(120.0, w - 44.0), max(80.0, d), 620.0), rot))
        elif (fstyle == "open_shelf" or sym == "open_shelf") and w >= 120.0 and body_h >= 240.0:
            cuts.append((_wpos(px, py, pz, rot, 0.0, 22.0, toe + body_h / 2.0), (max(80.0, w - 44.0), max(40.0, d - 18.0), max(120.0, body_h - 44.0)), rot))
        _box("Carcass_Body", 0.0, -door_t / 2.0, toe + body_h / 2.0, w, max(40.0, d - door_t), body_h, "carcass", gp_c, "04a_木作柜体骨架_Carcass", cuts=cuts)
        if fstyle == "open_shelf" or sym == "open_shelf":
            n_sh = max(2, min(6, round(body_h / 380.0) - 1))
            for k in range(1, n_sh + 1):
                sz_k = toe + 22.0 + (body_h - 44.0) * k / (n_sh + 1)
                _box(f"Carcass_Shelf_{k}", 0.0, -10.0, sz_k, max(80.0, w - 40.0), max(40.0, d - 32.0), 20.0, "carcass", gp_c, "04a_木作柜体骨架_Carcass", bev=0.5)
        elif sym not in {"feature_wall", "sill"}:
            bays = list(lod.bays) if (lod and lod.bays) else []
            if ("斗柜" in nm) or (bool(bays) and all(b.kind == "drawers" for b in bays) and (lod is not None and lod.door_count == 1)):
                n_drw = len(bays) if len(bays) >= 3 else max(4, min(6, round(body_h / 200.0)))
                d_gap, dw = 8.0, max(60.0, w - 6.0)
                dh = max(45.0, (body_h - d_gap * (n_drw + 1)) / n_drw)
                for k in range(n_drw):
                    lz = toe + d_gap + dh / 2.0 + k * (dh + d_gap)
                    _box(f"Drawer_{k}", 0.0, d / 2.0 - 8.0, lz, dw, door_t + 2.0, dh, "fronts", gp_d, "04b_木作门板抽面_Doors", bev=2.5)
                    _box(f"Drawer_Pull_{k}", 0.0, d / 2.0 + 6.0, lz + dh * 0.14, min(220.0, dw * 0.28), 10.0, 12.0, "frame", gp_d, "04b_木作门板抽面_Doors", bev=0.0)
            else:
                dw = max(60.0, (w - 2.0 * (cnt + 1)) / cnt)
                for k in range(cnt):
                    lx = -w / 2.0 + 2.0 + dw / 2.0 + k * (dw + 2.0)
                    if fstyle == "middle_open" and h >= 1800.0:
                        _box(f"Door_Low_{k}", lx, d / 2.0 - 9.0, toe + (870.0 - toe) / 2.0, dw, door_t, max(80.0, 868.0 - toe), "fronts", gp_d, "04b_木作门板抽面_Doors")
                        _box(f"Door_Up_{k}", lx, d / 2.0 - 9.0, 1490.0 + (h - 1490.0) / 2.0, dw, door_t, max(80.0, h - 1492.0), "fronts", gp_d, "04b_木作门板抽面_Doors")
                    else:
                        _box(f"Door_{k}", lx, d / 2.0 - 9.0, toe + body_h / 2.0, dw, door_t, max(60.0, body_h - 4.0), "fronts", gp_d, "04b_木作门板抽面_Doors")
        return out

    if cat == "sanitary":
        gp_s = ["06_灯具五金软装_Fixtures_Decor", rlbl, f"04_卫浴洁具_{ulbl}"]
        if "马桶" in nm or max(w, d) <= 820.0:
            _box("WC_Tank", 0.0, -d / 2.0 + 95.0, min(h, 760.0) / 2.0, w * 0.88, 190.0, min(h, 760.0), "sanitary", gp_s, "06d_卫浴洁具_Sanitary")
            _box("WC_Bowl", 0.0, 80.0, 200.0, w * 0.84, max(240.0, d - 190.0), 400.0, "sanitary", gp_s, "06d_卫浴洁具_Sanitary", bev=8.0)
        elif "淋浴" in nm or sym.startswith("shower"):
            _box("Shower_Curb", 0.0, d / 2.0 - 30.0, 25.0, w, 60.0, 50.0, "obstacle", gp_s, "06d_卫浴洁具_Sanitary")
            _box("Shower_Glass", 0.0, d / 2.0 - 30.0, h / 2.0, max(120.0, w - 20.0), 12.0, max(200.0, h - 50.0), "glass", gp_s, "06d_卫浴洁具_Sanitary", bev=0.0)
        else:
            cuts_v = [(_wpos(px, py, pz, rot, 0.0, 10.0, h - 80.0), (min(480.0, w * 0.52), min(340.0, d * 0.56), 170.0), rot)]
            _box("Vanity_Body", 0.0, 0.0, h / 2.0, w, d, h, "carcass", ["04_定制木作_Custom_Millwork", rlbl, ulbl, "01_Carcass_柜体骨架与台面"], "04a_木作柜体骨架_Carcass", cuts=cuts_v)
        return out

    gp_f, tag_f = ["05_活动家具_Loose_Furniture", rlbl, ulbl], "05_活动家具_Loose_Furniture"
    if cat == "sofa":
        sh, arm_w, bk_d = min(430.0, h * 0.52), min(180.0, w * 0.12), min(210.0, d * 0.24)
        _box("Sofa_Seat", 0.0, bk_d / 2.0, sh / 2.0, max(120.0, w - arm_w * 2), max(120.0, d - bk_d), sh, "furniture", gp_f, tag_f, bev=12.0)
        _box("Sofa_Back", 0.0, -d / 2.0 + bk_d / 2.0, h / 2.0, w, bk_d, h, "furniture", gp_f, tag_f, bev=12.0)
        for sgn, at in ((-1.0, "L"), (1.0, "R")):
            _box(f"Sofa_Arm{at}", sgn * (w / 2.0 - arm_w / 2.0), bk_d / 2.0, min(h * 0.78, 620.0) / 2.0, arm_w, max(120.0, d - bk_d), min(h * 0.78, 620.0), "furniture", gp_f, tag_f, bev=10.0)
    elif cat == "bed":
        mh, hb_d = min(460.0, h * 0.44), min(110.0, d * 0.06)
        _box("Bed_Base", 0.0, hb_d / 2.0, mh / 2.0, w, max(200.0, d - hb_d), mh, "furniture", gp_f, tag_f, bev=10.0)
        _box("Bed_Headboard", 0.0, -d / 2.0 + hb_d / 2.0, h / 2.0, w, hb_d, h, "carcass", gp_f, tag_f, bev=6.0)
    elif cat == "chair":
        sh = min(450.0, h * 0.54)
        _box("Chair_Seat", 0.0, 25.0, sh - 22.0, w, max(100.0, d - 50.0), 44.0, "furniture", gp_f, tag_f, bev=6.0)
        _box("Chair_Back", 0.0, -d / 2.0 + 25.0, sh + (h - sh) / 2.0, w, 46.0, max(80.0, h - sh), "furniture", gp_f, tag_f, bev=6.0)
        leg_h = max(80.0, sh - 44.0)
        for sx_s, sy_s, lt in ((-1, -1, "BL"), (-1, 1, "FL"), (1, -1, "BR"), (1, 1, "FR")):
            _box(f"Chair_Leg{lt}", sx_s * max(20.0, w / 2.0 - 42.0), sy_s * max(20.0, d / 2.0 - 42.0), leg_h / 2.0, 34.0, 34.0, leg_h, "frame", gp_f, tag_f, bev=0.0)
    elif cat in {"table", "desk"}:
        _box("Table_Top", 0.0, 0.0, h - 22.0, w, d, 44.0, "carcass", gp_f, tag_f, bev=4.0)
        for sx_s, sy_s, lt in ((-1, -1, "BL"), (-1, 1, "FL"), (1, -1, "BR"), (1, 1, "FR")):
            _box(f"Table_Leg{lt}", sx_s * (w / 2.0 - 55.0), sy_s * (d / 2.0 - 55.0), max(80.0, h - 44.0) / 2.0, 48.0, 48.0, max(80.0, h - 44.0), "frame", gp_f, tag_f, bev=0.0)
    elif cat == "appliance":
        if any(k in nm for k in ("洗", "烘")) or sym in {"washer", "dryer", "washer_dryer"}:
            _box("App_Body", 0.0, -8.0, h / 2.0, w, max(120.0, d - 16.0), h, "sanitary", gp_f, tag_f, bev=3.0)
            drums = [h * 0.28, h * 0.72] if h >= 1250.0 else [h * 0.48]
            for idx_d, dz in enumerate(drums):
                _box(f"App_Drum_{idx_d}", 0.0, d / 2.0 - 8.0, dz, min(420.0, w * 0.64), 22.0, min(420.0, h * (0.30 if len(drums) > 1 else 0.52)), "frame", gp_f, tag_f, bev=4.0)
        else:
            _box("App_Body", 0.0, -14.0, h / 2.0, w, max(120.0, d - 28.0), h, "carcass", gp_f, tag_f, bev=2.0)
            if w >= 720.0:
                dw = (w - 6.0) / 2.0
                for sgn, dt in ((-1.0, "L"), (1.0, "R")):
                    _box(f"App_Door{dt}", sgn * (dw / 2.0 + 1.5), d / 2.0 - 12.0, h / 2.0, dw, 24.0, max(100.0, h - 8.0), "sanitary", gp_f, tag_f, bev=2.0)
            elif h >= 1300.0:
                _box("App_DoorLow", 0.0, d / 2.0 - 12.0, h * 0.24, max(100.0, w - 4.0), 24.0, h * 0.46, "sanitary", gp_f, tag_f, bev=2.0)
                _box("App_DoorUp", 0.0, d / 2.0 - 12.0, h * 0.74, max(100.0, w - 4.0), 24.0, h * 0.50, "sanitary", gp_f, tag_f, bev=2.0)
            else:
                _box("App_Door", 0.0, d / 2.0 - 12.0, h / 2.0, max(100.0, w - 4.0), 24.0, max(100.0, h - 8.0), "sanitary", gp_f, tag_f, bev=2.0)
    else:
        _box("Mass_Block", 0.0, 0.0, h / 2.0, w, d, h, "furniture", gp_f, tag_f, bev=3.0)
    return out

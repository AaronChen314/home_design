"""Pure Blender (`bpy`) style-neutral 3D asset-backed furniture & clean architectural massing builders.

ONLY imports Python stdlib, `bpy_asset_loader`, `bpy_millwork`, `bpy_bays`, `bpy_bevel`, `bmesh`, and `bpy`; NEVER imports `hd`.
"""

from __future__ import annotations

import math

import bmesh  # type: ignore[import-not-found]
import bpy  # type: ignore[import-not-found]
from bpy_asset_loader import place_asset_glb, place_sub_asset, reset_asset_cache  # type: ignore[import-not-found]
from bpy_bays import build_seating_and_bed_3d, build_stacked_bays_cabinet_3d  # type: ignore[import-not-found]
import bpy_bevel  # type: ignore[import-not-found]
from bpy_bevel import bevel_mesh_object  # type: ignore[import-not-found]
from bpy_millwork import DOOR_GAP_M, _bevel_door, build_appliance_3d, build_cabinet_3d, build_loose_furniture_3d, build_shower_3d, build_undermount_counter, set_no_shadow  # type: ignore[import-not-found]


def reset_items_cache(resolved_json=None, state_path_str: str | None = None) -> None:
    reset_asset_cache(resolved_json, state_path_str)


def _extrude_world_poly(name: str, pts_mm: list[list[float]], z0_m: float, h_m: float, mat):
    pts = list(pts_mm[:-1]) if len(pts_mm) >= 2 and pts_mm[0] == pts_mm[-1] else list(pts_mm)
    if len(pts) < 3 or h_m <= 1e-4: return None
    bm = bmesh.new()
    verts = [bm.verts.new((float(p[0]) / 1000.0, float(p[1]) / 1000.0, z0_m)) for p in pts]
    res = bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=False, edges=[bm.edges.new((verts[i], verts[(i + 1) % len(verts)])) for i in range(len(verts))])
    if not (faces := [g for g in res.get("geom", []) if isinstance(g, bmesh.types.BMFace)]):
        bm.free(); return None
    ext = bmesh.ops.extrude_face_region(bm, geom=faces)
    bmesh.ops.translate(bm, verts=[g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)], vec=(0.0, 0.0, h_m))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(name); bm.to_mesh(mesh); bm.free()
    obj = bpy.data.objects.new(name, mesh)
    if mat is not None: obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    bevel_mesh_object(obj, width_m=0.002, segments=2)
    return obj


def _make_wave_curtain(name: str, px: float, py: float, pz: float, rz: float, w: float, d: float, h: float, mat) -> object:
    bm, along_x = bmesh.new(), (w >= d)
    span, amp, n_seg = (w if along_x else d), max(0.020, min(0.044, min(w, d) * 0.44)), 42
    bot_v, top_v = [], []
    for i in range(n_seg + 1):
        u, th = -span / 2.0 + span * (i / n_seg), (i / n_seg) * 6.0 * math.pi
        wave = amp * (0.78 * math.sin(th) + 0.22 * math.sin(3.0 * th))
        lx, ly = (u, wave) if along_x else (wave, u)
        bot_v.append(bm.verts.new((lx, ly, 0.0))); top_v.append(bm.verts.new((lx, ly, h)))
    for i in range(n_seg): bm.faces.new((bot_v[i], bot_v[i + 1], top_v[i + 1], top_v[i]))
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.005); bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(name); bm.to_mesh(mesh); bm.free()
    for poly in mesh.polygons: poly.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    obj.location, obj.rotation_euler = (px, py, pz), (0.0, 0.0, rz)
    obj.data.materials.append(mat); bpy.context.collection.objects.link(obj)
    return obj


def add_prim(name: str, loc: tuple[float, float, float], scale: tuple[float, float, float], rot_z: float, mat, *, cyl: bool = False):
    """Create a fast BMesh micro-beveled box (`2mm` chamfer) or smooth-shaded cylinder."""
    bm = bmesh.new()
    if cyl:
        rad = max(0.004, float(scale[0]))
        dep = max(0.006, float(scale[2]))
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=24, radius1=rad, radius2=rad, depth=dep)
    else:
        sx, sy, sz = max(0.003, float(scale[0])), max(0.003, float(scale[1])), max(0.003, float(scale[2]))
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co.x, v.co.y, v.co.z = v.co.x * sx, v.co.y * sy, v.co.z * sz
        if (min_dim := min(sx, sy, sz)) >= 0.012:
            bmesh.ops.bevel(bm, geom=bm.edges[:], offset=min(0.0022, min_dim * 0.20), segments=2, profile=0.5, affect="EDGES")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(name); bm.to_mesh(mesh); bm.free()
    if cyl:
        for poly in mesh.polygons: poly.use_smooth = abs(poly.normal.z) < 0.75
    obj = bpy.data.objects.new(name, mesh)
    obj.location, obj.rotation_euler = loc, (0.0, 0.0, rot_z)
    if mat is not None: obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    return obj


def add_cutout_slab(name: str, loc: tuple[float, float, float], rot_z: float, w: float, d: float, top_t: float, cx0: float, cx1: float, cy0: float, cy1: float, mat):
    """Create one manifold shared-vertex stone countertop mesh with rectangular basin cutout."""
    bm = bmesh.new()
    x0, x1, y0, y1, z0 = -w / 2.0, w / 2.0, -d / 2.0, d / 2.0, -top_t / 2.0
    o0, o1, o2, o3 = bm.verts.new((x0, y0, z0)), bm.verts.new((x1, y0, z0)), bm.verts.new((x1, y1, z0)), bm.verts.new((x0, y1, z0))
    i0, i1, i2, i3 = bm.verts.new((cx0, cy0, z0)), bm.verts.new((cx1, cy0, z0)), bm.verts.new((cx1, cy1, z0)), bm.verts.new((cx0, cy1, z0))
    faces = [bm.faces.new((o0, o1, i1, i0)), bm.faces.new((o1, o2, i2, i1)), bm.faces.new((o2, o3, i3, i2)), bm.faces.new((o3, o0, i0, i3))]
    ext = bmesh.ops.extrude_face_region(bm, geom=faces)
    bmesh.ops.translate(bm, verts=[g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)], vec=(0.0, 0.0, top_t))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location, obj.rotation_euler = loc, (0.0, 0.0, rot_z)
    if mat is not None:
        obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    bevel_mesh_object(obj, width_m=0.0022, segments=2, angle_deg=32.0)
    return obj


def _build_fireplace_3d(part, w: float, d: float, h: float) -> None:
    mh = min(h, 1.08) if h >= 2.0 else h
    fb_w, fb_z0, fb_z1, y_f = w * 0.54, 0.14, mh - 0.16, d / 2.0 - 0.03
    pw, rec_d = (w - fb_w) / 2.0, min(0.20, max(0.12, d * 0.50))
    bevel_mesh_object(part("MantelTop", 0.0, 0.0, (fb_z1 + mh) / 2.0, w, d, mh - fb_z1, "stone_sill"), width_m=0.002)
    bevel_mesh_object(part("MantelBot", 0.0, 0.0, fb_z0 / 2.0, w, d, fb_z0, "stone_sill"), width_m=0.002)
    for sgn, tag in ((-1.0, "L"), (1.0, "R")):
        bevel_mesh_object(part(f"MantelPier{tag}", sgn * (w / 2.0 - pw / 2.0), 0.0, (fb_z0 + fb_z1) / 2.0, pw, d, fb_z1 - fb_z0, "stone_sill"), width_m=0.002)
    part("FireBox", 0.0, -d / 2.0 + (d - rec_d) / 2.0, (fb_z0 + fb_z1) / 2.0, fb_w, max(0.04, d - rec_d), fb_z1 - fb_z0, "dark_metal")
    part("FireEmberBed", 0.0, y_f - rec_d * 0.45, fb_z0 + 0.02, fb_w * 0.76, 0.012, 0.006, "fire_ember")
    fl = part("FireFlame_A", 0.0, y_f - rec_d * 0.45, fb_z0 + 0.11, fb_w * 0.70, 0.004, 0.16, "fire_flame")
    set_no_shadow(fl)
    if h >= 2.0:
        bevel_mesh_object(part("OverBreast", 0.0, -d * 0.12, mh + (h - mh) / 2.0, w, d * 0.76, h - mh, "wall"), width_m=0.002)


def _build_tatami_or_desk_3d(part, sym: str, w: float, d: float, h: float) -> None:
    if sym == "integrated_study_desk":
        bevel_mesh_object(part("DeskTop", 0.0, 0.0, h - 0.022, w, d, 0.044, "walnut"), width_m=0.002)
        for sgn, tag in ((-1.0, "L"), (1.0, "R")):
            part(f"Leg{tag}", sgn * (w / 2.0 - 0.020), 0.0, (h - 0.044) / 2.0, 0.036, d - 0.02, h - 0.044, "walnut")
        return
    part("TatToe", 0.02, 0.0, 0.03, w - 0.04, d - 0.02, 0.06, "dark_metal")
    bevel_mesh_object(part("TatBody", 0.0, 0.0, 0.06 + (h - 0.06) / 2.0, w, d, max(0.1, h - 0.06), "walnut"), width_m=0.002)


def _build_vanity_3d(part, cyl, sub, w: float, d: float, h: float, *, is_fused: bool = False) -> None:
    ch = max(0.22, h - 0.06)
    part("VanToe", 0.0, -0.03, 0.05, w if is_fused else w * 0.96, d * 0.86, 0.10, "dark_metal")
    part("VanityLow", 0.0, -0.010, 0.10 + (ch - 0.24) / 2.0, w, max(0.05, d - 0.020), max(0.12, ch - 0.24), "walnut")
    n_vd = max(2, int(round(w / 0.45)))
    vdw, vdh = max(0.06, (w - DOOR_GAP_M * (n_vd + 1)) / n_vd), max(0.12, ch - 0.10 - DOOR_GAP_M)
    for kv in range(n_vd):
        vx = -w / 2.0 + DOOR_GAP_M + vdw / 2.0 + kv * (vdw + DOOR_GAP_M)
        bevel_mesh_object(part(f"VanDr_{kv}", vx, d / 2.0 - 0.009, 0.10 + vdh / 2.0, vdw, 0.018, vdh, "door"), width_m=0.002, segments=2)
    sw_b, sd_b = min(0.50, w * 0.50), min(0.32, d * 0.52)
    build_undermount_counter(part, cyl, "Van", w, d, h, 0.06, 0.0, 0.03, sw_b, sd_b, "warm_marble", skip_slab=is_fused)
    if not sub("VanFaucet_0", "om_faucet_basin", 0.0, -sd_b / 2.0 - 0.03, h, 0.14, 0.16, 0.21, 0.0, "dark_metal"):
        cyl("VFaucetStem_0", 0.0, -d * 0.28, h + 0.09, 0.012, 0.18, "dark_metal")
    mw, md, mh, mz0 = w * 0.96, 0.15, 0.92, h + 0.28
    part("MirCabBack", 0.0, -d / 2.0 + md / 2.0 - 0.006, mz0 + mh / 2.0, mw, md - 0.012, mh, "walnut")
    bevel_mesh_object(part("MirGlass_0", 0.0, -d / 2.0 + md, mz0 + mh / 2.0, mw - 0.004, 0.008, mh - 0.004, "mirror"), width_m=0.0015)


def _build_bathtub_3d(part, cyl, w: float, d: float, h: float) -> None:
    rt = 0.065
    if callable(cut_fn := getattr(part, "cutout_slab", None)):
        cut_fn("TubRim", 0.0, 0.0, h - 0.022, w, d, 0.044, -w / 2 + rt, w / 2 - rt, -d / 2 + rt, d / 2 - rt, "ceramic")
    part("TubBase", 0.0, 0.0, 0.045, w - 0.03, d - 0.03, 0.09, "ceramic")
    wh = max(0.20, h - 0.134)
    for tag, lx, ly, sx, sy in (("TubF", 0.0, d / 2 - rt / 2, w, rt), ("TubB", 0.0, -d / 2 + rt / 2, w, rt), ("TubL", -w / 2 + rt / 2, 0.0, rt, d - rt * 2), ("TubR", w / 2 - rt / 2, 0.0, rt, d - rt * 2)):
        bevel_mesh_object(part(tag, lx, ly, 0.09 + wh / 2.0, sx, sy, wh, "ceramic"), width_m=0.0025, segments=2)
    cyl("TubDrain", 0.0, 0.0, 0.094, 0.028, 0.008, "dark_metal")


def build_item_3d(item: dict[str, object], mats: dict[str, object]) -> None:
    """Build 3D geometry for one resolved SceneItem (real `.glb` asset or beveled Old-Money millwork)."""
    tf = item.get("computed_transform")
    if tf is None:
        return
    w, d, h = (v / 1000.0 for v in item["size_mm"])  # type: ignore[attr-defined]
    px, py, pz = tf["x_mm"] / 1000.0, tf["y_mm"] / 1000.0, tf.get("z_mm", 0.0) / 1000.0  # type: ignore[index]
    rz = math.radians(float(tf.get("rot_deg", 0.0)))  # type: ignore[union-attr]
    c, s = math.cos(rz), math.sin(rz)
    iid, cat = str(item["id"]), str(item["category"])
    name_s, shape, aid = str(item.get("name", "")), str(item.get("shape", "rect")), str(item.get("asset_id") or "")
    sym = str(item.get("symbol") or "")

    if place_asset_glb(item, px, py, pz, rz, w, d, h):
        if cat == "sanitary":
            obj = bpy.data.objects.get(f"Asset_{iid}")
            if obj is not None:
                obj.data = obj.data.copy()
                obj.data.materials.clear()
                obj.data.materials.append(mats["ceramic"])
        elif aid == "om_bed_nw_walnut":
            obj = bpy.data.objects.get(f"Asset_{iid}")
            if obj is not None and obj.data is not None:
                obj.data = obj.data.copy()
                drop_m = {i for i, m in enumerate(obj.data.materials) if m and any(k in m.name.lower() for k in ("chenille", "plain grey"))}
                if drop_m:
                    bm_b = bmesh.new()
                    bm_b.from_mesh(obj.data)
                    bmesh.ops.delete(bm_b, geom=[f for f in bm_b.faces if f.material_index in drop_m], context="FACES")
                    bm_b.to_mesh(obj.data)
                    bm_b.free()
        return

    def part(tag: str, lx: float, ly: float, lz: float, sx: float, sy: float, sz: float, mk: str, da: float = 0.0):
        obj = add_prim(f"{tag}_{iid}", (px + lx * c - ly * s, py + lx * s + ly * c, pz + lz), (sx, sy, sz), rz + da, mats[mk])
        if tag.startswith(("Pillow", "Lumbar", "HeadPad", "Mattress", "Duvet", "SheetCuff", "FootThrow", "BayCushion", "EastRail")):
            bev = obj.modifiers.new("SoftBevel", "BEVEL")
            bev.width = min(0.028, min(sx, sy, sz) * 0.32)
            bev.segments = 3
            for p_f in obj.data.polygons:
                p_f.use_smooth = True
        return obj

    def _cutout_slab(tag: str, lx: float, ly: float, lz: float, sw: float, sd: float, st: float, xa: float, xb: float, ya: float, yb: float, mk: str):
        return add_cutout_slab(f"{tag}_{iid}", (px + lx * c - ly * s, py + lx * s + ly * c, pz + lz), rz, sw, sd, st, xa, xb, ya, yb, mats[mk])

    part.cutout_slab = _cutout_slab  # type: ignore[attr-defined]

    def cyl(tag: str, lx: float, ly: float, lz: float, r: float, dep: float, mk: str):
        return add_prim(f"{tag}_{iid}", (px + lx * c - ly * s, py + lx * s + ly * c, pz + lz), (r, r, dep), rz, mats[mk], cyl=True)

    def sub(tag: str, sub_aid: str, lx: float, ly: float, lz_bot: float, sw: float, sd: float, sh: float, da: float = 0.0, mk_ovr: str | None = None, *, keep_xy: bool = True) -> bool:
        wx = px + lx * c - ly * s
        wy = py + lx * s + ly * c
        m_obj = mats[mk_ovr] if mk_ovr else None
        return place_sub_asset(f"{tag}_{iid}", sub_aid, (wx, wy, pz + lz_bot), rz + da, (sw, sd, sh), mat_override=m_obj, keep_xy=keep_xy)

    poly_mm = item.get("polygon_mm")
    if isinstance(poly_mm, list) and len(poly_mm) >= 3:
        if cat in {"wardrobe", "cabinet"} and pz < 0.10 and h >= 0.65:
            toe_p, top_p = 0.085, (0.036 if h <= 1.15 else 0.0)
            _extrude_world_poly(f"ToePoly_{iid}", poly_mm, pz, toe_p, mats["dark_metal"])  # type: ignore[arg-type]
            _extrude_world_poly(f"Poly_{iid}", poly_mm, pz + toe_p, max(0.1, h - toe_p - top_p), mats["door"])  # type: ignore[arg-type]
            if top_p > 0.0:
                _extrude_world_poly(f"CounterPoly_{iid}", poly_mm, pz + h - top_p, top_p, mats["jade_marble"])  # type: ignore[arg-type]
        else:
            mk = "door" if cat in {"wardrobe", "cabinet"} else ("walnut" if "木" in name_s else "wall")
            _extrude_world_poly(f"Poly_{iid}", poly_mm, pz, h, mats[mk])  # type: ignore[arg-type]
        return

    if sym == "feature_wall" or "背景墙" in name_s or "护墙" in name_s:
        part("FeatureBack", 0.0, -d / 2.0 + d * 0.25, h / 2.0, w, max(0.014, d * 0.50), h, "dark_metal")
        n_pn = max(2, int(round(w / 0.85)))
        pw_f = (w - 0.004 * (n_pn - 1)) / n_pn
        for kp in range(n_pn):
            px_f = -w / 2.0 + pw_f / 2.0 + kp * (pw_f + 0.004)
            bevel_mesh_object(part(f"FeaturePanel_{kp}", px_f, d * 0.12, 0.04 + (h - 0.06) / 2.0, max(0.1, pw_f), max(0.018, d * 0.65), max(0.2, h - 0.06), "door"), width_m=0.0020, segments=2)
        return
    elif sym in {"curtain", "sheer"} or "窗帘" in name_s or "纱帘" in name_s:
        mk = "sheer" if (sym == "sheer" or "纱" in name_s) else "curtain"
        _make_wave_curtain(f"CurtainWave_{iid}", px, py, pz, rz, w, d, h, mats[mk]); return
    elif sym == "sill" or (any(k in name_s for k in ("飘窗", "窗台", "地台")) and cat != "bed"):
        if h >= 0.35 and min(w, d) >= 0.55:
            part("BayToe", 0.0, 0.0, 0.025, w * 0.96, d * 0.94, 0.05, "brass")
            part("BayBase", 0.0, 0.0, (h - 0.075) / 2.0 + 0.025, w * 0.99, d * 0.98, h - 0.09, "door")
            if not sub("BayCush", "om_bay_cushion_piped", 0.0, 0.0, h - 0.068, w, d, 0.072, 0.0, "sofa", keep_xy=False):
                part("BayCushion", 0.0, 0.0, h - 0.032, w, d, 0.064, "sofa")
            sub("BayPilL", "om_pillow_creased", -w * 0.34, -0.02, h - 0.004, 0.46, 0.32, 0.22, 0.28, "fabric_white", keep_xy=False)
            sub("BayPilR", "om_pillow_creased", w * 0.34, -0.02, h - 0.004, 0.46, 0.32, 0.22, -0.24, "sofa", keep_xy=False)
        else:
            bh = max(0.02, h - 0.04)
            part("SillBase", 0.0, 0.0, bh / 2.0, w * 0.98, d * 0.98, bh, "wall" if h > 0.22 else "oak_floor")
            part("SillCap", 0.0, 0.0, h - min(0.04, h) / 2.0, w, d, min(0.04, h), "stone_sill")
        return
    elif sym == "fireplace" or "壁炉" in name_s:
        _build_fireplace_3d(part, w, d, h); return
    elif sym == "screen" or "屏风" in name_s:
        pw = max(0.08, w / 6.0 / math.cos(math.radians(14.0)))
        for k in range(6):
            ang = math.radians(14.0 if k % 2 == 0 else -14.0)
            lx = -w / 2.0 + (k + 0.5) * (w / 6.0)
            part(f"ScrFrame_{k}", lx, -0.02 if k % 2 == 0 else 0.02, h / 2.0, pw, 0.032, h, "walnut", ang)
        return
    if sym == "integrated_study_desk" or (cat == "bed" and (sym == "tatami" or "榻榻米" in name_s)):
        _build_tatami_or_desk_3d(part, sym if sym else "tatami", w, d, h)
    elif cat in {"wardrobe", "cabinet"} or item.get("lod200") is not None or sym in {"sink_cabinet", "cooktop_cabinet", "open_shelf", "wall_cabinet", "hood_wall_cab", "study_wall_cab", "tatami_wardrobe"}:
        if build_stacked_bays_cabinet_3d(part, cyl, sub, _bevel_door, item, w, d, h):
            return
        build_cabinet_3d(part, cyl, sub, item, name_s, sym, w, d, h)
    elif sym in {"shower_3panel", "shower_l", "shower_arc"} or (cat == "sanitary" and "淋浴" in name_s):
        build_shower_3d(part, cyl, sub, aid, sym, w, d, h)
    elif sym == "bathtub" or (cat == "sanitary" and "浴缸" in name_s):
        _build_bathtub_3d(part, cyl, w, d, h)
    elif cat == "sanitary" and "马桶" in name_s:
        if not sub("ToiletM", "om_toilet_modern", 0.0, 0.0, 0.0, w, d, min(h, 0.74), 0.0, "ceramic"):
            part("Tank", 0.0, -d / 2.0 + 0.10, min(h, 0.78) / 2.0, min(w * 0.9, 0.42), 0.18, min(h, 0.78), "ceramic")
            part("Bowl", 0.0, 0.06, 0.20, min(w * 0.88, 0.38), max(0.25, d - 0.22), 0.40, "ceramic")
    elif cat == "sanitary":
        _build_vanity_3d(part, cyl, sub, w, d, h, is_fused=(iid in getattr(bpy_bevel, "FUSED_COUNTER_IDS", ())))
    elif cat == "appliance":
        build_appliance_3d(part, name_s, w, d, h)
    elif build_seating_and_bed_3d(part, cyl, sub, cat, name_s, shape, w, d, h):
        return
    else:
        build_loose_furniture_3d(part, cyl, sub, cat, name_s, shape, w, d, h)

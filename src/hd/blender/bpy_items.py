"""Pure Blender (`bpy`) 3D asset-backed furniture + Old-Money architectural feature builders.

ONLY imports Python stdlib, `bpy_asset_loader`, `bpy_bespoke`, `bpy_millwork`, `bmesh`, and `bpy`; NEVER imports `hd`.
"""

from __future__ import annotations

import math

import bmesh  # type: ignore[import-not-found]
import bpy  # type: ignore[import-not-found]
from bpy_asset_loader import place_asset_glb, place_sub_asset, reset_asset_cache  # type: ignore[import-not-found]
from bpy_bays import build_stacked_bays_cabinet_3d  # type: ignore[import-not-found]
from bpy_bespoke import build_fireplace_3d, build_tatami_suite_3d, build_vanity_mirror_cab_3d  # type: ignore[import-not-found]
import bpy_bevel  # type: ignore[import-not-found]
from bpy_bevel import bevel_mesh_object  # type: ignore[import-not-found]
from bpy_millwork import (  # type: ignore[import-not-found]
    _bevel_door,
    _populate_shelf_vignettes,
    build_appliance_3d,
    build_cabinet_3d,
    build_shower_3d,
    build_undermount_counter,
    set_no_shadow,
)


def reset_items_cache(resolved_json=None, state_path_str: str | None = None) -> None:
    """Reset cached `.glb` asset templates before a new headless build."""
    reset_asset_cache(resolved_json, state_path_str)


def _extrude_world_poly(name: str, pts_mm: list[list[float]], z0_m: float, h_m: float, mat):
    pts = list(pts_mm[:-1]) if len(pts_mm) >= 2 and pts_mm[0] == pts_mm[-1] else list(pts_mm)
    if len(pts) < 3 or h_m <= 1e-4:
        return None
    bm = bmesh.new()
    verts = [bm.verts.new((float(p[0]) / 1000.0, float(p[1]) / 1000.0, z0_m)) for p in pts]
    res = bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=False, edges=[bm.edges.new((verts[i], verts[(i + 1) % len(verts)])) for i in range(len(verts))])
    faces = [g for g in res.get("geom", []) if isinstance(g, bmesh.types.BMFace)]
    if not faces:
        bm.free()
        return None
    ext = bmesh.ops.extrude_face_region(bm, geom=faces)
    bmesh.ops.translate(bm, verts=[g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)], vec=(0.0, 0.0, h_m))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    if mat is not None:
        obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    bevel_mesh_object(obj, width_m=0.002, segments=2)
    return obj


def _make_wave_curtain(name: str, px: float, py: float, pz: float, rz: float, w: float, d: float, h: float, mat) -> object:
    """Create a pinch-pleated dual-harmonic drapery ribbon mesh."""
    bm = bmesh.new()
    along_x = w >= d
    span, amp = (w if along_x else d), max(0.020, min(0.044, min(w, d) * 0.44))
    n_seg = 42
    bot_v, top_v = [], []
    for i in range(n_seg + 1):
        u = -span / 2.0 + span * (i / n_seg)
        th = (i / n_seg) * 6.0 * math.pi
        wave = amp * (0.78 * math.sin(th) + 0.22 * math.sin(3.0 * th))
        lx, ly = (u, wave) if along_x else (wave, u)
        bot_v.append(bm.verts.new((lx, ly, 0.0)))
        top_v.append(bm.verts.new((lx, ly, h)))
    for i in range(n_seg):
        bm.faces.new((bot_v[i], bot_v[i + 1], top_v[i + 1], top_v[i]))
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.005)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    obj.location, obj.rotation_euler = (px, py, pz), (0.0, 0.0, rz)
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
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
            v.co.x *= sx
            v.co.y *= sy
            v.co.z *= sz
        min_dim = min(sx, sy, sz)
        if min_dim >= 0.012:
            bev_w = min(0.0022, min_dim * 0.20)
            bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bev_w, segments=2, profile=0.5, affect="EDGES")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    if cyl:
        for poly in mesh.polygons:
            poly.use_smooth = abs(poly.normal.z) < 0.75
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = (0.0, 0.0, rot_z)
    if mat is not None:
        obj.data.materials.append(mat)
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
        mk = "door" if cat in {"wardrobe", "cabinet"} else ("walnut" if "木" in name_s else "wall")
        _extrude_world_poly(f"Poly_{iid}", poly_mm, pz, h, mats[mk])  # type: ignore[arg-type]
        return

    if sym == "feature_wall" or "背景墙" in name_s or "护墙" in name_s:
        cap_h = 0.036 if h <= 1.65 else 0.044
        fh = max(0.2, h - cap_h)
        part("FeatureBack", 0.0, -d * 0.16, fh / 2.0, w, d * 0.62, fh, "walnut")
        xs, idx_s = -w / 2.0 + 0.018, 0
        while xs <= w / 2.0 - 0.016:
            cyl(f"Slat_{idx_s}", xs, d * 0.18, fh / 2.0, 0.013, fh, "walnut")
            xs, idx_s = xs + 0.032, idx_s + 1
        cap_d = d + (0.028 if h <= 1.65 else 0.010)
        part("FeatureCap", 0.0, (0.012 if h <= 1.65 else 0.0), h - cap_h / 2.0, w, cap_d, cap_h, "walnut")
        part("FeatureBrass", 0.0, d / 2.0 + 0.022, h - cap_h / 2.0, w, 0.008, 0.010, "brass")
        if h <= 1.65:
            part("FeatureLED", 0.0, -d * 0.14, h + 0.004, w - 0.08, 0.014, 0.008, "led_warm")
    elif sym in {"curtain", "sheer"} or "窗帘" in name_s or "纱帘" in name_s:
        mk = "sheer" if (sym == "sheer" or "纱" in name_s) else "curtain"
        _make_wave_curtain(f"CurtainWave_{iid}", px, py, pz, rz, w, d, h, mats[mk])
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
    elif sym == "fireplace" or "壁炉" in name_s:
        build_fireplace_3d(part, w, d, h)
    elif sym == "screen" or "屏风" in name_s:
        pw = max(0.08, w / 6.0 / math.cos(math.radians(14.0)))
        for k in range(6):
            ang = math.radians(14.0 if k % 2 == 0 else -14.0)
            lx = -w / 2.0 + (k + 0.5) * (w / 6.0)
            part(f"ScrFrame_{k}", lx, -0.02 if k % 2 == 0 else 0.02, h / 2.0, pw, 0.032, h, "walnut", ang)
            part(f"ScrInlay_{k}", lx, -0.02 if k % 2 == 0 else 0.02, h / 2.0, pw - 0.036, 0.038, h - 0.12, "door", ang)
    elif sym == "integrated_study_desk" or (cat == "bed" and (sym == "tatami" or "榻榻米" in name_s)):
        build_tatami_suite_3d(part, cyl, sub, _bevel_door, _populate_shelf_vignettes, 3, sym if sym else "tatami", w, d, h)
    elif cat in {"wardrobe", "cabinet"} or item.get("lod200") is not None or sym in {"sink_cabinet", "cooktop_cabinet", "open_shelf", "wall_cabinet", "hood_wall_cab", "study_wall_cab", "tatami_wardrobe"}:
        if build_stacked_bays_cabinet_3d(part, cyl, sub, _bevel_door, item, w, d, h):
            return
        build_cabinet_3d(part, cyl, sub, item, name_s, sym, w, d, h)
    elif sym in {"shower_3panel", "shower_l", "shower_arc"} or (cat == "sanitary" and "淋浴" in name_s):
        build_shower_3d(part, cyl, sub, aid, sym, w, d, h)
    elif cat == "sanitary" and "马桶" in name_s:
        if not sub("ToiletM", "om_toilet_modern", 0.0, 0.0, 0.0, w, d, min(h, 0.74), 0.0, "ceramic"):
            part("Tank", 0.0, -d / 2.0 + 0.10, min(h, 0.78) / 2.0, min(w * 0.9, 0.42), 0.18, min(h, 0.78), "ceramic")
            part("Bowl", 0.0, 0.06, 0.20, min(w * 0.88, 0.38), max(0.25, d - 0.22), 0.40, "ceramic")
    elif cat == "sanitary":
        build_vanity_mirror_cab_3d(part, cyl, sub, build_undermount_counter, w, d, h, is_fused=(iid in getattr(bpy_bevel, "FUSED_COUNTER_IDS", ())))
    elif cat == "appliance":
        build_appliance_3d(part, name_s, w, d, h)
    elif shape == "circle":
        r = w / 2.0
        cyl("RoundTop", 0.0, 0.0, h - 0.025, r, 0.05, "jade_marble")
        cyl("Pedestal", 0.0, 0.0, (h - 0.05) / 2.0, min(0.10, r * 0.28), max(0.1, h - 0.05), "walnut")
    else:
        part("Top", 0.0, 0.0, h - 0.025, w, d, 0.05, "walnut")
        for sx_s, sy_s in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            part(f"Leg_{sx_s}_{sy_s}", sx_s * (w / 2.0 - 0.05), sy_s * (d / 2.0 - 0.05), max(0.1, h - 0.05) / 2.0, 0.045, 0.045, max(0.1, h - 0.05), "walnut")

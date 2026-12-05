"""Pure Blender (`bpy`) 3D furniture, millwork, shower, sill, and curtain builders.

ONLY imports Python stdlib and `bpy`; NEVER imports `hd` or third-party `.venv` packages.
"""

from __future__ import annotations

import math

import bmesh  # type: ignore[import-not-found]
import bpy  # type: ignore[import-not-found]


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
    return obj


def add_prim(name: str, loc: tuple[float, float, float], scale: tuple[float, float, float], rot_z: float, mat, *, cyl: bool = False):
    """Create a scaled cube or cylinder primitive in active Blender collection."""
    if cyl:
        bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=max(0.01, scale[0]), depth=max(0.01, scale[2]), location=loc)
    else:
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
        bpy.context.active_object.scale = scale
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj = bpy.context.active_object
    obj.name, obj.rotation_euler = name, (0.0, 0.0, rot_z)
    if mat is not None:
        obj.data.materials.append(mat)
    return obj


def set_no_shadow(obj) -> None:
    """Disable Cycles shadow casting on transparent glass and shear curtain meshes."""
    if obj is not None and hasattr(obj, "visible_shadow"):
        obj.visible_shadow = False


def _build_shower_3d(part, cyl, aid: str, sym: str, w: float, d: float, h: float) -> None:
    if sym == "shower_l" or "l_left" in aid:
        part("CurbFront", 0.0, d / 2.0 - 0.03, 0.025, w, 0.06, 0.05, "stone_sill")
        part("CurbLeft", -w / 2.0 + 0.03, 0.0, 0.025, 0.06, d, 0.05, "stone_sill")
        part("RailTopF", 0.0, d / 2.0 - 0.03, h - 0.015, w, 0.028, 0.028, "dark_metal")
        part("RailTopL", -w / 2.0 + 0.03, 0.0, h - 0.015, 0.028, d, 0.028, "dark_metal")
        for tag, lx, ly in (("ChanL", -w / 2.0 + 0.03, -d / 2.0 + 0.015), ("PostC", -w / 2.0 + 0.03, d / 2.0 - 0.03), ("ChanR", w / 2.0 - 0.015, d / 2.0 - 0.03)):
            part(tag, lx, ly, h / 2.0, 0.028, 0.028, h, "dark_metal")
        set_no_shadow(part("GlassLeft", -w / 2.0 + 0.03, 0.0, h / 2.0, 0.012, d, h - 0.03, "glass"))
        dw = min(0.52, w * 0.48)
        set_no_shadow(part("ShowerDoor", -w / 2.0 + 0.08 + dw * 0.47, d / 2.0 - 0.03 - dw * 0.17, h / 2.0, dw, 0.012, h - 0.03, "glass", -0.35))
        part("DoorHandle", -w / 2.0 + 0.08 + dw * 0.85, d / 2.0 - 0.03 - dw * 0.30, 1.05, 0.02, 0.03, 0.42, "dark_metal", -0.35)
        fw = max(0.08, w - 0.10 - dw)
        part("Mullion", -w / 2.0 + 0.08 + dw, d / 2.0 - 0.03, h / 2.0, 0.028, 0.028, h, "dark_metal")
        set_no_shadow(part("GlassFixed", w / 2.0 - 0.02 - fw / 2.0, d / 2.0 - 0.03, h / 2.0, fw, 0.012, h - 0.03, "glass"))
    elif sym == "shower_arc" or "arc_r" in aid or "arc" in aid:
        sgn = 1.0 if "arc_r" in aid else -1.0
        fl, sl = max(0.2, w - 0.14), max(0.2, d - 0.14)
        part("CurbFront", -sgn * 0.07, d / 2.0 - 0.03, 0.025, fl, 0.06, 0.05, "stone_sill")
        part("CurbSide", sgn * (w / 2.0 - 0.03), -0.07, 0.025, 0.06, sl, 0.05, "stone_sill")
        part("CurbCorner", sgn * (w / 2.0 - 0.09), d / 2.0 - 0.09, 0.025, 0.19, 0.06, 0.05, "stone_sill", sgn * -0.785)
        part("RailFront", -sgn * 0.07, d / 2.0 - 0.03, h - 0.015, fl, 0.028, 0.028, "dark_metal")
        part("RailSide", sgn * (w / 2.0 - 0.03), -0.07, h - 0.015, 0.028, sl, 0.028, "dark_metal")
        part("ChanOpp", -sgn * (w / 2.0 - 0.015), d / 2.0 - 0.03, h / 2.0, 0.028, 0.028, h, "dark_metal")
        part("ChanBack", sgn * (w / 2.0 - 0.03), -d / 2.0 + 0.015, h / 2.0, 0.028, 0.028, h, "dark_metal")
        set_no_shadow(part("GlassFront", -sgn * 0.07, d / 2.0 - 0.03, h / 2.0, fl, 0.012, h - 0.03, "glass"))
        set_no_shadow(part("GlassSide", sgn * (w / 2.0 - 0.03), -0.07, h / 2.0, 0.012, sl, h - 0.03, "glass"))
        cx_a, cy_a = sgn * (w / 2.0 - 0.14), d / 2.0 - 0.14
        for idx_a, deg in enumerate((15.0, 45.0, 75.0)):
            rad = math.radians(deg)
            ax, ay = cx_a + sgn * 0.11 * math.sin(rad), cy_a + 0.11 * math.cos(rad)
            set_no_shadow(part(f"GlassArc_{idx_a}", ax, ay, h / 2.0, 0.075, 0.012, h - 0.03, "glass", -sgn * rad))
        part("DoorHandle", -sgn * 0.07, d / 2.0 - 0.03, 1.05, 0.02, 0.03, 0.42, "dark_metal")
    else:
        part("CurbFront", 0.0, d / 2.0 - 0.03, 0.025, w, 0.06, 0.05, "stone_sill")
        part("RailTopF", 0.0, d / 2.0 - 0.03, h - 0.015, w, 0.028, 0.028, "dark_metal")
        for tag, lx in (("ChanL", -w / 2.0 + 0.015), ("ChanR", w / 2.0 - 0.015)):
            part(tag, lx, d / 2.0 - 0.03, h / 2.0, 0.028, 0.028, h, "dark_metal")
        if w >= 1.5:
            fw = max(0.08, w / 2.0 - 0.28)
            for tag, lx in (("GlassL", -w / 2.0 + fw / 2.0), ("GlassR", w / 2.0 - fw / 2.0)):
                set_no_shadow(part(tag, lx, d / 2.0 - 0.03, h / 2.0, fw, 0.012, h - 0.03, "glass"))
            for tag, lx in (("MulL", -0.28), ("MulR", 0.28)):
                part(tag, lx, d / 2.0 - 0.03, h / 2.0, 0.028, 0.028, h, "dark_metal")
            set_no_shadow(part("ShowerDoor", -0.28 + 0.263, d / 2.0 - 0.03 - 0.096, h / 2.0, 0.56, 0.012, h - 0.03, "glass", -0.35))
            part("DoorHandle", -0.28 + 0.47, d / 2.0 - 0.03 - 0.17, 1.05, 0.02, 0.03, 0.42, "dark_metal", -0.35)
        else:
            set_no_shadow(part("GlassMain", 0.0, d / 2.0 - 0.03, h / 2.0, w - 0.03, 0.012, h - 0.03, "glass"))
            part("DoorHandle", 0.0, d / 2.0 - 0.03, 1.05, 0.02, 0.03, 0.42, "dark_metal")

    if "head_r" in aid:
        hx, hy, dx, dy, msx, msy = w / 2.0 - 0.02, 0.0, -1.0, 0.0, 0.05, 0.26
    elif "head_l" in aid:
        hx, hy, dx, dy, msx, msy = -w / 2.0 + 0.02, 0.0, 1.0, 0.0, 0.05, 0.26
    else:
        hx, hy, dx, dy, msx, msy = 0.0, -d / 2.0 + 0.02, 0.0, 1.0, 0.26, 0.05
    part("Mixer", hx, hy, 1.05, msx, msy, 0.05, "dark_metal")
    cyl("Riser", hx + dx * 0.04, hy + dy * 0.04, 1.575, 0.012, 1.05, "dark_metal")
    part("ShowerArm", hx + dx * 0.19, hy + dy * 0.19, 2.10, 0.34 if dx else 0.024, 0.024 if dx else 0.34, 0.024, "dark_metal")
    cyl("RainHead", hx + dx * 0.34, hy + dy * 0.34, 2.08, 0.13, 0.016, "metal")
    cyl("HandShower", hx + dx * 0.06 + (0.0 if dx else 0.09), hy + dy * 0.06 + (0.09 if dx else 0.0), 1.18, 0.014, 0.20, "metal")


def build_item_3d(item: dict[str, object], mats: dict[str, object]) -> None:
    """Build multi-part 3D Blender furniture/fixture geometry for one resolved SceneItem."""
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

    def part(tag: str, lx: float, ly: float, lz: float, sx: float, sy: float, sz: float, mk: str, da: float = 0.0):
        return add_prim(f"{tag}_{iid}", (px + lx * c - ly * s, py + lx * s + ly * c, pz + lz), (sx, sy, sz), rz + da, mats[mk])

    def cyl(tag: str, lx: float, ly: float, lz: float, r: float, dep: float, mk: str):
        return add_prim(f"{tag}_{iid}", (px + lx * c - ly * s, py + lx * s + ly * c, pz + lz), (r, r, dep), rz, mats[mk], cyl=True)

    def legs(lh: float, ins: float, sq: float, mk: str) -> None:
        for sx_s, sy_s in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            part(f"Leg_{sx_s}_{sy_s}", sx_s * (w / 2.0 - ins), sy_s * (d / 2.0 - ins), lh / 2.0, sq, sq, lh, mk)

    poly_mm = item.get("polygon_mm")
    if isinstance(poly_mm, list) and len(poly_mm) >= 3:
        if sym == "feature_wall" or "背景墙" in name_s or "护墙" in name_s:
            _extrude_world_poly(f"WedgeBack_{iid}", poly_mm, pz, h, mats["walnut"])  # type: ignore[arg-type]
            cw, fh = min(w * 0.50, 1.95), max(0.2, h - 0.02)
            part("FeatureCenter", 0.0, d / 2.0 + 0.008, fh / 2.0, cw, 0.014, fh, "fabric_white")
            for sgn in (-1.0, 1.0):
                xs, idx_s = cw / 2.0 + 0.03, 0
                while xs <= w / 2.0 - 0.02:
                    part(f"Slat_{int(sgn)}_{idx_s}", sgn * xs, d / 2.0 + 0.009, fh / 2.0, 0.024, 0.016, fh, "walnut")
                    xs, idx_s = xs + 0.065, idx_s + 1
            part("FeatureTrim", 0.0, d / 2.0 + 0.010, h - 0.025, w, 0.018, 0.05, "walnut")
        else:
            mk = "door" if cat in {"wardrobe", "cabinet"} else ("walnut" if "木" in name_s else "wall")
            _extrude_world_poly(f"Poly_{iid}", poly_mm, pz, h, mats[mk])  # type: ignore[arg-type]
        return

    if shape == "circle":
        r = w / 2.0
        if cat in {"table", "desk"}:
            cyl("RoundTop", 0.0, 0.0, h - 0.025, r, 0.05, "walnut")
            cyl("Pedestal", 0.0, 0.0, (h - 0.05) / 2.0, min(0.08, r * 0.25), max(0.1, h - 0.05), "wall_cap")
            cyl("Base", 0.0, 0.0, 0.015, min(0.32, r * 0.65), 0.03, "wall_cap")
        else:
            bh = max(0.05, h - 0.10)
            cyl("StoolBase", 0.0, 0.0, bh / 2.0, r * 0.75, bh, "walnut")
            cyl("StoolSeat", 0.0, 0.0, h - 0.05, r, 0.10, "sofa")
    elif sym == "feature_wall" or "背景墙" in name_s or "护墙" in name_s:
        cw = min(w * 0.50, 1.95)
        part("FeatureBack", 0.0, -d * 0.275, h / 2.0, w, d * 0.45, h, "walnut")
        part("FeatureCenter", 0.0, d * 0.12, h * 0.47, cw, d * 0.45, h * 0.94, "fabric_white")
        for sgn in (-1.0, 1.0):
            xs, idx_s = cw / 2.0 + 0.03, 0
            while xs <= w / 2.0 - 0.02:
                part(f"Slat_{int(sgn)}_{idx_s}", sgn * xs, d * 0.05, h / 2.0, 0.024, d * 0.50, h, "walnut")
                xs, idx_s = xs + 0.065, idx_s + 1
        part("FeatureTrim", 0.0, d * 0.05, h - 0.025, w, d * 0.52, 0.05, "walnut")
    elif sym in {"curtain", "sheer"} or "窗帘" in name_s or "纱帘" in name_s:
        mk = "sheer" if (sym == "sheer" or "纱" in name_s) else "curtain"
        r_pl, span = max(0.022, min(0.075, min(w, d) * 0.48)), (w if w >= d else d)
        for k in range(6):
            off = -span / 2.0 + (k + 0.5) * (span / 6.0)
            set_no_shadow(cyl(f"Curtain_{k}", off if w >= d else 0.0, 0.0 if w >= d else off, h / 2.0, r_pl, h, mk))
    elif sym == "sill" or (any(k in name_s for k in ("飘窗", "窗台", "地台")) and cat != "bed"):
        bh = max(0.02, h - 0.04)
        part("SillBase", 0.0, 0.0, bh / 2.0, w * 0.98, d * 0.98, bh, "wall" if h > 0.22 else "oak_floor")
        part("SillCap", 0.0, 0.0, h - min(0.04, h) / 2.0, w, d, min(0.04, h), "stone_sill")
    elif sym == "fireplace" or "壁炉" in name_s:
        part("HearthBody", 0.0, 0.0, h / 2.0, w, d, h, "obstacle")
        part("HearthCavity", 0.0, d / 2.0 - 0.04, h * 0.34, w * 0.58, 0.10, h * 0.52, "dark_metal")
        part("Embers", 0.0, d / 2.0 - 0.02, h * 0.16, w * 0.46, 0.06, 0.08, "oak_floor")
    elif sym == "screen" or "屏风" in name_s:
        pw = max(0.08, w / 6.0 / math.cos(math.radians(15.0)))
        for k in range(6):
            part(f"Screen_{k}", -w / 2.0 + (k + 0.5) * (w / 6.0), -0.02 if k % 2 == 0 else 0.02, h / 2.0, pw, max(0.03, min(0.05, d * 0.4)), h, "walnut", math.radians(15.0 if k % 2 == 0 else -15.0))
    elif cat == "chair":
        sh = min(0.45, h * 0.55)
        part("Seat", 0.0, 0.0, sh - 0.03, w, d, 0.06, "sofa")
        legs(max(0.08, sh - 0.06), 0.04, 0.04, "walnut")
        bh = max(0.15, h - sh)
        part("Back", 0.0, -d / 2.0 + 0.025, sh + bh / 2.0, w, 0.05, bh, "walnut")
    elif cat == "bed" and (sym == "tatami" or "榻榻米" in name_s):
        ph = max(0.10, h - 0.06)
        part("TatamiBase", 0.0, 0.0, ph / 2.0, w, d, ph, "oak_floor")
        part("TatamiMat", 0.0, 0.0, h - 0.03, w * 0.96, d * 0.96, 0.06, "fabric_white")
    elif cat == "bed":
        part("BedFrame", 0.0, 0.0, 0.15, w, d, 0.30, "oak_floor")
        part("BedMatt", 0.0, 0.04, 0.41, w * 0.94, d * 0.88, 0.22, "fabric_white")
        part("BedHead", 0.0, -d / 2.0 + 0.06, h / 2.0, w, 0.12, h, "headboard")
        for sgn, tag in ((-1, "L"), (1, "R")):
            part(f"Pillow{tag}", sgn * w * 0.24, -d / 2.0 + 0.32, 0.57, w * 0.36, 0.32, 0.10, "fabric_white")
    elif cat == "sofa" and d <= 0.48:
        part("BenchTop", 0.0, 0.0, h - 0.07, w, d, 0.14, "sofa")
        legs(max(0.08, h - 0.14), 0.05, 0.045, "walnut")
    elif cat == "sofa":
        part("SofaSeat", 0.0, 0.09, 0.20, max(0.2, w - 0.282), max(0.2, d - 0.182), 0.40, "sofa")
        part("SofaBack", 0.0, -d / 2.0 + 0.09, h / 2.0, max(0.2, w - 0.282), 0.18, h, "sofa")
        for sgn, tag in ((-1, "L"), (1, "R")):
            part(f"SofaArm{tag}", sgn * (w / 2.0 - 0.07), 0.0, 0.32, 0.14, d, 0.64, "sofa")
    elif cat in {"table", "desk"}:
        part("Top", 0.0, 0.0, h - 0.025, w, d, 0.05, "walnut")
        legs(max(0.1, h - 0.05), 0.05, 0.05, "wall_cap")
    elif cat in {"wardrobe", "cabinet"} or item.get("lod200") is not None or sym in {"sink_cabinet", "cooktop_cabinet", "open_shelf"}:
        lod = item.get("lod200") or {}
        toe = float(lod.get("toe_kick_mm", 100.0)) / 1000.0  # type: ignore[union-attr]
        fstyle = str(lod.get("front_style", "solid_doors"))  # type: ignore[union-attr]
        cnt = max(1, int(lod.get("door_count", max(2, round(w / 0.5)))))  # type: ignore[union-attr]
        dw = max(0.05, (w - 0.008 * (cnt + 1)) / cnt)
        if sym == "open_shelf" or fstyle == "open_shelf" or any(k in name_s for k in ("书柜", "多宝柜")):
            part("Toe", 0.0, -0.02, toe / 2.0, w, max(0.05, d - 0.04), toe, "wall_cap")
            part("Back", 0.0, -d / 2.0 + 0.01, toe + (h - toe) / 2.0, w, 0.02, max(0.1, h - toe), "walnut")
            for sgn in (-1.0, 1.0):
                part(f"Side_{int(sgn)}", sgn * (w / 2.0 - 0.0125), 0.0, toe + (h - toe) / 2.0, 0.025, d, max(0.1, h - toe), "walnut")
            base_dh = 0.65 if h >= 1.8 else 0.0
            sh_z0, n_sh = toe + base_dh, max(1, int((h - toe - base_dh) / 0.38))
            for k in range(n_sh + 1):
                part(f"Shelf_{k}", 0.0, 0.0, min(h - 0.0125, sh_z0 + k * ((h - sh_z0) / n_sh)), max(0.05, w - 0.05), max(0.04, d - 0.02), 0.025, "walnut")
            if base_dh > 0.1:
                for k in range(cnt):
                    part(f"BaseDoor_{k}", -w / 2.0 + 0.008 + dw / 2.0 + k * (dw + 0.008), d / 2.0 - 0.01, toe + base_dh / 2.0, dw, 0.02, base_dh - 0.01, "door")
        else:
            top_t = 0.036 if h <= 0.96 else 0.0
            bh = max(0.08, h - top_t - toe)
            part("Toe", 0.0, -0.02, toe / 2.0, w, max(0.05, d - 0.04), toe, "wall_cap")
            part("Carcass", 0.0, -0.01, toe + bh / 2.0, w, max(0.05, d - 0.02), bh, "walnut")
            for k in range(cnt):
                lxd = -w / 2.0 + 0.008 + dw / 2.0 + k * (dw + 0.008)
                d_obj = part(f"Door_{k}", lxd, d / 2.0 - 0.01, toe + bh / 2.0, dw, 0.014 if fstyle == "glass_doors" else 0.02, bh - 0.006, "glass" if fstyle == "glass_doors" else "door")
                if fstyle == "glass_doors":
                    set_no_shadow(d_obj)
                    for ss in (-1.0, 1.0):
                        part(f"Stile_{k}_{int(ss)}", lxd + ss * (dw / 2.0 - 0.011), d / 2.0 - 0.01, toe + bh / 2.0, 0.022, 0.022, bh - 0.006, "walnut")
            if top_t > 0.0:
                part("CounterTop", 0.0, 0.0, h - top_t / 2.0, w, d, top_t, "stone_sill")
            if sym == "sink_cabinet" or "水槽" in name_s or "洗护" in name_s:
                sw_b, sd_b = min(0.62, w * 0.52), min(0.38, d * 0.64)
                part("SinkBasin", 0.0, 0.0, h + 0.002, sw_b, sd_b, 0.014, "dark_metal")
                cyl("FaucetStem", 0.0, -sd_b / 2.0 - 0.03, h + 0.12, 0.014, 0.24, "metal")
                part("FaucetSpout", 0.0, -sd_b / 2.0 + 0.05, h + 0.23, 0.02, 0.16, 0.02, "metal")
            elif sym == "cooktop_cabinet" or "灶" in name_s:
                hw, hd = min(0.70, w * 0.56), min(0.38, d * 0.64)
                part("Cooktop", 0.0, 0.0, h + 0.004, hw, hd, 0.016, "dark_metal")
                for idx_b, bx in enumerate((-hw * 0.25, hw * 0.25)):
                    cyl(f"Burner_{idx_b}", bx, 0.0, h + 0.014, 0.095, 0.012, "metal")
    elif sym in {"shower_3panel", "shower_l", "shower_arc"} or (cat == "sanitary" and "淋浴" in name_s):
        _build_shower_3d(part, cyl, aid, sym, w, d, h)
    elif cat == "sanitary" and "马桶" in name_s:
        th = min(h, 0.78)
        part("Tank", 0.0, -d / 2.0 + 0.10, th / 2.0, min(w * 0.9, 0.42), 0.18, th, "ceramic")
        part("Bowl", 0.0, 0.06, 0.20, min(w * 0.88, 0.38), max(0.25, d - 0.22), 0.40, "ceramic")
    elif cat == "sanitary":
        ch = max(0.2, h - 0.08)
        part("VanityCab", 0.0, 0.0, ch / 2.0, w * 0.98, d * 0.96, ch, "walnut")
        part("BasinTop", 0.0, 0.0, h - 0.04, w, d, 0.08, "ceramic")
        part("BasinRim", 0.0, 0.0, h + 0.002, min(0.46, w * 0.56), min(0.32, d * 0.56), 0.012, "dark_metal")
        cyl("VFaucetStem", 0.0, -d * 0.30, h + 0.09, 0.012, 0.18, "metal")
        part("VFaucetSpout", 0.0, -d * 0.22, h + 0.17, 0.018, 0.12, 0.018, "metal")
    else:
        part("Item", 0.0, 0.0, h / 2.0, w, d, h, "metal" if cat == "appliance" else "sofa")

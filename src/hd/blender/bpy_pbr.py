"""Pure Blender (`bpy`) PBR image-texture material factory & world-meter box UV projector.

ONLY imports Python stdlib and `bpy`; NEVER imports `hd` or third-party `.venv` packages.
"""

from __future__ import annotations

import json
from pathlib import Path

try:
    import bpy  # type: ignore[import-not-found]
except ModuleNotFoundError:
    bpy = None  # type: ignore[assignment]


# (key, mat_name, hex_fallback, rough, metallic, alpha, emit, tex_stem, repeat_m, normal_strength)
PBR_MAT_SPECS: list[tuple[str, str, str, float, float, float, float, str, float, float]] = [
    ("wall", "WallMat", "#EAE2D5", 0.78, 0.0, 1.0, 0.0, "limewash_plaster", 2.40, 0.42),
    ("wall_cap", "WallCapMat", "#2C2520", 0.62, 0.0, 1.0, 0.0, "", 1.0, 0.0),
    ("oak_floor", "OakParquet", "#C8AF8F", 0.34, 0.0, 1.0, 0.0, "basketweave_parquet", 1.15, 0.72),
    ("wet_floor", "TravertineTile", "#DDD1BF", 0.38, 0.0, 1.0, 0.0, "roman_travertine", 1.50, 0.62),
    ("glass", "WindowGlass", "#E6F1F5", 0.02, 0.0, 0.10, 0.0, "", 1.0, 0.0),
    ("mirror", "SilverMirror", "#F2F4F5", 0.015, 0.97, 1.0, 0.0, "", 1.0, 0.0),
    ("obstacle", "CladColumn", "#E6DCCC", 0.68, 0.0, 1.0, 0.0, "limewash_plaster", 2.20, 0.35),
    ("walnut", "SmokedWalnut", "#462D1D", 0.28, 0.0, 1.0, 0.0, "smoked_walnut", 0.95, 0.62),
    ("door", "ChampagneLacquer", "#DDD0BC", 0.26, 0.0, 1.0, 0.0, "limewash_plaster", 3.20, 0.10),
    ("jade_marble", "ColdEmeraldStone", "#C6D3C5", 0.12, 0.0, 1.0, 0.0, "cold_emerald_marble", 1.75, 0.35),
    ("warm_marble", "WarmCalacatta", "#EFE9DD", 0.12, 0.0, 1.0, 0.0, "warm_calacatta", 1.65, 0.32),
    ("jade_lit", "BacklitJadeStone", "#D6E3D5", 0.15, 0.0, 1.0, 0.42, "cold_emerald_marble", 1.65, 0.28),
    ("pearl_mosaic", "PearlMosaic", "#EFEAE0", 0.15, 0.12, 1.0, 0.18, "pearl_mosaic", 0.63, 0.88),
    ("cognac", "CognacLeather", "#7A4324", 0.36, 0.0, 1.0, 0.0, "cognac_leather", 0.55, 0.68),
    ("brass", "BrushedBrass", "#C29B5C", 0.22, 0.91, 1.0, 0.0, "", 0.5, 0.0),
    ("led_warm", "WarmLEDStrip", "#FFD998", 0.22, 0.0, 1.0, 4.8, "", 0.5, 0.0),
    ("alabaster", "WarmAlabaster", "#FFE5BA", 0.34, 0.0, 1.0, 0.92, "warm_calacatta", 0.65, 0.18),
    ("sofa", "BoucleCream", "#EDE6DA", 0.88, 0.0, 1.0, 0.0, "cream_boucle", 0.46, 0.78),
    ("rug_pile", "VintageWoolRug", "#B5A693", 0.78, 0.0, 1.0, 0.0, "vintage_rug", 1.85, 0.72),
    ("rug_border", "RugTaupeBorder", "#968572", 0.82, 0.0, 1.0, 0.0, "vintage_rug", 1.40, 0.55),
    ("art_canvas", "FireplaceArt", "#DFD4C2", 0.66, 0.0, 1.0, 0.0, "fireplace_art", 1.00, 0.88),
    ("gallery_art", "GalleryWallArt", "#E4DACB", 0.68, 0.0, 1.0, 0.0, "gallery_art_warm", 1.00, 0.85),
    ("fabric_white", "WarmLinen", "#F3EDE2", 0.84, 0.0, 1.0, 0.0, "cream_boucle", 0.44, 0.52),
    ("headboard", "ChampagneLeather", "#DACDBE", 0.44, 0.0, 1.0, 0.0, "limewash_plaster", 1.40, 0.28),
    ("ceramic", "CeramicWhite", "#F8F7F3", 0.09, 0.0, 1.0, 0.0, "", 0.8, 0.0),
    ("metal", "ChampagneMetal", "#BD9E69", 0.24, 0.88, 1.0, 0.0, "", 0.6, 0.0),
    ("dark_metal", "DarkBronze", "#241E1B", 0.25, 0.86, 1.0, 0.0, "", 0.6, 0.0),
    ("stone_sill", "TravertineSill", "#DDD1BF", 0.24, 0.0, 1.0, 0.0, "roman_travertine", 1.40, 0.48),
    ("curtain", "ChampagneDrapes", "#C8B8A1", 0.86, 0.0, 1.0, 0.0, "cream_boucle", 0.58, 0.55),
    ("sheer", "IvorySheer", "#FAF8F4", 0.48, 0.0, 0.20, 0.0, "", 0.8, 0.0),
]

COAT_SPECS: dict[str, tuple[float, float]] = {
    "jade_marble": (0.82, 0.05), "warm_marble": (0.80, 0.05), "pearl_mosaic": (0.72, 0.08),
    "door": (0.42, 0.16), "walnut": (0.26, 0.24), "oak_floor": (0.22, 0.28),
    "ceramic": (0.88, 0.03), "cognac": (0.22, 0.34),
}
SHEEN_KEYS = {"sofa", "rug_pile", "rug_border", "fabric_white", "curtain", "headboard", "cognac"}


def _hex_rgba(hex_color: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    c = hex_color.lstrip("#")
    return (0.90, 0.87, 0.82, alpha) if len(c) != 6 else (int(c[0:2], 16) / 255.0, int(c[2:4], 16) / 255.0, int(c[4:6], 16) / 255.0, alpha)


def find_textures_dir(resolved_json: Path, state_path_str: str | None = None) -> Path | None:
    """Locate `<project>/assets/textures/`, falling back to repo-root `textures_library/textures/`."""
    probes = ([Path(state_path_str).resolve()] if state_path_str else []) + [resolved_json.resolve()]
    for base in probes:
        for parent in base.parents:
            cand = parent / "assets" / "textures"
            if cand.is_dir():
                return cand
    shared = Path(__file__).resolve().parents[3] / "textures_library" / "textures"
    return shared if shared.is_dir() else None


def _load_cached_img(img_cache: dict[str, object], fp: Path, *, non_color: bool = False):
    key = f"{fp}|{'nc' if non_color else 'srgb'}"
    if key not in img_cache:
        im = bpy.data.images.load(str(fp))
        if non_color and hasattr(im, "colorspace_settings"):
            im.colorspace_settings.name = "Non-Color"
        img_cache[key] = im
    return img_cache[key]


def _load_palette_overrides(resolved_json: Path) -> dict[str, dict[str, object]]:
    if not resolved_json.is_file():
        return {}
    doc = json.loads(resolved_json.read_text(encoding="utf-8"))
    ps = doc.get("palette_spec") if isinstance(doc, dict) else None
    ovr = ps.get("overrides") if isinstance(ps, dict) else None
    return ovr if isinstance(ovr, dict) else {}


def build_pbr_materials(resolved_json: Path, state_path_str: str | None = None) -> tuple[dict[str, object], dict[str, float]]:
    """Create Principled BSDF materials wired to 2K BaseColor + Normal + Roughness PBR maps."""
    tex_dir = find_textures_dir(resolved_json, state_path_str)
    overrides = _load_palette_overrides(resolved_json)
    mats: dict[str, object] = {}
    repeat_by_name: dict[str, float] = {}
    img_cache: dict[str, object] = {}

    for key, name, base_hx, base_rough, base_met, alpha, emit, base_stem, rep_m, nor_s in PBR_MAT_SPECS:
        raw_ovr = overrides.get(key)
        ovr = raw_ovr if isinstance(raw_ovr, dict) else {}
        hx = str(ovr.get("hex", base_hx))
        rough = float(ovr.get("rough", base_rough))
        met = float(ovr.get("metallic", base_met))
        stem = str(ovr.get("tex_stem", base_stem))
        hex_changed = hx.strip().upper() != base_hx.strip().upper()
        rough_changed = abs(rough - base_rough) > 1e-4

        rgba = _hex_rgba(hx, alpha)
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        mat.diffuse_color = rgba
        repeat_by_name[name] = rep_m

        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        if bsdf is not None:
            for inp_k, val in (("Base Color", rgba), ("Roughness", rough), ("Metallic", met), ("Alpha", alpha)):
                if inp_k in bsdf.inputs and (inp_k != "Alpha" or alpha < 1.0):
                    bsdf.inputs[inp_k].default_value = val

            tex_path = (tex_dir / f"{stem}.jpg") if (tex_dir and stem) else None
            if tex_path is not None and tex_path.is_file():
                tc = nt.nodes.new("ShaderNodeTexCoord")
                ti = nt.nodes.new("ShaderNodeTexImage")
                ti.label = "BaseColorTex"
                ti.image = _load_cached_img(img_cache, tex_path, non_color=False)
                nt.links.new(tc.outputs["UV"], ti.inputs["Vector"])
                if key in {"door", "headboard", "rug_border"} or hex_changed or "tint" in ovr:
                    mix = nt.nodes.new("ShaderNodeMix")
                    mix.data_type = "RGBA"
                    mix.inputs["Factor"].default_value = float(ovr.get("tint", 0.68))
                    mix.inputs["B"].default_value = rgba
                    nt.links.new(ti.outputs["Color"], mix.inputs["A"])
                    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
                else:
                    nt.links.new(ti.outputs["Color"], bsdf.inputs["Base Color"])

                rgh_path = tex_dir / f"{stem}_rough.jpg"
                if rgh_path.is_file() and key not in {"door", "headboard"} and not rough_changed and "Roughness" in bsdf.inputs:
                    ti_r = nt.nodes.new("ShaderNodeTexImage")
                    ti_r.image = _load_cached_img(img_cache, rgh_path, non_color=True)
                    nt.links.new(tc.outputs["UV"], ti_r.inputs["Vector"])
                    nt.links.new(ti_r.outputs["Color"], bsdf.inputs["Roughness"])

                nor_path = tex_dir / f"{stem}_nor.jpg"
                if nor_s > 0.0 and "Normal" in bsdf.inputs:
                    if nor_path.is_file():
                        ti_n = nt.nodes.new("ShaderNodeTexImage")
                        ti_n.image = _load_cached_img(img_cache, nor_path, non_color=True)
                        nt.links.new(tc.outputs["UV"], ti_n.inputs["Vector"])
                        nm = nt.nodes.new("ShaderNodeNormalMap")
                        nm.inputs["Strength"].default_value = nor_s
                        nt.links.new(ti_n.outputs["Color"], nm.inputs["Color"])
                        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
                    else:
                        bmp = nt.nodes.new("ShaderNodeBump")
                        bmp.inputs["Strength"].default_value = nor_s * 0.25
                        bmp.inputs["Distance"].default_value = 0.004
                        nt.links.new(ti.outputs["Color"], bmp.inputs["Height"])
                        nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

                if emit > 0.0 and "Emission Color" in bsdf.inputs:
                    nt.links.new(ti.outputs["Color"], bsdf.inputs["Emission Color"])

            if emit > 0.0:
                if "Emission Color" in bsdf.inputs and not bsdf.inputs["Emission Color"].is_linked:
                    bsdf.inputs["Emission Color"].default_value = rgba
                if "Emission Strength" in bsdf.inputs:
                    bsdf.inputs["Emission Strength"].default_value = emit
            coat_val = ovr.get("coat", COAT_SPECS.get(key))
            if isinstance(coat_val, (list, tuple)) and len(coat_val) == 2 and float(coat_val[0]) > 0.0 and "Coat Weight" in bsdf.inputs:
                bsdf.inputs["Coat Weight"].default_value = float(coat_val[0])
                bsdf.inputs["Coat Roughness"].default_value = float(coat_val[1])
            def_sh = (0.20 if key == "cognac" else 0.62) if key in SHEEN_KEYS else 0.0
            raw_sh = ovr.get("sheen", def_sh)
            sh_w = (def_sh or 0.62) if raw_sh is True else (0.0 if raw_sh is False else float(raw_sh))
            if sh_w > 0.0 and "Sheen Weight" in bsdf.inputs:
                bsdf.inputs["Sheen Weight"].default_value = sh_w
                bsdf.inputs["Sheen Roughness"].default_value = 0.48

        if alpha < 1.0 and hasattr(mat, "blend_method"):
            mat.blend_method = "BLEND"
        mats[key] = mat

    return mats, repeat_by_name


def apply_scene_world_uvs(repeat_by_name: dict[str, float]) -> None:
    """Project distortion-free real-meter triplanar box UVs onto procedural/millwork meshes."""
    for obj in bpy.data.objects:
        if obj.type != "MESH" or obj.data is None or not obj.users_collection:
            continue
        # Keep artist-unwrapped UVs on imported loose-furniture GLB assets
        if obj.name.startswith(("Asset_", "_Tpl_")) and len(obj.data.uv_layers) > 0:
            continue
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        mw = obj.matrix_world
        rot_m = mw.to_3x3()
        w_verts = [mw @ v.co for v in mesh.vertices]
        slots = mesh.materials
        is_art = obj.name.startswith(("ArtCanvas_", "GalleryCanvas_"))
        if is_art and w_verts:
            xs_a = [v.x for v in w_verts]
            ys_a = [v.y for v in w_verts]
            zs_a = [v.z for v in w_verts]
            span_h = max(1e-4, max(max(xs_a) - min(xs_a), max(ys_a) - min(ys_a)))
            use_x = (max(xs_a) - min(xs_a)) >= (max(ys_a) - min(ys_a))
            u0 = min(xs_a) if use_x else min(ys_a)
            z0_a, span_z = min(zs_a), max(1e-4, max(zs_a) - min(zs_a))
            for poly in mesh.polygons:
                for l_idx in poly.loop_indices:
                    wc = w_verts[mesh.loops[l_idx].vertex_index]
                    uv_layer.data[l_idx].uv = (((wc.x if use_x else wc.y) - u0) / span_h, (wc.z - z0_a) / span_z)
            continue

        for poly in mesh.polygons:
            m_obj = slots[poly.material_index] if (0 <= poly.material_index < len(slots) and slots[poly.material_index] is not None) else None
            rep = repeat_by_name.get(m_obj.name.split(".")[0], 1.2) if m_obj is not None else 1.2
            wn = (rot_m @ poly.normal).normalized()
            ax, ay, az = abs(wn.x), abs(wn.y), abs(wn.z)
            mode = 2 if (az >= ax and az >= ay) else (1 if ay >= ax else 0)
            for l_idx in poly.loop_indices:
                v_idx = mesh.loops[l_idx].vertex_index
                wc = w_verts[v_idx]
                if mode == 2:
                    uv_layer.data[l_idx].uv = (wc.x / rep, wc.y / rep)
                elif mode == 1:
                    uv_layer.data[l_idx].uv = (wc.x / rep, wc.z / rep)
                else:
                    uv_layer.data[l_idx].uv = (wc.y / rep, wc.z / rep)

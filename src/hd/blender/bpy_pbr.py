"""Pure Blender (`bpy`) 4K micro-PBR material factory, physical sheer, fire shaders & asset upgrader (stdlib + bpy only)."""
from __future__ import annotations
import json
from pathlib import Path
try: import bpy  # type: ignore[import-not-found]
except ModuleNotFoundError: bpy = None  # type: ignore[assignment]

PBR_MAT_SPECS: list[tuple[str, str, str, float, float, float, float, str, float, float]] = [
    ("wall", "WallMat", "#EAE2D5", 0.78, 0.0, 1.0, 0.0, "limewash_plaster", 2.40, 0.44), ("wall_cap", "WallCapMat", "#2C2520", 0.62, 0.0, 1.0, 0.0, "", 1.0, 0.0), ("oak_floor", "OakParquet", "#C8AF8F", 0.32, 0.0, 1.0, 0.0, "basketweave_parquet", 2.40, 0.74), ("wet_floor", "TravertineTile", "#EBE4D8", 0.24, 0.0, 1.0, 0.0, "roman_travertine", 1.60, 0.22), ("glass", "WindowGlass", "#E6F1F5", 0.02, 0.0, 0.10, 0.0, "", 1.0, 0.0), ("mirror", "SilverMirror", "#F2F4F5", 0.015, 0.97, 1.0, 0.0, "", 1.0, 0.0),
    ("obstacle", "CladColumn", "#E6DCCC", 0.68, 0.0, 1.0, 0.0, "limewash_plaster", 2.20, 0.36), ("walnut", "SmokedWalnut", "#4A301F", 0.25, 0.0, 1.0, 0.0, "smoked_walnut", 1.15, 0.68), ("door", "ChampagneLacquer", "#DDD0BC", 0.22, 0.0, 1.0, 0.0, "limewash_plaster", 3.20, 0.10), ("jade_marble", "ColdEmeraldStone", "#C6D3C5", 0.08, 0.0, 1.0, 0.0, "cold_emerald_marble", 1.75, 0.36), ("warm_marble", "WarmCalacatta", "#EFE9DD", 0.08, 0.0, 1.0, 0.0, "warm_calacatta", 1.65, 0.34),
    ("nero_marble", "NeroMarquina", "#1B1A18", 0.08, 0.0, 1.0, 0.0, "nero_marquina", 1.65, 0.34), ("jade_lit", "BacklitJadeStone", "#D6E3D5", 0.14, 0.0, 1.0, 0.42, "cold_emerald_marble", 1.65, 0.28), ("pearl_mosaic", "PearlMosaic", "#EFEAE0", 0.08, 0.0, 1.0, 0.0, "pearl_mosaic", 0.63, 0.92), ("cognac", "CognacLeather", "#7A4324", 0.34, 0.0, 1.0, 0.0, "cognac_leather", 0.55, 0.72), ("brass", "BrushedBrass", "#C29B5C", 0.21, 0.91, 1.0, 0.0, "", 0.5, 0.0),
    ("led_warm", "WarmLEDStrip", "#FFD998", 0.22, 0.0, 1.0, 4.8, "", 0.5, 0.0), ("alabaster", "WarmAlabaster", "#FFE5BA", 0.34, 0.0, 1.0, 0.92, "", 0.65, 0.0), ("sofa", "BoucleCream", "#EDE6DA", 0.86, 0.0, 1.0, 0.0, "cream_boucle", 0.46, 0.85), ("rug_pile", "VintageWoolRug", "#B5A693", 0.80, 0.0, 1.0, 0.0, "vintage_rug", 2.35, 0.90), ("rug_border", "RugTaupeBorder", "#968572", 0.82, 0.0, 1.0, 0.0, "vintage_rug", 1.65, 0.65),
    ("art_canvas", "FireplaceArt", "#DFD4C2", 0.66, 0.0, 1.0, 0.0, "fireplace_art", 1.00, 0.88), ("gallery_art", "GalleryWallArt", "#E4DACB", 0.68, 0.0, 1.0, 0.0, "gallery_art_warm", 1.00, 0.85), ("fabric_white", "WarmLinen", "#F3EDE2", 0.84, 0.0, 1.0, 0.0, "cream_boucle", 0.44, 0.64), ("headboard", "ChampagneLeather", "#DACDBE", 0.42, 0.0, 1.0, 0.0, "limewash_plaster", 1.40, 0.28), ("ceramic", "CeramicWhite", "#F8F7F3", 0.07, 0.0, 1.0, 0.0, "", 0.8, 0.0),
    ("metal", "ChampagneMetal", "#BD9E69", 0.22, 0.88, 1.0, 0.0, "", 0.6, 0.0), ("dark_metal", "DarkBronze", "#241E1B", 0.24, 0.86, 1.0, 0.0, "", 0.6, 0.0), ("stone_sill", "TravertineSill", "#EBE4D8", 0.22, 0.0, 1.0, 0.0, "roman_travertine", 1.60, 0.20), ("curtain", "ChampagneDrapes", "#C8B8A1", 0.86, 0.0, 1.0, 0.0, "cream_boucle", 0.58, 0.62), ("sheer", "IvorySheer", "#FAF6EE", 0.52, 0.0, 0.32, 0.0, "linen_voile", 0.42, 0.55),
]
COAT_SPECS: dict[str, tuple[float, float]] = {"jade_marble": (0.92, 0.028), "warm_marble": (0.92, 0.028), "nero_marble": (0.92, 0.028), "pearl_mosaic": (0.95, 0.032), "ceramic": (0.92, 0.028), "wet_floor": (0.42, 0.12), "stone_sill": (0.42, 0.12), "door": (0.36, 0.15), "walnut": (0.36, 0.15), "oak_floor": (0.24, 0.24), "cognac": (0.28, 0.28)}
BEVEL_KEYS = {"obstacle", "door", "walnut", "oak_floor", "wet_floor", "jade_marble", "warm_marble", "nero_marble", "pearl_mosaic", "stone_sill", "ceramic", "brass", "metal", "dark_metal"}
IMPERF_KEYS = {"oak_floor", "wet_floor", "walnut", "door", "jade_marble", "warm_marble", "nero_marble", "cognac", "brass"}
FABRIC_SHEEN_KEYS = {"sofa", "rug_pile", "rug_border", "fabric_white", "curtain"}
SHEEN_KEYS = FABRIC_SHEEN_KEYS | {"headboard", "cognac"}
_SHARED_TEX = Path(__file__).resolve().parents[3] / "textures_library" / "textures"

def _hex_rgba(hx: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    c = hx.lstrip("#")
    return (0.90, 0.87, 0.82, alpha) if len(c) != 6 else (int(c[0:2], 16) / 255.0, int(c[2:4], 16) / 255.0, int(c[4:6], 16) / 255.0, alpha)
def _set_sheen(bsdf, weight: float, rough: float = 0.36) -> None:
    if "Sheen Weight" in bsdf.inputs: bsdf.inputs["Sheen Weight"].default_value, bsdf.inputs["Sheen Roughness"].default_value = weight, rough
    if "Sheen Tint" in bsdf.inputs: bsdf.inputs["Sheen Tint"].default_value = (0.98, 0.95, 0.90, 1.0) if getattr(bsdf.inputs["Sheen Tint"], "type", "") == "RGBA" else 0.95
def _set_coat(nt, bsdf, cw: float, cr: float, nor_sock=None) -> None:
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value, bsdf.inputs["Coat Roughness"].default_value = cw, cr
        if nor_sock is not None and "Coat Normal" in bsdf.inputs: nt.links.new(nor_sock, bsdf.inputs["Coat Normal"])
def _link_map_range(nt, src_sock, dst_sock, f0: float, f1: float, t0: float, t1: float, *, clamp: bool = True):
    mr = nt.nodes.new("ShaderNodeMapRange"); mr.clamp = clamp
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value, mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = f0, f1, t0, t1
    nt.links.new(src_sock, mr.inputs["Value"])
    if dst_sock is not None: nt.links.new(mr.outputs["Result"], dst_sock)
    return mr.outputs["Result"]
def _math_op(nt, op: str, a, b=None):
    nd = nt.nodes.new("ShaderNodeMath"); nd.operation = op
    nt.links.new(a, nd.inputs[0]) if not isinstance(a, (int, float)) else setattr(nd.inputs[0], "default_value", float(a))
    if b is not None: nt.links.new(b, nd.inputs[1]) if not isinstance(b, (int, float)) else setattr(nd.inputs[1], "default_value", float(b))
    return nd.outputs["Value"]
def _ramp_node(nt, fac_sock, stops: list[tuple[float, tuple[float, float, float, float]]]):
    cr = nt.nodes.new("ShaderNodeValToRGB"); els = cr.color_ramp.elements
    while len(els) < len(stops): els.new(0.5)
    for idx, (pos, col) in enumerate(stops): els[idx].position, els[idx].color = pos, col
    nt.links.new(fac_sock, cr.inputs["Fac"])
    return cr.outputs["Color"]

def _add_surface_imperfection(nt, bsdf, amp: float = 0.045) -> None:
    geo, ns = nt.nodes.new("ShaderNodeNewGeometry"), nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value, ns.inputs["Detail"].default_value, ns.inputs["Roughness"].default_value = 1.4, 5.0, 0.65
    nt.links.new(geo.outputs["Position"], ns.inputs["Vector"])
    mr_out = _link_map_range(nt, ns.outputs["Fac"], None, 0.22, 0.78, -amp, amp)
    has_coat = "Coat Weight" in bsdf.inputs and "Coat Roughness" in bsdf.inputs and float(bsdf.inputs["Coat Weight"].default_value) > 0.2
    for sname in (("Roughness", "Coat Roughness") if has_coat else ("Roughness",)):
        if sname not in bsdf.inputs: continue
        sock, cl = bsdf.inputs[sname], nt.nodes.new("ShaderNodeClamp")
        cl.inputs["Min"].default_value, cl.inputs["Max"].default_value = 0.02, 0.96
        nt.links.new(_math_op(nt, "ADD", sock.links[0].from_socket if sock.is_linked else float(sock.default_value), mr_out), cl.inputs["Value"]); nt.links.new(cl.outputs["Result"], sock)

def _mix_rgba(nt, a_sock, b_rgba: tuple[float, ...], fac: float, dst_sock) -> None:
    mx = nt.nodes.new("ShaderNodeMix"); mx.data_type, mx.inputs["Factor"].default_value, mx.inputs["B"].default_value = "RGBA", fac, b_rgba
    nt.links.new(a_sock, mx.inputs["A"]); nt.links.new(mx.outputs["Result"], dst_sock)
def _mix_shaders(nt, fac, s1, s2):
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fac, mx.inputs[0]) if not isinstance(fac, (int, float)) else setattr(mx.inputs[0], "default_value", float(fac))
    nt.links.new(s1, mx.inputs[1]); nt.links.new(s2, mx.inputs[2])
    return mx.outputs["Shader"]
def _attach_bevel(nt, nor_sock, radius: float):
    bev = nt.nodes.new("ShaderNodeBevel"); bev.samples, bev.inputs["Radius"].default_value = 4, radius
    if nor_sock is not None: nt.links.new(nor_sock, bev.inputs["Normal"])
    return bev.outputs["Normal"]
def find_textures_dir(resolved_json: Path, state_path_str: str | None = None) -> Path | None:
    for base in ([Path(state_path_str).resolve()] if state_path_str else []) + [resolved_json.resolve()]:
        for parent in base.parents:
            if (parent / "assets" / "textures").is_dir(): return parent / "assets" / "textures"
    return _SHARED_TEX if _SHARED_TEX.is_dir() else None
def _resolve_tex(tex_dir: Path | None, fname: str) -> Path | None:
    return next((p for d in (tex_dir, _SHARED_TEX) if d is not None and (p := d / fname).is_file()), None)
def _tex_node(nt, img_cache: dict[str, object], fp: Path, vec_sock, *, non_color: bool = False, box: bool = False):
    key = f"{fp}|{'nc' if non_color else 'srgb'}"
    if key not in img_cache:
        im = bpy.data.images.load(str(fp))
        if non_color and hasattr(im, "colorspace_settings"): im.colorspace_settings.name = "Non-Color"
        img_cache[key] = im
    ti = nt.nodes.new("ShaderNodeTexImage"); ti.image = img_cache[key]
    if box: ti.projection, ti.projection_blend = "BOX", 0.25
    nt.links.new(vec_sock, ti.inputs["Vector"])
    return ti
def _norm_node(nt, img_cache: dict[str, object], fp: Path, vec_sock, strength: float, *, box: bool = False):
    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = strength
    nt.links.new(_tex_node(nt, img_cache, fp, vec_sock, non_color=True, box=box).outputs["Color"], nm.inputs["Color"])
    return nm.outputs["Normal"]

def _build_physical_sheer(mat, tex_dir: Path | None, img_cache: dict[str, object]) -> None:
    nt = mat.node_tree
    out = nt.nodes.get("Material Output") or nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.get("Principled BSDF") or nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value, bsdf.inputs["Roughness"].default_value = _hex_rgba("#FAF6EE"), 0.52
    if "Alpha" in bsdf.inputs: bsdf.inputs["Alpha"].default_value = 1.0
    _set_sheen(bsdf, 0.80, 0.36)
    transl = nt.nodes.new("ShaderNodeBsdfTranslucent"); transl.inputs["Color"].default_value = _hex_rgba("#FFF9EE")
    lv_c, lv_n = _resolve_tex(tex_dir, "linen_voile.jpg"), _resolve_tex(tex_dir, "linen_voile_nor.jpg")
    if lv_c or lv_n:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        if lv_c: nt.links.new(_tex_node(nt, img_cache, lv_c, tc.outputs["UV"]).outputs["Color"], bsdf.inputs["Base Color"])
        if lv_n:
            ns = _norm_node(nt, img_cache, lv_n, tc.outputs["UV"], 0.55)
            nt.links.new(ns, bsdf.inputs["Normal"]); nt.links.new(ns, transl.inputs["Normal"])
    tr_v, tr_s, lw, lp, mx_v = nt.nodes.new("ShaderNodeBsdfTransparent"), nt.nodes.new("ShaderNodeBsdfTransparent"), nt.nodes.new("ShaderNodeLayerWeight"), nt.nodes.new("ShaderNodeLightPath"), nt.nodes.new("ShaderNodeMixShader")
    tr_v.inputs["Color"].default_value, tr_s.inputs["Color"].default_value, lw.inputs["Blend"].default_value = (1.0, 1.0, 1.0, 1.0), (0.84, 0.82, 0.79, 1.0), 0.38
    _link_map_range(nt, lw.outputs["Facing"], mx_v.inputs[0], 0.0, 1.0, 0.32, 0.75)
    nt.links.new(tr_v.outputs["BSDF"], mx_v.inputs[1]); nt.links.new(_mix_shaders(nt, 0.50, bsdf.outputs["BSDF"], transl.outputs["BSDF"]), mx_v.inputs[2])
    nt.links.new(_mix_shaders(nt, lp.outputs["Is Shadow Ray"], mx_v.outputs["Shader"], tr_s.outputs["BSDF"]), out.inputs["Surface"])

def _build_fire_materials(mats: dict[str, object]) -> None:
    me = bpy.data.materials.new("FireEmberMat"); me.use_nodes, me.diffuse_color = True, _hex_rgba("#F2B654")
    nte = me.node_tree; nte.nodes.clear()
    out_e, eme, bse, lpe = nte.nodes.new("ShaderNodeOutputMaterial"), nte.nodes.new("ShaderNodeEmission"), nte.nodes.new("ShaderNodeBsdfDiffuse"), nte.nodes.new("ShaderNodeLightPath")
    eme.inputs["Color"].default_value, eme.inputs["Strength"].default_value, bse.inputs["Color"].default_value = _hex_rgba("#F5C470"), 1.55, _hex_rgba("#221C18")
    nte.links.new(_mix_shaders(nte, lpe.outputs["Is Diffuse Ray"], eme.outputs["Emission"], bse.outputs["BSDF"]), out_e.inputs["Surface"])
    mats["fire_ember"] = me

    mf = bpy.data.materials.new("FireFlameMat"); mf.use_nodes, mf.diffuse_color = True, (0.96, 0.72, 0.34, 0.82)
    if hasattr(mf, "blend_method"): mf.blend_method = "BLEND"
    ntf = mf.node_tree; ntf.nodes.clear()
    out, tc, sep, mp = ntf.nodes.new("ShaderNodeOutputMaterial"), ntf.nodes.new("ShaderNodeTexCoord"), ntf.nodes.new("ShaderNodeSeparateXYZ"), ntf.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (7.2, 1.45, 1.0)
    ntf.links.new(tc.outputs["UV"], sep.inputs["Vector"]); ntf.links.new(tc.outputs["UV"], mp.inputs["Vector"])
    env_u = _link_map_range(ntf, _math_op(ntf, "ABSOLUTE", _math_op(ntf, "SUBTRACT", sep.outputs["X"], 0.5)), None, 0.32, 0.50, 1.0, 0.0)
    env_v = _math_op(ntf, "POWER", _link_map_range(ntf, sep.outputs["Y"], None, 0.0, 0.96, 1.0, 0.0), 1.45)
    na, nb = ntf.nodes.new("ShaderNodeTexNoise"), ntf.nodes.new("ShaderNodeTexNoise")
    na.inputs["Scale"].default_value, na.inputs["Detail"].default_value, na.inputs["Roughness"].default_value, na.inputs["Distortion"].default_value = 2.0, 6.0, 0.58, 1.35
    nb.inputs["Scale"].default_value, nb.inputs["Detail"].default_value, nb.inputs["Distortion"].default_value = 5.2, 5.0, 0.85
    ntf.links.new(mp.outputs["Vector"], na.inputs["Vector"]); ntf.links.new(mp.outputs["Vector"], nb.inputs["Vector"])
    turb = _math_op(ntf, "ADD", _link_map_range(ntf, na.outputs["Fac"], None, 0.30, 0.74, 0.04, 1.55, clamp=False), _math_op(ntf, "MULTIPLY", nb.outputs["Fac"], 0.28))
    inten = _math_op(ntf, "MULTIPLY", _math_op(ntf, "MULTIPLY", env_u, env_v), turb)
    a_col = _ramp_node(ntf, inten, [(0.20, (0.0, 0.0, 0.0, 1.0)), (0.34, (0.68, 0.68, 0.68, 1.0)), (0.56, (0.94, 0.94, 0.94, 1.0))])
    f_col = _ramp_node(ntf, inten, [(0.20, _hex_rgba("#C88632")), (0.42, _hex_rgba("#EAB254")), (0.68, _hex_rgba("#FFD98A")), (0.94, _hex_rgba("#FFF4CC"))])
    em, tr1, tr2, lp = ntf.nodes.new("ShaderNodeEmission"), ntf.nodes.new("ShaderNodeBsdfTransparent"), ntf.nodes.new("ShaderNodeBsdfTransparent"), ntf.nodes.new("ShaderNodeLightPath")
    em.inputs["Strength"].default_value = 1.42; ntf.links.new(f_col, em.inputs["Color"])
    no_gi = _math_op(ntf, "MAXIMUM", lp.outputs["Is Diffuse Ray"], lp.outputs["Is Shadow Ray"])
    ntf.links.new(_mix_shaders(ntf, no_gi, _mix_shaders(ntf, a_col, tr1.outputs["BSDF"], em.outputs["Emission"]), tr2.outputs["BSDF"]), out.inputs["Surface"])
    mats["fire_flame"] = mf

def build_pbr_materials(resolved_json: Path, state_path_str: str | None = None) -> tuple[dict[str, object], dict[str, float]]:
    tex_dir = find_textures_dir(resolved_json, state_path_str)
    ps = json.loads(resolved_json.read_text(encoding="utf-8")).get("palette_spec") if resolved_json.is_file() else None
    overrides = ps.get("overrides") if isinstance(ps, dict) and isinstance(ps.get("overrides"), dict) else {}
    mats, repeat_by_name, img_cache = {}, {}, {}
    for key, name, base_hx, base_rough, base_met, alpha, emit, base_stem, rep_m, nor_s in PBR_MAT_SPECS:
        ovr = overrides.get(key) if isinstance(overrides.get(key), dict) else {}
        hx, rough, met, stem = str(ovr.get("hex", base_hx)), float(ovr.get("rough", base_rough)), float(ovr.get("metallic", base_met)), str(ovr.get("tex_stem", base_stem))
        rgba, mat = _hex_rgba(hx, alpha), bpy.data.materials.new(name)
        mat.use_nodes, mat.diffuse_color, repeat_by_name[name] = True, rgba, rep_m
        if key == "sheer": _build_physical_sheer(mat, tex_dir, img_cache); mats[key] = mat; continue
        nt, bsdf, nor_sock = mat.node_tree, mat.node_tree.nodes.get("Principled BSDF"), None
        if bsdf is not None:
            bsdf.inputs["Base Color"].default_value, bsdf.inputs["Roughness"].default_value, bsdf.inputs["Metallic"].default_value = rgba, rough, met
            if alpha < 1.0 and "Alpha" in bsdf.inputs: bsdf.inputs["Alpha"].default_value = alpha
            if stem and (tex_p := _resolve_tex(tex_dir, f"{stem}.jpg")) is not None:
                tc = nt.nodes.new("ShaderNodeTexCoord"); ti = _tex_node(nt, img_cache, tex_p, tc.outputs["UV"]); ti.label = "BaseColorTex"
                if key in {"door", "headboard", "rug_border"} or hx.strip().upper() != base_hx.strip().upper() or "tint" in ovr:
                    _mix_rgba(nt, ti.outputs["Color"], rgba, float(ovr.get("tint", 0.68)), bsdf.inputs["Base Color"])
                else: nt.links.new(ti.outputs["Color"], bsdf.inputs["Base Color"])
                if (rough_p := _resolve_tex(tex_dir, f"{stem}_rough.jpg")) is not None and key != "headboard" and "Roughness" in bsdf.inputs:
                    rc = _tex_node(nt, img_cache, rough_p, tc.outputs["UV"], non_color=True).outputs["Color"]
                    if key in {"door", "walnut"}:
                        rng_v = (0.66, 0.88, max(0.16, min(0.18, rough - 0.04)), max(0.24, min(0.38, rough + 0.02))) if key == "door" else (0.18, 0.52, max(0.18, rough - 0.07), min(0.46, rough + 0.09))
                        _link_map_range(nt, rc, bsdf.inputs["Roughness"], *rng_v)
                    else: nt.links.new(rc, bsdf.inputs["Roughness"])
                if nor_s > 0.0 and (nor_p := _resolve_tex(tex_dir, f"{stem}_nor.jpg")) is not None: nor_sock = _norm_node(nt, img_cache, nor_p, tc.outputs["UV"], nor_s)
                elif nor_s > 0.0:
                    bmp = nt.nodes.new("ShaderNodeBump"); bmp.inputs["Strength"].default_value, bmp.inputs["Distance"].default_value = nor_s * 0.25, 0.004
                    nt.links.new(ti.outputs["Color"], bmp.inputs["Height"]); nor_sock = bmp.outputs["Normal"]
                if emit > 0.0 and "Emission Color" in bsdf.inputs: nt.links.new(ti.outputs["Color"], bsdf.inputs["Emission Color"])
            if key in BEVEL_KEYS: nor_sock = _attach_bevel(nt, nor_sock, 0.0022)
            if nor_sock is not None and "Normal" in bsdf.inputs: nt.links.new(nor_sock, bsdf.inputs["Normal"])
            if emit > 0.0 and "Emission Strength" in bsdf.inputs:
                if "Emission Color" in bsdf.inputs and not bsdf.inputs["Emission Color"].is_linked: bsdf.inputs["Emission Color"].default_value = rgba
                bsdf.inputs["Emission Strength"].default_value = emit
            coat_val = ovr.get("coat", COAT_SPECS.get(key))
            if isinstance(coat_val, (list, tuple)) and len(coat_val) == 2 and float(coat_val[0]) > 0.0:
                cw, cr = float(coat_val[0]), float(coat_val[1])
                cw, cr = (max(cw, 0.92), min(cr, 0.028)) if (key in {"jade_marble", "warm_marble", "nero_marble"} and cw >= 0.75) else ((0.36, 0.15) if (key in {"door", "walnut"} and cw >= 0.20) else (cw, cr))
                _set_coat(nt, bsdf, cw, cr, nor_sock)
            if key in IMPERF_KEYS: _add_surface_imperfection(nt, bsdf)
            def_sh = 0.90 if key in FABRIC_SHEEN_KEYS else ((0.22 if key == "cognac" else 0.48) if key in SHEEN_KEYS else 0.0)
            raw_sh = ovr.get("sheen", def_sh)
            sh_w = def_sh if raw_sh is True else (0.0 if raw_sh is False else float(raw_sh))
            if sh_w > 0.0: _set_sheen(bsdf, max(0.90, sh_w) if key in FABRIC_SHEEN_KEYS else sh_w, 0.36 if key in FABRIC_SHEEN_KEYS else 0.40)
        if alpha < 1.0 and hasattr(mat, "blend_method"): mat.blend_method = "BLEND"
        mats[key] = mat
    _build_fire_materials(mats)
    return mats, repeat_by_name

def _classify_asset_mat(otag: str, mtag: str, met: float) -> str:
    if any(k in mtag for k in ("petal", "leaf", "foliage", "bark", "soil", "moss", "fruit", "planter", "alabaster", "shade", "page_block")): return ""
    if met > 0.5 or any(k in mtag for k in ("metal", "brass", "gold", "bronze", "iron", "steel", "chrome", "inox", "bolt")): return "metal"
    if any(k in mtag for k in ("leather", "cognac", "suede", "hide")) or (any(k in otag for k in ("cognac", "tea_armchair")) and not any(k in mtag for k in ("wood", "walnut", "oak", "leg", "frame", "plastic"))): return "leather"
    if any(k in mtag for k in ("marble", "marbre", "stone", "calacatta", "travertine", "concrete", "ceramic", "porcelain", "table_top", "tabletop")) or (any(k in otag for k in ("vase", "tray", "tea_table", "toilet")) and "wood" not in mtag) or ("top" in mtag and any(k in otag for k in ("coffee", "dining_table", "table"))): return "stone"
    if any(k in mtag for k in ("wood", "walnut", "oak", "timber", "veneer", "board", "buffet", "drawer", "leg frame", "seat frame")) or (any(k in otag for k in ("console", "credenza", "desk", "nightstand")) and not any(k in mtag for k in ("fabric", "cloth", "pillow", "cushion", "plastic"))): return "wood"
    if not any(k in mtag for k in ("black", "plastic", "button", "leg", "frame", "wood", "walnut", "oak", "metal", "brass", "gold", "leather", "marble", "stone")) and (any(k in mtag for k in ("fabric", "boucle", "bouclette", "tissu", "cloth", "cushion", "pillow", "linen", "velvet", "chenille", "duvet", "blanket", "sheet", "throw", "seat", "backrest")) or any(k in otag for k in ("sofa", "pillow", "pouf", "bench", "bed", "chair"))): return "fab"
    return ""

def upgrade_imported_asset_materials(mats: dict[str, object], resolved_json: Path, state_path_str: str | None = None) -> None:
    _ = mats
    tex_dir, img_cache, seen = find_textures_dir(resolved_json, state_path_str), {}, set()
    has_any_tex = tex_dir is not None or _SHARED_TEX.is_dir()
    for obj in bpy.data.objects:
        if obj.type != "MESH" or obj.data is None or not obj.name.startswith("Asset_"): continue
        otag = obj.name.lower()
        for mat in obj.data.materials:
            if mat is None or mat.name in seen or not mat.use_nodes or mat.node_tree is None: continue
            seen.add(mat.name)
            nt, mtag, bsdf = mat.node_tree, mat.name.lower(), mat.node_tree.nodes.get("Principled BSDF")
            if bsdf is None or any(k in mtag for k in ("glass", "mirror", "led", "rubber", "paper", "sticker")): continue
            met, rgh = float(bsdf.inputs["Metallic"].default_value), float(bsdf.inputs["Roughness"].default_value)
            if (rgh < 0.04 and met < 0.2) or ("Emission Strength" in bsdf.inputs and float(bsdf.inputs["Emission Strength"].default_value) > 0.05) or not (kind := _classify_asset_mat(otag, mtag, met)): continue
            vec_s = None
            if has_any_tex and kind != "metal":
                tc, mp = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeMapping")
                sc = {"fab": 3.2, "leather": 3.0, "stone": 1.8}.get(kind, 2.5)
                mp.inputs["Scale"].default_value = (sc, sc, sc); nt.links.new(tc.outputs["Object"], mp.inputs["Vector"]); vec_s = mp.outputs["Vector"]
            nor_out = bsdf.inputs["Normal"].links[0].from_socket if bsdf.inputs["Normal"].is_linked else None
            n_stem, n_str = {"fab": ("cream_boucle", 0.72), "leather": ("cognac_leather", 0.58), "wood": ("smoked_walnut", 0.35)}.get(kind, ("", 0.0))
            if vec_s is not None and n_stem and (np := _resolve_tex(tex_dir, f"{n_stem}_nor.jpg")) is not None:
                ns = _norm_node(nt, img_cache, np, vec_s, n_str, box=True)
                if nor_out is not None:
                    mx_n, vm = nt.nodes.new("ShaderNodeMix"), nt.nodes.new("ShaderNodeVectorMath")
                    mx_n.data_type, mx_n.inputs["Factor"].default_value, vm.operation = "VECTOR", 0.58, "NORMALIZE"
                    nt.links.new(nor_out, mx_n.inputs["A"]); nt.links.new(ns, mx_n.inputs["B"]); nt.links.new(mx_n.outputs["Result"], vm.inputs["Vector"]); nor_out = vm.outputs["Vector"]
                else: nor_out = ns
            if kind == "fab":
                bsdf.inputs["Roughness"].default_value = 0.85; _set_sheen(bsdf, 0.92, 0.35)
                if vec_s is not None and (rp := _resolve_tex(tex_dir, "cream_boucle_rough.jpg")) is not None:
                    _link_map_range(nt, _tex_node(nt, img_cache, rp, vec_s, non_color=True, box=True).outputs["Color"], bsdf.inputs["Roughness"], 0.68, 0.96, 0.78, 0.92)
                if vec_s is not None and "book_" not in mtag and not bsdf.inputs["Base Color"].is_linked and (cp := _resolve_tex(tex_dir, "cream_boucle.jpg")) is not None:
                    _mix_rgba(nt, _tex_node(nt, img_cache, cp, vec_s, box=True).outputs["Color"], tuple(bsdf.inputs["Base Color"].default_value), 0.72, bsdf.inputs["Base Color"])
            elif kind == "leather":
                _set_coat(nt, bsdf, 0.28, 0.28); _set_sheen(bsdf, 0.22, 0.38)
                if vec_s is not None and (rp := _resolve_tex(tex_dir, "cognac_leather_rough.jpg")) is not None:
                    nt.links.new(_tex_node(nt, img_cache, rp, vec_s, non_color=True, box=True).outputs["Color"], bsdf.inputs["Roughness"])
            elif kind == "stone" and vec_s is not None:
                rs = "nero_marquina" if any(k in mtag for k in ("nero", "black", "dark")) else ("roman_travertine" if "travertine" in mtag else "warm_calacatta")
                if (rp := _resolve_tex(tex_dir, f"{rs}_rough.jpg")) is not None: nt.links.new(_tex_node(nt, img_cache, rp, vec_s, non_color=True, box=True).outputs["Color"], bsdf.inputs["Roughness"])
            elif kind == "metal":
                if met < 0.5: bsdf.inputs["Metallic"].default_value = 0.88
                if bsdf.inputs["Roughness"].is_linked: _link_map_range(nt, bsdf.inputs["Roughness"].links[0].from_socket, bsdf.inputs["Roughness"], 0.0, 1.0, 0.18, 0.28)
                else: bsdf.inputs["Roughness"].default_value = min(0.28, max(0.18, rgh))
            if kind in {"stone", "wood", "metal"}:
                nor_out = _attach_bevel(nt, nor_out, {"stone": 0.0020, "wood": 0.0018}.get(kind, 0.0015))
                if kind in {"stone", "wood"}: _set_coat(nt, bsdf, 0.92 if (kind == "stone" and "travertine" not in mtag) else 0.32, 0.03 if (kind == "stone" and "travertine" not in mtag) else 0.18, nor_out)
            if kind in {"stone", "wood", "leather", "metal"}: _add_surface_imperfection(nt, bsdf, 0.038)
            if nor_out is not None: nt.links.new(nor_out, bsdf.inputs["Normal"])

def apply_scene_world_uvs(repeat_by_name: dict[str, float]) -> None:
    for obj in bpy.data.objects:
        if obj.type != "MESH" or obj.data is None or not obj.users_collection or (obj.name.startswith(("Asset_", "_Tpl_")) and len(obj.data.uv_layers) > 0): continue
        mesh, mw, rot_m = obj.data, obj.matrix_world, obj.matrix_world.to_3x3()
        uv_layer, w_verts, slots = (mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")), [mw @ v.co for v in mesh.vertices], mesh.materials
        if obj.name.startswith(("ArtCanvas_", "GalleryCanvas_", "FireFlame")) and w_verts:
            xs_a, ys_a, zs_a = [v.x for v in w_verts], [v.y for v in w_verts], [v.z for v in w_verts]
            use_x, span_h = (max(xs_a) - min(xs_a)) >= (max(ys_a) - min(ys_a)), max(1e-4, max(max(xs_a) - min(xs_a), max(ys_a) - min(ys_a)))
            u0, z0_a, span_z = (min(xs_a) if use_x else min(ys_a)), min(zs_a), max(1e-4, max(zs_a) - min(zs_a))
            for poly in mesh.polygons:
                for l_idx in poly.loop_indices:
                    wc = w_verts[mesh.loops[l_idx].vertex_index]
                    uv_layer.data[l_idx].uv = (((wc.x if use_x else wc.y) - u0) / span_h, (wc.z - z0_a) / span_z)
            continue
        for poly in mesh.polygons:
            m_obj = slots[poly.material_index] if (0 <= poly.material_index < len(slots) and slots[poly.material_index] is not None) else None
            rep = repeat_by_name.get(m_obj.name.split(".")[0], 1.2) if m_obj is not None else 1.2
            wn = (rot_m @ poly.normal).normalized()
            mode = 2 if (abs(wn.z) >= abs(wn.x) and abs(wn.z) >= abs(wn.y)) else (1 if abs(wn.y) >= abs(wn.x) else 0)
            for l_idx in poly.loop_indices:
                wc = w_verts[mesh.loops[l_idx].vertex_index]
                uv_layer.data[l_idx].uv = (wc.x / rep, wc.y / rep) if mode == 2 else ((wc.x / rep, wc.z / rep) if mode == 1 else (wc.y / rep, wc.z / rep))

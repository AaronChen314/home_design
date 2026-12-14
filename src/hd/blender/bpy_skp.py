"""Pure Blender (`bpy`/`bmesh`) headless exporter producing 4-level grouped DAE + GLB + hierarchy JSON.

ONLY imports Python stdlib, `bpy_groups`, and Blender built-ins; NEVER imports `hd` or `.venv` packages.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bmesh  # type: ignore[import-not-found]
import bpy  # type: ignore[import-not-found]
from bpy_groups import CAT_CEIL, CAT_DECOR, CAT_FLOOR, CAT_FURN, CAT_MILL, CAT_WALL, build_group_context, classify_scene_object  # type: ignore[import-not-found]

_CAT_ORDER = (CAT_CEIL, CAT_WALL, CAT_FLOOR, CAT_MILL, CAT_FURN, CAT_DECOR)


def _safe_id(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", raw) or "id"


def _mat_info(mat) -> tuple[tuple[float, float, float, float], Path | None]:
    rgba = (0.85, 0.85, 0.85, 1.0)
    tex_file: Path | None = None
    if mat is not None and getattr(mat, "use_nodes", False) and mat.node_tree is not None:
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf is not None:
            bc = bsdf.inputs["Base Color"].default_value if "Base Color" in bsdf.inputs else rgba
            alp = float(bsdf.inputs["Alpha"].default_value) if "Alpha" in bsdf.inputs else 1.0
            rgba = (float(bc[0]), float(bc[1]), float(bc[2]), alp)
        for nd in mat.node_tree.nodes:
            if nd.type == "TEX_IMAGE" and getattr(nd, "image", None) is not None:
                cs = getattr(getattr(nd.image, "colorspace_settings", None), "name", "sRGB")
                if cs in {"Non-Color", "Raw"}:
                    continue
                raw_fp = getattr(nd.image, "filepath_raw", "") or getattr(nd.image, "filepath", "")
                if raw_fp and not raw_fp.endswith(("_nor.jpg", "_rough.jpg")):
                    fp = Path(bpy.path.abspath(raw_fp))
                    if fp.is_file():
                        tex_file = fp
                        break
    return rgba, tex_file


def _resolve_obj_group(obj, ctx: dict[str, object]) -> tuple[list[str], str]:
    raw_gp = obj.get("hd_group_path")
    if isinstance(raw_gp, str) and raw_gp.startswith("["):
        parsed = json.loads(raw_gp)
        if isinstance(parsed, list) and parsed:
            gpath = [str(x) for x in parsed]
            return gpath, str(obj.get("hd_skp_tag") or gpath[0])
    return classify_scene_object(obj.name, ctx)


def _dae_node_label(seg: str, sorted_ids: list[str]) -> str:
    for iid in sorted_ids:
        if seg.startswith(f"Item_{iid}_"):
            return f"Item_{iid}"
    return seg


def _render_tree_xml(tree: dict[str, object], prefix_id: str, indent: str, sorted_ids: list[str]) -> list[str]:
    out: list[str] = []
    leaves: list[tuple[str, str, list[tuple[str, str, bool]]]] = tree.get("__leaves__", [])  # type: ignore[assignment]
    for k, sub in tree.items():
        if k == "__leaves__" or not isinstance(sub, dict):
            continue
        nid = f"{prefix_id}_{_safe_id(k)}"
        dlabel = _dae_node_label(k, sorted_ids)
        inner = _render_tree_xml(sub, nid, indent + "  ", sorted_ids)
        out.append(f'{indent}<node id="{nid}" name="{escape(dlabel)}">\n' + "\n".join(inner) + f"\n{indent}</node>")
    for leaf_key, gid, bindings in leaves:
        bind_str = "".join(
            f'<instance_material symbol="{sym}" target="#{mid}">'
            + ('<bind_vertex_input semantic="UV0" input_semantic="TEXCOORD" input_set="0"/>' if htex else "")
            + "</instance_material>"
            for sym, mid, htex in bindings
        )
        out.append(
            f'{indent}<node id="node_{_safe_id(leaf_key)}" name="{escape(leaf_key)}">'
            f'<instance_geometry url="#{gid}"><bind_material><technique_common>{bind_str}</technique_common></bind_material></instance_geometry>'
            f"</node>"
        )
    return out


def _export_collada_and_manifest(
    mesh_objs: list[object], out_dae: Path, hier_path: Path, ctx: dict[str, object],
) -> int:
    used_mats: dict[str, object] = {}
    for obj in mesh_objs:
        for slot_m in obj.data.materials:  # type: ignore[attr-defined]
            if slot_m is not None:
                used_mats[slot_m.name] = slot_m
    if "_DefaultMat" not in used_mats:
        used_mats["_DefaultMat"] = None

    out_dae.parent.mkdir(parents=True, exist_ok=True)
    tex_out_dir = out_dae.parent / "textures"
    images_xml, effects_xml, mats_xml = [], [], []
    copied_imgs: dict[str, str] = {}
    mat_syms: dict[str, tuple[str, str, bool]] = {}

    for mname, mat in used_mats.items():
        sid = _safe_id(mname)
        fx_id, mat_id, sym = f"fx_{sid}", f"mat_{sid}", f"msym_{sid}"
        (r, g, b, a), tex_fp = _mat_info(mat)
        has_tex = tex_fp is not None
        if tex_fp is not None:
            tex_out_dir.mkdir(parents=True, exist_ok=True)
            if tex_fp.name not in copied_imgs:
                img_id = f"img_{_safe_id(tex_fp.stem)}"
                shutil.copy2(tex_fp, tex_out_dir / tex_fp.name)
                copied_imgs[tex_fp.name] = img_id
                images_xml.append(f'    <image id="{img_id}" name="{escape(tex_fp.stem)}"><init_from>textures/{escape(tex_fp.name)}</init_from></image>')
            img_id = copied_imgs[tex_fp.name]
            newparams = (
                f'<newparam sid="{sid}_surf"><surface type="2D"><init_from>{img_id}</init_from></surface></newparam>'
                f'<newparam sid="{sid}_samp"><sampler2D><source>{sid}_surf</source></sampler2D></newparam>'
            )
            diff_xml = f'<diffuse><texture texture="{sid}_samp" texcoord="UV0"/></diffuse>'
        else:
            newparams, diff_xml = "", f"<diffuse><color>{r:.3f} {g:.3f} {b:.3f} 1</color></diffuse>"
        mat_syms[mname] = (mat_id, sym, has_tex)
        trans_xml = f'<transparent opaque="A_ONE"><color>1 1 1 1</color></transparent><transparency><float>{a:.3f}</float></transparency>' if a < 0.98 else ""
        effects_xml.append(f'    <effect id="{fx_id}"><profile_COMMON>{newparams}<technique sid="common"><lambert>{diff_xml}{trans_xml}</lambert></technique></profile_COMMON></effect>')
        mats_xml.append(f'    <material id="{mat_id}" name="{escape(mname)}"><instance_effect url="#{fx_id}"/></material>')

    geoms_xml: list[str] = []
    root_tree: dict[str, dict[str, object]] = {cat: {} for cat in _CAT_ORDER}
    manifest_leaves: dict[str, dict[str, object]] = {}
    sorted_ids: list[str] = ctx["sorted_iids"]  # type: ignore[assignment]
    node_count = 0

    for obj in mesh_objs:
        bm = bmesh.new()
        bm.from_mesh(obj.data)  # type: ignore[attr-defined]
        bmesh.ops.transform(bm, matrix=obj.matrix_world, verts=bm.verts[:])  # type: ignore[attr-defined]
        bmesh.ops.dissolve_limit(bm, angle_limit=0.015, use_dissolve_boundaries=False, verts=bm.verts[:], edges=bm.edges[:], delimit={"MATERIAL"})
        concave = [f for f in bm.faces if len(f.verts) >= 4]
        if concave:
            bmesh.ops.connect_verts_concave(bm, faces=concave)
        faces = [f for f in bm.faces if len(f.verts) >= 3 and f.calc_area() > 1e-8]
        if not faces:
            bm.free()
            continue

        bm.verts.index_update()
        verts = list(bm.verts)
        pos_str = " ".join(f"{v.co.x * 1000.0:.2f} {v.co.y * 1000.0:.2f} {v.co.z * 1000.0:.2f}" for v in verts)
        uv_lay = bm.loops.layers.uv.active
        uv_vals: list[str] = []
        by_mat: dict[int, list] = {}
        for f in faces:
            by_mat.setdefault(int(f.material_index), []).append(f)

        node_count += 1
        leaf_key = f"HDLEAF_{node_count:04d}__{_safe_id(obj.name)}"  # type: ignore[attr-defined]
        gid = f"geo_{leaf_key}"
        polys_xml: list[str] = []
        bindings: list[tuple[str, str, bool]] = []
        obj_mats = obj.data.materials  # type: ignore[attr-defined]
        for midx, mfaces in sorted(by_mat.items()):
            mobj = obj_mats[midx] if (0 <= midx < len(obj_mats) and obj_mats[midx] is not None) else None
            mat_id, sym, has_tex = mat_syms[mobj.name if mobj is not None else "_DefaultMat"]
            if (sym, mat_id, has_tex) not in bindings:
                bindings.append((sym, mat_id, has_tex))
            vcounts = " ".join(str(len(f.verts)) for f in mfaces)
            if uv_lay is not None:
                p_tokens: list[str] = []
                for f in mfaces:
                    for lp in f.loops:
                        u_idx = len(uv_vals)
                        uv = lp[uv_lay].uv
                        uv_vals.append(f"{uv.x:.4f} {uv.y:.4f}")
                        p_tokens.append(f"{lp.vert.index} {u_idx}")
                p_idx = " ".join(p_tokens)
                uv_inp = f'<input semantic="TEXCOORD" source="#{gid}-uv" offset="1" set="0"/>'
            else:
                p_idx = " ".join(str(v.index) for f in mfaces for v in f.verts)
                uv_inp = ""
            polys_xml.append(
                f'        <polylist material="{sym}" count="{len(mfaces)}">'
                f'<input semantic="VERTEX" source="#{gid}-vtx" offset="0"/>{uv_inp}'
                f"<vcount>{vcounts}</vcount><p>{p_idx}</p></polylist>"
            )

        uv_src_xml = (
            f'      <source id="{gid}-uv"><float_array id="{gid}-uv-arr" count="{len(uv_vals) * 2}">{" ".join(uv_vals)}</float_array>'
            f'<technique_common><accessor source="#{gid}-uv-arr" count="{len(uv_vals)}" stride="2">'
            f'<param name="S" type="float"/><param name="T" type="float"/></accessor></technique_common></source>\n'
            if uv_lay is not None else ""
        )
        geoms_xml.append(
            f'    <geometry id="{gid}" name="{escape(leaf_key)}"><mesh>\n'
            f'      <source id="{gid}-pos"><float_array id="{gid}-pos-arr" count="{len(verts) * 3}">{pos_str}</float_array>'
            f'<technique_common><accessor source="#{gid}-pos-arr" count="{len(verts)}" stride="3">'
            f'<param name="X" type="float"/><param name="Y" type="float"/><param name="Z" type="float"/></accessor></technique_common></source>\n'
            + uv_src_xml + f'      <vertices id="{gid}-vtx"><input semantic="POSITION" source="#{gid}-pos"/></vertices>\n'
            + "\n".join(polys_xml) + "\n    </mesh></geometry>"
        )
        bm.free()
        gpath, skp_tag = _resolve_obj_group(obj, ctx)
        cursor = root_tree.setdefault(gpath[0], {})
        for seg in gpath[1:]:
            cursor = cursor.setdefault(seg, {})  # type: ignore[assignment]
        cursor.setdefault("__leaves__", []).append((leaf_key, gid, bindings))  # type: ignore[attr-defined]
        manifest_leaves[f"HDLEAF_{node_count:04d}"] = {"leaf_key": leaf_key, "display_name": str(obj.name), "group_path": gpath, "skp_tag": skp_tag}  # type: ignore[attr-defined]

    nodes_xml: list[str] = []
    for cat in _CAT_ORDER:
        if root_tree.get(cat) and (inner := _render_tree_xml(root_tree[cat], f"cat_{_safe_id(cat[:2])}", "        ", sorted_ids)):
            nodes_xml.append(f'      <node id="cat_{_safe_id(cat)}" name="{escape(cat)}">\n' + "\n".join(inner) + "\n      </node>")

    img_lib = ["  <library_images>", *images_xml, "  </library_images>"] if images_xml else []
    dae_lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1">',
        '  <asset><unit name="millimeter" meter="0.001"/><up_axis>Z_UP</up_axis></asset>', *img_lib,
        "  <library_effects>", *effects_xml, "  </library_effects>",
        "  <library_materials>", *mats_xml, "  </library_materials>",
        "  <library_geometries>", *geoms_xml, "  </library_geometries>",
        '  <library_visual_scenes><visual_scene id="Scene" name="Scene">', *nodes_xml, "  </visual_scene></library_visual_scenes>",
        '  <scene><instance_visual_scene url="#Scene"/></scene>', "</COLLADA>",
    ]
    out_dae.write_text("\n".join(dae_lines), encoding="utf-8")
    hier_path.write_text(json.dumps({"schema": "hd_skp_hierarchy_v1", "leaf_count": node_count, "leaves": manifest_leaves}, ensure_ascii=False, indent=2), encoding="utf-8")
    return node_count


def _attach_glb_hierarchy(glb_objs: list[object], ctx: dict[str, object]) -> None:
    """Parent selected GLB meshes under full 4-level Empty hierarchy."""
    col = bpy.context.scene.collection
    empties: dict[tuple[str, ...], object] = {}

    def _ensure_empty(path_t: tuple[str, ...]):
        if path_t in empties:
            return empties[path_t]
        parent = None if len(path_t) == 1 else _ensure_empty(path_t[:-1])
        e = bpy.data.objects.new(path_t[-1], None)
        col.objects.link(e)
        if parent is not None:
            e.parent = parent
        e.select_set(True)
        empties[path_t] = e
        return e

    for obj in glb_objs:
        gpath, _ = _resolve_obj_group(obj, ctx)
        pe = _ensure_empty(tuple(gpath))
        mw = obj.matrix_world.copy()  # type: ignore[attr-defined]
        obj.parent, obj.matrix_world = pe, mw  # type: ignore[attr-defined]


def run_skp_export(
    out_dae: Path, out_glb: Path, item_ids: list[str], mw_ids: set[str] | None = None, dc_ids: set[str] | None = None, hier_out: Path | None = None,
) -> None:
    """Export 4-level grouped open-top .glb, full .dae, and sidecar `skp_hierarchy.json`."""
    res_cand = Path(bpy.data.filepath).with_suffix(".resolved.json") if bpy.data.filepath else None
    data = json.loads(res_cand.read_text(encoding="utf-8")) if (res_cand and res_cand.is_file()) else None
    ctx = build_group_context(data, item_ids, mw_ids, dc_ids)

    dae_objs, glb_objs = [], []
    bpy.ops.object.select_all(action="DESELECT")
    for obj in bpy.data.objects:
        if obj.type != "MESH" or not obj.users_collection or obj.name.startswith("_Tpl_"):
            continue
        dae_objs.append(obj)
        if obj.name.startswith("Ceiling_") and not obj.name.startswith("Ceiling_Ch"):
            obj.hide_viewport, obj.hide_render = True, True
            obj.select_set(False)
        else:
            obj.select_set(True)
            glb_objs.append(obj)

    out_glb.parent.mkdir(parents=True, exist_ok=True)
    if dae_objs and glb_objs:
        _attach_glb_hierarchy(glb_objs, ctx)
        bpy.ops.export_scene.gltf(filepath=str(out_glb.resolve()), export_format="GLB", use_selection=True)
    target_hier = hier_out or out_dae.with_name(out_dae.stem.replace("_model", "") + "_hierarchy.json")
    _export_collada_and_manifest(dae_objs, out_dae, target_hier, ctx)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if len(args) < 2:
        raise SystemExit("Usage: blender -b <scene.blend> -P bpy_skp.py -- <out.dae> <out.glb> [item_ids] [mw_ids] [dc_ids] [hier.json]")
    _csv = lambda idx: [s for s in (args[idx].split(",") if len(args) > idx and args[idx] else []) if s]
    h_arg = Path(args[5]) if len(args) > 5 and args[5] else None
    run_skp_export(Path(args[0]), Path(args[1]), _csv(2), set(_csv(3)), set(_csv(4)), h_arg)

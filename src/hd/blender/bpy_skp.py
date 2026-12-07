"""Pure Blender (`bpy`/`bmesh`) headless exporter producing textured COLLADA (.dae) + GLB (.glb).

ONLY imports Python stdlib and Blender built-ins; NEVER imports `hd` or third-party `.venv` packages.
"""

from __future__ import annotations

import re
import shutil
import sys
from html import escape
from pathlib import Path

import bmesh  # type: ignore[import-not-found]
import bpy  # type: ignore[import-not-found]

_STRUCT_NAMES = {"WallShell", "WindowGlass"}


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


def _match_group(obj_name: str, item_ids: list[str]) -> tuple[str, str]:
    if obj_name.startswith("Ceiling_"):
        return ("Ceilings", "Ceilings")
    if obj_name.startswith("Floor_"):
        return ("Floors", "Floors")
    if obj_name in _STRUCT_NAMES or obj_name.startswith("Obs_"):
        return ("Structure", "Structure")
    for iid in item_ids:
        if obj_name.endswith(f"_{iid}"):
            return (f"Item_{iid}", iid)
    if "_" in obj_name:
        tail = obj_name.split("_")[-1]
        if tail:
            return (f"Item_{tail}", tail)
    return ("Structure", "Structure")


def _export_collada(mesh_objs: list[object], out_dae: Path, item_ids: list[str]) -> int:
    used_mats: dict[str, object] = {}
    for obj in mesh_objs:
        for slot_m in obj.data.materials:  # type: ignore[attr-defined]
            if slot_m is not None:
                used_mats[slot_m.name] = slot_m
    if "_DefaultMat" not in used_mats:
        used_mats["_DefaultMat"] = None

    out_dae.parent.mkdir(parents=True, exist_ok=True)
    tex_out_dir = out_dae.parent / "textures"
    images_xml: list[str] = []
    copied_imgs: dict[str, str] = {}
    effects_xml: list[str] = []
    mats_xml: list[str] = []
    mat_syms: dict[str, tuple[str, str, bool]] = {}

    for mname, mat in used_mats.items():
        sid = _safe_id(mname)
        fx_id, mat_id, sym = f"fx_{sid}", f"mat_{sid}", f"msym_{sid}"
        (r, g, b, a), tex_fp = _mat_info(mat)
        has_tex = False
        if tex_fp is not None:
            has_tex = True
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
            newparams = ""
            diff_xml = f"<diffuse><color>{r:.3f} {g:.3f} {b:.3f} 1</color></diffuse>"

        mat_syms[mname] = (mat_id, sym, has_tex)
        trans_xml = f'<transparent opaque="A_ONE"><color>1 1 1 1</color></transparent><transparency><float>{a:.3f}</float></transparency>' if a < 0.98 else ""
        effects_xml.append(f'    <effect id="{fx_id}"><profile_COMMON>{newparams}<technique sid="common"><lambert>{diff_xml}{trans_xml}</lambert></technique></profile_COMMON></effect>')
        mats_xml.append(f'    <material id="{mat_id}" name="{escape(mname)}"><instance_effect url="#{fx_id}"/></material>')

    geoms_xml: list[str] = []
    grouped: dict[str, list[tuple[str, str, list[tuple[str, str, bool]]]]] = {}
    sorted_ids = sorted(item_ids, key=len, reverse=True)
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

        gid = f"geo_{_safe_id(obj.name)}"  # type: ignore[attr-defined]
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
            if uv_lay is not None
            else ""
        )
        geoms_xml.append(
            f'    <geometry id="{gid}" name="{escape(obj.name)}"><mesh>\n'  # type: ignore[attr-defined]
            f'      <source id="{gid}-pos"><float_array id="{gid}-pos-arr" count="{len(verts) * 3}">{pos_str}</float_array>'
            f'<technique_common><accessor source="#{gid}-pos-arr" count="{len(verts)}" stride="3">'
            f'<param name="X" type="float"/><param name="Y" type="float"/><param name="Z" type="float"/></accessor></technique_common></source>\n'
            + uv_src_xml
            + f'      <vertices id="{gid}-vtx"><input semantic="POSITION" source="#{gid}-pos"/></vertices>\n'
            + "\n".join(polys_xml)
            + "\n    </mesh></geometry>"
        )
        bm.free()
        grp_name, _ = _match_group(obj.name, sorted_ids)  # type: ignore[attr-defined]
        grouped.setdefault(grp_name, []).append((obj.name, gid, bindings))  # type: ignore[attr-defined]
        node_count += 1

    nodes_xml: list[str] = []
    for grp_name, entries in grouped.items():
        children: list[str] = []
        for oname, gid, bindings in entries:
            bind_str = "".join(
                f'<instance_material symbol="{sym}" target="#{mid}">'
                + ('<bind_vertex_input semantic="UV0" input_semantic="TEXCOORD" input_set="0"/>' if htex else "")
                + "</instance_material>"
                for sym, mid, htex in bindings
            )
            children.append(
                f'        <node id="node_{_safe_id(oname)}" name="{escape(oname)}">'
                f'<instance_geometry url="#{gid}"><bind_material><technique_common>{bind_str}</technique_common></bind_material></instance_geometry>'
                f"</node>"
            )
        nodes_xml.append(f'      <node id="grp_{_safe_id(grp_name)}" name="{escape(grp_name)}">\n' + "\n".join(children) + "\n      </node>")

    img_lib = ["  <library_images>", *images_xml, "  </library_images>"] if images_xml else []
    dae_text = "\n".join([
        '<?xml version="1.0" encoding="utf-8"?>',
        '<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1">',
        '  <asset><unit name="millimeter" meter="0.001"/><up_axis>Z_UP</up_axis></asset>',
        *img_lib,
        "  <library_effects>", *effects_xml, "  </library_effects>",
        "  <library_materials>", *mats_xml, "  </library_materials>",
        "  <library_geometries>", *geoms_xml, "  </library_geometries>",
        '  <library_visual_scenes><visual_scene id="Scene" name="Scene">', *nodes_xml, "  </visual_scene></library_visual_scenes>",
        '  <scene><instance_visual_scene url="#Scene"/></scene>',
        "</COLLADA>",
    ])
    out_dae.write_text(dae_text, encoding="utf-8")
    return node_count


def run_skp_export(out_dae: Path, out_glb: Path, item_ids: list[str]) -> None:
    """Export open-top textured .glb (Finder QuickLook) and full layered textured .dae (for SU)."""
    dae_objs: list[object] = []
    bpy.ops.object.select_all(action="DESELECT")
    for obj in bpy.data.objects:
        if obj.type != "MESH" or not obj.users_collection or obj.name.startswith("_Tpl_"):
            continue
        dae_objs.append(obj)
        if obj.name.startswith("Ceiling_"):
            obj.hide_viewport, obj.hide_render = True, True
            obj.select_set(False)
        else:
            obj.select_set(True)

    out_glb.parent.mkdir(parents=True, exist_ok=True)
    if dae_objs:
        bpy.ops.export_scene.gltf(filepath=str(out_glb.resolve()), export_format="GLB", use_selection=True)
    _export_collada(dae_objs, out_dae, item_ids)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if len(args) < 2:
        raise SystemExit("Usage: blender -b <scene.blend> -P bpy_skp.py -- <out.dae> <out.glb> [item_ids_csv]")
    ids = [s for s in (args[2].split(",") if len(args) >= 3 and args[2] else []) if s]
    run_skp_export(Path(args[0]), Path(args[1]), ids)

"""Unit tests for 3D asset ingest auto-hygiene, 2x2 quad orientation sheet, and verified asset registry."""

from __future__ import annotations

import ast
import json
import struct
import subprocess
import time
from pathlib import Path

import pytest

import hd.assets.normalizer as norm_mod
from hd.assets.normalizer import find_blender_binary, parse_size_mm, prep_asset
from hd.assets.registry import (
    default_library_dir,
    register_verified_asset,
    search_verified_library,
    use_verified_asset,
)


def _png_dimensions(png_path: Path) -> tuple[int, int]:
    data = png_path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"Not a valid PNG file: {png_path}"
    assert data[12:16] == b"IHDR"
    width, height = struct.unpack(">II", data[16:24])
    return int(width), int(height)


def _glb_json_chunk(glb_path: Path) -> dict[str, object]:
    data = glb_path.read_bytes()
    magic, _version, _total_len = struct.unpack("<4sII", data[:12])
    assert magic == b"glTF"
    chunk_len, chunk_type = struct.unpack("<I4s", data[12:20])
    assert chunk_type == b"JSON"
    return json.loads(data[20 : 20 + chunk_len].decode("utf-8"))


def _build_dirty_synthetic_blend(blend_path: Path, blender_bin: str) -> None:
    """Create a synthetic .blend with missing-texture black material, broken alpha, hair modifiers & stray curves."""
    builder_code = f"""
import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)

# Main body mesh with 4 material slots assigned across faces
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, 0.5))
body = bpy.context.active_object
body.name = "Furniture_Chair_Body"
body.scale = (0.8, 0.5, 1.0)

# 1) Missing external image texture + broken non-glass Alpha link/value
m_miss = bpy.data.materials.new("Book_Cover_Missing")
m_miss.use_nodes = True
nt = m_miss.node_tree
bsdf_m = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
tex_nd = nt.nodes.new("ShaderNodeTexImage")
dead_img = bpy.data.images.new("MissingCoverImg", 4, 4)
dead_img.source = "FILE"
dead_img.filepath = "/tmp/nonexistent_unpacked_book_texture_99999.png"
dead_img.reload()
tex_nd.image = dead_img
nt.links.new(tex_nd.outputs["Color"], bsdf_m.inputs["Base Color"])
nt.links.new(tex_nd.outputs["Alpha"], bsdf_m.inputs["Alpha"])
bsdf_m.inputs["Alpha"].default_value = 0.2
if hasattr(m_miss, "blend_method"):
    m_miss.blend_method = "BLEND"

# 2) Unlinked pure-black (0,0,0) material without dark keywords -> should heal
m_blk = bpy.data.materials.new("Boucle_Cushion_Fabric")
m_blk.use_nodes = True
bsdf_b = next(n for n in m_blk.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
bsdf_b.inputs["Base Color"].default_value = (0.0, 0.0, 0.0, 1.0)

# 3) Intentional dark metal keyword material -> must NOT be overwritten
m_iron = bpy.data.materials.new("Black_Iron_Leg")
m_iron.use_nodes = True
bsdf_i = next(n for n in m_iron.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
bsdf_i.inputs["Base Color"].default_value = (0.01, 0.01, 0.01, 1.0)

# 4) Intentional transparent glass material -> Alpha must be preserved
m_glass = bpy.data.materials.new("Clear_Glass_Top")
m_glass.use_nodes = True
bsdf_g = next(n for n in m_glass.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
bsdf_g.inputs["Base Color"].default_value = (0.9, 0.95, 0.98, 1.0)
bsdf_g.inputs["Alpha"].default_value = 0.25

for mat in (m_miss, m_blk, m_iron, m_glass):
    body.data.materials.append(mat)
for idx, poly in enumerate(body.data.polygons):
    poly.material_index = idx % 4

# Add Hair PARTICLE_SYSTEM modifier and NODES fur modifier
ps_mod = body.modifiers.new("FurParticles", "PARTICLE_SYSTEM")
body.particle_systems[0].settings.type = "HAIR"
body.modifiers.new("RugFurNodes", "NODES")

# Add stray CURVE object
curve_data = bpy.data.curves.new("StrayHairCurve", type="CURVE")
curve_obj = bpy.data.objects.new("StrayHairCurveObj", curve_data)
bpy.context.collection.objects.link(curve_obj)

# Add detached hair-card ribbon mesh
bpy.ops.mesh.primitive_plane_add(size=0.02, location=(0.0, 0.0, 1.02))
ribbon = bpy.context.active_object
ribbon.name = "HairCard_Ribbon_01"

bpy.ops.wm.save_as_mainfile(filepath={str(blend_path.resolve())!r})
"""
    proc = subprocess.run(
        [blender_bin, "-b", "--factory-startup", "--python-expr", builder_code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.returncode == 0, f"Failed creating synthetic .blend:\n{proc.stdout}\n{proc.stderr}"


def test_parse_size_mm_and_script_generation_without_blender(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert parse_size_mm("1200, 600, 750") == (1200.0, 600.0, 750.0)
    with pytest.raises(ValueError, match="W,D,H"):
        parse_size_mm("1200,600")
    with pytest.raises(ValueError, match="> 0mm"):
        parse_size_mm("1200,0,750")
    with pytest.raises(FileNotFoundError):
        prep_asset(tmp_path / "missing.glb", "missing", (500.0, 500.0, 500.0), tmp_path)

    dummy_src = tmp_path / "raw_chair.glb"
    dummy_src.write_bytes(b"glTF_DUMMY")
    monkeypatch.setattr(norm_mod, "find_blender_binary", lambda: None)

    res = prep_asset(
        dummy_src,
        "chair_script_only",
        (560.0, 580.0, 810.0),
        tmp_path / "assets",
        align_front_deg=90.0,
        preserve_xy_aspect=True,
    )
    assert res["ok"] is True
    assert res["blender_executed"] is False
    assert res["hygiene_report"] is None
    assert str(res["quad_preview_png"]).endswith("chair_script_only_quad_preview.png")

    script_file = Path(str(res["script_path"]))
    assert script_file.is_file()
    ast.parse(script_file.read_text(encoding="utf-8"), filename=str(script_file))


def test_real_blender_hygiene_quad_sheet_and_registry_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blender_bin = find_blender_binary()
    if blender_bin is None:
        pytest.skip("Blender binary not installed on host")

    dirty_blend = tmp_path / "dirty_unpacked_chair.blend"
    _build_dirty_synthetic_blend(dirty_blend, blender_bin)

    assets_dir = tmp_path / "proj_a" / "assets"
    res = prep_asset(
        dirty_blend,
        "verified_chair_01",
        (620.0, 660.0, 840.0),
        assets_dir,
        align_front_deg=90.0,
    )
    assert res["ok"] is True
    assert res["blender_executed"] is True

    norm_glb = Path(str(res["normalized_glb"]))
    prev_png = Path(str(res["preview_png"]))
    quad_png = Path(str(res["quad_preview_png"]))
    assert norm_glb.is_file() and norm_glb.stat().st_size > 128
    assert prev_png.is_file() and _png_dimensions(prev_png) == (512, 512)
    assert quad_png.is_file() and _png_dimensions(quad_png) == (400, 400)
    assert not list(quad_png.parent.glob("_quad_tmp_*.png"))

    hygiene = res["hygiene_report"]
    assert isinstance(hygiene, dict)
    healed = hygiene["healed_black_materials"]
    fixed_alpha = hygiene["fixed_alpha_materials"]
    assert isinstance(healed, list) and "Book_Cover_Missing" in healed
    assert "Boucle_Cushion_Fabric" in healed
    assert "Black_Iron_Leg" not in healed
    assert isinstance(fixed_alpha, list) and "Book_Cover_Missing" in fixed_alpha
    assert "Clear_Glass_Top" not in fixed_alpha
    assert int(hygiene["stripped_particle_modifiers"]) >= 2  # type: ignore[arg-type]
    assert int(hygiene["stripped_stray_curves"]) >= 1  # type: ignore[arg-type]
    assert int(hygiene["stripped_hair_ribbons"]) >= 1  # type: ignore[arg-type]

    # Inspect exported GLB JSON chunk to prove healed Base Color & preserved intentional dark/glass
    gltf_json = _glb_json_chunk(norm_glb)
    mats_by_name = {str(m["name"]): m for m in gltf_json.get("materials", [])}  # type: ignore[union-attr]
    healed_bcf = mats_by_name["Book_Cover_Missing"]["pbrMetallicRoughness"]["baseColorFactor"]
    assert healed_bcf[0] > 0.75 and healed_bcf[1] > 0.75 and healed_bcf[2] > 0.70
    assert mats_by_name["Book_Cover_Missing"].get("alphaMode", "OPAQUE") == "OPAQUE"
    iron_bcf = mats_by_name["Black_Iron_Leg"]["pbrMetallicRoughness"]["baseColorFactor"]
    assert sum(iron_bcf[:3]) < 0.08

    # Verify normalized GLB dimensions match (0.62m, 0.66m, 0.84m)
    pos_acc_idx = gltf_json["meshes"][0]["primitives"][0]["attributes"]["POSITION"]  # type: ignore[index]
    pos_acc = gltf_json["accessors"][pos_acc_idx]  # type: ignore[index]
    span_m = [float(pos_acc["max"][i]) - float(pos_acc["min"][i]) for i in range(3)]
    assert sorted(round(v, 3) for v in span_m) == sorted([0.62, 0.66, 0.84])

    # Verify 400x400 2x2 quad sheet quadrants (+Y Red in top-left, +X Green in bottom-left, 2px divider)
    probe_code = f"""
import json, bpy
im = bpy.data.images.load({str(quad_png.resolve())!r})
px = list(im.pixels[:])
def _has_color(x0, x1, y0, y1, kind):
    cnt = 0
    for y in range(y0, y1, 2):
        for x in range(x0, x1, 2):
            i = (y * 400 + x) * 4
            r, g, b = px[i], px[i+1], px[i+2]
            if kind == "red" and r > 0.45 and r > g * 1.6 and r > b * 1.6:
                cnt += 1
            elif kind == "green" and g > 0.40 and g > r * 1.6 and g > b * 1.4:
                cnt += 1
    return cnt
c_idx = (199 * 400 + 199) * 4
print("QUAD_PROBE=" + json.dumps({{
    "size": list(im.size),
    "div_rgb": [round(px[c_idx], 2), round(px[c_idx+1], 2), round(px[c_idx+2], 2)],
    "tl_red": _has_color(0, 198, 201, 399, "red"),
    "tr_red": _has_color(201, 399, 201, 399, "red"),
    "bl_green": _has_color(0, 198, 0, 198, "green"),
    "br_green": _has_color(201, 399, 0, 198, "green"),
}}))
"""
    probe_proc = subprocess.run(
        [blender_bin, "-b", "--factory-startup", "--python-expr", probe_code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert probe_proc.returncode == 0
    probe_line = next(ln for ln in probe_proc.stdout.splitlines() if ln.startswith("QUAD_PROBE="))
    qinfo = json.loads(probe_line.split("=", 1)[1])
    assert qinfo["size"] == [400, 400]
    assert abs(qinfo["div_rgb"][0] - 0.18) < 0.04 and abs(qinfo["div_rgb"][1] - 0.20) < 0.04
    assert qinfo["tl_red"] >= 5 and qinfo["tr_red"] == 0
    assert qinfo["bl_green"] >= 5 and qinfo["br_green"] == 0

    # --- Test Cross-Project Verified Asset Whitelist Registry ---
    lib_dir = default_library_dir(tmp_path)
    assert lib_dir == (tmp_path / "assets_library").resolve()
    assert search_verified_library("chair", library_dir=lib_dir) == []

    reg = register_verified_asset(
        assets_dir / "verified_chair_01",
        category="chair",
        tags=["boucle", "walnut", "accent"],
        library_dir=lib_dir,
        notes="Verified +Y front and warm neutral healed fabric",
    )
    assert reg["ok"] is True
    assert (lib_dir / "index.json").is_file()
    assert (lib_dir / "verified_chair_01" / "verified_chair_01_norm.glb").is_file()
    assert (lib_dir / "verified_chair_01" / "verified_chair_01_quad_preview.png").is_file()
    persisted_idx = json.loads((lib_dir / "index.json").read_text(encoding="utf-8"))
    assert persisted_idx["assets"]["verified_chair_01"]["normalized_glb"] == "verified_chair_01/verified_chair_01_norm.glb"
    persisted_meta = json.loads((lib_dir / "verified_chair_01" / "meta.json").read_text(encoding="utf-8"))
    assert persisted_meta["normalized_glb"] == "verified_chair_01/verified_chair_01_norm.glb"
    for local_key in ("source_path", "script_path", "prep_script", "meta_json"):
        assert local_key not in persisted_meta

    # Search by tokens across category + tags + notes
    hits = search_verified_library("walnut chair", library_dir=lib_dir)
    assert len(hits) == 1 and hits[0]["asset_id"] == "verified_chair_01"
    assert search_verified_library("healed fabric", category="chair", library_dir=lib_dir)[0]["asset_id"] == "verified_chair_01"
    assert search_verified_library("walnut", category="sofa", library_dir=lib_dir) == []

    # Fast-copy path (size_mm=None and size_mm within 1mm) must NOT invoke Blender subprocess
    proj_b_assets = tmp_path / "proj_b" / "assets"
    real_run = subprocess.run

    def _forbid_blender(*args: object, **kwargs: object) -> object:
        raise AssertionError("Blender subprocess must not run on verified fast-copy path!")

    monkeypatch.setattr(subprocess, "run", _forbid_blender)
    t0 = time.perf_counter()
    used_fast = use_verified_asset(
        "verified_chair_01",
        proj_b_assets,
        size_mm=(620.5, 659.4, 840.0),
        library_dir=lib_dir,
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert used_fast["ok"] is True
    assert used_fast["fast_copied"] is True and used_fast["rescaled"] is False
    assert elapsed_ms < 100.0
    assert Path(str(used_fast["normalized_glb"])).is_file()
    assert Path(str(used_fast["quad_preview_png"])).is_file()
    used_default = use_verified_asset("verified_chair_01", tmp_path / "proj_d" / "assets", library_dir=lib_dir)
    assert used_default["fast_copied"] is True and used_default["target_size_mm"] == [620.0, 660.0, 840.0]
    monkeypatch.setattr(subprocess, "run", real_run)

    # Rescale path (size_mm differs by > 1mm) runs prep_asset on verified _norm.glb with align_front_deg=0.0
    proj_c_assets = tmp_path / "proj_c" / "assets"
    used_rescaled = use_verified_asset(
        "verified_chair_01",
        proj_c_assets,
        size_mm=(750.0, 800.0, 920.0),
        library_dir=lib_dir,
    )
    assert used_rescaled["ok"] is True
    assert used_rescaled["fast_copied"] is False and used_rescaled["rescaled"] is True
    rescaled_gltf = _glb_json_chunk(Path(str(used_rescaled["normalized_glb"])))
    r_idx = rescaled_gltf["meshes"][0]["primitives"][0]["attributes"]["POSITION"]  # type: ignore[index]
    r_acc = rescaled_gltf["accessors"][r_idx]  # type: ignore[index]
    r_span_m = [float(r_acc["max"][i]) - float(r_acc["min"][i]) for i in range(3)]
    assert sorted(round(v, 3) for v in r_span_m) == sorted([0.75, 0.80, 0.92])

    # Missing asset / missing library error paths
    with pytest.raises(KeyError, match="nonexistent_sofa"):
        use_verified_asset("nonexistent_sofa", proj_b_assets, library_dir=lib_dir)
    with pytest.raises(FileNotFoundError):
        use_verified_asset("verified_chair_01", proj_b_assets, library_dir=tmp_path / "empty_lib")
    with pytest.raises(FileNotFoundError):
        register_verified_asset(tmp_path / "no_such_asset_dir", category="sofa", library_dir=lib_dir)
    incomplete_dir = tmp_path / "incomplete_asset"
    incomplete_dir.mkdir()
    (incomplete_dir / "meta.json").write_text(json.dumps({"asset_id": "inc", "target_size_mm": [500, 500, 500]}), encoding="utf-8")
    with pytest.raises(FileNotFoundError, match="inc_norm.glb"):
        register_verified_asset(incomplete_dir, category="sofa", library_dir=lib_dir)


def test_repo_verified_assets_library_portable_and_complete(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    lib_dir = default_library_dir(repo_root)
    index_path = lib_dir / "index.json"
    assert index_path.is_file()

    index_txt = index_path.read_text(encoding="utf-8")
    assert "/Users/" not in index_txt
    raw_idx = json.loads(index_txt)
    assets_map = raw_idx["assets"]
    assert len(assets_map) >= 41

    blend_count = 0
    for aid, entry in assets_map.items():
        rel_glb = entry["normalized_glb"]
        assert isinstance(rel_glb, str) and not Path(rel_glb).is_absolute()
        assert (lib_dir / rel_glb).is_file()
        rel_blend = entry.get("normalized_blend")
        if rel_blend is not None:
            assert isinstance(rel_blend, str) and not Path(rel_blend).is_absolute()
            assert (lib_dir / rel_blend).is_file()
            blend_count += 1
        for opt_key in ("preview_png", "quad_preview_png"):
            opt_val = entry.get(opt_key)
            if opt_val is not None:
                assert isinstance(opt_val, str) and not Path(opt_val).is_absolute()
                assert (lib_dir / opt_val).is_file()

        meta_path = lib_dir / aid / "meta.json"
        assert meta_path.is_file()
        meta_txt = meta_path.read_text(encoding="utf-8")
        assert "/Users/" not in meta_txt
        meta_doc = json.loads(meta_txt)
        for local_key in ("source_path", "script_path", "prep_script", "meta_json"):
            assert local_key not in meta_doc
        if meta_doc.get("normalized_blend") is not None:
            assert not Path(str(meta_doc["normalized_blend"])).is_absolute()
            assert (lib_dir / str(meta_doc["normalized_blend"])).is_file()

    assert blend_count >= 7

    hits = search_verified_library("", library_dir=lib_dir)
    assert len(hits) == len(assets_map)
    for hit in hits:
        assert Path(str(hit["normalized_glb"])).is_file()
        if hit.get("normalized_blend") is not None:
            assert Path(str(hit["normalized_blend"])).is_file()
        if hit.get("preview_png") is not None:
            assert Path(str(hit["preview_png"])).is_file()

    # Legacy absolute index entries from another host still resolve cleanly against lib_dir
    legacy_lib = tmp_path / "legacy_lib"
    vase_dst = legacy_lib / "om_vase_a"
    vase_dst.mkdir(parents=True)
    (vase_dst / "om_vase_a_norm.glb").write_bytes((lib_dir / "om_vase_a" / "om_vase_a_norm.glb").read_bytes())
    (vase_dst / "om_vase_a_preview.png").write_bytes((lib_dir / "om_vase_a" / "om_vase_a_preview.png").read_bytes())
    (legacy_lib / "index.json").write_text(
        json.dumps({
            "schema_version": "1.0",
            "assets": {
                "om_vase_a": {
                    "asset_id": "om_vase_a",
                    "category": "decor",
                    "tags": ["verified"],
                    "target_size_mm": [145.0, 145.0, 250.0],
                    "normalized_glb": "/other_host/assets_library/om_vase_a/om_vase_a_norm.glb",
                    "preview_png": "/other_host/assets_library/om_vase_a/om_vase_a_preview.png",
                    "quad_preview_png": None,
                }
            },
        }),
        encoding="utf-8",
    )
    legacy_used = use_verified_asset("om_vase_a", tmp_path / "out_assets", library_dir=legacy_lib)
    assert legacy_used["ok"] is True and legacy_used["fast_copied"] is True
    assert Path(str(legacy_used["normalized_glb"])).is_file()

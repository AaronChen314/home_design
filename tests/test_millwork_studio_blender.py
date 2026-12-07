"""Unit and headless Blender tests for standalone cabinet studio (`studio_runner` + `bpy_cabinet_studio`)."""

from __future__ import annotations

import ast
import json
import os
import sys
from pathlib import Path

import pytest

from hd.assets.normalizer import find_blender_binary
from hd.millwork.spec import (
    CabinetModuleSpec,
    ClearOpeningTag,
    CompiledMillwork,
    HardwareSummary,
    LowerZoneSpec,
    MillworkUnitSpec,
    PanelPart,
    UpperTierSpec,
    UpperZoneSpec,
    WrapFrameSpec,
)
from hd.millwork.studio_runner import (
    BPY_CABINET_STUDIO_PATH,
    SKP_LAYER_CARCASS,
    SKP_LAYER_DOORS,
    SKP_PAGE_CLOSED,
    SKP_PAGE_OPEN,
    build_standalone_cabinet_studio,
    find_project_textures_dir,
)


def _build_synthetic_curio_cabinet() -> CompiledMillwork:
    """Construct a rich 1600x420x2400mm Old-Money curio cabinet directly from `hd.millwork.spec`."""
    w_mm, d_mm, h_mm = 1600.0, 420.0, 2400.0
    spec = MillworkUnitSpec(
        unit_id="cab_living_curio_01",
        title="客厅老钱风多宝格展示柜",
        room_id="r_living",
        overall_mm=(w_mm, d_mm, h_mm),
        wrap=WrapFrameSpec(style="pilaster_round", pilaster_diam_mm=64.0, finish="door"),
        modules=[
            CabinetModuleSpec(
                id="m1",
                name="左列博古架",
                width_mm=768.0,
                lower=LowerZoneSpec(height_mm=560.0, door_style="fluted_champagne", door_count=2, internal_shelves=1),
                upper=UpperZoneSpec(
                    back_finish="pearl_mosaic",
                    shelf_style="wood_led",
                    tiers=[UpperTierSpec(sub_ratios=[0.6, 0.4]), UpperTierSpec(sub_ratios=[0.4, 0.6]), UpperTierSpec()],
                ),
            ),
            CabinetModuleSpec(
                id="m2",
                name="右列玻璃陈列柜",
                width_mm=768.0,
                lower=LowerZoneSpec(height_mm=560.0, door_style="fluted_champagne", door_count=2, internal_shelves=1),
                upper=UpperZoneSpec(
                    back_finish="walnut",
                    shelf_style="glass_brass_rail",
                    tiers=[UpperTierSpec(), UpperTierSpec(), UpperTierSpec()],
                ),
            ),
        ],
    )

    parts: list[PanelPart] = [
        # Toe kick & top crown wrap trim
        PanelPart(code="TK1", name="黄铜踢脚板", module_id="all", role="toe_kick", material="brass", grain_axis="X", center_mm=(0.0, 140.0, 40.0), size_mm=(1472.0, 18.0, 80.0)),
        PanelPart(code="WT1", name="顶收口线", module_id="all", role="wrap_trim", material="door", grain_axis="X", center_mm=(0.0, 0.0, 2388.0), size_mm=(1600.0, 420.0, 24.0)),
        # Outer rounded pilasters (cyl_axis="Z")
        PanelPart(code="WP_L", name="左侧罗马圆立柱", module_id="all", role="wrap_pilaster", material="door", grain_axis="Z", center_mm=(-768.0, 178.0, 1188.0), size_mm=(64.0, 64.0, 2376.0), cyl_axis="Z"),
        PanelPart(code="WP_R", name="右侧罗马圆立柱", module_id="all", role="wrap_pilaster", material="door", grain_axis="Z", center_mm=(768.0, 178.0, 1188.0), size_mm=(64.0, 64.0, 2376.0), cyl_axis="Z"),
        # Main vertical carcass panels (grain_axis="Z")
        PanelPart(code="C_L", name="左侧板", module_id="m1", role="carcass", material="walnut", grain_axis="Z", center_mm=(-727.0, 0.0, 1228.0), size_mm=(18.0, 390.0, 2296.0)),
        PanelPart(code="C_M", name="中立板", module_id="all", role="divider", material="walnut", grain_axis="Z", center_mm=(0.0, 0.0, 1228.0), size_mm=(18.0, 390.0, 2296.0)),
        PanelPart(code="C_R", name="右侧板", module_id="m2", role="carcass", material="walnut", grain_axis="Z", center_mm=(727.0, 0.0, 1228.0), size_mm=(18.0, 390.0, 2296.0)),
        # Horizontal carcass bottom, top & waist ledge (grain_axis="X")
        PanelPart(code="C_BOT", name="底板", module_id="all", role="carcass", material="walnut", grain_axis="X", center_mm=(0.0, 0.0, 89.0), size_mm=(1436.0, 390.0, 18.0)),
        PanelPart(code="C_TOP", name="顶板", module_id="all", role="carcass", material="walnut", grain_axis="X", center_mm=(0.0, 0.0, 2367.0), size_mm=(1436.0, 390.0, 18.0)),
        PanelPart(code="LDG", name="腰线台面", module_id="all", role="ledge", material="door", grain_axis="X", center_mm=(0.0, 10.0, 653.0), size_mm=(1436.0, 412.0, 26.0)),
        # Back panels (lower walnut + upper left pearl mosaic + upper right walnut)
        PanelPart(code="BK_LOW", name="地柜背板", module_id="all", role="back_panel", material="walnut", grain_axis="Z", center_mm=(0.0, -188.0, 370.0), size_mm=(1436.0, 9.0, 544.0)),
        PanelPart(code="BK_UPL", name="左贝母背板", module_id="m1", role="back_panel", material="pearl_mosaic", grain_axis="NONE", center_mm=(-363.5, -188.0, 1512.0), size_mm=(709.0, 9.0, 1692.0)),
        PanelPart(code="BK_UPR", name="右胡桃木背板", module_id="m2", role="back_panel", material="walnut", grain_axis="Z", center_mm=(363.5, -188.0, 1512.0), size_mm=(709.0, 9.0, 1692.0)),
        # Lower internal adjustable shelves + 24V LED power driver + Euro hinges (visible in View 02 when doors hide!)
        PanelPart(code="SH_LOW_L", name="左地柜活动层板", module_id="m1", role="shelf", material="walnut", grain_axis="X", center_mm=(-363.5, -10.0, 360.0), size_mm=(705.0, 350.0, 18.0)),
        PanelPart(code="SH_LOW_R", name="右地柜活动层板", module_id="m2", role="shelf", material="walnut", grain_axis="X", center_mm=(363.5, -10.0, 360.0), size_mm=(705.0, 350.0, 18.0)),
        PanelPart(code="PWR_24V", name="24V变压器检修盒", module_id="m2", role="power_box", material="dark_metal", grain_axis="NONE", center_mm=(520.0, -145.0, 565.0), size_mm=(190.0, 58.0, 42.0)),
    ]

    # Euro Ø35mm hinges inside base cabinet
    for idx_h, (hx, hz) in enumerate(((-710.0, 180.0), (-710.0, 540.0), (-16.0, 180.0), (-16.0, 540.0), (16.0, 180.0), (16.0, 540.0), (710.0, 180.0), (710.0, 540.0))):
        parts.append(PanelPart(code=f"HNG_{idx_h}", name="阻尼铰链", module_id="all", role="hinge_hw", material="brass", grain_axis="NONE", center_mm=(hx, 168.0, hz), size_mm=(14.0, 35.0, 35.0)))

    # Upper curio wood shelves + staggered dividers + warm 3000K LED bars (left bay) & glass shelves + horizontal brass rails (right bay)
    for k, z_mm in enumerate((1080.0, 1510.0, 1940.0), start=1):
        parts.append(PanelPart(code=f"SH_UL_{k}", name="博古木层板", module_id="m1", role="shelf", material="walnut", grain_axis="X", center_mm=(-363.5, -4.0, z_mm), size_mm=(709.0, 372.0, 25.0)))
        parts.append(PanelPart(code=f"LED_L_{k}", name="层板嵌入式灯带", module_id="m1", role="led_channel", material="led_warm", grain_axis="X", center_mm=(-363.5, 138.0, z_mm - 14.0), size_mm=(670.0, 12.0, 6.0), include_in_cutlist=False))
        div_x = -290.0 if k % 2 == 1 else -440.0
        parts.append(PanelPart(code=f"DIV_UL_{k}", name="错落多宝竖隔板", module_id="m1", role="divider", material="walnut", grain_axis="Z", center_mm=(div_x, -6.0, z_mm - 200.0), size_mm=(22.0, 360.0, 375.0)))

        parts.append(PanelPart(code=f"GS_UR_{k}", name="超白玻层板", module_id="m2", role="glass_shelf", material="glass", grain_axis="NONE", center_mm=(363.5, -4.0, z_mm), size_mm=(709.0, 368.0, 10.0)))
        parts.append(PanelPart(code=f"BR_UR_{k}", name="黄铜防落护栏", module_id="m2", role="brass_rail", material="brass", grain_axis="X", center_mm=(363.5, 168.0, z_mm + 26.0), size_mm=(696.0, 8.0, 8.0), cyl_axis="X", include_in_cutlist=False))
        parts.append(PanelPart(code=f"LED_R_{k}", name="玻璃层板背光灯带", module_id="m2", role="led_channel", material="led_warm", grain_axis="X", center_mm=(363.5, -162.0, z_mm - 10.0), size_mm=(670.0, 10.0, 6.0), include_in_cutlist=False))

    # 4 Lower closed fluted champagne doors + half-round slats on `layer_group="fronts"`
    door_centers_x = (-545.0, -182.0, 182.0, 545.0)
    for di, dcx in enumerate(door_centers_x, start=1):
        parts.append(PanelPart(code=f"DR_{di}", name="香槟格栅门板", module_id="m1" if di <= 2 else "m2", role="door_front", layer_group="fronts", material="door", grain_axis="Z", center_mm=(dcx, 196.0, 360.0), size_mm=(356.0, 18.0, 540.0)))
        for si in range(8):
            sx = dcx - 148.0 + si * 42.0
            parts.append(PanelPart(code=f"SL_{di}_{si}", name="半圆格栅条", module_id="m1" if di <= 2 else "m2", role="flute_slat", layer_group="fronts", material="door", grain_axis="Z", center_mm=(sx, 207.0, 360.0), size_mm=(18.0, 18.0, 510.0), cyl_axis="Z", include_in_cutlist=False))

    return CompiledMillwork(
        spec=spec,
        module_spans_x_mm=[("m1", -736.0, -9.0), ("m2", 9.0, 736.0)],
        parts=parts,
        clear_openings=[ClearOpeningTag(module_id="m1", label="左地柜净空", zone="lower", x0_mm=-718.0, x1_mm=-9.0, z0_mm=98.0, z1_mm=640.0)],
        mep_points=[{"kind": "led_driver_24v", "x_mm": 520.0, "z_mm": 565.0}],
        hardware=HardwareSummary(
            board_18mm_m2=4.2,
            board_25mm_m2=0.8,
            back_9mm_m2=3.2,
            door_front_m2=0.77,
            glass_shelf_m2=0.78,
            edge_banding_m=28.5,
            soft_close_hinges=8,
            shelf_pins=16,
            led_strip_m=4.02,
            led_drivers_24v=1,
        ),
    )


def test_bpy_cabinet_studio_imports_only_stdlib_and_blender() -> None:
    tree = ast.parse(BPY_CABINET_STUDIO_PATH.read_text(encoding="utf-8"), filename=str(BPY_CABINET_STUDIO_PATH))
    allowed = set(sys.stdlib_module_names) | {"__future__", "bpy", "bmesh", "mathutils"}
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert imported.issubset(allowed), f"Disallowed imports in bpy_cabinet_studio.py: {imported - allowed}"


def test_find_textures_and_script_only_studio_bridge(tmp_path: Path) -> None:
    proj_root = tmp_path / "proj"
    tex_dir = proj_root / "assets" / "textures"
    tex_dir.mkdir(parents=True)
    sub_out = proj_root / "variants" / "v1" / "millwork_studio"
    sub_out.mkdir(parents=True)

    assert find_project_textures_dir(sub_out) == tex_dir.resolve()
    assert find_project_textures_dir(tmp_path / "isolated_no_assets") is None

    compiled = _build_synthetic_curio_cabinet()
    res = build_standalone_cabinet_studio(compiled, sub_out, script_only=True)
    assert res["ok"] is True
    assert res["blender_executed"] is False
    assert res["unit_id"] == "cab_living_curio_01"

    job_path = Path(str(res["job_json"]))
    assert job_path.is_file()
    job_doc = json.loads(job_path.read_text(encoding="utf-8"))
    assert job_doc["textures_dir"] == str(tex_dir.resolve())

    rb_path = Path(str(res["skp_ruby_bridge"]))
    assert rb_path.is_file()
    rb_text = rb_path.read_text(encoding="utf-8")
    assert SKP_LAYER_CARCASS in rb_text
    assert SKP_LAYER_DOORS in rb_text
    assert SKP_PAGE_CLOSED in rb_text
    assert SKP_PAGE_OPEN in rb_text

    if sys.platform == "darwin":
        launcher = sub_out / "一键用SketchUp打开单柜.command"
        assert launcher.is_file()
        assert os.access(launcher, os.X_OK)

    empty_compiled = compiled.model_copy(update={"parts": []})
    with pytest.raises(ValueError, match="zero PanelPart"):
        build_standalone_cabinet_studio(empty_compiled, sub_out, script_only=True)


def test_live_headless_blender_standalone_cabinet_studio(tmp_path: Path) -> None:
    blender_bin = find_blender_binary()
    if blender_bin is None:
        pytest.skip("Blender binary not installed on this machine")

    compiled = _build_synthetic_curio_cabinet()
    out_dir = tmp_path / "studio_live"
    res = build_standalone_cabinet_studio(compiled, out_dir, render_views=True, samples=8, script_only=False)
    assert res["ok"] is True
    assert res["blender_executed"] is True

    blend_path = Path(str(res["blend_path"]))
    glb_path = Path(str(res["glb_path"]))
    dae_path = Path(str(res["dae_path"]))
    rb_path = Path(str(res["skp_ruby_bridge"]))
    log_path = Path(str(res["log_path"]))

    for fp in (blend_path, glb_path, dae_path, rb_path, log_path):
        assert fp.is_file() and fp.stat().st_size > 0, f"Expected non-empty file: {fp}"

    glb_bytes = glb_path.read_bytes()
    assert glb_bytes[:4] == b"glTF"
    assert b"StudioBackdrop" not in glb_bytes

    dae_text = dae_path.read_text(encoding="utf-8")
    assert '<unit name="millimeter" meter="0.001"/>' in dae_text
    assert "01_Carcass_Panels" in dae_text
    assert "02_Doors_Fronts" in dae_text
    assert "StudioBackdrop" not in dae_text

    rb_text = rb_path.read_text(encoding="utf-8")
    assert "01_闭门完整外观" in rb_text
    assert "02_去门内部板件审查" in rb_text

    renders = res["renders"]
    assert isinstance(renders, dict)
    closed_img = Path(str(renders["closed_pbr"]))
    open_img = Path(str(renders["open_carcass_pbr"]))
    exploded_img = Path(str(renders["exploded_clay"]))

    for img_fp in (closed_img, open_img, exploded_img):
        assert img_fp.is_file() and img_fp.stat().st_size > 4096, f"Expected non-empty render: {img_fp}"

    closed_bytes = closed_img.read_bytes()
    open_bytes = open_img.read_bytes()
    exploded_bytes = exploded_img.read_bytes()
    assert closed_bytes[:3] == b"\xff\xd8\xff"
    assert open_bytes[:3] == b"\xff\xd8\xff"
    assert exploded_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    assert closed_bytes != open_bytes, "Open-carcass render must differ from closed-door render"

"""End-to-end standalone custom millwork studio pipeline (Spec -> Cutlist + 4-in-1 CAD/SVG + Blender 3-View)."""

from __future__ import annotations

import html
from pathlib import Path

from hd.millwork.compiler import compile_millwork_unit
from hd.millwork.panel_machining import compile_panel_package
from hd.millwork.panel_sheets_dxf import export_panel_drawings_dxf
from hd.millwork.panel_sheets_svg import render_panel_drawings_svg
from hd.millwork.presets_living import build_living_millwork_presets, export_cutlist_csv
from hd.millwork.shop_drawing_dxf import export_millwork_shop_dxf
from hd.millwork.shop_drawing_svg import render_millwork_shop_svg
from hd.millwork.spec import MillworkUnitSpec
from hd.millwork.studio_runner import build_standalone_cabinet_studio, find_project_textures_dir


def run_millwork_unit_package(
    spec: MillworkUnitSpec,
    unit_dir: Path,
    *,
    textures_dir: Path | None = None,
    samples: int = 28,
    script_only: bool = False,
    drawings_only: bool = False,
    experimental_cnc_panels: bool = False,
    engine: str = "auto",
) -> dict[str, object]:
    """Compile one standalone cabinet unit and generate its cutlist, 4-in-1 shop drawings, and Blender studio."""
    unit_dir = unit_dir.resolve()
    unit_dir.mkdir(parents=True, exist_ok=True)
    uid = spec.unit_id

    spec_path = unit_dir / "unit_spec.json"
    spec_path.write_text(spec.model_dump_json(indent=2), encoding="utf-8")

    compiled = compile_millwork_unit(spec)
    cutlist_res = export_cutlist_csv(compiled, unit_dir / f"{uid}_板件开料与五金拆单表.csv")
    svg_res = render_millwork_shop_svg(compiled, unit_dir / f"{uid}_四合一木作深化施工图.svg", render_png=True)
    dxf_res = export_millwork_shop_dxf(compiled, unit_dir / f"{uid}_四合一木作深化施工图.dxf")

    unique_board_types: int | None = None
    nested_sheet_count: int | None = None
    sheet_utilization_pct: float | None = None
    panel_machining_png: object = None
    panel_nesting_png: object = None
    panel_cnc_dxf: object = None
    panel_cnc_dwg: object = None
    if experimental_cnc_panels:
        panel_pkg = compile_panel_package(compiled)
        (unit_dir / f"{uid}_panel_package.json").write_text(panel_pkg.model_dump_json(indent=2), encoding="utf-8")
        panel_svg_res = render_panel_drawings_svg(panel_pkg, unit_dir, render_png=True)
        panel_dxf_res = export_panel_drawings_dxf(panel_pkg, unit_dir / f"{uid}_板件加工与排版套料CNC.dxf")
        unique_board_types = panel_pkg.unique_board_types
        nested_sheet_count = panel_pkg.total_sheets
        sheet_utilization_pct = panel_pkg.overall_utilization_pct
        panel_machining_png = panel_svg_res["machining_png_path"]
        panel_nesting_png = panel_svg_res["nesting_png_path"]
        panel_cnc_dxf = panel_dxf_res["dxf_path"]
        panel_cnc_dwg = panel_dxf_res["dwg_path"]

    if drawings_only:
        studio_res: dict[str, object] = {
            "blend_path": str(unit_dir / f"{uid}.blend"),
            "glb_path": str(unit_dir / f"{uid}.glb"),
            "dae_path": str(unit_dir / f"{uid}.dae"),
            "skp_ruby_bridge": str(unit_dir / "import_cabinet_skp.rb"),
            "blender_executed": False,
            "renders": {
                "closed_pbr": str(unit_dir / "01_闭门外观棚拍_PBR.jpg"),
                "open_carcass_pbr": str(unit_dir / "02_去门内构五金_PBR.jpg"),
                "exploded_clay": str(unit_dir / "03_板件微爆炸拆解_白模.png"),
            },
        }
    else:
        studio_res = build_standalone_cabinet_studio(
            compiled,
            unit_dir,
            textures_dir=textures_dir,
            render_views=(engine != "sculta"),
            samples=samples,
            script_only=script_only,
            engine=engine,
        )
    return {
        "unit_id": uid,
        "title": spec.title,
        "overall_mm": list(spec.overall_mm),
        "spec_json": str(spec_path),
        "part_count": len(compiled.parts),
        "experimental_cnc_panels": experimental_cnc_panels,
        "unique_board_types": unique_board_types,
        "nested_sheet_count": nested_sheet_count,
        "sheet_utilization_pct": sheet_utilization_pct,
        "hardware": compiled.hardware.model_dump(),
        "cutlist_csv": cutlist_res["csv_path"],
        "shop_svg": svg_res["svg_path"],
        "shop_png": svg_res["png_path"],
        "shop_dxf": dxf_res["dxf_path"],
        "shop_dwg": dxf_res["dwg_path"],
        "panel_machining_png": panel_machining_png,
        "panel_nesting_png": panel_nesting_png,
        "panel_cnc_dxf": panel_cnc_dxf,
        "panel_cnc_dwg": panel_cnc_dwg,
        "blend_path": studio_res["blend_path"],
        "glb_path": studio_res["glb_path"],
        "dae_path": studio_res["dae_path"],
        "skp_ruby_bridge": studio_res["skp_ruby_bridge"],
        "blender_executed": studio_res["blender_executed"],
        "renders": studio_res["renders"],
    }


def _write_studio_workbench_html(
    out_dir: Path,
    units: list[dict[str, object]],
    *,
    experimental_cnc_panels: bool = False,
) -> Path:
    cards: list[str] = []
    for u in units:
        uid = html.escape(str(u["unit_id"]))
        title = html.escape(str(u["title"]))
        ov = u["overall_mm"]  # type: ignore[index]
        hw = u["hardware"]  # type: ignore[index]
        png_rel = f"./{uid}/{uid}_四合一木作深化施工图.png"
        if experimental_cnc_panels:
            meta = (
                f"外形 {int(ov[0])}×{int(ov[1])}×{int(ov[2])} mm ｜ 归并板件 {u['unique_board_types']} 种 ｜ "
                f"用板 {u['nested_sheet_count']} 张 (综合利用率 {u['sheet_utilization_pct']}%) ｜ "
                f"铰链 {hw['soft_close_hinges']}颗 · 灯带 {hw['led_strip_m']}m"
            )
            mach_rel = f"./{uid}/{uid}_01_分件加工孔槽大样图.png"
            nest_rel = f"./{uid}/{uid}_02_标准大板开料套料排版图.png"
            cnc_blocks = (
                f'\n  <div class="shop" style="margin-top:16px"><img src="{mach_rel}" onclick="zoom(this.src,\'{title} — 板件分件加工孔槽大样图\')">'
                '<div class="cap">05｜板件分件加工孔槽工艺大样图（自动归并同规格板件 + PUR封边边线 + 3000K灯槽/9mm背板拉槽 + Ø35铰链杯孔 + 三合一排孔）</div></div>'
                f'\n  <div class="shop" style="margin-top:16px"><img src="{nest_rel}" onclick="zoom(this.src,\'{title} — 1220×2440标准大板开料套料排版图\')">'
                '<div class="cap">06｜标准大板顺纹开料套料排版图（Kerf=4mm锯缝 + Trim=5mm修边 + 木纹顺纹约束 + 同目录含 1:1 CNC .dwg/.dxf）</div></div>'
            )
        else:
            meta = (
                f"外形 {int(ov[0])}×{int(ov[1])}×{int(ov[2])} mm ｜ 构件 {u['part_count']} 件 ｜ "
                f"18mm板 {hw['board_18mm_m2']}㎡ ｜ 铰链 {hw['soft_close_hinges']}颗 · 灯带 {hw['led_strip_m']}m"
            )
            cnc_blocks = ""
        cards.append(
            f"""<section class="unit">
  <div class="uhead">
    <h2>{title}</h2>
    <span>{meta}</span>
  </div>
  <div class="grid3">
    <div class="card"><img src="./{uid}/01_闭门外观棚拍_PBR.jpg" onclick="zoom(this.src,'{title} — 闭门外观棚拍PBR')"><div class="cap">01｜闭门外观独立棚拍 (PBR)</div></div>
    <div class="card"><img src="./{uid}/02_去门内构五金_PBR.jpg" onclick="zoom(this.src,'{title} — 去门内部板件五金PBR')"><div class="cap">02｜去门内构·活动层板·铰链与变压器位 (PBR)</div></div>
    <div class="card"><img src="./{uid}/03_板件微爆炸拆解_白模.png" onclick="zoom(this.src,'{title} — 板件微爆炸装配拆解')"><div class="cap">03｜外框包裹+内胆+背板+门板微爆炸拆解 (白模)</div></div>
  </div>
  <div class="shop"><img src="{png_rel}" onclick="zoom(this.src,'{title} — 四合一木作深化施工图')"><div class="cap">04｜四合一整柜深化总装大样图（闭门立面 + 去门内构水电净空图 + 1-1横剖 + A-A纵剖 + 板材五金定额表）</div></div>{cnc_blocks}
</section>"""
        )
    page = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><title>客厅定制木作独立深化工作台 (LOD 350)</title>
<style>
body{{font-family:-apple-system,"PingFang SC",sans-serif;background:#151412;color:#f3efe8;margin:0;padding:24px 32px 64px}}
h1{{font-size:22px;color:#d2b27e;margin:0 0 6px}}p.sub{{color:#a59d91;font-size:13px;margin:0 0 24px}}
.unit{{background:#1e1c19;border:1px solid #352f28;border-radius:16px;padding:22px;margin-bottom:28px}}
.uhead{{display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;align-items:baseline;margin-bottom:14px}}
.uhead h2{{font-size:18px;color:#d2b27e;margin:0}}.uhead span{{font-size:12px;color:#a59d91}}
.grid3{{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-bottom:16px}}
.card,.shop{{background:#141311;border:1px solid #352f28;border-radius:12px;overflow:hidden}}
.card img{{width:100%;aspect-ratio:4/3;object-fit:cover;display:block;cursor:zoom-in}}
.shop img{{width:100%;display:block;cursor:zoom-in;background:#faf8f4}}
.cap{{padding:10px 14px;font-size:13px;color:#e6dfd3}}
#lb{{display:none;position:fixed;inset:0;background:rgba(8,8,8,.94);z-index:99;align-items:center;justify-content:center;flex-direction:column;padding:20px}}
#lb img{{max-width:95vw;max-height:88vh;border-radius:8px}}#lbc{{color:#d2b27e;margin-top:10px;font-size:14px}}
</style></head><body>
<h1>客厅定制木作独立深化工作台（LOD 350 真板件级 · 独立极速 Blender 引擎）</h1>
<p class="sub">完全解耦全屋户型模型 ｜ 18/25/9mm 真实板厚零干涉咬合 + 圆弧立柱外包裹 + 暗藏3000K防眩灯槽 + 35mm缓冲铰链与24V变压器检修位 ｜ 含四合一 CAD(.dwg) + SketchUp 一键开关门板图层 + 开料拆单表</p>
{''.join(cards)}
<div id="lb" onclick="this.style.display='none'"><img id="lbi" alt="zoom"><div id="lbc"></div></div>
<script>function zoom(s,c){{document.getElementById('lbi').src=s;document.getElementById('lbc').textContent=c;document.getElementById('lb').style.display='flex'}}</script>
</body></html>"""
    html_path = out_dir / "客厅木作独立深化工作台.html"
    html_path.write_text(page, encoding="utf-8")
    return html_path


def run_millwork_studio(
    out_dir: Path,
    *,
    state_path: Path | None = None,
    spec_path: Path | None = None,
    unit_filter: str | None = None,
    samples: int = 28,
    script_only: bool = False,
    drawings_only: bool = False,
    experimental_cnc_panels: bool = False,
    engine: str = "auto",
) -> dict[str, object]:
    """Run standalone millwork deepening studio for a custom unit_spec.json or Living-Room cabinet presets."""
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    tex_dir = find_project_textures_dir(state_path or spec_path or out_dir)

    if spec_path is not None:
        if not spec_path.is_file():
            raise FileNotFoundError(f"Millwork unit spec file not found: {spec_path}")
        specs = [MillworkUnitSpec.model_validate_json(spec_path.read_text(encoding="utf-8"))]
    else:
        specs = build_living_millwork_presets(state_path)
        if unit_filter:
            specs = [s for s in specs if unit_filter.lower() in s.unit_id.lower() or unit_filter in s.title]
            if not specs:
                raise ValueError(f"No Living-Room millwork unit matched filter '{unit_filter}'")

    results = [
        run_millwork_unit_package(
            s,
            out_dir / s.unit_id,
            textures_dir=tex_dir,
            samples=samples,
            script_only=script_only,
            drawings_only=drawings_only,
            experimental_cnc_panels=experimental_cnc_panels,
            engine=engine,
        )
        for s in specs
    ]
    wb_html = _write_studio_workbench_html(out_dir, results, experimental_cnc_panels=experimental_cnc_panels)
    panel_summary = (
        [
            {"unit_id": r["unit_id"], "unique_board_types": r["unique_board_types"], "sheets": r["nested_sheet_count"], "yield_pct": r["sheet_utilization_pct"]}
            for r in results
        ]
        if experimental_cnc_panels
        else []
    )
    return {
        "ok": True,
        "out_dir": str(out_dir),
        "unit_count": len(results),
        "units": [r["unit_id"] for r in results],
        "experimental_cnc_panels": experimental_cnc_panels,
        "panel_summary": panel_summary,
        "workbench_html": str(wb_html),
        "blender_executed": all(bool(r["blender_executed"]) for r in results),
    }

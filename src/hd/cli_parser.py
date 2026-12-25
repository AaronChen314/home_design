"""Argument parser definition for the `hd` deterministic home-design CLI."""

from __future__ import annotations

import argparse
from pathlib import Path


def build_parser() -> argparse.ArgumentParser:
    """Construct and return the `hd` top-level and subcommand ArgumentParser."""
    parser = argparse.ArgumentParser(prog="hd", description="Home design deterministic CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="Check Python packages and external CAD/Blender binaries")
    p_init = sub.add_parser("init", help="Initialize multi-variant home design workspace")
    p_init.add_argument("project_dir", type=Path)

    p_insp = sub.add_parser("inspect-dwg", help="Cluster multi-sheet DWG/DXF and generate sheets_index.svg/.png")
    p_insp.add_argument("input_path", type=Path)
    p_insp.add_argument("-o", "--out-dir", type=Path, required=True)
    p_insp.add_argument("--gap", type=float, default=2000.0)

    p_parse = sub.add_parser("parse-dwg", help="Extract sheet, normalize (0,0), audit 1:1 fidelity + SVG/PNG")
    p_parse.add_argument("input_path", type=Path)
    p_parse.add_argument("--sheet", required=True)
    p_parse.add_argument("-o", "--out-dir", type=Path, required=True)
    p_parse.add_argument("--gap", type=float, default=2000.0)

    p_ovl = sub.add_parser("overlay", help="Render 1:1 alpha overlay (CAD vs BaseShell/VariantState + 4 quadrants)")
    p_ovl.add_argument("input_path", type=Path)
    p_ovl.add_argument("--sheet", required=True)
    p_ovl.add_argument("--base", type=Path, required=True)
    p_ovl.add_argument("--state", type=Path, default=None)
    p_ovl.add_argument("-o", "--out-dir", type=Path, required=True)
    p_ovl.add_argument("--gap", type=float, default=2000.0)

    p_elev = sub.add_parser("elevation-map", help="Render window/door elevation markers (W01..Wn, ceiling height)")
    p_elev.add_argument("base_path", type=Path)
    p_elev.add_argument("-o", "--out-dir", type=Path, required=True)

    p_solve = sub.add_parser("solve-check", help="Solve relative placements, validate clearances, refresh layout_2d.svg")
    p_solve.add_argument("state_path", type=Path)
    p_solve.add_argument("--no-write", action="store_true")

    p_asearch = sub.add_parser("asset-search", help="Search open 3D furniture catalogs (BlenderKit Free + Poly Haven CC0)")
    p_asearch.add_argument("query", help="Furniture keyword query, e.g. 'boucle sofa' or 'walnut desk'")
    p_asearch.add_argument("--source", choices=["blenderkit", "polyhaven", "all"], default="blenderkit")
    p_asearch.add_argument("--limit", type=int, default=6)

    for cmd_n, first_a, help_s in (
        ("asset-fetch", "source_ref", "Download open 3D model and normalize size/+Y front via Blender"),
        ("asset-prep", "source_path", "Prepare normalized 3D asset manifest and Blender script"),
    ):
        pa = sub.add_parser(cmd_n, help=help_s)
        pa.add_argument(first_a, type=Path if first_a == "source_path" else str)
        pa.add_argument("--id", required=True, dest="asset_id")
        pa.add_argument("--size", required=True, help="W,D,H in millimeters")
        pa.add_argument("-o", "--out-dir", type=Path, default=Path("assets"))
        pa.add_argument("--align-front", type=float, default=0.0)
        pa.add_argument("--preserve-xy-aspect", action="store_true")

    p_cb = sub.add_parser("clay-build", help="Fast early-stage floorplan 3D white-model via Sculta + 4-level SketchUp bridge (accepts base_shell.json or state.json)")
    p_cb.add_argument("input_path", type=Path, help="Path to base/base_shell.json or variants/<v>/state.json")
    p_cb.add_argument("-o", "--out-dir", type=Path, default=None)
    p_cb.add_argument("--rooms", default=None, help="Optional comma-separated room_ids for per-room cutaway scripts")
    p_cb.add_argument("--no-ceilings", action="store_true", help="Omit ceiling slabs from exported DAE/SKP white-model")
    p_cb.add_argument("--open-skp", action="store_true", help="Auto-launch SketchUp Desktop with 4-level groups")
    p_cb.add_argument("--script-only", action="store_true")

    p_bb = sub.add_parser("blender-build", help="Build full-floor .blend scene headlessly")
    p_bb.add_argument("state_path", type=Path)
    p_bb.add_argument("-o", "--out-blend", type=Path, required=True)
    p_bb.add_argument("--script-only", action="store_true")

    p_br = sub.add_parser("blender-render", help="Render room or birdseye view via headless Blender")
    p_br.add_argument("blend_path", type=Path)
    p_br.add_argument("--resolved", type=Path, required=True)
    p_br.add_argument("--view", default="birdseye")
    p_br.add_argument("--angle", choices=["auto", "diagonal", "axial", "reverse", "intimate"], default="auto")
    p_br.add_argument("--mode", choices=["draft", "final"], default="draft")
    p_br.add_argument("-o", "--out-image", type=Path, required=True)
    p_br.add_argument("--script-only", action="store_true")

    p_exp = sub.add_parser("export", help="Export layered DXF/DWG (incl. 5-sheet set), DAE/GLB/SKP, quotation BOM, and Shanghai quote")
    p_exp.add_argument("state_path", type=Path)
    p_exp.add_argument("--format", default="all", help="Comma-separated: dwg,skp,bom,quote or all")
    p_exp.add_argument("-o", "--out-dir", type=Path, default=None)
    p_exp.add_argument("--engine", choices=["auto", "sculta", "blender"], default="auto", help="SKP 3D engine: sculta (instant white-model) or blender (textured PBR)")
    p_exp.add_argument("--open-skp", action="store_true", help="Auto-launch SketchUp Desktop if installed")

    p_rv = sub.add_parser("room-view", help="Inspect compact single-room walls, soffit, items, and diagnostics")
    p_rv.add_argument("state_path", type=Path)
    p_rv.add_argument("--room", required=True)

    p_ip = sub.add_parser("item-patch", help="Deep-patch or insert one SceneItem and run solve-check")
    p_ip.add_argument("state_path", type=Path)
    p_ip.add_argument("--id", required=True, dest="item_id")
    p_ip.add_argument("--set", required=True, dest="patch_json", help="JSON object of SceneItem fields to patch")

    p_me = sub.add_parser("millwork-elevations", help="Render 2D custom millwork interior elevation SVGs with mm callouts")
    p_me.add_argument("state_path", type=Path)
    p_me.add_argument("-o", "--out-dir", type=Path, default=None)
    p_me.add_argument("--room", default=None)

    p_pal = sub.add_parser("palettes", help="List built-in and project custom declarative style palettes")
    p_pal.add_argument("--project", type=Path, default=None)

    p_sch = sub.add_parser("schema", help="Progressive on-demand Schema inspector (outline or specific topic slice)")
    p_sch.add_argument("topic", nargs="?", default="outline", help="Topic key (e.g. placement, millwork_lod200, style_channels, mep)")

    p_rs = sub.add_parser("render-suite", help="Zero-script automated multi-room Clay, Cutaway & Cycles PBR render suite")
    p_rs.add_argument("state_path", type=Path)
    p_rs.add_argument("-o", "--out-dir", type=Path, default=None)
    p_rs.add_argument("--stage", choices=["clay", "cutaway", "inroom", "diorama", "section", "pbr", "both"], default="pbr")
    p_rs.add_argument("--rooms", default=None, help="Optional comma-separated room_ids")
    p_rs.add_argument("--samples", type=int, default=32)
    p_rs.add_argument("--camera-style", choices=["auto", "diagonal", "axial", "reverse", "intimate", "presentation"], default="auto")
    p_rs.add_argument("--angles-per-room", type=int, default=1, help="Number of distinct camera angles per room (1..3)")
    p_rs.add_argument("--engine", choices=["auto", "sculta", "blender"], default="auto", help="Engine: sculta (fast clay/cutaway white-model) or blender (Cycles PBR)")
    p_rs.add_argument("--script-only", action="store_true")

    p_lib = sub.add_parser("asset-library", help="Manage cross-project verified 3D asset whitelist library")
    p_lib.add_argument("action", choices=["list", "register", "use"])
    p_lib.add_argument("--query", default="")
    p_lib.add_argument("--category", default=None)
    p_lib.add_argument("--asset-dir", type=Path, default=None)
    p_lib.add_argument("--id", dest="asset_id", default=None)
    p_lib.add_argument("--tags", default="")
    p_lib.add_argument("--notes", default="")
    p_lib.add_argument("--size", default=None)
    p_lib.add_argument("-o", "--out-dir", type=Path, default=Path("assets"))
    p_lib.add_argument("--lib", type=Path, default=None)

    p_ms = sub.add_parser("millwork-studio", help="Standalone per-cabinet LOD-350 Blender + 4-in-1 CAD/SVG + cutlist studio")
    p_ms.add_argument("-o", "--out-dir", type=Path, required=True)
    p_ms.add_argument("--state", type=Path, default=None, help="Optional state.json to extract Living-Room cabinet sizes")
    p_ms.add_argument("--spec", type=Path, default=None, help="Optional single unit_spec.json")
    p_ms.add_argument("--unit", default=None, help="Optional unit_id/title filter")
    p_ms.add_argument("--samples", type=int, default=28)
    p_ms.add_argument("--engine", choices=["auto", "sculta", "blender"], default="auto", help="3D engine: sculta (fast white-model/breakdown), blender (PBR), or auto")
    p_ms.add_argument("--script-only", action="store_true")
    p_ms.add_argument("--drawings-only", action="store_true", help="Generate shop drawings only (<2s)")
    p_ms.add_argument("--experimental-cnc-panels", action="store_true", help="Opt-in experimental CNC drilling/nesting sheets")

    p_bd = sub.add_parser("bundle", help="Package project deliverables + interactive HTML gallery with 0-broken-link audit")
    p_bd.add_argument("state_path", type=Path, nargs="?", default=None)
    p_bd.add_argument("-o", "--out-dir", type=Path, default=None)
    p_bd.add_argument("--verify-only", type=Path, default=None, help="Verify integrity of an existing bundle directory")

    p_qt = sub.add_parser("quote", help="Generate decoupled 3-tier hardscape + main-material + millwork quotation (CSV + HTML)")
    p_qt.add_argument("state_path", type=Path)
    p_qt.add_argument("-o", "--out-dir", type=Path, default=None)
    p_qt.add_argument("--profile", type=Path, default=None, help="Optional decoupled QuoteProfile JSON (scope switches & craft factors)")
    p_qt.add_argument("--tier", choices=["standard", "premium", "luxury"], default=None)
    p_qt.add_argument("--rates", type=Path, default=None, help="Optional external rate-card JSON")
    p_qt.add_argument("--mgmt-pct", type=float, default=None)
    p_qt.add_argument("--tax-pct", type=float, default=None)

    p_ing = sub.add_parser("ingest", help="Thin preprocessing for phone photos, screenshots, and PDFs (EXIF upright + optional 4-pt warp)")
    p_ing.add_argument("input_path", type=Path)
    p_ing.add_argument("-o", "--out-dir", type=Path, required=True)
    p_ing.add_argument("--page", type=int, default=0, help="PDF page index (0-based)")
    p_ing.add_argument("--dpi", type=int, default=200, help="PDF rasterization DPI")
    p_ing.add_argument("--corners", default=None, help="Optional 4 corners x1,y1,x2,y2,x3,y3,x4,y4 (TL,TR,BR,BL) for light perspective flatten")
    p_ing.add_argument("--aspect", default=None, help="Optional target aspect ratio W:H when using --corners")
    p_ing.add_argument("--grade", choices=["cad_1to1", "photo_ref", "sketch_dim_driven", "estimated_scale"], default="photo_ref")
    return parser

"""Thin CLI entrypoint (`hd`) emitting compact JSON summaries (< 25 lines)."""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import sys
from pathlib import Path

from hd.assets.normalizer import find_blender_binary, parse_size_mm, prep_asset
from hd.blender.auto_render import render_blend_view
from hd.blender.build_floor import build_floor_via_blender
from hd.dwg.converter import blender_install_hint, find_oda_converter, oda_install_hint
from hd.dwg.elevation_svg import render_elevation_map
from hd.dwg.overlay import render_alpha_overlay
from hd.dwg.parser import parse_dwg_sheet
from hd.dwg.splitter import inspect_dwg
from hd.exporters.to_bom import export_bom
from hd.exporters.to_dwg import export_layered_dxf
from hd.exporters.to_skp import export_skp_bridge
from hd.spatial.solver import load_scene, solve_scene
from hd.spatial.validator import run_solve_check


def _emit(payload: dict[str, object]) -> None:
    """Print compact JSON guaranteed to stay under 25 lines for Harness context hygiene."""
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if len(text.splitlines()) > 22:
        text = json.dumps(payload, ensure_ascii=False, separators=(",", ": "))
    print(text)


def _cmd_doctor() -> int:
    deps = {pkg: (importlib.util.find_spec(pkg) is not None) for pkg in ("pydantic", "shapely", "ezdxf")}
    oda_bin = find_oda_converter()
    blender_bin = find_blender_binary()
    hints: dict[str, str] = {}
    if oda_bin is None:
        hints["oda_converter"] = oda_install_hint()
    if blender_bin is None:
        hints["blender"] = blender_install_hint()
    payload: dict[str, object] = {
        "ok": all(deps.values()),
        "python": sys.version.split()[0],
        "packages": deps,
        "binaries": {
            "oda_converter": oda_bin,
            "dwg2dxf": shutil.which("dwg2dxf"),
            "rsvg_convert": shutil.which("rsvg-convert"),
            "blender": blender_bin,
        },
        "install_hints": hints,
    }
    _emit(payload)
    return 0 if payload["ok"] else 1


def _cmd_init(project_dir: Path) -> int:
    for sub in ("inputs", "base", "variants/v1_default/exports", ".hd_logs"):
        (project_dir / sub).mkdir(parents=True, exist_ok=True)
    _emit({"ok": True, "project_dir": str(project_dir.resolve()), "created": ["inputs", "base", "variants/v1_default"]})
    return 0


def _build_parser() -> argparse.ArgumentParser:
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

    p_asset = sub.add_parser("asset-prep", help="Prepare normalized 3D asset manifest and Blender script")
    p_asset.add_argument("source_path", type=Path)
    p_asset.add_argument("--id", required=True, dest="asset_id")
    p_asset.add_argument("--size", required=True, help="W,D,H in millimeters")
    p_asset.add_argument("-o", "--out-dir", type=Path, default=Path("assets"))
    p_asset.add_argument("--align-front", type=float, default=0.0)

    p_bb = sub.add_parser("blender-build", help="Build full-floor .blend scene headlessly")
    p_bb.add_argument("state_path", type=Path)
    p_bb.add_argument("-o", "--out-blend", type=Path, required=True)
    p_bb.add_argument("--script-only", action="store_true")

    p_br = sub.add_parser("blender-render", help="Render room or birdseye view via headless Blender")
    p_br.add_argument("blend_path", type=Path)
    p_br.add_argument("--resolved", type=Path, required=True)
    p_br.add_argument("--view", default="birdseye")
    p_br.add_argument("--mode", choices=["draft", "final"], default="draft")
    p_br.add_argument("-o", "--out-image", type=Path, required=True)
    p_br.add_argument("--script-only", action="store_true")

    p_exp = sub.add_parser("export", help="Export layered DXF/DWG, quad DAE/SKP bridge, and BOM")
    p_exp.add_argument("state_path", type=Path)
    p_exp.add_argument("--format", default="all", help="Comma-separated: dwg,skp,bom or all")
    p_exp.add_argument("-o", "--out-dir", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI main entrypoint."""
    args = _build_parser().parse_args(argv)
    if args.cmd == "doctor":
        return _cmd_doctor()
    if args.cmd == "init":
        return _cmd_init(args.project_dir)
    if args.cmd == "inspect-dwg":
        _emit(inspect_dwg(args.input_path, args.out_dir, gap_mm=args.gap))
        return 0
    if args.cmd == "parse-dwg":
        res = parse_dwg_sheet(args.input_path, args.sheet, args.out_dir, gap_mm=args.gap)
        audit = res["fidelity_audit"]  # type: ignore[index]
        compact = {
            "ok": True,
            "sheet_id": res["sheet_id"],
            "converter_used": res["converter_used"],
            "converter_warning": res["converter_warning"],
            "anchor_raw_mm": res["anchor_raw_mm"],
            "layer_count": res["layer_count"],
            "scale_audit": audit["scale_audit"],  # type: ignore[index]
            "completeness_audit": audit["completeness_audit"],  # type: ignore[index]
            "candidates_json": res["candidates_json"],
            "preview_1to1_svg": res["preview_1to1_svg"],
            "preview_1to1_png": res["preview_1to1_png"],
            "annotated_svg": res["annotated_svg"],
            "annotated_png": res["annotated_png"],
        }
        _emit(compact)
        return 0
    if args.cmd == "overlay":
        _emit(
            render_alpha_overlay(
                args.input_path, args.sheet, args.base, args.out_dir, state_path=args.state, gap_mm=args.gap
            )
        )
        return 0
    if args.cmd == "elevation-map":
        _emit(render_elevation_map(args.base_path, args.out_dir))
        return 0
    if args.cmd == "solve-check":
        report = run_solve_check(args.state_path, write_state=(not args.no_write))
        _emit(report.model_dump())
        return 0 if report.ok else 1
    if args.cmd == "asset-prep":
        _emit(prep_asset(args.source_path, args.asset_id, parse_size_mm(args.size), args.out_dir, args.align_front))
        return 0
    if args.cmd == "blender-build":
        _emit(build_floor_via_blender(args.state_path, args.out_blend, script_only=args.script_only))
        return 0
    if args.cmd == "blender-render":
        _emit(render_blend_view(args.blend_path, args.resolved, args.view, args.mode, args.out_image, script_only=args.script_only))
        return 0
    if args.cmd == "export":
        scene = solve_scene(load_scene(args.state_path))
        out_dir = args.out_dir or (args.state_path.parent / "exports")
        fmts = {"dwg", "skp", "bom"} if args.format == "all" else {f.strip().lower() for f in args.format.split(",")}
        out: dict[str, object] = {"ok": True, "variant_id": scene.variant.variant_id, "out_dir": str(out_dir)}
        if "dwg" in fmts:
            out["dwg"] = export_layered_dxf(scene, out_dir)
        if "skp" in fmts:
            out["skp"] = export_skp_bridge(scene, out_dir)
        if "bom" in fmts:
            out["bom"] = export_bom(scene, out_dir)
        _emit(out)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

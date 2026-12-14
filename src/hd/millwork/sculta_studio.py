"""Sculta (`wrong-nebula/sculta`) headless geometry backend for cabinet white-models & exploded board breakdown."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from hd.millwork.spec import CompiledMillwork, PanelPart

_SCULTA_MATS: dict[str, tuple[tuple[float, float, float], float, float]] = {
    "walnut": ((0.275, 0.176, 0.114), 0.0, 0.30),
    "door": ((0.867, 0.816, 0.737), 0.0, 0.26),
    "pearl_mosaic": ((0.937, 0.918, 0.878), 0.12, 0.18),
    "brass": ((0.761, 0.608, 0.361), 0.90, 0.22),
    "glass": ((0.902, 0.945, 0.961), 0.0, 0.05),
    "led_warm": ((1.000, 0.835, 0.557), 0.0, 0.20),
    "dark_metal": ((0.149, 0.129, 0.118), 0.86, 0.28),
    "metal": ((0.741, 0.620, 0.412), 0.88, 0.24),
    "ceramic": ((0.973, 0.969, 0.953), 0.0, 0.12),
    "warm_marble": ((0.937, 0.914, 0.867), 0.0, 0.15),
}


def _ident(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", raw.strip()).strip("_")
    if not cleaned or cleaned[0].isdigit():
        return f"p_{cleaned or 'part'}"
    return cleaned


def find_sculta_binary() -> str | None:
    """Locate `sculta` / `sculta-3d` CLI binary across `HD_SCULTA_BIN`, PATH, Cargo, and Homebrew."""
    env_bin = os.environ.get("HD_SCULTA_BIN")
    if env_bin and Path(env_bin).is_file():
        return str(Path(env_bin).resolve())
    for exe in ("sculta", "sculta-3d"):
        found = shutil.which(exe)
        if found:
            return found
    for cand in (
        Path.home() / ".cargo" / "bin" / "sculta",
        Path("/opt/homebrew/bin/sculta"),
        Path("/usr/local/bin/sculta"),
    ):
        if cand.is_file():
            return str(cand.resolve())
    return None


def sculta_install_hint() -> str:
    """Return cross-platform installation hint for the `sculta` CLI geometry kernel."""
    return "Install Sculta (~1.7MB Rust / ~0.8MB WASM geometry kernel): `npm i -g sculta-3d` or `cargo install sculta` (https://github.com/wrong-nebula/sculta)"


def compute_panel_explosion_offset_mm(part: PanelPart, overall_mm: tuple[float, float, float]) -> tuple[float, float, float]:
    """Compute deterministic axial/radial explosion offset (mm) for clear board-level disassembly views."""
    w_mm, _, h_mm = overall_mm
    cx, _, cz = part.center_mm
    role = part.role
    if part.layer_group == "fronts":
        dy = 370.0 if role == "flute_slat" else 310.0
        dx = 55.0 if cx > 60.0 else (-55.0 if cx < -60.0 else 0.0)
        return (dx, dy, 0.0)
    if role == "back_panel":
        return (0.0, -240.0, 0.0)
    if role == "toe_kick" or (role == "carcass" and cz < 140.0):
        return (0.0, 30.0, -135.0)
    if role == "wrap_trim" or (role == "carcass" and cz > h_mm - 120.0):
        return (0.0, 0.0, 165.0)
    if role == "wrap_pilaster":
        sgn = 1.0 if cx >= 0.0 else -1.0
        return (sgn * 235.0, 45.0, 0.0)
    if role == "carcass" and abs(cx) > w_mm * 0.32:
        sgn = 1.0 if cx >= 0.0 else -1.0
        return (sgn * 155.0, 0.0, 0.0)
    if role in {"hinge_hw", "brass_rail", "led_channel", "power_box"}:
        return (0.0, 125.0, 0.0)
    return (0.0, 0.0, 0.0)


def _cabinet_part_group_path(part: PanelPart) -> tuple[list[str], str]:
    mod_lbl = f"Module_{_ident(part.module_id)}"
    if part.layer_group == "fronts":
        sub = "02_格栅装饰条_Flutes" if part.role == "flute_slat" else "01_门板抽面_Door_Panels"
        return (["02_木作门板格栅_Doors", mod_lbl, sub], "02_木作门板格栅_Doors")
    if part.role in {"hinge_hw", "brass_rail", "led_channel", "power_box"}:
        sub = "04_五金灯带电器_Hardware_LED"
    elif part.role == "back_panel":
        sub = "03_背板系统_Back_Panels"
    elif part.role in {"shelf", "glass_shelf", "ledge"}:
        sub = "02_层板与台面_Shelves_Ledges"
    else:
        sub = "01_侧板立柱与外框_Carcass_Frame"
    return (["01_木作柜体内构板件_Carcass", mod_lbl, sub], "01_木作柜体内构板件_Carcass")


def _emit_sculta_script(compiled: CompiledMillwork, *, exploded: bool) -> str:
    leds = [p for p in compiled.parts if p.role == "led_channel"]
    lines = [
        f'# Auto-generated deterministic Sculta-Pipe script for {compiled.spec.unit_id} ({"exploded" if exploded else "assembled"})',
        'units("mm")',
        "",
    ]
    for idx, part in enumerate(compiled.parts):
        prefix = "fronts" if part.layer_group == "fronts" else "carcass"
        var_name = f"{prefix}_{idx:03d}_{_ident(part.code)}_{_ident(part.role)}"
        sx, sy, sz = (max(1.0, float(v)) for v in part.size_mm)
        cx, cy, cz = (float(v) for v in part.center_mm)
        if exploded:
            ox, oy, oz = compute_panel_explosion_offset_mm(part, compiled.spec.overall_mm)
            cx, cy, cz = cx + ox, cy + oy, cz + oz

        (r, g, b), met, rough = _SCULTA_MATS.get(part.material, _SCULTA_MATS["walnut"])
        alpha_kw = ", alpha=0.28" if part.material == "glass" else ""
        mat_expr = f'mat("{_ident(part.material)}", color=({r:.3f}, {g:.3f}, {b:.3f}), metallic={met:.2f}, roughness={rough:.2f}{alpha_kw})'

        if part.cyl_axis == "Z":
            rad = round(min(sx, sy) * 0.5, 2)
            geom = f"cyl({rad}, {sz:.2f}, segs=24)"
        elif part.cyl_axis == "X":
            rad = round(min(sy, sz) * 0.5, 2)
            geom = f"cyl({rad}, {sx:.2f}, segs=24) | rot(0, 90, 0)"
        else:
            bev = min(1.5, round(min(sx, sy, sz) * 0.18, 2))
            geom = f"box({sx:.2f}, {sy:.2f}, {sz:.2f})"
            if min(sx, sy, sz) >= 10.0 and bev >= 0.4:
                geom += f' | bevel("all", {bev:.2f}, segs=1)'

        expr = f"{geom} | translate({cx:.2f}, {cy:.2f}, {cz:.2f})"
        if not exploded and part.role == "shelf":
            for led in leds:
                if led.module_id == part.module_id and abs(led.center_mm[2] - part.center_mm[2]) <= part.size_mm[2]:
                    lsx, lsy, lsz = led.size_mm
                    lcx, lcy, lcz = led.center_mm
                    expr += f" | cut(box({lsx + 1.0:.2f}, {lsy + 1.0:.2f}, {lsz + 2.0:.2f}) | translate({lcx:.2f}, {lcy:.2f}, {lcz:.2f}))"
        lines.append(f"{var_name} = {expr} | {mat_expr}")
    return "\n".join(lines) + "\n"


def compile_sculta_cabinet_scripts(compiled: CompiledMillwork, out_dir: Path) -> dict[str, object]:
    """Write `<unit_id>_assembled.sculta`, `<unit_id>_exploded.sculta`, and `<unit_id>_hierarchy.json`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    uid = _ident(compiled.spec.unit_id)
    asm_path = out_dir / f"{uid}_assembled.sculta"
    exp_path = out_dir / f"{uid}_exploded.sculta"
    hier_path = out_dir / f"{uid}_hierarchy.json"

    asm_path.write_text(_emit_sculta_script(compiled, exploded=False), encoding="utf-8")
    exp_path.write_text(_emit_sculta_script(compiled, exploded=True), encoding="utf-8")

    leaves: dict[str, dict[str, object]] = {}
    for idx, part in enumerate(compiled.parts):
        oname = f"{'Front' if part.layer_group == 'fronts' else 'Carcass'}_{idx:03d}_{_ident(part.code)}_{_ident(part.role)}"
        gpath, skp_tag = _cabinet_part_group_path(part)
        leaf_id = f"HDLEAF_{idx + 1:04d}"
        leaves[leaf_id] = {
            "leaf_key": oname,
            "display_name": f"{oname}_{part.name}",
            "group_path": gpath,
            "skp_tag": skp_tag,
        }
    hier_path.write_text(json.dumps({"schema": "hd_skp_hierarchy_v1", "unit_id": uid, "leaf_count": len(leaves), "leaves": leaves}, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "assembled_sculta": str(asm_path),
        "exploded_sculta": str(exp_path),
        "hierarchy_json": str(hier_path),
    }


def run_sculta_cabinet_build(
    compiled: CompiledMillwork,
    out_dir: Path,
    *,
    script_only: bool = False,
) -> dict[str, object]:
    """Compile Sculta scripts and execute `sculta eval --strict --scene` for white-model + exploded breakdown."""
    artifacts = compile_sculta_cabinet_scripts(compiled, out_dir)
    uid = _ident(compiled.spec.unit_id)
    asm_glb = out_dir / f"{uid}_sculta.glb"
    exp_glb = out_dir / f"{uid}_exploded.glb"
    step_out = out_dir / f"{uid}.step"
    clay_closed = out_dir / "00_闭门白模预览_Sculta.png"
    clay_exploded = out_dir / "03_板件微爆炸拆解_白模.png"

    sculta_bin = find_sculta_binary()
    res: dict[str, object] = {
        **artifacts,
        "sculta_binary": sculta_bin,
        "sculta_executed": False,
        "assembled_glb": str(asm_glb),
        "exploded_glb": str(exp_glb),
        "step_path": str(step_out),
        "clay_closed_png": str(clay_closed),
        "exploded_clay_png": str(clay_exploded),
        "commands": [
            f"sculta eval --strict --scene --size 1400 --out {asm_glb} --render {clay_closed} {artifacts['assembled_sculta']}",
            f"sculta eval --strict --scene --size 1400 --out {exp_glb} --render {clay_exploded} {artifacts['exploded_sculta']}",
        ],
    }
    if script_only or sculta_bin is None:
        return res

    log_dir = out_dir / ".hd_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logs: list[str] = []
    for label, cmd in (
        ("assembled_glb", [sculta_bin, "eval", "--strict", "--scene", "--size", "1400", "--out", str(asm_glb), "--render", str(clay_closed), str(artifacts["assembled_sculta"])]),
        ("exploded_glb", [sculta_bin, "eval", "--strict", "--scene", "--size", "1400", "--out", str(exp_glb), "--render", str(clay_exploded), str(artifacts["exploded_sculta"])]),
    ):
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        logs.append(f"[{label}] rc={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n")
        if proc.returncode != 0:
            (log_dir / "sculta_studio.log").write_text("\n".join(logs), encoding="utf-8")
            raise RuntimeError(f"Sculta {label} failed (rc={proc.returncode}); see {log_dir / 'sculta_studio.log'}")
    (log_dir / "sculta_studio.log").write_text("\n".join(logs), encoding="utf-8")
    res["sculta_executed"] = True
    return res

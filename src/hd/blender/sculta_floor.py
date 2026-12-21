"""Full-floorplan Sculta (`wrong-nebula/sculta`) architectural white-model & room-cutaway compiler.

Supports BOTH early `base_shell.json` (raw structural shell) and `variants/<v>/state.json` (layout + LOD-200 massing).
"""

from __future__ import annotations

import json
import math
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from shapely.geometry import Polygon, box as shp_box

from hd.blender.hardscape_prep import build_hardscape_data
from hd.blender.sculta_items import CLAY_TONES, ClayBoxPart, clean_label, compile_item_clay_parts, sculta_ident
from hd.millwork.sculta_studio import find_sculta_binary
from hd.schema import BaseShell, VariantState
from hd.spatial.geom import wall_polygon, wall_unit_vectors
from hd.spatial.solver import ResolvedScene, load_scene, solve_scene


def load_base_or_variant_scene(input_path: Path) -> ResolvedScene:
    """Load either `base_shell.json` directly (early shell stage) or `variants/<v>/state.json`."""
    if not input_path.is_file():
        raise FileNotFoundError(f"Floorplan JSON not found: {input_path}")
    raw = json.loads(input_path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "walls" in raw and "base_shell_path" not in raw:
        base = BaseShell.model_validate(raw)
        rp = input_path.resolve()
        return solve_scene(ResolvedScene(
            state_path=rp, base_shell_path=rp, base_shell=base,
            variant=VariantState(variant_id=input_path.stem, base_shell_path=input_path.name),
            active_walls=list(base.walls), demolished_walls=[], active_openings=list(base.openings), rooms=list(base.rooms), items=[],
        ))
    return solve_scene(load_scene(input_path))


def compile_floor_clay_parts(scene: ResolvedScene, *, include_ceilings: bool = False) -> list[ClayBoxPart]:
    """Compile full floorplan walls (with boolean openings), doors/windows, beams, slabs, and items into ClayBoxParts."""
    parts: list[ClayBoxPart] = []
    ob = scene.base_shell.outer_boundary
    outer_ring = Polygon(ob).exterior if len(ob) >= 3 else None
    rooms = {r.id: f"Room_{r.id}_{clean_label(r.name or r.id)}" for r in scene.rooms}
    ops_by_wall: dict[str, list] = {}
    for op in scene.active_openings:
        ops_by_wall.setdefault(op.wall_id, []).append(op)

    for wall in scene.active_walls:
        wlen, ux, uy, _, _ = wall_unit_vectors(wall)
        if wlen < 10.0:
            continue
        ang = math.degrees(math.atan2(uy, ux))
        cx, cy = (wall.start[0] + wall.end[0]) / 2.0, (wall.start[1] + wall.end[1]) / 2.0
        thk, wh = float(wall.thickness_mm), float(wall.height_mm)
        is_ext = bool(wall.load_bearing) if outer_ring is None else (float(wall_polygon(wall).centroid.distance(outer_ring)) <= thk + 160.0)
        w_cuts: list[tuple[tuple[float, float, float], tuple[float, float, float], float]] = []

        for op in ops_by_wall.get(wall.id, []):
            omid = float(op.offset_mm) + float(op.width_mm) / 2.0
            ox, oy = wall.start[0] + ux * omid, wall.start[1] + uy * omid
            ow, oh, osill = float(op.width_mm), float(op.height_mm), float(op.sill_mm)
            oz = osill + oh / 2.0
            w_cuts.append(((round(ox, 2), round(oy, 2), round(oz, 2)), (round(ow, 2), round(thk + 60.0, 2), round(oh + (6.0 if osill <= 1.0 else 0.0), 2)), round(ang, 2)))
            if op.kind in {"window", "sliding_door"}:
                gp_w = ["02_墙体门窗_Walls_Openings", "03_窗户系统_Windows", f"Window_{op.id}"]
                parts.append(ClayBoxPart(var_name=sculta_ident(f"win_glass_{op.id}"), display_name=f"WindowGlass_{op.id}", center_mm=(round(ox, 2), round(oy, 2), round(oz, 2)), size_mm=(round(max(40.0, ow - 50.0), 2), 16.0, round(max(40.0, oh - 50.0), 2)), rot_deg=round(ang, 2), tone="glass", group_path=gp_w, skp_tag="02c_门窗隔断_Openings"))
                for ftag, dz in (("Top", oh / 2.0 - 18.0), ("Bot", -oh / 2.0 + 18.0)):
                    parts.append(ClayBoxPart(var_name=sculta_ident(f"win_{ftag}_{op.id}"), display_name=f"Obs_Win{ftag}_{op.id}", center_mm=(round(ox, 2), round(oy, 2), round(oz + dz, 2)), size_mm=(round(ow, 2), 58.0, 36.0), rot_deg=round(ang, 2), tone="frame", group_path=gp_w, skp_tag="02c_门窗隔断_Openings"))
            elif op.kind == "door":
                gp_d = ["02_墙体门窗_Walls_Openings", "04_室内门总成_Doors", f"Door_{op.id}"]
                parts.append(ClayBoxPart(var_name=sculta_ident(f"door_head_{op.id}"), display_name=f"Obs_DoorHead_{op.id}", center_mm=(round(ox, 2), round(oy, 2), round(osill + oh + 20.0, 2)), size_mm=(round(ow + 90.0, 2), round(thk + 28.0, 2), 40.0), rot_deg=round(ang, 2), tone="frame", group_path=gp_d, skp_tag="02c_门窗隔断_Openings"))
                lw = max(80.0, ow - 24.0)
                sw = str(op.swing or "in_left")
                is_in, is_left = sw.startswith("in_"), sw.endswith("_left")
                h_off = -(ow / 2.0 - 14.0) if is_left else (ow / 2.0 - 14.0)
                hx, hy = ox + ux * h_off, oy + uy * h_off
                base_a = ang if is_left else (ang + 180.0)
                sgn = (1.0 if is_in else -1.0) * (1.0 if is_left else -1.0)
                l_ang = math.radians(base_a + sgn * 12.0)
                parts.append(ClayBoxPart(var_name=sculta_ident(f"door_leaf_{op.id}"), display_name=f"Obs_DoorLeaf_{op.id}", center_mm=(round(hx + math.cos(l_ang) * lw / 2.0, 2), round(hy + math.sin(l_ang) * lw / 2.0, 2), round(osill + oh / 2.0, 2)), size_mm=(round(lw, 2), 44.0, round(max(100.0, oh - 12.0), 2)), rot_deg=round(math.degrees(l_ang), 2), tone="door_leaf", bevel_mm=1.5, group_path=gp_d, skp_tag="02c_门窗隔断_Openings"))

        w_sub = "01_外围承重墙_Exterior_Walls" if is_ext else "02_室内隔墙_Interior_Walls"
        w_tag = "02a_外围承重墙_Exterior_Walls" if is_ext else "02b_室内隔墙_Interior_Walls"
        w_disp = f"Wall_{'Ext' if is_ext else 'Int'}_{wall.id}"
        parts.append(ClayBoxPart(var_name=sculta_ident(w_disp), display_name=w_disp, center_mm=(round(cx, 2), round(cy, 2), round(wh / 2.0, 2)), size_mm=(round(wlen, 2), round(thk, 2), round(wh, 2)), rot_deg=round(ang, 2), tone="wall_ext" if is_ext else "wall_int", group_path=["02_墙体门窗_Walls_Openings", w_sub, f"Wall_{wall.id}"], skp_tag=w_tag, cuts=w_cuts))

    ceil_h = float(scene.base_shell.ceiling_height_mm)
    for obs in scene.base_shell.fixed_obstacles:
        is_beam = obs.kind == "beam"
        oh = float(obs.height_mm) if obs.height_mm is not None else (ceil_h - float(obs.soffit_z_mm) if (is_beam and obs.soffit_z_mm is not None) else ceil_h)
        z0 = float(obs.soffit_z_mm) if (is_beam and obs.soffit_z_mm is not None) else 0.0
        bw, bd = float(obs.width_mm), float(obs.depth_mm)
        if is_beam and max(bw, bd) > 100.0:
            bw, bd = (bw - 24.0, bd) if bw >= bd else (bw, bd - 24.0)
        parts.append(ClayBoxPart(
            var_name=sculta_ident(f"{'ceil_beam' if is_beam else 'obs'}_{obs.id}"),
            display_name=f"{'Ceiling_Beam' if is_beam else 'Obs'}_{obs.id}",
            center_mm=(round(obs.center[0], 2), round(obs.center[1], 2), round(z0 + oh / 2.0, 2)),
            size_mm=(round(max(20.0, bw), 2), round(max(20.0, bd), 2), round(max(20.0, oh), 2)),
            tone="ceiling" if is_beam else "obstacle", room_id=obs.room_id,
            group_path=["01_吊顶系统_Ceilings", "Structure_Beams"] if is_beam else ["02_墙体门窗_Walls_Openings", "Structure"],
            skp_tag="01_吊顶系统_Ceilings" if is_beam else "02_墙体门窗_Walls_Openings",
        ))

    hs_ceils = {str(c["room_id"]): float(c["soffit_z_mm"]) for c in build_hardscape_data(scene).get("ceilings", [])} if include_ceilings else {}  # type: ignore[union-attr]
    for room in scene.rooms:
        poly = Polygon(room.polygon)
        if poly.area < 10_000.0:
            continue
        minx, miny, maxx, maxy = poly.bounds
        rlbl, ring = rooms[room.id], [(round(float(p[0]), 2), round(float(p[1]), 2)) for p in list(poly.exterior.coords)[:-1]]
        parts.append(ClayBoxPart(var_name=sculta_ident(f"floor_{room.id}"), display_name=f"Floor_{room.id}", center_mm=(round((minx + maxx) / 2.0, 2), round((miny + maxy) / 2.0, 2), -10.0), size_mm=(round(maxx - minx, 2), round(maxy - miny, 2), 20.0), tone="floor", room_id=room.id, group_path=["03_地面铺装_Floors_Rugs", rlbl, "Floors"], skp_tag="03_地面铺装_Floors_Rugs", ring_xy_mm=ring))
        if include_ceilings:
            sof_z = hs_ceils.get(room.id, ceil_h)
            ch = max(24.0, ceil_h - sof_z + 20.0)
            parts.append(ClayBoxPart(var_name=sculta_ident(f"ceil_{room.id}"), display_name=f"Ceiling_{room.id}", center_mm=(round((minx + maxx) / 2.0, 2), round((miny + maxy) / 2.0, 2), round(sof_z + ch / 2.0, 2)), size_mm=(round(maxx - minx, 2), round(maxy - miny, 2), round(ch, 2)), tone="ceiling", room_id=room.id, group_path=["01_吊顶系统_Ceilings", rlbl, "Ceilings"], skp_tag="01_吊顶系统_Ceilings", ring_xy_mm=ring))

    for it in scene.items:
        rlbl = rooms.get(it.room_id or "", f"Room_{it.room_id or 'global'}")
        parts.extend(compile_item_clay_parts(it, rlbl))
    return parts


def _polygon_notch_cuts(ring_xy: list[tuple[float, float]], cz: float, sz: float) -> list[tuple[tuple[float, float, float], tuple[float, float, float], float]]:
    """Compute boolean box cutouts so L/U/T-shaped room slabs never bleed past their walls in Sculta."""
    poly = Polygon(ring_xy)
    if not poly.is_valid:
        poly = poly.buffer(0)
    minx, miny, maxx, maxy = poly.bounds
    if poly.area >= (maxx - minx) * (maxy - miny) * 0.985:
        return []
    diff = shp_box(minx, miny, maxx, maxy).difference(poly)
    raw_geoms = [g for g in getattr(diff, "geoms", [diff]) if getattr(g, "area", 0.0) >= 2_500.0]
    ys = sorted({round(float(pt[1]), 2) for g in raw_geoms if hasattr(g, "exterior") for pt in g.exterior.coords})
    bands = [diff.intersection(shp_box(minx - 1.0, y0, maxx + 1.0, y1)) for y0, y1 in zip(ys, ys[1:]) if y1 - y0 >= 5.0]
    pieces = [sg for b in bands for sg in getattr(b, "geoms", [b]) if getattr(sg, "area", 0.0) >= 2_500.0]
    cuts: list[tuple[tuple[float, float, float], tuple[float, float, float], float]] = []
    for g in (pieces or raw_geoms):
        nx0, ny0, nx1, ny1 = g.bounds
        if nx1 - nx0 > 6.0 and ny1 - ny0 > 6.0 and shp_box(nx0 + 2.0, ny0 + 2.0, nx1 - 2.0, ny1 - 2.0).intersection(poly).area > 200.0:
            continue
        cuts.append(((round((nx0 + nx1) / 2.0, 2), round((ny0 + ny1) / 2.0, 2), round(cz, 2)), (round(nx1 - nx0 + 4.0, 2), round(ny1 - ny0 + 4.0, 2), round(sz + 6.0, 2)), 0.0))
    return cuts


def emit_floor_sculta_script(
    parts: list[ClayBoxPart], title: str, *, clip_xy_bounds: tuple[float, float, float, float] | None = None,
    cutaway_near_se: tuple[float, float, float, float] | None = None,
) -> str:
    """Serialize `ClayBoxPart` list into an authentic `units(\"mm\")` Sculta-Pipe assembly script."""
    lines = [f"# Auto-generated architectural white-model Sculta-Pipe script: {title}", 'units("mm")', ""]
    for p in parts:
        sx, sy, sz = p.size_mm
        cx, cy, cz = p.center_mm
        is_wall = p.display_name.startswith(("Wall_Ext_", "Wall_Int_"))
        is_open = p.display_name.startswith(("WindowGlass_", "Obs_Win", "Obs_Door", "CurtainMass_"))
        if cutaway_near_se is not None and (is_wall or is_open):
            rx0, ry0, rx1, ry1 = cutaway_near_se
            arad = math.radians(p.rot_deg)
            ca, sa = abs(math.cos(arad)), abs(math.sin(arad))
            horiz, vert = sa < 0.45, ca < 0.45
            hx, hy = (sx * ca + sy * sa) / 2.0, (sx * sa + sy * ca) / 2.0
            near_s = horiz and cy <= ry0 + 180.0 and (cx + hx >= rx0 - 300.0 and cx - hx <= rx1 + 300.0)
            near_e = vert and cx >= rx1 - 180.0 and (cy + hy >= ry0 - 300.0 and cy - hy <= ry1 + 300.0)
            if near_s or near_e:
                if is_open:
                    continue
                sz, cz = min(sz, 320.0), min(sz, 320.0) / 2.0
        (r, g, b), rough = CLAY_TONES.get(p.tone, CLAY_TONES["furniture"])
        expr = f"box({sx:.2f}, {sy:.2f}, {sz:.2f})"
        if p.bevel_mm > 0.0 and min(sx, sy, sz) >= max(10.0, p.bevel_mm * 3.0):
            expr += f' | bevel("all", {p.bevel_mm:.2f}, segs=1)'
        if abs(p.rot_deg) > 1e-3:
            expr += f" | rot(0, 0, {p.rot_deg:.2f})"
        expr += f" | translate({cx:.2f}, {cy:.2f}, {cz:.2f})"
        all_cuts = list(p.cuts) + (_polygon_notch_cuts(p.ring_xy_mm, cz, sz) if (p.ring_xy_mm and len(p.ring_xy_mm) >= 3) else [])
        for (kx, ky, kz), (ksx, ksy, ksz), krot in all_cuts:
            cut_e = f"box({ksx:.2f}, {ksy:.2f}, {ksz:.2f})"
            if abs(krot) > 1e-3:
                cut_e += f" | rot(0, 0, {krot:.2f})"
            cut_e += f" | translate({kx:.2f}, {ky:.2f}, {kz:.2f})"
            expr += f" | cut({cut_e})"
        if clip_xy_bounds is not None and (is_wall or is_open):
            bx0, by0, bx1, by1 = clip_xy_bounds
            expr += f" | intersect(box({bx1 - bx0:.2f}, {by1 - by0:.2f}, 4200.00) | translate({(bx0 + bx1) / 2.0:.2f}, {(by0 + by1) / 2.0:.2f}, 1600.00))"
        alpha_kw = ", alpha=0.28" if p.tone == "glass" else ""
        lines.append(f'{p.var_name} = {expr} | mat("{p.tone}", color=({r:.3f}, {g:.3f}, {b:.3f}), metallic=0.00, roughness={rough:.2f}{alpha_kw})')
    return "\n".join(lines) + "\n"


def filter_room_cutaway_parts(scene: ResolvedScene, all_parts: list[ClayBoxPart], room_id: str) -> list[ClayBoxPart]:
    """Slice `all_parts` to a single room's floor, bounding walls/openings (within 260mm), obstacles, and items."""
    room = next((r for r in scene.rooms if r.id == room_id), None)
    if room is None:
        raise ValueError(f"Room '{room_id}' not found; available: {[r.id for r in scene.rooms]}")
    base_poly = Polygon(room.polygon)
    rpoly = base_poly.buffer(260.0, join_style=2)
    minx, miny, maxx, maxy = base_poly.bounds
    pad = 280.0
    wall_ids = {w.id for w in scene.active_walls if wall_polygon(w).intersection(rpoly).area > 500.0}
    op_ids = {op.id for op in scene.active_openings if op.wall_id in wall_ids}
    selected: list[ClayBoxPart] = []
    for p in all_parts:
        if p.display_name.startswith("Ceiling_"):
            continue
        if p.room_id == room_id:
            selected.append(p)
        elif p.display_name.startswith(("Wall_Ext_", "Wall_Int_")) and p.display_name.split("_", 2)[-1] in wall_ids:
            selected.append(p)
        elif p.display_name.startswith("Obs_") and not p.display_name.startswith(("Obs_Win", "Obs_Door")):
            ox, oy, _ = p.center_mm; ow, od, _ = p.size_mm
            if shp_box(ox - ow / 2.0, oy - od / 2.0, ox + ow / 2.0, oy + od / 2.0).intersects(rpoly):
                selected.append(p)
        elif any(p.display_name.endswith(f"_{oid}") for oid in op_ids):
            cx, cy, _ = p.center_mm
            if minx - pad <= cx <= maxx + pad and miny - pad <= cy <= maxy + pad:
                selected.append(p)
    return selected


def run_sculta_floor_clay(
    input_path: Path, out_dir: Path, *, rooms: list[str] | None = None, include_ceilings: bool = False, script_only: bool = False,
) -> tuple[ResolvedScene, list[ClayBoxPart], dict[str, object]]:
    """Compile full-floorplan & per-room cutaway `.sculta` scripts and execute `sculta` CLI when installed."""
    scene = load_base_or_variant_scene(input_path)
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    all_parts = compile_floor_clay_parts(scene, include_ceilings=include_ceilings)
    open_parts = [p for p in all_parts if not p.display_name.startswith("Ceiling_")]

    full_sculta = out_dir / "floor_clay.sculta"
    full_glb = out_dir / f"{scene.variant.variant_id}_clay.glb"
    bird_png = out_dir / "clay_00_birdseye.png"
    full_sculta.write_text(emit_floor_sculta_script(open_parts, f"{scene.variant.variant_id} Birdseye White-Model"), encoding="utf-8")

    target_rids = rooms if rooms is not None else [r.id for r in scene.rooms]
    room_map = {r.id: r for r in scene.rooms}
    room_jobs: list[tuple[str, Path, Path, Path]] = []
    for idx, rid in enumerate(target_rids, start=1):
        rparts = filter_room_cutaway_parts(scene, all_parts, rid)
        r_sc = out_dir / f"cutaway_{idx:02d}_{rid}.sculta"
        r_glb = out_dir / f"cutaway_{idx:02d}_{rid}.glb"
        r_png = out_dir / f"clay_{idx:02d}_{rid}.png"
        rx0, ry0, rx1, ry1 = Polygon(room_map[rid].polygon).bounds
        r_sc.write_text(emit_floor_sculta_script(
            rparts, f"Room {rid} Cutaway White-Model",
            clip_xy_bounds=(rx0 - 280.0, ry0 - 280.0, rx1 + 280.0, ry1 + 280.0),
            cutaway_near_se=(rx0, ry0, rx1, ry1),
        ), encoding="utf-8")
        room_jobs.append((rid, r_sc, r_glb, r_png))

    sculta_bin = find_sculta_binary()
    cmds = [
        f"sculta eval --strict --scene --size 1400 --out {full_glb} --render {bird_png} {full_sculta}",
        *(f"sculta eval --strict --scene --size 1400 --out {rg} --render {rp} {rs}" for _, rs, rg, rp in room_jobs),
    ]
    info: dict[str, object] = {
        "ok": True, "variant_id": scene.variant.variant_id, "part_count": len(all_parts),
        "sculta_binary": sculta_bin, "sculta_executed": False, "floor_sculta": str(full_sculta),
        "glb_path": str(full_glb), "birdseye_png": str(bird_png),
        "room_sculta_scripts": {rid: str(rs) for rid, rs, _, _ in room_jobs},
        "output_images": [str(bird_png), *(str(rp) for _, _, _, rp in room_jobs)],
        "commands": cmds,
    }
    if script_only or sculta_bin is None:
        return scene, all_parts, info

    log_dir = out_dir / ".hd_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    exec_list = [("birdseye", full_sculta, full_glb, bird_png), *((rid, rs, rg, rp) for rid, rs, rg, rp in room_jobs)]

    def _run_one(item: tuple[str, Path, Path, Path]) -> tuple[str, int, str]:
        lbl, sc_fp, glb_fp, png_fp = item
        cmd = [sculta_bin, "eval", "--strict", "--scene", "--size", "1400", "--out", str(glb_fp), "--render", str(png_fp), str(sc_fp)]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        return lbl, proc.returncode, f"[{lbl}] rc={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n"

    with ThreadPoolExecutor(max_workers=min(4, max(1, len(exec_list)))) as pool:
        results = list(pool.map(_run_one, exec_list))
    logs = [entry for _, _, entry in results]
    (log_dir / "sculta_floor.log").write_text("\n".join(logs), encoding="utf-8")
    failed = [(lbl, rc) for lbl, rc, _ in results if rc != 0]
    if failed:
        lbl, rc = failed[0]
        raise RuntimeError(f"Sculta floor clay '{lbl}' failed (rc={rc}); see {log_dir / 'sculta_floor.log'}")
    info["sculta_executed"] = True
    return scene, all_parts, info

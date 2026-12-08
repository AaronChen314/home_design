"""5-sheet designer CAD construction package exporter (DXF/DWG)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import ezdxf
from shapely.geometry import Polygon

from hd.blender.hardscape_prep import WET_KEYS, build_hardscape_data
from hd.dwg.converter import find_oda_converter
from hd.exporters.dwg_dims import add_wall_hatch, draw_gb_axes_and_dims, draw_opening_schedule, setup_gb_standards
from hd.exporters.dwg_mep_sheet import MEP_SHEET_TITLE, draw_mep_sheet, setup_mep_layers
from hd.schema import Opening, Wall
from hd.spatial.geom import door_swing_polygon, item_polygon, wall_polygon, wall_unit_vectors
from hd.spatial.solver import ResolvedScene

SHEET_TITLES = ["01_原始结构图", "02_墙体拆改图", "03_平面布置图", "04_天花吊顶与灯具图", "05_地面铺装图"]

FIVE_SHEET_LAYERS: dict[str, tuple[int, str | None]] = {
    "A-FRAME": (8, None), "A-ANNO": (2, None), "A-WALL-BEAR": (7, None), "A-WALL-ORIG": (8, None),
    "A-WALL-DEMO": (1, "DASHED"), "A-WALL-NEW": (4, None), "A-OBST": (9, None), "A-DOOR": (6, None),
    "A-WIND": (140, None), "I-FURN": (3, None), "I-CABINET": (4, None), "A-CEIL-SOFFIT": (30, None),
    "A-CEIL-COVE": (2, "DASHED"), "E-LITE-DOWN": (2, None), "E-AC-SLOT": (4, None), "A-FLOR-THRS": (6, None),
    "A-FLOR-TILE": (8, None), "A-FLOR-WOOD": (32, None),
}


def convert_dxf_to_dwg(dxf_path: Path, out_dir: Path, log_name: str = "dxf2dwg.log") -> Path | None:
    """Convert a generated DXF file to DWG via LibreDWG `dxf2dwg` or ODA if installed."""
    dxf2dwg = shutil.which("dxf2dwg")
    oda_bin = find_oda_converter()
    candidate = dxf_path.with_suffix(".dwg")
    if dxf2dwg:
        proc = subprocess.run(
            [dxf2dwg, "-y", "-o", str(candidate), str(dxf_path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        log_dir = out_dir / ".hd_logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / log_name).write_text(
            f"rc={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n",
            encoding="utf-8",
        )
        return candidate if proc.returncode == 0 and candidate.exists() else None
    if oda_bin:
        proc = subprocess.run(
            [oda_bin, str(out_dir), str(out_dir), "ACAD2018", "DWG", "0", "1", dxf_path.name],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        return candidate if proc.returncode == 0 and candidate.exists() else None
    return None


def _shift_pts(pts: list[tuple[float, float]] | list[list[float]], dx: float) -> list[tuple[float, float]]:
    return [(float(p[0]) + dx, float(p[1])) for p in pts]


def _scene_bbox(scene: ResolvedScene) -> tuple[float, float, float, float]:
    xs, ys = [p[0] for p in scene.base_shell.outer_boundary], [p[1] for p in scene.base_shell.outer_boundary]
    for w in [*scene.base_shell.walls, *scene.active_walls]:
        for x, y in wall_polygon(w).exterior.coords:
            xs.append(x)
            ys.append(y)
    for r in scene.rooms:
        for x, y in r.polygon:
            xs.append(x)
            ys.append(y)
    return (min(xs, default=0.0), min(ys, default=0.0), max(xs, default=10000.0), max(ys, default=10000.0))


def _draw_sheet_frame(msp, bbox: tuple[float, float, float, float], dx: float, title: str, meta: str) -> None:
    min_x, min_y, max_x, max_y = bbox
    x0, y0, x1, y1 = min_x + dx - 2100.0, min_y - 2650.0, max_x + dx + 2600.0, max_y + 1100.0
    msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": "A-FRAME"})
    msp.add_lwpolyline([(x0 + 80, y0 + 80), (x1 - 80, y0 + 80), (x1 - 80, y1 - 80), (x0 + 80, y1 - 80)], close=True, dxfattribs={"layer": "A-FRAME"})
    bar_y = y0 + 780.0
    msp.add_line((x0 + 80, bar_y), (x1 - 80, bar_y), dxfattribs={"layer": "A-FRAME"})
    msp.add_text(title, height=260.0, dxfattribs={"layer": "A-ANNO", "insert": (x0 + 220.0, y0 + 380.0)})
    msp.add_text(meta, height=130.0, dxfattribs={"layer": "A-ANNO", "insert": (x0 + 220.0, y0 + 160.0)})
    sb_x, sb_y = max(x0 + 3400.0, x1 - 3600.0), y0 + 280.0
    msp.add_lwpolyline([(sb_x, sb_y), (sb_x + 3000.0, sb_y), (sb_x + 3000.0, sb_y + 90.0), (sb_x, sb_y + 90.0)], close=True, dxfattribs={"layer": "A-FRAME"})
    for step_mm in (0, 1000, 2000, 3000):
        tx = sb_x + step_mm
        msp.add_line((tx, sb_y), (tx, sb_y + 130.0), dxfattribs={"layer": "A-FRAME"})
        msp.add_text(f"{step_mm}mm" if step_mm == 3000 else str(step_mm), height=95.0, dxfattribs={"layer": "A-ANNO", "insert": (tx - 40.0, sb_y + 160.0)})


def _draw_openings(msp, openings: list[Opening], wall_map: dict[str, Wall], dx: float, *, with_size_tag: bool, with_swings: bool) -> None:
    for op in openings:
        wall = wall_map.get(op.wall_id)
        if wall is None:
            continue
        _, ux, uy, _, _ = wall_unit_vectors(wall)
        p1 = (wall.start[0] + ux * op.offset_mm + dx, wall.start[1] + uy * op.offset_mm)
        p2 = (wall.start[0] + ux * (op.offset_mm + op.width_mm) + dx, wall.start[1] + uy * (op.offset_mm + op.width_mm))
        lay = "A-WIND" if op.kind == "window" else "A-DOOR"
        msp.add_line(p1, p2, dxfattribs={"layer": lay})
        if with_swings:
            sw = door_swing_polygon(op, wall)
            if sw is not None:
                msp.add_lwpolyline(_shift_pts(list(sw.exterior.coords), dx), close=True, dxfattribs={"layer": "A-DOOR"})
        if with_size_tag:
            mx, my = (p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0
            prefix = "W" if op.kind == "window" else ("SD" if op.kind == "sliding_door" else "D")
            msp.add_text(f"{prefix} {round(op.width_mm)}x{round(op.height_mm)}", height=105.0, dxfattribs={"layer": "A-ANNO", "insert": (mx - 180.0, my + 80.0)})


def _draw_active_shell(msp, scene: ResolvedScene, dx: float, *, with_swings: bool) -> None:
    for wall in scene.active_walls:
        lay = "A-WALL-BEAR" if wall.load_bearing else "A-WALL-NEW"
        msp.add_lwpolyline(_shift_pts(list(wall_polygon(wall).exterior.coords), dx), close=True, dxfattribs={"layer": lay})
    wmap = {w.id: w for w in scene.active_walls}
    _draw_openings(msp, scene.active_openings, wmap, dx, with_size_tag=False, with_swings=with_swings)


def _room_label_pt(poly: Polygon) -> tuple[float, float]:
    pt = poly.representative_point()
    return (round(pt.x, 1), round(pt.y, 1))


def export_5sheet_construction_dxf(scene: ResolvedScene, out_dir: Path) -> dict[str, object]:
    """Generate `<variant_id>_5sheets.dxf` (+ `.dwg` if converter exists) with 5 side-by-side sheets."""
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = ezdxf.new("R2018")
    doc.units = ezdxf.units.MM
    if "DASHED" not in doc.linetypes:
        doc.linetypes.add("DASHED", pattern=[0.6, 0.4, -0.2])
    for lname, (col, ltype) in FIVE_SHEET_LAYERS.items():
        if lname not in doc.layers:
            attrs: dict[str, object] = {"color": col}
            if ltype:
                attrs["linetype"] = ltype
            doc.layers.add(lname, **attrs)
    setup_gb_standards(doc)

    msp = doc.modelspace()
    bbox = _scene_bbox(scene)
    step_x = (max(1000.0, bbox[2] - bbox[0]) + 5600.0)
    meta = f"{scene.base_shell.project_name} | {scene.variant.variant_id} | SCALE 1:1 (mm)"
    if scene.base_shell.underlay_meta and scene.base_shell.underlay_meta.quality_grade == "estimated_scale":
        meta += " | [估算比例，开工前须现场复尺]"
    has_mep = bool(scene.variant.mep and (scene.variant.mep.points or scene.variant.mep.circuits))
    titles = [*SHEET_TITLES, MEP_SHEET_TITLE] if has_mep else list(SHEET_TITLES)
    if has_mep:
        setup_mep_layers(doc)
    for idx, title in enumerate(titles):
        _draw_sheet_frame(msp, bbox, step_x * idx, title, meta)

    # Sheet 01: 01_原始结构图
    dx0 = 0.0
    base_wmap = {w.id: w for w in scene.base_shell.walls}
    for wall in scene.base_shell.walls:
        lay = "A-WALL-BEAR" if wall.load_bearing else "A-WALL-ORIG"
        wpts = _shift_pts(list(wall_polygon(wall).exterior.coords), dx0)
        msp.add_lwpolyline(wpts, close=True, dxfattribs={"layer": lay})
        if wall.load_bearing:
            add_wall_hatch(msp, wpts, pattern="SOLID", color=8)
    draw_gb_axes_and_dims(msp, scene.base_shell.walls, scene.base_shell.openings, bbox, dx0)
    draw_opening_schedule(msp, scene.base_shell.openings, bbox, dx0)
    for obs in scene.base_shell.fixed_obstacles:
        cx, cy = obs.center[0] + dx0, obs.center[1]
        hw, hd = obs.width_mm / 2.0, obs.depth_mm / 2.0
        corners = [(cx - hw, cy - hd), (cx + hw, cy - hd), (cx + hw, cy + hd), (cx - hw, cy + hd)]
        att: dict[str, object] = {"layer": "A-OBST"}
        if obs.kind == "beam":
            att["linetype"] = "DASHED"
        msp.add_lwpolyline(corners, close=True, dxfattribs=att)
        if obs.kind in {"pipe", "shaft", "column"}:
            msp.add_line(corners[0], corners[2], dxfattribs={"layer": "A-OBST"})
            msp.add_line(corners[1], corners[3], dxfattribs={"layer": "A-OBST"})
        msp.add_text(f"{obs.kind}:{round(obs.width_mm)}x{round(obs.depth_mm)}", height=95.0, dxfattribs={"layer": "A-ANNO", "insert": (cx - hw, cy + hd + 45.0)})
    _draw_openings(msp, scene.base_shell.openings, base_wmap, dx0, with_size_tag=True, with_swings=True)
    for rm in scene.base_shell.rooms:
        rx, ry = _room_label_pt(Polygon(rm.polygon))
        msp.add_text(f"{rm.name} (H={round(scene.base_shell.ceiling_height_mm)})", height=150.0, dxfattribs={"layer": "A-ANNO", "insert": (rx + dx0 - 260.0, ry)})

    # Sheet 02: 02_墙体拆改图
    dx1 = step_x * 1
    demo_ids = {w.id for w in scene.demolished_walls}
    for wall in scene.base_shell.walls:
        if wall.id not in demo_ids:
            msp.add_lwpolyline(_shift_pts(list(wall_polygon(wall).exterior.coords), dx1), close=True, dxfattribs={"layer": "A-WALL-BEAR"})
    for wall in scene.demolished_walls:
        wpoly = wall_polygon(wall)
        pts = _shift_pts(list(wpoly.exterior.coords), dx1)
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "A-WALL-DEMO"})
        if len(pts) >= 4:
            msp.add_line(pts[0], pts[2], dxfattribs={"layer": "A-WALL-DEMO"})
            msp.add_line(pts[1], pts[3], dxfattribs={"layer": "A-WALL-DEMO"})
        wlen, ux, uy, nx, ny = wall_unit_vectors(wall)
        ht = wall.thickness_mm * 0.45
        for k in range(1, max(2, int(wlen // 600.0))):
            px, py = wall.start[0] + ux * (wlen * k / max(2, int(wlen // 600.0))) + dx1, wall.start[1] + uy * (wlen * k / max(2, int(wlen // 600.0)))
            msp.add_line((px - ux * ht - nx * ht, py - uy * ht - ny * ht), (px + ux * ht + nx * ht, py + uy * ht + ny * ht), dxfattribs={"layer": "A-WALL-DEMO"})
            msp.add_line((px - ux * ht + nx * ht, py - uy * ht + ny * ht), (px + ux * ht - nx * ht, py + uy * ht - ny * ht), dxfattribs={"layer": "A-WALL-DEMO"})
        msp.add_text(f"拆除墙 L={round(wlen)}", height=120.0, dxfattribs={"layer": "A-ANNO", "insert": ((wall.start[0] + wall.end[0]) / 2.0 + dx1, (wall.start[1] + wall.end[1]) / 2.0)})
    for wall in scene.variant.new_walls:
        wlen, _, _, _, _ = wall_unit_vectors(wall)
        npts = _shift_pts(list(wall_polygon(wall).exterior.coords), dx1)
        msp.add_lwpolyline(npts, close=True, dxfattribs={"layer": "A-WALL-NEW"})
        add_wall_hatch(msp, npts, pattern="ANSI31", color=4, scale=22.0)
        msp.add_text(f"新建墙 L={round(wlen)}", height=125.0, dxfattribs={"layer": "A-ANNO", "insert": ((wall.start[0] + wall.end[0]) / 2.0 + dx1 - 200.0, (wall.start[1] + wall.end[1]) / 2.0 + 90.0)})

    # Sheet 03: 03_平面布置图
    dx2 = step_x * 2
    _draw_active_shell(msp, scene, dx2, with_swings=True)
    draw_gb_axes_and_dims(msp, scene.active_walls, scene.active_openings, bbox, dx2)
    draw_opening_schedule(msp, scene.active_openings, bbox, dx2)
    for item in scene.items:
        is_cab = item.category in {"wardrobe", "cabinet"} or item.lod200 is not None
        lay = "I-CABINET" if is_cab else "I-FURN"
        pts = _shift_pts(list(item_polygon(item).exterior.coords), dx2)
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": lay})
        if is_cab and len(pts) >= 4:
            msp.add_line(pts[0], pts[2], dxfattribs={"layer": "I-CABINET"})
        if item.computed_transform is not None:
            lbl = f"{item.name} {round(item.size_mm[0])}x{round(item.size_mm[1])}" if is_cab else item.name
            msp.add_text(lbl, height=105.0, dxfattribs={"layer": "A-ANNO", "insert": (item.computed_transform.x_mm + dx2 - 180.0, item.computed_transform.y_mm)})
    for room in scene.rooms:
        rpoly = Polygon(room.polygon)
        rx, ry = _room_label_pt(rpoly)
        msp.add_text(f"{room.name} {rpoly.area / 1e6:.1f}㎡", height=160.0, dxfattribs={"layer": "A-ANNO", "insert": (rx + dx2 - 260.0, ry)})

    # Shared hardscape solver for Sheets 04 & 05
    hs = build_hardscape_data(scene)
    rmap = {r.id: r for r in scene.rooms}

    # Sheet 04: 04_天花吊顶与灯具图
    dx3 = step_x * 3
    _draw_active_shell(msp, scene, dx3, with_swings=False)
    for c in hs.get("ceilings", []):  # type: ignore[attr-defined]
        for rg in c.get("soffit_rings", []):
            msp.add_lwpolyline(_shift_pts(rg, dx3), close=True, dxfattribs={"layer": "A-CEIL-SOFFIT"})
        for key in ("recess_rings", "led_rings", "cove_lip_rings"):
            for rg in c.get(key, []):
                msp.add_lwpolyline(_shift_pts(rg, dx3), close=True, dxfattribs={"layer": "A-CEIL-COVE"})
        for lx, ly in c.get("downlights_mm", []):
            cx, cy = float(lx) + dx3, float(ly)
            msp.add_circle((cx, cy), radius=45.0, dxfattribs={"layer": "E-LITE-DOWN"})
            msp.add_line((cx - 65.0, cy), (cx + 65.0, cy), dxfattribs={"layer": "E-LITE-DOWN"})
            msp.add_line((cx, cy - 65.0), (cx, cy + 65.0), dxfattribs={"layer": "E-LITE-DOWN"})
        slot = c.get("linear_slot")
        if isinstance(slot, list) and len(slot) >= 4:
            sx, sy, sl, along_y = float(slot[0]) + dx3, float(slot[1]), float(slot[2]), bool(slot[3])
            hx, hy = (34.0, sl / 2.0) if along_y else (sl / 2.0, 34.0)
            msp.add_lwpolyline([(sx - hx, sy - hy), (sx + hx, sy - hy), (sx + hx, sy + hy), (sx - hx, sy + hy)], close=True, dxfattribs={"layer": "E-AC-SLOT"})
        rm = rmap.get(str(c["room_id"]))
        if rm is not None:
            rx, ry = _room_label_pt(Polygon(rm.polygon))
            z_sof_s, z_cof_s = f"+{float(c['soffit_z_mm']) / 1000.0:.3f}", f"+{float(c['coffer_z_mm']) / 1000.0:.3f}"
            elev_lbl = f"{rm.name} 吊顶{z_sof_s} / 灯槽{z_cof_s}" if c.get("kind") == "coffer" else f"{rm.name} 平顶{z_sof_s}"
            msp.add_text(elev_lbl, height=130.0, dxfattribs={"layer": "A-ANNO", "insert": (rx + dx3 - 340.0, ry)})

    # Sheet 05: 05_地面铺装图
    dx4 = step_x * 4
    _draw_active_shell(msp, scene, dx4, with_swings=False)
    for th in hs.get("thresholds", []):  # type: ignore[attr-defined]
        msp.add_lwpolyline(_shift_pts(th, dx4), close=True, dxfattribs={"layer": "A-FLOR-THRS"})
    for fp in hs.get("floor_panels", []):  # type: ignore[attr-defined]
        flay = "A-FLOR-TILE" if fp.get("is_wet") else "A-FLOR-WOOD"
        for tl in fp.get("tiles", []):
            msp.add_lwpolyline(_shift_pts(tl, dx4), close=True, dxfattribs={"layer": flay})
    for rg in hs.get("rugs", []):  # type: ignore[attr-defined]
        for ring_key in ("outer", "inner"):
            for r_pts in rg.get(ring_key, []):
                msp.add_lwpolyline(_shift_pts(r_pts, dx4), close=True, dxfattribs={"layer": "A-FLOR-WOOD"})
    for room in scene.rooms:
        rpoly = Polygon(room.polygon)
        rx, ry = _room_label_pt(rpoly)
        is_wet = any(k in room.name for k in WET_KEYS)
        mat = room.floor_material or ("750x1500防滑洞石砖" if is_wet else scene.variant.style.floor_material)
        msp.add_text(f"{room.name} | {mat} | {rpoly.area / 1e6:.1f}㎡", height=135.0, dxfattribs={"layer": "A-ANNO", "insert": (rx + dx4 - 360.0, ry)})

    if has_mep:
        dx5 = step_x * 5
        _draw_active_shell(msp, scene, dx5, with_swings=True)
        draw_mep_sheet(msp, scene, bbox, dx5)

    dxf_path = out_dir / f"{scene.variant.variant_id}_5sheets.dxf"
    doc.saveas(str(dxf_path))
    dwg_path = convert_dxf_to_dwg(dxf_path, out_dir, log_name="dxf2dwg_5sheets.log")
    return {
        "five_sheet_dxf_path": str(dxf_path),
        "five_sheet_dwg_path": str(dwg_path) if dwg_path else None,
        "sheet_titles": titles,
    }

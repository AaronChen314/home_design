"""Architect-grade 2D custom millwork interior elevation SVG generator."""

from __future__ import annotations

from html import escape
from pathlib import Path

from shapely.geometry import Polygon

from hd.schema import Opening, RoomPoly, SceneItem, Wall
from hd.spatial.geom import inward_wall_normal, item_front_vector, item_polygon, wall_polygon, wall_unit_vectors
from hd.spatial.solver import ResolvedScene, room_target_soffit_mm

ELEVATION_SYMBOLS = {
    "feature_wall", "tatami", "tatami_wardrobe", "sink_cabinet", "cooktop_cabinet",
    "open_shelf", "wall_cabinet", "hood_wall_cab", "study_wall_cab", "integrated_study_desk", "fireplace",
}
APPLIANCE_LABELS = {
    "steam_oven": "STEAM", "oven": "OVEN", "hood": "HOOD",
    "microwave": "MICRO", "coffee": "COFFEE", "fridge": "FRIDGE",
}


def _is_millwork_item(it: SceneItem) -> bool:
    if it.computed_transform is None:
        return False
    if it.category in {"cabinet", "wardrobe", "appliance"} or it.lod200 is not None or it.symbol in ELEVATION_SYMBOLS:
        return True
    if it.category == "sanitary":
        low = f"{it.id} {it.name}".lower()
        return any(k in low for k in ("vanity", "柜", "台盆", "浴室柜"))
    return False


def _match_item_wall(it: SceneItem, room_poly: Polygon, cand_walls: list[Wall], wall_map: dict[str, Wall]) -> Wall | None:
    wid = it.placement.wall_id
    if wid and wid in wall_map and it.placement.mode in {"against_wall", "fill_wall", "corner"}:
        return wall_map[wid]
    assert it.computed_transform is not None
    it_poly = item_polygon(it)
    fx, fy = item_front_vector(it.computed_transform.rot_deg)
    best_w, best_d = None, 450.1
    sym_ok = it.symbol in {"tatami", "feature_wall"} or it.category == "bed"
    for w in cand_walls:
        dist = it_poly.distance(wall_polygon(w))
        if dist > 450.0 or dist >= best_d:
            continue
        nx, ny = inward_wall_normal(w, room_poly)
        dot = fx * nx + fy * ny
        if not (abs(dot) >= 0.65 if sym_ok else dot >= 0.65):
            continue
        w_len, ux, uy, _, _ = wall_unit_vectors(w)
        us = [(vx - w.start[0]) * ux + (vy - w.start[1]) * uy for vx, vy in it_poly.exterior.coords]
        if min(max(us), w_len) - max(min(us), 0.0) > 40.0:
            best_d, best_w = dist, w
    return best_w


def _draw_doors_and_hinges(out: list[str], x0: float, x1: float, y_top: float, y_bot: float, door_count: int) -> None:
    dc = max(1, door_count)
    leaf_w, ym = (x1 - x0) / dc, (y_top + y_bot) / 2.0
    for i in range(dc):
        lx0, lx1 = x0 + i * leaf_w, x0 + (i + 1) * leaf_w
        if i > 0:
            out.append(f'<line x1="{lx0:.1f}" y1="{y_top:.1f}" x2="{lx0:.1f}" y2="{y_bot:.1f}" stroke="#475569" stroke-width="3.5"/>')
        hx, ox = (lx0, lx1) if i % 2 == 0 else (lx1, lx0)
        out.append(f'<polyline points="{hx:.1f},{y_top:.1f} {ox:.1f},{ym:.1f} {hx:.1f},{y_bot:.1f}" fill="none" stroke="#94A3B8" stroke-width="2.5" stroke-dasharray="28,22"/>')


def _render_item_elevation(it: SceneItem, u0: float, u1: float, z0: float, z1: float, soffit_z: float, sx, sz) -> list[str]:
    out: list[str] = []
    x0, x1, y_top = sx(u0), sx(u1), sz(z1)
    iw, ih = max(10.0, u1 - u0), max(10.0, z1 - z0)
    fill = "#E2E8F0" if it.category == "appliance" else ("#EFECE6" if it.symbol == "feature_wall" else "#F5EFE6")
    out.append(f'<rect id="elev_{escape(it.id)}" x="{x0:.1f}" y="{y_top:.1f}" width="{iw:.1f}" height="{ih:.1f}" fill="{fill}" stroke="#1E293B" stroke-width="5"/>')

    tk = it.lod200.toe_kick_mm if it.lod200 is not None else (90.0 if z0 < 50.0 and it.category in {"cabinet", "wardrobe"} else 0.0)
    body_z0 = z0 + tk if (z0 < 50.0 and 0.0 < tk < ih * 0.45) else z0
    if body_z0 > z0:
        out.append(f'<rect x="{x0 + 6:.1f}" y="{sz(body_z0):.1f}" width="{max(4.0, iw - 12):.1f}" height="{tk:.1f}" fill="#CBD5E1" stroke="#475569" stroke-width="3"/>')

    depth_tagged = False
    if it.lod200 and it.lod200.bays:
        cur_z = body_z0
        for bay in it.lod200.bays:
            bh = float(bay.height_mm) if bay.height_mm is not None else max(120.0, z1 - cur_z)
            bz0, bz1 = cur_z, min(z1, cur_z + bh)
            if bz1 - bz0 <= 5.0:
                continue
            by_t, by_b, bh_px = sz(bz1), sz(bz0), bz1 - bz0
            if bay.kind == "open_niche":
                out.append(f'<rect x="{x0 + 8:.1f}" y="{by_t:.1f}" width="{max(8.0, iw - 16):.1f}" height="{bh_px:.1f}" fill="#E6E1DA" stroke="#64748B" stroke-width="3"/>')
                if bay.backlit:
                    out.append(f'<line x1="{x0 + 18:.1f}" y1="{by_t + 10:.1f}" x2="{x1 - 18:.1f}" y2="{by_t + 10:.1f}" stroke="#F59E0B" stroke-width="6"/>')
            elif bay.kind == "appliance_slot" or bay.appliance:
                tag = APPLIANCE_LABELS.get(bay.appliance or "", "APPLIANCE")
                out.append(f'<rect x="{x0 + 18:.1f}" y="{by_t + 14:.1f}" width="{max(10.0, iw - 36):.1f}" height="{max(10.0, bh_px - 28):.1f}" fill="#334155" stroke="#0F172A" stroke-width="4"/>')
                out.append(f'<text x="{(x0 + x1) / 2:.1f}" y="{(by_t + by_b) / 2 + 18:.1f}" fill="#F8FAFC" font-size="52" font-weight="bold" text-anchor="middle">{tag}</text>')
            elif bay.kind == "drawers":
                out.append(f'<rect x="{x0:.1f}" y="{by_t:.1f}" width="{iw:.1f}" height="{bh_px:.1f}" fill="none" stroke="#475569" stroke-width="3.5"/>')
                if bh_px <= 280.0:
                    px0, px1, py_p = (x0 + x1) / 2.0 - min(110.0, iw * 0.16), (x0 + x1) / 2.0 + min(110.0, iw * 0.16), by_t + bh_px * 0.42
                    out.append(f'<line x1="{px0:.1f}" y1="{py_p:.1f}" x2="{px1:.1f}" y2="{py_p:.1f}" stroke="#334155" stroke-width="6" stroke-linecap="round"/>')
                else:
                    for k in (1, 2):
                        dy = by_t + bh_px * k / 3.0
                        out.append(f'<line x1="{x0:.1f}" y1="{dy:.1f}" x2="{x1:.1f}" y2="{dy:.1f}" stroke="#64748B" stroke-width="3"/>')
            else:
                out.append(f'<rect x="{x0:.1f}" y="{by_t:.1f}" width="{iw:.1f}" height="{bh_px:.1f}" fill="none" stroke="#475569" stroke-width="3.5"/>')
                _draw_doors_and_hinges(out, x0, x1, by_t, by_b, bay.door_count or it.lod200.door_count)
            if bay.depth_mm is not None and bay.depth_mm <= 380.0:
                depth_tagged = True
                out.append(f'<text x="{x0 + 24:.1f}" y="{by_t + 58:.1f}" fill="#0F766E" font-size="42" font-weight="bold">D={round(bay.depth_mm)}</text>')
            cur_z = bz1
    else:
        by_t, by_b = sz(z1), sz(body_z0)
        fstyle = it.lod200.front_style if it.lod200 else "solid_doors"
        if fstyle in {"open_shelf", "curio_grid"} or it.symbol == "open_shelf":
            out.append(f'<rect x="{x0 + 8:.1f}" y="{by_t + 8:.1f}" width="{max(8.0, iw - 16):.1f}" height="{max(8.0, by_b - by_t - 16):.1f}" fill="#E6E1DA" stroke="#64748B" stroke-width="3"/>')
            for k in range(1, 5):
                sy_k = by_t + (by_b - by_t) * k / 5.0
                out.append(f'<line x1="{x0 + 8:.1f}" y1="{sy_k:.1f}" x2="{x1 - 8:.1f}" y2="{sy_k:.1f}" stroke="#64748B" stroke-width="4"/>')
        elif fstyle == "middle_open" and (z1 - body_z0) >= 1400.0:
            nz0, nz1 = body_z0 + 750.0, min(z1 - 350.0, body_z0 + 1250.0)
            dc_m = it.lod200.door_count if it.lod200 else 2
            _draw_doors_and_hinges(out, x0, x1, sz(nz0), by_b, dc_m)
            out.append(f'<rect x="{x0 + 8:.1f}" y="{sz(nz1):.1f}" width="{max(8.0, iw - 16):.1f}" height="{nz1 - nz0:.1f}" fill="#E6E1DA" stroke="#64748B" stroke-width="3.5"/>')
            _draw_doors_and_hinges(out, x0, x1, by_t, sz(nz1), dc_m)
        elif "斗柜" in it.name:
            n_drw = max(4, min(6, round((by_b - by_t) / 200.0)))
            px0, px1 = (x0 + x1) / 2.0 - min(110.0, iw * 0.16), (x0 + x1) / 2.0 + min(110.0, iw * 0.16)
            for k in range(n_drw):
                dy0, dy1 = by_t + (by_b - by_t) * k / n_drw, by_t + (by_b - by_t) * (k + 1) / n_drw
                if k > 0:
                    out.append(f'<line x1="{x0:.1f}" y1="{dy0:.1f}" x2="{x1:.1f}" y2="{dy0:.1f}" stroke="#475569" stroke-width="3.5"/>')
                out.append(f'<line x1="{px0:.1f}" y1="{dy0 + (dy1 - dy0) * 0.42:.1f}" x2="{px1:.1f}" y2="{dy0 + (dy1 - dy0) * 0.42:.1f}" stroke="#334155" stroke-width="6" stroke-linecap="round"/>')
        elif it.category in {"cabinet", "wardrobe"} or it.lod200 is not None:
            _draw_doors_and_hinges(out, x0, x1, by_t, by_b, it.lod200.door_count if it.lod200 else max(1, round(iw / 500.0)))
        low_tag = f"{it.id} {it.name} {it.symbol or ''}".lower()
        for key, lbl in (("hood", "HOOD"), ("油烟", "HOOD"), ("steam", "STEAM"), ("蒸", "STEAM"), ("oven", "OVEN"), ("烤", "OVEN")):
            if key in low_tag:
                out.append(f'<text x="{(x0 + x1) / 2:.1f}" y="{(by_t + by_b) / 2 + 18:.1f}" fill="#0F172A" font-size="50" font-weight="bold" text-anchor="middle">{lbl}</text>')
                break

    if not depth_tagged and it.size_mm[1] <= 380.0 and it.category in {"cabinet", "wardrobe"}:
        out.append(f'<text x="{x0 + 24:.1f}" y="{y_top + 58:.1f}" fill="#0F766E" font-size="42" font-weight="bold">D={round(it.size_mm[1])}</text>')

    cx, dim_y = (x0 + x1) / 2.0, sz(0.0) + 95.0 + (48.0 if z0 >= 900.0 else 0.0)
    out.append(f'<line x1="{x0:.1f}" y1="{dim_y:.1f}" x2="{x1:.1f}" y2="{dim_y:.1f}" stroke="#2563EB" stroke-width="3"/>')
    out.append(f'<text x="{cx:.1f}" y="{dim_y - 12:.1f}" fill="#1D4ED8" font-size="40" text-anchor="middle">{escape(it.name)} {round(iw)}×{round(ih)}mm</text>')

    sof_gap = round(soffit_z - z1)
    if 0 < sof_gap <= 800 and it.category in {"cabinet", "wardrobe", "appliance"}:
        out.append(f'<line x1="{cx:.1f}" y1="{sz(soffit_z):.1f}" x2="{cx:.1f}" y2="{y_top:.1f}" stroke="#D97706" stroke-width="3.5" stroke-dasharray="18,12"/>')
        out.append(f'<text x="{cx + 14:.1f}" y="{(sz(soffit_z) + y_top) / 2 + 14:.1f}" fill="#B45309" font-size="38" font-weight="bold">GAP {sof_gap}mm</text>')
    return out


def _build_wall_strip_body(
    room: RoomPoly, wall: Wall, items: list[SceneItem], openings: list[Opening], soffit_z: float, ceil_h: float
) -> tuple[list[str], float, float]:
    w_len, ux, uy, _, _ = wall_unit_vectors(wall)
    proj = []
    for it in items:
        assert it.computed_transform is not None
        us = [(vx - wall.start[0]) * ux + (vy - wall.start[1]) * uy for vx, vy in item_polygon(it).exterior.coords]
        z0 = float(it.computed_transform.z_mm)
        proj.append((it, min(us), max(us), z0, z0 + float(it.size_mm[2])))
    proj.sort(key=lambda t: (0 if t[0].symbol == "feature_wall" else 1, t[3], t[1]))

    u_min, u_max = min([0.0] + [p[1] for p in proj]), max([w_len] + [p[2] for p in proj])
    pad_l, pad_r, pad_t, pad_b = 520.0, 620.0, 340.0, 320.0
    sx = lambda u: pad_l + (u - u_min)  # noqa: E731
    sz = lambda z: pad_t + (ceil_h - z)  # noqa: E731
    strip_w, strip_h = pad_l + max(1200.0, u_max - u_min) + pad_r, pad_t + ceil_h + pad_b

    body = [
        f'<text x="{sx(0.0):.1f}" y="150.0" fill="#0F172A" font-size="68" font-weight="bold">'
        f'{escape(room.name)} ({escape(room.id)}) — Wall {escape(wall.id)} (L={round(w_len)}mm)</text>',
        f'<rect x="{sx(0.0):.1f}" y="{sz(ceil_h):.1f}" width="{w_len:.1f}" height="{ceil_h:.1f}" fill="#FAF8F5" stroke="#334155" stroke-width="8"/>',
        f'<line x1="{sx(u_min) - 120:.1f}" y1="{sz(ceil_h):.1f}" x2="{sx(u_max) + 260:.1f}" y2="{sz(ceil_h):.1f}" stroke="#0F172A" stroke-width="6"/>',
        f'<text x="{sx(u_max) + 40:.1f}" y="{sz(ceil_h) - 18:.1f}" fill="#0F172A" font-size="44" font-weight="bold">CEIL +{round(ceil_h)}mm</text>',
        f'<line x1="{sx(0.0):.1f}" y1="{sz(soffit_z):.1f}" x2="{sx(u_max) + 260:.1f}" y2="{sz(soffit_z):.1f}" stroke="#0284C7" stroke-width="5" stroke-dasharray="45,28"/>',
        f'<text x="{sx(u_max) + 40:.1f}" y="{sz(soffit_z) + 42:.1f}" fill="#0369A1" font-size="42" font-weight="bold">SOFFIT +{round(soffit_z)}mm</text>',
    ]
    for op in openings:
        ox0, ox1, oz0, oz1 = sx(op.offset_mm), sx(op.offset_mm + op.width_mm), float(op.sill_mm), float(op.sill_mm + op.height_mm)
        col_f, col_s = ("#E0F2FE", "#0284C7") if op.kind == "window" else ("#F1F5F9", "#475569")
        body.append(f'<rect x="{ox0:.1f}" y="{sz(oz1):.1f}" width="{op.width_mm:.1f}" height="{op.height_mm:.1f}" fill="{col_f}" fill-opacity="0.72" stroke="{col_s}" stroke-width="6"/>')
        body.append(f'<text x="{(ox0 + ox1) / 2:.1f}" y="{sz(oz1) - 16:.1f}" fill="{col_s}" font-size="36" text-anchor="middle">{escape(op.id)} TOP +{round(oz1)}mm</text>')
        if oz0 > 0.0:
            body.append(f'<text x="{(ox0 + ox1) / 2:.1f}" y="{sz(oz0) + 42:.1f}" fill="{col_s}" font-size="36" text-anchor="middle">SILL +{round(oz0)}mm</text>')

    for it, u0, u1, z0, z1 in proj:
        body.extend(_render_item_elevation(it, u0, u1, z0, z1, soffit_z, sx, sz))
    body.append(f'<line x1="{sx(u_min) - 140:.1f}" y1="{sz(0.0):.1f}" x2="{sx(u_max) + 260:.1f}" y2="{sz(0.0):.1f}" stroke="#0F172A" stroke-width="12"/>')
    body.append(f'<text x="{sx(u_max) + 40:.1f}" y="{sz(0.0) - 18:.1f}" fill="#0F172A" font-size="44" font-weight="bold">±0.000</text>')
    return body, strip_w, strip_h


def _wrap_svg(placed_strips: list[tuple[str, float, list[str]]], max_w: float, total_h: float) -> str:
    vw, vh = max(1600.0, max_w), max(1000.0, total_h)
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw:.1f} {vh:.1f}" width="1600" height="{max(700, int(1600 * vh / vw))}" '
        'font-family="PingFang SC,Heiti SC,Microsoft YaHei,sans-serif">',
        f'<rect x="0" y="0" width="{vw:.1f}" height="{vh:.1f}" fill="#FFFFFF"/>',
    ]
    for gid, y_off, body in placed_strips:
        lines.append(f'<g id="{escape(gid)}" transform="translate(0,{y_off:.1f})">')
        lines.extend(body)
        lines.append("</g>")
    lines.append("</svg>")
    return "\n".join(lines)


def render_millwork_elevations(scene: ResolvedScene, out_dir: Path, room_id: str | None = None) -> dict[str, object]:
    """Render per-room and combined 2D custom millwork interior elevation SVGs."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rooms = [r for r in scene.rooms if r.id == room_id] if room_id is not None else list(scene.rooms)
    if room_id is not None and not rooms:
        raise ValueError(f"Unknown room_id '{room_id}'. Available: {[r.id for r in scene.rooms]}")

    wall_map = {w.id: w for w in scene.active_walls}
    ops_by_wall: dict[str, list[Opening]] = {}
    for op in scene.active_openings:
        ops_by_wall.setdefault(op.wall_id, []).append(op)

    ceil_h = float(scene.base_shell.ceiling_height_mm)
    svg_files: list[str] = []
    all_strips: list[tuple[str, float, list[str]]] = []
    all_y, all_max_w = 0.0, 1600.0

    for room in rooms:
        r_items = [it for it in scene.items if it.room_id == room.id and _is_millwork_item(it)]
        if not r_items:
            continue
        rpoly = Polygon(room.polygon)
        cand_walls = [w for w in scene.active_walls if room.id in w.room_ids or wall_polygon(w).distance(rpoly) <= 240.0]
        grouped: dict[str, list[SceneItem]] = {}
        for it in r_items:
            hw = _match_item_wall(it, rpoly, cand_walls, wall_map)
            if hw is not None:
                grouped.setdefault(hw.id, []).append(it)
        if not grouped:
            continue

        soffit_z = room_target_soffit_mm(room.name, room.id, scene.base_shell)
        r_strips: list[tuple[str, float, list[str]]] = []
        ry, r_max_w = 0.0, 1600.0
        for wid, w_items in grouped.items():
            body, sw, sh = _build_wall_strip_body(room, wall_map[wid], w_items, ops_by_wall.get(wid, []), soffit_z, ceil_h)
            gid = f"strip_{room.id}_{wid}"
            r_strips.append((gid, ry, body))
            all_strips.append((gid, all_y, body))
            ry, all_y = ry + sh, all_y + sh
            r_max_w, all_max_w = max(r_max_w, sw), max(all_max_w, sw)

        r_svg = out_dir / f"{room.id}_elevations.svg"
        r_svg.write_text(_wrap_svg(r_strips, r_max_w, ry), encoding="utf-8")
        svg_files.append(str(r_svg))

    combined_svg = out_dir / "all_millwork_elevations.svg"
    combined_svg.write_text(_wrap_svg(all_strips, all_max_w, max(1000.0, all_y)), encoding="utf-8")
    return {
        "ok": True,
        "room_count": len(svg_files),
        "elevation_wall_count": len(all_strips),
        "svg_files": svg_files,
        "combined_svg": str(combined_svg),
    }

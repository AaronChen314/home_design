"""Sheet 06 MEP (electrical, lighting, weak-current, plumbing) DXF sheet exporter."""

from __future__ import annotations

import ezdxf

from hd.schema import MepPoint
from hd.spatial.solver import ResolvedScene

MEP_SHEET_TITLE = "06_水电点位与回路图"
_MEP_LAYERS: dict[str, tuple[int, str | None, int]] = {
    "E-MEP-POWER": (1, None, 25),
    "E-MEP-LIGHT": (30, "DASHED", 18),
    "E-MEP-WEAK": (5, None, 18),
    "P-MEP-COLD": (4, None, 25),
    "P-MEP-HOT": (6, None, 25),
    "P-MEP-DRAIN": (34, "DASHED", 25),
}
_LIGHT_KINDS = {"light", "pendant", "downlight", "spot", "wall_lamp", "strip", "track", "linear"}
_SWITCH_KINDS = {"switch1", "switch2", "switch3", "dimmer"}
_WEAK_KINDS = {"net", "tv", "smoke", "weak_panel"}
_KIND_TAGS: dict[str, str] = {
    "light": "主灯", "pendant": "吊灯", "downlight": "筒灯", "spot": "射灯", "wall_lamp": "壁灯",
    "strip": "灯带", "track": "轨道灯", "linear": "线性灯", "switch1": "单开", "switch2": "双控",
    "switch3": "三开", "dimmer": "调光", "socket": "五孔", "socket_usb": "USB插", "socket_wp": "防水插",
    "socket_16a": "16A", "socket_ac": "空调插", "socket_hood": "烟机插", "socket_floor": "地插",
    "socket_ev": "充电桩", "net": "网口", "tv": "电视", "smoke": "烟感", "panel": "强电箱",
    "weak_panel": "弱电箱", "water_in": "总水阀", "cold": "冷水", "hot": "热水", "drain": "地漏", "gas": "燃气",
}


def setup_mep_layers(doc: ezdxf.document.Drawing) -> None:
    """Register standard MEP DXF layers with system colors and lineweights."""
    for lname, (col, lt, lw) in _MEP_LAYERS.items():
        if lname not in doc.layers:
            attrs: dict[str, object] = {"color": col, "lineweight": lw}
            if lt:
                attrs["linetype"] = lt
            doc.layers.add(lname, **attrs)


def _layer_for_point(pt: MepPoint) -> str:
    if pt.kind in _LIGHT_KINDS or pt.kind in _SWITCH_KINDS:
        return "E-MEP-LIGHT"
    if pt.kind in _WEAK_KINDS:
        return "E-MEP-WEAK"
    if pt.kind in {"cold", "water_in"}:
        return "P-MEP-COLD"
    if pt.kind in {"hot", "gas"}:
        return "P-MEP-HOT"
    if pt.kind == "drain":
        return "P-MEP-DRAIN"
    return "E-MEP-POWER"


def _draw_point_symbol(msp, pt: MepPoint, dx: float) -> None:
    lay = _layer_for_point(pt)
    x, y = pt.position_mm[0] + dx, pt.position_mm[1]
    if pt.pts_mm and len(pt.pts_mm) >= 2:
        pts_s = [(p[0] + dx, p[1]) for p in pt.pts_mm]
        msp.add_lwpolyline(pts_s, close=False, dxfattribs={"layer": lay})
    elif pt.kind in _LIGHT_KINDS:
        msp.add_circle((x, y), radius=55.0, dxfattribs={"layer": lay})
        msp.add_line((x - 75.0, y), (x + 75.0, y), dxfattribs={"layer": lay})
        msp.add_line((x, y - 75.0), (x, y + 75.0), dxfattribs={"layer": lay})
    elif pt.kind in _SWITCH_KINDS:
        msp.add_circle((x, y), radius=42.0, dxfattribs={"layer": lay})
        msp.add_line((x, y), (x + 95.0, y + 95.0), dxfattribs={"layer": lay})
    elif pt.kind in {"panel", "weak_panel"}:
        hw, hh = 180.0, 90.0
        box_pts = [(x - hw, y - hh), (x + hw, y - hh), (x + hw, y + hh), (x - hw, y + hh)]
        msp.add_lwpolyline(box_pts, close=True, dxfattribs={"layer": lay})
        msp.add_line(box_pts[0], box_pts[2], dxfattribs={"layer": lay})
    elif pt.kind in {"cold", "hot", "drain", "water_in", "gas"}:
        r = 55.0
        msp.add_lwpolyline([(x, y - r), (x + r, y), (x, y + r), (x - r, y)], close=True, dxfattribs={"layer": lay})
    else:
        r = 50.0
        msp.add_lwpolyline([(x - r, y - r), (x + r, y - r), (x + r, y + r), (x - r, y + r)], close=True, dxfattribs={"layer": lay})
        msp.add_line((x - r, y), (x + r, y), dxfattribs={"layer": lay})

    tag = pt.label or _KIND_TAGS.get(pt.kind, pt.kind)
    cid = f"[{pt.circuit_id}]" if pt.circuit_id else ""
    h_tag = f" H+{round(pt.z_mm)}" if pt.kind not in _LIGHT_KINDS else ""
    msp.add_text(f"{tag}{cid}{h_tag}", height=82.0, dxfattribs={"layer": "A-ANNO", "insert": (x + 70.0, y + 40.0)})


def draw_mep_sheet(
    msp,
    scene: ResolvedScene,
    bbox: tuple[float, float, float, float],
    dx: float,
) -> None:
    """Render MEP point symbols, switch-to-light dashed control links, and circuit schedule on Sheet 06."""
    mep = scene.variant.mep
    if mep is None:
        return
    pt_map = {p.id: p for p in mep.points}
    for pt in mep.points:
        _draw_point_symbol(msp, pt, dx)

    # Dashed control lines from switches to linked lights
    for pt in mep.points:
        if pt.kind not in _SWITCH_KINDS:
            continue
        sx, sy = pt.position_mm[0] + dx, pt.position_mm[1]
        for lid in pt.links:
            target = pt_map.get(lid)
            if target is None:
                continue
            tx, ty = target.position_mm[0] + dx, target.position_mm[1]
            msp.add_line((sx, sy), (tx, ty), dxfattribs={"layer": "E-MEP-LIGHT"})

    # Circuit schedule table beside Sheet 06
    _, _, max_x, max_y = bbox
    tx, ty, row_h = dx + max_x + 480.0, max_y, 260.0
    msp.add_text("配电与水路回路表", height=170.0, dxfattribs={"layer": "A-ANNO", "insert": (tx, ty + 60.0)})
    msp.add_text("回路  系统    规格/线径     断路器       走法  点位", height=110.0, dxfattribs={"layer": "A-ANNO", "insert": (tx, ty - row_h)})
    for idx, cir in enumerate(mep.circuits, start=2):
        cnt = sum(1 for p in mep.points if p.circuit_id == cir.id)
        route_cn = "走顶" if cir.routing == "ceiling" else "走地"
        row_txt = f"{cir.id:<5} {cir.system:<7} {cir.wire_spec:<13} {cir.breaker_spec:<12} {route_cn}  {cnt:>2}"
        msp.add_text(row_txt, height=105.0, dxfattribs={"layer": "A-ANNO", "insert": (tx, ty - idx * row_h)})

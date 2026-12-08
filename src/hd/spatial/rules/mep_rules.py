"""Residential MEP construction-code audit rules (switches, sockets, heights, links, circuits)."""

from __future__ import annotations

import math

from shapely.geometry import Point, Polygon

from hd.schema import DiagnosticIssue, MepPoint
from hd.spatial.geom import door_swing_polygon
from hd.spatial.solver import ResolvedScene

_LIGHT_KINDS = {"light", "pendant", "downlight", "spot", "wall_lamp", "strip", "track", "linear"}
_SWITCH_KINDS = {"switch1", "switch2", "switch3", "dimmer"}
_SOCKET_KINDS = {"socket", "socket_usb", "socket_wp", "socket_16a", "socket_ac", "socket_hood", "socket_floor", "socket_ev"}


def _room_kind(name: str) -> str:
    rules = (
        (("卫", "浴", "厕"), "bath"),
        (("西厨", "水吧", "备餐"), "pantry"),
        (("主卧", "次卧", "卧室", "客卧", "儿童房", "老人房", "卧"), "bed"),
        (("客厅", "起居"), "living"),
        (("餐",), "dining"),
        (("书房", "茶室", "工作"), "study"),
        (("阳台", "露台", "花园"), "balcony"),
        (("玄关", "门厅", "走廊", "过道"), "hall"),
        (("衣帽", "储藏", "储物", "杂物"), "store"),
        (("井", "设备", "空调位"), "skip"),
    )
    if "厨" in name and not any(k in name for k in ("过道", "走廊")):
        return "kitchen"
    for tokens, kind in rules:
        if any(k in name for k in tokens):
            return kind
    return "other"


def _iss(
    code: str,
    sev: str,
    msg: str,
    fix: str,
    *,
    room: str | None = None,
    items: list[str] | None = None,
    actual: float | None = None,
    req: float | None = None,
) -> DiagnosticIssue:
    return DiagnosticIssue(
        code=code,
        severity="error" if sev == "error" else "warning",
        room=room,
        items=items or [],
        actual_mm=actual,
        required_mm=req,
        message=msg,
        fix_suggestions=[fix],
    )


def _check_switch_behind_door(
    scene: ResolvedScene,
    switches: list[MepPoint],
    rnames: dict[str, str],
) -> list[DiagnosticIssue]:
    out: list[DiagnosticIssue] = []
    wmap = {w.id: w for w in scene.active_walls}
    for op in scene.active_openings:
        if op.kind != "door" or op.wall_id not in wmap:
            continue
        swing_poly = door_swing_polygon(op, wmap[op.wall_id])
        if swing_poly is None:
            continue
        zone = swing_poly.buffer(40.0)
        for sw in switches:
            if zone.contains(Point(sw.position_mm[0], sw.position_mm[1])):
                out.append(
                    _iss(
                        "MEP_SWITCH_BEHIND_DOOR",
                        "error",
                        f"开关 '{sw.id}' 位于平开门 '{op.id}' 开启扇形门后区域",
                        f"将开关 '{sw.id}' 移至门 '{op.id}' 把手侧离门框 150~200mm 处（避开门扇扫掠区）",
                        room=rnames.get(sw.room_id, sw.room_id),
                        items=[sw.id, op.id],
                    )
                )
    return out


def _check_links_and_panels(
    pts: list[MepPoint],
    rnames: dict[str, str],
) -> list[DiagnosticIssue]:
    out: list[DiagnosticIssue] = []
    pt_map = {p.id: p for p in pts}
    switches = [p for p in pts if p.kind in _SWITCH_KINDS]
    lights = [p for p in pts if p.kind in _LIGHT_KINDS]

    if not any(p.kind == "panel" for p in pts):
        out.append(_iss("MEP_MISSING_PANEL", "warning", "全屋水电缺少强电箱（kind='panel'）", "在玄关或次要墙面补充强电箱点位（离地 1600~1800mm）"))
    if not any(p.kind == "weak_panel" for p in pts):
        out.append(_iss("MEP_MISSING_PANEL", "warning", "全屋水电缺少弱电箱（kind='weak_panel'）", "在玄关柜内或电视柜旁补充弱电箱点位（距强电箱 ≥300mm）"))

    controlled: set[str] = set()
    for sw in switches:
        rn = rnames.get(sw.room_id, sw.room_id)
        if not sw.links:
            out.append(_iss("MEP_SWITCH_NO_LINKS", "error", f"开关 '{sw.id}' 未关联任何灯具（links 为空）", f"在 '{sw.id}.links' 填入所控灯具/灯带 ID", room=rn, items=[sw.id]))
            continue
        for lid in sw.links:
            tgt = pt_map.get(lid)
            if tgt is None or tgt.kind not in _LIGHT_KINDS:
                out.append(_iss("MEP_SWITCH_NO_LINKS", "error", f"开关 '{sw.id}' 关联目标 '{lid}' 不存在或非灯具", f"修正 '{sw.id}.links'", room=rn, items=[sw.id, lid]))
                continue
            controlled.add(lid)
            dist = math.hypot(sw.position_mm[0] - tgt.position_mm[0], sw.position_mm[1] - tgt.position_mm[1])
            if dist > 8000.0 and sw.room_id != tgt.room_id:
                out.append(_iss("MEP_SWITCH_TOO_FAR", "warning", f"开关 '{sw.id}' 跨房控制 '{lid}' 距离 {dist / 1000.0:.1f}m（>8m）", "核对是否误关联远端灯具或改用就近双控", room=rn, items=[sw.id, lid], actual=round(dist, 1), req=8000.0))

    for lt in lights:
        if lt.id not in controlled:
            out.append(_iss("MEP_UNLINKED_LIGHT", "error", f"灯具/灯带 '{lt.id}'（{lt.kind}）没有开关控制", f"在门口开关 links 中加入 '{lt.id}'", room=rnames.get(lt.room_id, lt.room_id), items=[lt.id]))
    return out


def _check_room_points(scene: ResolvedScene, pts: list[MepPoint]) -> list[DiagnosticIssue]:
    out: list[DiagnosticIssue] = []
    for room in scene.rooms:
        area_m2 = Polygon(room.polygon).area / 1_000_000.0
        rk = _room_kind(room.name)
        if area_m2 < 1.5 or rk == "skip":
            continue
        rpts = [p for p in pts if p.room_id == room.id]
        r_lights = [p for p in rpts if p.kind in _LIGHT_KINDS]
        r_socks = [p for p in rpts if p.kind in _SOCKET_KINDS]
        r_items = [it for it in scene.items if it.room_id == room.id]

        for p in rpts:
            if p.kind in _SWITCH_KINDS and not (1100.0 <= p.z_mm <= 1450.0 or (rk == "bed" and 650.0 <= p.z_mm <= 1000.0)):
                out.append(_iss("MEP_HEIGHT_OUT_OF_RANGE", "warning", f"开关 '{p.id}' 离地 {round(p.z_mm)}mm（常规 1300，床头双控 650~1000）", f"调整 '{p.id}.z_mm' 至 1300（或床头 750）", room=room.name, items=[p.id], actual=p.z_mm, req=1300.0))
            if p.kind in {"socket", "socket_usb"} and 0.0 < p.z_mm < 200.0:
                out.append(_iss("MEP_HEIGHT_OUT_OF_RANGE", "warning", f"插座 '{p.id}' 离地 {round(p.z_mm)}mm 低于 200mm（易受潮/踢碰）", f"将 '{p.id}.z_mm' 提升至 300mm 以上", room=room.name, items=[p.id], actual=p.z_mm, req=300.0))
            if p.kind == "socket_ac" and not (1800.0 <= p.z_mm <= 2400.0):
                out.append(_iss("MEP_HEIGHT_OUT_OF_RANGE", "warning", f"挂机空调插座 '{p.id}' 离地 {round(p.z_mm)}mm（常规 2000~2200）", f"将 '{p.id}.z_mm' 调至 2100mm", room=room.name, items=[p.id], actual=p.z_mm, req=2100.0))
            if rk == "bath" and p.kind in {"socket", "socket_usb"}:
                out.append(_iss("MEP_BATH_NON_WATERPROOF_SOCKET", "error", f"卫生间 '{room.name}' 使用了非防水插座 '{p.id}'（{p.kind}）", f"将 '{p.id}.kind' 改为 'socket_wp'", room=room.name, items=[p.id]))

        if (rk != "store" or area_m2 >= 3.0) and not r_lights:
            out.append(_iss("MEP_ROOM_POINT_SHORTAGE", "warning", f"房间 '{room.name}' 缺少照明灯具点位", "补充主灯/筒灯并关联门口开关", room=room.name, items=[room.id]))
        if rk == "bath":
            if not any(p.kind == "socket_wp" for p in rpts):
                out.append(_iss("MEP_ROOM_POINT_SHORTAGE", "warning", f"卫生间 '{room.name}' 缺少防水插座", "在浴室柜旁/马桶侧补充 socket_wp", room=room.name, items=[room.id]))
            if any("马桶" in it.name or "toilet" in it.name.lower() for it in r_items) and not any(p.kind == "cold" for p in rpts):
                out.append(_iss("MEP_ROOM_POINT_SHORTAGE", "warning", f"卫生间 '{room.name}' 有马桶但缺少冷水点位", "在马桶后墙补充 cold 点位（离地 200~300mm）", room=room.name, items=[room.id]))
        if rk == "kitchen":
            if not any(p.kind == "socket_hood" for p in rpts):
                out.append(_iss("MEP_ROOM_POINT_SHORTAGE", "warning", f"厨房 '{room.name}' 缺少油烟机插座（socket_hood）", "在灶具上方补充 socket_hood（2150~2200mm）", room=room.name, items=[room.id]))
            if sum(1 for p in r_socks if p.kind != "socket_hood") < 4:
                out.append(_iss("MEP_ROOM_POINT_SHORTAGE", "warning", f"厨房 '{room.name}' 台面与冰箱插座不足 4 个", "沿操作台面补充至 ≥4 个插座", room=room.name, items=[room.id]))
        if rk == "bed":
            has_dbl = any(it.category == "bed" and it.size_mm[0] >= 1350.0 for it in r_items)
            if has_dbl and area_m2 >= 8.0 and not any(p.kind == "switch2" for p in rpts):
                out.append(_iss("MEP_ROOM_POINT_SHORTAGE", "warning", f"双人卧室 '{room.name}' 缺少门口+床头双控开关（switch2）", "将门口与床头主灯开关设为 switch2", room=room.name, items=[room.id]))
            if has_dbl and len(r_socks) < 2:
                out.append(_iss("MEP_ROOM_POINT_SHORTAGE", "warning", f"双人卧室 '{room.name}' 床头两侧插座不足 2 个", "在床两侧各布置至少 1 个五孔/USB插座", room=room.name, items=[room.id]))
        if rk == "living" and len(r_socks) < 4:
            out.append(_iss("MEP_ROOM_POINT_SHORTAGE", "warning", f"客厅 '{room.name}' 插座仅 {len(r_socks)} 个（常规 ≥4）", "补充电视墙与沙发两侧插座点位", room=room.name, items=[room.id]))
    return out


def check_mep_rules(scene: ResolvedScene) -> list[DiagnosticIssue]:
    """Validate structured VariantState.mep points against residential GB/construction conventions."""
    mep = scene.variant.mep
    if mep is None or not mep.points:
        return []
    rnames = {r.id: r.name for r in scene.rooms}
    switches = [p for p in mep.points if p.kind in _SWITCH_KINDS]
    return [
        *_check_links_and_panels(mep.points, rnames),
        *_check_switch_behind_door(scene, switches, rnames),
        *_check_room_points(scene, mep.points),
    ]

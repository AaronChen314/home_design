"""Cross-trade MEP & Chinese GB construction-code rules (GB 51348 / JGJ 242 / GB 55009 / GB 50327 / GB 50242 / GB 50015)."""

from __future__ import annotations

import math

from shapely.geometry import Point

from hd.schema import DiagnosticIssue, MepCircuit, MepPoint
from hd.spatial.geom import item_polygon
from hd.spatial.solver import ResolvedScene

_LIGHT_KINDS = {"light", "pendant", "downlight", "spot", "wall_lamp", "strip", "track", "linear"}
_SWITCH_KINDS = {"switch1", "switch2", "switch3", "dimmer"}
_SOCKET_KINDS = {"socket", "socket_usb", "socket_wp", "socket_16a", "socket_ac", "socket_hood", "socket_floor", "socket_ev"}
_WALL_ELEC_KINDS = _SWITCH_KINDS | (_SOCKET_KINDS - {"socket_hood", "socket_floor"})
_GAS_HAZARD_KINDS = _SWITCH_KINDS | _SOCKET_KINDS | {"panel", "weak_panel"}
_BLOCKING_CATS = {"cabinet", "wardrobe", "millwork", "storage", "vanity", "tv_unit", "bookcase", "fridge", "appliance"}
_BLOCKING_NAME_TOKENS = ("衣柜", "橱柜", "高柜", "餐边柜", "玄关柜", "鞋柜", "书柜", "浴室柜", "电视柜", "冰箱")
_WATER_FIXTURE_TOKENS = ("马桶", "坐便", "toilet", "水槽", "洗菜盆", "sink", "台盆", "洗脸盆", "浴室柜", "vanity", "洗衣机", "washer")
_WET_ROOM_TOKENS = ("厨", "卫", "浴", "厕")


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


def _dist2d(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _check_panel_spacing(pts: list[MepPoint], rnames: dict[str, str]) -> list[DiagnosticIssue]:
    out: list[DiagnosticIssue] = []
    panels = [p for p in pts if p.kind == "panel"]
    weaks = [p for p in pts if p.kind == "weak_panel"]
    for p in panels:
        for w in weaks:
            dist = _dist2d(p.position_mm, w.position_mm)
            if dist < 300.0:
                out.append(
                    _iss(
                        "MEP_PANEL_SPACING_TOO_CLOSE",
                        "error",
                        f"强电箱 '{p.id}' 与弱电箱 '{w.id}' 水平间距仅 {round(dist)}mm（GB 51348 要求 ≥300mm）",
                        f"[L1 国标安全强条] 依据 GB 51348/JGJ 242，保持强电箱 '{p.id}' 位置，将弱电箱 '{w.id}' 移至间距 ≥300mm 处以防电磁干扰",
                        room=rnames.get(w.room_id, w.room_id),
                        items=[p.id, w.id],
                        actual=round(dist, 1),
                        req=300.0,
                    )
                )
    return out


def _check_gas_safety(pts: list[MepPoint], rnames: dict[str, str]) -> list[DiagnosticIssue]:
    out: list[DiagnosticIssue] = []
    gases = [p for p in pts if p.kind == "gas"]
    elecs = [p for p in pts if p.kind in _GAS_HAZARD_KINDS]
    smokes = [p for p in pts if p.kind == "smoke"]
    smoke_rooms = {s.room_id for s in smokes}

    for g in gases:
        rn = rnames.get(g.room_id, g.room_id)
        for e in elecs:
            dist = _dist2d(g.position_mm, e.position_mm)
            if dist < 300.0:
                out.append(
                    _iss(
                        "MEP_GAS_ELECTRICAL_HAZARD",
                        "error",
                        f"强电点位 '{e.id}'（{e.kind}）距燃气点位 '{g.id}' 仅 {round(dist)}mm（GB 55009 要求 ≥300mm）",
                        f"[L1 国标安全强条] 依据 GB 55009/GB 50327，燃气点位 '{g.id}' 属 L0 不可动项，请将 '{e.id}' 移至水平净距 ≥300mm 外",
                        room=rn,
                        items=[g.id, e.id],
                        actual=round(dist, 1),
                        req=300.0,
                    )
                )
        if g.room_id not in smoke_rooms:
            out.append(
                _iss(
                    "MEP_GAS_MISSING_ALARM",
                    "warning",
                    f"房间 '{rn}' 存在燃气点位 '{g.id}' 但缺少可燃气体/烟感报警点位（kind='smoke'）",
                    f"[L1 国标安全强条] 依据 GB 55009，在 '{rn}' 燃气点位附近补充报警点位（kind='smoke'）",
                    room=rn,
                    items=[g.id],
                )
            )
    return out


def _check_hot_cold_pairs(pts: list[MepPoint], rnames: dict[str, str]) -> list[DiagnosticIssue]:
    out: list[DiagnosticIssue] = []
    hots = [p for p in pts if p.kind == "hot"]
    colds = [p for p in pts if p.kind == "cold"]
    for h in hots:
        same_room_colds = [c for c in colds if c.room_id == h.room_id]
        if not same_room_colds:
            continue
        nearest = min(same_room_colds, key=lambda c: _dist2d(h.position_mm, c.position_mm))
        dist = _dist2d(h.position_mm, nearest.position_mm)
        dz = abs(h.z_mm - nearest.z_mm)
        if dist < 600.0 and (dist < 120.0 or dist > 180.0 or dz > 10.0):
            rn = rnames.get(h.room_id, h.room_id)
            out.append(
                _iss(
                    "MEP_HOT_COLD_SPACING",
                    "warning",
                    f"冷热水口 '{h.id}'/'{nearest.id}' 间距 {round(dist)}mm、高差 {round(dz)}mm（GB 50242 建议 150±30mm 且高差 ≤10mm）",
                    f"[L2 功能规范] 依据 GB 50242，将 '{h.id}' 与 '{nearest.id}' 调为左热右冷、中心距 150mm 且标高一致",
                    room=rn,
                    items=[h.id, nearest.id],
                    actual=round(dist, 1),
                    req=150.0,
                )
            )
    return out


def _check_points_blocked_by_items(
    scene: ResolvedScene,
    pts: list[MepPoint],
    rnames: dict[str, str],
) -> list[DiagnosticIssue]:
    out: list[DiagnosticIssue] = []
    blockers = [
        it
        for it in scene.items
        if it.computed_transform is not None
        and (
            it.category in _BLOCKING_CATS
            or any(tok in it.name for tok in _BLOCKING_NAME_TOKENS)
        )
    ]
    blocker_polys = [(it, item_polygon(it)) for it in blockers]

    for p in pts:
        if p.kind not in _WALL_ELEC_KINDS:
            continue
        if p.label and ("柜内" in p.label or "内预留" in p.label):
            continue
        pt_geom = Point(p.position_mm[0], p.position_mm[1])
        for it, poly in blocker_polys:
            tf = it.computed_transform
            assert tf is not None
            z_min = tf.z_mm
            z_max = tf.z_mm + it.size_mm[2]
            if not (z_min <= p.z_mm < z_max - 20.0):
                continue
            if poly.covers(pt_geom):
                out.append(
                    _iss(
                        "MEP_POINT_BLOCKED_BY_ITEM",
                        "error",
                        f"墙面开关/插座 '{p.id}'（z={round(p.z_mm)}mm）被 '{it.name}'（{it.id}，z={round(z_min)}~{round(z_max)}mm）遮挡",
                        f"[L3 弹性让步] 依据 GB 50303/GB 50327，'{it.name}' 属 L2 木作/主设备，请将 '{p.id}' 移至柜体外侧或台面上方（≥{round(z_max + 150)}mm）；确需柜内预留请在 label 注明 '柜内预留'",
                        room=rnames.get(p.room_id, p.room_id),
                        items=[p.id, it.id],
                        actual=round(p.z_mm, 1),
                        req=round(z_max + 150.0, 1),
                    )
                )
                break
    return out


def _check_fixture_plumbing_proximity(
    scene: ResolvedScene,
    pts: list[MepPoint],
    rnames: dict[str, str],
) -> list[DiagnosticIssue]:
    out: list[DiagnosticIssue] = []
    water_pts = [p for p in pts if p.kind in {"cold", "water_in"}]
    for it in scene.items:
        if it.computed_transform is None:
            continue
        low = it.name.lower()
        if not any(tok in low for tok in _WATER_FIXTURE_TOKENS):
            continue
        room_waters = [p for p in water_pts if p.room_id == it.room_id]
        if not room_waters:
            continue
        poly = item_polygon(it)
        nearest_dist = min(poly.distance(Point(p.position_mm[0], p.position_mm[1])) for p in room_waters)
        if nearest_dist > 1000.0:
            rn = rnames.get(it.room_id, it.room_id)
            out.append(
                _iss(
                    "MEP_FIXTURE_PLUMBING_UNPAIRED",
                    "warning",
                    f"用水洁具 '{it.name}'（{it.id}）距同房最近给水点位达 {round(nearest_dist)}mm（>1000mm）",
                    f"[L2 功能规范] 依据 GB 50015，在 '{it.name}' 周边 1000mm 内就近布置冷水/进水点位，避免长距离明管或绕梁",
                    room=rn,
                    items=[it.id],
                    actual=round(nearest_dist, 1),
                    req=1000.0,
                )
            )
    return out


def _check_circuit_loads(
    pts: list[MepPoint],
    circuits: list[MepCircuit],
    rnames: dict[str, str],
) -> list[DiagnosticIssue]:
    out: list[DiagnosticIssue] = []
    cmap = {c.id: c for c in circuits}
    by_cid: dict[str, list[MepPoint]] = {}
    for p in pts:
        if p.circuit_id:
            by_cid.setdefault(p.circuit_id, []).append(p)

    for cid, cpts in by_cid.items():
        circ = cmap.get(cid)
        sys_kind = circ.system if circ else ("light" if cid.upper().startswith("L") else "power")
        if sys_kind == "light":
            lights = [p for p in cpts if p.kind in _LIGHT_KINDS]
            if len(lights) > 16:
                out.append(
                    _iss(
                        "MEP_CIRCUIT_OVERLOAD",
                        "warning",
                        f"照明回路 '{cid}' 挂载 {len(lights)} 盏灯具（超过家装国标建议上限 16 盏）",
                        f"[L1 国标安全强条] 依据 JGJ 242，将照明回路 '{cid}' 拆分为两路（BV 2.5mm² + C16 1P+N）",
                        items=[cid],
                        actual=float(len(lights)),
                        req=16.0,
                    )
                )
        elif sys_kind == "power":
            socks = [p for p in cpts if p.kind in _SOCKET_KINDS]
            if len(socks) > 12:
                out.append(
                    _iss(
                        "MEP_CIRCUIT_OVERLOAD",
                        "warning",
                        f"插座回路 '{cid}' 挂载 {len(socks)} 个插座（超过 JGJ 242 建议上限 12 点）",
                        f"[L1 国标安全强条] 依据 JGJ 242，将插座回路 '{cid}' 拆分为两路（配 30mA 漏保）",
                        items=[cid],
                        actual=float(len(socks)),
                        req=12.0,
                    )
                )
            wet_socks = [p for p in socks if any(tok in rnames.get(p.room_id, "") for tok in _WET_ROOM_TOKENS)]
            dry_socks = [p for p in socks if p not in wet_socks]
            if wet_socks and dry_socks:
                out.append(
                    _iss(
                        "MEP_CIRCUIT_OVERLOAD",
                        "warning",
                        f"插座回路 '{cid}' 混接厨卫插座（{len(wet_socks)} 点）与干区插座（{len(dry_socks)} 点）",
                        f"[L1 国标安全强条] 依据 JGJ 242/GB 51348，厨卫插座须独立分路（BV 4mm² + 30mA 漏保），严禁与客卧混接",
                        items=[cid],
                    )
                )
    return out


def check_mep_cross_trade_rules(scene: ResolvedScene) -> list[DiagnosticIssue]:
    """Validate cross-trade MEP safety, fixture pairing, item occlusion, and GB circuit rules."""
    mep = scene.variant.mep
    if mep is None or not mep.points:
        return []
    rnames = {r.id: r.name for r in scene.rooms}
    return [
        *_check_panel_spacing(mep.points, rnames),
        *_check_gas_safety(mep.points, rnames),
        *_check_hot_cold_pairs(mep.points, rnames),
        *_check_points_blocked_by_items(scene, mep.points, rnames),
        *_check_fixture_plumbing_proximity(scene, mep.points, rnames),
        *_check_circuit_loads(mep.points, mep.circuits, rnames),
    ]

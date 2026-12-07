"""Deterministic LOD-350 millimeter board-by-board cabinet compiler."""

from __future__ import annotations

from typing import Literal

from hd.millwork.spec import CabinetModuleSpec, ClearOpeningTag, CompiledMillwork, HardwareSummary, MillworkUnitSpec, PanelPart, PartRole, UpperTierSpec


def cut_dimensions_mm(part: PanelPart) -> tuple[float, float, float]:
    """Return `(length_mm, width_mm, thick_mm)` ordered by `grain_axis` and thinnest axis."""
    sx, sy, sz = part.size_mm
    if part.cyl_axis in {"Z", "X"}:
        return (round(sz, 1), round(sx, 1), round(sy, 1)) if part.cyl_axis == "Z" else (round(sx, 1), round(sy, 1), round(sz, 1))
    axes = [("X", sx), ("Y", sy), ("Z", sz)]
    t_idx = min(range(3), key=lambda i: (axes[i][1], 1 if axes[i][0] == part.grain_axis else 0))
    (a0, d0), (a1, d1) = [axes[i] for i in range(3) if i != t_idx]
    length, width = (d0, d1) if a0 == part.grain_axis else (d1, d0) if a1 == part.grain_axis else (max(d0, d1), min(d0, d1))
    return (round(length, 1), round(width, 1), round(axes[t_idx][1], 1))


def _box(
    code: str, name: str, module_id: str, role: PartRole, material: str,
    x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, *,
    layer_group: Literal["carcass", "fronts"] = "carcass",
    grain_axis: Literal["X", "Y", "Z", "NONE"] = "Z",
    edge_band: str = "", include_in_cutlist: bool = True,
) -> PanelPart:
    if x1 - x0 <= 0.5 or y1 - y0 <= 0.5 or z1 - z0 <= 0.5:
        raise ValueError(f"Degenerate board '{code}' ({name}): X=[{x0:.1f},{x1:.1f}] Y=[{y0:.1f},{y1:.1f}] Z=[{z0:.1f},{z1:.1f}]")
    return PanelPart(
        code=code, name=name, module_id=module_id, role=role, layer_group=layer_group, material=material,
        grain_axis=grain_axis, center_mm=(round((x0 + x1) / 2.0, 2), round((y0 + y1) / 2.0, 2), round((z0 + z1) / 2.0, 2)),
        size_mm=(round(x1 - x0, 2), round(y1 - y0, 2), round(z1 - z0, 2)), edge_band=edge_band, include_in_cutlist=include_in_cutlist,
    )


def _cyl(
    code: str, name: str, module_id: str, role: PartRole, material: str,
    cx: float, cy: float, cz: float, sx: float, sy: float, sz: float, axis: Literal["Z", "X"], *,
    layer_group: Literal["carcass", "fronts"] = "carcass", include_in_cutlist: bool = True,
) -> PanelPart:
    return PanelPart(
        code=code, name=name, module_id=module_id, role=role, layer_group=layer_group, material=material,
        grain_axis=axis, center_mm=(round(cx, 2), round(cy, 2), round(cz, 2)),
        size_mm=(round(sx, 2), round(sy, 2), round(sz, 2)), cyl_axis=axis, include_in_cutlist=include_in_cutlist,
    )


def _resolve_module_spans(spec: MillworkUnitSpec) -> list[tuple[str, float, float]]:
    w_all, n_mod = spec.overall_mm[0], len(spec.modules)
    if spec.wrap.style == "pilaster_round":
        outer_m, inner_g = spec.wrap.pilaster_diam_mm, (spec.wrap.shared_inner_pilaster_diam_mm if n_mod > 1 else 0.0)
    elif spec.wrap.style == "miter_frame":
        outer_m, inner_g = spec.wrap.frame_thick_mm, (spec.wrap.frame_thick_mm if n_mod > 1 else 0.0)
    else:
        outer_m, inner_g = spec.wrap.wall_scribe_mm, 0.0

    usable_w = (w_all - 2.0 * outer_m) - max(0, n_mod - 1) * inner_g
    fixed_sum = sum(m.width_mm for m in spec.modules if m.width_mm is not None)
    n_flex = sum(1 for m in spec.modules if m.width_mm is None)
    if fixed_sum > usable_w + 1e-3:
        raise ValueError(f"Unit '{spec.unit_id}': fixed module widths ({fixed_sum:.1f}mm) exceed usable width ({usable_w:.1f}mm)")
    if n_flex > 0:
        flex_w = (usable_w - fixed_sum) / n_flex
        if flex_w < 200.0:
            raise ValueError(f"Unit '{spec.unit_id}': flex module width ({flex_w:.1f}mm) < 200mm")
        widths = [m.width_mm if m.width_mm is not None else flex_w for m in spec.modules]
    else:
        widths = [float(m.width_mm) for m in spec.modules if m.width_mm is not None]

    cx = -(sum(widths) + max(0, n_mod - 1) * inner_g) / 2.0
    spans: list[tuple[str, float, float]] = []
    for idx, mod in enumerate(spec.modules):
        spans.append((mod.id, round(cx, 2), round(cx + widths[idx], 2)))
        cx += widths[idx] + inner_g
    return spans


def _compile_lower_zone(
    spec: MillworkUnitSpec, mod: CabinetModuleSpec, mx0: float, mx1: float,
    parts: list[PanelPart], openings: list[ClearOpeningTag], mep_points: list[dict[str, object]],
) -> tuple[float, int]:
    d_all, ct, bt, bv, toe_h = spec.overall_mm[1], spec.carcass_thick_mm, spec.back_thick_mm, spec.back_void_mm, spec.toe_kick_mm
    ix0, ix1 = mx0 + ct, mx1 - ct
    y_back, y_in_back, y_front = -d_all / 2.0 + bv, -d_all / 2.0 + bv + bt, d_all / 2.0 - 22.0
    if mod.lower.height_mm <= toe_h + 2.0 * ct + 60.0:
        parts.append(_box(f"{mod.id}-BOT", "底板", mod.id, "carcass", mod.carcass_finish, ix0, ix1, y_in_back, y_front, toe_h, toe_h + ct, grain_axis="X", edge_band="1L"))
        return toe_h + ct, 0

    z_base_top, z_ledge_top = mod.lower.height_mm, mod.lower.height_mm + mod.lower.ledge_thick_mm
    z_bot_in, z_top_in = toe_h + ct, z_base_top - ct
    parts.append(_box(f"{mod.id}-BK-L", "底柜9mm背板", mod.id, "back_panel", mod.carcass_finish, ix0, ix1, y_back, y_in_back, toe_h, z_base_top))
    parts.append(_box(f"{mod.id}-BOT", "底柜底板", mod.id, "carcass", mod.carcass_finish, ix0, ix1, y_in_back, y_front, toe_h, z_bot_in, grain_axis="X", edge_band="1L"))
    parts.append(_box(f"{mod.id}-BTOP", "底柜顶拉板", mod.id, "carcass", mod.carcass_finish, ix0, ix1, y_in_back, y_front, z_top_in, z_base_top, grain_axis="X", edge_band="1L"))
    parts.append(_box(f"{mod.id}-LDG", "腰线牛鼻台面", mod.id, "ledge", mod.lower.ledge_finish, ix0, ix1, -d_all / 2.0, d_all / 2.0 + mod.lower.ledge_overhang_mm, z_base_top, z_ledge_top, grain_axis="X", edge_band="1L2W"))

    x_mid = (ix0 + ix1) / 2.0
    if mod.lower.door_count >= 4:
        parts.append(_box(f"{mod.id}-MID", "底柜中立板", mod.id, "carcass", mod.carcass_finish, x_mid - ct / 2.0, x_mid + ct / 2.0, y_in_back, y_front, z_bot_in, z_top_in, edge_band="1L"))
        bays = [(ix0, x_mid - ct / 2.0), (x_mid + ct / 2.0, ix1)]
    else:
        bays = [(ix0, ix1)]

    pins, n_sh = 0, mod.lower.internal_shelves
    for b_i, (bx0, bx1) in enumerate(bays):
        comp_h = (z_top_in - z_bot_in - n_sh * ct) / (n_sh + 1)
        for s_i in range(n_sh):
            sz0 = z_bot_in + (s_i + 1) * comp_h + s_i * ct
            parts.append(_box(f"{mod.id}-LSH{b_i + 1}_{s_i + 1}", "底柜活动层板", mod.id, "shelf", mod.carcass_finish, bx0, bx1, y_in_back, y_front - 23.0, sz0, sz0 + ct, grain_axis="X", edge_band="1L"))
            pins += 4
        for c_i in range(n_sh + 1):
            cz0 = z_bot_in + c_i * (comp_h + ct)
            openings.append(ClearOpeningTag(module_id=mod.id, label=f"底柜净空{b_i + 1}-{c_i + 1}", zone="lower", x0_mm=round(bx0, 1), x1_mm=round(bx1, 1), z0_mm=round(cz0, 1), z1_mm=round(cz0 + comp_h, 1)))

    pw = min(190.0, bays[-1][1] - bays[-1][0] - 24.0)
    pwr = _box(f"{mod.id}-PWR", "24V恒压LED变压器", mod.id, "power_box", "dark_metal", ix1 - 12.0 - pw, ix1 - 12.0, y_in_back + 6.0, y_in_back + 68.0, z_top_in - 32.0, z_top_in, grain_axis="X", include_in_cutlist=False)
    parts.append(pwr)
    mep_points.append({"kind": "220V_LED_DRIVER", "module_id": mod.id, "x_mm": pwr.center_mm[0], "y_mm": pwr.center_mm[1], "z_mm": pwr.center_mm[2], "label": "24V恒压变压器检修位(接220V预留线)"})

    if mod.lower.door_style != "none":
        gap, cnt = spec.door_gap_mm, mod.lower.door_count
        dw, zd0, zd1 = ((mx1 - mx0) - (cnt + 1) * gap) / cnt, toe_h + gap, z_base_top - gap
        hz_pair = (max(z_bot_in + 26.0, zd0 + 95.0), min(z_top_in - 26.0, zd1 - 95.0))
        for k in range(cnt):
            dx0, dx1 = mx0 + gap + k * (dw + gap), mx0 + gap + k * (dw + gap) + dw
            hx0, hx1 = (ix0, ix0 + 16.0) if (cnt == 1 or k == 0) else (ix1 - 16.0, ix1) if k == cnt - 1 else (x_mid - ct / 2.0 - 16.0, x_mid - ct / 2.0) if (cnt >= 4 and k < cnt // 2) else (x_mid + ct / 2.0, x_mid + ct / 2.0 + 16.0)
            for h_i, hz in enumerate(hz_pair):
                parts.append(_box(f"{mod.id}-HNG{k + 1}_{h_i + 1}", "35mm阻尼铰链", mod.id, "hinge_hw", "brass", hx0, hx1, y_front - 60.0, y_front - 2.0, hz - 21.0, hz + 21.0, include_in_cutlist=False))

            d_mat = "walnut" if (mod.lower.door_style == "fluted_mixed" and cnt >= 4 and k in {0, cnt - 1}) else "door"
            if mod.lower.door_style in {"fluted_champagne", "fluted_mixed"}:
                parts.append(_box(f"{mod.id}-DR{k + 1}", f"格栅门基板{k + 1}", mod.id, "door_front", d_mat, dx0, dx1, d_all / 2.0 - 20.0, d_all / 2.0 - 6.0, zd0, zd1, layer_group="fronts", edge_band="4S"))
                parts.append(_box(f"{mod.id}-DRT{k + 1}", "门上横档", mod.id, "door_front", d_mat, dx0, dx1, d_all / 2.0 - 6.0, d_all / 2.0, zd1 - 22.0, zd1, layer_group="fronts", grain_axis="X", include_in_cutlist=False))
                parts.append(_box(f"{mod.id}-DRB{k + 1}", "门下横档", mod.id, "door_front", d_mat, dx0, dx1, d_all / 2.0 - 6.0, d_all / 2.0, zd0, zd0 + 22.0, layer_group="fronts", grain_axis="X", include_in_cutlist=False))
                n_fl = max(4, round((dw - 8.0) / 22.0))
                pitch = (dw - 8.0) / n_fl
                fd, fh = min(12.0, pitch * 0.56), max(40.0, (zd1 - zd0) - 44.0)
                for f_i in range(n_fl):
                    parts.append(_cyl(f"{mod.id}-FLT{k + 1}_{f_i + 1}", "半圆格栅条", mod.id, "flute_slat", d_mat, dx0 + 4.0 + (f_i + 0.5) * pitch, d_all / 2.0 - 6.0, (zd0 + zd1) / 2.0, fd, fd, fh, "Z", layer_group="fronts", include_in_cutlist=False))
            else:
                parts.append(_box(f"{mod.id}-DR{k + 1}", f"平开门板{k + 1}", mod.id, "door_front", d_mat, dx0, dx1, d_all / 2.0 - 20.0, d_all / 2.0 - 2.0, zd0, zd1, layer_group="fronts", edge_band="4S"))
            px_c = (dx1 - 26.0) if (cnt == 1 or k % 2 == 0) else (dx0 + 26.0)
            parts.append(_box(f"{mod.id}-PUL{k + 1}", "黄铜极简扣手", mod.id, "brass_rail", "brass", px_c - 18.0, px_c + 18.0, d_all / 2.0, d_all / 2.0 + 12.0, zd1 - 10.0, zd1 - 2.0, layer_group="fronts", grain_axis="X", include_in_cutlist=False))
    return z_ledge_top, pins


def _compile_upper_zone(
    spec: MillworkUnitSpec, mod: CabinetModuleSpec, mx0: float, mx1: float,
    z_up_bot: float, z_up_top: float, parts: list[PanelPart], openings: list[ClearOpeningTag],
) -> int:
    d_all, ct, bt, bv = spec.overall_mm[1], spec.carcass_thick_mm, spec.back_thick_mm, spec.back_void_mm
    ix0, ix1, z_ceil_bot = mx0 + ct, mx1 - ct, z_up_top - ct
    y_back, y_in_back, y_front = -d_all / 2.0 + bv, -d_all / 2.0 + bv + bt, d_all / 2.0 - 22.0
    parts.append(_box(f"{mod.id}-BK-U", "展示区9mm背板", mod.id, "back_panel", mod.upper.back_finish, ix0, ix1, y_back, y_in_back, z_up_bot, z_up_top))
    parts.append(_box(f"{mod.id}-TOP", "上柜顶板", mod.id, "carcass", mod.carcass_finish, ix0, ix1, y_in_back, y_front, z_ceil_bot, z_up_top, grain_axis="X", edge_band="1L"))
    parts.append(_box(f"{mod.id}-VAL", "顶部挡光眉板", mod.id, "wrap_trim", mod.carcass_finish, ix0, ix1, y_front, d_all / 2.0, z_up_top - mod.upper.top_valance_mm, z_up_top, grain_axis="X", edge_band="1L"))
    y_tled = y_front - mod.upper.led_front_offset_mm
    parts.append(_box(f"{mod.id}-LED-T", "顶板暗藏LED铝槽", mod.id, "led_channel", "led_warm", ix0 + 12.0, ix1 - 12.0, y_tled - 6.0, y_tled + 6.0, z_ceil_bot - 8.0, z_ceil_bot, grain_axis="X", include_in_cutlist=False))

    tiers = list(mod.upper.tiers) if mod.upper.tiers else [UpperTierSpec() for _ in range(5)]
    n_t, sh_t = len(tiers), (12.0 if mod.upper.shelf_style == "glass_brass_rail" else mod.upper.shelf_thick_mm)
    avail_h = (z_ceil_bot - z_up_bot) - max(0, n_t - 1) * sh_t
    fixed_h = sum(t.height_mm for t in tiers if t.height_mm is not None)
    n_flx = sum(1 for t in tiers if t.height_mm is None)
    if fixed_h > avail_h + 1e-3 or (n_flx > 0 and (avail_h - fixed_h) / n_flx < 80.0) or avail_h < n_t * 80.0:
        raise ValueError(f"Unit '{spec.unit_id}' module '{mod.id}': invalid upper tier heights in avail_h={avail_h:.1f}mm")
    tier_hs = [(t.height_mm if t.height_mm is not None else (avail_h - fixed_h) / n_flx) for t in tiers] if n_flx > 0 else [float(t.height_mm) * (avail_h / fixed_h) for t in tiers if t.height_mm is not None]

    pins, cz, y_up_f = 0, z_up_bot, y_front - 4.0
    for t_i, tier in enumerate(tiers):
        tz0, tz1 = cz, cz + tier_hs[t_i]
        if len(tier.sub_ratios) >= 2:
            if any(r <= 0 for r in tier.sub_ratios):
                raise ValueError(f"Module '{mod.id}' tier {t_i + 1}: sub_ratios must be positive")
            r_sum, n_div = sum(tier.sub_ratios), len(tier.sub_ratios) - 1
            clear_w, sx_cur = (ix1 - ix0) - n_div * ct, ix0
            for s_i, rat in enumerate(tier.sub_ratios):
                cw = clear_w * (rat / r_sum)
                openings.append(ClearOpeningTag(module_id=mod.id, label=f"博古格{t_i + 1}-{s_i + 1}", zone="upper", x0_mm=round(sx_cur, 1), x1_mm=round(sx_cur + cw, 1), z0_mm=round(tz0, 1), z1_mm=round(tz1, 1)))
                if s_i < n_div:
                    parts.append(_box(f"{mod.id}-DIV{t_i + 1}_{s_i + 1}", f"多宝格立隔板{t_i + 1}-{s_i + 1}", mod.id, "divider", mod.carcass_finish, sx_cur + cw, sx_cur + cw + ct, y_in_back, y_up_f - 4.0, tz0, tz1, edge_band="1L"))
                sx_cur += cw + ct
        else:
            openings.append(ClearOpeningTag(module_id=mod.id, label=f"展示层{t_i + 1}", zone="upper", x0_mm=round(ix0, 1), x1_mm=round(ix1, 1), z0_mm=round(tz0, 1), z1_mm=round(tz1, 1)))

        if t_i < n_t - 1:
            sz0, sz1 = tz1, tz1 + sh_t
            pins += 4
            if mod.upper.shelf_style == "glass_brass_rail":
                parts.append(_box(f"{mod.id}-GSH{t_i + 1}", f"12mm超白玻层板{t_i + 1}", mod.id, "glass_shelf", "glass", ix0, ix1, y_in_back + 14.0, y_up_f, sz0, sz1, grain_axis="NONE"))
                for r_i, rz in enumerate((20.0, 38.0)):
                    parts.append(_cyl(f"{mod.id}-BRL{t_i + 1}_{r_i + 1}", "黄铜双道护栏杆", mod.id, "brass_rail", "brass", (ix0 + ix1) / 2.0, y_up_f - 14.0, sz1 + rz, ix1 - ix0 - 12.0, 6.0, 6.0, "X", include_in_cutlist=False))
                for p_i, pf in enumerate((0.08, 0.36, 0.64, 0.92)):
                    parts.append(_cyl(f"{mod.id}-BPS{t_i + 1}_{p_i + 1}", "黄铜护栏立柱", mod.id, "brass_rail", "brass", ix0 + (ix1 - ix0) * pf, y_up_f - 14.0, sz1 + 21.0, 6.0, 6.0, 42.0, "Z", include_in_cutlist=False))
                parts.append(_box(f"{mod.id}-GLED{t_i + 1}", "玻璃背洗光LED灯带", mod.id, "led_channel", "led_warm", ix0 + 12.0, ix1 - 12.0, y_in_back + 2.0, y_in_back + 12.0, sz0 + 2.0, sz1 - 2.0, grain_axis="X", include_in_cutlist=False))
            else:
                parts.append(_box(f"{mod.id}-USH{t_i + 1}", f"开放格木层板{t_i + 1}", mod.id, "shelf", mod.carcass_finish, ix0, ix1, y_in_back, y_up_f, sz0, sz1, grain_axis="X", edge_band="1L"))
                y_sl = y_up_f - mod.upper.led_front_offset_mm
                parts.append(_box(f"{mod.id}-ULED{t_i + 1}", f"层板底嵌LED灯带{t_i + 1}", mod.id, "led_channel", "led_warm", ix0 + 12.0, ix1 - 12.0, y_sl - 6.0, y_sl + 6.0, sz0 - 8.0, sz0, grain_axis="X", include_in_cutlist=False))
            cz = sz1
    return pins


def _summarize_hardware(parts: list[PanelPart], shelf_pins: int) -> HardwareSummary:
    b18 = b25 = bk9 = door = glass = edge_m = 0.0
    for p in (pt for pt in parts if pt.include_in_cutlist):
        l_mm, w_mm, t_mm = cut_dimensions_mm(p)
        area = (l_mm * w_mm) / 1_000_000.0
        if p.role == "glass_shelf" or p.material == "glass":
            glass += area
        elif p.role == "door_front":
            door += area
        elif p.role == "back_panel" or t_mm <= 12.0:
            bk9 += area
        elif t_mm <= 21.5:
            b18 += area
        else:
            b25 += area
        edge_m += (l_mm if p.edge_band == "1L" else 2.0 * l_mm if p.edge_band == "2L" else (l_mm + 2.0 * w_mm) if p.edge_band == "1L2W" else 2.0 * (l_mm + w_mm) if p.edge_band == "4S" else 0.0) / 1000.0
    return HardwareSummary(
        board_18mm_m2=round(b18, 3), board_25mm_m2=round(b25, 3), back_9mm_m2=round(bk9, 3),
        door_front_m2=round(door, 3), glass_shelf_m2=round(glass, 3), edge_banding_m=round(edge_m, 2),
        soft_close_hinges=sum(1 for p in parts if p.role == "hinge_hw"), shelf_pins=shelf_pins,
        led_strip_m=round(sum(p.size_mm[0] for p in parts if p.role == "led_channel") / 1000.0, 2),
        led_drivers_24v=sum(1 for p in parts if p.role == "power_box"),
    )


def compile_millwork_unit(spec: MillworkUnitSpec) -> CompiledMillwork:
    """Compile a declarative `MillworkUnitSpec` into exact LOD-350 3D boards, hardware, and clear openings."""
    w_all, d_all, h_all = spec.overall_mm
    if w_all < 300.0 or d_all < 180.0 or h_all < 400.0:
        raise ValueError(f"Unit '{spec.unit_id}': invalid overall_mm={spec.overall_mm}")
    ct, bv, toe_h, top_s = spec.carcass_thick_mm, spec.back_void_mm, spec.toe_kick_mm, max(18.0, spec.wrap.top_scribe_mm)
    spans = _resolve_module_spans(spec)
    parts: list[PanelPart] = []
    openings: list[ClearOpeningTag] = []
    mep_points: list[dict[str, object]] = []

    if spec.wrap.style == "pilaster_round":
        pd, ipd = spec.wrap.pilaster_diam_mm, spec.wrap.shared_inner_pilaster_diam_mm
        for tag, px, cx0, cx1 in (("L", -w_all / 2.0 + pd / 2.0, -w_all / 2.0, -w_all / 2.0 + ct), ("R", w_all / 2.0 - pd / 2.0, w_all / 2.0 - ct, w_all / 2.0)):
            parts.append(_cyl(f"WRP-PIL-{tag}", f"外包半圆罗马立柱({tag})", "WRAP", "wrap_pilaster", spec.wrap.finish, px, d_all / 2.0 - pd / 2.0 + 6.0, h_all / 2.0, pd, pd, h_all, "Z"))
            parts.append(_box(f"WRP-CHK-{tag}", f"外见光侧封护板({tag})", "WRAP", "wrap_trim", spec.wrap.finish, cx0, cx1, -d_all / 2.0, d_all / 2.0 - pd / 2.0, 0.0, h_all, edge_band="1L"))
        for idx in range(len(spans) - 1):
            ix_mid = (spans[idx][2] + spans[idx + 1][1]) / 2.0
            parts.append(_cyl(f"WRP-IPIL-{idx + 1}", f"联柜共享半圆立柱{idx + 1}", "WRAP", "wrap_pilaster", spec.wrap.finish, ix_mid, d_all / 2.0 - ipd / 2.0 + 6.0, h_all / 2.0, ipd, ipd, h_all, "Z"))
    elif spec.wrap.style == "miter_frame":
        ft = spec.wrap.frame_thick_mm
        parts.append(_box("WRP-FRM-L", "外包见光左侧板", "WRAP", "wrap_trim", spec.wrap.finish, -w_all / 2.0, -w_all / 2.0 + ft, -d_all / 2.0, d_all / 2.0, 0.0, h_all, edge_band="1L"))
        parts.append(_box("WRP-FRM-R", "外包见光右侧板", "WRAP", "wrap_trim", spec.wrap.finish, w_all / 2.0 - ft, w_all / 2.0, -d_all / 2.0, d_all / 2.0, 0.0, h_all, edge_band="1L"))

    total_pins, z_carc_top, y_back, y_front, y_toe_f = 0, h_all - top_s, -d_all / 2.0 + bv, d_all / 2.0 - 22.0, d_all / 2.0 - spec.toe_recess_mm
    for mod, (_, mx0, mx1) in zip(spec.modules, spans):
        parts.append(_box(f"{mod.id}-TOP-SCR", "顶部收口封板", mod.id, "wrap_trim", spec.wrap.finish, mx0, mx1, d_all / 2.0 - ct, d_all / 2.0, z_carc_top, h_all, grain_axis="X", edge_band="1L"))
        parts.append(_box(f"{mod.id}-TOE-F", "内退黄铜踢脚面板", mod.id, "toe_kick", spec.toe_finish, mx0, mx1, y_toe_f - ct, y_toe_f, 0.0, toe_h, grain_axis="X", edge_band="1L"))
        parts.append(_box(f"{mod.id}-TOE-B", "底座后承重拉梁", mod.id, "toe_kick", mod.carcass_finish, mx0, mx1, y_back, y_back + ct, 0.0, toe_h, grain_axis="X"))
        if (y_toe_f - ct) - (y_back + ct) >= 40.0:
            parts.append(_box(f"{mod.id}-TOE-RL", "底座左纵撑", mod.id, "toe_kick", mod.carcass_finish, mx0, mx0 + ct, y_back + ct, y_toe_f - ct, 0.0, toe_h, grain_axis="Y"))
            parts.append(_box(f"{mod.id}-TOE-RR", "底座右纵撑", mod.id, "toe_kick", mod.carcass_finish, mx1 - ct, mx1, y_back + ct, y_toe_f - ct, 0.0, toe_h, grain_axis="Y"))
        parts.append(_box(f"{mod.id}-SID-L", "左18mm柜体立板", mod.id, "carcass", mod.carcass_finish, mx0, mx0 + ct, y_back, y_front, toe_h, z_carc_top, edge_band="1L"))
        parts.append(_box(f"{mod.id}-SID-R", "右18mm柜体立板", mod.id, "carcass", mod.carcass_finish, mx1 - ct, mx1, y_back, y_front, toe_h, z_carc_top, edge_band="1L"))
        z_up_bot, l_pins = _compile_lower_zone(spec, mod, mx0, mx1, parts, openings, mep_points)
        total_pins += l_pins + _compile_upper_zone(spec, mod, mx0, mx1, z_up_bot, z_carc_top, parts, openings)

    return CompiledMillwork(spec=spec, module_spans_x_mm=spans, parts=parts, clear_openings=openings, mep_points=mep_points, hardware=_summarize_hardware(parts, total_pins))

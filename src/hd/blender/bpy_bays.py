"""Pure Blender (`bpy`) declarative `MillworkBaySpec` stacked compartment 3D builder.

ONLY imports Python stdlib; NEVER imports `hd` or third-party `.venv` packages.
"""

from __future__ import annotations

WET_ROOM_HINTS = ("kit", "bath", "laundry", "pet", "din", "厨", "卫", "洗", "餐")


def _resolve_bay_heights(bays: list[dict[str, object]], avail_h: float) -> list[float]:
    default_by_kind = {
        "base_doors": 0.76,
        "drawers": 0.72,
        "open_niche": 0.54,
        "appliance_slot": 0.58,
        "upper_doors": 0.72,
        "mirror_cabinet": 0.90,
    }
    raw: list[float | None] = [
        (float(b["height_mm"]) / 1000.0) if b.get("height_mm") is not None else None  # type: ignore[arg-type]
        for b in bays
    ]
    known_sum = sum(v for v in raw if v is not None)
    n_none = sum(1 for v in raw if v is None)
    rem = avail_h - known_sum
    out: list[float] = []
    for idx, val in enumerate(raw):
        if val is not None:
            out.append(max(0.10, val))
        elif rem > 0.14 * n_none:
            out.append(rem / n_none)
        else:
            kind = str(bays[idx].get("kind") or "base_doors")
            out.append(default_by_kind.get(kind, 0.55))
    total = sum(out)
    if total > 1e-4 and (total > avail_h + 0.004 or (n_none > 0 and abs(total - avail_h) > 0.004)):
        scale = avail_h / total
        out = [max(0.08, v * scale) for v in out]
    return out


def _build_niche_bay(
    part, cyl, sub, idx: int, bay: dict[str, object], w: float, bay_d: float, ly_off: float, y_back: float, z0: float, bay_h: float
) -> None:
    app = str(bay.get("appliance") or "")
    backlit = bool(bay.get("backlit", False))
    stone_bs = bool(bay.get("stone_backsplash", False))
    for sgn, stag in ((-1.0, "L"), (1.0, "R")):
        part(f"BayNicheSide{stag}_{idx}", sgn * (w / 2.0 - 0.011), ly_off, z0 + bay_h / 2.0, 0.022, bay_d, bay_h, "walnut")
        part(f"BayNicheLiner{stag}_{idx}", sgn * (w / 2.0 - 0.025), ly_off - 0.004, z0 + bay_h / 2.0, 0.008, max(0.04, bay_d - 0.012), max(0.06, bay_h - 0.036), "door")
    deck_mk = "jade_marble" if stone_bs else "walnut"
    part(f"BayNicheBot_{idx}", 0.0, ly_off, z0 + 0.010, max(0.06, w - 0.044), bay_d, 0.020, deck_mk)
    part(f"BayNicheTop_{idx}", 0.0, ly_off, z0 + bay_h - 0.010, max(0.06, w - 0.044), bay_d, 0.020, "walnut")
    back_mk = ("jade_lit" if backlit else "jade_marble") if stone_bs else "walnut"
    part(f"BayNicheBack_{idx}", 0.0, y_back + 0.012, z0 + bay_h / 2.0, max(0.06, w - 0.044), 0.018, max(0.06, bay_h - 0.020), back_mk)
    if backlit:
        part(f"BayNicheLED_{idx}", 0.0, ly_off + bay_d * 0.20, z0 + bay_h - 0.022, max(0.06, w - 0.08), 0.014, 0.007, "led_warm")

    z_rest, clear_h = z0 + 0.020, bay_h - 0.044
    if app == "coffee" and clear_h >= 0.20:
        cx_cf = -w * 0.16 if w >= 0.80 else 0.0
        cw_m, cd_m, ch_m = min(0.26, w * 0.42), min(0.30, bay_d * 0.72), min(0.33, clear_h * 0.82)
        if not sub(f"BayCoffee_{idx}", "om_coffee_maker", cx_cf, ly_off + 0.01, z_rest, cw_m, cd_m, ch_m):
            part(f"BayCfBody_{idx}", cx_cf, ly_off - 0.02, z_rest + ch_m / 2.0, cw_m, cd_m * 0.75, ch_m, "dark_metal")
            part(f"BayCfTray_{idx}", cx_cf, ly_off + cd_m * 0.28, z_rest + 0.012, cw_m * 0.92, cd_m * 0.34, 0.022, "brass")
            cyl(f"BayCfGroup_{idx}", cx_cf, ly_off + cd_m * 0.22, z_rest + ch_m * 0.62, 0.028, 0.055, "brass")
            cyl(f"BayCfCup_{idx}", cx_cf, ly_off + cd_m * 0.24, z_rest + 0.052, 0.024, 0.056, "ceramic")
        if w >= 0.85 and not sub(f"BayNicheVs_{idx}", "om_vase_a", w * 0.24, ly_off, z_rest, 0.12, 0.12, min(0.20, clear_h * 0.65)):
            cyl(f"BayNicheJar_{idx}", w * 0.24, ly_off, z_rest + 0.08, 0.044, 0.16, "ceramic")
    elif clear_h >= 0.18 and w >= 0.28:
        bh = min(0.21, clear_h * 0.72)
        ok_bk = sub(f"BayBk_{idx}", "om_books_set_a" if idx % 2 == 0 else "om_books_set_b", -w * 0.18, ly_off, z_rest, min(0.24, w * 0.38), min(0.18, bay_d * 0.60), bh)
        sub(f"BayVs_{idx}", "om_vase_a" if idx % 2 == 0 else "om_vase_b", w * 0.20, ly_off, z_rest, 0.12, 0.12, bh * 0.88)
        if not ok_bk:
            for bi, bsc in enumerate((0.92, 1.0, 0.86)):
                part(f"BayBkP_{idx}_{bi}", -w * 0.20 + bi * 0.028, ly_off, z_rest + bh * bsc / 2.0, 0.025, min(0.17, bay_d * 0.58), bh * bsc, "fabric_white" if bi % 2 == 0 else "door")
            cyl(f"BayVaseP_{idx}", w * 0.20, ly_off, z_rest + bh * 0.42, 0.046, bh * 0.84, "ceramic")


def _build_appliance_bay(
    part, cyl, sub, idx: int, app: str, w: float, bay_d: float, ly_off: float, y_front: float, z0: float, bay_h: float
) -> None:
    part(f"BayAppHousing_{idx}", 0.0, ly_off - 0.012, z0 + bay_h / 2.0, w, max(0.05, bay_d - 0.024), bay_h, "dark_metal")
    for sgn, stag in ((-1.0, "L"), (1.0, "R")):
        part(f"BayAppStile{stag}_{idx}", sgn * (w / 2.0 - 0.010), ly_off, z0 + bay_h / 2.0, 0.020, bay_d, bay_h, "walnut")
    aw = max(0.10, w - 0.044)
    ad = max(0.08, min(0.54, bay_d - 0.02))
    sub_map = {"steam_oven": "om_oven_steam", "microwave": "om_oven_steam", "coffee": "om_coffee_maker", "oven": "om_oven_bake"}
    sub_id = sub_map.get(app or "oven", "")
    if sub_id and sub(f"BayApp3D_{idx}", sub_id, 0.0, y_front - ad / 2.0 + 0.008, z0 + 0.006, aw, ad, max(0.10, bay_h - 0.012), 0.0, None, keep_xy=False):
        return
    if app == "fridge":
        fdw = (aw - 0.008) / 2.0
        for sgn, ftag in ((-1.0, "L"), (1.0, "R")):
            part(f"BayFridgeDoor{ftag}_{idx}", sgn * (fdw / 2.0 + 0.002), y_front - 0.008, z0 + bay_h / 2.0, fdw, 0.022, max(0.08, bay_h - 0.010), "dark_metal")
            part(f"BayFridgePull{ftag}_{idx}", sgn * 0.024, y_front + 0.012, z0 + bay_h * 0.52, 0.012, 0.018, min(0.55, bay_h * 0.45), "brass")
        return
    ctrl_h = min(0.095, bay_h * 0.22)
    win_h = max(0.08, bay_h - ctrl_h - 0.016)
    part(f"BayAppCtrl_{idx}", 0.0, y_front - 0.006, z0 + bay_h - ctrl_h / 2.0 - 0.004, aw, 0.020, ctrl_h, "metal")
    part(f"BayAppTrim_{idx}", 0.0, y_front + 0.005, z0 + bay_h - ctrl_h - 0.005, aw, 0.008, 0.010, "brass")
    for sgn_k, ktag in ((-1.0, "L"), (1.0, "R")):
        cyl(f"BayAppDial{ktag}_{idx}", sgn_k * min(0.16, aw * 0.28), y_front + 0.008, z0 + bay_h - ctrl_h / 2.0 - 0.004, 0.015, 0.014, "brass")
    part(f"BayAppFrame_{idx}", 0.0, y_front - 0.008, z0 + 0.006 + win_h / 2.0, aw, 0.018, win_h, "dark_metal")
    part(f"BayAppGlass_{idx}", 0.0, y_front + 0.002, z0 + 0.006 + win_h / 2.0, max(0.08, aw * 0.78), 0.008, max(0.06, win_h * 0.72), "glass")
    part(f"BayAppPull_{idx}", 0.0, y_front + 0.018, z0 + 0.006 + win_h - 0.030, aw * 0.78, 0.018, 0.014, "brass")


def build_stacked_bays_cabinet_3d(
    part,
    cyl,
    sub,
    bevel_door_fn,
    item: dict[str, object],
    w: float,
    d: float,
    h: float,
) -> bool:
    """Build declarative bottom-to-top `lod200.bays` compartments; return `False` when `bays` is empty."""
    lod = item.get("lod200")
    bays = lod.get("bays") if isinstance(lod, dict) else None
    if not isinstance(bays, list) or len(bays) == 0:
        return False

    toe_m = max(0.0, float(lod.get("toe_kick_mm", 100.0)) / 1000.0)  # type: ignore[union-attr]
    pz_mm = float((item.get("computed_transform") or {}).get("z_mm", 0.0))  # type: ignore[union-attr]
    first_d = min(d, float(bays[0]["depth_mm"]) / 1000.0) if bays[0].get("depth_mm") else d
    z_cur = 0.0
    if toe_m >= 0.01 and pz_mm < 500.0:
        toe_d = max(0.05, first_d - 0.04)
        part("BayToe", 0.0, -d / 2.0 + toe_d / 2.0, toe_m / 2.0, w, toe_d, toe_m, "dark_metal")
        z_cur = toe_m

    heights = _resolve_bay_heights(bays, max(0.12, h - z_cur))
    def_cnt = max(1, int(lod.get("door_count", max(1, round(w / 0.48)))))  # type: ignore[union-attr]
    is_wardrobe = str(item.get("category", "")) == "wardrobe"
    room_s = f"{item.get('room_id', '')}_{item.get('name', '')}".lower()

    for idx, bay in enumerate(bays):
        kind = str(bay.get("kind") or "base_doors")
        bay_h = heights[idx]
        bay_d = min(d, float(bay["depth_mm"]) / 1000.0) if bay.get("depth_mm") else d
        ly_off = -d / 2.0 + bay_d / 2.0
        y_back, y_front = -d / 2.0, -d / 2.0 + bay_d
        cnt = max(1, int(bay.get("door_count") or def_cnt))
        app = str(bay.get("appliance") or "")
        backlit = bool(bay.get("backlit", False))

        nxt = bays[idx + 1] if idx + 1 < len(bays) else None
        nxt_kind = str(nxt.get("kind") or "") if nxt else ""
        nxt_d = (min(d, float(nxt["depth_mm"]) / 1000.0) if (nxt and nxt.get("depth_mm")) else d)
        need_cnt = kind in {"base_doors", "drawers", "upper_doors"} and (
            (nxt is not None and (nxt_kind == "open_niche" or (nxt_kind in {"upper_doors", "mirror_cabinet"} and nxt_d < bay_d - 0.025)))
            or (nxt is None and kind in {"base_doors", "drawers"} and h <= 1.25)
        )
        ct_t = 0.025 if (need_cnt and bay_h >= 0.16) else 0.0
        body_h = max(0.06, bay_h - ct_t)
        if ct_t > 0.0:
            use_stone = bool((nxt and nxt.get("stone_backsplash")) or bay.get("stone_backsplash") or any(k in room_s for k in WET_ROOM_HINTS))
            part(f"BayCnt_{idx}", 0.0, ly_off + 0.006, z_cur + bay_h - ct_t / 2.0, w + 0.006, bay_d + 0.012, ct_t, "jade_marble" if use_stone else "walnut")

        if kind in {"base_doors", "upper_doors"}:
            hood_lift = 0.065 if (kind == "upper_doors" and app == "hood" and body_h >= 0.30) else 0.0
            ch = body_h - hood_lift
            part(f"BayBox_{idx}", 0.0, ly_off - 0.008, z_cur + hood_lift + ch / 2.0, w, max(0.05, bay_d - 0.016), ch, "walnut")
            if backlit:
                part(f"BayLED_{idx}", 0.0, ly_off + bay_d * 0.20, z_cur + hood_lift + 0.004, max(0.06, w - 0.08), 0.012, 0.006, "led_warm")
            if app == "hood":
                hw = min(0.86, w * 0.72)
                part(f"BayHood_{idx}", 0.0, ly_off + 0.035, z_cur + 0.032, hw, bay_d + 0.07, 0.036, "dark_metal")
                part(f"BayHoodTrim_{idx}", 0.0, y_front + 0.036, z_cur + 0.032, hw * 0.55, 0.010, 0.018, "brass")
            dw = max(0.06, (w - 0.008 * (cnt + 1)) / cnt)
            dh, zc = max(0.06, ch - 0.008), z_cur + hood_lift + ch / 2.0
            for k in range(cnt):
                lx = -w / 2.0 + 0.008 + dw / 2.0 + k * (dw + 0.008)
                bevel_door_fn(part, f"BayDoor_{idx}_{k}", lx, y_front - 0.010, zc, dw, dh, k, cnt, channel_pull=(is_wardrobe and dh >= 1.8))
                if dh < 0.24:
                    hx = lx + (-1.0 if cnt == 1 else (1.0 if k % 2 == 0 else -1.0)) * max(0.0, dw / 2.0 - 0.036)
                    cyl(f"BayKnob_{idx}_{k}", hx, y_front + 0.010, zc, 0.010, 0.018, "brass")
        elif kind == "drawers":
            part(f"BayDrwBox_{idx}", 0.0, ly_off - 0.008, z_cur + body_h / 2.0, w, max(0.05, bay_d - 0.016), body_h, "walnut")
            n_drw = max(1, int(bay["door_count"])) if bay.get("door_count") else (max(2, min(4, int(round(body_h / 0.22)))) if body_h >= 0.30 else 1)
            dh_each = body_h / n_drw
            for kd in range(n_drw):
                dz = z_cur + (kd + 0.5) * dh_each
                fw, fh = max(0.08, w - 0.012), max(0.06, dh_each - 0.006)
                part(f"BayDrw_{idx}_{kd}", 0.0, y_front - 0.010, dz, fw, 0.018, fh, "door")
                if fw >= 0.26 and fh >= 0.14:
                    part(f"BayDrwBev_{idx}_{kd}", 0.0, y_front - 0.002, dz, fw - 0.056, 0.006, fh - 0.044, "door")
                part(f"BayDrwPull_{idx}_{kd}", 0.0, y_front + 0.010, dz + fh * 0.12, min(0.20, fw * 0.30), 0.018, 0.012, "brass")
        elif kind == "open_niche":
            _build_niche_bay(part, cyl, sub, idx, bay, w, bay_d, ly_off, y_back, z_cur, bay_h)
        elif kind == "appliance_slot":
            _build_appliance_bay(part, cyl, sub, idx, app, w, bay_d, ly_off, y_front, z_cur, bay_h)
        elif kind == "mirror_cabinet":
            part(f"BayMirBox_{idx}", 0.0, ly_off - 0.010, z_cur + bay_h / 2.0, w, max(0.04, bay_d - 0.020), bay_h, "walnut")
            mdw = max(0.06, (w - 0.006 * (cnt + 1)) / cnt)
            dh_m, zc_m = max(0.08, bay_h - 0.012), z_cur + bay_h / 2.0
            for km in range(cnt):
                lxm = -w / 2.0 + 0.006 + mdw / 2.0 + km * (mdw + 0.006)
                part(f"BayMirBack_{idx}_{km}", lxm, y_front - 0.008, zc_m, mdw, 0.014, dh_m, "door")
                part(f"BayMirGlass_{idx}_{km}", lxm, y_front + 0.002, zc_m, max(0.04, mdw - 0.004), 0.006, max(0.06, dh_m - 0.004), "mirror")
            hy = y_front + 0.006
            part(f"BayMirHaloT_{idx}", 0.0, hy, z_cur + bay_h - 0.012, max(0.06, w - 0.024), 0.006, 0.010, "led_warm")
            part(f"BayMirHaloB_{idx}", 0.0, hy, z_cur + 0.012, max(0.06, w - 0.024), 0.006, 0.010, "led_warm")
            part(f"BayMirHaloL_{idx}", -w / 2.0 + 0.012, hy, zc_m, 0.010, 0.006, max(0.06, bay_h - 0.024), "led_warm")
            part(f"BayMirHaloR_{idx}", w / 2.0 - 0.012, hy, zc_m, 0.010, 0.006, max(0.06, bay_h - 0.024), "led_warm")
        z_cur += bay_h
    return True

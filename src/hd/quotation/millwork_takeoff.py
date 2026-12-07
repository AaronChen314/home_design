"""Custom built-in millwork projection base, craft/hardware/stone add-on takeoff & LOD-350 factory sheet cost audit."""

from __future__ import annotations

from hd.millwork.compiler import compile_millwork_unit
from hd.millwork.panel_machining import compile_panel_package
from hd.millwork.presets_living import build_living_millwork_presets
from hd.millwork.spec import MillworkUnitSpec
from hd.quotation.models import CabinetAddonTakeoff, CabinetUnitTakeoff, RawTakeoffLine
from hd.schema import MillworkBaySpec, SceneItem
from hd.spatial.solver import ResolvedScene

_EXCLUDED_SYMBOLS = {"curtain", "sheer", "feature_wall", "fireplace", "screen", "shower_3panel", "shower_l", "shower_arc"}
_CUSTOM_MILLWORK_SYMBOLS = {
    "tatami", "tatami_wardrobe", "integrated_study_desk", "sink_cabinet",
    "cooktop_cabinet", "open_shelf", "wall_cabinet", "hood_wall_cab", "study_wall_cab",
}
_NON_VANITY_KEYS = ("马桶", "坐便", "淋浴", "花洒", "浴缸", "小便", "toilet", "wc", "shower", "tub")
_WET_ROOM_KEYS = ("kit", "laundry", "pet", "bath", "balcony", "厨", "洗", "宠", "卫", "浴", "家政", "阳")
_BOOKCASE_NAME_KEYS = ("餐边柜", "多宝", "书柜", "博古", "展示柜", "水吧", "西厨")
_STONE_NICHE_KEYS = ("水吧", "西厨", "餐边柜", "岛台", "吧台")
_LIVING_PRESET_IDS = {"cab_living_book_center", "cab_living_curio_w", "cab_living_curio_e", "cab_living_south_w", "cab_living_south_e"}
_BASE_LABELS = {
    "mw_base_wardrobe": "定制衣柜/储物柜投影基价", "mw_base_bookcase_curio": "定制书柜/多宝格/餐边柜投影基价",
    "mw_base_kitchen_lower": "厨房/家政防潮地柜投影基价", "mw_base_wall_upper": "定制吊柜投影基价",
    "mw_base_tatami_platform": "榻榻米/飘窗木作地台水平投影基价", "mw_base_study_desk": "定制连体书桌延米基价",
    "mw_base_vanity_cabinet": "定制浴室台盆柜延米基价", "mw_base_mirror_cabinet": "智能背光收纳镜柜投影基价",
}


def _item_z_mm(item: SceneItem) -> float:
    if item.computed_transform is not None:
        return float(item.computed_transform.z_mm)
    return float(item.placement.position_mm[2]) if item.placement.position_mm is not None else 0.0


def _is_vanity_item(item: SceneItem) -> bool:
    if item.symbol in _EXCLUDED_SYMBOLS:
        return False
    if item.category == "sanitary":
        return not any(k in f"{item.id} {item.name}".lower() for k in _NON_VANITY_KEYS)
    return any(k in item.name for k in ("浴室柜", "台盆柜", "洗手台"))


def _is_cushioned_bay_sill(item: SceneItem) -> bool:
    w, d, h = item.size_mm
    return item.symbol == "sill" and h >= 350.0 and min(w, d) >= 500.0


def _is_custom_millwork(item: SceneItem) -> bool:
    if (item.asset_id is not None and item.asset_id.strip() != "") or item.symbol in _EXCLUDED_SYMBOLS or item.category == "appliance":
        return False
    if any(k in item.name for k in ("壁炉", "窗帘", "纱帘")):
        return False
    if item.polygon_mm and item.lod200 is None and min(item.size_mm[0], item.size_mm[1]) < 180.0:
        return False
    if _is_cushioned_bay_sill(item) or _is_vanity_item(item) or item.symbol in _CUSTOM_MILLWORK_SYMBOLS:
        return True
    return item.category in {"wardrobe", "cabinet"} or item.lod200 is not None or (item.category == "bed" and "榻榻米" in item.name)


def _is_living_room(room_id: str, room_name: str) -> bool:
    return room_id == "r_living" or "客厅" in room_name or "living" in room_id.lower()


def _compile_living_factory_refs(scene: ResolvedScene, room_map: dict[str, str]) -> dict[str, dict[str, object]]:
    targets = [
        it for it in scene.items
        if _is_custom_millwork(it) and _is_living_room(it.room_id, room_map.get(it.room_id, ""))
        and (it.id in _LIVING_PRESET_IDS or any(k in it.name for k in ("书柜", "多宝")))
        and it.size_mm[0] >= 300.0 and it.size_mm[1] >= 180.0 and it.size_mm[2] >= 400.0
    ]
    if not targets:
        return {}
    unit_01, unit_02, unit_03 = build_living_millwork_presets(scene.state_path if scene.state_path.is_file() else None)
    hero_tpl = MillworkUnitSpec(
        unit_id="03_M2_客厅北墙主书柜_单品", title="客厅北墙主书柜（单品深化）", room_id="r_living",
        overall_mm=unit_01.overall_mm, wrap=unit_03.wrap.model_copy(update={"shared_inner_pilaster_diam_mm": 0.0}),
        modules=[unit_03.modules[1].model_copy(update={"width_mm": None})],
    )
    cache: dict[tuple[str, tuple[float, float, float]], dict[str, object]] = {}
    refs: dict[str, dict[str, object]] = {}
    for it in targets:
        is_hero = it.id == "cab_living_book_center" or "主书柜" in it.name
        key_tag, tpl = ("hero", hero_tpl) if is_hero else (("south", unit_02) if ("south" in it.id.lower() or it.size_mm[1] <= 340.0) else ("north", unit_01))
        ckey = (key_tag, it.size_mm)
        if ckey not in cache:
            compiled = compile_millwork_unit(tpl if tpl.overall_mm == it.size_mm else tpl.model_copy(update={"overall_mm": it.size_mm}))
            pkg, hw = compile_panel_package(compiled), compiled.hardware
            est_cost = round(pkg.total_sheets * 380.0 + hw.soft_close_hinges * 28.0 + hw.led_strip_m * 45.0 + hw.led_drivers_24v * 85.0 + hw.glass_shelf_m2 * 360.0, 2)
            cache[ckey] = {
                "unit_id": pkg.unit_id, "nested_sheets_1220x2440": pkg.total_sheets, "utilization_pct": pkg.overall_utilization_pct,
                "board_18_25_m2": round(hw.board_18mm_m2 + hw.board_25mm_m2, 3), "back_9mm_m2": hw.back_9mm_m2,
                "door_front_m2": hw.door_front_m2, "glass_shelf_m2": hw.glass_shelf_m2, "edge_band_m": hw.edge_banding_m,
                "hinges": hw.soft_close_hinges, "led_strip_m": hw.led_strip_m, "est_factory_cost_rmb": est_cost,
            }
        refs[it.id] = dict(cache[ckey])
    return refs


def _classify_base_rate_key(item: SceneItem, room_name: str, z_mm: float, non_mir_bays: list[MillworkBaySpec]) -> str:
    if _is_cushioned_bay_sill(item) or item.symbol == "tatami" or (item.category == "bed" and "榻榻米" in item.name):
        return "mw_base_tatami_platform"
    if item.symbol == "integrated_study_desk":
        return "mw_base_study_desk"
    if "镜柜" in item.name:
        return "mw_base_mirror_cabinet"
    if _is_vanity_item(item):
        return "mw_base_vanity_cabinet"
    if z_mm >= 1100.0 or item.symbol in {"wall_cabinet", "hood_wall_cab", "study_wall_cab"} or "吊柜" in item.name:
        return "mw_base_wall_upper"
    room_low = f"{item.room_id} {room_name}".lower()
    if item.symbol in {"sink_cabinet", "cooktop_cabinet"} or (
        item.size_mm[2] <= 1050.0 and (any(k in room_low for k in _WET_ROOM_KEYS) or any(k in item.name for k in ("橱柜", "水槽", "灶", "洗护")))
    ):
        return "mw_base_kitchen_lower"
    fstyle = item.lod200.front_style if item.lod200 else "solid_doors"
    if fstyle in {"open_shelf", "curio_grid", "middle_open"} or item.symbol == "open_shelf" or any(b.kind == "open_niche" for b in non_mir_bays) or any(k in item.name for k in _BOOKCASE_NAME_KEYS):
        return "mw_base_bookcase_curio"
    return "mw_base_wardrobe"


def _build_mirror_unit(item_id: str, name: str, room_id: str, room_name: str, w_mm: float, d_mm: float, h_mm: float, elev_rel: str, doors: int | None) -> CabinetUnitTakeoff:
    w_m, h_m = w_mm / 1000.0, h_mm / 1000.0
    proj_m2, halo_m = round(w_m * h_m, 2), round(2.0 * (w_m + h_m), 2)
    dc = doors if doors is not None else (3 if w_mm >= 1220.0 else 2)
    addons = [
        CabinetAddonTakeoff(rate_key="mw_add_led_shelf_strip", label="智能镜柜四周边框背光LED灯带+变压器", quantity=halo_m, unit="m", formula=f"2 × ({w_m:.2f}m + {h_m:.2f}m) = {halo_m:.2f}m"),
        CabinetAddonTakeoff(rate_key="mw_add_hinge_pull_upgrade", label="进口阻尼铰链升级", quantity=float(dc), unit="扇", formula=f"镜柜门扇 {dc} 扇"),
    ]
    return CabinetUnitTakeoff(
        item_id=item_id, name=name, room_id=room_id, room_name=room_name, width_mm=w_mm, depth_mm=d_mm, height_mm=h_mm,
        base_rate_key="mw_base_mirror_cabinet", projection_kind="vertical_wh", projection_area_m2=proj_m2,
        unfolded_est_m2=round(proj_m2 * 1.95, 2), projection_formula=f"{w_m:.2f}m × {h_m:.2f}m = {proj_m2:.2f}㎡",
        elevation_svg_rel=elev_rel, addons=addons,
    )


def _build_main_addons(item: SceneItem, room_name: str, base_key: str, h_mm: float, non_mir_bays: list[MillworkBaySpec]) -> list[CabinetAddonTakeoff]:
    w_mm, d_mm, _ = item.size_mm
    w_m, d_m, h_m = w_mm / 1000.0, d_mm / 1000.0, h_mm / 1000.0
    fstyle = item.lod200.front_style if item.lod200 else "solid_doors"
    is_liv = _is_living_room(item.room_id, room_name)
    is_hero = item.id == "cab_living_book_center" or "主书柜" in item.name
    is_tatami_bed = (item.symbol == "tatami" or (item.category == "bed" and "榻榻米" in item.name)) and not _is_cushioned_bay_sill(item)
    room_low = f"{item.room_id} {room_name}".lower()
    addons: list[CabinetAddonTakeoff] = []

    def _add(rate_key: str, label: str, qty: float, unit: str, formula: str) -> None:
        if round(qty, 2) > 0.0:
            addons.append(CabinetAddonTakeoff(rate_key=rate_key, label=label, quantity=round(qty, 2), unit=unit, formula=formula))

    if is_liv and h_mm >= 1500.0 and (base_key == "mw_base_bookcase_curio" or any(k in item.name for k in ("书柜", "多宝"))):
        _add("mw_add_fluted_door", "CNC半圆格栅造型地柜门板", w_m * 0.62, "㎡", f"{w_m:.2f}m × 0.62m = {w_m * 0.62:.2f}㎡")
    elif base_key == "mw_base_vanity_cabinet":
        _add("mw_add_fluted_door", "浴室柜CNC半圆格栅造型门板", w_m * 0.68, "㎡", f"{w_m:.2f}m × 0.68m = {w_m * 0.68:.2f}㎡")
    elif "格栅" in item.name:
        _add("mw_add_fluted_door", "CNC格栅造型门板", w_m * h_m, "㎡", f"{w_m:.2f}m × {h_m:.2f}m = {w_m * h_m:.2f}㎡")

    if is_liv and h_mm >= 1800.0 and any(k in item.name for k in ("书柜", "多宝")):
        _add("mw_add_roman_pilaster", "2.48m定制半圆罗马立柱", 2.0, "根", "左右外包半圆罗马立柱 2 根")
    if is_hero or "贝母" in item.name:
        _add("mw_add_pearl_back", "天然贝母马赛克展示背板", w_m * 1.65, "㎡", f"{w_m:.2f}m × 1.65m = {w_m * 1.65:.2f}㎡")

    has_stone_niche = any(k in item.name for k in _STONE_NICHE_KEYS) or (fstyle == "middle_open" and any(k in room_low for k in ("dining", "kit", "餐", "厨")))
    if base_key != "mw_base_wall_upper" and (base_key in {"mw_base_kitchen_lower", "mw_base_vanity_cabinet"} or any(b.stone_backsplash for b in non_mir_bays) or has_stone_niche):
        _add("mw_add_luxury_stone_top", "天然冷翡翠奢石台面及挡水", w_m, "m", f"台面延米 L = {w_m:.2f}m")
    if is_hero or fstyle == "glass_doors":
        _add("mw_add_glass_brass_shelf", "12mm超白钢化玻璃层板+双道黄铜护栏", 3.0 * w_m, "m", f"3层 × {w_m:.2f}m = {3.0 * w_m:.2f}m")

    lit_bays = sum(1 for b in non_mir_bays if b.backlit)
    if lit_bays > 0:
        _add("mw_add_led_shelf_strip", "嵌入式3000K层板/壁龛LED灯带+变压器", lit_bays * w_m, "m", f"{lit_bays}处 × {w_m:.2f}m = {lit_bays * w_m:.2f}m")
    elif item.symbol == "open_shelf" or fstyle in {"open_shelf", "curio_grid"} or (base_key == "mw_base_bookcase_curio" and any(k in item.name for k in ("书柜", "多宝"))):
        _add("mw_add_led_shelf_strip", "开放展示格嵌入式3000K LED灯带+变压器", 4.0 * w_m, "m", f"4层 × {w_m:.2f}m = {4.0 * w_m:.2f}m")
    elif fstyle == "middle_open" or (any(k in item.name for k in ("西厨", "水吧")) and h_mm >= 1800.0):
        _add("mw_add_led_shelf_strip", "水吧中空壁龛3000K感应LED灯带+变压器", w_m, "m", f"壁龛净宽 {w_m:.2f}m")
    elif item.symbol == "study_wall_cab":
        _add("mw_add_led_shelf_strip", "书桌吊柜底嵌3000K阅读LED灯带+变压器", w_m, "m", f"吊柜净宽 {w_m:.2f}m")
    elif is_tatami_bed or item.symbol == "tatami_wardrobe":
        _add("mw_add_led_shelf_strip", "榻榻米悬浮踢脚/壁龛3000K氛围LED灯带", w_m, "m", f"灯带净长 {w_m:.2f}m")

    drw_bays = sum(1 for b in non_mir_bays if b.kind == "drawers")
    if drw_bays > 0:
        _add("mw_add_blum_drawer", "百隆(Blum)托底阻尼抽屉", 3.0 * drw_bays, "只", f"{drw_bays}组 × 3只 = {3 * drw_bays}只")
    elif item.symbol == "cooktop_cabinet":
        _add("mw_add_blum_drawer", "百隆(Blum)灶下锅具大抽屉", 2.0, "只", "灶具柜碗篮/锅具抽 2 只")
    elif is_tatami_bed:
        _add("mw_add_blum_drawer", "百隆(Blum)榻榻米侧向重型储物抽", 3.0, "只", "榻榻米侧抽 3 只")
    elif item.symbol == "integrated_study_desk":
        _add("mw_add_blum_drawer", "百隆(Blum)书桌薄款阻尼抽屉", 2.0, "只", "连体书桌双抽 2 只")
    elif "餐边柜" in item.name:
        _add("mw_add_blum_drawer", "百隆(Blum)餐具分格阻尼抽屉", 3.0, "只", "餐边柜三层抽屉 3 只")

    if base_key not in {"mw_base_tatami_platform", "mw_base_study_desk"}:
        def_dc = item.lod200.door_count if item.lod200 else (1 if w_mm < 450.0 else max(2, round(w_mm / 480.0)))
        doors = sum((b.door_count or def_dc) for b in non_mir_bays if b.kind in {"base_doors", "upper_doors"}) if non_mir_bays else def_dc
        if doors > 0:
            _add("mw_add_hinge_pull_upgrade", "进口阻尼铰链与拉丝黄铜拉手升级", float(doors), "扇", f"柜门 {doors} 扇")

    if is_tatami_bed:
        _add("mw_add_upholstered_pad", "榻榻米纳帕皮硬包床头护墙靠背", ((w_mm + d_mm) / 1000.0) * 0.58, "㎡", f"({w_m:.2f}m + {d_m:.2f}m) × 0.58m = {((w_mm + d_mm) / 1000.0) * 0.58:.2f}㎡")
    elif _is_cushioned_bay_sill(item):
        _add("mw_add_upholstered_pad", "飘窗高回弹粗花呢软包坐垫", (w_mm * d_mm) / 1_000_000.0, "㎡", f"{w_m:.2f}m × {d_m:.2f}m = {(w_mm * d_mm) / 1_000_000.0:.2f}㎡")
    return addons


def _unit_to_raw_lines(cab: CabinetUnitTakeoff) -> list[RawTakeoffLine]:
    is_lin = cab.base_rate_key in {"mw_base_study_desk", "mw_base_vanity_cabinet"}
    b_unit, b_qty = ("m", round(cab.width_mm / 1000.0, 2)) if is_lin else ("㎡", cab.projection_area_m2)
    b_lbl = _BASE_LABELS.get(cab.base_rate_key, "定制柜体基价")
    base_line = RawTakeoffLine(line_id=f"mw_{cab.item_id}_base", pillar="millwork", room_id=cab.room_id, room_name=cab.room_name, rate_key=cab.base_rate_key, custom_title=f"{cab.name} · {b_lbl}", quantity=b_qty, unit=b_unit, formula=cab.projection_formula, source_ids=[cab.item_id])
    addon_lines = [RawTakeoffLine(line_id=f"mw_{cab.item_id}_{ad.rate_key}", pillar="millwork", room_id=cab.room_id, room_name=cab.room_name, rate_key=ad.rate_key, custom_title=f"{cab.name} · {ad.label}", quantity=ad.quantity, unit=ad.unit, formula=ad.formula, source_ids=[cab.item_id]) for ad in cab.addons]
    return [base_line, *addon_lines]


def compute_millwork_takeoff(scene: ResolvedScene) -> tuple[list[CabinetUnitTakeoff], list[RawTakeoffLine]]:
    """Compute custom built-in millwork projection base, itemized add-ons, and LOD-350 factory sheet cost references."""
    room_map = {r.id: r.name for r in scene.rooms}
    factory_refs = _compile_living_factory_refs(scene, room_map)
    cabinets: list[CabinetUnitTakeoff] = []
    raw_lines: list[RawTakeoffLine] = []

    def _emit(unit: CabinetUnitTakeoff) -> None:
        cabinets.append(unit)
        raw_lines.extend(_unit_to_raw_lines(unit))

    for item in scene.items:
        if not _is_custom_millwork(item):
            continue
        if item.room_id not in room_map:
            raise ValueError(f"Millwork item '{item.id}' references unknown room_id '{item.room_id}'")
        w_mm, d_mm, h_mm = item.size_mm
        if w_mm <= 0.0 or d_mm <= 0.0 or h_mm <= 0.0:
            raise ValueError(f"Millwork item '{item.id}' has invalid non-positive size_mm={item.size_mm}")

        room_name, elev_rel = room_map[item.room_id], f"../06_全屋定制柜2D立面展开图/{item.room_id}_elevations.svg"
        bays = list(item.lod200.bays) if (item.lod200 and item.lod200.bays) else []
        mir_bays, non_mir_bays = [b for b in bays if b.kind == "mirror_cabinet"], [b for b in bays if b.kind != "mirror_cabinet"]

        if mir_bays and not non_mir_bays:
            mb = mir_bays[0]
            mh = float(mb.height_mm) if mb.height_mm is not None else (h_mm if h_mm <= 1300.0 else 920.0)
            _emit(_build_mirror_unit(item.id, item.name, item.room_id, room_name, w_mm, float(mb.depth_mm or d_mm), mh, elev_rel, mb.door_count))
            continue

        eff_h_mm = max(200.0, h_mm - sum(float(b.height_mm or 920.0) for b in mir_bays)) if mir_bays else h_mm
        base_key = _classify_base_rate_key(item, room_name, _item_z_mm(item), non_mir_bays)
        if base_key == "mw_base_mirror_cabinet":
            _emit(_build_mirror_unit(item.id, item.name, item.room_id, room_name, w_mm, d_mm, eff_h_mm, elev_rel, item.lod200.door_count if item.lod200 else None))
            continue

        is_horiz = base_key == "mw_base_tatami_platform"
        is_lin = base_key in {"mw_base_study_desk", "mw_base_vanity_cabinet"}
        vert_wh_m2 = round((w_mm * eff_h_mm) / 1_000_000.0, 2)
        proj_m2 = round(w_mm / 1000.0, 2) if is_lin else (round((w_mm * d_mm) / 1_000_000.0, 2) if is_horiz else vert_wh_m2)
        w_m, d_m, eh_m = w_mm / 1000.0, d_mm / 1000.0, eff_h_mm / 1000.0
        p_formula = f"L = {w_m:.2f}m (立面 {w_m:.2f}×{eh_m:.2f}={vert_wh_m2:.2f}㎡)" if is_lin else f"{w_m:.2f}m × {(d_m if is_horiz else eh_m):.2f}m = {proj_m2:.2f}㎡"
        uf_factor = 2.85 if (base_key == "mw_base_wardrobe" and d_mm >= 500.0) else (1.95 if d_mm <= 380.0 else 2.45)
        _emit(CabinetUnitTakeoff(
            item_id=item.id, name=item.name, room_id=item.room_id, room_name=room_name, width_mm=w_mm, depth_mm=d_mm, height_mm=eff_h_mm,
            base_rate_key=base_key, projection_kind="horizontal_wd" if is_horiz else "vertical_wh", projection_area_m2=proj_m2,
            unfolded_est_m2=round((proj_m2 if is_horiz else vert_wh_m2) * uf_factor, 2), projection_formula=p_formula, elevation_svg_rel=elev_rel,
            addons=_build_main_addons(item, room_name, base_key, eff_h_mm, non_mir_bays), factory_sheet_ref=factory_refs.get(item.id),
        ))
        for m_i, mb in enumerate(mir_bays):
            _emit(_build_mirror_unit(f"{item.id}{'_mirror' if m_i == 0 else f'_mirror_{m_i + 1}'}", f"{item.name}配套镜柜", item.room_id, room_name, w_mm, float(mb.depth_mm or 155.0), float(mb.height_mm or 920.0), elev_rel, mb.door_count))
        if not mir_bays and base_key == "mw_base_vanity_cabinet":
            _emit(_build_mirror_unit(f"{item.id}_mirror", f"{item.name}配套智能背光镜柜", item.room_id, room_name, w_mm, 155.0, 920.0, elev_rel, None))

    return cabinets, raw_lines

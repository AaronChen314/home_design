"""Decoupled quotation scope/craft profile and universal extended rate keys."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, Field

from hd.quotation.models import QuoteTier, RateEntry
from hd.quotation.rate_card_sh import RawRateRow, _coerce_triplet, _row_to_entry, load_shanghai_rate_card

_EXTENDED_UNIVERSAL_ROWS: tuple[RawRateRow, ...] = (
    ("hs_gut_demolition", "hardscape", "拆旧清运工程", "旧房整屋原有装饰面、厨卫及地面拆除袋装外运", "㎡", (85, 22, 0), (105, 28, 0), (130, 38, 0),
     ("原有墙地砖/地板/旧吊顶机械破拆及物业堆放点短驳", "全屋保护性静力拆旧+旧管线剥离+专车建渣清运", "无尘低噪拆旧+原结构面界面拉毛修复+合规外运")),
    ("hs_wall_latex_base", "hardscape", "墙顶饰面工程", "干区大面墙体环保净味防霉乳胶漆一底两面", "㎡", (20, 6, 22), (24, 8, 32), (32, 10, 50),
     ("立邦/多乐士净味五合一乳胶漆精确调色一底两面", "多乐士淳零/佐敦Lady高遮盖哑光净味墙面漆", "本杰明摩尔/芬琳皇冠约克超哑光零VOC进口墙漆")),
    ("hs_concealed_valve_install", "hardscape", "水电暖通基装", "入墙暗装龙头/花洒预埋阀芯开槽定位及打压安装", "套", (220, 40, 0), (340, 60, 0), (460, 80, 0),
     ("标准墙体开槽固定暗装预埋盒+水平校准打压", "激光水平红外定位深浅校准+隔音防震砂浆封堵", "双路恒温多出水暗装水路精密预埋+72h保压测试")),
    ("mm_exterior_window", "main_material", "系统外窗专项", "断桥铝系统外窗更换含五金开启扇、金刚纱窗及密封吊装", "㎡", (180, 60, 1180), (240, 80, 1980), (300, 110, 2790),
     ("75系列国标断桥铝双层中空钢化玻璃+国产五金+防坠绳", "80/85系列多腔体系统窗+三玻两腔/超白钢化+进口好博五金+高层吊装", "旭格/系统高定窄边断桥窗+10mm加厚热弯/Low-E夹胶玻璃+机械吊装")),
    ("mm_archway_casing", "main_material", "隐形木作套线", "无门垭口双面木套及入户门单面实木复合套线", "m", (45, 15, 220), (60, 20, 340), (90, 30, 860),
     ("实木多层生态同色免漆双面收口垭口套线", "实木复合混油烤漆/天然木皮定制立体线脚垭口套", "高定原木复合混油加厚240mm深超高无缝双面垭口套")),
    ("mm_window_casing", "main_material", "隐形木作套线", "客餐厅公区实木复合混油单面造型窗套[含弧形弯圆]", "m", (45, 15, 210), (60, 20, 320), (90, 30, 780),
     ("实木多层防潮基材免漆窗套收口线", "实木复合混油法式线脚窗套含局部弧形定型加价", "高定原木复合车制法式立体窗套含现场放样弯圆开模")),
    ("mm_door_overheight", "main_material", "门窗主材", "超高室内木门(>2200mm)加厚防变形工艺加价", "樘", (0, 0, 420), (0, 0, 720), (0, 0, 1280),
     ("门扇内部加装碳钢防变形抗弯拉直器", "2300~2450mm超高门扇内置方钢骨架+加第4颗重型合页", "通顶超高门蜂窝铝复合抗扭内芯+意大利进口天地轴升级")),
    ("mm_gypsum_moulding", "main_material", "顶面线条专项", "法式高密成品石膏顶角线/灯带线[含局部圆弧定型安装]", "m", (18, 6, 28), (24, 8, 46), (35, 12, 88),
     ("机制高强石膏顶角平线粘接快干粉修补", "银桥级高密玻纤增强法式多层顶角线/灯带线含圆弧分摊", "手工脱模雕花定制石膏线脚+专属圆弧硅胶模具开模安装")),
    ("mm_floor_drain", "main_material", "卫浴洁具主材", "全铜深水封/T型磁吸防臭隐形地漏", "个", (20, 5, 85), (25, 8, 156), (35, 10, 285),
     ("潜水艇304不锈钢防臭地漏", "金案/潜水艇全铜拉丝加厚防返臭地漏", "吉博力/全铜嵌砖隐形长条线性排水地漏")),
    ("mm_hvac_water_smart_pkg", "main_material", "暖通净水智能机电", "中央空调+地暖热源+全屋净水增压+全屋组网智能电动窗帘", "㎡", (95, 35, 580), (120, 45, 800), (160, 60, 1180),
     ("国产/合资一拖多风管机+壁挂炉+前置净水+基础智能开关", "大金VRV中央空调+林内热源+倍世中央净水增压+锐捷组网+华为全屋智能窗帘", "大金全效温湿平衡空调+威能冷凝炉地暖+全屋软净水+KNX有线智能系统")),
    ("mw_carcass_unfolded", "millwork", "定制柜展开柜体", "实木多层免漆内胆柜体[按展开面积计价]", "㎡", (30, 0, 230), (42, 0, 330), (65, 0, 520),
     ("ENF级18mm生态实木多层免漆板柜体+同色PUR封边", "18mm优等实木多层免漆柜体+18mm厚背板+三合一隐形连接", "进口爱格/克诺斯邦F4星板材+激光无缝封边内胆柜体")),
    ("mw_door_projection", "millwork", "定制柜投影门板", "实木复合混油/天然木皮造型柜门[按立面投影计价]", "㎡", (45, 0, 780), (68, 0, 1240), (110, 0, 2480),
     ("22mm高密基材PET/吸塑造型平开门板", "22mm实木复合混油烤漆/60丝天然木皮抽槽造型柜门", "高定实木复合多道钢琴混油/FAS级天然木皮拼花柜门")),
    ("mw_exposed_panel", "millwork", "定制柜见光收口", "同色实木复合混油见光侧封板及顶底收口板", "㎡", (35, 0, 480), (50, 0, 760), (80, 0, 1380),
     ("18mm同色饰面见光侧板及顶底收口条", "18mm实木复合混油烤漆见光侧板/顶底板/开放格套板", "高定六面同色混油木皮整装见光护板及弧形收口板")),
    ("mw_kitchen_lower_lin", "millwork", "定制橱柜延米", "中厨实木多层防潮地柜+混油/烤漆柜门[按延米，台面单列]", "m", (160, 0, 2240), (220, 0, 3980), (320, 0, 6880),
     ("ENF防潮多层地柜+水槽铝箔底板+双饰面门板", "实木多层免漆防潮柜体+实木复合混油柜门+悍高碗碟/调味拉篮配齐", "高定全防潮水槽舱地柜+混油/Fenix门板+进口百隆全套抽拉系统")),
    ("mw_kitchen_upper_lin", "millwork", "定制橱柜延米", "中厨实木多层防潮吊柜+混油/玻璃柜门[按延米]", "m", (130, 0, 1750), (180, 0, 3220), (260, 0, 5440),
     ("ENF防潮多层吊柜+重型隐藏吊码+免拉手下挂", "实木多层免漆吊柜+实木复合混油/超白玻造型门板", "高定混油木皮同色底板吊柜+电动上翻/重型防脱吊码")),
    ("mw_kitchen_tall_lin", "millwork", "定制橱柜延米", "中厨嵌入式电器高柜/高深拉篮储物高柜[按延米]", "m", (260, 0, 4640), (360, 0, 8840), (520, 0, 14680),
     ("2.4m通顶多层板电器高柜含散热风道", "通顶实木多层柜体+实木复合混油门+悍高希勒高深拉篮组件", "高定嵌入式厨电高柜系统+进口凯斯宝玛连动高深拉篮")),
)


class ScopeSwitches(BaseModel):
    """Macro commercial scope switches controlling 30%~40% budget boundary swings."""

    house_condition: Literal["new_build_rough", "second_hand_renovation"] = "new_build_rough"
    exterior_window_mode: Literal["exclude", "partial", "full_replace"] = "exclude"
    include_mep_equipment: bool = False


class CraftFactors(BaseModel):
    """Geometric net quantity -> commercial settlement quantity conversion rules."""

    wood_floor_waste_factor: float = Field(default=1.08, ge=1.0, le=1.35)
    skirting_waste_factor: float = Field(default=1.12, ge=1.0, le=1.35)
    wet_tile_waste_factor: float = Field(default=1.10, ge=1.0, le=1.35)
    aux_wet_wall_tile_ratio: float = Field(default=0.50, ge=0.0, le=1.0)
    sill_ear_mm: float = Field(default=35.0, ge=0.0, le=150.0)
    threshold_mode: Literal["all_openings", "wet_and_entry_only"] = "wet_and_entry_only"
    dry_wall_feature_finish_ratio: float = Field(default=0.10, ge=0.0, le=1.0)
    include_archway_casings: bool = True
    include_window_casings: bool = False
    include_door_overheight: bool = True
    door_overheight_threshold_mm: float = Field(default=2200.0, ge=1900.0, le=2800.0)
    include_gypsum_moulding: bool = False
    include_floor_drains: bool = True
    include_concealed_valve_install: bool = False


class MillworkPricingConfig(BaseModel):
    """Millwork supplier pricing paradigm & 2D-to-3D elevation semantic overrides."""

    paradigm: Literal["projection_plus_addons", "unfolded_carcass_plus_door"] = "projection_plus_addons"
    carcass_unfold_factor: float = Field(default=3.8, ge=1.8, le=5.0)
    cabinet_ceiling_cap_mm: Optional[float] = Field(default=None, ge=2000.0, le=3600.0)
    reclassify_as_wall_panel_ids: list[str] = Field(default_factory=list)
    suppress_stone_top_ids: list[str] = Field(default_factory=list)


class CommercialTerms(BaseModel):
    """Region label, tier selection, showroom-to-landed discount, management fee, and tax."""

    region: str = "上海"
    active_tier: Optional[QuoteTier] = None
    discount_factor: float = Field(default=1.0, gt=0.3, le=1.2)
    management_fee_pct: Optional[float] = Field(default=None, ge=0.0, le=30.0)
    tax_pct: Optional[float] = Field(default=None, ge=0.0, le=20.0)


class QuoteProfile(BaseModel):
    """Project-level decoupled quotation configuration (zero hardcoded unit prices)."""

    profile_name: str = "universal_residential"
    scope_switches: ScopeSwitches = Field(default_factory=ScopeSwitches)
    craft_factors: CraftFactors = Field(default_factory=CraftFactors)
    millwork_pricing: MillworkPricingConfig = Field(default_factory=MillworkPricingConfig)
    commercial_terms: CommercialTerms = Field(default_factory=CommercialTerms)


def load_quote_profile(profile_json: Path) -> QuoteProfile:
    """Load and validate a decoupled QuoteProfile JSON file."""
    if not profile_json.exists():
        raise FileNotFoundError(f"Quotation profile JSON not found: {profile_json}")
    try:
        raw = json.loads(profile_json.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in quotation profile '{profile_json}': {exc}") from exc
    return QuoteProfile.model_validate(raw)


def load_universal_rate_card(custom_json: Path | None = None) -> tuple[dict[str, RateEntry], dict[str, object]]:
    """Load all 51 base + 16 extended universal rate keys, applying optional external JSON rate pack."""
    card = load_shanghai_rate_card(None)
    for row in _EXTENDED_UNIVERSAL_ROWS:
        card[row[0]] = _row_to_entry(row)
    meta: dict[str, object] = {}
    if custom_json is None:
        return card, meta
    if not custom_json.exists():
        raise FileNotFoundError(f"Custom rate card JSON not found: {custom_json}")
    try:
        payload = json.loads(custom_json.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in custom rate card '{custom_json}': {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"{custom_json}: root must be a JSON object")
    if isinstance(payload.get("meta"), dict):
        meta = dict(payload["meta"])
    raw_rates = payload.get("rates") if isinstance(payload.get("rates"), dict) else {k: v for k, v in payload.items() if k != "meta"}
    valid_tiers: set[QuoteTier] = {"standard", "premium", "luxury"}
    for key, patch in raw_rates.items():
        if key not in card:
            raise ValueError(f"{custom_json}: unknown rate_key '{key}'")
        if not isinstance(patch, dict):
            raise ValueError(f"{custom_json}:{key}: override must be a JSON object")
        cur = card[key]
        data = cur.model_dump()
        for scalar in ("pillar", "category", "title", "unit"):
            if scalar in patch:
                data[scalar] = patch[scalar]
        if "tiers" in patch:
            if not isinstance(patch["tiers"], dict):
                raise ValueError(f"{custom_json}:{key}.tiers: must be a dict")
            for t_name, t_val in patch["tiers"].items():
                if t_name not in valid_tiers:
                    raise ValueError(f"{custom_json}:{key}.tiers: invalid tier '{t_name}'")
                data["tiers"][t_name] = _coerce_triplet(cur.tiers[t_name], t_val, f"{custom_json}:{key}.tiers.{t_name}").model_dump()
        if "spec_notes" in patch:
            if not isinstance(patch["spec_notes"], dict):
                raise ValueError(f"{custom_json}:{key}.spec_notes: must be a dict")
            data["spec_notes"] = {**cur.spec_notes, **patch["spec_notes"]}
        card[key] = RateEntry.model_validate(data)
    return card, meta

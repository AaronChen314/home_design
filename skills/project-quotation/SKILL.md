---
name: project-quotation
description: 住宅全案报价测算（硬装+主材+定制木作）、标段边界对齐、2D转3D立面语义消歧、几何净量转商业结算量防漏复盘及外部单价包/项目配置解耦规范。在生成项目预算（`hd quote`）、切换城市或供应商单价包、配置新房/二手拆旧与木作计价体系，或复核对比人工报价单时使用。
---

# 住宅全案报价测算与行业防漏复盘规范 (`project-quotation`)

自动化报价的目标是**为设计师提供零算术负担的方案期测算、漏项风险排查与供应商谈单核价锚点**。所有几何工程量提取与金额汇总必须 100% 由确定性 CLI `hd quote` 完成；Agent 专注以下四步：**① 研判五大标段边界 → ② 复核 2D 转 3D 立面语义 → ③ 匹配木作计价体系与工艺系数 → ④ 输出透明的标段包含/未含边界说明**。

---

## 一、报价前置必判的 5 大标段边界（决定 30%~40% 宏观总价水位）

CAD/3D 房间净面积（地板、卫浴砖、门扇、灯具）与人工实测误差通常在 `0%~3%` 以内；真实项目出现数十万级预算落差，90% 源于标段边界未对齐。生成 `quote_profile.json` 前必须研判：

1. **房屋原始条件 (`scope_switches.house_condition`)**：
   - `"new_build_rough"`（毛坯新房）：仅计方案拆改墙体；
   - `"second_hand_renovation"`（二手房 / 老小区 / 精装拆旧改造）：开启整屋原有饰面、旧厨卫与地面保护性拆旧及建渣清运（`hs_gut_demolition`）。
2. **外立面系统门窗更换 (`scope_switches.exterior_window_mode`)**：
   - 二手房翻新或封阳台大平层常需更换断桥铝系统外窗（占总预算 `8%~15%`，单樘不足 `1.5㎡` 按 `1.5㎡` 保底计，含开启扇、纱窗、密封防水及高层吊装）：可选 `"exclude"`（默认主材包不含，须在说明中提示预留）、`"partial"`（局部更换 50%）或 `"full_replace"`（全屋更换）。
3. **暖通净水与全屋智能设备 (`scope_switches.include_mep_equipment`)**：
   - 明确**中央空调主机、地暖热源锅炉、全屋前置/中央净水增压、全屋组网与智能电动窗帘**是设为 `false`（甲供设备另计，硬装仅含水电底盒与线型风口配合）还是 `true`（纳入全案设备预估包）。
4. **干区墙顶面饰面配比 (`craft_factors.dry_wall_feature_finish_ratio`)**：
   - **严禁默认 100% 干区墙面满刷高价艺术漆/微水泥**！高端住宅实际多为「大面净味乳胶漆打底 + 局部焦点墙/造型穹顶艺术漆 + 局部木饰面护墙 + 成品石膏线」。常规改善/法式老钱风格建议将该比例设为 **`0.05 ~ 0.15`**（即 `5%~15%` 焦点面点刷艺术漆，`85%~95%` 大面走基础乳胶漆 `hs_wall_latex_base`）。
5. **可移动软装家具与独立家电**：
   - 硬装·主材·定制预算默认不含活动家具（沙发/床/餐桌椅）、独立大家电（冰箱/洗烘/蒸烤/电视）及装饰主灯挂画，交付时须明示。

---

## 二、2D 平面 → 3D 立面的三大语义消歧自检（夯实算量地基）

单凭平面 CAD 贴墙矩形框，3D 建模极易将“护墙板”建成“储物柜”，或将“储物高柜”建成“带石材台面的矮柜”。运行 `hd quote` 前，先浏览 `state.json` 或 `elevations/*.svg`，在 `quote_profile.json` 的 `millwork_pricing` 中做无损语义校准（不破坏 3D 渲染场景）：

1. **薄贴墙装饰柜 vs 造型木饰面护墙板 (`reclassify_as_wall_panel_ids`)**：
   - 检查客餐厅、玄关走廊中**进深较浅（`D <= 320mm`）的贴墙对称装饰柜**或与护墙背景重叠的辅柜——若从空间功能上看属于整墙造型木饰面/装饰护墙而非主力储物柜，将其 `item_id` 填入 `reclassify_as_wall_panel_ids`，引擎会自动将其重分类为造型木饰面（`mm_fluted_wall_panel`）并剔除多余五金台面。
2. **非操作区储物柜剔除多余石材台面 (`suppress_stone_top_ids`)**：
   - 检查厨房、洗衣家政、宠物区、餐厅及卫生间包角位的所有矮柜——**只有真正带水槽、洗护池、灶台或西厨水吧电器的核心操作台才计石材台面**；对两侧纯储物立柜、转角封管小台或重复的次侧矮边柜，将其 `item_id` 填入 `suppress_stone_top_ids`，防止石材台面延米虚增 `30%~50%`。
3. **吊顶下复尺通顶柜高上限 (`cabinet_ceiling_cap_mm`)**：
   - 凡带全屋边吊/中央空调的住宅，木作厂现场复尺柜高通常统一落在吊顶底面（如 `2430.0` mm），设置 `cabinet_ceiling_cap_mm: 2430` 可消除按结构层高（`2600~2800mm`）多算的竖向虚量。

---

## 三、全屋定制木作计价体系与「几何净量 → 结算量」防漏法则

### 1. 按设计风格匹配定制木作计价体系 (`millwork_pricing.paradigm`)
| 计价体系 | 适用风格与供应渠道 | 核心算量与计价公式 |
| :--- | :--- | :--- |
| **`"projection_plus_addons"`**<br/>门店投影套餐+增项 | 现代极简 / 刚改改善<br/>主流板式全屋定制门店 | 立面 `W × H × 投影基价` + 百隆抽屉/灯带/特殊门型/石材台面增项。 |
| **`"unfolded_carcass_plus_door"`**<br/>展开柜体+混油门分离 | 法式 / 老钱 / 美式 / 轻奢混油木皮<br/>中高端定制木作厂 | **柜门分离**：免漆多层内胆按 `投影 × 展开系数(默认 3.8)` 计展开面积 + 实木复合混油/木皮柜门按立面投影单算 + **同色混油见光侧板/收口板单列**；**中厨地柜/吊柜/高柜与三卫浴室柜统一按延米计价**。 |

> **内部核价锚点（`LOD 350` 大板拆单成本底线）**：报表中附带的 `1220×2440` 大板张数与工厂物料底价仅代表**代工厂板材五金成本底线（OEM Cost Floor）**，供设计师内部评估供应商毛利与谈单空间，不可直接当门店零售价对外报价。

### 2. 几何净量转商业结算量的 6 项工艺开关 (`craft_factors`)
- **隐形木作三件套**（混油/法式/老钱风格必开）：
  1. `include_archway_casings: true`：自动提取无门垭口双面木套及入户门单面内木套延米；
  2. `include_window_casings: true`：自动提取客餐厅公区造型木窗套延米（含弧形余量）；
  3. `include_door_overheight: true`：层高/边吊较高户型的室内木门超高防变形工艺加价，配合默认 `skirting_waste_factor: 1.12`（实木踢脚线定尺裁切与碰角损耗）。
- **干区地板通铺免过门石**：`threshold_mode: "wet_and_entry_only"`（卧室门与干区过道木地板无缝通铺，仅厨卫湿区交界及入户门计天然石材过门石）。
- **转角与圆弧淋浴房双边展开**：引擎对 `shower_l` / `shower_arc` 自动按 `(W + D) × H` 展开玻璃周长算量（一字屏风 `shower_3panel` 按 `W × H`）。
- **窗台石挂耳余量**：`sill_ear_mm: 35.0`（每樘连体窗台左右各伸出墙面 `35mm` 耳朵）。
- **法式顶角/灯带成品石膏线**：古典/法式/老钱风格开启 `include_gypsum_moulding: true`，自动提取干区与厨房顶角线及藻井灯带线延米。
- **湿区地漏与暗装阀芯预埋**：`include_floor_drains: true`（按卫浴干湿双地漏+家政湿区自动计个）；高定卫浴采用墙出水龙头与暗装花洒时开启 `include_concealed_valve_install: true`。
- **水电点位实测联动（`VariantState.mep`）**：当 `state.json` 填写了结构化 `mep`（点位与回路，见 [mep-rules](../mep-rules/SKILL.md)）时，`hd quote` 自动将开关插座面板由“按房间数粗估”升级为**按实测点位计数**，并在水电隐蔽工程算式中溯源真实回路数与给排水点位；未填写时自动兼容回退按面积估算。
- **非标输入估算比例声明**：当 `BaseShell.underlay_meta.quality_grade == "estimated_scale"` 时，报价摘要自动附加“估算比例，开工前须现场复尺”提示。

---

## 四、标准执行流程与透明交付规范

```bash
# 1. 复制本技能模板并在方案目录生成针对本项目标段与风格校准的 quote_profile.json
#    模板路径: skills/project-quotation/templates/quote_profile.template.json
#    内置城市/渠道参考单价包: skills/project-quotation/presets/rate_cards/shanghai_2026.json

# 2. 运行确定性报价引擎（严禁手算金额）
hd quote variants/<variant_id>/state.json \
  --profile variants/<variant_id>/quote_profile.json \
  --rates skills/project-quotation/presets/rate_cards/shanghai_2026.json \
  -o variants/<variant_id>/quotation/
```

**强制透明交付规范**：向设计师或业主汇报报价结果时，除给出三大板块与总造价外，**必须同步列出**：
1. **《本次测算包含范围 vs 标段外需另行预留清单》**（读取 `quotation_shanghai.json` 中的 `scope_notes`，明示外窗更换、暖通净水智能主机、活动家具家电是否包含）；
2. **《关键工艺与计价口径说明》**（说明所选用的木作计价体系、墙面乳胶漆/艺术漆配比及商务渠道折扣/管理费/税率口径）。

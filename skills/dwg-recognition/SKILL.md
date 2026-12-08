---
name: dwg-recognition
description: 非标 CAD 图纸（一图多稿、动态块、乱图层、异形飘窗、斜墙楔形、非闭合台面）的 1:1 提取、消歧与结构/家具还原指南。在解析 `.dwg`/`.dxf` 构建 `base_shell.json` 或还原原始设计方案 `state.json` 时使用。
---

# 非标 DWG/DXF 识图、消歧与 1:1 还原规范

本工具链遵循 **「工具做 1:1 无损几何提取与量化核验，复杂语义消歧交给多模态 AI」** 原则，禁止用硬编码图层白名单静默丢弃图元。

## 一、前置门禁：核查 `candidates.json["fidelity_audit"]`
1. **`scale_audit.is_1to1_mm`**：核对 `DIMENSION` 实测几何距离与标注文本比值（`scale_ratio_median ≈ 1.0`）。
2. **`completeness_audit.fidelity_ok`**：确认 `missing_block_inserts == 0`（动态衣柜、洁具、窗帘块必须由 `ODAFileConverter` 完整展开）。

## 二、联合判读 `preview_1to1.png`、`annotated.png` 与 `candidates.json`
- **`inserts[]`**：已过滤隐藏动态块状态并提取真实可见包围盒 `bbox_mm`、`size_mm` 与旋转角 `rot_deg`（含 `50mm+` 细窄窗帘块与墙装花洒五金块）。
- **`polylines[]` & `lines[]`**：圆弧凸度已按 `12mm` 步长折线化；`furniture_hints[]` 同时收录闭合框（`"rect"` / `"circle"`）与长度 `>= 450mm` 的非闭合室内构件线（`"open_line"`）。
- **`elevation_hints`**：自动提取原图层高、梁底与窗台标高标注及结构梁虚线候选框，直接对接 [elevation-and-3d-staging](../elevation-and-3d-staging/SKILL.md)。

## 三、五大高频 CAD 识图陷阱与标准消歧法则

1. **外挑空调机位/屋檐轮廓 vs 真实围护门窗**
   - 设备阳台或露台外圈常见 `240~280mm` 双线悬挑梁板/百叶护栏轮廓（无 `HATCH` 承重填充），内圈 `80~120mm` 多线才是真实的推拉门（`sliding_door`）与转角窗（`window`）。切勿将外挑板误识别为封闭实墙吞没门窗。

2. **多段连续转角窗 / U 型三面飘窗 / 弧形落地窗**
   - L 型转角窗、U 型飘窗（北+西+南三段）与分段拟合弧形窗，各段墙体中心线端点必须精确首尾相接（误差 `< 1mm`）并保持相同墙厚与标高，使 2D 斜接融合与 3D `Z-band` 切洞自动消除转角假柱。
   - **飘窗内沿封闭线**：U 型飘窗内侧连接南北翼墙的单根 `M门窗` / `G固定家具` 直线，代表高 `450mm` 的**飘窗石材地台**（需建为 `symbol: "sill"` 构件，而非留空地面）。

3. **贴墙非闭合多段线（Open Polylines）还原完整台面与隔断**
   - 设计师画厨房操作台、洗衣台或淋浴房时，常只画朝向室内的单根折线（靠墙侧直接借用原始墙线，因此 `closed == false`）。
   - 检查 `furniture_hints` 中的 `"open_line"` 项：结合相邻墙体内边线将其闭合成完整的 L 形/U 形地柜（设相同 `*_counter` 的 `group_id`）或淋浴房（区分三段屏、圆弧角与 L 型双面屏）。

4. **斜墙内侧找平楔形区（严禁用阶梯矩形硬凑三角形）**
   - 当外墙倾斜（如主卧北斜墙），设计师会在内侧画一条水平基准线用于拉平床头背景墙或定制衣柜背板。
   - 该水平线与斜墙内沿围成的是**直角三角形或直角梯形**：必须使用 `Wall.polygon_mm` 或 `SceneItem.polygon_mm` 填入精确多边形顶点，严禁用两三段矩形墙拼出阶梯状锯齿与残留白缝。

5. **厚墙深窗龛内嵌窗帘与门洞归属**
   - 部分卧室窗扇靠外墙外沿安装（仅占外侧 `100mm`），内侧 `180mm` 窗龛内嵌有 `C窗帘` 波浪块。建模时须使用 `placement.mode = "in_opening"`（或设 `z_mm = sill_mm + 2`），配合窗洞标高区间扣除即可零碰撞落位。
   - 拐角处房门务必核对门垛（`60~100mm` 小短墙）与开启弧圆心，确认门洞归属在正确宿主墙上。

## 四、底图与方案双重叠图门禁
- 底图完成后必跑 `hd overlay <raw.dwg|dxf> --sheet <id> --base base/base_shell.json [--gap 2000] -o base/overlay/` 核查四象限图（`wall_hatch_recall >= 0.98`）。
- 方案完成后必跑 `hd overlay <raw.dwg|dxf> --sheet <id> --base base/base_shell.json --state variants/<v>/state.json [--gap 2000] -o variants/<v>/overlay/` 并按 [cad-visual-qa](../cad-visual-qa/SKILL.md) 核查 `unmodeled_diff.png`。

## 五、尺寸链核对与不确定性显式沉淀（`dim_chains` & `uncertainties`）
- **主干尺寸链录入**：将原图外围主干尺寸链写入 `BaseShell.dim_chains`（轴线尺寸标 `ref: "center"`，墙面/洞口净距标 `ref: "face"`），并在图上标注了房间面积时填写 `RoomPoly.expected_area_m2`。`hd solve-check` 会逐刻度对账并自动识别原图自身矛盾（`DIM_CHAIN_CONFLICT`）。
- **不确定性显式打标**：图上无法 100% 确认的承重墙（如原图全墙涂黑）标 `Wall.bearing_source: "inferred"`，看不出窗台高/开向的洞口标 `Opening.unsure: true`，所有推断项与图纸自相矛盾项统一记录在 `BaseShell.uncertainties`，由 `hd bundle` 自动汇总进「待确认清单」。

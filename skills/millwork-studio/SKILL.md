---
name: millwork-studio
description: 独立单柜木作深化工作台（LOD 350）与人工可复核交付边界规范。在检查全屋柜体立面防漏（`hd millwork-elevations`）或对重点定制柜进行真实板厚、内构分格、五金灯带、微爆炸图与四合一施工图深化（`hd millwork-studio`）时使用。
---

# 独立单柜木作深化工作台与人工可复核边界规范 (`millwork-studio`)

定制木作（通顶书柜、多宝博古柜、餐边酒柜、西厨水吧高柜、主卧衣柜）的内部板件工艺与全屋漫游场景分属完全不同的几何粒度。本技能规定**全屋模型与单柜深化彻底解耦**的双层架构，以及**严守人工可复核底线**的工程交付边界。

---

## 一、核心架构原则：全屋户型与单柜深化彻底解耦

1. **全屋 `scene.blend` 保持 LOD 200 轻量漫游级**：
   - 全屋模型仅表达柜体精确三维占位、门板分缝、开放壁龛、台面石材与踢脚收口，确保全屋鸟瞰、多房间白模/光追（见 [clay-first-pbr-staging](../clay-first-pbr-staging/SKILL.md)）与 SketchUp 整屋漫游保持秒级迭代，专注空间比例与软硬装搭配。
2. **定制柜深化一律走独立单柜工作台 `hd millwork-studio`（LOD 350 真板件级）**：
   - 凡进入板件级木作深化（`18mm` 柜体立板/层板、`25mm` 加厚外框与台面板、`9mm` 开槽背板、圆弧包柱外包裹、层板前口暗藏 `3000K` 铝槽灯带、`Ø35mm` 缓冲铰链五金、24V 变压器检修位、去门审查内构、微爆炸装配拆解），**一律由独立单柜工作台生成**。
   - 单柜 `.blend` **~1 秒**极速建完，**3~4 秒**即可出齐三态光追棚拍与微爆炸白模图；**绝不允许**将单柜内部百余块板件与五金塞回全屋大模型拖慢整屋迭代！

---

## 二、标准两步深化流程与 CLI 命令

### 第一步：全屋前期 2D 木作立面防漏自检（`hd millwork-elevations`）
在启动单柜深化或 3D 光追前，先跑全屋或单房间立面展开图：
```bash
hd millwork-elevations variants/<v>/state.json -o variants/<v>/elevations/
# 仅刷新单个房间立面：
hd millwork-elevations variants/<v>/state.json --room kitchen -o variants/<v>/elevations/
```
- 产出各房间 `<room_id>_elevations.svg` 与全屋汇总 `all_millwork_elevations.svg`。
- **必检四项**：
  1. 高柜/吊柜顶面是否齐平房间边吊标高线 `SOFFIT`（消除琥珀色 `GAP` 卫生积灰缝标注）；
  2. 厨房、西厨、书房、卫生间是否漏建顶部吊柜、油烟机吊柜或镜柜；
  3. 浅上柜退台（如 `D=350`）与下部深地柜进深层次是否正确标注；
  4. 窗洞标高（`SILL` / `TOP`）及嵌入式电器（`HOOD / STEAM / OVEN / FRIDGE`）位置是否合理。

### 第二步：单柜 / 联柜独立 LOD 350 深化（`hd millwork-studio`）
```bash
# 从方案 state.json 提取重点定制柜尺寸，一键生成独立模型、三态棚拍与四合一图纸（支持 --unit 过滤与 --samples 28）：
hd millwork-studio --state variants/<v>/state.json [--unit <filter>] [--samples 28] -o variants/<v>/millwork_studio/

# 指定独立单柜参数文件 unit_spec.json 深化（支持 --script-only 仅生成脚本）：
hd millwork-studio --spec unit_spec.json -o variants/<v>/millwork_studio/

# 调整分格/板厚后仅重出四合一图纸与拆单表（< 2 秒极速刷新，跳过 Blender 渲染）：
hd millwork-studio --spec unit_spec.json --drawings-only -o variants/<v>/millwork_studio/
```

---

## 三、标准交付物解读（每组定制柜独立子目录）

1. **独立三维模型与 SketchUp 双态一键脚本**：
   - `<unit_id>.blend` / `<unit_id>.glb` / `<unit_id>.dae`；
   - `import_cabinet_skp.rb`：在 SketchUp 中自动按内构板件（`01_木作柜体内构板件_Carcass`）与门板格栅（`02_木作门板格栅_Doors`）分图层，并建立 **`01_闭门完整外观` / `02_去门内部板件审查`** 双场景标签页，方便设计师与业主一键隐去柜门核对内部分格。
2. **三态高清独立棚拍图**：
   - `01_闭门外观棚拍_PBR.jpg`：闭门整体比例、门缝分格、木纹顺纹与圆弧包柱质感；
   - `02_去门内构五金_PBR.jpg`：去门后的真实 `18/25/9mm` 板件咬合、活动层板、暗藏灯带、缓冲铰链与 24V 电源检修仓；
   - `03_板件微爆炸拆解_白模.png`：外框包裹 + 内胆柜体 + 背板 + 门板的轴测微爆炸装配关系白模。
3. **四合一木作深化总装图（直出 `.svg` / `.png` / `.dxf` / `.dwg`）**：
   - `<unit_id>_四合一木作深化施工图.{svg,png,dxf,dwg}`：单张标准图框内完整集成：
     - **闭门正立面图**（外形总尺、踢脚高度、门扇开启方向虚线）；
     - **去门内构与水电点位立面图**（每一格**净宽 × 净高**毫米标注、活动层板标示、灯带与 24V 变压器预留电源点位）；
     - **`1-1` 水平横剖面图** & **`A-A` 竖向纵剖面图**（真实板厚咬合、背板拉槽退距、台面挑檐与灯槽截面）；
     - **板材规格面积与五金配件定额汇总表**。
4. **板件开料与五金拆单表**：
   - `<unit_id>_板件开料与五金拆单表.csv`（列明各板件名称、材质厚度、长宽尺寸、封边要求及铰链/灯带/变压器用量）与交互式 HTML 总览页 `客厅木作独立深化工作台.html`（其大板与五金用量亦可为 `hd quote` 提供 LOD 350 工厂底价核对参考，详见 [sketchup-export-preview](../sketchup-export-preview/SKILL.md)）。

---

## 四、人工可复核质量边界铁律（Human-Verifiable Quality Boundary）

> **铁律：默认交付边界必须停在「设计师与业主肉眼可直观复核」的四合一总装图、去门内构净空图、`1-1` 横剖面、`A-A` 纵剖面图与开料拆单 CSV（默认 `experimental_cnc_panels=False`）。**

1. **严禁默认向普通用户主推无工厂对标的 CNC 分件排孔图与大板套料图**：
   - 全屋定制落地工厂的加工工艺高度绑定具体设备与五金品牌（例如不同品牌三合一偏心连接件孔距、封边机预铣余量、PUR/激光封边胶线补偿、开料机锯片/铣刀刀补参数及大板修边余量各不相同）。
   - 在**未确认具体合作工厂五金与设备工艺参数**前，单板排孔坐标与 `1220×2440` 大板套料图既难以由设计师/业主凭肉眼复核真伪，又极易造成「可直接跳过工厂审图上机生产」的工程误导，因此**严禁作为常规默认主推交付物**。
2. **显式实验性开关例外（`--experimental-cnc-panels`）**：
   - 仅当**已明确对标落地工厂五金孔位/封边/锯缝工艺参数**，或用户**明确要求**生成实验性板件排孔与大板开料排版参考时，才显式传入 `--experimental-cnc-panels`；
   - 输出时**必须在说明中醒目声明**：「实验性 CNC 分件孔位图与大板套料图基于通用默认工艺参数生成，正式下单投产前必须交由落地定制工厂拆单师按本厂五金规格、封边预铣余量与开料机刀补参数复核校准」。

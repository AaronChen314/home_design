---
name: interior-rules
description: 室内空间人体工学、相对摆放原语、专用构件符号（`symbol`）、连续台面融合、窗龛内嵌（`in_opening`）与异形楔形木作（`polygon_mm`）建模规范。在编写或修改 `variants/<v>/state.json` 时使用。
---

# 室内空间强排规则与构件建模规范 (`interior-rules`)

编写 `state.json` 时，所有尺寸单位均为毫米（`mm`）。基础通道宽度与家具前方预留净距详见同目录参考表 [ergonomics_core.md](file:///Users/aaron/Documents/github/home_design/skills/interior-rules/ergonomics_core.md)。

## 一、优先采用确定性相对摆放原语（`PlacementSpec.mode`）
- **`against_wall` / `fill_wall` / `corner`**：贴墙或转角摆放，求解器自动根据房间内法线计算 `rot_deg`（局部 `+Y` 朝向室内正面，`-Y` 贴靠墙面）。
- **`in_front_of` / `behind` / `beside_left` / `beside_right`**：围绕主家具（如餐桌配 6 把餐椅、双人床配左右床头柜与床尾凳、沙发配屏风与茶几）成组联动摆放。
- **`in_opening`（窗龛内嵌原语）**：针对厚墙深窗洞内嵌的窗帘、纱帘或窗台坐垫，指定 `opening_id` 与 `align: "start" | "end" | "center"`，求解器自动吸附至窗洞室内侧、继承窗洞切向旋转角并将 `z_mm` 抬升至窗台面之上，零三角函数手算且自动豁免窗洞标高区间内的墙体碰撞。

## 二、显式声明 `symbol` 与 `lod200.front_style`（杜绝名称耦合）
为保证 2D CAD 符号与 3D 模型样式不受中文起名影响，特殊构件应显式填写 `symbol`：
- **软装与立面装饰**：`"curtain"`（布帘）、`"sheer"`（透光纱帘）、`"feature_wall"`（木格栅软包背景墙）、`"sill"`（飘窗石材地台/窗台石）、`"screen"`（折扇屏风）、`"fireplace"`（壁炉）。
- **厨卫与睡眠细分**：`"sink_cabinet"`（带水槽龙头地柜）、`"cooktop_cabinet"`（带双头灶具地柜）、`"shower_3panel"`（三段平开淋浴屏）、`"shower_l"`（L 型转角淋浴屏）、`"shower_arc"`（圆弧转角淋浴屏）、`"tatami"`（榻榻米地台床）；花洒安装墙面可通过 `asset_id` 附加 `"head_l"` / `"head_r"` 指定左/右侧墙（默认背墙）。
- **柜门立面造型（`lod200.front_style`）**：
  - `"solid_doors"`（默认封闭门板，用于衣柜、储物柜、地柜）；
  - `"open_shelf"`（开放层板格架，用于客厅主书柜、多宝博古柜、展示格）；
  - `"glass_doors"`（通透玻璃柜门，用于酒柜、餐边展示柜）。

## 三、连续台面无缝融合与三维分层规则
1. **连续 L/U 形低矮台面融合**：同一空间内高度 `<= 950mm` 的相邻地柜（如水槽台+转角台+灶具台），统一设置含 `"counter"` 的 `group_id`（如 `"kitchen_nw_counter"`），2D 渲染器会自动布尔合并外轮廓并隐藏内部接缝框线。
2. **三维 Z 轴分层免碰撞**：校验器支持真实 3D 高度区间 `[z_mm, z_mm + height]` 判定——飘窗地台（`0~450mm`）上方叠放窗帘（`z_mm: 452`），或地柜（`0~850mm`）上方悬挂吊柜（`z_mm: 1500`）均合法通过。
3. **斜墙异形木作（`polygon_mm`）**：遇到斜墙找平背景墙或衣柜背部三角封板，直接填入精确多边形世界坐标 `polygon_mm`，2D 自动裁剪格栅纹理、3D 自动拉伸实体楔形基板。

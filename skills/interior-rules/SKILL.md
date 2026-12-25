---
name: interior-rules
description: 室内空间人体工学、相对摆放与台面吸附原语（`on_top_of`）、定制木作齐边吊与竖向分舱（`lod200.align_top` / `lod200.bays`）、三维竖向碰撞校验规则及异形楔形木作（`polygon_mm`）规范。在编写或修补 `variants/<v>/state.json` 时使用。
---

# 室内空间强排规则与构件建模规范 (`interior-rules`)

编写或通过 `hd room-view` / `hd item-patch` 修改 `state.json` 时，所有尺寸单位均为毫米（`mm`）。基础通道宽度与家具前方预留净距详见同目录参考表 [ergonomics_core.md](ergonomics_core.md)。

## 一、确定性相对摆放与三维表面吸附原语（`PlacementSpec.mode`）
- **`against_wall` / `fill_wall` / `corner`**：贴墙、满墙居中或双墙转角摆放，求解器自动根据房间内法线计算 `rot_deg`（局部 `+Y` 朝向室内正面，`-Y` 贴靠墙面）。
- **`in_front_of` / `behind` / `beside_left` / `beside_right`**：围绕主家具（如餐桌配 6 把餐椅、双人床配左右床头柜与床尾凳、沙发配茶几与边几）成组联动摆放。
- **`on_top_of`（自动 3D 台面/床垫面 Z 轴吸附原语）**：
  - 用于将台灯、花瓶、托盘、装饰画摆件、显示器或抱枕搭毯精确放置在宿主家具（`target_item_id`）台面之上，其中 `offset_mm` 控制左右横向偏移，`gap_mm` 控制前后纵向偏移；
  - 求解器会自动解算目标高度：对书桌、餐桌、茶几、餐边柜与榻榻米（`symbol: "tatami"`）自动吸附至顶面 `target.z_mm + target.height_mm`；对成品双人床/单人床（`category == "bed"`）自动识别床头板总高并吸附至床垫上表面 `min(height_mm * 0.56, 565mm)`，彻底避免床上软装悬空浮在床头靠背顶端。
- **`in_opening`（窗龛内嵌原语）**：针对厚墙深窗洞内嵌的窗帘、纱帘或窗台坐垫，指定 `opening_id` 与 `align: "start" | "end" | "center"`，自动吸附至窗洞室内侧、继承窗洞切向角并抬升至窗台面之上，自动豁免窗洞标高区间内的墙体碰撞。

## 二、显式声明 `symbol` 与 `lod200` 定制木作竖向架构
1. **显式构件符号 `symbol`（杜绝中文名称耦合）**：
   - **软装与立面硬装**：`"curtain"`（布帘）、`"sheer"`（透光纱帘）、`"feature_wall"`（木格栅护墙背景墙）、`"sill"`（飘窗石材地台/窗台石）、`"screen"`（折扇屏风）、`"fireplace"`（大理石壁炉）。
   - **厨卫、书房与睡眠定制**：`"sink_cabinet"`（水槽龙头地柜）、`"cooktop_cabinet"`（灶具地柜）、`"wall_cabinet"`（标准悬挑吊柜）、`"hood_wall_cab"`（油烟机包覆吊柜）、`"study_wall_cab"`（书房悬挑书柜/吊柜）、`"open_shelf"`（开放层板格架）、`"tatami"`（榻榻米地台床）、`"tatami_wardrobe"`（榻榻米上方连接衣柜）、`"integrated_study_desk"`（一体化悬挑书桌柜）、`"shower_3panel"` / `"shower_l"` / `"shower_arc"`（三段平开/L 型/圆弧淋浴屏，花洒侧墙可通过 `asset_id` 附加 `"head_l"` / `"head_r"` 指定）。
2. **柜门立面造型（`lod200.front_style`）**：
   - `"solid_doors"`（封闭门板）、`"open_shelf"`（全开放层板）、`"glass_doors"`（玻璃展示门）、`"middle_open"`（中空留龛上下柜门，如玄关柜/餐边柜）、`"curio_grid"`（多宝博古分格）。
3. **梁底标高约束（`FixedObstacle.soffit_z_mm`）与柜顶自动齐边吊（`lod200.align_top`）**：
   - 在 `base_shell.json` 的 `fixed_obstacles` 中，结构梁（`kind: "beam"`）可通过 `soffit_z_mm` 声明真实梁底标高（可从 `hd parse-dwg` 的 `elevation_hints` 获取，见 [elevation-and-3d-staging](../elevation-and-3d-staging/SKILL.md)），求解器会自动将该房间目标吊顶标高收敛至梁底；
   - 定制高柜、通顶衣柜与顶部吊柜应设置 `lod200.align_top: "soffit"`（自动齐平所在房间边吊/梁底标高）或 `"ceiling"`（直通结构顶板），由求解器自动根据底标高 `z_mm` 反算并写回精确柜高，根除手算误差。
4. **定制高柜竖向分舱序列（`lod200.bays: list[MillworkBaySpec]`，对接 `hd millwork-elevations` 与 [millwork-studio](../millwork-studio/SKILL.md)）**：
   - 自下而上精细定义餐边水吧柜、西厨电器高柜、浴室镜柜组合的每一层分舱：
     - `kind`：`"base_doors"`（下柜门）｜`"drawers"`（抽屉组）｜`"open_niche"`（中空操作壁龛）｜`"upper_doors"`（顶部吊柜门）｜`"appliance_slot"`（内嵌厨电仓）｜`"mirror_cabinet"`（卫浴镜柜）；
     - `height_mm`：单舱高度（留空 `null` 时自动均分扣除踢脚后的剩余净高，配合 `align_top: "soffit"` 极其丝滑）；
     - `depth_mm`：分舱独立进深（例如下柜 `600mm`、中空龛与浅上柜设 `depth_mm: 350` 防碰头退台）；
     - `appliance`：`"oven" | "steam_oven" | "microwave" | "coffee" | "hood" | "fridge"`；以及 `backlit: true`（壁龛暗藏灯带）、`stone_backsplash: true`（奢石防溅背板）。
5. **三大空间柜体立面约定俗成默认标准（无视觉参考图自主方案默认项；若有参考效果图/VR/原方案输入，一律按实景造型与 [custom-millwork-design](../custom-millwork-design/SKILL.md) 还原）**：
   - **客厅默认通顶收纳（无参考图自主设计时）**：无特定参考造型时，客厅电视柜、展示柜、收纳墙默认建为**通顶满墙高柜（`height_mm = 2400~2610mm` 齐平边吊/内墙高，进深 `380~420mm`，主电视段设 `lod200.front_style = "middle_open"` 留空龛，柱面设 `180~220mm` 浅柜包柱拉平）**，一般不建孤立 `400~550mm` 落地矮电视柜（若参考图/VR 明确为悬浮电视柜+抽屉地台造型则忠实按实景建；注意主电视段若需留中空龛与门板分缝，应保持标准矩形 `polygon_mm: null`，柱角收口另用独立窄段拼接，避免整块异形 `polygon_mm` 退化为无龛实心体块）。
   - **卧室严格区分「床尾半高矮柜」与「单列横抽斗柜」**：
     - **床尾半高矮柜（床尾柜 / 床尾边柜）**：正对床尾布置的横向宽柜，宽 `1200~2000mm`、深 `400~430mm`、**高 `750~820mm`（推荐 `760~780mm`）**，`door_count >= 3` 左右竖分门构造（严禁混名为“斗柜”）；
     - **斗柜（四斗柜 / 五斗柜）**：**单列上下叠排横抽构造（`一列横抽`）**，宽 `800~1050mm`、深 `440~480mm`、**高 `960~1150mm`（推荐 `1050~1100mm`，显著高于床尾半高矮柜）**，在 `lod200` 中须设 `door_count: 1` 并配置 4~5 层 `bays: [{"kind": "drawers", "door_count": 1}, ...]`，使 3D 白模与 2D 立面真实生成一列上下叠排的横抽抽面而非左右竖开门板；紧凑卧室（床尾至墙总净距 `< 1050mm`）不设落地柜。
   - **厨房地柜 + 吊柜必须成套配置**：所有非外窗实墙面的厨房地柜（`height_mm = 880mm`）上方，**必须成套建立悬挑吊柜（`symbol: "wall_cabinet"`）与灶台上方油烟机包覆吊柜（`symbol: "hood_wall_cab"`）**，标准参数 `z_mm = 1550~1600mm`、顶标高齐平 `+2400mm` 或 `align_top: "soffit"`、进深 `350mm`（`300mm` 浅地柜上方取 `290~300mm`）、`min_front_clearance_mm: 0.0`，独立冰箱（`1850mm` 高）上方宜配齐平冰箱顶柜（`z_mm = 1860mm`）；注意吊柜 `-Y` 背板须紧贴实墙（`rot_deg` 法线朝向室内）且完全避让外窗与门洞（防触发 `WALL_CABINET_BLOCKS_WINDOW` 与 `WALL_CABINET_OVERHANGS_WALL`）。

## 三、连续台面融合、异形木作与三维竖向校验铁律
1. **连续 L/U 形低矮台面融合**：同一房间高度 `<= 950mm` 的相邻地柜统一赋予含 `"counter"` 的 `group_id`（如 `"kitchen_nw_counter"`），2D 自动布尔合并外轮廓消除接缝线。
2. **斜墙异形楔形木作（`polygon_mm`）**：斜墙找平背景墙或衣柜背部三角封板直接填入精确世界坐标多边形顶点 `polygon_mm`，2D 自动裁剪填充、3D 自动拉伸实体楔形基板。
3. **`hd solve-check` 三维竖向空间校验三大规则（`vertical_3d`）**：
   - **`CABINET_NEAR_SOFFIT_GAP`（`warning`）**：顶面标高 `>= 1900mm` 的高柜/吊柜距房间边吊底面 `soffit_z_mm` 残留 `15~180mm` 尴尬积灰缝——应设 `lod200.align_top = "soffit"` 或补齐柜高；
   - **`WALL_CABINET_BLOCKS_WINDOW`（`warning`）**：安装标高 `z_mm >= 1000mm` 的悬挑吊柜在水平与竖向同时侵入外窗洞口，遮挡自然采光——应缩短柜宽、移出窗洞或改布无窗实墙；
   - **`VERTICAL_3D_OVERLAP`（`error`）**：同一房间内两个悬空构件（`z_mm > 50mm`，自动豁免窗帘/纱帘/地毯）发生真实三维体积穿插——必须错开安装标高 `z_mm` 或水平位移清零报错。
4. **`hd solve-check` 扩展实用防呆规则（`ergo_extra` + `dim_chains` + 快照保护）**：
   - **`TALL_ITEM_BLOCKS_WINDOW`（`warning`）**：落地高柜/冰箱/书架（顶高高于窗台）距窗洞 `400mm` 内遮挡采光；
   - **`SLIDING_DOOR_BLOCKED`（`warning`）**：推拉门洞前 `400mm` 通行与轨道区被柜体或家电压住；
   - **`CURTAIN_ZONE_BLOCKED`（`warning`）**：窗帘/纱帘前 `150mm` 内紧贴高于 `600mm` 的落地家具（自动豁免床头柜/飘窗台）；
   - **`ROOM_AREA_MISMATCH`（`warning`）**：当 `RoomPoly.expected_area_m2` 已标注时，实测净面积误差超 `max(0.4㎡, 6%)` 自动报警，抓出两房漏墙合并或隔墙偏移；
   - **`COUNT_DROP_WARNING`（`warning`）**：对比 `.snapshots/` 最新通过快照，若墙数或构件数骤减立即提醒，防止整文件改写误删。

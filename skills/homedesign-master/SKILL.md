---
name: homedesign-master
description: 全平层家装设计标准作业流与 `hd` CLI 工具编排总纲。在收到单平层户型图（DWG/DXF）、改造需求或需要生成多方案平面、1:1 叠图对账、木作立面防漏、白模先行 3D 光追渲染、单柜木作深化、上海三档全案报价（`hd quote`）及零断链交付包时使用。
---

# 全平层家装设计标准作业流（「总—分—总」闭环范式）

所有空间几何解算、1:1 图纸渲染、碰撞校验、未建模差分对账、立面展开与无头 3D 渲染均由确定性 CLI `hd` 执行；AI 负责多模态识图消歧、审美方案决策与依据精确毫米级诊断做闭环修正。

## 一、环境自检
开始项目前运行 `hd doctor`，检查 `pydantic`、`shapely`、`ezdxf` 及外部二进制 `oda_converter`（保障动态块 100% 展开）、`rsvg_convert`、`blender`、`sketchup` 可用状态；若缺失关键二进制，按返回的 `install_hints` 提示或协助安装。

## 二、七步标准作业法（含四大硬性质量门禁）

1. **一图多稿拆图与 1:1 结构底图对齐（门禁一：底图叠图复核 / 非标输入分流）**
   - **DWG/DXF 输入**：运行 `hd inspect-dwg <raw.dwg|dxf> -o inputs/` 选定目标子图 `sheet_id`，运行 `hd parse-dwg` 并阅读 [dwg-recognition](../dwg-recognition/SKILL.md) 构建 `base/base_shell.json`（录入主干 `dim_chains` 与 `expected_area_m2`），过 `hd overlay` 四象限门禁；
   - **非 DWG 输入（彩图 / 手机拍照 / PDF / 手绘草图）**：阅读 [image-pdf-ingestion](../image-pdf-ingestion/SKILL.md)，用 `hd ingest` 做极薄 EXIF 摆正/可选 4 点拉平/PDF 渲染后由 AI 直落 `base/base_shell.json`，显式标注 `underlay_meta.quality_grade` 与 `uncertainties`（非 `cad_1to1` 不强卡 CAD 召回门禁，改走 `dim_chains` + 面积对账）。

2. **全拆裸壳、虚线区域分割与顺梁平柱土建骨架确认（门禁一点五：严禁越级砌墙或摆家具）**
   - 必须先完整阅读 [spatial-design](../spatial-design/SKILL.md) 及其参考表 [component_siting.md](../spatial-design/references/component_siting.md)、[room_playbook.md](../spatial-design/references/room_playbook.md)（多楼层/复式/别墅项目须同步阅读 [multifloor_and_villa.md](../spatial-design/references/multifloor_and_villa.md)）。
   - **过程留痕与版本不可覆盖纪律**：不同子阶段必须分目录独立演进（`v0_gutted_*` 全拆裸壳 → `v*_zoning_*` 纯虚线区域分割与动线 → `v*_skeleton_*` 土建顺梁平柱砌墙骨架 → `v*_furnishing_*` 家具强排），严禁原地覆盖旧阶段成果；`hd solve-check` 自动将每次校验的 `state_<pass|fail>_*.json` 与 `layout_<pass|fail>_*.png/.svg` 归档至 `.snapshots/`，完整保留所有过程记录。
   - **子阶段 A · 全拆裸壳（`v0_gutted_*`）**：拆净全部非承重内墙与多余门垛，暴露真实承重墙柱、顶面结构梁虚线（`beam`）、排污立管/烟道与沉箱红线。
   - **子阶段 B · 纯虚线功能区域分割讨论（`v*_zoning_*`，`new_walls: []`, `items: []`）**：**讨论区域分割时严禁提前画 `new_walls` 实墙**！在全拆裸壳底图上统一用**彩色虚线分区框 + 一日生活动线箭头**划分各功能区与面积配比，使底层结构梁虚线与独立柱 100% 清晰可见不被假墙遮挡，并标明哪些边界未来采用“以柜代墙 / 全玻 / 护栏 / 免短翼墙”。
   - **子阶段 C · 土建顺梁平柱砌墙骨架（`v*_skeleton_*` 门禁 A，`items: []`）**：**仅在虚线区域分割经用户拍板定稿后**，方可落位 `new_walls` 与 `new_openings`——严格执行 [spatial-design](../spatial-design/SKILL.md) 的**「少砌墙（衣帽间/储物间以柜代墙、外置洗手台不砌多余短翼墙）+ 顺梁平柱厚薄分级（梁下墙/接柱主墙匹配梁柱 `200–240mm` 包梁平柱消除阴阳角错台，无梁次级隔墙 `100–120mm`）+ 平开门贴垂直实墙」**，跑通 `hd solve-check`（`0 errors`）并经用户确认骨架后，再进入第 3 步摆放家具与定制柜。

3. **全屋软硬装深化、共享白名单资产复用与低上下文微调**
   - 阅读 [interior-rules](../interior-rules/SKILL.md) 与 [furniture-3d-assets](../furniture-3d-assets/SKILL.md)：
     - **活动家具与布艺绿植软装优先查仓库共享白名单库 `assets_library/`**：先运行 `hd asset-library list`（**41 件**预核验 `.blend/.glb` 双格式家具、厨电、洁具、灯具、布料褶皱床品/抱枕及自然绿植花艺资产，渲染器支持零拷贝自动回退 `<repo_root>/assets_library/`）；仅当共享库未覆盖时，再用 `scripts/build_soft_assets.py` 或 `hd asset-search` + `hd asset-fetch` 下载并检查 `hygiene_report.json` 与 `<asset_id>_quad_preview.png` 四向正交朝向图，**严禁用几何方块拼凑沙发、床品、抱枕、单椅或植物**；
     - **定制柜与硬装造型走参数化精描**：优先使用相对摆放原语（`against_wall`、`corner`、`in_front_of`、`beside_left/right`、`behind`、`on_top_of`、`in_opening`），显式声明 `symbol`、`lod200.front_style`、`lod200.align_top: "soffit"` 与竖向分舱 `lod200.bays`；连续 L/U 形地柜统一赋予 `*_counter` 的 `group_id`，斜墙楔形区使用 `polygon_mm`；
     - **单房间局部迭代省 90% 上下文 Token**：进入局部调优时，用 `hd room-view variants/<v>/state.json --room <room_id>` 查看约 30 行紧凑单房切片（墙洞、边吊标高、构件高程与单房诊断），并用 `hd item-patch variants/<v>/state.json --id <item_id> --set '{...}'` 执行增量深合并与自动复验，避免反复通读与重写整份大型 `state.json`。

4. **全屋碰撞体检与零遗漏差分核验（门禁二：`unmodeled_diff.png` 清零）**
   - 运行 `hd solve-check variants/<v>/state.json` 修正所有平面净距与三维竖向规则（含 `CABINET_NEAR_SOFFIT_GAP`、`WALL_CABINET_BLOCKS_WINDOW`、`VERTICAL_3D_OVERLAP`）至 `0 errors, 0 warnings`。
   - **硬性门禁**：阅读 [cad-visual-qa](../cad-visual-qa/SKILL.md)，运行 `hd overlay <raw.dwg|dxf> --sheet <id> --base base/base_shell.json --state variants/<v>/state.json -o variants/<v>/overlay/`，同时检查 `layout_overlay.png`、`q1_nw..q4_se.png` 与 **`unmodeled_diff.png`**，确保户内无遗漏台面、背景墙、淋浴屏/花洒或窗帘。

5. **立面标高、水电国标审计与独立盲审门禁（门禁三 & 门禁三·五：吊柜/水电零遗漏 + 盲审放行）**
   - 阅读 [elevation-and-3d-staging](../elevation-and-3d-staging/SKILL.md) 与 [mep-rules](../mep-rules/SKILL.md)，运行 `hd elevation-map base/base_shell.json -o base/` 生成 `elevation_markers.png`，核对层高与全部门窗离地/顶标高；完成 `state.json` 的 `mep`（`points` + `circuits`）点位落盘并重跑 `hd solve-check` 确认国标水电与跨专业冲突（`MEP_*`）0 报错。
   - **硬性防漏门禁**：在构建 3D 前必跑 `hd millwork-elevations variants/<v>/state.json -o variants/<v>/elevations/`，检查各房间 2D 木作立面展开图：确认高柜严丝合缝齐边吊 `SOFFIT`、**厨房/西厨/书房顶部吊柜与卫生间镜柜零遗漏**、`D=350` 浅上柜退台层次清晰且不挡窗洞。
   - **独立盲审门禁（推荐必走）**：阅读 [plans-examiner](../plans-examiner/SKILL.md)，由外部 Harness 唤起**不继承设计对话的独立只读审图子 Agent**，对照中国国标与可施工性清单盲审平面/立面/水电产物；若裁决 `REJECT`，按 `L0 → L3` 优先级用 `hd item-patch` 闭环修正至 `PASS` 后再进入下一步。

6. **白模先行四阶 3D 光追审片（门禁四：先锁白模几何、后上照片级 4K PBR 与 AgX/IES 光影）**
   - 阅读 [clay-first-pbr-staging](../clay-first-pbr-staging/SKILL.md) 及深度工艺参数速查手册 [photoreal_3d_craft.md](../clay-first-pbr-staging/photoreal_3d_craft.md)，严格按四阶递进执行白模与光追审片：
     1. 先用 `hd clay-build`（Sculta 4s 秒级体块核验与 SU 速导）再用 `hd render-suite variants/<v>/state.json --stage inroom`（默认首选：人在房间内满屏平视 + 射线自动隐背墙/邻房遮挡物，零切面/零白边）配合按需 `--stage diorama`（全屋 4 刀大剖面 + 每房独立隔离盒中盒与 45° 斜角）及 `--stage section`（四面正交 3D 剖切立面），**并在会话中直接以 Markdown 表格列出全部可点击 `file://` 原图链接**供用户逐张审片（禁止只给 HTML），零盲区核查狭小空间、吊顶压顶、柜体收口与台下盆开孔；
     2. 结合 `hd room-view` + `hd item-patch` 在白模阶段低成本闭环所有硬装几何调整；
     3. 通过 `hd palettes` 锚定风格色板（`old_money_emerald` / `french_cream` / `minimal_microcement` / `oriental_quiet_luxury` 或自定义色板 JSON）；
     4. 运行 `hd render-suite variants/<v>/state.json --stage pbr [--samples 64]`（默认 `--samples 32`）自动挂载 `1.5~2.5mm` 硬装圆角倒角、`2.0mm` 柜门暗缝、**4K/3K 微观多通道 PBR（`Sheen`/`Coat`/手工釉面砖）**、`AgX` 胶片色调、三级 `2700K~2850K` `.ies` 扇形洗墙光域网、物理 `Translucent` 透光纱帘与窗外实景 HDRI；面向客户正式汇报时，阅读 [presentation-shot-camera](../presentation-shot-camera/SKILL.md) 并使用 `--camera-style presentation --angles-per-room 2` 输出「大场景严格正视角 + 45° 浅景深微距特写」成片与 `suite_gallery.html` 画廊并逐张目视审片。

7. **独立单柜木作深化、上海三档全案报价、全套施工导出与零断链成品打包**
   - **独立单柜深化（可选按需）**：阅读 [millwork-studio](../millwork-studio/SKILL.md)，对重点定制柜运行 `hd millwork-studio --state variants/<v>/state.json -o variants/<v>/millwork_studio/`（全屋 LOD 200 与单柜 LOD 350 彻底解耦，产出独立三态棚拍、SketchUp 开关门双标签脚本、四合一木作总装 `.svg/.png/.dxf/.dwg` 与拆单 CSV，严守人工可复核交付边界）。
   - **全案硬装·主材·定制报价与防漏复盘（`hd quote`）**：阅读 [project-quotation](../project-quotation/SKILL.md)，先对齐标段边界与 2D→3D 立面语义生成 `quote_profile.json`，再运行 `hd quote variants/<v>/state.json [--profile quote_profile.json] [--rates <rate_card.json>] [--tier <standard|premium|luxury>] -o variants/<v>/quotation/`，基于实测几何工程量与外部解耦定额包输出双份 Excel 就绪 CSV、交互式网页工作台及透明标段说明（详见 [project-quotation](../project-quotation/SKILL.md) 与 [sketchup-export-preview](../sketchup-export-preview/SKILL.md)）。
   - **全套施工与 SketchUp 导出**：阅读 [sketchup-export-preview](../sketchup-export-preview/SKILL.md)，运行 `hd export variants/<v>/state.json --format <dwg|skp|bom|quote|all> [--open-skp] -o variants/<v>/exports/`，同步产出 5 图联排施工 CAD（`<variant>_5sheets.dwg`）、6 大设计师图层 SketchUp 模型与报价级算量清单（`bom_quotation.csv`）。
   - **水电点位与回路深化（按需纳入）**：阅读 [mep-rules](../mep-rules/SKILL.md)，在 `variants/<v>/state.json` 的 `mep` 中落盘开关、插座、灯具、给排水点位与配电回路，经 `hd solve-check` 清零水电施工规矩报警后，`hd export` 自动追加第 6 张 `06_水电点位与回路图`，`hd quote` 自动按实测点位算量。
   - **零断链交付打包与待确认清单**：运行 `hd bundle variants/<v>/state.json -o variants/<v>/bundle/` 归集全套成果并执行引用完整性校验，自动在 `交付成果总览.md` 与 `全屋成果交互画册.html` 顶部汇总全部 `uncertainties` / `bearing_source="inferred"` / `Opening.unsure` / `estimated_scale` **「待确认清单」**与原图叠图对比滑块，确保 **0 断链**后正式交付。

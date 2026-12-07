---
name: homedesign-master
description: 全平层家装设计标准作业流与 `hd` CLI 工具编排总纲。在收到单平层户型图（DWG/DXF）、改造需求或需要生成多方案平面、1:1 叠图对账、木作立面防漏、白模先行 3D 光追渲染、单柜木作深化、上海三档全案报价（`hd quote`）及零断链交付包时使用。
---

# 全平层家装设计标准作业流（「总—分—总」闭环范式）

所有空间几何解算、1:1 图纸渲染、碰撞校验、未建模差分对账、立面展开与无头 3D 渲染均由确定性 CLI `hd` 执行；AI 负责多模态识图消歧、审美方案决策与依据精确毫米级诊断做闭环修正。

## 一、环境自检
开始项目前运行 `hd doctor`，检查 `pydantic`、`shapely`、`ezdxf` 及外部二进制 `oda_converter`（保障动态块 100% 展开）、`rsvg_convert`、`blender`、`sketchup` 可用状态；若缺失关键二进制，按返回的 `install_hints` 提示或协助安装。

## 二、七步标准作业法（含四大硬性质量门禁）

1. **一图多稿拆图与 1:1 结构底图对齐（门禁一：底图叠图复核）**
   - 运行 `hd inspect-dwg <raw.dwg|dxf> -o inputs/`，查看 `inputs/sheets_index.png` 选定目标平面子图 `sheet_id`。
   - 运行 `hd parse-dwg <raw.dwg|dxf> --sheet <id> -o base/parsed/`，阅读 [dwg-recognition](../dwg-recognition/SKILL.md) 核验 `fidelity_audit`（`is_1to1_mm: true` 且 `fidelity_ok: true`）并读取自动提取的 `elevation_hints`（原图层高/梁下/窗台标注与结构梁线），联合 `preview_1to1.png`、`annotated.png` 与 `candidates.json` 构建唯一只读底图 `base/base_shell.json`。
   - **硬性门禁**：运行 `hd overlay <raw.dwg|dxf> --sheet <id> --base base/base_shell.json -o base/overlay/`，逐张检查 `q1_nw.png`～`q4_se.png`，确认承重墙填充、凹凸壁龛、多段飘窗/转角窗/弧窗及门扇开启方向 1:1 严丝合缝后再锁死底图。

2. **拆改锁定与主干动线校验**
   - 在 `variants/<variant_id>/state.json` 中填写 `demolished_wall_ids`、`new_walls`、`new_openings`（严禁拆除 `load_bearing: true` 承重墙）。
   - 先跑一次 `hd solve-check variants/<v>/state.json`，确保结构红线与门扇开启 0 报错。

3. **全屋软硬装深化、共享白名单资产复用与低上下文微调**
   - 阅读 [interior-rules](../interior-rules/SKILL.md) 与 [furniture-3d-assets](../furniture-3d-assets/SKILL.md)：
     - **活动家具优先查仓库共享白名单库 `assets_library/`**：先运行 `hd asset-library list` 与 `hd asset-library use`（34 件预核验家具/厨电/洁具/灯具/软装资产 `<10ms` 离线即取即用）；仅当共享库未覆盖时，再用 `hd asset-search` + `hd asset-fetch` 下载并检查 `hygiene_report.json` 与 `<asset_id>_quad_preview.png` 四向正交朝向图，严禁手绘方块拼凑沙发/床/椅；
     - **定制柜与硬装造型走参数化精描**：优先使用相对摆放原语（`against_wall`、`corner`、`in_front_of`、`beside_left/right`、`behind`、`on_top_of`、`in_opening`），显式声明 `symbol`、`lod200.front_style`、`lod200.align_top: "soffit"` 与竖向分舱 `lod200.bays`；连续 L/U 形地柜统一赋予 `*_counter` 的 `group_id`，斜墙楔形区使用 `polygon_mm`；
     - **单房间局部迭代省 90% 上下文 Token**：进入局部调优时，用 `hd room-view variants/<v>/state.json --room <room_id>` 查看约 30 行紧凑单房切片（墙洞、边吊标高、构件高程与单房诊断），并用 `hd item-patch variants/<v>/state.json --id <item_id> --set '{...}'` 执行增量深合并与自动复验，避免反复通读与重写整份大型 `state.json`。

4. **全屋碰撞体检与零遗漏差分核验（门禁二：`unmodeled_diff.png` 清零）**
   - 运行 `hd solve-check variants/<v>/state.json` 修正所有平面净距与三维竖向规则（含 `CABINET_NEAR_SOFFIT_GAP`、`WALL_CABINET_BLOCKS_WINDOW`、`VERTICAL_3D_OVERLAP`）至 `0 errors, 0 warnings`。
   - **硬性门禁**：阅读 [cad-visual-qa](../cad-visual-qa/SKILL.md)，运行 `hd overlay <raw.dwg|dxf> --sheet <id> --base base/base_shell.json --state variants/<v>/state.json -o variants/<v>/overlay/`，同时检查 `layout_overlay.png`、`q1_nw..q4_se.png` 与 **`unmodeled_diff.png`**，确保户内无遗漏台面、背景墙、淋浴屏/花洒或窗帘。

5. **立面标高与 2D 木作展开图防漏门禁（门禁三：标高与吊柜/镜柜零遗漏）**
   - 阅读 [elevation-and-3d-staging](../elevation-and-3d-staging/SKILL.md)，运行 `hd elevation-map base/base_shell.json -o base/` 生成 `elevation_markers.png`，核对层高与全部门窗离地/顶标高。
   - **硬性防漏门禁**：在构建 3D 前必跑 `hd millwork-elevations variants/<v>/state.json -o variants/<v>/elevations/`，检查各房间 2D 木作立面展开图：确认高柜严丝合缝齐边吊 `SOFFIT`、**厨房/西厨/书房顶部吊柜与卫生间镜柜零遗漏**、`D=350` 浅上柜退台层次清晰且不挡窗洞。

6. **白模先行四阶 3D 光追审片（门禁四：先锁白模几何、后上 PBR 光影）**
   - 阅读 [clay-first-pbr-staging](../clay-first-pbr-staging/SKILL.md)，严格按四阶递进执行 `hd render-suite`：
     1. 先跑 `hd render-suite variants/<v>/state.json --stage clay` 与 `--stage cutaway`（10 秒出齐人视素白模与每间房正反双向俯视去顶剖切白模），零盲区核查吊顶压顶、柜体收口与台下盆开孔；
     2. 结合 `hd room-view` + `hd item-patch` 在白模阶段低成本闭环所有硬装几何调整；
     3. 通过 `hd palettes` 锚定风格色板（`old_money_emerald` / `french_cream` / `minimal_microcement` / `oriental_quiet_luxury` 或自定义色板 JSON）；
     4. 运行 `hd render-suite variants/<v>/state.json --stage pbr [--samples 64]`（默认 `--samples 32`）输出 2K 多通道 PBR + 窗外实景 HDRI 光追成片与 `suite_gallery.html` 画廊，逐张目视审片。

7. **独立单柜木作深化、上海三档全案报价、全套施工导出与零断链成品打包**
   - **独立单柜深化（可选按需）**：阅读 [millwork-studio](../millwork-studio/SKILL.md)，对重点定制柜运行 `hd millwork-studio --state variants/<v>/state.json -o variants/<v>/millwork_studio/`（全屋 LOD 200 与单柜 LOD 350 彻底解耦，产出独立三态棚拍、SketchUp 开关门双标签脚本、四合一木作总装 `.svg/.png/.dxf/.dwg` 与拆单 CSV，严守人工可复核交付边界）。
   - **上海三档全案硬装·主材·定制报价（`hd quote`）**：运行 `hd quote variants/<v>/state.json [--tier <standard|premium|luxury>] [--rates <rates.json>] [--mgmt-pct 6.0] [--tax-pct 3.38] -o variants/<v>/quotation/`，基于实测几何工程量与上海 51 项三档定额拆解人工·辅材·主材并附算式溯源，输出双份 Excel 就绪 CSV、交互式网页工作台 `上海硬装主材定制报价工作台.html` 与 `quotation_shanghai.json`（详见 [sketchup-export-preview](../sketchup-export-preview/SKILL.md)）。
   - **全套施工与 SketchUp 导出**：阅读 [sketchup-export-preview](../sketchup-export-preview/SKILL.md)，运行 `hd export variants/<v>/state.json --format <dwg|skp|bom|quote|all> [--open-skp] -o variants/<v>/exports/`，同步产出 5 图联排施工 CAD（`<variant>_5sheets.dwg`）、6 大设计师图层 SketchUp 模型与报价级算量清单（`bom_quotation.csv`）。
   - **零断链交付打包**：运行 `hd bundle variants/<v>/state.json -o variants/<v>/bundle/` 归集图纸、白模/PBR 画廊、全屋导出件与木作深化成果并执行引用完整性校验（支持 `hd bundle --verify-only <bundle_dir>` 独立复检），确保 **0 断链（0 broken links）**后正式交付。

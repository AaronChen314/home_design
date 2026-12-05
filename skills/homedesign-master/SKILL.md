---
name: homedesign-master
description: 全平层家装设计标准作业流与 `hd` CLI 工具编排指南。在收到单平层户型图（DWG/DXF）、改造需求或需要生成多方案平面、1:1 叠图对账、立面标高确认、Blender 3D 渲染与施工交付物时使用。
---

# 全平层家装设计标准作业流（「总—分—总」闭环范式）

所有空间几何解算、1:1 图纸渲染、碰撞校验、未建模差分对账与无头 3D 渲染均由确定性 CLI `hd` 执行；AI 负责多模态识图消歧、编写方案 JSON 与依据精确毫米级诊断做闭环修正。

## 一、环境自检
开始项目前运行 `hd doctor`，检查 `pydantic`、`shapely`、`ezdxf` 及外部二进制 `oda_converter`（保障动态块 100% 展开）、`rsvg_convert`、`blender` 可用状态；若缺失关键二进制，按返回的 `install_hints` 提示或协助安装。

## 二、六步标准作业法（含三大硬性质量门禁）

1. **一图多稿拆图与 1:1 结构底图对齐（门禁一：底图叠图复核）**
   - 运行 `hd inspect-dwg <raw.dwg|dxf> -o inputs/`，查看 `inputs/sheets_index.png` 选定目标平面子图 `sheet_id`。
   - 运行 `hd parse-dwg <raw.dwg|dxf> --sheet <id> -o base/parsed/`，阅读 `dwg-recognition` 技能核验 `fidelity_audit`（`is_1to1_mm: true` 且 `fidelity_ok: true`），联合 `preview_1to1.png`、`annotated.png` 与 `candidates.json` 构建唯一只读底图 `base/base_shell.json`。
   - **硬性门禁**：运行 `hd overlay <raw.dwg|dxf> --sheet <id> --base base/base_shell.json -o base/overlay/`，逐张检查 `q1_nw.png`～`q4_se.png`，确认承重墙填充、凹凸壁龛、多段飘窗/转角窗/弧窗及门扇开启方向 1:1 严丝合缝后再锁死底图。

2. **拆改锁定与主干动线校验**
   - 在 `variants/<variant_id>/state.json` 中填写 `demolished_wall_ids`、`new_walls`、`new_openings`（严禁拆除 `load_bearing: true` 承重墙）。
   - 先跑一次 `hd solve-check variants/<v>/state.json`，确保结构红线与门扇开启 0 报错。

3. **全屋软硬装深化与异形构件还原**
   - 阅读 `interior-rules` 技能：
     - 优先使用相对摆放原语（`against_wall`、`corner`、`in_front_of`、`beside_left/right`、`behind`、`in_opening`）；
     - 显式声明 `symbol`（如 `"curtain"`、`"sheer"`、`"feature_wall"`、`"sill"`、`"shower_3panel"`、`"shower_l"`、`"shower_arc"`、`"open_shelf"`）与 `lod200.front_style`，避免依赖中文名称匹配；
     - 连续 L/U 形低矮地柜统一赋予 `*_counter` 的 `group_id` 以无缝融合台面；斜墙找平背景墙或三角封板使用 `polygon_mm` 精确贴合斜墙。

4. **全屋碰撞体检与零遗漏差分核验（门禁二：`unmodeled_diff.png` 清零）**
   - 运行 `hd solve-check variants/<v>/state.json` 修正所有碰撞与净距问题至 `0 errors, 0 warnings`。
   - **硬性门禁**：阅读 `cad-visual-qa` 技能，运行 `hd overlay <raw.dwg|dxf> --sheet <id> --base base/base_shell.json --state variants/<v>/state.json -o variants/<v>/overlay/`，同时检查 `layout_overlay.png`、`q1_nw..q4_se.png` 与自动生成的 **`unmodeled_diff.png`**（及 `unmodeled_audit` 计数），确保无遗漏的非闭合台面、背景墙线、淋浴屏/花洒或窗龛窗帘。

5. **立面标高确认与无头 Blender 3D 审片（门禁三：标高先行确认）**
   - **硬性门禁**：阅读 `elevation-and-3d-staging` 技能，在构建 3D 前先运行 `hd elevation-map base/base_shell.json -o base/` 生成 `elevation_markers.png`，向用户展示层高及各组门窗（`W01..Wn`）离地高度、窗高与顶标高，获确认后再进入 3D。
   - 运行 `hd blender-build variants/<v>/state.json -o variants/<v>/exports/scene.blend`，随后调用 `hd blender-render` 先出 `birdseye` 4K 鸟瞰图与各重点空间（客厅、主卧、餐厅、厨房、主卫）光线追踪成片，逐张目视核验采光、五金细节与无共面破面。

6. **一键编译工程交付物**
   - 运行 `hd export variants/<v>/state.json --format all -o variants/<v>/exports/`，同步产出分图层施工 `.dxf`/`.dwg`、纯四边面 `.dae` + SketchUp `.rb` 脚本及 `.csv`/`.json` BOM 清单。

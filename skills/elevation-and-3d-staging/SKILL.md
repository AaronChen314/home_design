---
name: elevation-and-3d-staging
description: 原始 CAD 标高/梁线自动提取（`elevation_hints`）、3D 前置层高/门窗标高与木作立面双确认门禁（`hd elevation-map`、`hd millwork-elevations`）、风格色板（`hd palettes`）与无头 Blender 渲染套件（`hd render-suite`）规范。
---

# 立面标高确认与 Blender 3D 场景渲染规范 (`elevation-and-3d-staging`)

从 2D 平面进入 3D 建模前，若盲猜层高、梁高与窗台标高，会导致 3D 窗户比例失真、吊顶压窗或漏建顶部吊柜返工。必须严格执行**「原图 `elevation_hints` 提取 -> 门窗与木作立面双确认门禁 -> 白模先行四阶 `render-suite` 光追」**标准流程。

---

## 一、阶段一：原图 `elevation_hints` 提取与前置双立面确认门禁

1. **优先读取 `hd parse-dwg` 自动提取的 `elevation_hints`（拒绝盲猜，配合 [dwg-recognition](../dwg-recognition/SKILL.md)）**：
   - `hd parse-dwg` 会自动扫描原始 CAD 图元中的标高文本（如 `层高: 2950`、`CH=2.85`、`梁下/梁底/梁高: 2450`、`窗台/CT: 500`）与结构梁虚线图层（`BEAM` / `梁` / 结构虚线），在 CLI 输出与 `candidates.json["elevation_hints"]` 中返回：
     - `inferred_ceiling_mm` / `ceiling_heights_mm`：识别出的建筑层高；
     - `beam_soffits_mm` & `beam_candidates`：梁底标高与梁位包围盒（构建 `base/base_shell.json` 时应写入 `fixed_obstacles`，设 `kind: "beam"` 与 `soffit_z_mm`）；
     - `window_sills_mm` & `elevation_annotations`：窗台高度及对应文字坐标定位。
2. **常规住宅回退参考标高**（仅在原图 `elevation_hints` 未标注对应项时采用，并向用户声明）：
   - **全屋净层高 (`ceiling_height_mm`)**：`2800 mm`；
   - **门窗顶齐平高度**：统一取 `+2400 mm`（保证全屋窗顶过梁齐平美观），入户门/阳台推拉门 `0 ~ +2300/+2400 mm`，室内平开门 `0 ~ +2100 mm`；
   - **各空间窗台离地高度 (`sill_mm`)**：
     - 客餐厅观景落地窗 / 弧形窗：`100 ~ 150 mm`；
     - 卧室常规大窗 / 可坐式飘窗：`450 ~ 500 mm`；
     - 洗衣房高窗（避让 `850mm` 水槽台面）：`900 mm`；
     - 厨房高窗（避让台面与挡水条）：`1000 mm`；
     - 卫生间高窗（兼顾隐私与排风）：`1100 mm`。
3. **3D 前置双立面可视化门禁**：
   - **门窗标高门禁**：运行 `hd elevation-map base/base_shell.json -o base/` 生成 `base/elevation_markers.png`（自动归并连续飘窗/弧窗并标注 `离地 / 窗高 / 顶标高`），目视自检标注无重叠并请用户确认；
   - **木作立面防漏门禁**：运行 `hd millwork-elevations variants/<v>/state.json -o variants/<v>/elevations/`，确认定制高柜齐平边吊 `SOFFIT`、厨房/书房顶部吊柜与卫生间镜柜无遗漏（单柜板件深化详见 [millwork-studio](../millwork-studio/SKILL.md)）。

---

## 二、阶段二：声明式风格色板（`hd palettes`）与多房间渲染套件（`hd render-suite`）

1. **查询与选定声明式色彩材质主题（`hd palettes`）**：
   ```bash
   hd palettes --project <project_dir>
   ```
   - 支持四大内置设计师色板：`old_money_emerald`（老钱风冷翡翠奢石×烟熏胡桃，`3500K`）、`french_cream`（法式奶油轻奢，`3300K`）、`minimal_microcement`（现代微水泥极简，`3800K`）、`oriental_quiet_luxury`（宋式东方静奢，`3000K`），以及 `<project>/assets/palettes/<name>.json` 项目自定义色板。
2. **零脚本多房间白模先行与光追套件（`hd render-suite`）**：
     - 完整四阶递进法、四大照片级工程支柱与数值速查表详见 [clay-first-pbr-staging](../clay-first-pbr-staging/SKILL.md) 及 [photoreal_3d_craft.md](../clay-first-pbr-staging/photoreal_3d_craft.md)（高模 `.blend/.glb` 软装资产复用详见 [furniture-3d-assets](../furniture-3d-assets/SKILL.md)）：
       ```bash
       # 1. 秒级体块核验（Sculta ~4s，零 GPU，适合 Stage 0/1 体块与 SU 分组导出）
       hd clay-build variants/<v>/state.json -o variants/<v>/clay_sculta/

       # 2. 室内无死角白模审片（Blender Workbench：默认首选 --stage inroom 人在屋内满屏平视 + 自动隐藏背后遮挡墙，按需补 --stage diorama 全屋大剖面/单房斜角 与 --stage section 四面正交立面）
       hd render-suite variants/<v>/state.json --stage inroom -o variants/<v>/renders_inroom/
       hd render-suite variants/<v>/state.json --stage diorama -o variants/<v>/renders_diorama/
       hd render-suite variants/<v>/state.json --stage section -o variants/<v>/renders_sections/

       # 2. 硬装锁定后，一键跑全屋鸟瞰 + 各房间 4K 微观 PBR + AgX + 三级 IES 扇形洗墙光追成片（默认 --samples 32，成片推荐 64；可用 --camera-style <auto|diagonal|axial|reverse|intimate> 与 --angles-per-room <1|2|3> 一键产出多角度杂志漫游大片）
       hd render-suite variants/<v>/state.json --stage pbr --samples 64 -o variants/<v>/renders_pbr/
       hd render-suite variants/<v>/state.json --stage pbr --camera-style diagonal --angles-per-room 2 --samples 64 -o variants/<v>/renders_multi_angle_pbr/
       ```
     - `hd render-suite` 会自动构建 `scene.blend`（含 `1.5~2.5mm` 硬装圆角倒角、一体成型 `CounterMono_*` 无缝 L/U 台面、`2.0mm` 柜门工艺暗缝与 `assets_library/` 原生 `.blend/.glb` 高模软装回退装配）、按 `--camera-style` 与 `--angles-per-room` 计算 `>=55°` 方位角分离的多角度防穿模两点透视机位、沿外窗外法线朝室外偏移 `650mm` 布置隐形窗户补光板（Window Portals）、自动布设天花与书柜/壁龛三级 `2700K~2850K` `.ies` 光域网，并挂载共享 `textures_library/` **4K/3K 微观法线/粗糙度贴图**、物理 `Translucent` 透光纱帘、`AgX` 胶片色调与 `sunny_park_2k.hdr` 实景阳光外景。
3. **底层单图精细补拍（按需使用）**：
   - 当仅需单独重建 `.blend` 或针对某单一视角/风格（`--angle <auto|diagonal|axial|reverse|intimate>`）微调采样补拍时，仍可直接调用 `hd blender-build <state.json> -o scene.blend` 与 `hd blender-render <scene.blend> --resolved <resolved.json> --view <room_id|birdseye> --angle diagonal --mode <draft|final> -o <out.png>`。
   - 每次渲染完成后必须逐张目视审片，确认无窗帘过曝条纹、无共面 Z-Fighting 黑斑、无镜头贴墙遮挡后再交付。
   - **3D 建模与白模审片统一切图与交付规范**：除常规人视镜头外，所有 3D 建模/白模阶段产物均须按 [clay-first-pbr-staging](../clay-first-pbr-staging/SKILL.md) 的**「全屋 4 刀贯通大剖面 + 全屋/单房 45° 双向斜角 + 单房去前墙盒中盒平视（保留吊顶）+ 按需四面正交 3D 剖切立面」**方案用 Blender Workbench 极速出图，并在会话中**直接以 Markdown 表格 + 可点击 `file://` 链接**呈现，禁止仅交付单个 HTML 文件。

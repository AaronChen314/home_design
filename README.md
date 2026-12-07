# homedesign-kit (`hd`)

纯确定性家装设计 Agent 全平层工具箱（Harness-Native 架构）。配合 Antigravity / Claude Code / Codex 等多模态 GUI Harness 使用：所有识图消歧、审美设计与多方案决策由外部 Harness 完成；本仓库 **100% 仅负责确定性的 CAD 切岛解析、原图标高/梁位提取、1:1 矢量/PNG 渲染与半透明叠图差分复核、毫米级空间坐标解算、三维竖向碰撞校验、2D 木作立面展开、白模先行四阶 Cycles 光追渲染、独立单柜 LOD 350 深化、上海三档全案硬装·主材·定制木作预算生成与零断链工程交付包编译**。

---

## 一、环境准备与外部依赖

### 1. Python 环境安装
```bash
uv sync --extra dev
uv run hd doctor
```

### 2. 推荐系统工具（`hd doctor` 会自动检测并按系统芯片给出安装指引）
- **ODA File Converter（强烈推荐，保障 AutoCAD 动态块 100% 无损展开与原生 `.dwg` 互转）**
  - 下载页：https://www.opendesign.com/guestfiles/oda_file_converter
  - **macOS (`arm64` / `x64`)**：下载对应 `.dmg`，将 `ODAFileConverter.app` 拖入 `/Applications`
  - **Windows (`x64`)**：安装 `.msi` 至默认 `C:\Program Files\ODA\`
  - **Linux (`x64`)**：安装 `.deb` / `.rpm` / `.AppImage` 并加入 `PATH`
  - *(备用降级：可通过 `brew install libredwg` 安装 `dwg2dxf` / `dxf2dwg`，但开源 LibreDWG 可能丢失部分动态衣柜/门窗块几何)*
- **`rsvg-convert`（推荐，自动将 `.svg` 栅格化为高清 `.png` 供多模态模型直读）**
  - macOS：`brew install librsvg`｜Ubuntu/Debian：`sudo apt install librsvg2-bin`
- **Blender 4.2 LTS+ / 5.x（用于无头 2.5D 立墙切洞、2mm BMesh 微倒角木作建模、3D 资产自动净化与 Cycles GPU 光追渲染）**
  - macOS：`brew install --cask blender`｜官网：https://www.blender.org/download/
- **SketchUp Desktop（可选，`hd export --open-skp` 可自动检测唤起并挂载 Ruby 6 大图层与漫游相机脚本）**

---

## 二、仓库级共享 3D 资产与多通道 PBR 材质基础设施

1. **跨项目预核验 3D 家具白名单库（`assets_library/`，索引 [assets_library/index.json](assets_library/index.json)）**
   - 内置 **34 件**经 `+Y` 正面朝向核验、毛发粒子剥离与纯黑/透明破面净化通过的家具、厨电、洁具、灯具与软装摆件资产；通过 `hd asset-library list|use` 在 **`<10ms` 纯离线**复用到任意新项目。
2. **共享 2K 多通道 PBR 贴图库与法线/粗糙度合成器（`textures_library/` + [scripts/build_pbr_maps.py](scripts/build_pbr_maps.py)）**
   - `textures_library/` 集中托管跨项目复用的 `sRGB` BaseColor 主贴图、`*_nor.jpg` OpenGL 法线贴图、`*_rough.jpg` 粗糙度贴图以及窗外实景阳光环境图 `sunny_park_2k.hdr`；
   - 新增基底贴图时，可通过无头 Blender + NumPy 合成器一键生成无缝法线与粗糙度通道：
     ```bash
     uv run python scripts/build_pbr_maps.py textures_library/ --res 1536 --strength 2.4
     ```

---

## 三、核心 CLI 子命令与全平层工作流

### 1. 工程初始化与 CAD 1:1 识图对账
- `hd doctor` — 检查 Python 依赖（`pydantic`、`shapely`、`ezdxf`）与 `oda_converter`、`dwg2dxf`、`rsvg_convert`、`blender`、`sketchup` 可用状态
- `hd init <project_dir>` — 初始化 `inputs/`、`base/`（唯一只读物理底图）、`variants/`（多方案并行目录）、`assets/` 与 `.hd_logs/` 工作区骨架
- `hd inspect-dwg <raw.dwg|dxf> [--gap 2000] -o <inputs_dir>` — 模型空间连通域自动切岛拆图（默认间距阈值 `2000mm`），产出 `sheets_index.svg`/`.png` 与 `sheets_manifest.json`
- `hd parse-dwg <raw.dwg|dxf> --sheet <id> [--gap 2000] -o <out_dir>` — 提取单张子图并归零，全量解码中文图层/文字、展开动态块可见包围盒、提取非闭合折线（`open_line`）与原图标高/结构梁提示（`elevation_hints`），输出 `preview_1to1.svg`/`.png`、`annotated.svg`/`.png` 与 `candidates.json`
- `hd overlay <raw.dwg|dxf> --sheet <id> --base <base.json> [--state <state.json>] [--gap 2000] -o <overlay_dir>` — 生成 1:1 半透明 CAD 叠图（全图 + `q1_nw..q4_se` 四象限高清放大图）；传入 `--state` 时同步产出未建模笔画荧光差分图 `unmodeled_diff.png`

### 2. 空间解算、低上下文单房微调与前置双立面门禁
- `hd solve-check <variants/v1/state.json> [--no-write]` — 对账承重红线，解算贴墙/转角/联动/台面吸附（`on_top_of`）/窗龛内嵌（`in_opening`）/自动齐边吊（`lod200.align_top`）与异形多边形木作（`polygon_mm`），执行平面净距与三维竖向规则体检（积灰缝、吊柜挡窗、立体穿插），刷新 `layout_2d.svg`/`.png` 并自动保存通过快照（`--no-write` 仅校验不落盘）
- `hd room-view <state.json> --room <room_id>` — 提取单房间 ~30 行紧凑切片（墙洞、边吊标高 `soffit_z_mm`、构件高程与单房碰撞诊断），降低 90% 上下文 Token 开销
- `hd item-patch <state.json> --id <item_id> --set '<json>'` — 对单个 `SceneItem` 执行增量深合并修补（或新增构件）并自动触发 `solve-check` 闭环复验
- `hd elevation-map <base/base_shell.json> -o <out_dir>` — 自动归并连续飘窗/弧窗并生成全屋层高与门窗离地/窗高/顶标高确认图 `elevation_markers.svg`/`.png`
- `hd millwork-elevations <state.json> [--room <room_id>] [-o <elevations_dir>]` — 生成各房间与全屋汇总 2D 定制木作立面展开图（`.svg`，默认输出至 `<variant_dir>/elevations/`），前置核查齐边吊 `SOFFIT`、浅上柜退台并彻底杜绝漏建顶部吊柜与镜柜

### 3. 3D 家具白名单库与外部资产净化接入
- `hd asset-library <list|use|register> [--query <kw>] [--category <cat>] [--id <asset_id>] [--size W,D,H] [--asset-dir <dir>] [--tags <csv>] [--notes <text>] [--lib <dir>] [-o <assets_dir>]` — 检索、`<10ms` 离线复用或注册跨项目预验 3D 资产白名单库 `assets_library/`（默认 `-o assets`）
- `hd asset-search <query> [--source <blenderkit|polyhaven|all>] [--limit 6]` — 检索外部免鉴权开源 3D 家具模型库（默认 `--source blenderkit`、`--limit 6`）
- `hd asset-fetch <source_ref> --id <name> --size W,D,H [--align-front 0] [--preserve-xy-aspect] [-o <assets_dir>]` — 下载外部模型并自动执行毛发粒子剥离、`Alpha=0`/纯黑 `(0,0,0)` 材质自愈（`hygiene_report.json`）、`+Y` 正面归一化（社区 `-Y` 模型常传 `--align-front 180`）及 `400×400` 四向正交核验拼图（`<id>_quad_preview.png`）
- `hd asset-prep <source.glb|blend|obj|fbx> --id <name> --size W,D,H [--align-front <deg>] [--preserve-xy-aspect] [-o <assets_dir>]` — 对本地 3D 源文件执行同等净化、尺寸归零与四向预览生成

### 4. 白模先行四阶渲染套件与无头 Blender 引擎
- `hd palettes [--project <project_dir>]` — 列出四大内置设计师风格色板（`old_money_emerald`、`french_cream`、`minimal_microcement`、`oriental_quiet_luxury`）及项目 `<project>/assets/palettes/*.json` 自定义色板
- `hd render-suite <state.json> [--stage <clay|cutaway|pbr|both>] [--rooms <r1,r2>] [--samples 32] [--script-only] [-o <renders_dir>]` — 零脚本多房间自动化渲染套件（默认 `--stage pbr`、`--samples 32`，成片常用 `--samples 64`）：支持 10 秒极速建筑素白模（`clay`）、每间房正反双向俯视去顶剖切白模（`cutaway`）及挂载 `650mm` 外偏窗户补光板 + 共享 2K PBR + 窗外 HDRI 的 Cycles 光追成片（`pbr`）与 `suite_gallery.html` 画廊
- `hd blender-build <state.json> -o <scene.blend> [--script-only]` — Shapely 2.5D Z-band 切洞 + 无头 Blender 全平层 LOD 200 建模
- `hd blender-render <scene.blend> --resolved <resolved.json> [--view <room_id|birdseye>] [--mode <draft|final>] [--script-only] -o <out.png>` — 单视角防穿模两点透视相机定位与 Cycles GPU 补拍渲染（默认 `--view birdseye`、`--mode draft`）

### 5. 独立单柜木作深化、上海三档全案报价、全套施工导出与零断链打包
- `hd millwork-studio [--state <state.json> | --spec <unit_spec.json>] [--unit <filter>] [--samples 28] [--drawings-only] [--script-only] [--experimental-cnc-panels] -o <studio_dir>` — 与全屋模型彻底解耦的独立单柜 LOD 350 深化工作台：输出 `18/25/9mm` 真板件 `.blend/.glb/.dae`、SketchUp 开关门双标签脚本、三态棚拍（闭门 PBR / 去门内构五金 PBR / 微爆炸白模）、**四合一木作深化总装图（`.svg/.png/.dxf/.dwg`）**与开料拆单 CSV（默认严守人工可复核总装边界）
- `hd quote <state.json> [--tier <standard|premium|luxury>] [--rates <rates.json>] [--mgmt-pct 6.0] [--tax-pct 3.38] [-o <quotation_dir>]` — 上海三档（`standard` 品质刚改 / 默认 `premium` 轻奢老钱 / `luxury` 高定奢宅，51 项定额拆解人工·辅材·主材并附几何算式溯源）**硬装基装 + 主材石材洁具门窗 + 全屋定制木作（投影基价 + 五金灯光奢石增项 + LOD 350 大板拆单参考）**确定性预算引擎：输出双份 Excel 就绪 CSV（`01_上海硬装主材定制总预算与分空间明细.csv`、`02_全屋定制柜分项报价表_投影加增项.csv`）、零依赖交互式网页工作台（`上海硬装主材定制报价工作台.html`，支持三档秒切、全包/纯半包切换、在线调量改价与 A4 横向打印导出 PDF）及结构化摘要 `quotation_shanghai.json`（默认输出至 `<variant_dir>/quotation/`）
- `hd export <state.json> [--format <dwg|skp|bom|quote|all>] [--open-skp] [-o <exports_dir>]` — 并联导出 **5 图联排标准施工图包**（`<variant>_5sheets.dxf/.dwg`）、**6 大设计师图层 + 语义材质去重** SketchUp 模型（传入 `--open-skp` 自动唤起本机客户端）、**设计师报价级算量清单**（`bom_quotation.csv` / `bom.csv` / `bom.json`）及**上海三档全案报价套件**（传入 `--format quote` 或逗号组合如 `dwg,skp,bom,quote` 时同步生成至 `<exports_dir>/quotation/`）
- `hd bundle [<state.json>] [-o <bundle_dir>] [--verify-only <bundle_dir>]` — 归集平面/立面图纸、白模与 PBR 渲染画廊、施工导出套件与木作深化成果，生成 `全屋成果交互画册.html` 与 `交付成果总览.md` 并执行引用完整性核验（支持 `--verify-only` 独立复检），输出 **0 断链**自包含交付包

---

## 四、配套领域 Skills（`skills/`）

- [`skills/homedesign-master`](skills/homedesign-master/SKILL.md) — 全平层七步标准作业流、低上下文单房微调、上海三档全案报价与四大硬性质量门禁总纲
- [`skills/dwg-recognition`](skills/dwg-recognition/SKILL.md) — 非标 CAD 五大高频陷阱消歧与 1:1 底图/家具提取指南
- [`skills/cad-visual-qa`](skills/cad-visual-qa/SKILL.md) — 半透明叠图、`unmodeled_diff.png` 荧光抓漏与局部超清符号质检规范
- [`skills/interior-rules`](skills/interior-rules/SKILL.md) — 室内人体工学、`on_top_of`/窗龛摆放原语、定制柜齐边吊分舱与三维竖向校验规范
- [`skills/furniture-3d-assets`](skills/furniture-3d-assets/SKILL.md) — 共享白名单库 `assets_library/` 毫秒级离线复用、毛发/黑块自动净化与四向正交朝向核验规范
- [`skills/elevation-and-3d-staging`](skills/elevation-and-3d-staging/SKILL.md) — 原图 `elevation_hints` 提取、前置双立面确认门禁、色板与多房间渲染套件规范
- [`skills/clay-first-pbr-staging`](skills/clay-first-pbr-staging/SKILL.md) — **3D 白模先行四阶递进法与十大几何/Cycles 光追实战避坑铁律**
- [`skills/millwork-studio`](skills/millwork-studio/SKILL.md) — **独立单柜 LOD 350 木作深化工作台与人工可复核交付边界规范**
- [`skills/sketchup-export-preview`](skills/sketchup-export-preview/SKILL.md) — 6 大设计师图层 SketchUp 自动唤起、语义材质去重、5 图施工 CAD、报价级 BOM、上海三档全案报价工作台（`hd quote`）与 `hd bundle` 交付指南

---

## 五、架构守护与自动化测试

仓库受 [AGENTS.md](AGENTS.md) 6 条防过度设计红线与 AST 静态扫描器 [scripts/arch_guard.py](scripts/arch_guard.py) 保护（零服务端、零数据库、零大模型 SDK、单文件 `<= 300` 行、禁止静默吞异常）：

```bash
uv run python scripts/arch_guard.py
uv run pytest -v
```

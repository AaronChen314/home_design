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
- **Blender 4.2 LTS+ / 5.x（用于无头 2.5D 立墙切洞、`1.5~2.5mm` 加权法线硬装微倒角与 `2.0mm` 暗缝定制木作建模、3D 资产自动净化及 `AgX + IES` Cycles GPU 光追渲染）**
  - macOS：`brew install --cask blender`｜官网：https://www.blender.org/download/
- **SketchUp Desktop（可选，`hd export --open-skp` 可自动检测唤起并挂载 Ruby 6 大图层与漫游相机脚本）**

---

## 二、仓库级共享 3D 资产、4K 微观 PBR 与 IES 光度学基础设施

1. **跨项目预核验双格式（`.blend` / `.glb`）3D 家具与布艺绿植白名单库（`assets_library/`，索引 [assets_library/index.json](assets_library/index.json)）**
   - 内置 **41 件**经 `+Y` 正面朝向核验、毛发粒子剥离与纯黑/透明破面净化通过的家具、厨电、洁具、灯具及高模褶皱布艺/自然绿植摆件资产（含 [scripts/build_soft_assets.py](scripts/build_soft_assets.py) 生成的 `om_bedding_set_plush`、`om_pillow_creased`、`om_bay_cushion_piped`、`om_plant_olive_pot`、`om_floral_vase_hydrangea`、`om_wall_sconce_pleated`、`om_decor_bottles`，零方块软装）；
   - 原生加载器自动优先读取 `.blend` 并回退 `.glb`，当项目本地 `assets/` 未拷贝时**自动零拷贝回退 `<repo_root>/assets_library/`**，同时对导入的 `Asset_*` 网格自动执行 `upgrade_imported_asset_materials` 升级 4K 微观材质。
2. **共享 CC0 实扫 4K/3K 多通道微观 PBR 贴图库与 IES 真实配光曲线库（`textures_library/` + [scripts/fetch_scanned_pbr.py](scripts/fetch_scanned_pbr.py) + [scripts/build_pbr_maps.py](scripts/build_pbr_maps.py)）**
   - `textures_library/textures/` 集中托管 **4K (`4096×4096`) / 3K** 跨项目复用的真实摄影测量扫描（Poly Haven CC0）与高定合成 `sRGB` BaseColor 主贴图、`*_nor.jpg` OpenGL 法线贴图与 `*_rough.jpg` 粗糙度贴图（含实扫羊羔绒 `cream_boucle`、实扫人字拼地板 `basketweave_parquet`、实扫胡桃木皮 `smoked_walnut`、实扫罗马洞石 `roman_travertine`、实扫鞍皮 `cognac_leather`、非对称植物浮雕羊毛毯 `vintage_rug`、`8×8` 手工釉面泽利格方砖 `pearl_mosaic`、透光亚麻纱 `linen_voile` 等），叠加世界空间 3D `Surface Imperfections` 微瑕并支持项目目录按单文件自动回退；
   - `textures_library/ies/` 内置 3 条标准 `IESNA:LM-63-2002` 光度学配光文件（`downlight_cob_38deg.ies` 深防眩射灯与卫浴台盆聚光、`cabinet_washer_fan.ies` 柜内洗墙与卫浴罗马洞石掠射洗墙、`sconce_updown_wash.ies` 壁灯上下洗墙），配合窗外 `1.55m` 树影 `GoboCanopy`、`sunny_park_2k.hdr`、`AgX - Medium High Contrast` (`0.52 EV`) 与 `Fog Glow` 柔光合成；
   - 新增或升级基底贴图时，可通过无头程序化合成器一键生成 4K 无缝微观法线与粗糙度通道：
     ```bash
     uv run python scripts/build_pbr_maps.py textures_library/textures --res 4096 --strength 2.4
     ```

---

## 三、核心 CLI 子命令与全平层工作流

### 1. 工程初始化与 CAD 1:1 识图对账
- `hd doctor` — 检查 Python 依赖（`pydantic`、`shapely`、`ezdxf`）与 `oda_converter`、`dwg2dxf`、`rsvg_convert`、`blender`、`sketchup` 可用状态
- `hd init <project_dir>` — 初始化 `inputs/`、`base/`（唯一只读物理底图）、`variants/`（多方案并行目录）、`assets/` 与 `.hd_logs/` 工作区骨架
- `hd ingest <photo|pdf> [-o <out_dir>] [--page 0] [--corners x1,y1,...] [--aspect W:H] [--grade photo_ref]` — 非 DWG 输入极薄预处理（EXIF 摆正、参考标尺网格、可选 4 点轻量拉平、PDF 高清渲染；需可选依赖 `uv sync --extra ingest`），交由多模态 AI 直落 `BaseShell`
- `hd inspect-dwg <raw.dwg|dxf> [--gap 2000] -o <inputs_dir>` — 模型空间连通域自动切岛拆图（默认间距阈值 `2000mm`），产出 `sheets_index.svg`/`.png` 与 `sheets_manifest.json`
- `hd parse-dwg <raw.dwg|dxf> --sheet <id> [--gap 2000] -o <out_dir>` — 提取单张子图并归零，全量解码中文图层/文字、展开动态块可见包围盒、提取非闭合折线（`open_line`）与原图标高/结构梁提示（`elevation_hints`），输出 `preview_1to1.svg`/`.png`、`annotated.svg`/`.png` 与 `candidates.json`
- `hd overlay <raw.dwg|dxf> --sheet <id> --base <base.json> [--state <state.json>] [--gap 2000] -o <overlay_dir>` — 生成 1:1 半透明 CAD 叠图（全图 + `q1_nw..q4_se` 四象限高清放大图）；传入 `--state` 时同步产出未建模笔画荧光差分图 `unmodeled_diff.png`

### 2. 空间解算、低上下文单房微调与前置双立面门禁
- `hd solve-check <variants/v1/state.json> [--no-write]` — 对账承重红线，解算贴墙/转角/联动/台面吸附（`on_top_of`）/窗龛内嵌（`in_opening`）/自动齐边吊（`lod200.align_top`）与异形多边形木作（`polygon_mm`），执行平面净距与三维竖向规则体检（积灰缝、吊柜挡窗、立体穿插），刷新 `layout_2d.svg`/`.png` 并自动保存通过快照（`--no-write` 仅校验不落盘）
- `hd schema [topic]` — 渐进式按需暴露数据契约（无参输出 8 大契约目录，传入 `base_shell` / `variant_state` / `placement` / `millwork_lod200` / `mep` / `underlay_audit` / `style_channels` / `quote_profile` 实时反射对应 Pydantic 字段签名与默认值，免除全量通读 `schema.py`）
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
- `hd palettes [--project <project_dir>]` — 列出零偏见七通道中性建筑基底（`neutral_studio`）、四套差异化内置风格基底（`minimal_microcement`、`oriental_quiet_luxury`、`french_cream`、`old_money_emerald`）及项目 `<project>/assets/palettes/*.json` 七通道（`wall/ceiling/floor/wood/stone/metal/fabric`）自定义色板
- `hd render-suite <state.json> [--stage <clay|cutaway|pbr|both>] [--rooms <r1,r2>] [--samples 32] [--camera-style <auto|diagonal|axial|reverse|intimate|presentation>] [--angles-per-room <1|2|3>] [--script-only] [-o <renders_dir>]` — 零脚本多房间多角度自动化渲染套件（默认 `--stage pbr`、`--samples 32`、`--camera-style auto`、`--angles-per-room 1`，客户汇报成片推荐 `--samples 64 --camera-style presentation --angles-per-room 2` 输出「大场景严格水平正视 + 45° 长焦浅景深微距特写」）：支持 10 秒极速建筑素白模（`clay`）、每间房正反双向俯视去顶剖切白模（`cutaway`）及挂载 `AgX` 胶片色调映射、`2700K–2850K` 真实 `IES` 射灯/柜内扇形洗墙光斑、物理景深 `DOF`、物理 `Translucent` 透光纱帘、`650mm` 外偏窗户补光板、共享 4K PBR（含一体成型 `CounterMono_*` 无缝 L/U 石材台面、`ShaderNodeBevel` 与 `1.5~2.5mm` 实体倒角 / `2.0mm` 柜门工艺暗缝）与窗外 HDRI 的 Cycles GPU 光追成片（`pbr`）与 `suite_gallery.html` 画廊
- `hd blender-build <state.json> -o <scene.blend> [--script-only]` — Shapely 2.5D Z-band 切洞 + 无头 Blender 全平层 LOD 200 建模
- `hd blender-render <scene.blend> --resolved <resolved.json> [--view <room_id|birdseye>] [--angle <auto|diagonal|axial|reverse|intimate>] [--mode <draft|final>] [--script-only] -o <out.png>` — 单视角多风格防穿模两点透视相机定位与 Cycles GPU 补拍渲染（默认 `--view birdseye`、`--angle auto`、`--mode draft`）

### 5. 独立单柜木作深化、上海三档全案报价、全套施工导出与零断链打包
- `hd millwork-studio [--state <state.json> | --spec <unit_spec.json>] [--unit <filter>] [--samples 28] [--drawings-only] [--script-only] [--experimental-cnc-panels] -o <studio_dir>` — 与全屋模型彻底解耦的独立单柜 LOD 350 深化工作台：输出 `18/25/9mm` 真板件 `.blend/.glb/.dae`、SketchUp 开关门双标签脚本、三态棚拍（闭门 PBR / 去门内构五金 PBR / 微爆炸白模）、**四合一木作深化总装图（`.svg/.png/.dxf/.dwg`）**与开料拆单 CSV（默认严守人工可复核总装边界）
- `hd quote <state.json> [--tier <standard|premium|luxury>] [--rates <rates.json>] [--mgmt-pct 6.0] [--tax-pct 3.38] [-o <quotation_dir>]` — 上海三档（`standard` 品质刚改 / 默认 `premium` 轻奢老钱 / `luxury` 高定奢宅，51 项定额拆解人工·辅材·主材并附几何算式溯源）**硬装基装 + 主材石材洁具门窗 + 全屋定制木作（投影基价 + 五金灯光奢石增项 + LOD 350 大板拆单参考）**确定性预算引擎：输出双份 Excel 就绪 CSV（`01_上海硬装主材定制总预算与分空间明细.csv`、`02_全屋定制柜分项报价表_投影加增项.csv`）、零依赖交互式网页工作台（`上海硬装主材定制报价工作台.html`，支持三档秒切、全包/纯半包切换、在线调量改价与 A4 横向打印导出 PDF）及结构化摘要 `quotation_shanghai.json`（默认输出至 `<variant_dir>/quotation/`）
- `hd export <state.json> [--format <dwg|skp|bom|quote|all>] [--open-skp] [-o <exports_dir>]` — 并联导出 **5 图联排标准施工图包**（`<variant>_5sheets.dxf/.dwg`）、**6 大设计师图层 + 语义材质去重** SketchUp 模型（传入 `--open-skp` 自动唤起本机客户端）、**设计师报价级算量清单**（`bom_quotation.csv` / `bom.csv` / `bom.json`）及**上海三档全案报价套件**（传入 `--format quote` 或逗号组合如 `dwg,skp,bom,quote` 时同步生成至 `<exports_dir>/quotation/`）
- `hd bundle [<state.json>] [-o <bundle_dir>] [--verify-only <bundle_dir>]` — 归集平面/立面图纸、白模与 PBR 渲染画廊、施工导出套件与木作深化成果，生成 `全屋成果交互画册.html` 与 `交付成果总览.md` 并执行引用完整性核验（支持 `--verify-only` 独立复检），输出 **0 断链**自包含交付包

---

## 四、配套领域 Skills（`skills/`）

- [`skills/homedesign-master`](skills/homedesign-master/SKILL.md) — 全平层/复式七步标准作业流、**Skills 与 `hd schema` 渐进式按需暴露路由总纲**及四大硬性质量门禁
- [`skills/reference-style-generalization`](skills/reference-style-generalization/SKILL.md) — **小红书 / Pinterest 参考美图「构造骨相 × 七通道材质 × 软装器型」三维解构、白模上画泛化与自由 `bpy` 造型真换血规范**
- [`skills/spatial-design`](skills/spatial-design/SKILL.md)（附 [`room_playbook.md`](skills/spatial-design/references/room_playbook.md) 多解空间词典与 [`multifloor_and_villa.md`](skills/spatial-design/references/multifloor_and_villa.md)） — 国内平层/复式/别墅拆改骨架门禁、生活动线与**次卧 5 类弹性复合拓扑 / 大主卧 4 类进阶拓扑 / 去电视化沙龙厅多解布局规范**
- [`skills/dwg-recognition`](skills/dwg-recognition/SKILL.md) — 非标 CAD 五大高频陷阱消歧、尺寸链对账与 1:1 底图/家具提取指南
- [`skills/image-pdf-ingestion`](skills/image-pdf-ingestion/SKILL.md) — 手机拍照、彩图、PDF 与手绘量房草图的极薄预处理与直落 `BaseShell` 指南
- [`skills/mep-rules`](skills/mep-rules/SKILL.md) — 国标水电回路划分、开关防装门后铁律、房间标配点位与 `VariantState.mep` 落盘指南
- [`skills/cad-visual-qa`](skills/cad-visual-qa/SKILL.md) — 半透明叠图、`unmodeled_diff.png` 荧光抓漏与局部超清符号质检规范
- [`skills/interior-rules`](skills/interior-rules/SKILL.md) — 室内人体工学、`on_top_of`/窗龛摆放原语、定制柜齐边吊分舱与三维竖向校验规范
- [`skills/furniture-3d-assets`](skills/furniture-3d-assets/SKILL.md) — 共享双格式白名单库 `assets_library/`（41 件 `.blend/.glb`）零拷贝回退、布料/绿植高模生成（`scripts/build_soft_assets.py`）、毛发/黑块自动净化与四向朝向核验规范
- [`skills/elevation-and-3d-staging`](skills/elevation-and-3d-staging/SKILL.md) — 原图 `elevation_hints` 提取、3D 前置双立面确认门禁、风格色板与多房间渲染套件编排规范
- [`skills/clay-first-pbr-staging`](skills/clay-first-pbr-staging/SKILL.md)（附深度工艺参数手册 [`photoreal_3d_craft.md`](skills/clay-first-pbr-staging/photoreal_3d_craft.md)） — **室内 3D 建模总纲：参数化硬装×高模软装分工、白模先行四阶工作流，以及硬装 `1.5~2.5mm` 倒角/`2mm` 柜门暗缝、4K 微观 PBR（手工釉面砖/`Sheen`/`Coat`）、`AgX` + 三级 `.ies` 光域网扇形洗墙与物理透光纱帘工程规范**
- [`skills/presentation-shot-camera`](skills/presentation-shot-camera/SKILL.md) — **设计师客户汇报级 3D 分镜与机位摄影规范：大场景严格水平正视角（`0°/90°/180°/270°` + 退墙精确 `clip_start`）+ 小局部 45° 长焦浅景深（`f/3.0~3.5`）微距特写与 6 项审片红线**
- [`skills/millwork-studio`](skills/millwork-studio/SKILL.md) — **独立单柜 LOD 350 木作深化工作台与人工可复核交付边界规范**
- [`skills/custom-millwork-design`](skills/custom-millwork-design/SKILL.md) — **基于区间约束（Range-Based）与六类板件显式拓扑的全屋定制正向深化与精确板件块数核算规范**
- [`skills/project-quotation`](skills/project-quotation/SKILL.md) — **标段开关解耦、工程损耗折算与上海三档全案硬装·主材·定制报价核验规范**
- [`skills/plans-examiner`](skills/plans-examiner/SKILL.md) — **独立只读子 Agent 国标与可施工性盲审门禁规范**
- [`skills/sketchup-export-preview`](skills/sketchup-export-preview/SKILL.md) — 6 大设计师图层 SketchUp 自动唤起、语义材质去重、5 图施工 CAD、报价级 BOM、上海三档全案报价工作台（`hd quote`）与 `hd bundle` 交付指南

---

## 五、架构守护与自动化测试

仓库受 [AGENTS.md](AGENTS.md) 6 条防过度设计红线与 AST 静态扫描器 [scripts/arch_guard.py](scripts/arch_guard.py) 保护（零服务端、零数据库、零大模型 SDK、单文件 `<= 300` 行、禁止静默吞异常）：

```bash
uv run python scripts/arch_guard.py
uv run pytest -v
```

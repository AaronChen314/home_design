---
name: sketchup-export-preview
description: 全屋工程交付包编译（5 图联排标准施工 CAD `<variant>_5sheets.dwg`、6 大设计师图层 SketchUp 模型 + 语义材质去重 + 本机自动唤起、报价级算量清单 `bom_quotation.csv`、上海三档硬装·主材·全屋定制报价工作台 `hd quote`）与 `hd bundle` 零断链打包规范。
---

# 全套施工交付导出、上海三档全案报价、SketchUp 六图层漫游与零断链打包规范 (`sketchup-export-preview`)

方案定稿导出时，使用 `hd export`、`hd quote` 与 `hd bundle` 一键编译设计师级全套工程交付物：包含 **6 大标准图层 + 语义材质合并去重的 SketchUp 1:1 毫米交互模型**、**5 图联排标准施工图 CAD（`<variant>_5sheets.dwg`）**、**设计师报价级工程算量清单（`bom_quotation.csv`）**、**上海三档硬装·主材·定制木作报价套件（双 CSV + 交互式 HTML 工作台 + JSON）** 以及 **0 断链自包含交付包**。

---

## 一、一键导出全套工程交付物、上海三档报价与 SketchUp 自动唤起

```bash
# 一键导出 5 图联排 DWG + SketchUp 模型 + 报价级 BOM，并自动检测唤起本机 SketchUp
hd export variants/<variant_id>/state.json --format all --open-skp -o variants/<variant_id>/exports/

# 生成三档（standard / 默认 premium / luxury）硬装+主材+全屋定制预算单（标段配置与防漏复盘详见 ../project-quotation/SKILL.md）
hd quote variants/<variant_id>/state.json [--profile <quote_profile.json>] [--rates <rates.json>] [--tier premium] -o variants/<variant_id>/quotation/

# 或随 hd export 逗号组合同步导出报价套件至 <exports_dir>/quotation/
hd export variants/<variant_id>/state.json --format dwg,skp,bom,quote --open-skp -o variants/<variant_id>/exports/

# 仅导出 SketchUp 并自动打开客户端预览（前期白模速出可加 --engine sculta 零 Blender 秒出 4 级分组 .dae/.glb/.rb）
hd export variants/<variant_id>/state.json --format skp --open-skp -o variants/<variant_id>/exports/
hd export variants/<variant_id>/state.json --format skp --engine sculta -o variants/<variant_id>/exports_clay/

# 收尾归集零断链自包含成品交付包（亦支持 --verify-only <bundle_dir> 独立复检）
hd bundle variants/<variant_id>/state.json -o variants/<variant_id>/bundle/
```

### 1. SketchUp 三件套、六大设计师图层与语义材质去重
- **三件套同步产出（1:1 真实毫米制）**：
  - `<variant_id>_model.dae`（COLLADA 1.4.1）：共面溶解消除杂乱三角斜线；导出时**自动剥离 `Non-Color`/`Raw` 空间的 `*_nor.jpg` 法线图与 `*_rough.jpg` 粗糙度图**，确保 SketchUp 材质球 100% 绑定 `sRGB` BaseColor 主漫反射贴图与玻璃/纱帘半透明通道；兼容所有版本 SketchUp。
  - `<variant_id>_model.glb`（二进制 glTF 2.0）：完整保留三通道 PBR 法线凹凸细节，兼容 SketchUp 2024+、SketchUp 网页版与 macOS Finder 空格 QuickLook 零软件预览。
  - `import_to_skp.rb`：自动完成导入落位、材质去重、图层路由、多房间相机标签页创建并保存原生 `<variant_id>_model.skp`。（注：独立单柜深化还会在 `millwork_studio/<unit_id>/` 下额外产出带 `01_闭门完整外观 / 02_去门内部板件审查` 双标签页的 `import_cabinet_skp.rb`，详见 [millwork-studio](../millwork-studio/SKILL.md)。）
- **六大室内设计师标准图层（Tags/Layers）自动分流**：
  1. `01_吊顶系统_Ceilings`（**智能显隐联动**：在 `00_全屋鸟瞰` 场景标签页自动隐藏以便无遮挡俯瞰全屋，切换到各房间第一人称标签页时自动开启真实双眼皮跌级吊顶与灯槽！）
  2. `02_墙体门窗_Walls_Openings`（承重/新建墙体、窗户玻璃、微启室内门扇与门锁窗执手）
  3. `03_地面铺装_Floors_Rugs`（干区拼花木地板、湿区大板砖、过门石、踢脚线与地毯）
  4. `04_定制木作_Custom_Millwork`（衣柜、餐边柜、橱柜、书柜、背景墙、飘窗石、壁炉等）
  5. `05_活动家具_Loose_Furniture`（沙发、床、餐桌椅、茶几、成品书桌等预验 3D 资产）
  6. `06_灯具五金软装_Fixtures_Decor`（半开纱帘、垂褶布帘、吊灯、壁灯、开关面板、挂画与桌面软装）
- **语义材质自动合并去重（Semantic Material Deduplication）**：
  - `import_to_skp.rb` 会自动扫描并剥离 `.001`、`#2` 等实例编号后缀（例如将 `ChampagneLacquer.001`、`ChampagneLacquer.002`、`ChampagneLacquer#1` 统一合并重映射至唯一主材质 `ChampagneLacquer` 并执行 `purge_unused`），确保设计师在 SketchUp 材质面板改色时一改全改、干净无冗余。

### 2. 五/六图联排国标施工图包（`<variant_id>_5sheets.dwg` / `.dxf`）
`--format dwg`（或 `all`）除输出单张平面 `<variant_id>_plan.dxf/.dwg` 外，自动按国标 `GB/T 50001 / 50104` 线宽组（墙柱 `0.50` / 门窗 `0.25` / 标注家具 `0.13`）、真 `DIMENSION` 外围三道尺寸（洞口分段 / 轴线 / 总尺寸）、定位轴网与轴号（跳过 `I/O/Z`）、承重实心/新砌 `ANSI31` 填充与门窗编号表，并排生成施工图联排文件（含 `mep` 数据时自动追加第 6 张水电图；安装 `dxf2dwg` 或 `ODAFileConverter` 时自动转出原生 `.dwg`）：
1. `01_原始结构图`（承重墙实心填充/原墙、管井/柱/梁位虚线、定位轴网、外围三道真 `DIMENSION`、原始门窗表及房间净层高）
2. `02_墙体拆改图`（红色虚线叉号标注拆除墙长度、青色 `ANSI31` 斜线填充新建墙及长度）
3. `03_平面布置图`（全屋活动家具、带对角线定制柜定位尺寸、三道尺寸与轴网、门窗表及各房间净面积）
4. `04_天花吊顶与灯具图`（跌级边吊轮廓、回光灯槽虚线、防眩筒灯点位、线型风口及吊顶/灯槽标高）
5. `05_地面铺装图`（干区木地板/湿区大板砖排砖网格、门洞过门石与分室铺装面积）
6. `06_水电点位与回路图`（当 `state.json` 含 `mep` 时自动追加：强弱电/给排水点位符号、离地标高、开关→灯连线与配电回路表）

### 3. 设计师报价级算量清单（`bom_quotation.csv`）
- **`bom_quotation.csv`（连同 `bom.csv` / `bom.json`）**：直接输出十大物理工程算量基数——定制木作立面投影面积、按柜深加权预估展开面积（深衣柜 `×2.85` / 常规柜 `×2.45` / 薄柜 `×1.95`）、台面石材延米、干区木地板含 `8%` 损耗面积、湿区地砖含 `10%` 损耗面积、石膏板吊顶面积、灯槽 LED 灯带延米、全屋防眩筒灯盏数、扣除门洞与落地柜后的踢脚线净延米、室内门及移门樘数。

### 4. 上海三档硬装·主材·全屋定制报价套件（`hd quote` / `--format quote`）
- **三档定额与三大板块全覆盖**：内置上海 51 项规范定额键，支持 `standard`（品质刚改档）、`premium`（默认，轻奢老钱档）、`luxury`（高定奢宅档）三档及 `--rates <rates.json>` 自定义单价覆写；自动汇总 **① 硬装施工基装 + ② 主材石材门窗洁具 + ③ 全屋定制木作（投影基价 + 百隆抽屉/嵌入式灯带/天然奢石/格栅门/罗马柱增项 + LOD 350 `1220×2440` 大板拆单底价参考）**，每一项均拆解 `(人工, 辅材, 主材)` 单价并保留几何计算式溯源，叠加工程管理费（默认 `--mgmt-pct 6.0`）与税金（默认 `--tax-pct 3.38`）。
- **四件套标准产出（默认位于 `variants/<variant_id>/quotation/`）**：
  1. `01_上海硬装主材定制总预算与分空间明细.csv`（UTF-8-SIG Excel 直开，含分室明细与八行总造价/单方造价汇总表尾）；
  2. `02_全屋定制柜分项报价表_投影加增项.csv`（逐柜列明尺寸、投影算式、投影基价、五金灯光奢石增项、预估展开面积、工厂拆单参考及对应 2D 立面图路径）；
  3. `上海硬装主材定制报价工作台.html`（零外部 CDN 自包含交互式网页：支持上海三档行情秒切、全包 vs 纯半包人工+辅材剥离视图、按板块/空间筛选、在线改量改单价、实时导出调整后 CSV 及 A4 横向打印/导出 PDF）；
  4. `quotation_shanghai.json`（含三档总价对照 `tier_direct_totals`、分空间造价 `room_totals` 与全量明细的结构化 JSON）。

### 5. 零断链自包含交付包（`hd bundle`）
- 在向业主提交最终成果前运行 `hd bundle <state.json> [-o <bundle_dir>]`，自动汇总核验 2D 平面/立面 SVG·PNG、白模与 PBR 渲染画廊、5 图施工 CAD、SketchUp 模型与一键打开脚本（`一键用SketchUp打开.command`）及算量 BOM，产出 `全屋成果交互画册.html` 与 `交付成果总览.md`，并强制校验所有文档相对链接与图片引用非空有效（`broken_links == []`）；亦可用 `hd bundle --verify-only <bundle_dir>` 单独复检任意已有交付包。

---

## 二、交付前必检项（几何、预算与断链门禁）

1. 检查 `hd export` 返回 JSON：确认 `full_3d_exported: true`、`camera_page_count >= 1`、`designer_layers` 含完整 6 大图层，且 `bom_quotation_csv` 与 `five_sheet_dxf_path` 均已生成。
2. 若生成全案预算，检查 `hd quote` 返回 JSON：确认 `ok: true`、`grand_total > 0`，且 `workbench_html`、`summary_csv`、`millwork_csv`、`quote_json` 四件套齐全。
3. 检查 `hd bundle` 返回状态为 `ok: true` 且 `integrity.broken_links` 为空列表（0 断链）。

---

## 三、面向用户的 SketchUp 分级响应与导入指引模板

根据 `skp` 返回的 `sketchup_bin` 与 `sketchup_launched` 字段，按以下两类场景清晰回复用户（所有生成文件均须附可点击文件链接）：

### 场景 A：`sketchup_launched: true`（已检测到本机安装 SU 并已自动打开）
1. **明确告知已唤起本机 SketchUp**：
   - 若为首次导入（`sketchup_launch_mode: "ruby_startup"`），提示用户在 SketchUp 欢迎页点击任意**毫米模板（如建筑设计 - 毫米）**进入主界面，脚本会自动完成导入、建立 6 大设计师图层及 `00_全屋鸟瞰` 与各房间视角标签页，并保存原生 `<variant_id>_model.skp`。
2. **同步提供备用手动导入方式**（防止此前已打开其他 SU 进程导致启动参数未挂载）：
   - **一键脚本法（含 6 大图层 + 材质去重 + 房间视角标签）**：在 SketchUp 菜单点击 `扩展程序 (Extensions) -> 开发者 (Developer) -> Ruby 控制台 (Ruby Console)`，粘贴运行：
     ```ruby
     load "<绝对路径>/import_to_skp.rb"
     ```
   - **手动菜单导入法**：`文件 (File) -> 导入 (Import)` 选择 `<variant_id>_model.dae`（勾选「合并共面 / Merge coplanar faces」）或 `<variant_id>_model.glb`（SU 2024+）。

### 场景 B：`sketchup_bin: null`（本机未检测到安装 SU 桌面版）
主动说明本机暂未检测到 SketchUp 客户端，并按优先级给出 **3 种零阻碍预览与导入方式**：
1. **在其他已装 SU 的电脑一键导入**：打开 `扩展程序 -> 开发者 -> Ruby 控制台`，运行 `load "<绝对路径>/import_to_skp.rb"` 一键生成 6 大设计师图层、全部房间相机标签与 `.skp`；
2. **免安装 SketchUp 网页版在线漫游**：浏览器访问 https://app.sketchup.com ，新建毫米项目后点击左上角菜单 `Import -> My Device`，直接拖入 `<variant_id>_model.glb` 或 `<variant_id>_model.dae`；
3. **系统级零软件秒级 3D 预览**：macOS 用户在访达（Finder）中选中 `<variant_id>_model.glb` 按**空格键（QuickLook）**即可直接 360° 旋转缩放查看。

---
name: furniture-3d-assets
description: 活动家具共享白名单库（`assets_library/`）毫秒级离线复用、开源 3D 模型库检索下载、毛发粒子与黑块/透明破面自动净化（`hygiene_report.json`）、`400×400` 四向正交朝向核验（`_quad_preview.png`）及定制柜分工规范。
---

# 活动家具 3D 资产库复用、自动净化与定制柜精描规范 (`furniture-3d-assets`)

为兼顾**照片级软装家具造型质感**与**全屋毫米级定制收口算量精度**，3D 深化严格遵循「**活动家具与布艺绿植走原生 `.blend/.glb` 高模资产库、定制柜与硬装走参数化精描**」双轨原则（配套材质升维与物理布光参数详见 [clay-first-pbr-staging](../clay-first-pbr-staging/SKILL.md) 及 [photoreal_3d_craft.md](../clay-first-pbr-staging/photoreal_3d_craft.md)）。

---

## 一、双轨分工边界

1. **活动家具、厨电、洁具、灯具与布艺绿植软装（严禁手绘几何方块，一律接入高模 `.blend` / `.glb` 真实 3D 资产）**：
   - 包含：三人沙发、休闲单椅、茶几/边几、餐桌椅、软包双人床、褶皱蓬松床品套件（`om_bedding_set_plush`）、捏褶抱枕（`om_pillow_creased`）、滚边飘窗软垫（`om_bay_cushion_piped`）、床头柜、床尾凳、成品书桌/梳妆台、圆妆凳、燃气灶/水槽/冰箱、马桶/花洒、艺术吊灯/台灯/百褶壁灯（`om_wall_sconce_pleated`）、陶罐橄榄树（`om_plant_olive_pot`）、绣球花艺（`om_floral_vase_hydrangea`）、香氛器皿组合（`om_decor_bottles`）及画框等。
   - **三级资产获取优先级**：① 优先直调仓库共享白名单库 `assets_library/`（41 件预验资产，加载器自动零拷贝回退 `<repo_root>/assets_library/` 并优先加载原生 `_norm.blend` 后回退 `_norm.glb`）；② 褶皱布艺、床品、坐垫、植物花艺与定制装饰灯具通过 [scripts/build_soft_assets.py](../../scripts/build_soft_assets.py) 走无头 Blender 布料物理模拟/细分高模生成入库；③ 新品类成品家具检索外部免鉴权开源库（BlenderKit Free + Poly Haven CC0）。
   - **复合资产子网格去重防叠面铁律**：当在成品床架 `.glb`（如 `om_bed_nw_walnut`）上方叠放独立高模褶皱床品套件（`om_bedding_set_plush`）时，必须在装配阶段剥离床架内置的简陋平板床垫与硬块枕头面片，严防两层床垫共面 Z-Fighting 黑斑。
2. **定制柜体与建筑硬装（按毫米尺度参数化精描）**：
   - 包含：通顶书柜、多宝博古柜、西厨水吧高柜、嵌入式厨电高柜、通顶衣柜、榻榻米及连接柜、定制台下盆浴室柜、淋浴房隔断、大理石壁炉、木格栅背景墙、飘窗石/坐垫、半开微透纱帘与垂褶布帘。
   - 全屋漫游级模型由 `hd blender-build` / `hd render-suite` 按 `state.json` 生成（LOD 200）；单柜真板件级深化走独立工作台 `hd millwork-studio`（LOD 350，详见 [millwork-studio](../millwork-studio/SKILL.md)）。

---

## 二、优先级第零步：仓库共享双格式白名单库 `assets_library/`（41 件预验资产 + 自动零拷贝回退）

仓库根目录内置跨项目共享白名单库 `assets_library/`（索引 [assets_library/index.json](../../assets_library/index.json)），已预置 **41 件**经人工四向朝向核验与网格材质净化的老钱风/现代轻奢家具、厨电、洁具、灯具及高模布艺/自然绿植软装资产（支持原生 `.blend` 与 `.glb` 双格式，导入全屋场景时由 `bpy_asset_loader.py` 自动回退至 `<repo_root>/assets_library/` 并经 `upgrade_imported_asset_materials` 注入 4K 微观法线、`Sheen/Coat` 与 `ShaderNodeBevel`）：

```bash
# 1. 按关键词或品类检索本地预验白名单库（零网络延迟）
hd asset-library list --query "sofa"
hd asset-library list --category decor

# 2. 按需显式引入项目 assets/ 目录（未显式拷贝时渲染引擎也会自动回退读取仓库 assets_library/）
hd asset-library use --id om_sofa_3seat --size 2100,900,800 -o <project>/assets

# 3. 批量重建 7 件布料物理褶皱与自然植物高模软装资产（.blend + .glb + 四向预览）
uv run python scripts/build_soft_assets.py

# 4. 将新项目中经过四向预览验证的优质外部模型沉淀回共享白名单库
hd asset-library register --asset-dir <project>/assets/<new_id> --category chair --tags "verified,old_money,chair" --notes "说明"
```
> **铁律**：凡 `hd asset-library list` 已命中的常规品类，直接执行 `hd asset-library use` 复用，严禁舍近求远重新联网盲搜下载。

---

## 三、外部新资产接入与自动净化四步流（仅白名单库未命中时）

1. **按品类与风格关键词检索外部候选模型**：
   ```bash
   hd asset-search "boucle armchair" --source blenderkit --limit 6
   hd asset-search "travertine coffee table" --source all --limit 6
   ```
   - 核对返回的 `dimensions_m`（排除整屋大场景或比例异常模型）与缩略图造型。

2. **下载归一化 + 自动毛发剥离与黑块/透明破面自愈（`hygiene_report.json`）**：
   ```bash
   hd asset-fetch blenderkit:<uuid> --id om_armchair_new --size 820,800,760 -o <project>/assets --align-front 180
   ```
   - `hd` 内部约定家具局部坐标系以 **`+Y` 为正面**（背靠墙时背面在 `-Y`）；社区模型多朝 `-Y`，常传 `--align-front 180`；圆茶几、圆墩等需保持正圆比例时加 `--preserve-xy-aspect`。
   - **内置无头 Blender 资产净化与材质自愈引擎**会在导出 `<asset_id>_norm.glb` 前自动执行并写出 `<asset_id>/hygiene_report.json`：
     - **毛发粒子与杂散飞线剥离**：自动移除 `CURVE / CURVES / HAIR / POINTCLOUD` 杂散对象（`stripped_stray_curves`）、毛发丝带微网格（`stripped_hair_ribbons`）及导致渲染卡死/面数爆炸的 `PARTICLE_SYSTEM` 与毛发 `NODES` 修改器（`stripped_particle_modifiers`），同时限制细分曲面 `<= 1` 级并按需减面至 `<= 18,000` 面；
     - **错误 `Alpha=0` 透明破面修复**：自动排查非透明材质（排除名称含 `glass/sheer/lens/water` 的真透明材质）上错误的 `Alpha < 1.0` 节点连线或 `BLENDED` 混合模式，强制恢复为 `Alpha = 1.0` 不透明实体（记录于 `fixed_alpha_materials`）；
     - **贴图丢失纯黑 `(0,0,0)` 材质自愈**：自动断开空像素死贴图节点，捕获因外部贴图缺失退化为纯黑 `(0, 0, 0)` 的材质（自动豁免 `black/iron/steel/bronze/metal/screen` 等合理深色金属件）并自愈为温润米灰基底色（记录于 `healed_black_materials`），同时将 `sRGB` 贴图均值同步写入 `Principled BSDF` 基础色，确保 `.glb`、`.blend` 与 SketchUp `.dae` 色彩一致。

3. **双图朝向核验门禁：`<asset_id>_preview.png` + `400×400` `<asset_id>_quad_preview.png`（必做）**：
   - 每次 `asset-fetch` / `asset-prep` 会同步产出两张朝向体检图：
     1. `<asset_id>_preview.png`（`512×512` 35mm 轴测图，带地面**红色 `+Y` 正面指示条**）；
     2. **`<asset_id>_quad_preview.png`（`400×400` 四向正交核验拼图）**：
        - **左上（TL）**：`+Y` 正立面（带地面**红色 `+Y` 正面指示条**——沙发坐面、椅面、床尾、柜门抽屉面必须正对此视角）；
        - **右上（TR）**：`-Y` 背立面（核查靠墙背面无多余背景板）；
        - **左下（BL）**：`+X` 右侧立面（带地面**绿色 `+X` 右侧指示条**——核查靠背倾角与底部 `Z=0` 贴地无悬空）；
        - **右下（BR）**：`-X` 左侧立面。
   - 若朝向反转或偏转 `90°`，调整 `--align-front` 重新运行 `hd asset-prep <source.glb|blend|obj|fbx> --id <asset_id> --size W,D,H --align-front <deg> [--preserve-xy-aspect] -o <project>/assets`（毫秒级复用本地源文件修正）。

4. **绑定 `state.json` 并一键装配**：
   - 在 `variants/<v>/state.json` 对应 `SceneItem` 上设置 `"asset_id": "<asset_id>"`，运行 `hd render-suite` 与 `hd export --format all` 即可通过共享网格实例高速装配并自动分流至 SketchUp `05_活动家具_Loose_Furniture` 或 `06_灯具五金软装_Fixtures_Decor` 图层（详见 [sketchup-export-preview](../sketchup-export-preview/SKILL.md)）。

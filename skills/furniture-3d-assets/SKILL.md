---
name: furniture-3d-assets
description: 活动家具共享白名单库（`assets_library/`）毫秒级离线复用、免费外部 3D 模型 MCP 与 CLI 工具矩阵（`3d-asset-server`、`blender-assets-mcp`、`sketchfab-mcp-server`、`blender-mcp`、`polydown`、`objaverse`、`gltf-transform`）、毛发粒子与黑块/透明破面自动净化（`hygiene_report.json`）、`400×400` 四向正交朝向核验（`_quad_preview.png`）及定制柜分工规范。
---

# 活动家具 3D 资产库复用、自动净化与定制柜精描规范 (`furniture-3d-assets`)

为兼顾**照片级软装家具造型质感**与**全屋毫米级定制收口算量精度**，3D 深化严格遵循「**活动家具与布艺绿植走原生 `.blend/.glb` 高模资产库、定制柜与硬装走参数化精描**」双轨原则（配套材质升维与物理布光参数详见 [clay-first-pbr-staging](../clay-first-pbr-staging/SKILL.md) 及 [photoreal_3d_craft.md](../clay-first-pbr-staging/photoreal_3d_craft.md)）。

---

## 一、双轨分工边界

1. **活动家具、厨电、洁具、灯具与布艺绿植软装（严禁手绘几何方块，一律接入高模 `.blend` / `.glb` 真实 3D 资产）**：
   - 包含：沙发、单椅、茶几/边几、餐桌椅、床具与褶皱床品套件、抱枕、床头柜、床尾凳、成品书桌/梳妆台、燃气灶/水槽/冰箱、马桶/龙头/花洒、吊灯/落地灯/台灯/壁灯、室内盆栽绿植、花艺器皿与桌面摆件等。
   - **资产获取「还原度第一、同还原度本地优先」原则**：
     - 所有活动家具、灯具、摆件、绿植及 PBR/HDRI 的选型以**目标方案或参考实景的造型、比例与质感还原度**为最高准则，本地共享白名单库 `assets_library/` 与外部网络 3D 资产库（`3d-assets`、`blender-assets`、`blender-mcp`、BlenderKit、Poly Haven、Sketchfab 等）均可自由检索选用；
     - **两边都有（本地与网络资产在造型与还原度上同等匹配）时，优先使用本地 `assets_library/`** 以免除重复下载；
     - **当本地库虽有同类家具（如已有某款餐椅/书桌椅）但造型风格与参考方案不符时，必须主动联网搜索、比对候选缩略图并拉取高还原度网络模型**（绝不可拿风格不符的本地资产凑数或手写简陋几何体顶替）。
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
> **选型准则（还原度优先，同还原度本地优先）**：先同时评估 `assets_library/` 本地资产与外部网络库（`3d-assets` / `blender-assets` / `blender-mcp`）候选模型对目标设计方案的造型匹配度；若本地与网络两边都有高度匹配的款式，优先选用本地资产；若网络模型造型还原度明显更高，果断下载网络模型并经 `hd asset-prep` 归一化后使用（优质通用款可再沉淀回本地库）。

---

## 三、外部高还原度资产检索与自动净化四步流（本地无高还原匹配款时）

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

---

## 四、免费外部 3D 模型 MCP 与 CLI 工具矩阵（扩展检索、批量拉取与瘦身）

当内置 `hd asset-search` 无法满足特定风格或需要跨平台聚合检索、批量扩充本地资产库时，优先使用以下已预装/已配置的免费 MCP 与 CLI 工具链。

### 1. MCP 服务矩阵（全局配置位于 `~/.gemini/config/mcp_config.json`）

| MCP 名称 | 来源仓库 | 核心能力与适用场景 | 费用与鉴权 |
| :--- | :--- | :--- | :--- |
| `3d-assets` | `arielshad/3d-asset-server` | **首选全能聚合**：并行检索 28+ 免费 3D 源（Poly Haven、BlenderKit 等），明确标注 CC0/CC-BY 协议，支持直接下载 `.glb/.gltf` 与 PBR/HDRI 到本地目录（亦支持远端免装端点 `https://3d.shep.bot/mcp`） | 完全免费、零 Key |
| `blender-assets` | `TimotheFCN/blender-assets-mcp` | **零门槛白嫖**：专注 Poly Haven + ambientCG + BlenderKit 免费区，自动过滤付费锁定资产 | 完全免费、零 Key |
| `sketchfab` | `gregkop/sketchfab-mcp-server` | **家具品类最全**：检索并下载 Sketchfab 免费 `.glb/.gltf/.usdz`，适合现代沙发、灯具、洁具、小众软装 | 免费注册填 `SKETCHFAB_API_KEY` |
| `blender-mcp` | `ahujasid/mcp-for-blender` | **实时交互式建模**：配合 Blender 插件将 Poly Haven / Sketchfab 模型直接拉入当前 Blender 视口摆放编辑 | 开源免费（需启用 Blender 插件） |

> **本地源码与可执行位置**：
> - Python MCP（`uv tool install`）：`~/.local/bin/blender-assets-mcp`、`~/.local/bin/blender-mcp`
> - Node.js MCP：`~/.local/share/mcp-servers/3d-asset-server/dist/cli.js`、`~/.local/share/mcp-servers/sketchfab-mcp-server/build/index.js`
> - 若需启用 `sketchfab` MCP，只需在 `~/.gemini/config/mcp_config.json` 的 `sketchfab.env.SKETCHFAB_API_KEY` 中填入免费注册获取的 Sketchfab API Token。

### 2. 命令行 CLI 与 Python 工具箱

```bash
# 1. 多源聚合命令行搜索免费 3D 模型（arielshad/3d-asset-server）
3d-asset-server search "modern armchair" --type model --free --limit 10

# 2. 批量拉取 Poly Haven 全站 CC0 3D 模型 / 2K PBR 材质 / HDRI（polydown）
polydown models -s 2k -mf gltf
polydown textures -s 2k
polydown hdris -s 2k

# 3. 超大开源 3D 数据集按标签兜底筛选下载 .glb（objaverse，托管于 Hugging Face）
uv run --with objaverse python -c "import objaverse; uids = objaverse.load_uids()[:3]; print(objaverse.download_objects(uids=uids))"

# 4. 下载后大体积 .glb 网格 Draco 压缩 + 贴图 WebP 瘦身（@gltf-transform/cli）
gltf-transform optimize raw_furniture.glb opt_furniture.glb --compress draco --texture-compress webp
```

### 3. 外部模型与 HDRI 接入流水线门禁（必做）

通过上述 MCP 或 CLI 获取的任何外部模型（`.glb` / `.gltf` / `.blend` / `.fbx` / `.obj`）或环境贴图（`.hdr` / `.exr`），**严禁未经核验直接盲挂入场景**，必须按以下顺序过检：

1. **联网下载落盘路径规范**：调用 MCP 下载工具时优先使用支持显式传入工作区目标目录的接口（如 `3d-assets:download_asset` 并传 `dest_dir="<project>/assets/online_cache"`），避免文件落入沙箱外系统缓存目录（如 `~/.xdg/cache`）导致无头 Blender 脚本读取失败；
2. **可选瘦身**：模型体积 `> 15 MB` 时先跑 `gltf-transform optimize` 压缩网格与贴图；
3. **归一化、顶点包围盒对齐与自动净化**：执行 `hd asset-prep <file> --id <asset_id> --size W,D,H --align-front <0|90|180|270> [--preserve-xy-aspect] -o <project>/assets`（或在自定义深化脚本中基于 `mesh.vertices` 实测顶点坐标做旋转后尺寸归一化，严禁读取未刷新的 `obj.bound_box`）；
4. **四向朝向与 HDRI 缩略图肉眼验真**：家具模型必查 `<asset_id>_quad_preview.png`（确认 `+Y` 正面、`Z=0` 贴地无悬空）与 `hygiene_report.json`；**任何 `.hdr` / `.exr` 环境贴图挂入 `World` 前必须先渲染一张缩略 PNG 肉眼验真（确认为真实摄影全景而非纯灰/条纹假占位文件）**；
5. **沉淀复用**：验证通过的通用优质家具，运行 `hd asset-library register --asset-dir <project>/assets/<asset_id> --category <cat> --tags "verified,..."` 收入共享白名单库 `assets_library/`。

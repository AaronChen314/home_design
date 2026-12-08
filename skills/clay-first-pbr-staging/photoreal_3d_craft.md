# 照片级室内 3D 建模与 Cycles 物理光追工程速查手册 (`photoreal_3d_craft.md`)

本手册沉淀 `homedesign-kit` (`hd`) 从「初步 CG 塑料感/纸盒感」进阶至「杂志级照片写实感（对标 3ds Max + Corona）」的核心几何参数、4K 微观材质节点配方、三级 `IES` 光域网辐射标定值与 Blender 4.x/5.x 无头管线避坑准则。

---

## 一、硬装与定制木作「去纸盒感」几何倒角与留缝规范

真实空间的硬装阳角与木作门板绝不存在数学意义上的 `90°` 锋利死直角，也绝不存在无分缝的整块平板。

| 构件类别 | 倒角半径与段数 | 法线平滑策略 | 工艺缝 / 退位标准 | 关键禁令与原因 |
| :--- | :--- | :--- | :--- | :--- |
| **双眼皮吊顶 / 深暗影窗帘盒 / 真开孔射灯杯 / 线型风口** (`Ceiling_*`) | `1.8 ~ 2.5 mm`，`segments=2`，`profile=0.5` | `BEVEL(angle_limit=32°, harden_normals=True)` + `WEIGHTED_NORMAL(keep_sharp=True, weight=100)` | 灯槽设 `44mm` 遮光挡檐；干区窗边预留 **`186mm` 深暗底窗帘盒**（`PocketTop` 用深色 `WallCapMat` 封顶于 `2786mm`，`22mm` 倒角 `PocketLip` + 双轨暗金属滑轨，帘头升入盒内 `2780mm`）；边吊做真实 **`32mm` 半径布尔开孔**配 `16mm` 深防眩黑杯射灯与 `54mm` 宽六叶片极简黑色线型出风口 | 严禁调用 Blender 4.1+ 已移除的 `mesh.use_auto_smooth`；严禁把窗帘顶死平贴在吊顶底面或用实心圆饼假贴射灯 |
| **一体式真开孔奢石台下盆台面** (`VanCntMono_*`, `KitCntMono_*`, `BarCntMono_*`) | `2.2 mm` (`segments=2`, `angle_limit=32°`) + 材质 `ShaderNodeBevel(2.2mm)` | 同上加权法线 + `16` 顶点流形共顶点单网格 (`add_cutout_slab`) | 整块石材台面内建矩形盆孔并下挂 `175mm` 陶瓷盆胆与暗缝黄铜下水，**台面顶面 0 拼接黑缝** | **严禁用「前/后/左/右四块独立立方体」拼凑开孔台面**，否则倒角后会在平整大理石台面上勒出四道黑色假拼缝 |
| **踢脚线及顶收口线** (`Obs_Skirting_*`, `Obs_SkirtCap_*`) | 主体 `2.0 mm`，顶线 `2.5 mm`，`segments=2` | 同上加权法线 | 底部贴地 `Z=0`，顶收口异色/胡桃木压线高 `10mm` | 门洞处自动随墙段断开，严禁横穿门洞 |
| **湿区墙地砖 / 过门石 / 雕塑地毯** | 砖 `1.5~1.8 mm`，过门石 `2.0 mm`，地毯 `2.5 mm` | 同上加权法线 | **仅湿区**切 `750×1500mm` 砖缝；**干区木地板严禁切方砖缝** | 干区木地板一旦切成 `650×650mm` 网格会瞬间退化为廉价地砖感 |
| **定制柜门 / 抽屉面** (`_bevel_door`, `BayDrw_*`) | 实体网格 `2.2 mm` (`segments=2`) + 材质 `ShaderNodeBevel(2.2mm)` | 同上加权法线 | 门间/周边/抽屉统一 **`DOOR_GAP_M = 0.002` (`2.0 mm`)**；深色柜体箱体前缘退至 `y_front - 0.020m`（门背板后 `1mm`） | 门缝过宽（`6~14mm`）显廉价玩具感，无深色退位箱体衬底则白门缝发虚糊成一片；现代平板烤漆门默认关闭假框（`shaker=False`） |
| **2.5D 分层布尔主墙壳** (`WallShell` / `WallMat`) | **严禁挂载网格 `BEVEL` 与 `ShaderNodeBevel`** | 保持原始平面硬法线 | 门窗洞口阳角由带 `2mm` 倒角的门套线/窗框压边收口 | **核心避坑**：`WallShell` 按窗台/门楣标高做 Z-Band 水平分层挤出，实体墙内部含水平封顶面；一旦挂倒角会在平整卧室/餐厅墙面上勒出贯穿全墙的水平横线伪影 |

---

## 二、4K 微观 PBR 材质通道黄金配方与 `Asset_*` 自动升维

消除「CG 塑料感」的核心，是用 **真实摄影测量扫描（Photogrammetry Scanned）4K/3K 微观法线凹凸（`_nor`）+ 微观粗糙度对比（`_rough`）+ 世界坐标 3D 表面微瑕（`Surface Imperfections`）+ 掠射角织物绒毛（`Sheen`）+ 多层介质清漆（`Coat`）** 替代程序化噪点与纯色漫反射。真实 CC0 扫描贴图拉取、线性空间校色与植物纹雕塑羊毛毯合成统一使用 [scripts/fetch_scanned_pbr.py](../../scripts/fetch_scanned_pbr.py)（辅以 [scripts/build_pbr_maps.py](../../scripts/build_pbr_maps.py) 维护手工泽利格方砖与奢石矿脉）。

### 1. 主材 Principled BSDF 通道标定表（`src/hd/blender/bpy_pbr.py`）

| 材质键 (`key`) | 贴图词干与扫描源 | 平铺尺度 (`repeat_m`) | `Roughness` | `Normal` 强度 | `Coat` `(Weight, Rough)` | `Sheen` `(Weight, Rough)` | 微观物理特征要点 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`sofa` / `fabric_white` / `curtain`** | `cream_boucle` (`3072²`，Poly Haven `polar_fleece` 实扫) | `0.44 ~ 0.58 m` | `0.84 ~ 0.86` + `_rough` | `0.62 ~ 0.85` | `0.0` | **`(0.90, 0.36)`** 暖象牙 Tint | 真实微距相机扫描羊羔绒簇绒凹凸 + 弧面边缘柔和织物逆光绒感，彻底告别白色塑料气球感 |
| **`pearl_mosaic`（手工泽利格釉面砖）** | `pearl_mosaic` (`4096²`) | `0.63 m` (`8×8` 砖) | 砖面 `0.05~0.11` / 灰缝 `0.78` | **`0.92`** + `Bevel 2.2mm` | **`(0.95, 0.032)`** | `0.0` | 法线贴图内建**单砖 `5°~8°` 随机法线微倾角 + 液态釉面波纹 + 圆润手工切边**，洗墙灯下呈现波光粼粼的手工釉面反射 |
| **`rug_pile` / `rug_border`** | `vintage_rug` (`4096²` 非对称流线植物叶脉浮雕 × 实扫毛麻微纤维) | `1.65 ~ 2.35 m` | `0.80 ~ 0.82` + `_rough` | `0.65 ~ 0.90` | `0.0` | **`(0.90, 0.36)`** | 暖象牙高台割绒岛、燕麦阶梯领与深棕摩卡雕刻叶脉沟槽融合 `polar_fleece` + `rough_linen` 实扫毛绒纤维 |
| **`jade_marble` / `warm_calacatta` / `nero_marble`** | `cold_emerald` / `warm_calacatta` / `nero_marquina` (`3072²`) | `1.65 ~ 1.75 m` | 晶体 `0.04` / 矿脉 `0.18` + 3D 微瑕 | `0.34 ~ 0.36` + `Bevel 2.2mm` | **`(0.92, 0.028)`** | `0.0` | 镜面抛光清漆层叠加世界空间 3D `Surface Imperfections (±0.045)`，映出花艺器皿与树影且绝无死板 CG 镜面感 |
| **`walnut` / `oak_floor` / `wet_floor`** | `smoked_walnut` (`walnut_veneer`) / `basketweave_parquet` (`herringbone_parquet`) / `roman_travertine` (`marble_01`) | `1.15 m` / `2.40 m` / `1.50 m` | `0.25~0.36` + 实扫 `_rough` + 3D 微瑕 | `0.64 ~ 0.74` + `Bevel 2.2mm` | `(0.36, 0.15)` / `(0.24, 0.24)` / `0.0` | `0.0` | 100% 保留实扫木皮导管孔、单条木地板色差与罗马洞石天然孔隙层理（线性 RGB 校色 + `Non-Color` 原生直存规避 AgX 偏色） |
| **`cognac` / `door`（鞍皮 / 香槟烤漆）** | `cognac_leather` (`leather_red_02` 实扫) / `limewash_plaster` (`beige_wall_001` 实扫) | `0.55 m` / `3.20 m` | 实扫 `_rough` + 3D 微瑕 | `0.72` / `0.10` + `Bevel 2.2mm` | `(0.28, 0.28)` / `(0.36, 0.15)` | `(0.22, 0.40)` / `0.0` | 真实头层牛皮毛孔折痕与微瑕缎面烤漆漫射高光 |
| **`sheer`（物理逆光透光亚麻纱）** | `linen_voile` (`2048²`，Poly Haven `rough_linen` 实扫) | `0.42 m` | `0.52` | `0.55` | `0.0` | `(0.80, 0.36)` | **专用物理节点树**：`50% Principled + 50% Translucent(#FFF9EE)` -> 经 `LayerWeight(Facing 0.38 -> 0.32..0.75)` 混合 `Transparent` -> 经 `LightPath(Is Shadow Ray)` 透射 `(0.84, 0.82, 0.79)` 柔化阳光 |

### 2. 导入外部资产材质自动升维（`upgrade_imported_asset_materials`）与豁免铁律
- **痛点**：开源 `.glb` 模型受 glTF 标准限制，导入后常丢失 `Sheen`、`Coat` 与微观法线，甚至退化为低清纯色网格。
- **解法**：全屋装配完毕后自动遍历所有 `Asset_*` 对象的去重材质槽，采用 **`TexCoord.Object` + `TexImage(projection='BOX', projection_blend=0.25)`** 无视烂 UV 直接注入真实物理尺度的 4K 微观贴图：
  - 布艺软包/抱枕/餐椅坐垫（`scale=3.2`）-> `cream_boucle` 法线/粗糙度 + `Sheen 0.92`；
  - 鞍皮单椅（`scale=3.0`）-> `cognac_leather` 荔枝纹法线/粗糙度 + `Coat (0.28, 0.28)` + `Sheen 0.22`；
  - 石材茶几/餐桌台面/陶瓷器皿（`scale=1.8`）-> 石材微粗糙度 + **`Coat (0.92, 0.03)`** + `Bevel 2.0mm`；
  - 胡桃木/橡木框架桌腿（`scale=2.5`）-> `smoked_walnut` 微导管法线 + `Coat (0.32, 0.18)` + `Bevel 1.8mm`；
  - 黄铜/深铁艺金属腿 -> 约束真实拉丝粗糙度 `0.18 ~ 0.28` + `Bevel 1.5mm`。
- **自然植物、灯罩与书页豁免词表（必守）**：材质名含 `petal / leaf / foliage / bark / soil / moss / fruit / planter / alabaster / shade / page_block` 时**严禁套用石材清漆或布艺染色节点**（`book_*` 多材质艺术画册封面亦保留橄榄亚麻、鞍皮、燕麦布与烫金书脊原色），必须保留树叶花瓣、仿古洞石铜口花瓮（`om_plant_olive_pot` 640+ 双色叶片）、书页切口与透光云石灯罩的原生质感。
- **无头 Blender `CLOTH` + `COLLISION` 真实物理布料软装（`scripts/build_soft_assets.py`）**：`om_bedding_set_plush`（碰撞床垫 + 32 帧重力垂坠被芯 + 36 帧床尾斜搭焦糖羊绒毯 + 4 只重力落位滚边枕）与 `om_pillow_creased`（34 帧气压充盈 + 重力压平底面捏角抱枕）均通过真实布料动力学解算烘焙为 `_norm.blend` + `_norm.glb`。

---

## 三、建筑摄影师退墙近裁切相机、`AgX` 胶片色彩、树影 Gobo、卫浴洗墙 `IES` 与 `Fog Glow` 标定表

要做出对标 3ds Max + Corona 的商业室内摄影感，必须结合**「`26~32mm` 中焦退墙近裁切建筑机位 + 窗外 `1.55m` 纯阴影树冠 Gobo 斑驳阳光 + 室内 `2700K~2850K` 分区 `.ies` 洗墙 + 极低干扰漫射托底 + 高阈值 `Fog Glow` 柔光」**。

| 模块 / 光源层级 | 节点、参数与光域网文件 (`textures_library/ies/`) | 色温 / 焦段 | 标定强度 / 关键阈值 | 软阴影 / 裁切标准 | 布光与构图视觉作用 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **建筑摄影师相机** (`auto_render.py`) | 紧凑房/卫浴**退墙近裁切**（`back = 0.90~2.08m`）+ 开阔房防残片内机位 | 卫浴 `32mm` (`shift_y=-0.08`)；次卧退墙 `29mm`；客厅/主卧/内机位 `26mm` | `clip_start = max_rz + 55mm`（自动越过墙面与 `8°` 微启门扇） | `±15°` 纵深 `>= 1.25m`、近景高柜遮挡 `<= 0.035m²`、平端帽 `LOS(cap_style=2)` | 彻底告别 `22mm` 超广角边缘拉伸变形、门框黑边残片与吊柜压顶黑梁，在 `5m²` 主卫也能以 `32mm` 完整平视纳入整组奢石台盆柜+镜柜+马桶+三联动淋浴房 |
| **色彩管理与柔光合成** | `AgX` + `AgX - Medium High Contrast` + Blender 5.3 `CompositorNodeGlare` (`Fog Glow`) | 暖白辉光 Tint `(1.0, 0.96, 0.90)` | **`exposure = 0.52`**；Glare `Threshold=1.9, Strength=0.24, Size=0.28` | 仅挂载于 `pbr` 阶段（`clay/cutaway` 自动关闭） | 兼顾东向直晒厅卧丝滑高光与西/北向餐厨次卧温润奶油中灰；窗边逆光与镜柜灯带溢出细腻 Corona 空气感柔光晕 |
| **室外天光 + 树影 Gobo 斜阳** | `sunny_park_2k.hdr` + `GoldenSun` + 外偏 `650mm` `WinPortal` + 外偏 `1.55m` `GoboCanopy_*` | HDRI 原色 + 太阳 `(1.0, 0.95, 0.86)` | 室内 HDRI **`1.95`**（鸟瞰 **`1.18`**）；`SUN energy = 2.45`，张角 `2.4°` | `GoboCanopy_*` 仅开 `visible_shadow=True`（相机/漫射/高光/透射全关） | 阳光穿过树叶孔隙 Gobo 与物理透光亚麻纱帘，在实扫人字拼地板、台面与榻榻米床尾投出自然摇曳的斑驳树影光斑 |
| **一级重点光：防眩射灯与卫浴台盆聚光** | `POINT` + `ShaderNodeTexIES` (`downlight_cob_38deg.ies`) | `Blackbody 2850K` | 干区 **`Strength = 96.0`**；卫浴台盆上方专设点射 **`Strength = 145.0`** | 干区 `22 mm` / 卫浴 `24 mm` | `38°` 真开孔深黑杯防眩光束，在挂画墙洗出双曲线扇形光斑，并在主卫翡翠奢石台面与黄铜龙头上打出通透高光核心 |
| **二级氛围光：柜内洗墙与卫浴洞石掠射灯** | `POINT` + `ShaderNodeTexIES` (`cabinet_washer_fan.ies`) | 柜内 `2700K` / 卫浴洗墙 `2750K` | 柜内 **`Strength = 40.0`**；卫浴罗马洞石掠射洗墙（每卫 `2~3` 盏）**`Strength = 168.0`** | 柜内 `15 mm` / 卫浴 `28 mm` | 柜内距背板 `95mm` 按柜宽布 `1~3` 盏洗亮泽利格手工砖；卫浴淋浴区与马桶背墙距墙 `220mm` 向下掠射，洗出罗马洞石天然孔隙明暗戏剧感 |
| **三级装饰光：床头百褶壁灯** | `POINT` + `ShaderNodeTexIES` (`sconce_updown_wash.ies`) | `Blackbody 2700K` | **`IES Strength = 28.0`** | `0.024 m` (`24 mm`) | `0°..180°` 双半球配光，在卧室格栅护墙板与艺术挂画两侧投出上下双向羽毛暖光晕 |
| **微弱漫射托底** (`RoomBounce_*`) | `AREA`（关闭相机/高光/透射可见性） | `3200K` 暖白 | 干区 **`12.5 W`** / 卫浴 **`8.5 W`**，`size = 2.0 m` | 面光源自然软影 | 托亮背光房间奶油漆柜门暗部且绝不冲淡窗边阳光与卫浴洞石 `IES` 光影对比 |

---

## 四、Blender 4.x / 5.x 无头管线五大实战排障手册

1. **Blender 5.3 无头模式下 `AgX` Look 与 Metal GPU 静默失效**：
   - **现象**：通过 `bl_rna.properties["look"].enum_items` 或 `compute_device_type.enum_items` 预检枚举时，Blender 5.3 无头上下文未初始化 UI 缓存，返回空列表或仅 `['NONE']`，导致代码跳过 `AgX - Medium High Contrast` 与 GPU 加速。
   - **修复**：直接用 `try: vt.look = "AgX - Medium High Contrast" except TypeError:` 赋值；macOS Apple Silicon 无头渲染显式设 `compute_device_type = "METAL"`、仅勾选非 CPU 设备，并设 `prefs.metalrt = "OFF"` 规避后台 XPC 光追内核编译卡死（40 核 M4 Max 单张 `1080p @ 64 samples` 稳定 `~12 秒`）。
2. **窗户补光灯板烧穿窗帘纯白锯齿过曝**：
   - **原因**：`AREA` 补光板贴窗内侧与半透纱帘网格相交，触发 `1/r²` 距离趋零能量爆炸。
   - **修复**：`render_suite.py` 计算外窗外法线，强制将补光板移至**室外侧 `650mm`**，并关闭 `camera / glossy / transmission` 射线可见性。
3. **成品床架 `.glb` 与独立高模床品套件 Z-Fighting 共面花斑**：
   - **原因**：部分外部床架资产（如 `om_bed_nw_walnut`）网格内自带平板灰床垫与硬块枕头，再叠放 `om_bedding_set_plush` 会产生共面穿插黑斑。
   - **修复**：在 `bpy_items.py` 装配床架时按子材质名（如 `chenille`、`plain grey`）自动剥离内置简陋床垫/枕头面片，仅保留纯净实木/软包床框承载高模褶皱床品。
4. **项目局部贴图目录遮蔽仓库最新 4K 贴图库**：
   - **原因**：若 `<project>/assets/textures/` 残留早期低清贴图，按整目录优先查找会屏蔽 `textures_library/textures/` 的 4K 升级图。
   - **修复**：`bpy_pbr.py` 采用 `_resolve_tex(tex_dir, fname)` **按单文件名逐级回退**，项目无自定义覆写时无需在项目内冗余拷贝贴图。
5. **纯 Blender 脚本依赖隔离红线（由 `test_blender_pipeline.py` AST 守护）**：
   - `src/` 下所有 `bpy_*.py` 运行于系统 Blender 内置 Python，**严禁 `import hd`、`pydantic`、`shapely` 或 `ezdxf`**，仅允许使用 Python 标准库、`bpy / bmesh / mathutils` 及同目录 `bpy_*.py` 模块；一切 Shapely 布尔切墙与相机防遮挡计算必须在 `.venv` 侧预解算为 JSON 后传入。

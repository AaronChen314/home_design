---
name: clay-first-pbr-staging
description: 室内 3D 建模总纲：参数化硬装与原生 .blend/.glb 高模软装双轨分工、白模先行四阶递进法，以及消除「CG 塑料感与纸盒感」的四大照片级工程支柱（1.5~2.5mm 加权倒角与 2mm 柜门暗缝、4K 微观 PBR 与手工釉面砖 Sheen/Coat、AgX + 三级 IES 光域网扇形洗墙与物理透光纱帘）。在执行全屋 3D 建模渲染（`hd render-suite`、`hd palettes`）或排查 Cycles 光追质感问题时使用。
---

# 室内 3D 建模与照片级 Cycles 光追规范 (`clay-first-pbr-staging`)

要同时实现**设计师施工级毫米算量精度**与**对标 3ds Max + Corona 的照片级视觉质感**，全屋 3D 深化必须严格遵守**「参数化硬装 × 高精资产库软装」双轨架构**与**「白模先行四阶递进法」**。

> **深度工艺参数与 Blender 5.x 排障速查**：倒角半径、4K 材质通道黄金数值、三级 `.ies` 辐射强度标定值及五大无头渲染避坑详见同目录手册 **[photoreal_3d_craft.md](photoreal_3d_craft.md)**。

---

## 一、架构第一原则：「粗白模中性体块拟合 × 场景深化 AI 自适应编码 × 高精资产库软装」

1. **分阶段深化边界（拒绝通用脚本过度风格化）**：
   - **户型粗白模阶段（空间布局拟合）**：`src/hd/blender/` 通用管线只负责生成**干净、无特定风格预设的中性建筑壳体与基础体块**（墙体门窗、基础吊顶/窗帘盒、地面与简洁柜体体量），用简单体块快速验证平面布局、比例与动线，**严禁在通用管线中硬编码特定风格的浮雕门线、挂画、壁灯、花瓶或摆件**；
   - **重点空间/全屋精细深化阶段（AI 自适应参考素材）**：当进入主厅、餐厨、卫浴等空间的精细化建模与真实感还原时，结合该场景提供的输入素材（参考效果图、VR 全景、设计细化资料等），读取 `base_shell.json` / `state.json` 确定性坐标，在项目变体目录（`<project>/variants/<v>/`）下由 AI 自由编写**自适应场景专属 `bpy` 脚本**，精准还原目标画面的曲面造型、柜门分格、材质拼缝与光色氛围（单柜板件级拆单另走 [millwork-studio](../millwork-studio/SKILL.md)，未明确要求拆单前不在全屋阶段拆内胆板件）。
   - **深化前置多源对账红线**：动笔写深化 `bpy` 脚本前，必须把 CAD 平面、顶面吊顶剖面/设备图层、墙身终饰标注以及参考画面多角度（含仰视顶面与反向回望视角）交叉对清，**严禁仅凭 2~3 张平视截图盲猜三维梁顶关系**；开放平层做局部空间深化时**必须保留全层真实外轮廓与相邻门洞/过道/楼梯连通视线，严禁人为砌假截断墙只建半个厅**。
2. **软装、活动家具、洁具、植物与装饰灯具 100% 调取高还原度 3D 资产（严禁手绘几何体拼凑）**：
   - 沙发、单椅、餐桌椅、床具床品、抱枕、成品茶几/边几、马桶/龙头/花洒、装饰灯具与绿植摆件**严禁用立方体/圆柱体（`add_prim`）手画拼凑**；
   - 遵循**「还原度第一、同还原度本地优先」**（详见 [furniture-3d-assets](../furniture-3d-assets/SKILL.md)）：本地 `assets_library/` 与网上免费 3D 模型库均可检索对比，优先选用造型最贴合参考画面的资产，匹配度相当时优先用本地库；装配成品床架叠放独立床品时，自动剥离床架内置简陋平板床垫面片，杜绝共面 Z-Fighting。
3. **纯室内模型红线（窗外统一采用做法 A `World` 4K 球面实景 HDRI）**：
   - 户型 `.blend` 模型主要用于室内空间观察与交付，**所有三维实体网格必须严格收敛在建筑外墙与阳台物理红线以内（`exterior_outlier_count == 0`），严禁在窗外建模假别墅、假围墙或高面数 3D 景观树**；
   - 窗外背景一律采用**做法 A**：在 `World` 环境节点中挂载经肉眼验真的 4K 实景球面全景 HDRI（如 `textures_library/hdri/residential_garden_4k.hdr`），用 `Light Path -> max(Is Camera Ray, Is Transmission Ray)` 将「室内 GI 天光照度」与「窗外相机/玻璃直视曝光、方位角旋转、地平线高度」双路解耦。

---

## 二、白模先行四阶递进法（先锁几何、后上光影）

1. **阶段一：秒级 Sculta 素白模 / 分房剖切白模排雷（优先 `clay-build` / `--engine sculta`，深度核验可切 Blender `cutaway`）**
   ```bash
   # 极速体块核验（~4s，零 Blender/GPU）：Sculta 一键出全屋轴测 + 4 级分组 SketchUp .dae/.rb（也支持 Stage 0 直接输入 base/base_shell.json）
   hd clay-build variants/<v>/state.json -o variants/<v>/clay_sculta/

   # 室内空间感与狭小空间无死角白模审片（Blender Workbench 保留吊顶 + 隐藏玻璃）：
   # 1) 默认首选（~18s）：人在房间内满屏平视（z=1.42m 广角 + 射线自动隐藏背墙/门窗框/邻房遮挡物，零切面、零白边、零腰斩家具）
   hd render-suite variants/<v>/state.json --stage inroom -o variants/<v>/renders_inroom/
   # 2) 按需补充：全屋 4 刀东西/南北贯通大剖面 + 每房独立隔离的双向去前墙盒中盒平视与 45° 双向斜角（~14s）
   hd render-suite variants/<v>/state.json --stage diorama -o variants/<v>/renders_diorama/
   # 3) 按需补充：每房四面正交 3D 剖切立面（N/S/E/W，0 畸变逐面核对柜体门洞）
   hd render-suite variants/<v>/state.json --stage section -o variants/<v>/renders_sections/
   ```
   - **Sculta 与 Blender Workbench 明确分工及 Sculta 避坑红线**：
     - **能力边界**：Sculta 原生只支持外部正交/轴测视图（无室内透视相机、无任意平面剖切），因此 **Sculta 只用于 Stage 0/1 秒级体块核验、4 级分组 SketchUp `.dae` 速导与单柜拆板**；一旦要看**室内空间感、盒中盒平视、45° 斜角或全屋大剖面**，直接跑 `hd render-suite --stage diorama` / `--stage section`（自动复用已有 `scene.blend`），严禁用 Sculta 硬凑室内视角。
     - **手写 `.sculta` 语法与环境红线**：① 注释符必须用 `#`（严禁 `//`）；② 旋转必须用位置参数 `rot(rx, ry, rz)`（严禁 `axis=` 关键字）；③ 多构件导出/渲染必带 `--scene`（否则只导出最后一个零件）；④ 玻璃材质加 `alpha=0.28`；⑤ macOS 无 GitHub 预编译原生二进制，优先用 `npm i -g sculta-3d` 安装跨平台 WASM CLI（`hd doctor` 已支持自动检测）。
   - 剥离贴图与色彩干扰，零盲区核查：① 吊顶跌级是否压窗洞或挡柜门；② 高柜是否严丝合缝齐平边吊 `SOFFIT` 或统一顶线（零积灰缝）；③ **三大柜体立面常规是否达标（无参考图自主设计时；有参考图/VR 输入则以实景造型为准）**：客厅电视/收纳墙默认通顶满墙高柜（含 `middle_open` 电视龛）、**卧室正对床尾是否为 `750~820mm` 横向多门半高矮柜且旁置斗柜是否为 `960~1150mm` 单列横抽构造（一列上下叠排抽屉、高于床尾半高柜）**、**厨房所有非外窗实墙地柜上方是否已完整建出成套吊柜 + 烟机吊柜 + 冰箱顶柜**（**Sculta 降外墙轴测切图红线**：外墙降为 `280mm` 基座剖切时，**严禁一并隐藏贴该墙的厨房悬挑吊柜**！必须完整保留全部 `z = 1550~2400mm` 吊柜与 `z = 880~1550mm` 中间操作留空层，并在并列总图中同时纳入 `SE / NE / NW / SW` 四向剖切视角，确保任何视角都能清晰识别「下地柜 + 中留空 + 上吊柜」两段式立面）；④ 水槽与台下盆是否真实开孔下沉 `175mm`；⑤ 飘窗石、门套与斜墙封板是否严密收口。
   - **3D 建模与白模审片标准切图方案（解决玄关/卫浴/厨房等狭小空间室内机位撞墙死角，所有建模类任务统一按此产出并呈现）**：
     - 统一使用无头 Blender **`BLENDER_WORKBENCH`**（`STUDIO` 灯光 + `CAVITY(BOTH)` 折线 + 暖白单色覆写，**保留真实天花吊顶**并隐藏玻璃面片保持通透，单张 `~0.3s`，整套 50 张仅 `~20s`）：
       0. **默认首选：人在房间内满屏平视（`--stage inroom`，每房 2 站位）**：相机置于人眼高度 `z=1.42m`（`20~22mm` 两点透视），先预隐镜头侧非本房邻房构件，再用多轮射线检测 + 完整 `it_*/op_*` ID 级联隐藏背后整面遮挡墙及附着门窗框/开关/导轨，**零切面、零白边、零腰斩家具**，画面 100% 充满真实室内空间；
       1. **全屋贯通大剖面（`--stage diorama`，4 张）**：东西向 2 刀（南区看北 / 中区看北）+ 南北向 2 刀（西区看东 / 东区看西，50mm 长焦透视，`clip_start` 精准落于剖切线），一眼看穿相邻空间联通、梁高与吊顶跌级；
       2. **单空间独立隔离去前墙“盒中盒”双向平视（每房 2 张）**：隐藏邻房构件并裁剪跨房长墙，相机退至房间外 `1.8~4.0m`、人眼高 `z=1.42m`、`32mm` 镜头垂直面向主墙，保留完整吊顶、筒灯与 3D 进深，彻底消灭 `1m` 宽玄关/卫浴贴墙废图；
       3. **单空间独立隔离 45° 双向斜角盒中盒透视（每房 2 张：`SE→NW` + `NW→SE`）**：基于单房隔离模型做 45° 斜切，补足横平竖直之外的两面内墙夹角与立体纵深关系（零邻房干扰）；
       4. **按需单空间四面 3D 正交剖切立面（`N / S / E / W`，每房 4 张）**：使用 `ORTHO` 正交相机 + `clip_start = 1.0 + min(0.66, depth*0.42)`，零畸变逐面核对每面墙的柜体分格与门洞收口。
     - **强制呈现格式（会话直出可点击表格 + 自动附带离线 HTML 画册）**：`hd render-suite --stage diorama|section` 已自动生成离线本地 `<stage>_gallery.html` 供用户浏览器一键纵览；同时凡建模/白模类任务，**不要只给本地 HTML 链接**，必须在会话回复中**直接用 Markdown 表格**按「全屋大剖面表」+「各空间分视角表（正向盒中盒 A/B、45° 斜角 D1/D2，按需附 N/S/E/W）」列出所有产物的可点击 `file://` 原图链接，让用户直接在对话中逐张点击核验。
2. **阶段二：低上下文毫秒级硬装微调闭环（`room-view` + `item-patch` + `millwork-elevations`）**
   ```bash
   hd room-view variants/<v>/state.json --room <room_id>
   hd millwork-elevations variants/<v>/state.json --room <room_id> -o variants/<v>/elevations/
   hd item-patch variants/<v>/state.json --id <item_id> --set '{"lod200": {"align_top": "soffit"}}'
   ```
   - 严禁带重材质返工或整份重写大型 `state.json`；基于 ~30 行单房切片与 2D 木作立面图快速闭环几何并复跑白模锁死硬装（前置标高门禁详见 [elevation-and-3d-staging](../elevation-and-3d-staging/SKILL.md)）。
3. **阶段三：七通道材质基底与参考美图泛化分流（`hd palettes` & `hd schema style_channels`）**
   - 运行 `hd palettes --project <project_dir>`：通用无偏见白模/基底优先使用 **`neutral_studio`**（零老钱拼花/胡桃木/羊羔绒预设绑定），或选用差异化内置基底（`minimal_microcement` / `oriental_quiet_luxury` / `french_cream` / `old_money_emerald`）；针对小红书/Pinterest 参考美图则在 `<project>/assets/palettes/<name>.json` 中按 `wall / ceiling / floor / wood / stone / metal / fabric` 七通道编写自定义色板或走白模上画泛化（详见 [reference-style-generalization](../reference-style-generalization/SKILL.md)）。
4. **阶段四：4K 微观 PBR + `AgX` + 三级 `IES` 光域网 Cycles GPU 成片（`pbr`）**
   ```bash
   hd render-suite variants/<v>/state.json --stage pbr --samples 64 -o variants/<v>/renders_pbr/
   ```
   - 一键输出 `2560×1440` 棚拍灰底去顶鸟瞰、各房间 `1920×1080` 建筑摄影师 `26~32mm` 两点透视（紧凑卫浴/次卧自动启用**退墙近裁切 `clip_start`** 与卫浴 `shift_y = -0.08`）光追成片与 `suite_gallery.html` 画廊（局部补算加 `--rooms <r1,r2>`；客户正式汇报级「大场景严格正视 + 45° 浅景深微距特写」分镜加 `--camera-style presentation --angles-per-room 2`，详见 [presentation-shot-camera](../presentation-shot-camera/SKILL.md)）。

---

## 三、消除「CG 塑料感与纸盒感」的四大照片级工程支柱

1. **支柱一：硬装 `1.5~2.5mm` 加权倒角 + `186mm` 深暗影窗帘盒 + 一体流形开孔奢石台面 + `2.0mm` 柜门暗缝**
   - 吊顶跌级/灯槽、踢脚线、湿区砖缝、过门石、地毯、**单网格流形盆孔石材台面（`add_cutout_slab`，0 台面假拼缝）**与门板统一挂载 2 段 `BEVEL (1.5~2.5mm, harden_normals=True) + WEIGHTED_NORMAL(keep_sharp=True)`，干区窗边内嵌深色封顶窗帘盒隐藏帘头与双轨，边吊布尔挖出真实 `32mm` 射灯深黑杯孔洞；
   - **2.5D 分层墙体禁令**：`WallShell` 与乳胶漆 `WallMat` **严禁挂网格或材质倒角**，防止追踪内部水平切片封顶边在整墙上勒出水平横纹；
   - 全屋定制柜门与抽屉严禁画成“整块平板贴线”，必须与 [custom-millwork-design](../custom-millwork-design/SKILL.md) 外观余量体系衔接：独立建出 **`18~22mm` 真实门抽板厚外凸体块**、板间 **`2.0mm` (`0.002m`) 工艺暗缝**（深色箱体前缘退至门背板后 `1mm` 形成锐利阴影线）、顶底 **`10/15mm` 阴影退缝与内退 `25~40mm` 的内藏踢脚基座**、靠墙收口条齐平/微退错台、免拉手斜切指槽以及顺纹/横纹 UV 纹理方向区分。
2. **支柱二：Poly Haven CC0 实扫 4K/3K PBR + 3D `Surface Imperfections` + 导入资产 `BOX` 自动升维（`bpy_pbr.py`）**
   - 由 [scripts/fetch_scanned_pbr.py](../../scripts/fetch_scanned_pbr.py) 与 [scripts/build_pbr_maps.py](../../scripts/build_pbr_maps.py) 维护 `textures_library/textures/` 实扫多通道贴图库（支持项目按单文件自动回退）：
     - **实扫木石皮布与流线植物浮雕羊毛毯**：7 套真实摄影测量扫描贴图（人字拼木地板、胡桃木皮、罗马洞石、羊羔绒、头层鞍皮、微水泥肌理漆、透光亚麻纱）配合 `4096²` 非对称流线植物叶脉高低绒雕塑地毯（`vintage_rug`）与 `Sheen 0.90`；
     - **手工釉面起伏、奢石清漆与 3D 表面微瑕**：主书柜 `8×8` 手工泽利格方砖（`pearl_mosaic`，`Coat 0.95`）及奢石/木地板/烤漆叠加世界坐标 3D `Surface Imperfections` 微粗糙度起伏，打破死板 CG 镜面反射；
     - **外部资产零染色物理微升维**：`upgrade_imported_asset_materials` 仅对外部导入的 `Asset_*` 补齐织物 `Sheen`、木石金属 `Coat`/`ShaderNodeBevel(1.5~2.0mm)` 与 3D `Surface Imperfections`，**绝不篡改导入模型原有的木种纹理与织物色彩**（同时自动豁免树叶花瓣、洞石花瓮、书页切口与云石灯罩 `petal/leaf/bark/moss/planter/alabaster/shade/page_block`）。
3. **支柱三：`26~32mm` 退墙近裁切机位 + `AgX` (`0.52 EV`) + 树影 Gobo + 分区 `.ies` 洗墙 + `Fog Glow`（`bpy_suite_render.py`）**
   - **建筑摄影机位与色彩**：紧凑空间自动退至墙后 `0.90~2.08m` 并以平面 `clip_start` 净除背墙，以 `29~32mm` 无畸变中焦完整构图；强制启用 `AgX - Medium High Contrast`（`exposure = 0.52`）与 Blender 5.3 `CompositorNodeGlare(Fog Glow, Threshold=1.9, Strength=0.24)`；
   - **三级真实 `IESNA:LM-63-2002` 光域网 + 卫浴洞石掠射洗墙**：天花防眩射灯 `downlight_cob_38deg.ies`（`2850K`, 干区 `96` / 卫浴台盆点射 `145`）、柜内与卫浴洗墙 `cabinet_washer_fan.ies`（柜内 `40 @ 2700K` / 卫浴罗马洞石掠射洗墙 `168 @ 2750K`）、床头壁灯 `sconce_updown_wash.ies`（`28 @ 2700K`）；
   - **树冠 Gobo 斑驳斜阳与物理逆光纱帘**：窗外 `1.55m` 挂载纯阴影射线树冠遮光片 `GoboCanopy_*`（配合外偏 `650mm` `WinPortal`、`sunny_park_2k.hdr` `1.95`、`GoldenSun` `2.45` 及干区 `12.5W` / 卫浴 `8.5W` 低干扰漫射托底），阳光穿过纱帘投出柔和树影光斑。
4. **支柱四：几何数学体检 + 两段式渲染与 100% 原寸局部放大审片门禁**
   - **保存 `.blend` 后必跑数学体检**：运行 `blender -b <scene.blend> --python-exit-code 1 -P scripts/check_blend_geometry.py -- --base <base_shell.json>`，确保 `exterior_outlier_count == 0`（无任何网格越出外墙污染室外）且 `coplanar_conflict_count == 0`（硬装墙顶地与柜体 0 同向共面 Z-Fighting 闪烁）；
   - **两段式出图与 100% 局部放大负向挑刺**：正式高采样渲染前先跑低分辨率（如 `640×360`）快检相机遮挡、前景裁切与资产比例异常；高清成片产出后，**严禁只看缩略全图**，必须对以下高危部位做 **100% 原寸裁切自检**：① 吊顶跌级交接、弧形梁底与窗帘盒留槽有无黑三角伪影或漏建；② 中央空调出/回风口位置与布尔开孔是否准确；③ 柜体与墙顶地收口有无异常漏光缝隙、柜门分格比例是否贴合参考；④ 活动家具朝向与接地是否严密、窗纱与窗外 HDRI 曝光是否自然不过曝；⑤ 导出 SketchUp `.dae` 时已自动隔离 `Non-Color` 法线/粗糙度贴图（详见 [sketchup-export-preview](../sketchup-export-preview/SKILL.md)）。

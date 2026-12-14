---
name: clay-first-pbr-staging
description: 室内 3D 建模总纲：参数化硬装与原生 .blend/.glb 高模软装双轨分工、白模先行四阶递进法，以及消除「CG 塑料感与纸盒感」的四大照片级工程支柱（1.5~2.5mm 加权倒角与 2mm 柜门暗缝、4K 微观 PBR 与手工釉面砖 Sheen/Coat、AgX + 三级 IES 光域网扇形洗墙与物理透光纱帘）。在执行全屋 3D 建模渲染（`hd render-suite`、`hd palettes`）或排查 Cycles 光追质感问题时使用。
---

# 室内 3D 建模与照片级 Cycles 光追规范 (`clay-first-pbr-staging`)

要同时实现**设计师施工级毫米算量精度**与**对标 3ds Max + Corona 的照片级视觉质感**，全屋 3D 深化必须严格遵守**「参数化硬装 × 高精资产库软装」双轨架构**与**「白模先行四阶递进法」**。

> **深度工艺参数与 Blender 5.x 排障速查**：倒角半径、4K 材质通道黄金数值、三级 `.ies` 辐射强度标定值及五大无头渲染避坑详见同目录手册 **[photoreal_3d_craft.md](photoreal_3d_craft.md)**。

---

## 一、架构第一原则：「参数化毫米级硬装 × 本地精模软装库」严格分工

1. **硬装与定制木作 100% 参数化生成（保尺寸收口与算量报价同源）**：
   - 墙体门窗、双眼皮回光吊顶、`186mm` 深暗底窗帘盒与双轨滑轨、真布尔开孔深杯防眩射灯与极简黑色线型风口、踢脚线、干区无缝拼花木地板 / 湿区 `750×1500mm` 大板砖分缝、石材过门石、通顶衣柜/书柜/多宝柜/西厨水吧高柜、**一体式单网格流形真开孔奢石台下盆（`VanCntMono_*` / `KitCntMono_*` 零台面拼缝）**与壁炉均由代码按 `state.json` 毫米级生成，确保与 5 图施工 CAD、`bom_quotation.csv` 及 `hd quote` 上海三档报价 100% 数据同源（单柜 LOD 350 拆单深化走 [millwork-studio](../millwork-studio/SKILL.md)）。
2. **软装、家具、植物与装饰灯具 100% 调取高模资产库（严禁几何体拼凑）**：
   - 沙发、单椅、餐桌椅、软包床、**无头 Blender `CLOTH` 物理动力学模拟床品（`om_bedding_set_plush`）与气压捏褶抱枕（`om_pillow_creased`）、拉扣滚边飘窗垫（`om_bay_cushion_piped`）、多材质精装艺术画册与黄铜洞石书立（`om_books_set_a` / `om_books_set_b`）、仿古罗马洞石铜口花瓮橄榄树（`om_plant_olive_pot`）、绣球花艺（`om_floral_vase_hydrangea`）、百褶云石壁灯（`om_wall_sconce_pleated`）与香氛托盘组（`om_decor_bottles`）**严禁用立方体/圆柱体（`add_prim`）拼凑；
   - 一律由 `bpy_asset_loader.py` 按坐标调取本地预验白名单库 `assets_library/`（**优先加载保留完整细分与布料褶皱的原生 `_norm.blend`，自动回退 `_norm.glb`**，详见 [furniture-3d-assets](../furniture-3d-assets/SKILL.md)）；装配成品床架上叠放高模床品时，自动剥离床架内置平板床垫/硬块枕头面片，杜绝共面 Z-Fighting。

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
   - 剥离贴图与色彩干扰，零盲区核查：① 吊顶跌级是否压窗洞或挡柜门；② 高柜是否严丝合缝齐平边吊 `SOFFIT`（零积灰缝）；③ 厨/卫/书房是否漏建顶吊柜、烟机柜或镜柜；④ 水槽与台下盆是否真实开孔下沉 `175mm`；⑤ 飘窗石、门套与斜墙封板是否严密收口。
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
3. **阶段三：声明式风格色板锚定（`hd palettes`）**
   - 运行 `hd palettes --project <project_dir>` 选定内置色板（`old_money_emerald` / `french_cream` / `minimal_microcement` / `oriental_quiet_luxury`）或 `<project>/assets/palettes/<name>.json` 派生覆写色板。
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
   - 全屋定制柜门与抽屉统一 **`2.0mm` (`0.002m`) 工艺缝**，深色箱体前缘退至门背板后 `1mm`（`y_front - 0.020m`）形成锐利暗影细线。
2. **支柱二：Poly Haven CC0 实扫 4K/3K PBR + 3D `Surface Imperfections` + 导入资产 `BOX` 自动升维（`bpy_pbr.py`）**
   - 由 [scripts/fetch_scanned_pbr.py](../../scripts/fetch_scanned_pbr.py) 与 [scripts/build_pbr_maps.py](../../scripts/build_pbr_maps.py) 维护 `textures_library/textures/` 实扫多通道贴图库（支持项目按单文件自动回退）：
     - **实扫木石皮布与流线植物浮雕羊毛毯**：7 套真实摄影测量扫描贴图（人字拼木地板、胡桃木皮、罗马洞石、羊羔绒、头层鞍皮、微水泥肌理漆、透光亚麻纱）配合 `4096²` 非对称流线植物叶脉高低绒雕塑地毯（`vintage_rug`）与 `Sheen 0.90`；
     - **手工釉面起伏、奢石清漆与 3D 表面微瑕**：主书柜 `8×8` 手工泽利格方砖（`pearl_mosaic`，`Coat 0.95`）及奢石/木地板/烤漆叠加世界坐标 3D `Surface Imperfections` 微粗糙度起伏，打破死板 CG 镜面反射；
     - **外部资产自动升维**：`upgrade_imported_asset_materials` 自动为导入的 `Asset_*` 注入 `BOX` 三平面 4K 微法线/`Sheen`/`Coat`/`Surface Imperfections`/`ShaderNodeBevel(1.5~2.2mm)`，同时自动豁免树叶花瓣、洞石花瓮、书页切口与云石灯罩（`petal/leaf/bark/moss/planter/alabaster/shade/page_block`）。
3. **支柱三：`26~32mm` 退墙近裁切机位 + `AgX` (`0.52 EV`) + 树影 Gobo + 分区 `.ies` 洗墙 + `Fog Glow`（`bpy_suite_render.py`）**
   - **建筑摄影机位与色彩**：紧凑空间自动退至墙后 `0.90~2.08m` 并以平面 `clip_start` 净除背墙，以 `29~32mm` 无畸变中焦完整构图；强制启用 `AgX - Medium High Contrast`（`exposure = 0.52`）与 Blender 5.3 `CompositorNodeGlare(Fog Glow, Threshold=1.9, Strength=0.24)`；
   - **三级真实 `IESNA:LM-63-2002` 光域网 + 卫浴洞石掠射洗墙**：天花防眩射灯 `downlight_cob_38deg.ies`（`2850K`, 干区 `96` / 卫浴台盆点射 `145`）、柜内与卫浴洗墙 `cabinet_washer_fan.ies`（柜内 `40 @ 2700K` / 卫浴罗马洞石掠射洗墙 `168 @ 2750K`）、床头壁灯 `sconce_updown_wash.ies`（`28 @ 2700K`）；
   - **树冠 Gobo 斑驳斜阳与物理逆光纱帘**：窗外 `1.55m` 挂载纯阴影射线树冠遮光片 `GoboCanopy_*`（配合外偏 `650mm` `WinPortal`、`sunny_park_2k.hdr` `1.95`、`GoldenSun` `2.45` 及干区 `12.5W` / 卫浴 `8.5W` 低干扰漫射托底），阳光穿过纱帘投出柔和树影光斑。
4. **支柱四：出图后必检 8 项视觉审片红线**
   - 每次光追出图后必须逐张目视复核：① 窗纱无 `1/r²` 补光板烧穿白条；② 平整乳胶漆墙面无 Z-Band 水平横线；③ 柜门 `2mm` 暗缝清晰、吊灯百褶未过曝成白团（自发光 `0.9~1.1`）；④ 书柜/多宝格背板 `2700K` 扇形 IES 光斑层次自然；⑤ 茶几/餐桌有清晰清漆倒影、沙发抱枕有织物绒感；⑥ 床品/绿植/花艺接地严密无悬空穿插；⑦ `44mm` 微启 `8°` 室内门扇、黄铜门锁与 `86` 开关面板齐全；⑧ 导出 SketchUp `.dae` 时已自动隔离 `Non-Color` 法线/粗糙度贴图（详见 [sketchup-export-preview](../sketchup-export-preview/SKILL.md)）。

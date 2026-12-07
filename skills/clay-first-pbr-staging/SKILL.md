---
name: clay-first-pbr-staging
description: 3D 白模先行四阶递进法与高阶 Cycles PBR 光影/几何十大实战避坑规范。在进入全屋 3D 建模渲染（`hd render-suite --stage clay|cutaway|pbr`、`hd palettes`）、核查硬装与定制木作收口或排查 Cycles 光追伪影时使用。
---

# 3D 白模先行四阶递进法与高阶 PBR 光影避坑规范 (`clay-first-pbr-staging`)

直接跳过素白模、一次性堆叠复杂贴图与灯光跑高采样光追，极易掩盖吊顶压窗、漏建顶吊柜/镜柜、柜顶积灰缝、台盆未开孔等几何硬伤，导致高昂的带材质返工成本。全屋 3D 深化必须严格执行**「白模先行四阶递进法」**，并遵守十大几何与 Cycles 光追实战避坑铁律。

---

## 一、白模先行四阶递进法（Why Clay-First）

### 阶段一：硬装与定制木作纯白模精修（`--stage clay` + `--stage cutaway` 双向去顶剖切白模）
```bash
hd render-suite variants/<v>/state.json --stage clay -o variants/<v>/renders_clay/
hd render-suite variants/<v>/state.json --stage cutaway -o variants/<v>/renders_cutaway/
```
- **核心目标**：彻底剥离彩色木纹/石材贴图与软装反射干扰，用统一建筑素白模在 **~10 秒**内极速出齐各房间人视图（`clay`）与**每间房正反双向俯视去顶剖切白模（`cutaway`）**。
- **零盲区硬装体检清单**：
  1. 吊顶跌级与回光灯槽高度是否压窗洞或阻挡柜门开启；
  2. 通顶衣柜、餐边高柜、冰箱高柜是否严丝合缝齐平边吊底面（`SOFFIT`），无残留积灰缝；
  3. 厨房、西厨、书房与卫生间是否漏建顶部吊柜、油烟机包柜或镜柜；
  4. 中厨水槽、西厨水吧盆与卫浴台下盆是否已真实开孔下沉；
  5. U 型/L 型飘窗石、门洞套线与斜墙楔形封板是否严密收口。

### 阶段二：基于白模框选批注的低成本硬装闭环（`hd room-view` + `hd item-patch` + `hd millwork-elevations`）
```bash
hd room-view variants/<v>/state.json --room <room_id>
hd millwork-elevations variants/<v>/state.json --room <room_id> -o variants/<v>/elevations/
hd item-patch variants/<v>/state.json --id <item_id> --set '{"lod200": {"align_top": "soffit"}}'
```
- **核心目标**：发现白模几何问题或收到用户框选批注后，**严禁反复读写几百行全屋 `state.json` 或带重材质返工**。
- 用 `hd room-view` 读取单房间 ~30 行紧凑切片（含 `soffit_z_mm`、门窗标高、构件 `z_mm/top_z_mm` 与单房碰撞诊断），结合 `hd millwork-elevations` 生成的 2D 毫米级立面展开图，通过 `hd item-patch` 在毫秒级完成柜体进深退台、吊柜补齐与高程微调，复跑 10 秒白模确认零误差后正式锁死硬装几何。

### 阶段三：基于锁定白模的风格实景概念锚定（`hd palettes`）
```bash
hd palettes --project <project_dir>
```
- **核心目标**：硬装与定制木作白模几何 100% 锁定后，在 `state.json` 的 `style.palette_name` 中锚定全屋色彩、木皮、奢石与色温主题：
  - `old_money_emerald`：老钱风冷翡翠奢石 × 烟熏胡桃木（`3500K`）
  - `french_cream`：巴黎奥斯曼法式奶油轻奢（`3300K`）
  - `minimal_microcement`：现代建筑感微水泥极简（`3800K`）
  - `oriental_quiet_luxury`：宋式东方静奢雅韵（`3000K`）
  - **项目级自定义色板**：可在 `<project>/assets/palettes/<name>.json` 中通过 `"extends"` 继承任一内置色板并局部覆写色号、粗糙度、清漆层或贴图词干（`tex_stem`）。

### 阶段四：2K 多通道 PBR + `Coat/Sheen` + 窗外实景光追入模（`--stage pbr`）
```bash
# 默认 --samples 32，最终出图推荐 --samples 64；支持 --rooms <r1,r2> 局部补算
hd render-suite variants/<v>/state.json --stage pbr --samples 64 -o variants/<v>/renders_pbr/
```
- **核心目标**：自动挂载仓库级共享 `textures_library/`（`sRGB` BaseColor 主贴图 + `*_nor.jpg` 法线贴图 + `*_rough.jpg` 粗糙度贴图 + `sunny_park_2k.hdr` 实景绿树阳光 HDRI，新增基底贴图可通过 [scripts/build_pbr_maps.py](../../scripts/build_pbr_maps.py) 合成法线/粗糙度通道），结合物理清漆/微绒着色与室外偏移窗户补光板，一键输出全屋 4K 鸟瞰、各房间两点透视 Cycles 光追成片与 `suite_gallery.html` 对比画廊。

---

## 二、十大 3D 几何与 Cycles 光追实战避坑铁律

1. **干湿区地面分缝分离**：
   - 客、餐、卧、书房等**干区木地板严禁切成 `650×650mm` 方砖网格**（会瞬间退化为廉价地砖感），必须整铺无缝连续拼花木地板；
   - **仅厨、卫、阳台等湿区**切分 `750×1500mm` 洞石/瓷砖大板真实分缝，并在门洞正下方生成独立石材过门石。

2. **窗户补光板（Window Portal）外偏 `650mm` 铁律**：
   - **严禁**把 `AREA` 窗户补光灯板贴窗洞内侧放置——一旦灯板贴近或穿插纱帘/布帘网格，会触发 `1/r²` 距离平方反比奇点，在窗帘表面烧出锯齿状纯白过曝条纹；
   - 补光灯板必须沿外窗外法线**朝室外偏移 `>= 650mm`**，且强制关闭 `visible_camera / visible_glossy / visible_transmission`（彻底杜绝弧形窗或淋浴曲面玻璃反射出白色假灯牌）。

3. **半开微透纱帘 + 窗外 HDRI 绿树斜阳**：
   - 宽窗（窗宽 `>= 1350mm`）纱帘采用**左右各 `34%` 垂褶、中央留 `32%` 通透窗景**的半开构图（切勿全幅拉死挡死窗外视野）；
   - 配合 `sunny_park_2k.hdr` 窗外自然绿树天光与低角度暖金 `SUN` 斜阳，在室内木地板上投射出真实柔和的窗框光影。

4. **物理清漆层 (`Coat`) 与织物微绒感 (`Sheen`)**：
   - 抛光奢石台面、贝母饰面、烤漆柜门与亮釉陶瓷洁具必须开启 Principled BSDF `Coat Weight`（还原基底纹理之上的镜面清漆反射层）；
   - 羊羔绒沙发（Bouclé）、羊毛地毯、亚麻床品、布艺窗帘与马鞍皮必须开启 `Sheen Weight`（还原织物纤维边缘逆光微绒漫射感）。

5. **全屋 `2mm` BMesh 实体微倒角（禁用循环 `bpy.ops.primitive_cube_add`）**：
   - 定制柜门、抽屉面与石材台面一律直接用 `bmesh.ops.create_cube + bmesh.ops.bevel(2mm)` 构建实体微倒角，既消除生硬 CG 死直角并勾勒真实门缝高光，又彻底规避 Blender Operator 循环更新开销，将全屋建模耗时从 `~95s` 压缩至 `~24s`（**提速 4×**）。

6. **双眼皮叠级遮光灯槽吊顶**：
   - 回光灯槽内口必须设 `44mm` 遮光挡檐（Cove Lip）并暗藏 `2800K~3000K` 暖光灯带，做到「见光不见灯条」，同时消除吊顶顶面共面导致的 Z-Fighting 黑缝。

7. **台下盆真实开孔下沉**：
   - 中厨水槽、西厨水吧台与卫浴洗手台面必须采用**四拼石材框真实留出盆口**，并在开口下方下沉 `175mm` 陶瓷/不锈钢盆胆与龙头，杜绝在实心台面上贴假白片充当水槽。

8. **装饰发光吊灯防死白过曝**：
   - 百褶雪花石吊灯、磨砂玻璃吊灯等发光灯罩自发光强度（`Emission Strength`）严格控制在 `0.9~1.1`（暖金色 `#FFE5BA`），保留灯罩立体竖向百褶的暗部阴影层次，避免高 `Emission` 烧成刺眼纯白团。

9. **建筑精装收口五金不能省**：
   - 全屋必须补齐 `44mm` 厚且微启 `8°` 的线框室内门扇、双面黄铜执手门锁、外窗执手、墙面 `86×86mm` 开关面板、对称床头壁灯与挂画，补齐真实居住的人体尺度感。

10. **SketchUp `.dae` 多通道贴图隔离**：
    - 导出 SketchUp `.dae` 时必须主动过滤 `Non-Color` / `Raw` 色彩空间的 `*_nor.jpg` 法线图与 `*_rough.jpg` 粗糙度图，确保 SketchUp 始终绑定 `sRGB` BaseColor 主漫反射贴图，而 `.glb` 与 `.blend` 保留完整三通道法线凹凸细节（详见 [sketchup-export-preview](../sketchup-export-preview/SKILL.md)）。

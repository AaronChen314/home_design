---
name: homedesign-master
description: 全平层及复式家装设计标准作业流、Skills 与 `hd schema` 渐进式按需加载路由总纲。在收到户型图（DWG/DXF/图片/PDF）、改造需求、参考美图风格泛化、白模先行 3D 渲染、木作深化、全案报价或零断链交付任务时作为唯一薄入口首先阅读。
---

# 全平层家装设计标准作业流与渐进式路由总纲 (`homedesign-master`)

所有空间几何解算、1:1 图纸叠图、碰撞校验、立面展开与无头 3D 构建均由确定性 CLI `hd` 执行；AI 负责多模态识图消歧、多元空间方案创造、参考美图美学泛化与闭环修正。

## 零、渐进式上下文暴露铁律（Progressive Disclosure · 严禁开局全量预读）

为防止上百条规则稀释注意力并撑爆上下文，**严禁开局一次性通读全部 `skills/` 或直接读取 `src/hd/schema.py` 源码**，必须按当前所处阶段**按需单点加载**：

| 当前阶段 | 按需读取的唯一专项 Skill | 按需查询的精确契约 / 切片命令 |
| :--- | :--- | :--- |
| **0. 环境自检与契约总览** | 本文件（薄路由总纲） | `hd doctor`、`hd schema`（20 行查看 8 大契约目录） |
| **1. 底图解析对账** | DWG 读 [dwg-recognition](../dwg-recognition/SKILL.md) + [cad-visual-qa](../cad-visual-qa/SKILL.md)；图片/PDF 读 [image-pdf-ingestion](../image-pdf-ingestion/SKILL.md) | `hd schema base_shell`、`hd schema underlay_audit` |
| **2. 拆改分区与多解强排** | [spatial-design](../spatial-design/SKILL.md)（按需查 `room_playbook.md` 多解菜单 / 别墅查 `multifloor_and_villa.md`）+ [interior-rules](../interior-rules/SKILL.md) | `hd schema variant_state`、`hd schema placement`、`hd schema millwork_lod200`；局部修改只用 `hd room-view` + `hd item-patch` |
| **3. 立面水电与独立盲审** | [elevation-and-3d-staging](../elevation-and-3d-staging/SKILL.md) + [mep-rules](../mep-rules/SKILL.md) + [plans-examiner](../plans-examiner/SKILL.md) | `hd schema mep`、`hd millwork-elevations` |
| **4. 参考美图泛化 / 3D 光追** | 有小红书/Pinterest 参考图或做多风格发散必读 [reference-style-generalization](../reference-style-generalization/SKILL.md)；真 3D 渲染读 [clay-first-pbr-staging](../clay-first-pbr-staging/SKILL.md) + [furniture-3d-assets](../furniture-3d-assets/SKILL.md)（汇报机位读 [presentation-shot-camera](../presentation-shot-camera/SKILL.md)） | `hd schema style_channels`、`hd palettes` |
| **5. 木作拆板、报价与交付** | 单柜深化读 [millwork-studio](../millwork-studio/SKILL.md) / 正向算板读 [custom-millwork-design](../custom-millwork-design/SKILL.md)；报价读 [project-quotation](../project-quotation/SKILL.md)；导出打包读 [sketchup-export-preview](../sketchup-export-preview/SKILL.md) | `hd schema millwork_studio`、`hd schema quote_profile` |

---

## 一、七步标准作业法（含四大硬性质量门禁）

1. **一图多稿拆图与 1:1 结构底图对齐（门禁一：底图叠图复核 / 非标输入分流）**
   - **DWG/DXF 输入**：运行 `hd inspect-dwg <raw.dwg|dxf> -o inputs/` 选定 `sheet_id`，按需查 `hd schema base_shell` 并阅读 [dwg-recognition](../dwg-recognition/SKILL.md) 构建 `base/base_shell.json`（录入主干 `dim_chains` 与 `expected_area_m2`），过 `hd overlay` 四象限门禁；
   - **非 DWG 输入（彩图 / 手机拍照 / PDF / 手绘草图）**：阅读 [image-pdf-ingestion](../image-pdf-ingestion/SKILL.md)，用 `hd ingest` 做极薄预处理后直落 `base/base_shell.json`，显式标注 `underlay_meta.quality_grade` 与 `uncertainties`。

2. **全拆裸壳、虚线区域分割与顺梁平柱土建骨架确认（门禁一点五：严禁越级砌墙或摆家具）**
   - 完整阅读 [spatial-design](../spatial-design/SKILL.md) 及其参考表 [component_siting.md](../spatial-design/references/component_siting.md)、[room_playbook.md](../spatial-design/references/room_playbook.md)（复式/别墅同步读 [multifloor_and_villa.md](../spatial-design/references/multifloor_and_villa.md)）。
   - **过程留痕与版本不可覆盖纪律**：分目录独立演进（`v0_gutted_*` 全拆裸壳 → `v*_zoning_*` 纯虚线区域分割与动线 `new_walls: [], items: []` → `v*_skeleton_*` 顺梁平柱砌墙骨架 `items: []` → `v*_furnishing_*` 家具强排），严禁原地覆盖旧阶段成果；
   - **多方案真正拉开空间拓扑差距**：生成多套方案（`v1 / v2 / v3`）时，主动调用 [room_playbook.md](../spatial-design/references/room_playbook.md) 中的弹性复合次卧（办公+收纳+折叠床/卧榻）、主卧岛式洄游床头/阳光茶歇角、去电视化阅读沙龙厅等多元手法，拒绝千篇一律模板摆法。

3. **全屋软硬装深化、公网高匹配资产接入与低上下文微调**
   - 阅读 [interior-rules](../interior-rules/SKILL.md) 与 [furniture-3d-assets](../furniture-3d-assets/SKILL.md)，按需查 `hd schema placement` 与 `hd schema millwork_lod200`：
     - **活动家具与软装遵循「器型还原度第一、同还原度本地优先」**：先按目标风格评估公网免费 3D 源（`3d-assets` / `blender-assets` / `sketchfab` / `hd asset-search`）与本地 `assets_library/`；**本地无高度匹配器型时直接联网检索拉取并经 `hd asset-fetch` 归一化（绝不拿风格不符的本地旧模型凑数或手写方块顶替）**；
     - **定制柜与硬装走参数化精描**：使用相对摆放原语（`against_wall`、`corner`、`on_top_of`、`in_opening` 等），显式声明 `symbol`、`lod200.front_style`、`lod200.align_top: "soffit"` 与 `lod200.bays`；
     - **单房间局部迭代省 90% 上下文 Token**：用 `hd room-view variants/<v>/state.json --room <room_id>` 查看约 30 行紧凑单房切片，用 `hd item-patch variants/<v>/state.json --id <item_id> --set '{...}'` 增量修补与自动复验。

4. **全屋碰撞体检与零遗漏差分核验（门禁二：`unmodeled_diff.png` 清零）**
   - 运行 `hd solve-check variants/<v>/state.json` 清零平面净距与三维竖向错误（`0 errors, 0 warnings`）。
   - 若有原始 CAD 底图，阅读 [cad-visual-qa](../cad-visual-qa/SKILL.md) 运行 `hd overlay ... --state variants/<v>/state.json` 检查四象限叠图与 **`unmodeled_diff.png`**。

5. **立面标高、水电国标审计与独立盲审门禁（门禁三 & 门禁三·五）**
   - 阅读 [elevation-and-3d-staging](../elevation-and-3d-staging/SKILL.md) 与 [mep-rules](../mep-rules/SKILL.md)（按需查 `hd schema mep`），跑 `hd elevation-map` 与 `hd millwork-elevations` 确认门窗标高及厨房吊柜/卫浴镜柜零遗漏；
   - 阅读 [plans-examiner](../plans-examiner/SKILL.md)，唤起不继承设计上下文的独立只读审图子 Agent 盲审放行（`PASS`）后再进入 3D 阶段。

6. **中性白模先行 + 参考美图七通道真换血 / 物理光追审片（门禁四）**
   - **先锁零偏见白模骨架**：默认设置 `"palette_name": "neutral_studio"`，先用 `hd clay-build`（~4s）与 `hd render-suite variants/<v>/state.json --stage inroom`（按需补 `diorama` / `section`）核查全屋硬装体块与收口，在会话中直接以 Markdown 表格列出可点击 `file://` 原图链接；
   - **分流执行视觉与风格深化**（严禁同款样板间只改 RGB 染色）：
     - **有小红书/Pinterest 参考美图或做多风格概念发散**：阅读 [reference-style-generalization](../reference-style-generalization/SKILL.md)，按**构造骨相 × 七通道材质（`hd schema style_channels`）× 软装器型**三维解构，以白模为空间透视强约束做实景级上画泛化，或编写项目级自由 `bpy` 造型脚本（配 `scripts/check_blend_geometry.py` 极轻越界/叠面底线体检）；
     - **标准全屋 Cycles 光追交付**：阅读 [clay-first-pbr-staging](../clay-first-pbr-staging/SKILL.md)（及汇报分镜 [presentation-shot-camera](../presentation-shot-camera/SKILL.md)），配置 `<project>/assets/palettes/<style>.json` 七通道材质后运行 `hd render-suite --stage pbr [--samples 64]` 并逐张目视审片。

7. **木作深化、全案报价、施工图/SketchUp 导出与零断链成品打包**
   - **定制木作深化（按需）**：单柜 LOD 350 真板件与四合一总装图走 [millwork-studio](../millwork-studio/SKILL.md)（`hd millwork-studio`）；仅凭 DWG+效果图正向推导区间余量与六类板件精确块数走 [custom-millwork-design](../custom-millwork-design/SKILL.md)；
   - **全案报价（`hd quote`）**：阅读 [project-quotation](../project-quotation/SKILL.md)（按需查 `hd schema quote_profile`），输出双份 CSV 与交互式报价工作台；
   - **施工导出与零断链打包**：阅读 [sketchup-export-preview](../sketchup-export-preview/SKILL.md)，运行 `hd export --format all` 导出 5+1 图 `.dwg`、6 大图层 `.skp` 与 BOM，最后运行 `hd bundle` 产出 **0 断链**自包含离线交付包。

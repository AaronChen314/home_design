---
name: dwg-recognition
description: 非标 CAD 图纸（一图多稿、动态块、乱图层）的 1:1 双视图对齐、等比例对账与结构底图提取指南。
---

# 非标 DWG/DXF 识图与底图构建规范

本工具链遵循 **「工具只做 1:1 无损提取、统计与等比例核验，取舍判断权交给多模态 AI」** 原则，严禁硬编码图层名白名单丢弃信息。

## 一、查看 `sheets_index.png`（或 `.svg`）选图
- `hd inspect-dwg` 按 `2000mm` 外扩包围盒连通域自动切岛，并提取解码后的标题文字。
- 优先选出**原始结构图 / 主平面图**作为 `base/base_shell.json` 唯一源头；其他方案图可提取进 `variants/` 对照，大样/立面/节点图直接跳过。

## 二、先核查 `candidates.json["fidelity_audit"]`（硬性前置门禁）
在识图提取前，必须先检查两项自动复核指标：
1. **`scale_audit.is_1to1_mm`**：核对 `DIMENSION` 实测几何距离与标注读数比值（`scale_ratio_median ≈ 1.0` 且 `mismatch_count == 0`）。若出现比例尺缩放或局部假尺寸（`mismatches` 非空），需按比例修正或向用户预警。
2. **`completeness_audit.fidelity_ok`**：确认 `missing_block_inserts == 0`。若大于 `0`（常见于未安装 `ODAFileConverter` 降级使用了 `dwg2dxf` 导致动态衣柜/门窗块丢失），第一时间按 `converter_warning` 提醒用户安装对应平台的 `ODAFileConverter`。

## 三、联合判读双视图（`preview_1to1.png` + `annotated.png`）与 `candidates.json`
1. **无遮挡看清细节**：先用视觉工具打开 `preview_1to1.png` 看清全屋格局、灰色填充承重墙（`HATCH`）、房间中英文面积标注、虚线家具、衣柜挂衣杆与给排水红绿点位。
2. **对照短 ID 精确定位毫米坐标**：打开 `annotated.png` 对照 `candidates.json`：
   - **`layer_stats`**：查看解码后的图层名与统计画像；图层语义明确时可按图层批量归类，混在 `0` 层时按图形与短 ID 逐个定性。
   - **`inserts[]`**：已过滤 `invisible=1` 隐藏动态块状态并算出归零后真实毫米包围盒 `bbox_mm` 与 `size_mm`（可直接读取门扇、动态排柜、床具、洁具的精确位置与尺寸）。
   - **`polylines[]`**：已通过 `ezdxf.path` 精确细分圆弧凸度（`has_bulge: true`，如弧形落地飘窗），提取外轮廓与墙段时切勿退回直线弦导致变形。
   - **消歧重点**：注意区分主卫内部淋浴房玻璃门弧与真正的主卫入口房门；区分卫生间角落 `350×350mm` 排烟管井（写入 `fixed_obstacles`）与卧室贴墙 `550~650mm` 定制衣柜。

## 四、底图拓扑闭合与视觉叠图复核
- 生成 `base/base_shell.json` 后，必须核对各 `RoomPoly` 的 Shapely 面积与原图房间标注面积是否吻合，且 `rooms ∪ walls` 覆盖面积与 `outer_boundary` 差值 `<= 8%`。
- 渲染出 `base/base.png` 与 `preview_1to1.png` 视觉叠图自检，确认无漏墙、斜墙跑偏或门扇开启方向画反后再进入方案阶段。

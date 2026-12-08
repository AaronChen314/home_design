---
name: image-pdf-ingestion
description: 非 DWG 户型输入（房产平台彩图、PDF 户型图、手机斜拍图、手绘量房草图、无尺寸参考图）的极薄预处理与直落 `BaseShell` 规范。在业主未提供 `.dwg/.dxf` 源文件时使用。
---

# 非标准户型输入极薄预处理与结构化落盘规范 (`image-pdf-ingestion`)

本流程坚守 **「薄预处理 + 多模态 AI 自主发挥 + 落点标准数据结构 `BaseShell`」** 原则：不跑重型 CV 识别或 OCR，由 `hd ingest` 完成 EXIF 摆正、可选 4 角点轻量拉平或 PDF 高清渲染后，多模态 AI 直接读懂空间拓扑、门窗开向与尺寸数字，一次性写入规范的 `base/base_shell.json`（含 `underlay_meta`、`dim_chains` 与 `uncertainties`）。

---

## 一、第一步：运行极薄预处理 `hd ingest`

```bash
# 图片（手机拍照/截图/彩图）自动 EXIF 摆正 + 生成坐标标尺图 grid_ref.png
hd ingest inputs/raw_photo.jpg -o inputs/ingest/ --grade photo_ref

# PDF 指定页转高清 200dpi PNG（需可选依赖：uv sync --extra ingest）
hd ingest inputs/floorplan.pdf --page 0 -o inputs/ingest/ --grade photo_ref

# （可选）仅当斜拍梯形严重干扰看图时，看 grid_ref.png 报出外框 4 角点一键轻拉平
hd ingest inputs/raw_photo.jpg -o inputs/ingest/ \
  --corners x1,y1,x2,y2,x3,y3,x4,y4 --aspect 12000:9000 --grade photo_ref
```

---

## 二、四类非标输入的 AI 读图与落盘策略

| 输入类型 | `quality_grade` | AI 落盘策略（直写 `base/base_shell.json`） | 下游门禁方式 |
|---|---|---|---|
| **1. 清晰彩图 / PDF 户型图** | `"photo_ref"` | 读出总宽/总深、分段尺寸、房间名、标称面积与门窗开向；直接以标注毫米数建墙并填入 `dim_chains` 与 `RoomPoly.expected_area_m2` | 走 `hd solve-check` 尺寸链闭合 + 面积对账（不强卡 CAD `wall_hatch_recall`） |
| **2. 手机斜拍平面图** | `"photo_ref"` | 可先看 `grid_ref.png` 用 `--corners` 轻拉平；**以图上标注数字为准，不以拉平像素量墙**，填入 `dim_chains` | 同上；数字冲突自动记入 `uncertainties` |
| **3. 严重折皱 / 手绘量房草图** | `"sketch_dim_driven"` | **放弃像素拉正与像素量墙**：纯提取墙体连接拓扑 + 手写标注毫米数建 `BaseShell`，手写前后矛盾处写入 `BaseShell.uncertainties(category="dim_conflict")` | 跳过像素叠图门禁，严格检查 `dim_chains` 闭合与房间面积 |
| **4. 无任何尺寸的糊图/网图** | `"estimated_scale"` | 优先向用户追问 **1~2 个真实尺度**（套内面积或客厅开间）；问不到则用家装常规先验定标（入户门 `900~1000` / 卫生间门 `700` / 双人床 `1800×2000` / 洗衣机 `600`），并必写一条 `UncertaintyNote(category="scale")` | `hd export` / `hd quote` / `hd bundle` 自动附加“估算比例，开工前须现场复尺”提示 |

---

## 三、开工前必问与不确定性显式沉淀

1. 读图后对无法 100% 确定的项**绝不静默假装确定**：
   - 仅按墙厚/颜色推断的承重墙写 `Wall.bearing_source: "inferred"`；
   - 看不出窗台高或开启方向的门窗写 `Opening.unsure: true`；
   - 未标注的层高、梁底高、原图前后矛盾尺寸全部追加进 `BaseShell.uncertainties`；
2. 跑一次 `hd solve-check` 核查 `ROOM_AREA_MISMATCH`、`DIM_CHAIN_MISMATCH` 与 `DIM_CHAIN_CONFLICT`，将「待确认清单」连同初版平面 `layout_2d.png` 一起交给用户确认后再进入深化。

---
name: homedesign-master
description: 全平层家装设计五步标准作业流与 `hd` CLI 工具编排指南。在收到单平层户型图、改造需求或需要生成多方案、碰撞体检与施工交付物时使用。
---

# 全平层五步标准作业流（「总—分—总」范式）

所有空间几何、1:1 图纸渲染、碰撞校验与施工导出均由确定性 CLI `hd` 执行；AI 负责多模态识图消歧、编写方案 JSON 与依据精确毫米级报错做修正。

## 一、环境自检
开始项目前先运行 `hd doctor` 检查 Python 几何库及 `oda_converter`（强烈推荐，保障动态块无损转换）、`rsvg_convert`、`blender` 可用状态；若缺失关键二进制，将返回的 `install_hints` 按当前操作系统提示给用户。

## 二、五步标准作业法

1. **一图多稿拆图与 1:1 底图对齐（总）**
   - 运行 `hd inspect-dwg <raw.dwg|dxf> -o inputs/`，查看 `inputs/sheets_index.png`（或 `.svg`）选定原始户型子图 `sheet_id`。
   - 运行 `hd parse-dwg <raw.dwg|dxf> --sheet <id> -o base/parsed/`，先核验 `fidelity_audit`（确认 `is_1to1_mm: true` 且 `fidelity_ok: true`），再结合 `preview_1to1.png`、`annotated.png` 与 `candidates.json` 构建唯一只读底图 `base/base_shell.json`，渲染 `base/base.png` 与原图视觉比对无误后锁死地基。
2. **拆改锁定与主干动线校验（总）**
   - 在 `variants/<variant_id>/state.json` 中填写 `demolished_wall_ids`、`new_walls`、`new_openings`（严禁拆除 `load_bearing: true` 承重墙）。
   - 先跑一次 `hd solve-check variants/<v>/state.json`，确保结构红线 0 报错且主走廊与各房门开启顺畅。
3. **全屋定调与分空间并行深化（分）**
   - 依据参考图确定全屋统一的 `style`（配色、地板、木饰面、色温），再按功能空间编写 `items[]`。
   - 优先使用 5 种设计师相对摆放原语（`against_wall`、`corner`、`in_front_of`、`fill_wall`、`center`），避免手算绝对坐标；大户型可派生并行子智能体分别深化公区与私区后合并。
4. **全屋联调碰撞体检与视觉审片（总）**
   - 调 `hd solve-check variants/<v>/state.json`：若有冲突，按 `fix_suggestions` 给出的具体毫米差值与周边富余空间一次性修正至 `0 errors`（通过后自动备份 `.snapshots/` 快照并刷新 `layout_2d.svg` / `.png`）。
   - 查看 `layout_2d.png` 自检动线比例；安装 Blender 后调 `hd blender-build` 与 `hd blender-render --view birdseye --mode draft` 审片调优。
5. **一键编译工程交付物**
   - 运行 `hd export variants/<v>/state.json --format all -o variants/<v>/exports/`，输出标准分图层施工 `.dxf`（有 ODA 时顺转 `.dwg`）、无破面纯四边面 `.dae` + SketchUp `.rb` 导入脚本及 `.csv`/`.json` BOM 清单。

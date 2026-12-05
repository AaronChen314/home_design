# homedesign-kit (`hd`)

纯确定性家装设计 Agent 全平层工具箱（Harness-Native 架构）。配合 Antigravity / Claude Code / Codex 等多模态 GUI Harness 使用：所有识图消歧、审美设计与多方案决策由外部 Harness 完成；本仓库 **100% 仅负责确定性的 CAD 切岛解析、1:1 矢量/PNG 渲染与半透明叠图差分复核、毫米级空间坐标解算、几何碰撞校验、立面标高标注、无头 Blender 光追渲染与工程交付物编译导出**。

---

## 一、环境准备与外部依赖

### 1. Python 环境安装
```bash
uv sync --extra dev
uv run hd doctor
```

### 2. 推荐系统工具（`hd doctor` 会自动检测并按系统芯片给出安装指引）
- **ODA File Converter（强烈推荐，保障 AutoCAD 动态块 100% 无损转换）**
  - 下载页：https://www.opendesign.com/guestfiles/oda_file_converter
  - **macOS (`arm64` / `x64`)**：下载对应 `.dmg`，将 `ODAFileConverter.app` 拖入 `/Applications`
  - **Windows (`x64`)**：安装 `.msi` 至默认 `C:\Program Files\ODA\`
  - **Linux (`x64`)**：安装 `.deb` / `.rpm` / `.AppImage` 并加入 `PATH`
  - *(备用降级：可通过 `brew install libredwg` 安装 `dwg2dxf`，但开源 LibreDWG 可能丢失部分动态衣柜/门窗块几何)*
- **`rsvg-convert`（推荐，自动将 `.svg` 栅格化为高清 `.png` 供多模态模型直读）**
  - macOS：`brew install librsvg`｜Ubuntu/Debian：`sudo apt install librsvg2-bin`
- **Blender 4.2 LTS+ / 5.x（用于无头三维 2.5D 立墙切洞、定制木作/卫浴建模与 EEVEE/Cycles GPU 渲染）**
  - macOS：`brew install --cask blender`｜官网：https://www.blender.org/download/

---

## 二、核心 CLI 子命令与全平层工作流

1. `hd init <project_dir>` — 初始化 `inputs/`、`base/`（唯一只读物理底图）、`variants/`（多方案独立并行目录）工作区骨架
2. `hd inspect-dwg <raw.dwg|dxf> -o <inputs_dir>` — 模型空间 2000mm 连通域自动“切岛”拆图，产出 `sheets_index.svg`/`.png` 与 `sheets_manifest.json`
3. `hd parse-dwg <raw.dwg|dxf> --sheet <id> -o <out_dir>` — 提取单张子图并归零，全量解码中文图层/文字、展开动态块可见包围盒、提取闭合框与非闭合贴墙折线（`open_line`），输出 `preview_1to1.png`、`annotated.png` 与 `candidates.json`
4. `hd overlay <raw.dwg|dxf> --sheet <id> --base <base.json> [--state <state.json>] -o <overlay_dir>` — 生成 1:1 半透明 CAD 叠图（全图 + `q1_nw..q4_se` 四象限高清放大图）；传入 `--state` 时同步产出未建模笔画荧光差分图 `unmodeled_diff.png` 与按房间统计的 `unmodeled_audit`
5. `hd solve-check <variants/v1/state.json>` — 关联 `base/base_shell.json` 对账承重红线，解算贴墙/转角/联动/窗龛内嵌（`in_opening`）摆放原语与异形多边形楔形木作（`polygon_mm`），执行三维高度分层碰撞与窗洞标高避让体检，刷新 `layout_2d.svg`/`.png`（含无缝融合连续台面与标准建筑符号）并自动备份 `.snapshots/` 快照
6. `hd elevation-map <base/base_shell.json> -o <out_dir>` — 自动归并连续飘窗/弧窗并生成全屋层高与门窗离地/窗高/顶标高可视化确认图 `elevation_markers.png`
7. `hd asset-prep <source.glb|obj|gltf> --id <name> --size W,D,H` — 外部 3D 资产尺寸归一化、底部 `Z=0` 归零与朝向校准
8. `hd blender-build <state.json> -o scene.blend` — Shapely 2.5D 分层切洞 + 无头 Blender 全平层建模（含木格栅背景墙、开放层板书柜、黑框淋浴屏+顶喷花洒、台面水槽/灶具、飘窗台与落地窗帘）
9. `hd blender-render <scene.blend> --resolved <scene.resolved.json> --view <room_id|birdseye> --mode <draft|final> -o <out.png>` — 多目标视锥评分防穿模两点透视相机定位与 Cycles Metal/CUDA/OptiX GPU 光追渲染
10. `hd export <state.json> --format <dwg|skp|bom|all> -o <exports_dir>` — 并联导出标准分图层施工 `.dxf`/`.dwg`、纯四边面 `.dae` + SketchUp `.rb` 导入脚本、`.csv`/`.json` BOM 清单

---

## 三、配套领域 Skills（`skills/`）

- [`skills/homedesign-master`](skills/homedesign-master/SKILL.md) — 全平层六步标准作业流与三大硬性质量门禁编排
- [`skills/dwg-recognition`](skills/dwg-recognition/SKILL.md) — 非标 CAD 五大高频陷阱消歧与 1:1 底图/家具提取指南
- [`skills/cad-visual-qa`](skills/cad-visual-qa/SKILL.md) — 半透明叠图、`unmodeled_diff.png` 荧光抓漏与局部超清符号质检规范
- [`skills/interior-rules`](skills/interior-rules/SKILL.md) — 室内人体工学、相对/窗龛摆放原语、显式 `symbol`/`front_style` 与异形木作规范
- [`skills/elevation-and-3d-staging`](skills/elevation-and-3d-staging/SKILL.md) — 3D 前置立面标高确认门禁与无头 Blender 光追审片准则

---

## 四、架构守护与自动化测试

仓库受 [AGENTS.md](AGENTS.md) 6 条防过度设计红线与 AST 静态扫描器保护（零服务端、零数据库、零大模型 SDK、单文件 `<= 300` 行、禁止静默吞异常）：

```bash
uv run python scripts/arch_guard.py
uv run pytest -v
```

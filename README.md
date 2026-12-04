# homedesign-kit (`hd`)

纯确定性家装设计 Agent 全平层 MVP 工具箱（Harness-Native 架构）。配合 Antigravity / Claude Code / Codex 等多模态 GUI Harness 使用：所有识图消歧、审美设计与多方案决策由外部 Harness 完成；本仓库 **100% 仅负责确定性的 CAD 切岛解析、1:1 矢量/PNG 渲染与等比例复核、毫米级空间坐标解算、几何碰撞校验、无头 Blender 驱动脚本生成与工程交付物编译导出**。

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
- **`rsvg-convert`（可选推荐，自动将 `.svg` 同步栅格化为高清 `.png` 供多模态模型直读）**
  - macOS：`brew install librsvg`｜Ubuntu/Debian：`sudo apt install librsvg2-bin`
- **Blender 4.2 LTS+（可选，用于无头三维立墙、定制柜生成与 EEVEE/Cycles 渲染）**
  - macOS：`brew install --cask blender`｜官网：https://www.blender.org/download/

---

## 二、核心 CLI 子命令与全平层工作流

1. `hd init <project_dir>` — 初始化 `inputs/`、`base/`（唯一只读物理底图）、`variants/`（多方案独立并行目录）工作区骨架
2. `hd inspect-dwg <raw.dwg|dxf> -o <inputs_dir>` — 模型空间 2000mm 连通域自动“切岛”拆图，产出 `sheets_index.svg`（及 `.png`）与 `sheets_manifest.json`
3. `hd parse-dwg <raw.dwg|dxf> --sheet <id> -o <out_dir>` — 提取单张子图并归零，全量解码中文图层/文字、过滤动态块隐藏状态、细分 `bulge` 圆弧，输出：
   - 无遮挡 1:1 还原图 `preview_1to1.svg` / `.png`
   - 带短 ID 锚点图 `annotated.svg` / `.png`
   - `candidates.json`（含客观《图层统计表》、展开后图块毫米包围盒 `bbox_mm`、`fidelity_audit` 尺寸标注 1:1 等比例对账与图元完整性报告）
4. `hd solve-check <variants/v1/state.json>` — 强制关联顶层 `base/base_shell.json` 对账承重红线，将 5 种设计师相对摆放原语换算为全局毫米坐标，跑全屋碰撞/挡门/净距体检（违规返回带毫米差值与富余空间的修复建议），刷新 `layout_2d.svg` / `.png` 并在 `.snapshots/` 自动备份通过快照
5. `hd asset-prep <source.glb|obj|gltf> --id <name> --size W,D,H` — 外部/生成 3D 资产尺寸缩放、底部 `Z=0` 归零与预处理脚本生成
6. `hd blender-build <state.json> -o scene.blend` — 无头 Blender 全平层立墙挖洞、摆软装与生成 `LOD 200` 定制柜体块
7. `hd blender-render <scene.blend> --view <room_id|birdseye> --mode <draft|final>` — 自动防穿模两点透视相机定位与渲染审片
8. `hd export <state.json> --format <dwg|skp|bom|all> -o <exports_dir>` — 并联导出标准分图层施工 `.dxf`/`.dwg`、无破面纯四边面 `.dae` + SketchUp `.rb` 桥接脚本、`.csv`/`.json` BOM 清单

---

## 三、架构守护与自动化测试

仓库受 [AGENTS.md](AGENTS.md) 6 条防过度设计红线与 AST 静态扫描器保护（零服务端、零数据库、零大模型 SDK、单文件 `<= 300` 行、禁止静默吞异常）：

```bash
uv run python scripts/arch_guard.py
uv run pytest -v
```
